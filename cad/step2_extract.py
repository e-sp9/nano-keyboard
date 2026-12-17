"""Freeze a KiCad 10 board and independent panel measurements for offline builds."""

import argparse
import csv
import json
import re
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import shapely as sh
import trimesh
from nano import ROOT

TARGET = Path(__file__).with_name("step2_board.json")
PANEL = np.array([0.85, -44.5])  # panel bottom left in the assembly


def field(block, name):
    return re.search(r"\(" + name + r" ([^()]+)\)", block)[1].split()


def pose(block):
    x, y, *angle = map(float, field(block, "at"))
    return x, -y, int(angle[0]) if angle else 0


def substrate(path):
    pcb = path.read_text()
    edges = []
    for line in re.findall(r"^\t\(gr_line\n.*?^\t\)$", pcb, re.MULTILINE | re.DOTALL):
        if field(line, "layer") == ['"Edge.Cuts"']:
            edges.append(
                [
                    (float(x), -float(y))
                    for x, y in (field(line, k) for k in ("start", "end"))
                ]
            )
    ring = sh.line_merge(sh.MultiLineString(edges))
    assert ring.is_ring and len(ring.coords) == len(edges) + 1
    holes = []
    refs = {}
    solder = {}
    for part in re.findall(r"^\t\(footprint .*?^\t\)$", pcb, re.MULTILINE | re.DOTALL):
        ref = re.search(r'\(property "Reference" "([^"]+)"', part)[1]
        x, y, angle = pose(part)
        refs[ref] = [x, y, angle, field(part, "layer")[0].strip('"')]
        for pad in re.findall(
            r"^\t\t\(pad .*?^\t\t\)$", part, re.MULTILINE | re.DOTALL
        ):
            u, v, r = pose(pad)
            loc = complex(u, v) * 1j ** (angle // 90) + complex(x, y)
            assert angle % 90 == r % 90 == 0
            xy = [round(loc.real, 6), round(loc.imag, 6)]
            if "(drill " in pad:
                diam = list(map(float, field(pad, "drill")[-1:]))
                if "(drill oval" in pad:
                    diam = list(map(float, field(pad, "drill")[1:]))
                holes.append([*xy, *(diam[::-1] if r % 180 else diam), ref])
            if ref == "J2" or ref.startswith("JP"):
                w, h = map(float, field(pad, "size"))
                solder[ref + "." + pad.split('"')[1]] = [
                    *xy,
                    *((h, w) if r % 180 else (w, h)),
                ]
    return {
        "thickness": float(field(pcb, "thickness")[0]),
        "outline": list(ring.coords)[:-1],
        "holes": sorted(holes),
        "pads": solder,
    }, refs


def panel_point(x, y, scale=1):
    return (np.array([float(x), float(y)]) / scale + PANEL).round(6).tolist()


def drills(data):
    sizes = dict(re.findall(r"(T\d+)C([.\d]+)", data))
    for line in data.splitlines():
        if line in sizes:
            d = float(sizes[line])
        elif m := re.fullmatch(r"(G00|G01)?X([\d.]+)Y([\d.]+)", line):
            x, y = panel_point(m[2], m[3])
            if abs(y) > 33.5 or d < 0.6:  # coupon, tooling, mouse bites and vias
                continue
            if m[1] == "G00":
                start = x, y
            elif m[1] == "G01":
                u, v = start
                assert v == y
                yield [round((x + u) / 2, 6), y, round(abs(x - u) + d, 6), d]
            else:
                yield [x, y, d]


def factory(folder):
    with ZipFile(folder / "nano-panel.zip") as z:
        holes = sorted(
            p
            for name in ("PTH", "NPTH")
            for p in drills(z.read(f"nano-{name}.drl").decode())
        )
        lines = z.read("nano-Edge_Cuts.gbr").decode()
        assert "%FSLAX46Y46" in lines and "%MOMM" in lines
        edges = []
        for x, y, u, v in re.findall(r"X(\d+)Y(\d+)D02\*\s+X(\d+)Y(\d+)D01", lines):
            p, q = panel_point(x, y, 1e6), panel_point(u, v, 1e6)
            if max(abs(p[1]), abs(q[1])) <= 33.5:
                edges.append([p, q])
    with (folder / "CPL.csv").open() as source:
        placement = {}
        for ref, x, y, layer, rotation in list(csv.reader(source))[1:]:
            assert layer == "Bottom"
            placement[ref] = [*panel_point(x, y), float(rotation)]
    with (folder / "BOM.csv").open() as source:
        bom = {
            ref: row["LCSC Part #"]
            for row in csv.DictReader(source)
            for ref in row["Designator"].split(",")
        }
    assert placement.keys() == bom.keys()
    return {"edges": edges, "holes": holes, "placement": placement, "bom": bom}


def models(pcb, target, refs):
    subprocess.run(
        ["kicad-cli", "pcb", "export", "glb", "--no-dnp", "-o", target, pcb], check=True
    )
    scene = trimesh.load_scene(target)
    out = {}
    for ref in sorted(refs):
        if ref not in scene.graph.nodes:
            continue
        vertices = []
        for node in sorted(scene.graph.transforms.successors(ref)):
            transform, key = scene.graph[node]
            if key:
                vertices.append(
                    trimesh.transform_points(scene.geometry[key].vertices, transform)
                )
        # GLTF is Y up in metres. Keep extrema of every transformed mesh.
        xyz = np.vstack(vertices)[:, [0, 2, 1]] * [1000, -1000, 1000]
        out[ref] = np.r_[xyz.min(0), xyz.max(0)].round(5).tolist()
    return out


def extract(folder, commit):
    pcb = folder / "kicad/nano/nano.kicad_pcb"
    board, refs = substrate(pcb)
    panel = factory(folder / "pcb/jlcpcb")
    boxes = models(pcb, folder / "populated.glb", panel["placement"])
    assert panel["placement"].keys() - boxes.keys() == {"J1", "SW25", "SW26"}
    used = set(panel["placement"]) | {f"SW{i}" for i in range(1, 25)}
    return dict(
        commit=commit, **board, refs={k: refs[k] for k in used}, glb=boxes, panel=panel
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "revision",
        nargs="?",
        default=json.loads(TARGET.read_text())["commit"] if TARGET.exists() else None,
    )
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", args.revision + "^{commit}"], text=True
    ).strip()
    (ROOT / ".scratch").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT / ".scratch") as tmp:
        folder = Path(tmp)
        archive = folder / "board.tar"
        subprocess.run(
            ["git", "archive", "-o", archive, commit, "kicad", "pcb/jlcpcb"], check=True
        )
        with tarfile.open(archive) as src:
            src.extractall(folder, filter="data")
        data = extract(folder, commit)
        # Keep numeric vectors together for review.
        raw = json.dumps(data, indent=2, sort_keys=True)
        raw = (
            re.sub(r"\[[^\[\]]+\]", lambda m: json.dumps(json.loads(m[0])), raw) + "\n"
        )
        if args.verify:
            assert raw == TARGET.read_text(), "board snapshot differs"
        else:
            TARGET.write_text(raw)


if __name__ == "__main__":
    main()
