# SPDX-License-Identifier: MIT
"""Read actual pads, holes, fills, tracks and BOM rather than the planner input."""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import pytest
import shapely as g
import step1_architecture as a
from layout_check import PCB, clearance, fitted, read
from netlist import ROOT, kicad_cli, load

D = read()
F = D["fps"]
P = D["pads"]
V = D["vias"]
T = D["tracks"]
N = load()
S = a.Stack()
E = a.electronics(S)
DIR = ROOT / "pcb/jlcpcb"


def shape(ps):
    return g.union_all([g.Polygon(o).buffer(0) for o in ps])


def pad(r, k):
    return next(p for p in P if p["r"] == r and p["k"] == str(k))


def pads(r):
    return [p for p in P if p["r"] == r]


def centre(v):
    x, y, _, X, Y, _ = v.bounding_box()
    return [(x + X) / 2, (y + Y) / 2]


def envelope(v):
    x, y, _, X, Y, _ = v.bounding_box()
    return g.box(x, y, X, Y)


def copper():
    data = defaultdict(list)
    for p in P:
        for l in p["layers"]:
            data[l, p["n"]].append(shape(p["shape"]))
    for n, xy, d, *_ in V:
        for l in range(4):
            data[l, n].append(g.Point(xy).buffer(d / 2))
    for n, l, w, x, y in T:
        data[l, n].append(g.LineString([x, y]).buffer(w / 2))
    for n, l, ps in D["zones"]:
        data[l, n].append(shape(ps))
    return {k: g.union_all(v) for k, v in data.items()}


CU = copper()


def test_derived_board_and_anchors():
    assert D["thickness"] == a.PCB
    assert set(F) == set(N.comps)
    assert {ref for ref, v in F.items() if v[-1] == 0} == {
        f"SW{i}" for i in range(1, 25)
    } | {f"H{i}" for i in range(1, 5)}
    edge = g.Polygon([*g.line_merge(g.MultiLineString(D["edges"])).coords])
    main = max(
        [g.Polygon(q) for q in a.keyboard(S)["main"].slice(S.base + 0.3).to_polygons()],
        key=lambda v: v.area,
    )
    assert edge.hausdorff_distance(main) < 0.00001
    for i, q in enumerate(a.PCB_SCREWS, 1):
        assert F[f"H{i}"] == [*q, 0, 0] and pad(f"H{i}", "")["drill"] == [1.4, 1.4]
    for ref, key, theta in [
        ("U1", "Raytac", 90),
        ("U5", "Hall", -90),
        ("D25", "LED", 180),
        ("SW25", "reset", 180),
        ("J3", "SWD", 180),
    ]:
        assert F[ref] == pytest.approx(centre(E[key]) + [theta, 3])
    assert F["J1"] == [a.MOUTH, 0, -90, 3]
    assert F["J2"] == [centre(E["BAT+"])[0], 0, 180, 3]
    actual = sorted(p["xy"] for p in pads("SW26") if not p["k"])
    for q, p in zip(
        actual,
        sorted(
            g.Polygon(v).centroid.coords[0]
            for v in E["slide"].slice(S.base + 0.1).to_polygons()
        ),
        strict=True,
    ):
        assert q == pytest.approx(p)
    assert F["SW26"][2:] == [-90, 3]
    assert pad("SW26", 1)["xy"] == pytest.approx(
        [F["SW26"][0] - 1.95, F["SW26"][1] + 2.25]
    )


