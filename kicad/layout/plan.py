# SPDX-License-Identifier: MIT
"""Placements in case coordinates. Angles are viewed from the component side."""

import json
from pathlib import Path

import v2_architecture as v
from netlist import load


def placements(n):
    pos = {}
    for ref, d in n.comps.items():
        if d.get("Seat"):
            x, y = map(float, d["Seat"].split(","))
            pos[ref] = (x, y, 0)
            if ref.startswith("SW"):
                dx = x + 3.55 if abs(x) > 10 else (16.6 if x > 0 else -16.6)
                pos["D" + ref[2:]] = (dx, y - 2.65, 0)
    pos.update(
        J1=(76.5, 35.15, 180),
        J2=(9, -27.8, 180),
        J3=(-9, -27.8, 180),
        U1=(77.1, 8.0, 0),
        U2=(81.55, 15.75, 0),
        U3=(65, 23, 180),
        U4=(76.5, 23.7, 0),
        F1=(71.5, 25.1, 270),
        C1=(68.45, 23.6, 180),
        C2=(68.45, 21.45, 180),
        C3=(62.2, 23, 90),
        R1=(79.6, 24.65, 0),
        R2=(73.5, 24.65, 90),
        R3=(76.55, 13.35, 270),
        R4=(75.45, 13.35, 270),
        R5=(77.25, 16, 270),
        R6=(75.75, 16, 270),
        C4=(82.9, 9.05, 180),
        C5=(82.9, 7.55, 180),
        C6=(76.85, 2.75, 270),
        C11=(75.75, 2.75, 270),
        C7=(71.8, 7, 0),
        C8=(71.8, 10.6, 0),
        C10=(73.25, 13.35, 90),
        C14=(74.35, 13.35, 90),
        C15=(74.2, 15.7, 90),
        C9=(77.65, 13.35, 90),
        C12=(78.75, 13.35, 90),
        C13=(79.65, 18.05, 180),
        R8=(85.4, 14.6, 0),
        R9=(85.4, 13.3, 180),
        JP1=(88.8, 14.5, 180),
        Y1=(79, -0.25, 180),
        R7=(78.9, 2.75, 0),
        C16=(75.5, 0.55, 0),
        C17=(82.5, -1.1, 180),
        R10=(74.65, 2.75, 270),
        JP2=(72.2, 1.05, 0),
        TP1=(72, 21.1, 0),
        TP2=(68.65, 28.6, 0),
        TP3=(60, 22.5, 0),
        TP4=(71.8, 16.8, 0),
        TP5=(60, 27, 0),
        TP6=(88.8, 10.3, 0),
        TP7=(75.55, -3, 0),
        TP8=(72.55, -3, 0),
        D4=(63.05, 19.7, 0),
        D10=(62, 5.85, 0),
        D5=(82.1, 21.5, 0),
        D11=(85.1, 6, 0),
    )
    for i in range(10):
        pos[f"R{11 + i}"] = (64.85, -4.5 + i * 1.2, 180)
    assert set(pos) == set(n.comps)
    return pos


def outline(side):
    b = v.board(v.Spec(), side).project()
    return [
        [round(x, 6), round(y, 6)]
        for x, y in max(b.to_polygons(), key=lambda a: abs(v.C([a]).area()))
    ]


if __name__ == "__main__":
    n = load()
    Path(".scratch/a2/data.json").write_text(
        json.dumps(
            [
                [outline(s) for s in "RL"],
                placements(n),
                n.comps,
                {k: sorted(ns) for k, ns in n.nets.items()},
            ]
        )
    )
