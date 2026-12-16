"""Nominal interference, clearances, kinematics and failure controls."""

import numpy as np
import pytest
import step1_architecture as a

EPS = 1e-7


@pytest.fixture(scope="module", params=(2, 3))
def build(request):
    s = a.Stack(request.param)
    return s, a.assembly(s)


@pytest.mark.parametrize("stroke", [0, 0.9, 1.8])
def test_assembly(build, stroke):
    s, free = build
    p = (free if stroke == 0 else a.assembly(s, stroke)) | {"pins": a.pins(s)}
    assert all(a.volume(v) > 0 for v in p.values())
    assert not list(a.overlaps(p))
    assert (
        len(p["body"].decompose())
        == len(p["main"].decompose())
        == len(p["endcap"].decompose())
        == 1
    )
    centres = []
    for i, (x, y) in enumerate(a.SEATS):
        key = p[f"PG{i:02}"]
        z = s.face + a.KEY - stroke
        assert key.bounding_box()[5] == pytest.approx(z)
        for section in (key.slice(z - 0.01), key.slice(z - 2.249)):
            # Four quarter circles, ten chords each, on an intact skirt.
            area = 16.3**2 - (4 - 20 * np.sin(np.pi / 20)) * 1.4**2
            assert section.area() == pytest.approx(area)
        assert key.bounding_box()[2] - s.base == pytest.approx(0.4)
        assert len(key.slice(s.face - 0.3).decompose()) == 2
        for shape in (key, a.opposite(key)):
            u, v, _, U, V, _ = shape.bounding_box()
            centres.append(((u + U) / 2, (v + V) / 2))
        # All six lands must be supported, including the pair by USB.
        lands = a.lands(s.face - 0.08).translate((x, y, 0))
        pegs = key.slice(s.face - 0.3)
        for u, v, r in a.PEG:
            expected = a.C.circle(r, 48).translate((x + u, y + v))
            assert (expected - pegs).area() < EPS
        assert a.volume(lands - p["main"]) < EPS
        assert a.volume(lands) == pytest.approx((4 * 4 + 2 * 1.55 * 2) * 0.07)
    assert np.allclose(
        sorted(centres),
        [(x, y) for x in np.arange(-93.5, 94, 17) for y in np.arange(-25.5, 26, 17)],
    )


def test_same_board():
    low, high = a.assembly(), a.assembly(a.Stack(3))
    for k in (
        "main",
        "USB",
        "slide",
        "Hall",
        "PG00",
        "PG11",
        "Raytac",
        "trigger",
        "pcb_screw0",
        "cap_screw0",
    ):
        m = low[k].translate((0, 0, 1))
        assert a.volume(m - high[k]) + a.volume(high[k] - m) < EPS, k


def test_pack_and_rf(build):
    s, p = build
    x, y, z, X, Y, Z = p["pack"].bounding_box()
    assert Z - z == pytest.approx(s.cell)
    assert p["pack"].min_gap(p["insulation"], 1) == pytest.approx(0.37)
    clearance = a.box(x - 0.5, y - 0.5, z, X + 0.5, Y + 0.5, Z + 0.30)
    bay = a.rect(*a.BAY, z, s.base)
    assert p["liner"].bounding_box() == pytest.approx((19.5, -21, 0.8, 75.5, 21, 0.85))
    assert a.volume(p["pack"].translate((0, 0, -0.05)) ^ p["liner"]) == pytest.approx(
        (X - x) * (Y - y) * 0.05
    )
    zone = a.box(*a.ANT)
    assert a.volume(zone ^ p["Raytac"]) == pytest.approx(3.8 * 10.5 * 2.25)
    assert a.volume(zone ^ p["endcap"]) > 0
    for k, v in p.items():
        if k != "pack":
            assert a.volume(v ^ clearance) < EPS, k
        if k not in ("pack", "insulation"):
            assert a.volume(v ^ bay) < EPS, k
        if k not in ("main", "endcap", "Raytac"):
            assert a.volume(zone ^ v) < EPS, k
    assert zone.min_gap(p["trigger"], 30) == pytest.approx(25.0)
    for name in a.POLES:
        assert zone.min_gap(p[name], 30) >= 20
    alt = list(a.overlaps(a.assembly(s, nina=True)))
    if s.cell == 2:
        assert sum(i[2] for i in alt) == pytest.approx(0.11 * 15 * 10)
    else:
        assert not alt


