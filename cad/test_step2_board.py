"""Measure generated solids against the independently extracted factory records."""

import re
from dataclasses import replace

import numpy as np
import pytest
import shapely as sh
import step1_architecture as a
import step2_board as b
import step2_case as t

PANEL = b.DATA["panel"]


def test_edges():
    sheet = b.substrate()
    assert sheet.bounding_box() == pytest.approx((0.85, -33.5, 0, 107.90, 33.5, 1))
    outside = max(
        map(sh.Polygon, sheet.slice(0.5).to_polygons()), key=lambda p: p.area
    ).exterior
    profile = sh.Polygon(b.DATA["outline"]).exterior
    assert outside.hausdorff_distance(profile) <= 0.02
    # The panel leaves tabs only along the two straight long edges.
    routed = sh.MultiLineString(PANEL["edges"])
    assert routed.difference(profile.buffer(0.02)).is_empty
    tabs = profile.difference(routed.buffer(0.02))
    assert tabs.difference(
        sh.union_all([sh.box(0, y - 0.01, 108, y + 0.01) for y in [-33.5, 33.5]])
    ).is_empty
    assert len(tabs.geoms) == 8


@pytest.mark.parametrize("loss", [0, 0.05, 0.2])
def test_drills(loss):
    rings = sorted(
        map(sh.Polygon, b.mock(loss).slice(0.5).to_polygons()), key=lambda p: -p.area
    )
    # Two small crescents remain at the rear of the J1 cutter reliefs.
    assert len(rings) == 61 and len(PANEL["holes"]) == 58
    for x, y, *dims in PANEL["holes"]:
        ring = min(rings[1:], key=lambda p: p.centroid.distance(sh.Point(x, y)))
        assert ring.centroid.distance(sh.Point(x, y)) <= 0.02
        u, v, U, V = ring.bounds
        assert (U - u, V - v) == pytest.approx(
            (dims[0] + loss, dims[-1] + loss), abs=0.001
        )
    for x, y in a.PCB_SCREWS:
        assert a.volume(b.substrate(loss) ^ a.cyl(x, y, 0.60, 0, 1)) < 1e-7


def test_cpl():
    parts = b.components()
    assert (
        PANEL["placement"].keys()
        == PANEL["bom"].keys()
        == set(b.DATA["glb"]) | {"SW25", "SW26", "J1"}
    )
    assert {
        (x, y) for k, (x, y, _, layer) in b.DATA["refs"].items() if layer == "F.Cu"
    } == set(a.SEATS)
    for ref, (x, y, angle) in PANEL["placement"].items():
        u, v, rotation, layer = b.DATA["refs"][ref]
        assert layer == "B.Cu"
        turn = (
            270
            if ref == "U6"
            else 180
            if ref in ("U2", "U3", "U4", "U5", "Q1", "Q2", "Q3", "Y1")
            else 0
        )
        assert (180 - rotation + turn) % 360 == angle
        # pcb/LAYOUT.md. The CPL origins differ from the footprint and
        # the swept box centres. Measure the latter, not just the input refs.
        x += {"J1": 4.71, "SW26": 0.55, "U1": 1.70}.get(ref, 0)
        lo, bottom, _, hi, top, _ = parts[ref].bounding_box()
        centre = (lo + hi) / 2
        if ref == "J1":
            centre = hi - 0.10
        if ref == "SW26":
            centre = hi - 1.75
        for actual in [(u, v), (centre, (bottom + top) / 2)]:
            assert np.linalg.norm(np.subtract(actual, (x, y))) <= 0.05, ref


@pytest.mark.parametrize("cell", [2, 3])
def test_envelopes(cell):
    f = replace(
        t.read(), cell=cell, pack_max=[40, 30, 2] if cell == 2 else [36, 24.5, 3]
    )
    p = t.assembly(f)
    keys = a.union([v for k, v in p.items() if k.startswith("PG")])
    closed = a.fold(keys, 0, f.stack.h, 180)
    assert closed.min_gap(a.opposite(keys), 1) == pytest.approx(0.1)
    obstacles = p["body"] + p["endcap"] + p["pack"]
    parts = b.components()
    for ref, bounds in b.DATA["glb"].items():
        assert a.volume(a.box(*bounds) - parts[ref]) < 1e-7, ref
    for ref, part in parts.items():
        solid = part.translate((0, 0, f.stack.base))
        assert a.volume(solid ^ obstacles) < 1e-7, ref
        assert solid.min_gap(obstacles, 1) >= 0.09999, ref
    for ref, gap in {
        "U1": 0.2 if cell == 2 else 0.3,
        "J1": 0.1,
        "lever": 0.3,
        "SW26": 0.25,
        "J2.4": 0.5,
    }.items():
        assert parts[ref].translate((0, 0, f.stack.base)).min_gap(
            obstacles, 1
        ) == pytest.approx(gap)
    assert b.mock().min_gap(
        p["endcap"].translate((0, 0, -f.stack.base)), 1
    ) == pytest.approx(0.1)


