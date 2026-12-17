"""Checks for the printed blanks, finished assembly and actual archived meshes."""

import hashlib
import json
import subprocess
import sys
from dataclasses import asdict, replace
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import bambu
import numpy as np
import pytest
import step1_architecture as a
import step2_board as pcb
import step2_case as t
import step2_print as printer
from step2_check import EPS, check, check_height, clearance


@pytest.fixture(scope="module", params=["302535", "303450", "203040"])
def fit(request):
    f = t.read()
    if request.param == "302535":
        assert f.cell == 3 and f.pack_max == [36, 24.5, 3]
        return f
    if request.param == "303450":
        return replace(f, pack_max=[51, 34, 3])
    return replace(f, cell=2, pack_max=[40, 30, 2])


@pytest.mark.parametrize("printed", [True, False])
def test_motion_service_and_strokes(fit, printed):
    peak, gap = check(fit, printed=printed)
    assert peak <= EPS
    assert gap == pytest.approx(0.174874, abs=1e-6)


def same(actual, expected):
    assert a.volume(actual - expected) + a.volume(expected - actual) <= EPS


def test_print_differences(fit):
    s = fit.stack
    assert [s.base, s.h, s.shoulder] == pytest.approx(
        [fit.cell + 1.4, fit.cell + 6.8, fit.cell + 5.1]
    )
    assert s.extra == pytest.approx(0.08)

    # Independent Step 1 stack raised by .08; only the rim and axis rise .02 more.
    class Aligned(a.Stack):
        @property
        def h(self):
            return super().h + 0.02

    ref = a.assembly(Aligned(fit.cell, 0.08))
    ref["endcap"] -= a.box(106.25, -34.1, 0.8, 106.30, 34.1, s.face + 0.2)
    ref["endcap"] -= a.box(106.30, -30.5, 0.8, 106.80, -18.5, s.base + 0.4)
    ref["endcap"] -= a.box(106.30, 19, 0.8, 106.60, 29, s.base + 0.4)
    ref["endcap"] -= a.box(106.30, -7, max(0.80, s.base - 3), 108, 7, s.face + 0.2)
    if fit.cell == 2:
        ref["endcap"] -= a.box(94.9, -4.85, 0.4, 108, 4.85, 0.8)
    ref["endcap"] -= a.box(106.30, 21.7, s.base - 2, 108, 26.3, s.face + 0.2)
    for i, (x, y) in enumerate(a.CAP_SCREWS):
        z = s.h - 1.70
        ref["body"] -= a.rect(x, y, 5.6, 4.10, z, z + 0.06)
        # Blind thread extends by .05 at the bottom.
        ref["body"] -= a.cyl(x, y, 0.60, z - 2.1, z)
        ref["endcap"] += a.rect(x + 0.05, y, 5.7, 4.10, z, z + 0.05) - a.cyl(
            x, y, 0.70, z - 0.01, z + 0.06
        )
        ref["endcap"] -= a.cyl(x, y, 1.05, z + 1, z + 1.06)
        ref[f"cap_screw{i}"] = ref[f"cap_screw{i}"].translate((0, 0, -0.05))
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
    same(t.assembly(fit, printed=True)["main"], pcb.mock().translate((0, 0, s.base)))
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
    assert g.nominal.h == pytest.approx(9.82)
    assert g.stack.h == pytest.approx(9.90)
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
            s.cell + 0.72 - thick / 2
        )
    for angle in np.linspace(0, 180, 19):
        assert (
            a.volume(a.fold(parts["fork"], 0, s.h, angle) ^ a.opposite(parts["eye"]))
            <= EPS
        )


def test_archives():
    for name, items in t.layouts(t.read()).items():
        printer.check_archive(bambu.PROJECT / f"step2_{name}.3mf", items)


def test_pr3_body_meshes():
    # bd7f62b, 03 as shipped. Hash the entire model entries, including
    # vertices and triangles, without requiring a Git checkout for pytest.
    expected = {
        1: "5aa8f9280db41f22e3d734fe9e82c9337015dfab6734e016c7b326e02b8d6c99",
        3: "77d9861bbcce62cd6f0125b521aca28cb1d2bf664bbce87e761108b5ca2a6481",
    }
    with ZipFile(bambu.PROJECT / "step2_case.3mf") as z:
        for i, digest in expected.items():
            body = z.read(f"3D/Objects/object_{i}.model")
            assert hashlib.sha256(body).hexdigest() == digest, (
                "本体が PR #3 と違います。docs/printed-case.md 冒頭の「03 を印刷済みなら 04 だけ」を見直してください。"
            )


