# SPDX-License-Identifier: MIT
"""Measure the exported PCB, assembly files and production flex."""

import csv
import hashlib
import json
import zipfile
from itertools import combinations
from math import cos, radians, sin

import pytest
import v2_architecture as v
from layout import build, fit
from netlist import ROOT, load
from shapely.geometry import LineString, Point, Polygon, box

OUT = ROOT / "pcb/jlcpcb"


@pytest.mark.parametrize("process", ["cnc", "print"])
@pytest.mark.parametrize("opening", v.ANGLES)
@pytest.mark.parametrize("travel", [0, 1.8])
def test_installed_pcb(process, opening, travel):
    assert fit.check(process, opening, travel) < 1e-3


def test_thermal_drills_miss_stencil_apertures():
    fp = fit.components()["U1"]
    apertures = []
    for pad in fit.children(fp, "pad"):
        if fit.get(pad, "layers") != ["B.Paste"]:
            continue
        x, y = fit.point(fp, fit.get(pad, "at"))
        w, h = map(float, fit.get(pad, "size"))
        apertures.append(box(x - w / 2, y - h / 2, x + w / 2, y + h / 2))
    x0, y0, _ = fit.pose(fp)
    count = 0
    for via in fit.children(fit.read(), "via"):
        x, y = map(float, fit.get(via, "at"))
        if max(abs(x - x0), abs(-y - y0)) < 1.6:
            assert fit.get(via, "net") == ["GND"]
            assert all(
                p.distance(Point(x, -y)) > float(fit.get(via, "drill")[0]) / 2
                for p in apertures
            )
            count += 1
    assert count == len(apertures) == 4


def test_panel():
    parts = fit.components("panel")
    assert set(parts) == set(load().comps) | {"MH1", "MH2", "MH3"}
    for ref, p in fit.components().items():
        x, y, a = fit.pose(p)
        if seat := load().comps[ref].get("Seat"):
            assert (x, y) == tuple(map(float, seat.split(",")))
        assert fit.pose(parts[ref]) == pytest.approx((x - 0.2 if x < 0 else x, y, a))
    for i, y in enumerate([-25, -4, 15], 1):
        tab = parts[f"MH{i}"]
        holes = fit.children(tab, "pad")
        assert len(holes) == 14
        assert all(
            p[2] == "np_thru_hole" and fit.get(p, "drill") == ["0.5"] for p in holes
        )
        for p in holes:
            x, h = fit.point(tab, fit.get(p, "at"))
            assert round(x, 3) in (-0.88, 0.68) and abs(h - y) < 2.35 and h < 23
    assert len(fit.children(fit.read("panel"), "gr_arc")) == 6


def test_seam_and_crystal():
    seam = box(-2.2, -33, 2.2, 34)
    xtal = box(77.4, -1.5, 80.6, 1)
    for via in fit.children(fit.read(), "via"):
        x, y = map(float, fit.get(via, "at"))
        assert float(fit.get(via, "size")[0]) >= 0.45
        assert float(fit.get(via, "drill")[0]) >= 0.30
        assert (
            not Point(x, -y)
            .buffer(float(fit.get(via, "size")[0]) / 2)
            .intersects(seam | xtal)
        )
    for seg in fit.children(fit.read(), "segment"):
        trace = LineString(
            [
                (float(x), -float(y))
                for x, y in [fit.get(seg, key) for key in ("start", "end")]
            ]
        ).buffer(float(fit.get(seg, "width")[0]) / 2)
        if fit.get(seg, "layer") == ["B.Cu"]:
            assert not trace.intersects(seam)
        if trace.intersects(xtal):
            assert fit.get(seg, "layer") == ["B.Cu"] and fit.get(seg, "net")[0].split(
                "/"
            )[-1] in (
                "XIN",
                "Net-(C17-Pad1)",
                "GND",
            )


