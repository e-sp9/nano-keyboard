# SPDX-License-Identifier: MIT
"""Which contact of J2 meets which contact of J3, worked out from the shape.

Nothing here assumes the answer. The ribbon and both boards come from
cad/v2_architecture.py, the contacts from the footprint file, the nets from
the schematic. pinmap.toml is only compared with the result.
"""

import tomllib
from itertools import pairwise

import circuit
import landpattern as lp
import numpy as np
import pytest
import v2_architecture as v
from nano import box
from netlist import ROOT, load

N = load()
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
FPC = PINMAP["fpc"]
CORES = range(v.CORES)
S = v.Spec()
FOOTPRINT = N.comps[FPC["connector_right"]]["footprint"]
PITCH = v.FPC_W / (v.CORES + 1)  # one pitch from the outer cores to the edges


def core_x(k):
    """Core k in the tail of the right half. Core 0 is nearest the seam."""
    return v.STEM_X + PITCH * (k - (v.CORES - 1) / 2)


def core_y(k):
    """The same core where the ribbon crosses the seam. The inner corner of
    the U stays the inner corner, so the core nearest the seam in the tail is
    the core nearest the front in the crossing band."""
    return v.FPC_Y + PITCH * (k - (v.CORES - 1) / 2)


def centre(solid):
    b = solid.bounding_box()
    return tuple((b[i] + b[i + 3]) / 2 for i in range(3))


def test_core_positions_are_the_ones_in_the_pin_map():
    assert v.CORES == len(FPC["cores"]) == 10 and PITCH == FPC["pitch"] == 0.5
    assert core_x(0) == FPC["core0_x"] == 6.75 and core_x(9) == 11.25
    assert v.STRANDS * 2 == v.CORES and v.STRANDS == FPC["strands"]


def test_cores_do_not_cross_on_the_way():
    """One copper layer: each core is an L in the plane of the ribbon, so the
    order has to hold at the corner."""
    path = {
        k: [(0.0, core_y(k)), (core_x(k), core_y(k)), (core_x(k), v.ZIF_Y)]
        for k in CORES
    }
    for a, b in pairwise(CORES):
        inner, outer = path[a], path[b]
        # b runs outside a on both arms, so the two L shapes never meet
        assert inner[1][0] < outer[1][0] and inner[1][1] < outer[1][1]
    # every core stays inside the band of the CAD model
    ys = [core_y(k) for k in CORES]
    assert v.FPC_Y - v.FPC_W / 2 < ys[0] and ys[-1] < v.FPC_Y + v.FPC_W / 2


@pytest.mark.parametrize("opening", v.ANGLES)
def test_left_tail_is_the_mirror_image_at_every_angle(opening):
    """Fold the left half back to the table. The same core is at -x, and the
    crossing band joins it at the same y, whatever the opening angle."""
    for k in CORES:
        x = core_x(k)
        tail = box(x - 0.1, -27, 1, x + 0.1, -26, 1.1)
        crossing = box(-0.05, core_y(k) - 0.1, 1, 0.05, core_y(k) + 0.1, 1.1)
        left = v.turn(v.mirrored(tail), S, opening)
        # undo the fold in the frame of the left board
        back = left.translate((0, 0, -S.h)).rotate((0, opening - 180, 0))
        assert centre(back)[0] == pytest.approx(-x)
        # the axis is parallel to y, so folding cannot reorder the cores
        turned = v.turn(v.mirrored(crossing), S, opening)
        assert centre(turned)[1] == pytest.approx(core_y(k))
    flex = v.Flex(S, opening)
    path = flex.path
    # the band is one continuous sheet from stem to stem, symmetric about the
    # plane that halves the opening angle
    ends = path[0], path[-1]
    folded = flex.fold(np.array([ends[0]]) * [-1, 1])[0]
    assert tuple(folded) == pytest.approx(tuple(ends[1]))


def rotation():
    """The one rotation on the back that turns the mouth to the rear."""
    pads = lp.pads(FOOTPRINT)
    leads = np.mean([p.y for p in pads if p.number.isdigit()])
    tabs = np.mean([p.y for p in pads if p.number == "MP"])
    mouth = (0.0, np.sign(tabs - leads))  # FH34SRJ p.3: tabs at the mouth
    zif = v.zif(S)
    probe = box(v.STEM_X - 2, v.ZIF_Y - 1, 0, v.STEM_X + 2, v.ZIF_Y, 5)
    assert v.volume(zif ^ probe) < v.volume(probe.translate((0, -3.5, 0)) ^ zif)
    fits = [
        t
        for t in (0, 90, 180, 270)
        if lp.place(mouth, (0, 0), t, back=True)[1] == pytest.approx(1)
    ]
    assert len(fits) == 1
    return fits[0]


