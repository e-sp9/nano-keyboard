# SPDX-License-Identifier: MIT
"""Build both layouts, check parity and export the manufacturing files."""

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

if __name__ == "__main__":
    sys.path[:0] = ["pcb", "cad", "kicad"]
from layout import fit, fpc
from netlist import kicad_cli, load

CLI = kicad_cli()
KP = os.getenv(
    "KICAD_PYTHON",
    Path(CLI).resolve().parents[1]
    / "Frameworks/Python.framework/Versions/Current/bin/python3",
)
DIR = Path("kicad/nano")
TMP = Path(".scratch/a2")
OUT = Path("pcb/jlcpcb")
PANEL = DIR / "panel.kicad_pcb"
SCH = DIR / "nano.kicad_sch"
LAYERS = "F.Cu,B.Cu,F.Mask,B.Mask,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def drc(panel, save):
    pcb = PANEL if panel else DIR / "nano.kicad_pcb"
    report = TMP / ("pdrc.json" if panel else "drc.json")
    TMP.mkdir(exist_ok=True, parents=True)
    # KiCad looks for a same-stem schematic. Run on an identical project copy.
    with tempfile.TemporaryDirectory(dir=TMP) as tmp:
        dest = Path(tmp) / "kicad"
        shutil.copytree(
            "kicad", dest, ignore=shutil.ignore_patterns("__pycache__", "*.kicad_prl")
        )
        test = dest / "nano/nano.kicad_pcb"
        if panel:
            for ext in (".kicad_pcb", ".kicad_pro"):
                shutil.copyfile(pcb.with_suffix(ext), test.with_suffix(ext))
        run(
            CLI,
            "pcb",
            "drc",
            "--severity-all",
            "--schematic-parity",
            "--refill-zones",
            *(["--save-board"] if save else []),
            "--format",
            "json",
            "-o",
            report,
            test,
        )
        d = json.loads(report.read_text())
        if (
            d["unconnected_items"]
            or d["schematic_parity"]
            or Counter(
                v["type"] if v.get("excluded") else "active" for v in d["violations"]
            )
            != Counter(npth_inside_courtyard=8, pth_inside_courtyard=4)
        ):
            raise ValueError(report)
        if save:
            shutil.copyfile(test, pcb)
    print(pcb, "0 active, 12 mechanical exclusions, 0 open, 0 parity issues")


def cpl():
    n = load()
    rows = []
    for r, part in sorted(n.comps.items()):
        fp = fit.components("panel")[r]
        if part["Assembly"] != "PCBA":
            continue
        assert fit.get(fp, "layer") == ["B.Cu"]
        x, y, angle = fit.pose(fp)
        # EasyEDA's zero orientation relative to the mounting-side library.
        delta = {"C2843335": -90, "C85364": 180}.get(part["LCSC"], 0)
        if r == "J1":
            y -= 4.74
        rows.append(
            [
                r,
                f"{x + 101.85:.5f}",
                f"{y + 32.9:.5f}",
                "Bottom",
                int(180 - angle + delta) % 360,
            ]
        )
    return rows


def export(out):
    out.mkdir(exist_ok=True, parents=True)
    shutil.copyfile("pcb/jlcpcb_bom.csv", out / "BOM.csv")
    with (out / "CPL.csv").open("w", newline="") as file:
        w = csv.writer(file, lineterminator="\n")
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(cpl())
    TMP.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=TMP) as folder:
        run(
            CLI,
            "pcb",
            "export",
            "gerbers",
            "--use-drill-file-origin",
            "--no-protel-ext",
            "--layers",
            LAYERS,
            "-o",
            folder + "/",
            PANEL,
        )
        run(
            CLI,
            "pcb",
            "export",
            "drill",
            "--drill-origin",
            "plot",
            "--excellon-separate-th",
            "--excellon-oval-format",
            "route",
            "-o",
            folder + "/",
            PANEL,
        )
        with zipfile.ZipFile(out / "nano-panel.zip", "w") as z:
            for file in sorted(Path(folder).iterdir()):
                if file.suffix not in (".gbr", ".drl"):
                    continue
                data = re.sub(
                    r"(?m)^(?:G04 Created by|G04 #@! TF.CreationDate|%TF.CreationDate|; #@! TF.CreationDate|; DRILL file|; Created by).*\n",
                    "",
                    file.read_text(),
                )
                z.writestr(
                    zipfile.ZipInfo(file.name), data, compress_type=zipfile.ZIP_DEFLATED
                )
            assert len(z.namelist()) == 10, z.namelist()
        pdf = Path(folder) / "out.pdf"
        run(CLI, "sch", "export", "pdf", "-o", pdf, SCH)
        # Preserve byte offsets in the PDF cross-reference table.
        data = re.sub(
            rb"/CreationDate \(D:[0-9:]+\)",
            lambda m: b" " * len(m[0]),
            pdf.read_bytes(),
        )
        (out.parent / "nano-schematic.pdf").write_bytes(data)
    fpc.write(out)


def main():
    TMP.mkdir(exist_ok=True, parents=True)
    os.environ.setdefault(
        "KICAD10_FOOTPRINT_DIR",
        str(Path(CLI).resolve().parents[1] / "SharedSupport/footprints"),
    )
    layout = "--layout" in sys.argv
    if layout:
        run(
            sys.executable,
            "kicad/layout/plan.py",
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(["cad", "pcb"])),
        )
        run(
            CLI,
            "sch",
            "export",
            "netlist",
            "--format",
            "kicadxml",
            "-o",
            TMP / "nano.xml",
            SCH,
        )
    for panel in (False, True):
        if layout:
            run(KP, "kicad/layout/board.py", *(["--panel"] if panel else []))
        drc(panel, layout)
    export(OUT)


if __name__ == "__main__":
    main()
