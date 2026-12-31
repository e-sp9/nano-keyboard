# SPDX-License-Identifier: MIT
"""The project footprints against the board of cad/v2_architecture.py.

The numbers come from the .kicad_mod files as KiCad loads them and land in the
CAD frame through landpattern.place(). Nothing here imports the generator.
"""

import landpattern as lp
import pytest
import v2_architecture as v
from nano import box
from netlist import load

N = load()
S = v.Spec()
TOL = 0.01 + 1e-9
MOUTH = (v.USB_X, v.MOUTH)
EDGE = v.TONGUE[2]  # rear edge of the board


def usb():
    return lp.pads(N.comps["J1"]["footprint"])


def usb_at(x, y):
    """The origin is the mouth, and the mouth faces the rear on the back side."""
    return lp.place((x, y), MOUTH, 180, back=True)


def test_usb_tab_slots_match_the_board_cut_outs():
    slots = [p for p in usb() if p.kind == "thru_hole"]
    want = sorted(v.usb_slots(S))
    got = sorted((*usb_at(p.x, p.y), *p.drill) for p in slots)
    assert len(got) == len(want) == 4
    for a, b in zip(got, want, strict=True):
        assert a == pytest.approx(b, abs=TOL)
    # and in the solid itself: a peg of the slot size less 0.02 passes free
    board = v.board(S, "R")
    for x, y, w, h in got:
        w, h = w - 0.02, h - 0.02
        r = w / 2 - 0.001
        peg = v.rect(x, y, w, h, 0, 9, r)
        assert v.volume(peg ^ board) == pytest.approx(0, abs=1e-6)


def test_usb_cut_out_matches_the_drawing_layer():
    text = lp.parse(lp.find(N.comps["J1"]["footprint"]).read_text())
    lines = [
        {p[0]: p[1:] for p in item[1:]}
        for item in text
        if isinstance(item, list) and item[0] == "fp_line"
    ]
    cut = [d for d in lines if d["layer"] == ["Dwgs.User"]]
    points = [usb_at(*map(float, d[end])) for d in cut for end in ("start", "end")]
    xs, ys = zip(*points, strict=True)
    # the model cuts 4.62 to each side and 6.70 deep from the mouth
    assert (min(xs), max(xs)) == pytest.approx((v.USB_X - 4.62, v.USB_X + 4.62))
    assert min(ys) == pytest.approx(v.MOUTH - 6.70, abs=TOL)
    assert max(ys) == pytest.approx(EDGE, abs=TOL)
    hole = box(min(xs) + TOL, min(ys) + TOL, 0, max(xs) - TOL, max(ys) + 1, 9)
    assert v.volume(hole ^ v.board(S, "R")) == pytest.approx(0, abs=1e-6)


def test_usb_contacts_sit_on_the_board_behind_the_cut_out():
    board = v.board(S, "R")
    for p in usb():
        if p.kind != "smd":
            continue
        x, y = usb_at(p.x, p.y)
        pad = box(x - p.w / 2, y - p.h / 2, 0, x + p.w / 2, y + p.h / 2, 9)
        assert v.volume(pad ^ board) == pytest.approx(p.w * p.h * v.PCB), p.number
        assert y + p.h / 2 < v.MOUTH - 6.70  # clear of the cut-out


def test_usb_tab_ring_keeps_its_distance_from_the_edge():
    """0.10 of ring at the rear end of the outer slots, 0.25 elsewhere."""
    gaps = []
    for p in usb():
        if p.kind != "thru_hole":
            continue
        _, y = usb_at(p.x, p.y)
        dy = p.offset[1]  # counted downward, which is to the rear here
        top = y + dy + p.h / 2
        gaps.append(EDGE - top)
        ring = (p.w - p.drill[0]) / 2
        assert ring == pytest.approx(0.25)
        ends = sorted((top - (y + p.drill[1] / 2), y - p.drill[1] / 2 - (top - p.h)))
        assert ends[1] == pytest.approx(0.25)
        assert ends[0] == pytest.approx(0.10 if gaps[-1] < 1 else 0.25)
    # JLCPCB: copper at least 0.20 from a routed edge
    assert min(gaps) == pytest.approx(0.20)


def test_usb_tab_rings_are_masked_under_the_switch_and_the_groove():
    """Solder may not stand on the switch side: the frame of SW5 lies on it and
    the groove of the case is 0.05 above it."""
    rings = [p for p in usb() if p.kind == "thru_hole"]
    # drawn from the mounting side, which is the back of the board
    assert all(
        p.layers >= {"F.Mask"} and not p.layers & {"B.Mask", "*.Mask"} for p in rings
    )
    text = lp.parse(lp.find(N.comps["J1"]["footprint"]).read_text())
    lines = [{p[0]: p[1:] for p in item[1:]} for item in text if item[0] == "fp_line"]
    got = []
    for d in lines:
        if d["layer"] != ["B.Mask"]:
            continue
        (x0, y0), (x1, y1) = (map(float, d[end]) for end in ("start", "end"))
        width = float(dict(p for p in d["stroke"] if len(p) == 2)["width"])
        assert x0 == x1
        got.append((x0, (y0 + y1) / 2, width, abs(y1 - y0) + width))
    # the opening follows the hole 0.05 outside, so no mask ink runs into it
    want = [(p.x, p.y, p.drill[0] + 0.1, p.drill[1] + 0.1) for p in rings]
    assert sorted(got) == [pytest.approx(w) for w in sorted(want)]
    # why: the groove holds the rear edge this tightly, right over two of the rings
    tray, _ = v.tray(S, "R")
    rear = [p for p in rings if usb_at(p.x, p.y)[1] > v.YI - 1]
    assert len(rear) == 2
    for p in rear:
        x, _ = usb_at(p.x, p.y)
        strip = (x - 0.3, v.YI + 0.05, x + 0.3, EDGE - 0.05)
        for height, hit in ((0.04, False), (0.10, True)):
            solder = box(*strip[:2], S.face + 0.001, *strip[2:], S.face + height)
            assert (v.volume(solder ^ tray) > 1e-6) is hit


