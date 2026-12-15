"""Acceptance tests in assembly coordinates. Nothing here assumes a physical print."""

import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pytest
import trimesh
from bambu import MODEL, PROD, PROJECT, SETTINGS, place
from nano import (
    EDGE,
    FOOT,
    GRIP_WIDTH,
    GRIP_Y,
    LEAF_Y,
    LIFT,
    PIN_LENGTH,
    PIN_Y,
    ROOT_X,
    STL,
    STOP_Y,
    TIP_Y,
    TOOTH_IN,
    TOOTH_OUT,
    A,
    B,
    axle,
    box,
    cam_lift,
    flexed,
    gauge_pin,
    half,
    mesh,
    rotated,
    shaft,
)
from scipy.spatial import cKDTree


@pytest.fixture(scope="module", params=[A, B], ids=lambda m: m.name)
def pair(request):
    m = request.param
    return m, half(m, True), half(m, False)


def close(a, b, tol=1e-5):
    np.testing.assert_allclose(a, b, rtol=0, atol=tol)


def same(a, b):
    assert a.is_volume and b.is_volume and a.body_count == b.body_count == 1
    assert len(a.faces) == len(b.faces)
    close(a.bounds, b.bounds)
    close(a.volume, b.volume, 0.05)
    # Triangle order and roundoff differ on export.
    d, _ = cKDTree(a.triangles_center).query(b.triangles_center)
    assert d.max() < 0.00003


def test_plate(pair):
    m, l, r = pair
    data = [l, r, gauge_pin(), gauge_pin()]
    with ZipFile(PROJECT / f"{m.name}.3mf") as z:
        root = ET.fromstring(z.read(MODEL))
        settings = json.loads(z.read(SETTINGS))
        assert settings["enable_support"] == "0" and settings["layer_height"] == "0.1"
        assert 0.12 <= float(settings["elefant_foot_compensation"]) <= 0.15
        assert settings["seam_position"] == "back"
        components = {
            obj.get("id"): obj.find("{*}components/{*}component")
            for obj in root.findall("{*}resources/{*}object")
        }
        bounds = []
        for item, (stem, x, y), cad in zip(
            root.findall("{*}build/{*}item"), place(m), data, strict=True
        ):
            stl = trimesh.load_mesh(STL / f"{stem}.stl")
            same(stl, mesh(cad))
            c = components[item.get("objectid")]
            obj = ET.fromstring(z.read(c.get(f"{{{PROD}}}path").lstrip("/"))).find(
                "{*}resources/{*}object"
            )
            assert c.get("objectid") == obj.get("id")
            verts = [
                [float(v.get(k)) for k in "xyz"] for v in obj.findall(".//{*}vertex")
            ]
            faces = [
                [int(f.get(k)) for k in ("v1", "v2", "v3")]
                for f in obj.findall(".//{*}triangle")
            ]
            model = trimesh.Trimesh(verts, faces, process=False)
            for node in (c, item):
                t = np.fromstring(node.get("transform"), sep=" ")
                close(t[:9], np.eye(3).flatten())
                model.apply_translation(t[9:])
            same(stl.apply_translation((x, y, 0)), model)
            lo, hi = model.bounds
            close(lo[2], 0)
            assert lo[:2].min() > 3 and hi[:2].max() < 177
            for a, b in bounds:
                assert np.any((lo > b + 3) | (a > hi + 3))
            bounds.append((lo, hi))


def key_centers(part, start, end, index):
    edges = np.array(
        [hit.position[index] for hit in part.ray_cast(start, end)]
    ).reshape(-1, 2)
    return edges[np.diff(edges).ravel() > 15].mean(axis=1)


