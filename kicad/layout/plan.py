# SPDX-License-Identifier: MIT
"""Place components in Step 1 axes, before the bottom flip and final rotation."""

import json
from pathlib import Path

import step1_architecture as a
from netlist import load
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

s = a.Stack()
e = a.electronics(s)


def centre(shape):
    x, y, _, X, Y, _ = shape.bounding_box()
    return [(x + X) / 2, (y + Y) / 2]


def section(shape, z):
    return [Polygon(q) for q in shape.slice(z).to_polygons()]


board = max(section(a.keyboard(s)["main"], s.base + 0.4), key=lambda p: p.area)
slide = unary_union(section(e["slide"], s.base + 0.2)).bounds
pos = {f"SW{i}": [x, y, 0] for i, (x, y) in enumerate(a.SEATS, 1)}
pos.update({f"H{i}": [x, y, 0] for i, (x, y) in enumerate(a.PCB_SCREWS, 1)})
pos.update(
    J1=[a.MOUTH, centre(e["USB"])[1], 90],
    J2=[centre(e["BAT+"])[0], (centre(e["BAT+"])[1] + centre(e["BAT-"])[1]) / 2, 0],
    J3=centre(e["SWD"]) + [0],
    U1=centre(e["Raytac"]) + [-90],
    D25=centre(e["LED"]) + [0],
    U5=centre(e["Hall"]) + [90],
    SW25=centre(e["reset"]) + [0],
    SW26=[(slide[0] + slide[2]) / 2, (slide[1] + slide[3]) / 2, 90],
)
pos.update(
    F1=(82.72, 1.45, 180),
    Q1=(87.25, 1.3, 0),
    Q2=(91.42, -0.85, 180),
    Q3=(85.95, -2.4, 180),
    R13=(90.65, 2.05, 180),
    R14=(88.75, -3.45, -90),
    JP4=(90.7, 4.8, -90),
    U2=(82.95, 7.55, 180),
    C1=(83.6, 4.75, 0),
    C2=(79.15, 7.75, 0),
    R5=(85.8, 9.45, -90),
    R7=(80.5, 5.05, 0),
    U3=(96.9, 20.5, 0),
    C5=(96.1, 17.85, 90),
    R9=(99.3, 20.5, 90),
    R8=(100.25, 24, 90),
    JP3=(92.5, 18.7, 180),
    U4=(91.6, 12.75, 0),
    C6=(88.5, 12.35, 90),
    C7=(94.65, 11.45, 90),
    U6=(96.35, 0, 0),
    R1=(98.7, 2.9, 0),
    R2=(98.7, -2.9, 0),
    R15=(92.05, -17.4, 90),
    R16=(93.35, -17.4, 90),
    C3=(89.05, -19.65, -90),
    R3=(89.15, -16.2, 90),
    R4=(87.2, -20, 90),
    C4=(102.65, -9.6, 0),
    C8=(88.55, -22.85, 0),
    R10=(88.65, -24.85, 180),
    R11=(88.65, -26.05, 0),
    Y1=(88, -30.35, 180),
    C9=(89.19, -28.18, 0),
    C10=(86.48, -27.42, 90),
    R17=(83.05, -3.8, 180),
    R18=(83.65, -7.45, 180),
    D26=(99.4, -13.35, 180),
    R12=(99.4, -11.55, 0),
    TP1=(96.6, 5.6, 0),
    TP7=(93.6, 5.6, 0),
    TP6=(86.55, -14.2, 0),
    TP8=(83.55, -14.2, 0),
    TP2=(90, 8.55, 0),
    TP3=(95.9, 14.55, 0),
    TP4=(98.8, 15.4, 0),
    TP5=(85.55, 12.55, 0),
)
for i in range(24):
    row, col = divmod(i, 6)
    pos[f"D{i + 1}"] = (11 + 13 * col, [30.75, 24.75, -24.75, -30.75][row], 180)
out = Path(".scratch/a2")
out.mkdir(exist_ok=True, parents=True)
n = load()
assert set(pos) == set(n.comps)
rib = section(a.housing(s)["body"], s.base - 0.01)
# Round outwards so the chords of the polygons also clear the metal.
contacts = unary_union([p for p in rib if p.intersects(board)]).intersection(board)
contacts = contacts.buffer(0.303, quad_segs=16)
heads = [Point(q).buffer(1.405, quad_segs=24) for q in a.PCB_SCREWS]
(out / "data.json").write_text(
    json.dumps(
        [
            list(board.simplify(0.00001).exterior.coords),
            pos,
            n.comps,
            {k: sorted(v) for k, v in n.nets.items()},
            a.ANT,
            [list(p.exterior.coords) for p in contacts.geoms],
            a.PCB,
            [list(p.exterior.coords) for p in heads],
        ]
    )
)