def test_usb_land_loss():
    for y in (8.5, -8.5):
        pads = a.lands(0).translate((93.5, y, 0))
        for width, loss in [(105.5, 4.0), (107.6, 0.1), (107.95, 0), (a.W, 0)]:
            cut = a.usb_cut(0, width - 0.1)
            assert a.volume(cut ^ pads) / 0.07 == pytest.approx(loss)
            if loss == 0:
                assert pads.min_gap(cut, 1) == pytest.approx(width - 107.65)
        assert pads.min_gap(a.usb_cut(0), 1) == pytest.approx(0.35)


def test_usb_on_desk(build):
    s, p = build
    desk = a.box(0, -40, -5, 135, 40, -a.FOOT)
    assert a.volume(p["endcap"] ^ a.box(101, -4, 0, a.W, 4, 0.8)) == pytest.approx(
        (a.W - 101) * 8 * 0.8
    )
    assert a.volume(desk ^ a.cable(s, 5)) < EPS
    fat = a.cable(s, 6.5)
    assert (a.volume(desk ^ fat) > EPS) == (s.cell == 2)
    assert a.volume(desk.translate((0, 0, -0.7)) ^ fat) < EPS
    for opening in (
        a.box(a.EDGE, -6.9, s.base - 2.4, 109, 6.9, s.face + 0.1),
        a.box(a.EDGE, 22.25, s.base - 1.55, 109, 25.75, s.base),
    ):
        assert a.volume(p["endcap"] ^ opening) < EPS


def test_closed_alignment(build):
    s, p = build
    bounds = np.array([v.bounding_box() for v in p.values()])
    closed = np.array([a.fold(v, 0, s.h, 180).bounding_box() for v in p.values()])
    assert np.allclose(bounds[:, 3:].max(axis=0), [108.0, 38.2, s.h + 1.7])
    assert closed[:, 5].max() - bounds[:, 2].min() == pytest.approx(13.6 + 2 * s.cell)
    assert closed[:, 3].max() - closed[:, 0].min() == pytest.approx(109.7)

    def centre(obj):
        lo, hi = np.array(obj.bounding_box()).reshape(2, 3)
        return (lo + hi) / 2

    trigger = centre(p["trigger"])
    sensor = centre(p["Hall"])
    assert (sensor[1], trigger[1]) == (-12, 12)
    assert np.allclose(
        centre(a.fold(p["trigger"], 0, s.h, 180))[:2], centre(a.opposite(p["Hall"]))[:2]
    )
    for name, t in (("open", 0), ("close", 180)):
        for i in (0, 1):
            own = name + str(i)
            other = name + str(1 - i)
            assert a.POLES[own] == ("N" if centre(p[own])[1] > 0 else "S")
            assert a.POLES[own] != a.POLES[other]
            assert np.allclose(
                centre(a.fold(p[own], 0, s.h, t))[1], centre(a.opposite(p[other]))[1]
            )
        gap = a.fold(p[name + "0"], 0, s.h, t).min_gap(a.opposite(p[name + "1"]), 1)
        assert gap == pytest.approx(0.1)


def test_h1(build):
    s, p = build
    j = a.PRODUCTION
    assert (a.R - a.BORE) * np.cos(np.pi / 64) > 0.89
    assert [b - c for c, b in j.intervals] == pytest.approx([1.10, 1.20, 1.52])
    assert j.start - p["PG00"].bounding_box()[4] == pytest.approx(0.45)
    # 74 mm deep with the same three bearings would enter the cap.
    short = a.Hinge(37, 4)
    lug = a.axis(0, s.h, a.R, short.start, short.inner)
    assert a.volume(lug ^ p["PG00"]) > EPS
    # Continuous certificate: outside the lower right quadrant there can
    # only be lugs. Their radial envelopes miss the opposite half at every Y.
    quadrant = a.box(0, -40, -1, 110, 40, s.h)

    def envelope(r):
        return a.union([a.axis(0, s.h, r, lo, hi) for lo, hi in j.intervals])

    lugs, exclusion = envelope(1.71), envelope(1.94)
    pin = a.pins(s)
    for k, v in p.items():
        assert a.volume((v - quadrant) - lugs) < EPS, k
        assert a.volume(a.opposite(v) ^ exclusion) < EPS, k
        assert a.volume(v ^ pin) < EPS, k
    rows = np.array(list(a.sweep_h1(s, p, a.ANGLES, j)))
    assert rows.shape == (721, 3)
    assert rows[:, 1:].max() < EPS
    for t in (-0.25, 180.25):
        assert a.volume(a.opposite(p["body"]) ^ a.fold(p["body"], 0, s.h, t)) > EPS