def keys():
    return {
        ref: (c["footprint"], *map(float, c["Seat"].split(",")))
        for ref, c in N.comps.items()
        if ref.startswith("SW")
    }


def test_switch_holes_match_the_board_on_both_halves():
    """Every switch sits the same way round on both halves."""
    for side, sign in (("R", 1), ("L", -1)):
        board = v.board(S, side)
        if side == "L":
            board = v.mirrored(board)
        spots = {(x, y): pegs for (x, y), pegs in zip(v.seats(side), v.key_pegs(side))}
        mine = {k: d for k, d in keys().items() if d[1] * sign > 0}
        assert len(mine) == len(spots) == 24
        for ref, (footprint, x, y) in mine.items():
            holes = [p for p in lp.pads(footprint) if p.kind == "np_thru_hole"]
            pegs = spots[(x, y)]
            assert len(holes) == len(pegs), ref
            for u, w, r in pegs:
                (hole,) = [
                    p
                    for p in holes
                    if lp.place((p.x, p.y), (x, y))
                    == pytest.approx((x + u, y + w), abs=TOL)
                ]
                assert hole.drill[0] == pytest.approx(2 * (r + 0.02), abs=TOL)
                peg = v.cyl(x + u, y + w, r, 0, 9)
                assert v.volume(peg ^ board) == pytest.approx(0, abs=1e-6), ref


def test_only_the_switch_over_the_connector_loses_a_peg():
    odd = [k for k, d in keys().items() if d[0].endswith("_USB")]
    assert odd == ["SW5"]
    assert keys()["SW5"][1:] == (v.USB_X, v.USB_Y)
    full, cut = (
        lp.pads(N.comps[ref]["footprint"]) for ref in ("SW1", "SW5")
    )  # the same lands
    lands = [p for p in full if p.kind == "smd"]
    assert lands == [p for p in cut if p.kind == "smd"]
    (missing,) = {(p.x, p.y) for p in full} - {(p.x, p.y) for p in cut}
    assert missing == (5.8, -2.75)


def test_switch_lands_match_the_model():
    from step1_architecture import LANDS

    for footprint in {d[0] for d in keys().values()}:
        got = sorted(
            (*lp.place((p.x, p.y), (0, 0)), p.w, p.h)
            for p in lp.pads(footprint)
            if p.kind == "smd"
        )
        want = sorted(LANDS)
        for a, b in zip(got, want, strict=True):
            assert a == pytest.approx(b, abs=TOL)


def test_plain_holes_match_the_board():
    want = {
        "H_SCREW": (v.SCREWS, v.SPIGOT + 0.10),
        "H_LOCATE": (v.LOCATORS, 1.60),
        "H_MAGNET": (tuple((v.SHUT_X, y) for y in v.SHUT_Y), v.SHUT_D + 0.06),
    }
    for part, (spots, diameter) in want.items():
        for sign in (1, -1):
            found = {
                tuple(map(float, c["Seat"].split(","))): c["footprint"]
                for r, c in N.comps.items()
                if c["Part"] == part and float(c["Seat"].split(",")[0]) * sign > 0
            }
            assert set(found) == {(sign * x, y) for x, y in spots}, part
            for footprint in found.values():
                (hole,) = lp.pads(footprint)
                assert hole.kind == "np_thru_hole"
                assert hole.drill[0] == pytest.approx(diameter, abs=TOL)


def test_connector_pin_1_and_lands():
    """FH34SRJ catalogue p.4: 0.3 x 0.8 lands at 0.5, tabs 0.4 x 0.8."""
    pads = lp.pads(N.comps["J2"]["footprint"])
    leads = {int(p.number): p for p in pads if p.number != "MP"}
    assert sorted(leads) == list(range(1, 11))
    assert [leads[k].x for k in range(1, 11)] == pytest.approx(
        [2.25 - 0.5 * i for i in range(10)]
    )
    assert {(p.w, p.h) for p in leads.values()} == {(0.3, 0.8)}
    tabs = [p for p in pads if p.number == "MP"]
    assert sorted(p.x for p in tabs) == [-3.25, 3.25]


def test_no_via_or_hole_under_the_budget_limit():
    """Every plated hole of the project footprints is at least 0.30 across."""
    for ref, c in N.comps.items():
        for p in lp.pads(c["footprint"]):
            if p.drill:
                assert min(p.drill) >= 0.30, (ref, p.number)
