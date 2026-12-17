"""Build one project per plate, then reslice the actual archives."""

import argparse
import json
import re
import sys
from pathlib import Path
from tempfile import mkdtemp
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import bambu
import nano
import numpy as np
import step2_case as t
import trimesh
from step2_check import check
from step2_paths import bearing, gauge, inspect_plate, paths

WORK = bambu.WORK / "step2"


def build(folder, name, items, target, changes=None):
    for kind, preset in bambu.PRESETS.items():
        (folder / f"{kind}.json").write_text(json.dumps(bambu.preset(kind, preset)))
    positions = []
    for key, (part, x, y) in items.items():
        local = t.on_bed(part, 0, 0)
        path = folder / (key + ".stl")
        nano.mesh(local).export(path)
        mesh = trimesh.load_mesh(path)
        assert mesh.is_volume and mesh.body_count == 1, key
        positions.append((key, x, y))
    raw = bambu.cli(
        folder,
        "raw.3mf",
        "--load-settings",
        "machine.json;process.json",
        "--load-filaments",
        "filament.json",
        "--orient",
        "0",
        "--arrange",
        "0",
        *[key + ".stl" for key in items],
    )
    bambu.arrange_project(raw, target, name, positions, overrides=changes)


def check_archive(path, items):
    # Reopen the serialized meshes and recover the two levels of transforms.
    def offset(node):
        values = np.fromstring(node.get("transform"), sep=" ")
        assert np.array_equal(values[:9], np.eye(3).ravel()), (
            path,
            "unexpected rotation",
            values,
        )
        return values[9:]

    with ZipFile(path) as z:
        for member in z.namelist():
            data = z.read(member)
            assert not re.search(
                rb"(?i)(/(users|home|tmp|private)/|file://|[a-z]:\\|[\w.+-]+@[\w.-]+\.[a-z]{2,})",
                data,
            ), (path, member, "local path or email")
        root = ET.fromstring(z.read(bambu.MODEL))
        config = ET.fromstring(z.read(bambu.CONFIG))
        names = {
            o.get("id"): Path(o.find("metadata[@key='name']").get("value")).stem
            for o in config.findall("object")
        }
        assert len(names) == len(items) and set(names.values()) == set(items), (
            path,
            "object list",
            names,
        )
        seen = set()
        for item in root.findall("{*}build/{*}item"):
            ident = item.get("objectid")
            name = names[ident]
            assert name not in seen and item.get("printable") == "1", (
                path,
                "invalid instance",
                name,
            )
            seen.add(name)
            component = root.find(
                f"{{*}}resources/{{*}}object[@id='{ident}']/{{*}}components/{{*}}component"
            )
            data = ET.fromstring(
                z.read(component.get(f"{{{bambu.PROD}}}path").lstrip("/"))
            )
            vertices = [
                [float(v.get(k)) for k in "xyz"] for v in data.iterfind(".//{*}vertex")
            ]
            faces = [
                [int(v.get(k)) for k in ("v1", "v2", "v3")]
                for v in data.iterfind(".//{*}triangle")
            ]
            mesh = trimesh.Trimesh(vertices, faces, process=False)
            assert mesh.is_volume and mesh.body_count == 1, name
            mesh.apply_translation(offset(item) + offset(component))
            solid = t.on_bed(*items[name])
            np.testing.assert_allclose(
                mesh.bounds.ravel(), solid.bounding_box(), atol=2e-5, rtol=0
            )
            assert np.isclose(mesh.volume, solid.volume(), rtol=1e-5), name
        assert seen == set(items), (path, "missing items", set(items) - seen)


def check_messages(path, data, log):
    for line in log.splitlines():
        if "[error]" in line:
            print(path.name, line, flush=True)
            assert (
                "FillFloatingConcentric.cpp" in line
                and "ZFiller: encounter idx from clip:" in line
            ), (path, line)
    assert not data["warning_message"], (path, data["warning_message"])