def test_h1_fit(build):
    s, p = build
    j = a.PRODUCTION
    unpressed = a.h1(s, a.housing(s)["body"], j, pressed=False)
    pin = a.pins(s)
    interference = unpressed ^ pin
    assert a.volume(interference) > EPS
    # Only the inner lug on the fork grips the pin.
    assert interference.bounding_box()[1::3] == pytest.approx(j.intervals[0])
    assert a.PIN - a.PRESS == pytest.approx(1.495)
    assert a.volume(pin ^ p["body"]) < EPS
    for i, (lo, hi) in enumerate(j.intervals):
        # Oversize gauge plugs enter the running eyes only.
        gauge = a.axis(0, s.h, 0.799, lo + 0.01, hi - 0.01)
        assert (a.volume(gauge ^ p["body"]) < EPS) == (i != 0)
        assert a.volume(a.axis(0, s.h, 0.801, lo + 0.01, hi - 0.01) ^ p["body"]) > EPS


@pytest.mark.parametrize("direction", [-1, 1])
def test_axial_stops(build, direction):
    s, p = build
    j = a.PRODUCTION
    band = a.paired(a.box(-2, 32, 0, 3, 40, s.h + 2))
    frame = p["body"] ^ band
    # Pin travels with the fork. Test the two end pairs independently.
    fixed_pin = a.axis(0, s.h, a.PIN / 2, j.start, j.start + j.length)
    caps = a.union([p["PG00"], p["PG18"]]) ^ band
    for t in (0, 45, 90, 135, 180):
        for extra in (0, 0.01):
            shift = (0, direction * (j.gap + extra), 0)
            moving = a.fold(frame, 0, s.h, t).translate(shift)
            contact = moving ^ a.opposite(frame)
            for side in (-1, 1):
                stop = a.box(
                    -2, min(0, 40 * side), s.h - 2, 2, max(0, 40 * side), s.h + 2
                )
                assert (a.volume(contact ^ stop) > EPS) == (extra > 0)
            assert a.volume(moving ^ a.opposite(fixed_pin)) < EPS
            assert a.volume(fixed_pin.translate(shift) ^ a.opposite(frame)) < EPS
            assert a.volume(moving ^ a.opposite(caps)) < EPS
            assert (
                a.volume(a.fold(caps, 0, s.h, t).translate(shift) ^ a.opposite(frame))
                < EPS
            )


def test_fasteners_and_access(build):
    s, p = build
    keys = [v for k, v in a.keyboard(s, a.TRAVEL).items() if k.startswith("PG")]
    for name, locations, seat in (
        ("pcb_screw", a.PCB_SCREWS, s.face),
        ("cap_screw", a.CAP_SCREWS, s.h - a.RECESS),
    ):
        for i, (x, y) in enumerate(locations):
            screw = p[name + str(i)]
            assert screw.bounding_box() == pytest.approx(
                (x - 0.90, y - 0.90, seat - 2.5, x + 0.90, y + 0.90, seat + 0.5)
            )
            assert seat - 2.5 - 0.6 >= a.FLOOR
            assert a.volume(a.cyl(x, y, 0.59, 0, seat - 3.1) - p["body"]) < EPS
            assert a.volume(a.blind(x, y, seat) ^ p["body"]) < EPS
            # All round the thread the 1.5 mm engagement has metal support.
            wall = a.cyl(x, y, 1.41, seat - 2.5, seat - 1) - a.cyl(
                x, y, 0.61, seat - 2.6, seat
            )
            assert a.volume(wall - p["body"]) < EPS
            # Both the PCB and the cover must be clamped between head and
            # shoulder, not just free of intersections in the nominal pose.
            piece = p["main" if name == "pcb_screw" else "endcap"]
            assert a.volume(piece.translate((0, 0, 0.01)) ^ screw) > EPS
            support = a.cyl(x, y, 0.88, seat - 1, seat) - a.cyl(
                x, y, 0.72, seat - 1.1, seat + 0.1
            )
            assert a.volume(support - piece) < EPS
            driver = a.cyl(x, y, 1.0, seat + 0.01, s.h + 5)
            assert a.volume(driver ^ p["endcap"]) < EPS
            assert all(a.volume(driver ^ k) < EPS for k in keys)
            if name == "pcb_screw":
                assert min(k.min_gap(screw, 1) for k in keys) == pytest.approx(
                    0.17487, abs=1e-5
                )
            else:
                assert s.h - screw.bounding_box()[5] == pytest.approx(0.15)
    assert (
        min(v.bounding_box()[2] for k, v in p.items() if not k.startswith("foot")) == 0
    )