# EasyEDA packageDetail.dataStr PAD 1 (A5 for USB), mm relative to head,
# +y up, viewed from the placement side at zero rotation. 2026-12-31 JST.
VENDOR = {
    "C2040": (-3.42, 2.60),
    "C2843335": (-0.75, -1.4),
    "C2848334": (-1.03, 0.65),
    "C85364": (1.35, -0.95),
    "C5310728": (-1.1, -0.88),
    "C269104": (-1.1, 0),
    "C2906289": (-1.25, 2.61),
    "C324723": (2.25, 1.25),
    "C2128": (-1.17, 0),
    "C25197": (-0.75, 0),
    "C25092": (-0.43, 0),
    "C11702": (-0.43, 0),
    "C25905": (-0.43, 0),
    "C25744": (-0.43, 0),
    "C1548": (-0.42, 0),
    "C1525": (-0.42, 0),
    "C52923": (-0.42, 0),
    "C28323": (-1, 0),
    "C19702": (-0.7, 0),
}


def test_cpl_against_vendor_pad_one():
    with (OUT / "CPL.csv").open() as file:
        rows = list(csv.DictReader(file))
    pcba = {
        ref: d["LCSC"] for ref, d in load().comps.items() if d["Assembly"] == "PCBA"
    }
    assert len(rows) == len(pcba) == 94 and set(pcba.values()) == set(VENDOR)
    for row in rows:
        ref = row["Designator"]
        fp = fit.components("panel")[ref]
        assert fit.get(fp, "layer") == ["B.Cu"] and row["Layer"] == "Bottom"
        pin = "A5" if ref == "J1" else "1"
        (pad,) = [q for q in fit.children(fp, "pad") if q[1] == pin]
        px, py = fit.point(fp, fit.get(pad, "at"))
        theta = radians(int(row["Rotation"]))
        x, y = VENDOR[pcba.pop(ref)]
        # Undo the bottom mirror. Different libraries use different toe lengths.
        X = float(row["Mid X"]) - 101.85 - x * cos(theta) + y * sin(theta)
        Y = float(row["Mid Y"]) - 32.9 + x * sin(theta) + y * cos(theta)
        assert (X, Y) == pytest.approx((px, py), abs=0.22), ref
    assert not pcba


def test_flex():
    spec = json.loads((OUT / "flex.json").read_text())
    film = Polygon(spec["outline"], spec["slots"])
    assert film.is_valid and len(film.interiors) == 8
    copper = []
    for k, t in enumerate(spec["traces"]):
        assert (t["J2"], t["J3"]) == (10 - k, k + 1)
        path = t["centreline"]
        for name, (x, _) in [("J2", path[0]), ("J3", path[-1])]:
            fp = fit.components()[name]
            (pad,) = [q for q in fit.children(fp, "pad") if q[1] == str(t[name])]
            dx = fit.point(fp, fit.get(pad, "at"))[0] - fit.pose(fp)[0]
            assert dx == pytest.approx(
                x - (1 if x > 0 else -1) * (v.STEM_X + v.Flex(v.Spec(), 180).offset)
            )
        wire = LineString(path[1:-1]).buffer(spec["trace_width"] / 2)
        assert film.contains(wire) and wire.distance(film.boundary) >= 0.3
        copper.append(wire)
    assert len(copper) == 10
    assert min(a.distance(b) for a, b in combinations(copper, 2)) >= 0.09
    assert 0.27 <= spec["finished"] + spec["stiffener_thickness"] <= 0.33


@pytest.mark.parametrize("panel", [False, True])
def test_drc_and_schematic_parity(tmp_path, monkeypatch, panel):
    monkeypatch.setattr(build, "TMP", tmp_path)
    build.drc(panel, save=False)


def test_fabrication_is_reproducible(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "TMP", tmp_path)

    def hashes(path):
        return {
            p.name: hashlib.sha256(p.read_bytes()).digest()
            for p in [*path.iterdir(), path.parent / "nano-schematic.pdf"]
        }

    with zipfile.ZipFile(OUT / "nano-panel.zip") as z:
        assert len(z.namelist()) == 10
        assert {"panel-B_Paste.gbr", "panel-NPTH.drl", "panel-PTH.drl"} <= set(
            z.namelist()
        )
        assert "panel-F_Paste.gbr" not in z.namelist()
    for i in range(2):
        out = tmp_path / str(i) / "jlcpcb"
        build.export(out)
        assert hashes(out) == hashes(OUT)