def test_shuffled_cli_metadata(tmp_path):
    # Reproduce an out-of-order CLI export before plate instances are added.
    source, target = tmp_path / "raw.3mf", tmp_path / "fit.3mf"
    with ZipFile(bambu.PROJECT / "step2_fit.3mf") as ref, ZipFile(source, "w") as raw:
        expected = ref.read(bambu.CONFIG)
        config = ET.fromstring(expected)
        plate = config.find("plate")
        plate[:] = plate.findall("metadata")
        objects = config.findall("object")
        config[: len(objects)] = reversed(objects)
        raw.writestr(bambu.CONFIG, ET.tostring(config))
        for name in (bambu.MODEL, bambu.SETTINGS, "_rels/.rels"):
            raw.writestr(name, ref.read(name))
    items = t.layouts(t.read())["fit"]
    positions = [(key, x, y) for key, (_, x, y) in items.items()]
    bambu.arrange_project(source, target, "fit", positions)
    with ZipFile(target) as project:
        assert project.read(bambu.CONFIG) == expected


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


@pytest.mark.parametrize(
    "thickness,expected",
    [
        (3, 4.4),
        (3.05, 4.4),
        (3.08, 4.4),
        (3.08001, 4.5),
        (3.12, 4.5),
        (3.2, 4.6),
        (3.30, 4.7),
        (4, 5.4),
    ],
)
def test_datums(thickness, expected):
    f = replace(t.read(), pack_max=[36, 24.5, thickness])
    s = f.stack
    assert s.base == pytest.approx(expected)
    assert -1e-9 <= s.base - f.nominal.base < 0.1
    assert s.h == pytest.approx(expected + 5.4)
    assert s.shoulder == pytest.approx(expected + 3.7)
    assert s.base - 0.1 - 0.85 - thickness >= 0.37 - 1e-9


def test_coupon_strength(fit):
    s = fit.stack
    strip = t.pin_strip(fit)
    for i in range(6):
        x = 3 + 6 * i
        root = strip ^ a.box(x - 2, -1, 1.01, x + 2, 7, 2.01)
        same(root, a.box(x, 0, 1.01, x + 1.7, 6, 2.01))
        assert 25 * 1.7 * 6**2 / 6 / (s.h - 1) > 20
        w = 1.10 if i < 3 else 1.52
        # Through access behind the eye and the free lower quadrant.
        assert a.volume(strip ^ a.axis(x, s.h, 1.09, w, 7)) <= EPS
        assert a.volume(strip ^ a.box(x - 2, w, 1.01, x, 6, s.h + 2)) <= EPS


def test_height_error():
    with pytest.raises(ValueError, match=r"4.4000.*offset"):
        check_height(a.box(0, 0, 0, 10, 10, 1), t.read().stack)


def test_mating_surfaces(fit):
    s = fit.stack
    p = t.assembly(fit)
    p["main"] = pcb.substrate().translate((0, 0, s.base))
    for k, d in [("body", -0.05), ("endcap", 0.10)]:
        assert a.volume(p[k] ^ p["main"].translate((d * (1 - 1e-6), 0, 0))) <= EPS
        assert a.volume(p[k] ^ p["main"].translate((1.1 * d, 0, 0))) > EPS
    assert a.volume(p["body"] ^ p["endcap"].translate((0, 0, -0.001))) > EPS
    for i in range(2):
        assert p[f"cap_screw{i}"].bounding_box()[5] == pytest.approx(s.h - 0.20)
    assert p["pack"].min_gap(p["insulation"], 1) == pytest.approx(0.45)
    assert p["endcap"].bounding_box()[5] == pytest.approx(s.h)
    assert p["body"].bounding_box()[5] == pytest.approx(s.h + 1.7)


def test_log_filter(capsys):
    message = "[error] [FillFloatingConcentric.cpp:487 detect_floating_line] ZFiller: encounter idx from clip: 36"
    printer.check_messages(t.INPUT, {"warning_message": ""}, message)
    assert message in capsys.readouterr().out
    with pytest.raises(AssertionError, match="unexpected"):
        printer.check_messages(
            t.INPUT, {"warning_message": ""}, message + "\n[error] unexpected"
        )
    with pytest.raises(AssertionError, match="cantilever"):
        printer.check_messages(t.INPUT, {"warning_message": "cantilever"}, message)