def test_service_path(build):
    s, p = build
    # Opposing stops receive connector loads after 0.05 mm in either direction.
    for k, d in (("endcap", 1), ("body", -1)):
        for dx in (0.05, 0.06):
            board = p["main"].translate((d * dx, 0, 0))
            assert (a.volume(board ^ p[k]) > EPS) == (dx > 0.05)
    cap = p["endcap"] + p["trigger"]
    mounted = {**a.keyboard(s), **a.electronics(s)}
    for k in ("pack", "liner"):
        del mounted[k]
    # Remove the cover first, then lift the board with its underside parts.
    assert a.volume(p["main"].translate((0, 0, 1)) ^ cap) > EPS
    for dx in np.arange(0.25, 14.25, 0.25):
        moving = cap.translate((dx, 0, 0))
        for k, v in (mounted | {"body": p["body"]}).items():
            if v.bounding_box()[3] >= a.JOIN:
                assert a.volume(v ^ moving) < EPS, k
    for dz in np.arange(0.25, 12.25, 0.25):
        for k, v in mounted.items():
            assert a.volume(v.translate((0, 0, dz)) ^ p["body"]) < EPS, k


def test_measured_pack():
    s = a.Stack(2, extra=0.42)
    parts = a.assembly(s)
    assert s.h == pytest.approx(9.12)
    assert parts["pack"].min_gap(parts["insulation"], 1) == pytest.approx(0.37)
    assert not list(a.overlaps(parts))
    assert (
        a.volume(parts["main"] - a.keyboard(a.Stack())["main"].translate((0, 0, 0.42)))
        < EPS
    )


def test_h2_failure(build):
    s, p = build
    f, pin, link = a.h2(s)
    assert not list(a.overlaps(p | {"body": f, "pin": pin, "link": link}))
    rows = np.array(list(a.sweep_h2(s, a.ANGLES)))
    assert rows[:, 2].max() < EPS
    assert rows[[0, -1], 1].max() < EPS
    assert np.all(rows[1:-1, 1] > EPS)
    peak = rows[rows[:, 1].argmax()]
    opening, volume = (86.5, 269.018) if s.cell == 2 else (88, 354.742)
    assert 180 - peak[0] == opening
    assert peak[1] == pytest.approx(volume, abs=0.001)
    assert rows[395, 1] == pytest.approx(
        267.767 if s.cell == 2 else 351.820, abs=0.001
    )  # 81.25 degrees open
    assert a.volume(a.double_pivot(f, s, 90) ^ a.opposite(f)) > 0
    assert a.volume(a.double_pivot(p["PG00"], s, 90) ^ a.opposite(p["PG18"])) > 0


def test_bottom_land_support(build):
    s, p = build
    board = p["main"].slice(s.base + 0.01)
    for k, v in a.electronics(s).items():
        # USB and slide straddle the edge and use through holes by design.
        if k in ("USB", "slide", "pack", "insulation", "liner"):
            continue
        contour = v.slice(s.base - 0.01)
        if k == "Raytac":
            # The locating hole is under the module body. Require it to
            # stay in the pad-free region between the centre row and sides.
            window = a.rect(a.EDGE - 6.55, -24.5, 2.4, 6.4, 0, 1)
            contour = contour - window.slice(0.5)
        assert (contour - board).area() < EPS, k