def test_manufacturer_lands_and_intentional_trims():
    for i, (x, y) in enumerate(a.SEATS, 1):
        r = f"SW{i}"
        assert F[r] == [x, y, 0, 0]
        q = pads(r)
        for u, v, w, h in a.LANDS:
            item = next(p for p in q if math.dist(p["xy"], (x + u, y + v)) < 1e-5)
            assert (
                item["size"] == [w, h]
                and item["mask"]
                and item["paste"]
                and not any(item["drill"])
            )
        for u, v, radius in a.PEG:
            hole = next(p for p in q if math.dist(p["xy"], (x + u, y + v)) < 1e-5)
            assert (
                hole["drill"] == pytest.approx([2 * radius + 0.05] * 2)
                and not hole["layers"]
            )
    assert 0.60 + 0.10 <= a.PCB * 0.9
    leads = [p for p in pads("J1") if p["k"] != "SH"]
    assert len(leads) == 16
    for p, y in zip(
        sorted(leads, key=lambda p: p["xy"][1]),
        sorted(
            s * v
            for s in (-1, 1)
            for v in [0.25, 0.75, 1.25, 1.75, 2.275, 2.525, 3.075, 3.325]
        ),
        strict=True,
    ):
        assert p["xy"] == pytest.approx([a.MOUTH - 7.30 - 0.10 / 2, y])
        assert p["size"] == pytest.approx([1 - 0.10, 0.30]) and p["paste"] and p["mask"]
    assert (
        sum(shape(p["shape"]).overlaps(shape(q["shape"])) for p in leads for q in leads)
        == 8
    )
    assert pad("J1", "A1")["xy"][1] == 3.325
    for x, y, length in a.tab_positions():
        p = next(p for p in pads("J1") if math.dist(p["xy"], (x, y)) < 1e-5)
        assert p["drill"] == [0.6, length] and p["mask"] and not p["paste"]
    for p in pads("SW26"):
        if not p["k"]:
            assert p["drill"] == [1.10, 1.10] and not p["layers"]
            assert p["drill"][0] - 0.20 >= 0.85 + 0.05
        if p["k"] == "SH":
            dx = p["xy"][0] - F["SW26"][0]
            trim = 0.05 if dx > 0 else 0
            assert abs(dx) == pytest.approx(1.10 - trim / 2)
            assert (
                p["size"] == pytest.approx([0.7 - trim, 1.05])
                and p["mask"]
                and p["paste"]
            )
    assert shape(pad("J2", 3)["shape"]).distance(
        shape(pad("J2", 4)["shape"])
    ) == pytest.approx(0.4)


def test_raytac_pattern():
    # Local x to model +Y, local y (down) to model -X.
    left = [(1, -3.75), (2, -2.65), (3, -1.85)] + [
        (i, -0.25 + 0.8 * j) for j, i in enumerate(range(4, 15, 2))
    ]
    right = [(55, -3.75), (53, -2.65), (51, -1.85)] + [
        (i, 6.15 - 0.8 * j)
        for j, i in enumerate([34, 35, 37, 39, 41, None, 44, 46, 48])
        if i
    ]
    expected = {i: (-4.65, y) for i, y in left}
    expected.update({i: (4.65, y) for i, y in right})
    for ids, x, y in [
        (range(5, 14, 2), -3.75, 0.15),
        ([54, 52, 50, 49, 47, 45, 43, 42, 40, 38, 36], 3.75, -3.05),
    ]:
        expected.update({i: (x, y + j * 0.8) for j, i in enumerate(ids)})
    for ids, x, y in [
        ([15, 16, 17, 18, 20, 22, 24, 26, 28, 30, 31, 32, 33], -4.8, 7.15),
        (range(19, 30, 2), -2, 6.25),
        (range(56, 62), -2, 0.55),
    ]:
        expected.update({i: (x + 0.8 * j, y) for j, i in enumerate(ids)})
    assert len(pads("U1")) == len(expected) == 61
    X, Y = centre(E["Raytac"])
    for i, (x, y) in expected.items():
        q = pad("U1", i)
        assert q["xy"] == pytest.approx([X - y, Y + x]), i
        assert q["mask"] and q["paste"]
        assert q["size"] == (
            [0.4, 0.6] if abs(x) > 3.5 and i not in range(15, 34) else [0.6, 0.4]
        )
    window = g.box(X + 2.75, Y - 2.3, X + 3.95, Y - 0.7)
    assert all(window.intersection(c).area < 1e-7 for (l, n), c in CU.items() if l == 3)
    peg = next(p for p in pads("SW24") if p["xy"] == [99.3, -22.75])
    hole = g.Point(peg["xy"]).buffer(peg["drill"][0] / 2)
    assert min(hole.distance(shape(p["shape"])) for p in pads("U1")) >= 0.2


