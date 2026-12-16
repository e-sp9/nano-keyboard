# SPDX-License-Identifier: MIT
"""Back-side area and height left for the parts this step adds, from the Step 1 solids."""

from collections import Counter

import circuit as c
import pytest
import step1_architecture as a
from netlist import load
from shapely.geometry import Point, box
from shapely.ops import unary_union

N = load()
GAP = 0.25  # courtyard clearance around every body
# courtyard areas in mm^2 of the additions that have no Step 1 placeholder,
# from the KiCad 10.0.8 footprints
ADDED = {
    "TP": 1.5 * 1.5,
    "JP": 3.3 * 2.5,
    "D26": 3.0 * 1.5,
    "SOT-23": 3.86 * 3.40,
    "0402": 1.86 * 0.94,
    "0805": 3.40 * 1.96,
}
RC_SEAT = 2.4 * 1.55  # one resistor or capacitor place in the Step 1 model
TALLEST_SMALL_PART = 1.55  # reset switch in the Step 1 model
SOT23_MAX = 1.3  # the height Step 1 gave the AO3401A, used for Q2 and Q3 too


def bounds(solid):
    x0, y0, _, x1, y1, _ = solid.bounding_box()
    return box(x0, y0, x1, y1)


def free_back_side(s):
    """Board area with nothing under it: no rib, boss, battery, hole or modelled part."""
    board = box(0.85, -33.5, a.EDGE, 33.5)
    blocked = [
        a_box(*a.BAY[:2], 59.4, 45.4),  # battery bay and the seat ring around it
        box(0, -33.5, 2.4, 33.5),  # centre rib
        box(a.ANT[0], a.ANT[1], a.ANT[3], a.ANT[4]),  # antenna keep-out
        box(a.MOUTH - 6.7 - 1.1, -6.3, a.EDGE, 6.3),  # USB cut-out, leads and slots
    ]
    blocked += [Point(x, y).buffer(1.55 + GAP) for x, y in a.PCB_SCREWS]
    for x, y in a.SEATS:
        blocked += [Point(x + u, y + v).buffer(r + 0.3) for u, v, r in a.PEG]
    parts = a.electronics(s)
    for name in ("pack", "liner", "insulation"):
        del parts[name]
    blocked += [bounds(v).buffer(GAP) for v in parts.values()]
    return board.difference(unary_union(blocked)), parts


def a_box(x, y, w, d):
    return box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)


def added_area():
    """Courtyard area in mm^2 the schematic needs beyond the Step 1 placeholders."""
    count = Counter(k.rstrip("0123456789") for k in N.comps)
    passives = count["R"] + count["C"]
    need = {
        "TP": count["TP"] * ADDED["TP"],
        "JP": count["JP"] * ADDED["JP"],
        "D26": ADDED["D26"],
        # Step 1 placed one AO3401A: the two detection FETs are new
        "FET": (count["Q"] - 1) * ADDED["SOT-23"],
        # Step 1 reserved 24 places for resistors and capacitors
        "passives": (passives - 24) * ADDED["0402"],
        # C1, C2 and C3 grew from 0603 to 0805
        "0805": 3 * (ADDED["0805"] - RC_SEAT),
    }
    return need, count, passives


@pytest.mark.parametrize("cell", [2, 3])
def test_added_parts_fit_beside_the_step1_placement(cell):
    s = a.Stack(cell)
    free, parts = free_back_side(s)
    electronics = free.intersection(box(77.2 + GAP, -33.5, a.EDGE, 33.5))
    need, count, passives = added_area()
    assert (count["TP"], count["JP"], count["Q"], passives) == (8, 2, 3, 27)
    assert {k: round(v, 1) for k, v in need.items()} == {
        "TP": 18.0,
        "JP": 16.5,
        "D26": 4.5,
        "FET": 26.2,
        "passives": 5.2,
        "0805": 8.8,
    }
    total = sum(need.values())
    assert round(total, 1) == 79.3
    assert round(electronics.area) == 1254 and round(free.area) == 3389
    assert electronics.area > 15 * total
    # shrinking every free patch by 1 mm on all sides still leaves room
    assert round(electronics.buffer(-1.0).area) == 676 > 8 * total
    # Step 1 already reserved bodies for every other part type in the schematic
    kinds = Counter(k.rstrip("0123456789") for k in parts)
    assert kinds["D"] == 24 and kinds["RC"] == 24
    for name in (
        "BQ21040",
        "SiP32431",
        "XC6206",
        "USBLC6",
        "AO3401A",
        "fuse",
        "LED",
    ):
        assert name in parts
    assert {"crystal", "Hall", "slide", "reset", "SWD", "Raytac", "USB"} <= set(parts)
    # the place Step 1 kept for a board thermistor is free again
    assert "NTC" in parts and not N.refs("RT")
    for ref in ("C1", "C2", "C3"):
        assert N.comps[ref]["footprint"] == "Capacitor_SMD:C_0805_2012Metric", ref
    big = [r for r in N.refs("C") if "0805" in N.comps[r]["footprint"]]
    assert big == ["C1", "C2", "C3"]
    # JP4 open has the courtyard of the bridged one, and J2 keeps its outline with four pads
    assert N.comps["JP4"]["footprint"].startswith("Jumper:SolderJumper-2_P1.3mm_Open")


@pytest.mark.parametrize("cell", [2, 3])
def test_height_limit_under_the_board(cell):
    s = a.Stack(cell)
    under = s.base - a.FLOOR  # board underside to the floor
    assert under == pytest.approx(cell + 0.52)
    over_foot_boss = s.base - 1.1  # the floor rises to 1.10 over the four feet
    limit = over_foot_boss - 0.3
    assert limit == pytest.approx(cell - 0.08)
    # the changed and added parts: C1, C2 and C3 in 0805, Q2 and Q3 in SOT-23,
    # the rest 0402 or 0603
    changed = [c.MLCC_HEIGHT["0805"], c.MLCC_HEIGHT["0603"], SOT23_MAX]
    assert max(changed) == 1.40 <= TALLEST_SMALL_PART <= limit
    parts = a.electronics(s)
    heights = {
        k: s.base - v.bounding_box()[2]
        for k, v in parts.items()
        if k not in ("pack", "liner", "insulation", "USB", "Raytac")
    }
    assert max(heights.values()) == pytest.approx(TALLEST_SMALL_PART)
    assert s.base - parts["Raytac"].bounding_box()[2] == pytest.approx(2.25)
    assert under - 2.25 == pytest.approx(cell - 1.73)  # 0.27 under the module at 2 mm
