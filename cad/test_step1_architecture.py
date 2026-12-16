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
        len(p["tray"].decompose())
        == len(p["main"].decompose())
        == len(p["endcap"].decompose())
        == 1
    )
    assert len(p["frame"].decompose()) == 2
    centres = []
    for i, (x, y) in enumerate(a.SEATS):
        key = p[f"PG{i:02}"]
        z = s.face + a.KEY - stroke
        assert key.bounding_box()[5] == pytest.approx(z)
        assert key.slice(z - 0.01).area() == pytest.approx(16.3**2)
        assert key.slice(z - 2.249).area() == pytest.approx(16.3**2)
        assert key.bounding_box()[2] - s.base == pytest.approx(0.4)
        assert len(key.slice(s.face - 0.3).decompose()) == 2
        for shape in (key, a.opposite(key)):
            u, v, _, U, V, _ = shape.bounding_box()
            centres.append(((u + U) / 2, (v + V) / 2))
        # All six lands must be supported, including the pair by USB.
        angle = a.orient(x, y, True)
        lands = a.lands(s.face - 0.08).rotate((0, 0, angle)).translate((x, y, 0))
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
        "frame",
    ):
        m = low[k].translate((0, 0, 1))
        assert a.volume(m - high[k]) + a.volume(high[k] - m) < EPS, k


def test_pack_and_rf(build):
    s, p = build
    x, y, z, X, Y, Z = p["pack"].bounding_box()
    assert Z - z == pytest.approx(s.cell)
    assert p["pack"].min_gap(p["insulation"], 1) == pytest.approx(0.37)
    clearance = a.box(x - 0.5, y - 0.5, z, X + 0.5, Y + 0.5, Z + 0.30)
    bay = a.rect(45, 0, 62, 42, z, s.base)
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
    alt = list(a.overlaps(a.assembly(s, nina=True)))
    if s.cell == 2:
        assert sum(i[2] for i in alt) == pytest.approx(0.11 * 15 * 10)
    else:
        assert not alt


def test_usb_land_loss():
    for y in (8.5, -8.5):
        for width, angle, loss in [
            (105.5, 0, 4.0),
            (107, 90, 0.6),
            (107.6, 0, 0.1),
            (107.6, 90, 0),
        ]:
            pads = a.lands(0).rotate((0, 0, angle)).translate((93.5, y, 0))
            cut = a.usb_cut(0, width - 0.1)
            assert a.volume(cut ^ pads) / 0.07 == pytest.approx(loss)
            if loss == 0:
                assert pads.min_gap(cut, 1) == pytest.approx(0.30)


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
        a.box(105.8, -6.9, s.base - 2.4, 109, 6.9, s.face + 0.1),
        a.box(105.8, 22.25, s.base - 1.55, 109, 25.75, s.base),
    ):
        assert a.volume(p["endcap"] ^ opening) < EPS


def test_closed_alignment(build):
    s, p = build
    bounds = np.array([v.bounding_box() for v in p.values()])
    closed = np.array([a.fold(v, 0, s.h, 180).bounding_box() for v in p.values()])
    assert np.allclose(bounds[:, 3:].max(axis=0), [107.6, 38.2, s.h + 1.7])
    assert closed[:, 5].max() - bounds[:, 2].min() == pytest.approx(13.6 + 2 * s.cell)
    assert closed[:, 3].max() - closed[:, 0].min() == pytest.approx(109.3)

    def centre(obj):
        lo, hi = np.array(obj.bounding_box()).reshape(2, 3)
        return (lo + hi) / 2

    trigger = centre(p["trigger"])
    sensor = centre(p["Hall"])
    assert sensor[1] - trigger[1] == 24
    assert np.allclose(
        centre(a.fold(p["trigger"], 0, s.h, 180))[:2], centre(a.opposite(p["Hall"]))[:2]
    )
    for name, t in (("open", 0), ("close", 180)):
        gap = a.fold(p[name + "0"], 0, s.h, t).min_gap(a.opposite(p[name + "1"]), 1)
        assert gap == pytest.approx(0.1)


@pytest.mark.parametrize("j", [a.COMPACT, a.PRODUCTION])
def test_h1(build, j):
    s, free = build
    p = free if j == a.PRODUCTION else a.assembly(s, j=j)
    assert not list(a.overlaps(p | {"pin": a.pins(s, j)}))
    assert (a.R - a.BORE) * np.cos(np.pi / 64) > 0.89
    assert j.inner - j.start >= 1.39
    assert a.pins(s, j).min_gap(p["PG00"], 1) == pytest.approx(j.start - 33.65)
    assert a.volume(a.pins(s, a.Hinge(37, 4)) ^ p["PG00"]) > 0
    # Continuous certificate: outside the lower right quadrant there can
    # only be lugs. Their radial envelopes miss the opposite half at every Y.
    quadrant = a.box(0, -40, -1, 110, 40, s.h)

    def envelope(r):
        return a.axis(0, s.h, r, j.start, j.inner) + a.axis(
            0, s.h, r, -j.edge, -j.outer
        )

    lugs, exclusion = envelope(1.71), envelope(1.94)
    pin = a.paired(a.axis(0, s.h, 0.79, j.start, j.edge))
    for k, v in p.items():
        assert a.volume((v - quadrant) - lugs) < EPS, k
        assert a.volume(a.opposite(v) ^ exclusion) < EPS, k
        assert a.volume(v ^ pin) < EPS, k
    rows = np.array(list(a.sweep_h1(s, p, a.ANGLES, j)))
    assert rows.shape == (721, 3)
    assert rows[:, 1:].max() < EPS
    for k, t in [("tray", -0.25), ("frame", 180.25)]:
        assert a.volume(a.opposite(p[k]) ^ a.fold(p[k], 0, s.h, t)) > EPS


def test_h2_failure(build):
    s, p = build
    f, pin, link = a.h2(s)
    assert not list(a.overlaps(p | {"frame": f, "pin": pin, "link": link}))
    rows = np.array(list(a.sweep_h2(s, a.ANGLES)))
    assert rows[:, 2].max() < EPS
    assert rows[[0, -1], 1].max() < EPS
    assert np.all(rows[1:-1, 1] > EPS)
    peak = rows[rows[:, 1].argmax()]
    opening, volume = (87.5, 279.943) if s.cell == 2 else (89.25, 367.656)
    assert 180 - peak[0] == opening
    assert peak[1] == pytest.approx(volume, abs=0.001)
    assert rows[395, 1] > 200  # 81.25 degrees open
    assert a.volume(a.double_pivot(f, s, 90) ^ a.opposite(f)) > 0
    assert a.volume(a.double_pivot(p["PG00"], s, 90) ^ a.opposite(p["PG18"])) > 0