def test_keepouts():
    ant = g.box(a.ANT[0], a.ANT[1], a.EDGE, a.ANT[4])
    assert {
        l
        for name, l, ps in D["keep"]
        if name == "Antenna" and shape(ps).buffer(1e-5).covers(ant)
    } == set(range(4))
    ribs = shape(a.housing(S)["body"].slice(S.base - 0.01).to_polygons())
    for (l, n), c in CU.items():
        assert c.intersection(ant).area < 1e-7, (l, n)
        if l == 3:
            assert c.distance(ribs) >= 0.30, n
        if l == 0:
            assert min(c.distance(g.Point(q)) for q in a.PCB_SCREWS) >= 1.4, n
    bay = envelope(E["insulation"])
    for r, m in fitted(S).items():
        if r != "U1":
            assert envelope(m).intersection(ant).area < 1e-7, r
        assert not bay.intersects(envelope(m)), r
    for p in P:
        if 3 in p["layers"]:
            assert not bay.intersects(shape(p["shape"]))
    contacts = g.union_all(
        [
            shape(p["shape"])
            for p in P
            if p["r"].startswith("SW") and p["layers"] == [0] and p["k"] in ["1", "2"]
        ]
    )
    for n, xy, d, drill, top, bottom in V:
        assert top and bottom and (d, drill) == (0.45, 0.2)
        assert contacts.distance(g.Point(xy)) >= d / 2
        if n in BAT:
            assert any(n == m and 0 < math.dist(xy, q) < 0.8 for m, q, *_ in V)


BAT = {"BAT_P", "BAT_F", "BAT_S", "VBAT", "VBAT_SW"}


def test_nets_and_guard():
    assert not any(n in ["BAT_P", "REV_DET"] for n, *_ in V)
    assert {p["r"] for p in P if p["n"] == "BAT_P"} == {"J2", "F1"}
    assert {p["r"] for p in P if p["n"] == "REV_DET"} == {"Q2", "Q3", "R14"}
    assert {l for n, l, *_ in T if n == "REV_DET"} == {3}
    for n, l, w, x, y in T:
        assert l != 1
        if n in BAT:
            assert w >= 0.5
        if n in ["VBUS", "VBUS_NRF", "VSW", "VDD"]:
            assert w >= 0.3
        if n.startswith("USB_"):
            assert w == 0.1356
    for (l, n), c in CU.items():
        if n in ["EN", "EN_HALL", "TS", "ISET", "VBAT_SENSE", "REV_DET", "XL1", "XL2"]:
            for other in BAT | {"VBUS"}:
                if (n, other) == ("REV_DET", "BAT_S"):
                    continue
                if (l, other) in CU:
                    assert c.distance(CU[l, other]) >= 0.29999, (n, other)
    assert CU[3, "TS"].distance(CU[3, "BAT_P"]) >= 0.50
    rev = CU[3, "REV_DET"]
    guard = CU[3, "BAT_S"]
    assert any(
        g.Polygon(hole).covers(rev) for p in g.get_parts(guard) for hole in p.interiors
    )
    assert CU[2, "BAT_S"].covers(rev)
    for net in ["BAT_G", "GND", "VBUS"]:
        assert rev.distance(CU[3, net]) >= 0.5
    for p in P:
        if p["n"] != "REV_DET" and 3 in p["layers"] and p["mask"]:
            assert not rev.intersects(shape(p["shape"]))


def test_usb_reference():
    sums = Counter()
    for n, l, w, x, y in T:
        if n.startswith("USB_") or n in ("XL1", "XL2"):
            line = g.LineString([x, y])
            sums[n] += line.length
            assert l in [0, 3]
            plane = CU[1 if l == 0 else 2, "GND"]
            # Only the pair's own layer changes need an antipad.
            voids = [g.Point(pt).buffer(d / 2 + 0.165) for m, pt, d, *_ in V if m == n]
            assert (
                line.buffer(w / 2).difference(g.union_all([plane, *voids])).area < 1e-7
            ), n
    assert len(list(g.get_parts(CU[1, "GND"]))) == 1
    assert CU[3, "USB_DP_ESD"].distance(CU[3, "USB_DM_ESD"]) == pytest.approx(
        0.1501, abs=1e-6
    )
    skew = [sums["USB_DP" + k] - sums["USB_DM" + k] for k in ("_CONN", "_ESD", "")]
    assert max(map(abs, skew)) <= 2 and abs(sum(skew)) <= 2