def test_layout(pair):
    m, l, r = pair
    z = m.h - 0.8
    rows = np.arange(-25.5, 26, 17)
    cols = np.arange(-93.5, 94, 17)
    for y in rows:
        x = np.concatenate(
            [key_centers(p, (-120, y, z), (120, y, z), 0) for p in (l, r)]
        )
        close(x, cols)
        close(np.diff(x), 17, 0.05)
        close(x[6] - x[5], 17, 0.05)
        for u in x:
            p = l if u < 0 else r
            close(p.ray_cast((u, y, 12), (u, y, 0))[0].position[2], m.h - 0.30)
    for x in cols:
        close(key_centers(l if x < 0 else r, (x, -40, z), (x, 40, z), 1), rows)
    # All 48 sites are checked, so moving a bar to D or adding a third fails.
    peaks = []
    for u in cols:
        for y in rows:
            p = l if u < 0 else r
            height = p.ray_cast((u, y - 4.9, 12), (u, y - 4.9, 0))[0].position[2]
            if (abs(u), y) == (25.5, 8.5):
                close(height, m.h - 0.10)
                peaks.append(0.2 + 0.1 * round((height - 0.2) / 0.1))
            else:
                close(height, m.h - 0.30)
    assert len(peaks) == 2 and 2 * m.h - sum(peaks) >= 0.15


def test_cap_chamfers(pair):
    m, l, r = pair
    # Compare actual top sections after all booleans, including the lug seats.
    shapes = []
    for p, sign in ((l, -1), (r, 1)):
        for ysign in [-1, 1]:
            (cap,) = [
                q
                for q in p.slice(m.h - 0.300001).decompose()
                if 190 < q.area() < 211
                and sign * q.bounds()[0] > 0
                and ysign * q.bounds()[1] > 0
            ]
            if sign < 0:
                cap = cap.mirror((1, 0))
            if ysign < 0:
                cap = cap.mirror((0, 1))
            (polygon,) = cap.to_polygons()
            sides = np.roll(polygon, 1, axis=0) - polygon
            diagonals = sides[(abs(sides[:, 0]) > 2) & (abs(sides[:, 1]) > 2)]
            assert len(diagonals) == 1
            close(*diagonals[0])
            shapes.append(cap)
    for cap in shapes[1:]:
        close(cap.area(), shapes[0].area())
        close((cap - shapes[0]).area() + (shapes[0] - cap).area(), 0)


def test_dimensions_and_stops(pair):
    m, l, r = pair
    w, h = (105.5, 8) if m == A else (113, 6)
    close((l + r).bounding_box(), [-w, -37, 0, w, 37, h + 2.1])
    folded = rotated(r, m, 0)
    close((l + folded).bounding_box(), [-w, -37, 0, 2.1, 37, 2 * h])
    close(
        np.array(l.bounding_box())[[0, 1, 3, 4]],
        np.array(folded.bounding_box())[[0, 1, 3, 4]],
    )
    # Outer case contours, excluding local slots and port.
    for depth in (0.15, 0.6, 1.5):
        a, b = l.slice(depth).hull(), folded.slice(2 * h - depth).hull()
        close((a - b).area() + (b - a).area(), 0)
    for p, x in ((l, 1), (r, -1)):
        close(p.ray_cast((x, 0, 2), (-x, 0, 2))[0].position[0], 0)
        close(p.ray_cast((50 * -x, 36, 12), (50 * -x, 36, 0))[0].position[2], h)
    for angle in [-0.1, 180.1]:
        assert (l ^ rotated(r, m, angle)).volume() > 0.01


def test_motion(pair):
    m, l, r = pair
    # Also prove the suggested lateral insertion path at the flat stop.
    for distance in np.arange(0, 5, 0.10):
        close((l ^ r.translate((distance, 0, 0))).volume(), 0)
    worst = 0
    for angle in np.linspace(0, 180, 721):
        lift = cam_lift(angle)
        moving = rotated(r, m, angle)
        leaf = flexed(l, lift)
        contact = leaf ^ moving
        assert contact.status().name == "NoError"
        worst = max(worst, abs(contact.volume()))
        assert worst < 1e-7, (angle, lift, worst)
    print(m.name, "worst mm³", worst)
    # Negative controls: a locked spring must hit the cam in each direction.
    for angle in (5, 90, 175):
        bite = l ^ rotated(r, m, angle)
        assert bite.volume() > 0.001
        assert all(
            abs(part.bounding_box()[1]) > 34
            for part in bite.decompose()
            if part.volume() > 1e-8
        )
    assert (l ^ rotated(r, m, 90)).volume() > 0.25
    # A tip shorter by .10 must still engage. A taller tip must clear after
    # extra spring travel. Crop to the crest to avoid moving the entire hinge.
    crest = l ^ box(-TOOTH_OUT, TIP_Y - 0.01, m.h - 0.18, -TOOTH_IN, LEAF_Y, m.h + 0.18)
    for offset in [-0.10, 0.10]:
        cam = rotated(r, m, 90)
        assert (crest.translate((0, offset, 0)) ^ cam).volume() > 0.001
        moved = crest.translate((0, offset, 0))
        close((moved.translate((0, LIFT - offset, 0)) ^ cam).volume(), 0)


