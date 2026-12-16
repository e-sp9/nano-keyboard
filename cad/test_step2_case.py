"""Checks for the printed blanks, finished assembly and actual archived meshes."""

import json
from dataclasses import asdict, replace

import bambu
import numpy as np
import pytest
import step1_architecture as a
import step2_case as t
import step2_print as printer
from step2_check import EPS, check, clearance


@pytest.fixture(scope="module", params=[3, 2])
def fit(request):
    f = t.read()
    return f if request.param == 3 else replace(f, cell=2, pack_max=[40, 30, 2])


def test_motion_service_and_strokes(fit):
    peak, gap = check(fit)
    assert peak <= EPS
    assert gap == pytest.approx(0.174874, abs=1e-6)


def same(actual, expected):
    assert a.volume(actual - expected) + a.volume(expected - actual) <= EPS


def test_only_six_pilots(fit):
    s = fit.stack
    ref = a.assembly(s)
    raw = t.case(fit)
    finished = t.case(fit, False)
    # A full CSG comparison includes every locating surface and axis.
    for key in raw:
        same(finished[key], ref[key])
        if key != "body":
            same(raw[key], ref[key])
    pilots = a.union(
        [
            a.cyl(x, y, 0.60, z - 2.1, z) - a.cyl(x, y, 0.50, z - 2.2, z + 0.1)
            for x, y, z in t.bosses(s)
        ]
    )
    assert len(pilots.decompose()) == 6
    same(raw["body"], ref["body"] + pilots)
    assert a.volume(raw["body"] ^ pilots) == pytest.approx(a.volume(pilots))
    same(t.dummy(fit).translate((0, 0, s.base)), ref["main"])
    for key in ("body", "endcap"):
        assert len(raw[key].decompose()) == 1
        assert raw[key].bounding_box() == pytest.approx(ref[key].bounding_box())
    for x, y, z in t.bosses(s):
        assert z - 2.10 >= a.FLOOR
        assert a.volume(raw["body"] ^ a.cyl(x, y, 0.499, z - 2.1, z)) <= EPS
        assert a.volume(raw["body"] ^ a.cyl(x, y, 0.501, z - 2.1, z)) > EPS
    for i, (lo, hi) in enumerate(t.J.intervals):
        for delta in (-0.001, 0.001):
            probe = a.axis(0, s.h, (0.75 if i == 0 else 0.8) + delta, lo, hi)
            assert (a.volume(probe ^ raw["body"]) > EPS) == (delta > 0)


def test_inputs(tmp_path):
    f = t.read()
    path = tmp_path / "measured.json"
    path.write_text(
        json.dumps(
            asdict(f)
            | {
                "pin": 1.493,
                "pack_max": [36, 24.5, 3.12],
                "horizontal_loss": 0.05,
                "vertical_loss": 0.05,
                "cap_radius": 1.2,
                "cap_side": 16.4,
            }
        )
    )
    g = t.read(path)
    assert g.stack.h == pytest.approx(9.82)
    p = t.assembly(g, 1.8)
    clearance(g, p)
    assert not list(a.overlaps(p))
    assert min(
        v.min_gap(p["pcb_screw0"], 1) for k, v in p.items() if k.startswith("PG")
    ) == pytest.approx(0.021, abs=0.001)
    for sample in (f, replace(f, pin=1.493), g):
        h = sample.stack.h
        body = t.case(sample)["body"]
        strip = t.pin_strip(sample)
        for x, lo, hi, part in [(0, 34.1, 35.2, body), (9, 0, 1.1, strip)]:
            for delta in (-0.0001, 0.0001):
                gauge = a.axis(
                    x, h, (sample.pin + sample.horizontal_loss + delta) / 2, lo, hi
                )
                assert (a.volume(gauge ^ part) > EPS) == (delta > 0)
    collision = t.assembly(replace(g, cap_radius=1), 1.8)
    assert a.volume(collision["PG00"] ^ collision["pcb_screw1"]) > EPS
    with pytest.raises(ValueError):
        replace(f, pack_max=[56, 34, 3])


def test_coupons(fit):
    s = fit.stack
    layout = t.layouts(fit)["fit"]
    parts = {k: v[0] for k, v in layout.items()}
    assert not list(a.overlaps({k: t.on_bed(*v) for k, v in layout.items()}))
    assert not list(
        a.overlaps(
            {"base": parts["base"], "keys": parts["keys"].translate((0, 0, s.base))}
        )
    )
    assert not list(
        a.overlaps(
            {
                "rail": parts["rail"],
                "port": parts["port"].translate((0, 0, s.base)),
                "usb": a.usb(s),
                "cover": t.case(fit)["endcap"],
            }
        )
    )
    for k, thick in [("slim", 5), ("thick", 6.5)]:
        plug = parts[k].rotate((0, -90, 0))
        assert a.volume(plug ^ t.case(fit)["endcap"]) <= EPS
        assert plug.bounding_box()[2] + a.FOOT == pytest.approx(
            s.cell + 0.64 - thick / 2
        )
    for angle in np.linspace(0, 180, 19):
        assert (
            a.volume(a.fold(parts["fork"], 0, s.h, angle) ^ a.opposite(parts["eye"]))
            <= EPS
        )


def test_archives():
    for name, items in t.layouts(t.read()).items():
        printer.check_archive(bambu.PROJECT / f"step2_{name}.3mf", items)


def test_path_failures():
    from step2_paths import floating, paths

    sample = [
        "; Z_HEIGHT: 0.2",
        "; FEATURE: Outer wall",
        "G0 X10 Y10",
        "G1 X20 Y10 E1",
        "; Z_HEIGHT: 0.3",
        "G0 X20 Y15",
        "G1 X10 Y15 E1",
    ]
    layers, walls = paths(sample)
    assert len(list(floating(layers))) == 1
    assert len(walls[0.2]) == 1
    with pytest.raises(AssertionError):
        paths([*sample, "G1 X180 E1"])
    with pytest.raises(AssertionError):
        paths([*sample, "; FEATURE: Support", "G1 X1 E1"])


def test_step_input(tmp_path):
    pytest.importorskip("OCP")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer
    from step2_check import bare_board

    writer = STEPControl_Writer()
    writer.Transfer(BRepPrimAPI_MakeBox(20, 10, 1).Shape(), STEPControl_AsIs)
    path = tmp_path / "board.step"
    writer.Write(str(path))
    board = bare_board(path, [1, 2, 3])
    assert board.bounding_box() == pytest.approx((1, 2, 3, 21, 12, 4))
    assert a.volume(board) == pytest.approx(200)