@pytest.mark.parametrize("cell", [2, 3])
def test_underbody(cell):
    s = a.Stack(cell)
    assert min(gap for gap, _ in clearance(s).values()) > 0
    for ref, m in fitted(s).items():
        if ref not in ("J1", "U1"):
            assert s.base - m.bounding_box()[2] <= s.base - 1.1 - 0.3, ref


def test_silkscreen_and_probe_clearance():
    text = " ".join(D["silk"])
    for token in [
        "BAT+",
        "BAT-",
        "NTC-",
        "TS",
        "JP3 CUT",
        "JP4",
        "VERIFY POLARITY",
        "USB OFF",
        "LAY WIRES TO CELL",
        "<=1.3mm",
        "1 SWDIO",
        "SWDCLK",
        "VDD MEASURE ONLY",
        "RESET NO 3V3 DRIVE",
        "REV 2A2",
    ]:
        assert token in text
    for i in range(1, 9):
        tp = pad("TP" + str(i), 1)
        assert "TP" + str(i) + " " + tp["n"] in text
        for p in P:
            if p != tp and 3 in p["layers"] and p["mask"]:
                assert shape(tp["shape"]).distance(shape(p["shape"])) >= 1.5
    for i, j in [(7, 1), (8, 6)]:
        assert 2.5 <= math.dist(F[f"TP{i}"][:2], F[f"TP{j}"][:2]) <= 4


@pytest.mark.parametrize(
    "local,target,limit",
    [
        ("C1", "U2.6", 2),
        ("C2", "U2.2", 2),
        ("C3", "U1.32", 3),
        ("C4", "U5.1", 2),
        ("C5", "U3.4", 2),
        ("C6", "U4.3", 2),
        ("C7", "U4.2", 2),
        ("C8", "U1.28", 3),
        ("C8", "U1.30", 3),
        ("C9", "U1.17", 5),
        ("C10", "U1.18", 5),
        ("Y1", "U1.17", 5),
        ("Y1", "U1.18", 5),
        ("R1", "J1.A5", 5),
        ("R2", "J1.B5", 5),
        ("R5", "U2.4", 3),
        ("R7", "U2.1", 3),
        ("R15", "U1.35", 5),
        ("R16", "U1.34", 5),
        ("R17", "J3.1", 5),
        ("R18", "J3.2", 5),
        ("U6", "J1.A6", 5),
        *[(ref, "Q1", 5) for ref in ("Q2", "Q3", "R13", "R14")],
    ],
)
def test_near(local, target, limit):
    if "." not in target:
        assert math.dist(F[local][:2], F[target][:2]) <= limit
    else:
        p = pad(*target.split("."))
        near = (
            F[local][:2]
            if local in ["Y1", "U6"]
            else next(q["xy"] for q in pads(local) if q["n"] == p["n"])
        )
        assert math.dist(near, p["xy"]) <= limit


def test_drc_and_parity(tmp_path):
    report = tmp_path / "drc.json"
    subprocess.run(
        [
            kicad_cli(),
            "pcb",
            "drc",
            "--schematic-parity",
            "--severity-all",
            "--refill-zones",
            "--format",
            "json",
            "-o",
            report,
            PCB,
        ],
        check=True,
    )
    check_report(report)


def check_report(report):
    data = json.loads(report.read_text())
    assert not data["schematic_parity"] and not data["unconnected_items"]
    assert Counter(v["type"] for v in data["violations"]) == Counter(
        ["npth_inside_courtyard", "lib_footprint_mismatch"]
    )
    assert all(v.get("excluded") for v in data["violations"])


