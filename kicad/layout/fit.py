# SPDX-License-Identifier: MIT
"""Replace the CAD placeholders with geometry read from the routed board."""

import tomllib
from functools import cache
from unittest.mock import patch

import landpattern as lp
import numpy as np
import v2_architecture as v
from netlist import ROOT, load
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import polygonize

PARTS = tomllib.loads((ROOT / "pcb/parts.toml").read_text())


def children(p, key):
    return [q for q in p if isinstance(q, list) and q[0] == key]


def get(p, key):
    return children(p, key)[0][1:]


@cache
def read(name="nano"):
    return lp.parse((ROOT / f"kicad/nano/{name}.kicad_pcb").read_text())


@cache
def components(name="nano"):
    return {get(p, "property")[1]: p for p in children(read(name), "footprint")}


def pose(fp):
    x, y, *a = map(float, get(fp, "at"))
    return x, -y, a[0] if a else 0


def point(fp, xy):
    x, y, angle = pose(fp)
    return lp.place(tuple(map(float, xy[:2])), (x, y), angle)


def outline(side):
    segments = []
    for line in children(read(), "gr_line"):
        if get(line, "layer") != ["Edge.Cuts"]:
            continue
        a, b = [
            (float(x), -float(y)) for x, y in [get(line, k) for k in ("start", "end")]
        ]
        if (a[0] > 0) == (side == "R"):
            segments.append([a, b])
    (poly,) = polygonize(segments)
    return orient(poly)


@cache
def plate(side):
    s = v.Spec()
    assert float(get(get(read(), "general"), "thickness")[0]) == v.PCB
    raw = (
        v.C([list(outline(side).exterior.coords)])
        .extrude(v.PCB)
        .translate((0, 0, s.base))
    )
    holes = []
    for p in components().values():
        if (pose(p)[0] > 0) != (side == "R"):
            continue
        for pad in children(p, "pad"):
            if not children(pad, "drill"):
                continue
            x, y = point(p, get(pad, "at"))
            drill = get(pad, "drill")
            if drill[0] == "oval":
                w, h = map(float, drill[1:3])
                # board() models the tool ends with a 0.005 mm flat
                holes.append(v.rect(x, y, w, h, 0, 5, w / 2 - 0.005))
            else:
                holes.append(v.cyl(x, y, float(drill[0]) / 2, 0, 5))
    expected = v.board(s, side)
    if side == "L":
        expected = v.mirrored(expected)
    actual = raw - v.union(holes)
    delta = v.volume(expected - actual) + v.volume(actual - expected)
    assert delta < 0.001, (side, delta)
    return actual


def envelope(ref, fp):
    # Courtyard bounds include toe, heel and the assembly clearance.
    x, y, _a = pose(fp)
    if ref.startswith("TP"):
        return x - 0.75, y - 0.75, x + 0.75, y + 0.75
    # Use the full land span or package maximum, whichever is larger.
    if ref.startswith("D"):
        return x - 1.4, y - 0.7, x + 1.4, y + 0.7
    if ref == "U2":
        return x - 1.875, y - 1.05, x + 1.875, y + 1.05
    corners = []
    for q in children(fp, "fp_line") + children(fp, "fp_rect"):
        if get(q, "layer") == ["B.CrtYd"]:
            corners.extend(point(fp, get(q, k)) for k in ("start", "end"))
    xs, ys = zip(*corners)
    return min(xs), min(ys), max(xs), max(ys)


def swept():
    # bow(y) is monotone in offset. Include the wider production strands.
    y = np.linspace(-21, 24.25, 181)
    paths = []
    for angle, dx in [(0, -2.45), (180, 2.45)]:
        x = v.STEM_X + v.Flex(v.Spec(), angle).bow(y) + dx
        paths.append(list(zip(x, y)))
    return (
        Polygon(paths[0] + paths[1][::-1])
        .buffer(0.501)
        .union(box(0, 23.75, 15, 30.25))
        .union(box(8, 25.9, 36.5, 28.1))
        .union(box(5.75, -28.8, 12.25, -20.5))
    )


@cache
def installed(s, side, travel):
    parts = {
        k: p
        for k, p in v.half(s, side, travel).items()
        if k not in ("pcb", "mcu", "regulator", "diodes", "esd", "ZIF", "USB")
        and not k.startswith("key")
    }
    parts["pcb"] = plate(side)
    keep = swept()
    for ref, fp in components().items():
        x, y, a = pose(fp)
        if (x > 0) != (side == "R"):
            continue
        if ref.startswith("H"):
            continue
        assert get(fp, "layer") == (["F.Cu"] if ref.startswith("SW") else ["B.Cu"])
        if ref.startswith("SW"):
            assert a == 0
            pegs = [
                (
                    *lp.place(tuple(map(float, get(p, "at"))), (0, 0)),
                    float(get(p, "drill")[0]) / 2 - 0.02,
                )
                for p in children(fp, "pad")
                if children(p, "drill")
            ]
            parts[ref] = v.switch(s, travel, pegs).translate((x, y, 0))
        elif ref == "J1":
            assert (x, y, a) == (v.USB_X, v.MOUTH, 0)
            parts[ref] = v.usb(s)
        elif ref.startswith("J") and not ref.startswith("JP"):
            assert (abs(x), y, a) == (v.STEM_X, v.ZIF_Y - 1.8, 0)
            parts[ref] = v.zif(s) if x > 0 else v.mirrored(v.zif(s))
        else:
            x0, y0, x1, y1 = envelope(ref, fp)
            assert not keep.intersects(box(abs(x0), y0, abs(x1), y1)), ref
            h = PARTS[load().comps[ref]["Part"]].get("height", 0) + 0.1
            parts[ref] = v.box(x0, y0, s.base - h, x1, y1, s.base)
    return parts


def assembly(process, opening, travel):
    s = v.Spec(process)
    # Use the wider production strips with the conservative 0.10 mm film
    # envelope. The reinforced ends are centred in the FH34 contact slots.
    with patch.object(v, "STRAND_W", 0.90):
        parts = v.assembly(s, opening, halves=[installed(s, k, travel) for k in "RL"])
    z = s.base - v.ZIF_H / 2
    end = v.rect(v.STEM_X, v.ZIF_Y - 2.3 + 1.25, v.FPC_W, 2.5, z - 0.1475, z + 0.1475)
    parts["fpc"] += end + v.turn(v.mirrored(end), s, opening)
    return parts


def check(process, opening, travel):
    parts = assembly(process, opening, travel)
    hits = list(v.collisions(parts, 0))
    total = sum(vol for _, _, vol in hits)
    assert total < 1e-3, (process, opening, travel, hits)
    return total


if __name__ == "__main__":
    for process in ("cnc", "print"):
        for travel in (0, 1.8):
            for opening in v.ANGLES:
                print(
                    process,
                    travel,
                    opening,
                    f"{check(process, opening, travel):.6f} mm³",
                    flush=True,
                )