def test_cover_limits():
    s = t.read().stack
    cover = t.case(t.read())["endcap"]
    parts = b.components()
    # Cover at x=107, cut across the lever at mid-height. Use a line
    # through the slot to distinguish side clearance from the lower gap.
    walls = cover.slice(s.base - 0.8).to_polygons()
    probe = sh.LineString([(107, 19), (107, 29)])
    for ring in walls:
        probe = probe.difference(sh.Polygon(ring))
    assert probe.bounds == pytest.approx((107, 21.7, 107, 26.3))
    assert parts["lever"].bounding_box()[1::3] == pytest.approx((22.05, 25.95))
    assert parts["U1"].bounding_box() == pytest.approx(
        (90.4, -30.05, -2.4, 106.5, -18.95, 0)
    )
    assert parts["J1"].bounding_box()[2::3] == pytest.approx((-2.9, 1))
    # Stock outer wall and original USB lip would both interfere.
    old = a.housing(s)["endcap"].translate((0, 0, -s.base))
    for ref in ("U1", "J1"):
        assert a.volume(parts[ref] ^ old) > 0


def test_two_mm_floor():
    f = replace(t.read(), cell=2, pack_max=[40, 30, 2])
    cover = t.case(f)["endcap"]
    channel = a.box(a.JOIN, -4.85, 0.4, 108, 4.85, 0.80)
    assert a.volume(cover ^ channel) < 1e-7
    shoulders = a.paired(a.box(a.JOIN, 4.85, 0, 108, 7, 0.80))
    assert a.volume(shoulders - cover) < 1e-7
    assert a.volume(cover ^ a.box(106.3, -7, 0.8, 108, 7, f.stack.face + 0.2)) < 1e-7


@pytest.mark.parametrize("cell", [2, 3])
def test_u1_at_screw_limit(cell):
    f = replace(t.read(), cell=cell, pack_max=[40, 30, cell])
    wall = t.case(f)["endcap"] ^ a.box(106.2, -31, 0.8, 108, -18, f.stack.base + 1)
    shifted = b.components()["U1"].translate((0.10, 0, f.stack.base))
    assert shifted.bounding_box()[3] == pytest.approx(106.60)
    assert shifted.min_gap(wall, 1) == pytest.approx(0.20)


def test_component_gap_limits():
    from step2_check import gaps

    f = t.read()
    p = t.assembly(f)
    s = f.stack
    original = p["endcap"]
    p["endcap"] += a.box(106.6, 21.7, s.base - 2, 108, 22, s.face + 0.2)
    p["endcap"] += a.box(106.6, 26, s.base - 2, 108, 26.3, s.face + 0.2)
    assert a.volume(p["main"] ^ p["endcap"]) < 1e-7
    with pytest.raises(ValueError, match=r"lever gap 0\.050 mm below 0\.290"):
        gaps(f, p)
    # All fitted parts and solder joints must have a documented clearance.
    assert len(dict(gaps(f, p | {"endcap": original}))) == 74


def test_documented_gap_targets():
    from step2_check import GAP_TARGETS

    guide = (a.ROOT / "docs" / "board-fit.md").read_text()
    table = guide.split("| 部品 | 2 mm | 3 mm |\n")[1].split("\n\n", 1)[0]
    documented = {}
    for row in table.splitlines()[1:]:
        label, thin, thick = (cell.strip() for cell in row.strip("|").split("|"))
        for group in label.split()[0].split("、"):
            if label.startswith("SW26 つまみ"):
                refs = ["lever"]
            elif group in ("JP3", "JP4"):
                refs = [group + ".1", group + ".2"]
            elif span := re.fullmatch(r"([A-Z]+)(\d+)〜(\d+)", group):
                prefix, first, last = span.groups()
                refs = [f"{prefix}{i}" for i in range(int(first), int(last) + 1)]
            else:
                refs = [group]
            for ref in refs:
                assert ref not in documented, ("duplicate row", ref)
                documented[ref] = (float(thin), float(thick))
    assert documented == GAP_TARGETS
