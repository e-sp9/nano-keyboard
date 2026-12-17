# SPDX-License-Identifier: MIT
"""Run at the repository root with the CAD venv. Only --layout rewrites the PCB."""

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, "pcb")
from netlist import kicad_cli, load

CLI = kicad_cli()
KP = os.getenv(
    "KICAD_PYTHON",
    Path(CLI).resolve().parents[1]
    / "Frameworks/Python.framework/Versions/Current/bin/python3",
)
PCB = Path("kicad/nano/nano.kicad_pcb")
TMP = Path(".scratch/a2")
OUT = Path("pcb/jlcpcb")
LAYERS = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,Edge.Cuts"
# Vendor pad axes relative to the library's mounting face. For anchors
# use the hole rows (slide, USB) or all 61 radio pad centres.
OFFSETS = {
    "C202311": 180,
    "C141606": 180,
    "C5446": 180,
    "C140921": 180,
    "C7519": 270,
    "C15127": 180,
    "C20917": 180,
    "C99010": 180,
    "C2286": 0,
    "C68948": 0,
    "C2906289": 0,
    "C431540": 0,
    "C318884": 0,
    "C187594": 0,
    "C5118826": 0,
}
XSHIFT = {"C2906289": -4.71, "C431540": -0.55, "C5118826": -1.70}


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def drc(pcb, name):
    report = TMP / (name + ".json")
    extra = ["--schematic-parity"] if pcb == PCB else []
    if pcb != PCB or "--layout" in sys.argv:
        extra.append("--save-board")
    run(
        CLI,
        "pcb",
        "drc",
        "--severity-all",
        "--format",
        "json",
        "--refill-zones",
        *extra,
        "-o",
        report,
        pcb,
    )
    data = json.loads(report.read_text())
    if (
        data["unconnected_items"]
        or data["schematic_parity"]
        or sorted(
            v["type"] if v.get("excluded") else "ERROR" for v in data["violations"]
        )
        != ["lib_footprint_mismatch", "npth_inside_courtyard"]
    ):
        raise ValueError(report)


def tables():
    (ox, oy), inv = json.loads((TMP / "placement.json").read_text())
    bom = defaultdict(list)
    placements = []
    sch = load()
    assert set(inv) == set(sch.comps)
    for ref, part in sorted(inv.items()):
        symbol = sch.comps[ref]
        for field in ["Assembly", "LCSC", "MPN", "footprint", "value", "dnp"]:
            assert part[field.lower()] == symbol.get(field, ""), (ref, field)
        if part["assembly"] != "PCBA":
            continue
        assert not part["dnp"] and part["bottom"]
        code = part["lcsc"]
        package = part["footprint"].split(":")[1]
        bom[part["mpn"], package, code].append(ref)
        delta = 0 if ref[0] in "RC" else OFFSETS[code]
        angle = (180 - part["angle"] + delta) % 360
        x = part["x"] + XSHIFT.get(code, 0) - ox
        placements.append(
            [ref, f"{x:.5f}", f"{part['y'] - oy:.5f}", "Bottom", f"{angle:.2f}"]
        )
    with (OUT / "BOM.csv").open("w", newline="") as file:
        w = csv.writer(file, lineterminator="\n")
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (mpn, fp, code), refs in sorted(bom.items()):
            w.writerow([mpn, ",".join(refs), fp, code])
    with (OUT / "CPL.csv").open("w", newline="") as file:
        w = csv.writer(file, lineterminator="\n")
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(placements)


def export():
    OUT.mkdir(exist_ok=True)
    panel = TMP / "panel.kicad_pcb"
    run(KP, "kicad/layout/panel.py")
    drc(panel, "pdrc")
    tables()
    with tempfile.TemporaryDirectory(dir=TMP) as folder:
        for board, layers in [
            (panel, LAYERS),
            (
                TMP / "stencil" / "panel.kicad_pcb",
                "F.Paste,B.Paste,F.Silkscreen,B.Silkscreen",
            ),
        ]:
            run(
                CLI,
                "pcb",
                "export",
                "gerbers",
                "--use-drill-file-origin",
                "--no-protel-ext",
                "--layers",
                layers,
                "-o",
                folder + "/",
                board,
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
            panel,
        )
        with zipfile.ZipFile(OUT / "nano-panel.zip", "w") as z:
            for file in sorted(Path(folder).iterdir()):
                if file.suffix not in (".gbr", ".drl"):
                    continue
                name = re.sub("^(paste|panel)-", "nano-", file.name)
                contents = re.sub(
                    r"(?m)^(?:G04 Created by|G04 #@! TF.CreationDate|%TF.CreationDate|; #@! TF.CreationDate|; DRILL file|; Created by).*\n",
                    "",
                    file.read_text(),
                )
                z.writestr(
                    zipfile.ZipInfo(name), contents, compress_type=zipfile.ZIP_DEFLATED
                )
            assert len(z.namelist()) == 13, z.namelist()


def main():
    TMP.mkdir(exist_ok=True, parents=True)
    os.environ.setdefault(
        "KICAD10_FOOTPRINT_DIR",
        str(Path(CLI).resolve().parents[1] / "SharedSupport/footprints"),
    )
    if "--layout" in sys.argv:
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
            PCB.with_suffix(".kicad_sch"),
        )
        run(KP, "kicad/layout/board.py")
    drc(PCB, "drc")
    export()
    run(
        CLI,
        "pcb",
        "export",
        "step",
        "--force",
        "--board-only",
        "--user-origin",
        "0x0mm",
        "-o",
        TMP / "nano.step",
        PCB,
    )


if __name__ == "__main__":
    main()