def test_release():
    wanted = {r: c for r, c in N.comps.items() if c.get("Assembly") == "PCBA"}
    bom = {}
    for item in csv.DictReader((DIR / "BOM.csv").open()):
        for r in item["Designator"].split(","):
            assert r not in bom
            bom[r] = item
            assert (
                item["LCSC Part #"] == wanted[r]["LCSC"]
                and item["Comment"] == wanted[r]["MPN"]
            )
            assert item["Footprint"] == wanted[r]["footprint"].split(":")[1]
    assert set(bom) == set(wanted)
    cpl = list(csv.DictReader((DIR / "CPL.csv").open()))
    assert Counter(row["Designator"] for row in cpl) == Counter(wanted.keys())
    for row in cpl:
        r = row["Designator"]
        x, y, angle, l = F[r]
        assert row["Layer"] == "Bottom" and l == 3
        assert float(row["Mid X"]) == pytest.approx(
            x - 0.85 - {"U1": 1.70, "SW26": 0.55, "J1": 4.71}.get(r, 0)
        )
        assert float(row["Mid Y"]) == pytest.approx(y + 44.5)
        delta = (
            180
            if r in ["U2", "U3", "U4", "U5", "Q1", "Q2", "Q3", "Y1"]
            else -90
            if r == "U6"
            else 0
        )
        assert float(row["Rotation"]) == (180 - angle + delta) % 360
    with zipfile.ZipFile(DIR / "nano-panel.zip") as z:
        assert len(z.namelist()) == 13
        for i, l in enumerate(["F", "In1", "In2", "B"], 1):
            assert f"Copper,L{i}," in z.read("nano-" + l + "_Cu.gbr").decode()
        assert b"C2.000" in z.read("nano-NPTH.drl") and b"C0.800" in z.read(
            "nano-PTH.drl"
        )
        assert b"%TO.C,D26*" not in z.read(
            "nano-B_Paste.gbr"
        ) and b"%TO.C,R12*" not in z.read("nano-B_Paste.gbr")


def test_fasteners_and_crystal():
    for centre_xy in a.PCB_SCREWS:
        hole = g.Point(centre_xy)
        assert all(
            hole.distance(g.LineString([x, y])) >= 2.5 + w / 2 for _, _, w, x, y in T
        )
        assert all(hole.distance(g.Point(q)) >= 2.5 + d / 2 for _, q, d, *_ in V)
    x, y, *_ = F["Y1"]
    middle = g.box(x - 0.75, y - 0.9, x + 0.75, y + 0.9)
    assert all(
        c.intersection(middle).area < 1e-7 for (layer, _), c in CU.items() if layer == 3
    )
    assert CU[2, "GND"].covers(middle)
    assert not any(
        n in ["TS", "EN", "EN_HALL", "ISET", "VBAT_SENSE", "XL1", "XL2"] for n, *_ in V
    )


def test_probe_and_assembly_access():
    assert D["bridges"] == {"JP3": [0.5, 0.6]}
    j1, j2 = [shape(pad("JP4", k)["shape"]) for k in [1, 2]]
    assert j1.distance(j2) == pytest.approx(0.3)
    assert pad("JP4", 1)["n"] == "BAT_S" and pad("JP4", 2)["n"] == "VBAT"
    x, y, *_ = F["JP4"]
    resistor = g.box(x - 0.625, y - 1, x + 0.625, y + 1)
    assert all(resistor.intersection(p).area > 0.5 for p in [j1, j2])
    bodies = fitted(S)
    for r, m in bodies.items():
        if r == "JP4":
            continue
        footprint = envelope(m)
        assert not resistor.intersects(footprint)
        if S.base - m.bounding_box()[2] < 1:
            continue
        # For probe access only the raised body matters. SOT-23 leads are
        # near the board. AOS PO-00001 limits the moulding to 1.8 x 3.1.
        if r.startswith("Q"):
            u, v, *_ = F[r]
            footprint = g.box(u - 0.9, v - 1.55, u + 0.9, v + 1.55)
        assert j1.distance(footprint) >= 1.5, r
        for target, k in [("F1", 2), ("R13", 1), ("R14", 1), ("R14", 2)]:
            assert shape(pad(target, k)["shape"]).distance(footprint) >= 1, (
                target,
                k,
                r,
            )
    pcba = [r for r in bodies if r in N.comps and N.comps[r]["Assembly"] == "PCBA"]
    assert (
        min(
            envelope(bodies[r]).distance(envelope(bodies[t]))
            for r in pcba
            for t in pcba
            if r < t
        )
        >= 0.5
    )