def inspect(folder, path, items, trial=False):
    check_archive(path, items)
    sliced = bambu.cli(folder, "sliced.3mf", "--slice", "0", path.resolve())
    status = json.loads((folder / "result.json").read_text())
    assert status["return_code"] == 0, (path, status["error_string"])
    with ZipFile(sliced) as z:
        info = ET.fromstring(z.read("Metadata/slice_info.config"))
        flags = {e.get("key"): e.get("value") for e in info.findall("plate/metadata")}
        assert flags["outside"] == flags["support_used"] == "false", (path, flags)
        assert len(info.findall("plate/object[@skipped='false']")) == len(items), (
            f"{path}: skipped objects"
        )
        lines = z.read("Metadata/plate_1.gcode").decode().splitlines()
    data = status["sliced_plates"][0]
    if not trial:
        check_messages(path, data, (folder / "sliced.3mf.log").read_text())
        for k, v in {
            "printer_settings_id": bambu.PRESETS["machine"],
            "print_settings_id": bambu.PRESETS["process"],
            "filament_settings_id": '"' + bambu.PRESETS["filament"] + '"',
            "curr_bed_type": "Textured PEI Plate",
            "initial_layer_print_height": "0.2",
            "layer_height": "0.1",
            "wall_generator": "arachne",
            "sparse_infill_density": "15%",
            "wall_loops": "4",
            "enable_support": "0",
            "brim_type": "no_brim",
            "elefant_foot_compensation": "0.15",
            "seam_position": "back",
            "enable_arc_fitting": "0",
        }.items():
            assert f"; {k} = {v}" in lines, k
    layers, walls = paths(lines)
    print(
        folder.name,
        flags["prediction"],
        flags["weight"],
        len(layers),
        "bridge s",
        round(data["feature_type_times"].get("Bridge", 0), 2),
        data["warning_message"],
        flush=True,
    )
    return layers, walls


def compare(f):
    p = t.case(f)
    b, c = p["body"], p["endcap"]
    for name, model, changes in [
        ("standing", b.rotate((90, 0, 0)), {}),
        ("flat", c, {}),
        ("outside", t.upright(c), {}),
        ("bottom", b, {}),
        ("classic", b, {"wall_generator": "classic"}),
        ("fine", b, {"layer_height": "0.08"}),
    ]:
        folder = WORK / name
        folder.mkdir(exist_ok=True)
        items = {name: (model, 20, 10)}
        path = folder / "project.3mf"
        build(folder, name, items, path, changes)
        layers, walls = inspect(folder, path, items, True)
        if model is b:
            print(
                "bearings",
                list(bearing(walls, 21.7, 48.2, f.stack.h)),
                [
                    gauge(layers, 21.7, 48.2 + lo, 48.2 + hi, f.stack.h)
                    for lo, hi in t.J.intervals
                ],
            )


def check_projects(f, projects, compare_settings):
    print("finished assembly: peak interference, cap gap", check(f), flush=True)
    print(
        "printed mock: peak interference, cap gap", check(f, printed=True), flush=True
    )
    for folder, path, items in projects:
        inspect_plate(folder.name, items, *inspect(folder, path, items), f)
    if compare_settings:
        compare(f)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", type=Path, default=t.INPUT)
    parser.add_argument("--out", type=Path, default=bambu.PROJECT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    f = t.read(args.fit)
    print(
        f"PCB seat {f.nominal.base:.4f} -> {f.stack.base:.2f} mm, uplift {f.stack.base - f.nominal.base:+.4f}, Stack({f.cell}, extra={f.stack.extra:.2f}), printed rim {f.stack.h:.2f}",
        f"closed incl. feet (mm): Step 1 {t.closed_thickness(f.nominal):.2f}, print {t.closed_thickness(f.stack):.2f}",
        sep="\n",
        flush=True,
    )
    out = args.out
    if not args.verify:
        out.mkdir(exist_ok=True, parents=True)
    if not args.verify and out.resolve() == bambu.PROJECT.resolve():
        # Keep the entire previous release until all new plates pass.
        WORK.mkdir(exist_ok=True, parents=True)
        out = Path(mkdtemp(prefix="unverified-", dir=WORK))
    projects = []
    try:
        for name, items in t.layouts(f).items():
            folder = WORK / name
            folder.mkdir(exist_ok=True, parents=True)
            path = out / f"step2_{name}.3mf"
            if not args.verify:
                build(folder, name, items, path)
            projects.append((folder, path, items))
        check_projects(f, projects, args.compare)
    except (Exception, KeyboardInterrupt, SystemExit):
        if args.verify:
            raise
        if projects:
            print(
                f"検査が完了していません。今回 {out} に保存した {len(projects)} 枚の 3MF は未検証です。印刷しないでください。",
                file=sys.stderr,
            )
        else:
            print("今回は 3MF を 1 枚も保存できませんでした。", file=sys.stderr)
            if out != args.out and not any(out.iterdir()):
                out.rmdir()
        raise
    if out != args.out:
        for _, path, _ in projects:
            path.replace(args.out / path.name)
        out.rmdir()


if __name__ == "__main__":
    main()
