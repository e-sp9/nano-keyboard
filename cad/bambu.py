"""Build unsliced BambuStudio projects, then slice those exact archives in a private data directory."""

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from nano import ROOT, STL, A, B

APP = Path(
    os.getenv(
        "BAMBU_STUDIO",
        Path(Path.home().anchor)
        / "Applications/BambuStudio.app/Contents/MacOS/BambuStudio",
    )
)
SYSTEM = Path(
    os.getenv(
        "BAMBU_PRESETS",
        Path.home() / "Library/Application Support/BambuStudio/system/BBL",
    )
)
PRESETS = {
    "machine": "Bambu Lab A1 mini 0.4 nozzle",
    "process": "0.12mm Fine @BBL A1M",
    "filament": "Bambu PLA Basic @BBL A1M",
}
WORK = ROOT / ".scratch"
PROJECT = ROOT / "3mf"
CLI_TIMEOUT = 120
MODEL = "3D/3dmodel.model"
CONFIG = "Metadata/model_settings.config"
SETTINGS = "Metadata/project_settings.config"
CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
PROD = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
ET.register_namespace("", CORE)
ET.register_namespace("p", PROD)


def preset(kind, name):
    d = json.loads((SYSTEM / kind / (name + ".json")).read_text())
    chain = ([d.pop("inherits")] if "inherits" in d else []) + d.pop("include", [])
    out = {}
    for p in chain:
        out.update(preset(kind, p))
    return out | d


def cli(dir, out, *args):
    path = dir / out
    command = [
        APP,
        "--datadir",
        dir / "data",
        "--outputdir",
        dir,
        "--export-3mf",
        out,
        *args,
    ]
    path.unlink(missing_ok=True)
    (dir / "result.json").unlink(missing_ok=True)
    for attempt in range(2):
        try:
            with (dir / (out + ".log")).open("wb") as log:
                subprocess.run(
                    command,
                    cwd=dir,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                    timeout=CLI_TIMEOUT,
                )
            return path
        except subprocess.TimeoutExpired:
            path.unlink(missing_ok=True)
            (dir / "result.json").unlink(missing_ok=True)
            message = f"Bambu Studio が {CLI_TIMEOUT} 秒以内に処理を終えませんでした（{dir.name}/{out}）。"
            if attempt:
                raise SystemExit(
                    message
                    + "再試行も時間切れです。ログを確認してから再実行してください。"
                ) from None
            print(message + "1 回だけ再試行します。", file=sys.stderr)


def raw(m, d):
    for kind, name in PRESETS.items():
        (d / f"{kind}.json").write_text(json.dumps(preset(kind, name)))
    return cli(
        d,
        "raw.3mf",
        "--load-settings",
        "machine.json;process.json",
        "--load-filaments",
        "filament.json",
        "--orient",
        "0",
        "--arrange",
        "0",
        STL / f"{m.name}_L.stl",
        STL / f"{m.name}_R.stl",
        STL / "pin.stl",
    )


def place(m):
    delta = (m.width - 2.1) / 2
    return [
        (f"{m.name}_L", 90 + delta, 49),
        (f"{m.name}_R", 90 - delta, 131),
        ("pin", 14, 80),
        ("pin", 14, 90),
    ]


def make(m, d, target):
    arrange_project(
        raw(m, d), target, m.name, place(m), "#C8D0D6" if m == A else "#537380"
    )


def arrange_project(source, target, label, positions, colour=None, overrides=None):
    # Retain the CLI mesh component transforms. Place by the original STL origins.
    with zipfile.ZipFile(source) as z:
        files = {
            k: z.read(k)
            for k in z.namelist()
            if k.startswith("3D/") or k == "[Content_Types].xml"
        }
        settings = json.loads(z.read(SETTINGS))
        config = ET.fromstring(z.read(CONFIG))
        files["_rels/.rels"] = re.sub(
            rb'<Relationship Target="/Metadata/[^>]+>', b"", z.read("_rels/.rels")
        )
    changes = {
        "enable_support": "0",
        "wall_generator": "arachne",
        "wall_loops": "4",
        "layer_height": "0.1",
        "enable_arc_fitting": "0",
        "brim_type": "no_brim",
        "elefant_foot_compensation": "0.15",
        "seam_position": "back",
    }
    changes.update(overrides or {})
    settings["different_settings_to_system"][0] = ";".join(
        sorted(k for k, v in changes.items() if settings[k] != v)
    )
    settings.update(changes)
    settings["curr_bed_type"] = "Textured PEI Plate"
    if colour:
        settings["filament_colour"] = [colour]
    files[SETTINGS] = json.dumps(settings, sort_keys=True, indent=1).encode()
    root = ET.fromstring(files[MODEL])
    root.set("xmlns:BambuStudio", "http://schemas.bambulab.com/package/2021")
    for e in list(root):
        if e.get("name") and e.get("name") not in (
            "Application",
            "BambuStudio:3mfVersion",
        ):
            root.remove(e)
    build = root.find("{*}build")
    build[:] = []
    plate = config.find("plate")
    plate[:] = [a for a in plate if not a.get("key").endswith("_file")]
    # CLI metadata can arrive out of order. Model IDs follow the input meshes.
    objects = sorted(config.findall("object"), key=lambda obj: int(obj.attrib["id"]))
    config[:] = objects + [node for node in config if node.tag != "object"]
    ids = {}
    for obj in objects:
        name = Path(obj.find("metadata[@key='name']").get("value")).stem
        ids[name] = obj.get("id")
        obj.find("part").set("uuid", str(uuid.uuid5(uuid.NAMESPACE_URL, name)))
    instances = {}
    for i, (name, x, y) in enumerate(positions):
        ET.SubElement(
            build,
            "item",
            {
                "objectid": ids[name],
                f"{{{PROD}}}UUID": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{label}/{i}")),
                "printable": "1",
                "transform": f"1 0 0 0 1 0 0 0 1 {x} {y} 0",
            },
        )
        instance = ET.SubElement(plate, "model_instance")
        for key, value in {
            "object_id": ids[name],
            "instance_id": instances.get(name, 0),
            "identify_id": 101 + i,
        }.items():
            ET.SubElement(instance, "metadata", key=key, value=str(value))
        instances[name] = instances.get(name, 0) + 1
    for key, node in [(MODEL, root), (CONFIG, config)]:
        files[key] = ET.tostring(node, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(target, "w") as z:
        for k in sorted(files):
            z.writestr(zipfile.ZipInfo(k), files[k], compress_type=zipfile.ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    PROJECT.mkdir(exist_ok=True)
    for m in A, B:
        d = WORK / m.name
        d.mkdir(parents=True, exist_ok=True)
        target = PROJECT / (m.name + ".3mf")
        if not args.verify:
            make(m, d, target)
        path = cli(d, "sliced.3mf", "--slice", "0", target)
        print(path, flush=True)


if __name__ == "__main__":
    main()
