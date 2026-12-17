# SPDX-License-Identifier: MIT
"""Independent board readback and conservative underside envelopes in Step 1 axes."""

import json
import os
import subprocess
from functools import cache
from itertools import combinations
from pathlib import Path

import step1_architecture as a
from netlist import ROOT, kicad_cli, load

PCB = ROOT / "kicad/nano/nano.kicad_pcb"


@cache
def read(path=PCB):
    py = os.getenv(
        "KICAD_PYTHON",
        Path(kicad_cli()).resolve().parents[1]
        / "Frameworks/Python.framework/Versions/Current/bin/python3",
    )
    return json.loads(
        subprocess.run(
            [py, ROOT / "kicad/layout/inspect_pcb.py", path],
            check=True,
            capture_output=True,
        ).stdout
    )


def fitted(s):
    """Use fixed case solids and reposition discrete parts from PCB readback."""
    orig = a.electronics(s)
    fixed = {
        "J1": "USB",
        "SW25": "reset",
        "SW26": "slide",
        "U1": "Raytac",
        "U5": "Hall",
        "D25": "LED",
    }
    solids = {ref: orig[key] for ref, key in fixed.items()}
    solids.update({r: orig[r] for r in ["BAT+", "BAT-", "TS"]})
    fixed_height = {
        "U2": (3.2, 3.1, 1.45),
        "U3": (2.5, 2.3, 1.1),
        "U4": (3.2, 3.1, 1.4),
        "U6": (3.2, 3.1, 1.45),
        "Y1": (3.3, 1.6, 0.95),
        "F1": (3.4, 1.8, 0.6),
        "D26": (1.7, 0.9, 0.65),
    }
    b = s.base
    data = read()
    ntc = next(p for p in data["pads"] if p["r"] == "J2" and p["k"] == "4")
    solids["NTC-"] = a.rect(*ntc["xy"], 1, 1, b - 1.3, b)
    for r, (x, y, angle, l) in data["fps"].items():
        if not l or r in fixed or r in ("J2", "J3"):
            continue
        if r in fixed_height:
            w, d, h = fixed_height[r]
        elif r.startswith("TP"):
            w, d, h = 1, 1, 0.05
        elif r.startswith("JP"):
            w, d, h = 2.3, 1.5, 1.3
        elif r.startswith("D"):
            w, d, h = 1.7, 0.9, 0.8
        elif r.startswith("Q"):
            w, d, h = 3.1, 3.1, 1.3
        else:
            f = load().comps[r]["footprint"]
            w, d, h = next(
                v
                for k, v in [
                    ("0805", (2.2, 1.45, 1.4)),
                    ("0603", (1.8, 1, 0.95)),
                    ("0402", (1.1, 0.6, 0.6)),
                ]
                if k in f
            )
        if angle % 180:
            w, d = d, w
        solids[r] = a.rect(x, y, w, d, b - h, b)
    return solids


def clearance(s, h=None):
    h = h or a.housing(s)
    parts = fitted(s)
    board = a.keyboard(s)["main"]
    bottom = a.box(0, -a.D, 0, a.W, a.D, a.FLOOR)
    ribs = h["body"].trim_by_plane((0, 0, 1), 1.101)
    feet = a.union([a.cyl(x, y, 3.45, a.FLOOR, 1.1) for x, y in a.FEET])
    other = {"floor": bottom, "rib/boss": ribs, "feet": feet, "cover": h["endcap"]}
    for r, m in parts.items():
        for k, v in other.items():
            assert a.volume(m ^ v) < 1e-7, (r, k)
        assert a.volume(m ^ h["body"]) < 1e-7, r
        assert a.volume(m ^ board) < 1e-7, r
    for (r, u), (t, v) in combinations(parts.items(), 2):
        assert a.volume(u ^ v) < 1e-7, (r, t)
    return {
        k: min((v.min_gap(u, 10), r) for r, u in parts.items())
        for k, v in other.items()
    } | {"usb-opening": (parts["J1"].min_gap(h["endcap"], 1), "J1")}


if __name__ == "__main__":
    for cell in (2, 3):
        print(cell, clearance(a.Stack(cell)))