@pytest.mark.parametrize("release", [False, True])
@pytest.mark.parametrize("saved", [0, 1, 4])
def test_projects_survive_failed_check(monkeypatch, tmp_path, capsys, release, saved):
    names = ("fit", "dummy", "case", "update")

    def save(folder, name, items, path):
        if names.index(name) == saved:
            raise SystemExit("timeout")
        path.write_text(name)

    def reject(f):
        raise AssertionError("interference")

    out = tmp_path / "3mf"
    out.mkdir()
    for name in names:
        (out / f"step2_{name}.3mf").write_text("previous")
        (tmp_path / f"step2_{name}.3mf").write_text("stale")
    monkeypatch.setattr(bambu, "PROJECT", out)
    monkeypatch.setattr(printer, "WORK", tmp_path / "work")
    monkeypatch.setattr(printer, "build", save)
    monkeypatch.setattr(printer, "check", reject)
    args = [] if release else ["--out", str(tmp_path)]
    monkeypatch.setattr(sys, "argv", ["step2_print.py", *args])
    error = (AssertionError, "interference") if saved == 4 else (SystemExit, "timeout")
    with pytest.raises(error[0], match=error[1]):
        printer.main()
    message = capsys.readouterr().err
    for name in names:
        assert (out / f"step2_{name}.3mf").read_text() == "previous"
    if not saved:
        assert "1 枚も保存できませんでした" in message
        assert "未検証" not in message and str(tmp_path) not in message
        assert not list(printer.WORK.glob("unverified-*"))
        return
    retained = tmp_path
    if release:
        (retained,) = printer.WORK.glob("unverified-*")
    assert "未検証" in message and str(retained) in message
    assert f"{saved} 枚" in message
    for name in names[:saved]:
        assert (retained / f"step2_{name}.3mf").read_text() == name


@pytest.mark.parametrize("outcome", ["retry", "timeout", "failure"])
def test_cli_retry(monkeypatch, tmp_path, capsys, outcome):
    calls = []
    output = tmp_path / "sliced.3mf"
    status = tmp_path / "result.json"

    def run(command, **kwargs):
        calls.append(command)
        assert kwargs["timeout"] == 120
        assert not output.exists() and not status.exists()
        if outcome == "failure":
            raise subprocess.CalledProcessError(1, command)
        if len(calls) == 1 or outcome == "timeout":
            output.write_text("partial")
            status.write_text("stale")
            raise subprocess.TimeoutExpired(command, 120)
        output.write_text("complete")

    monkeypatch.setattr(subprocess, "run", run)
    if outcome == "failure":
        with pytest.raises(subprocess.CalledProcessError):
            bambu.cli(tmp_path, output.name)
        assert len(calls) == 1
        return
    if outcome == "timeout":
        with pytest.raises(SystemExit, match="Bambu Studio.*120.*再試行も時間切れ"):
            bambu.cli(tmp_path, output.name)
        assert not output.exists() and not status.exists()
    else:
        assert bambu.cli(tmp_path, output.name).read_text() == "complete"
    assert len(calls) == 2 and calls[0] == calls[1]
    assert capsys.readouterr().err.count("再試行") == 1


def test_documented_heights():
    f = t.read()
    s = f.stack
    ref = f.nominal
    guide = (a.ROOT / "docs" / "printed-case.md").read_text()
    for label, design, printed in [
        ("基板の受け面", ref.base, s.base),
        ("カバーの固定段", ref.h - a.RECESS - 1, s.shoulder),
        ("カバーの外端の壁", a.W - a.EDGE - 0.05, t.END_WALL),
        ("縁とヒンジ軸", ref.h, s.h),
    ]:
        assert (
            f"| {label} | {design:.2f} | {printed:.2f} | {printed - design:+.2f} |"
            in guide
        )


@pytest.mark.parametrize("tenths", [30, 31, 32, 33])
def test_documented_closed_thickness(tenths):
    def fit_at(mm):
        return replace(t.read(), pack_max=[36, 24.5, mm])

    mm = tenths / 10
    limit = (tenths * 10 + 8) / 100
    f = fit_at(mm)
    printed = t.closed_thickness(f.stack)
    nominal = t.closed_thickness(f.nominal)
    assert t.closed_thickness(fit_at(limit).stack) == pytest.approx(printed)
    assert t.closed_thickness(fit_at(limit + 0.001).stack) == pytest.approx(
        printed + 0.2
    )
    assert nominal == pytest.approx(19.60 + 2 * (mm - 3))
    assert printed == pytest.approx(nominal + 0.20)
    guide = (a.ROOT / "docs" / "printed-case.md").read_text()
    assert f"| {mm:.2f} | {printed:.2f} | {nominal:.2f} | {limit:.2f} |" in guide


def test_documented_pack_exit(fit):
    length = fit.pack_max[0]
    distance = 77.2 - (a.BAY[0] + length / 2)
    guide = (a.ROOT / "docs" / "printed-case.md").read_text()
    (row,) = [
        line
        for line in guide.splitlines()
        if f"{length} × {fit.pack_max[1]} × {fit.cell} |" in line and "](" in line
    ]
    assert row.split("|")[4].strip() == f"{distance:.2f}"