def test_cpl_vendor_pin_axes():
    # EasyEDA public package centres at rotation zero, mm, positive Y up.
    # Use the maker's pin 2 (K) for the LED, and pin 1 for the diodes.
    anchors = {
        "U1": (-4.6501, 5.4501),
        "U2": (1.35, -0.95),
        "U3": (0.8998, -0.6499),
        "U4": (1.2351, -0.95),
        "U5": (1.14, -0.95),
        "U6": (-0.95, -1.1491),
        "Q1": (1.15, -0.95),
        "Q2": (1.15, -0.95),
        "Q3": (1, -0.95),
        "D25": (-0.75, -0.0001),
        "Y1": (-1.155, 0),
        "F1": (-1.445, 0),
        "J1": (-0.2498, 2.6109),
        "SW26": (-2.2499, 1.7),
        "SW25": (-3, 1.8499),
    }
    anchors.update({f"D{i}": (-0.65, 0) for i in range(1, 25)})
    for row in csv.DictReader((DIR / "CPL.csv").read_text().splitlines()):
        r = row["Designator"]
        if r not in anchors:
            continue
        theta = math.radians(float(row["Rotation"]))
        u, v = anchors.pop(r)
        x = float(row["Mid X"]) + 0.85 - u * math.cos(theta) + v * math.sin(theta)
        y = float(row["Mid Y"]) - 44.5 + u * math.sin(theta) + v * math.cos(theta)
        assert shape(pad(r, "A6" if r == "J1" else 1)["shape"]).covers(g.Point(x, y)), r
    assert not anchors


def test_gerber_apertures_and_coupon():
    with zipfile.ZipFile(DIR / "nano-panel.zip") as z:
        copper = z.read("nano-B_Cu.gbr").decode()
        for probe, net in [("Q3.1", "GND"), ("R14.2", "REV_DET"), ("R14.1", "BAT_S")]:
            assert f"%TO.P,INS,{probe}*%\n%TO.N,TEST_{net}*%" in copper
        mask = z.read("nano-B_Mask.gbr").decode()
        paste = z.read("nano-B_Paste.gbr").decode()
        tops = z.read("nano-F_Paste.gbr").decode()
        # Confirm paste locations against every populated pad, including
        # the 4 overlapping pairs at J1. The PTH coupon is hand soldered.
        expected = Counter(
            (round((p["xy"][0] - 0.85) * 1e6), round((p["xy"][1] + 44.5) * 1e6))
            for p in P
            if p["paste"]
            and p["layers"] == [3]
            and N.comps[p["r"]]["Assembly"] == "PCBA"
        )
        assert (
            Counter(
                (int(x), int(y)) for x, y in re.findall(r"X(\d+)Y(\d+)D03\*", paste)
            )
            == expected
        )
        assert tops.count("D03*") == 25 * 6
        assert all("R,0.900000X0.300000*" in data for data in [mask, paste])
        for point in ["X67900000Y88560000", "X67900000Y87540000", "X64162500Y88150000"]:
            assert point + "D03*" in mask and point not in paste
        for side in "FB":
            legend = z.read(f"nano-{side}_Silkscreen.gbr").decode()
            strokes = [float(w) for w in re.findall(r"%ADD\d+C,([\d.]+)", legend)]
            assert min(strokes) >= 0.15
            film = z.read("nano-" + side + "_Mask.gbr").decode()
            assert "C,2.000000*" in film
            for x in (4500000, 102550000):
                for y in (4500000, 98500000):
                    assert f"X{x}Y{y}D03*" in film


def test_power_clearances_and_thermal_vias():
    for layer in range(4):
        if (layer, "VBUS") in CU and (layer, "VBAT") in CU:
            assert CU[layer, "VBAT"].distance(CU[layer, "VBUS"]) >= 0.30
    switches = g.union_all(
        [shape(p["shape"]) for p in P if p["r"].startswith("SW") and p["layers"] == [0]]
    )
    for name in ("VBUS", "VBAT"):
        assert switches.distance(CU[0, name]) >= 0.30, name
    pin = shape(pad("U2", 5)["shape"])
    island = next(x for x in g.get_parts(CU[3, "GND"]) if x.covers(pin.centroid))
    assert (
        sum(
            n == "GND"
            and pin.distance(g.Point(xy)) <= 1.2
            and island.covers(g.Point(xy))
            for n, xy, *_ in V
        )
        >= 3
    )

    # The fixed module pad pitch leaves 0.4 mm for ROW2 to exit between
    # XL2 and VBAT_SENSE. Check routed lines separately from pad edges.
    def signal(net):
        return g.union_all(
            [
                g.LineString([x, y]).buffer(w / 2)
                for n, l, w, x, y in T
                if l == 3 and n == net
            ]
        )

    assert signal("XL2").distance(signal("ROW2")) >= 0.3


