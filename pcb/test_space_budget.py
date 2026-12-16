# SPDX-License-Identifier: MIT
"""Back-side area and height left for the parts this step adds, from the Step 1 solids."""

from collections import Counter

import pytest
import step1_architecture as a
from netlist import load
from shapely.geometry import Point, box
from shapely.ops import unary_union

N = load()
GAP = 0.25  # courtyard clearance around every body
# courtyard areas in mm^2 of the additions that have no Step 1 placeholder
ADDED = {"TP": 1.5 * 1.5, "JP": 3.3 * 2.0, "D26": 3.0 * 1.5}
TALLEST_SMALL_PART = 1.55  # reset switch in the Step 1 model
CAP_0603_MAX = 0.9  # Samsung CL10A, thickness 0.8 + 0.1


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


@pytest.mark.parametrize("cell", [2, 3])
def test_added_parts_fit_beside_the_step1_placement(cell):
    s = a.Stack(cell)
    free, parts = free_back_side(s)
    electronics = free.intersection(box(77.2 + GAP, -33.5, a.EDGE, 33.5))
    need = 6 * ADDED["TP"] + 3 * ADDED["JP"] + ADDED["D26"]
    assert need == pytest.approx(37.8)
    assert round(electronics.area) == 1254 and round(free.area) == 3389
    assert electronics.area > 20 * need
    # shrinking every free patch by 1 mm on all sides still leaves room
    assert round(electronics.buffer(-1.0).area) == 676 > 10 * need
    # Step 1 already reserved bodies for every other part type in the schematic
    kinds = Counter(k.rstrip("0123456789") for k in parts)
    assert kinds["D"] == 24 and kinds["RC"] == 24
    passives = len(N.refs("R")) + len(N.refs("C"))
    assert passives == 22 <= kinds["RC"]
    for name in (
        "BQ21040",
        "SiP32431",
        "XC6206",
        "USBLC6",
        "AO3401A",
        "fuse",
        "NTC",
        "LED",
    ):
        assert name in parts
    assert {"crystal", "Hall", "slide", "reset", "SWD", "Raytac", "USB"} <= set(parts)


@pytest.mark.parametrize("cell", [2, 3])
def test_height_limit_under_the_board(cell):
    s = a.Stack(cell)
    under = s.base - a.FLOOR  # board underside to the floor
    assert under == pytest.approx(cell + 0.52)
    over_foot_boss = s.base - 1.1  # the floor rises to 1.10 over the four feet
    limit = over_foot_boss - 0.3
    assert limit == pytest.approx(cell - 0.08)
    assert max(TALLEST_SMALL_PART, CAP_0603_MAX) <= limit
    parts = a.electronics(s)
    heights = {
        k: s.base - v.bounding_box()[2]
        for k, v in parts.items()
        if k not in ("pack", "liner", "insulation", "USB", "Raytac")
    }
    assert max(heights.values()) == pytest.approx(TALLEST_SMALL_PART)
    assert s.base - parts["Raytac"].bounding_box()[2] == pytest.approx(2.25)
    assert under - 2.25 == pytest.approx(cell - 1.73)  # 0.27 under the module at 2 mm