def contacts(side):
    """Contact number -> core, from where the pads land on this board."""
    sign = 1 if side == "R" else -1
    origin = (sign * v.STEM_X, v.ZIF_Y - 1.8)
    turn = rotation()
    found = {}
    for pad in lp.pads(FOOTPRINT):
        if pad.number == "MP":
            continue
        x, _ = lp.place((pad.x, pad.y), origin, turn, back=True)
        near = [k for k in CORES if abs(sign * core_x(k) - x) < 0.01]
        assert len(near) == 1, (side, pad)
        found[int(pad.number)] = near[0]
    assert sorted(found.values()) == list(CORES)
    return found


def test_numbers_run_in_opposite_directions():
    right, left = contacts("R"), contacts("L")
    pairs = {n: next(m for m, k in left.items() if k == right[n]) for n in right}
    assert pairs == {n: 11 - n for n in range(1, 11)}
    assert right == {n: 10 - n for n in range(1, 11)}
    assert left == {n: n - 1 for n in range(1, 11)}


def test_schematic_joins_the_same_core_on_both_boards():
    right, left = contacts("R"), contacts("L")
    j2, j3 = FPC["connector_right"], FPC["connector_left"]
    for n, k in right.items():
        net = FPC["cores"][k]
        # J2 -> its own series resistor -> the net of the MCU
        fpc = N.net(j2, n)
        (series,) = [ref for ref, _ in N.on(fpc) if ref != j2]
        assert N.comps[series]["value"] == "1k" and series == f"R{10 + n}"
        assert FPC["series_ohms"] == circuit.R_SERIES == 1000
        ends = {N.net(series, 1), N.net(series, 2)}
        assert ends == {fpc, net} and len(N.on(fpc)) == 2
        # J3 -> the row or column of the left board
        (m,) = [m for m, core in left.items() if core == k]
        want = f"L_{net}" if net.startswith("ROW") else f"L_{net[1:]}"
        assert N.net(j3, m) == want, (n, m, k)


def test_both_connectors_accept_the_same_contact_side():
    """Both hang under their board and the ribbon is never turned over, so the
    copper faces the board on both sides. FH34SRJ also has contacts above and
    below the ribbon."""
    sheet = box(1, 0, 1.0, 2, 1, 1.1) + box(1, 0, 1.1, 1.2, 0.2, 1.3)  # mark on top
    left = v.turn(v.mirrored(sheet), S, 180)
    mark = left ^ box(-3, -1, 1.15, 0, 2, 2)
    assert v.volume(mark) > 0  # still on top once the left half lies flat
    assert N.comps["J2"]["footprint"] == N.comps["J3"]["footprint"]


def test_left_half_is_passive():
    """No supply reaches the left board, so a ribbon fault cannot short one."""
    cores = {N.net("J2", n) for n in range(1, 11)}
    assert not cores & {"GND", "+3V3", "VBUS", "VBUS_F", "+1V1"}
    left = [
        r for r in N.comps if r.startswith(("SW1", "D1")) and len(r.lstrip("SWD")) == 3
    ]
    assert len(left) == 48
    for ref in left:
        for pin in ("1", "2"):
            assert N.net(ref, pin) not in ("GND", "+3V3", "VBUS", "VBUS_F")


def test_two_cores_per_strand_need_a_wider_strand():
    """JLCPCB's flexible board rules do not hold two cores in 0.80 mm. The
    numbers behind the report in DESIGN.md."""
    assert circuit.strand() == pytest.approx(0.867, abs=1e-3)
    assert circuit.strand() > v.STRAND_W == 0.80
    assert circuit.strand_edge(v.STRAND_W) == pytest.approx(0.267, abs=1e-3)
    assert circuit.strand_edge(v.STRAND_W) < circuit.FLEX_EDGE
    # 0.90 strands with 0.10 slits keep the pitch of 1.0 and the 5.0 envelope
    assert circuit.strand_edge(0.90) == pytest.approx(0.317, abs=1e-3)
    assert 0.90 + 0.10 == pytest.approx(v.STRAND_P)