def test_leaf_and_stop(pair):
    m, l, r = pair
    close(FOOT, 0.38)
    for p, sign in ((l, -1), (r, 1)):
        for z in [0.01, 0.2, 0.38, 0.6, m.h - 1.7]:
            x = p.ray_cast((0.5 * -sign, 0, z), (sign, 0, z))[0].position[0]
            close(sign * x, max(0, FOOT - z))
    for sign in [-1, 1]:
        for x in [ROOT_X - 0.15, ROOT_X, ROOT_X + 0.15, -20, -5]:
            y = l.ray_cast((x, sign * 38, 1), (x, sign * 33, 1))
            thickness = abs(y[0].position[1] - y[1].position[1])
            if x < ROOT_X:
                assert thickness > 2  # root fillet adds material
            else:
                close(thickness, 2)
        edges = l.ray_cast(
            (-3, sign * (TIP_Y + 0.06), m.h), (0, sign * (TIP_Y + 0.06), m.h)
        )
        width = edges[1].position[0] - edges[0].position[0]
        assert width >= 1.2
        close(width, TOOTH_OUT - TOOTH_IN)
    assert -ROOT_X - TOOTH_OUT >= 23 and 0.25 <= LIFT <= 0.30
    assert EDGE - LEAF_Y == 2
    # Nominal surface strain of a constant-section cantilever.
    strain = 1.5 * 2 * LIFT / (ROOT_X + TOOTH_OUT) ** 2
    assert strain < 0.0016


def test_filament(pair):
    m, l, r = pair
    close(PIN_LENGTH, 5.85)
    assert PIN_Y - STOP_Y >= 0.40
    close((r ^ axle(m)).volume(), 0)
    for sign in [-1, 1]:
        pin = shaft(m) if sign > 0 else shaft(m).mirror((0, 1, 0))
        wall = l.ray_cast((0, 29 * sign, m.h), (0, 38 * sign, m.h))
        close([abs(q.position[1]) for q in wall], [30.0, 30.7])
        # Ignore the intentional light press fit when checking the blind bottom.
        seat = l ^ box(-3, sign * 31.5 - 1.55, m.h - 2, 3, sign * 31.5 + 1.55, m.h + 2)
        for delta in [-0.40, 0, 0.40]:
            close((seat ^ pin.translate((0, sign * delta, 0))).volume(), 0)
        assert (seat ^ pin.translate((0, -0.50 * sign, 0))).volume() > 0.1
        # The only contact with uncompressed filament is in the short land.
        for travel in [0, LIFT]:
            leaf = flexed(l, travel)
            fit = leaf ^ pin.translate((0, sign * travel, 0))
            assert 0 < fit.volume() < 0.01
            for y in fit.bounding_box()[1::3]:
                assert abs(abs(y) - GRIP_Y - travel) < 0.40
            assert (leaf ^ pin.translate((0, sign * (travel + 0.5), 0))).volume() > 0
    for p, y, d in [(l, GRIP_Y, GRIP_WIDTH), (l, 31.4, 2.05), (r, 33, 2.02)]:
        for s in [-1, 1]:
            for x in [-2, 2]:
                close(
                    abs(p.ray_cast((0, s * y, m.h), (x, s * y, m.h))[0].position[0])
                    * 2,
                    d,
                )
    assert 1.60 < GRIP_WIDTH < 1.75