@pytest.fixture(scope="module")
def replotted(tmp_path_factory):
    """Rebuild the panel in isolation. Never overwrite the ZIP being tested."""
    root = tmp_path_factory.mktemp("panel")
    work = root / ".scratch/a2"
    work.mkdir(parents=True)
    src = root / "kicad/nano"
    src.mkdir(parents=True)
    for suffix in [".kicad_pcb", ".kicad_pro", ".kicad_dru"]:
        shutil.copy(PCB.with_suffix(suffix), src)
    shutil.copy(PCB.parent / "fp-lib-table", src)
    shutil.copytree(ROOT / "kicad/lib", root / "kicad/lib")
    cli = kicad_cli()
    kp = os.getenv(
        "KICAD_PYTHON",
        Path(cli).resolve().parents[1]
        / "Frameworks/Python.framework/Versions/Current/bin/python3",
    )
    subprocess.run([kp, ROOT / "kicad/layout/panel.py"], check=True, cwd=root)
    panel = work / "panel.kicad_pcb"
    subprocess.run(
        [
            cli,
            "pcb",
            "drc",
            "--refill-zones",
            "--save-board",
            "--severity-all",
            "--format",
            "json",
            "-o",
            work / "panel.json",
            panel,
        ],
        check=True,
    )
    check_report(work / "panel.json")
    subprocess.run(
        [
            cli,
            "pcb",
            "export",
            "gerbers",
            "--use-drill-file-origin",
            "--no-protel-ext",
            "--layers",
            "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask",
            "-o",
            str(work) + "/",
            panel,
        ],
        check=True,
    )
    return panel


def compare_gerber(panel, layers):
    with zipfile.ZipFile(DIR / "nano-panel.zip") as archive:
        for layer in layers:
            # Compare every aperture definition, flash, line and region.
            plot = (panel.parent / f"panel-{layer}.gbr").read_bytes()
            expected = re.sub(
                rb"(?m)^(?:G04 Created by|G04 #@! TF.CreationDate|%TF.CreationDate).*\n",
                b"",
                plot,
            )
            assert archive.read(f"nano-{layer}.gbr") == expected, layer


def test_gerber_copper(replotted):
    compare_gerber(replotted, ["F_Cu", "In1_Cu", "In2_Cu", "B_Cu"])


def test_mask_openings(replotted):
    # Pad openings are 1:1, including NPTH. The two solder jumpers
    # intentionally open the 0.30 mm gap between their pad halves.
    jumpers = [
        ["JP3", "B.Mask", [92.35, 17.95], [92.65, 19.45], 0],
        ["JP4", "B.Mask", [91.45, 4.65], [89.95, 4.95], 0],
    ]
    assert sorted(D["mask_items"]) == jumpers
    for ref, _, start, end, _ in jumpers:
        gap = g.box(*start, *end)
        for (layer, net), copper in CU.items():
            if layer == 3 and not (ref == "JP3" and net in {"VBAT", "VBAT_SW"}):
                assert gap.intersection(copper).area < 1e-8, (ref, net)
    # Only the eight rail fiducials have a positive mask expansion.
    panel = read(replotted)
    fiducials = [
        ["TOOLS", "margin", [x, y], 0.5]
        for x in [5.35, 103.4]
        for y in [54, -40]
        for _ in range(2)
    ]
    assert sorted(panel["mask_items"]) == sorted([*jumpers, *fiducials])
    assert all(v[-1] and v[-2] for v in panel["vias"])
    compare_gerber(replotted, ["F_Mask", "B_Mask"])
