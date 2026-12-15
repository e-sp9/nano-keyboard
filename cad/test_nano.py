"""Acceptance tests in assembly coordinates. Nothing here assumes a physical print."""

import json
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pytest
import trimesh
from bambu import MODEL, PROD, PROJECT, SETTINGS, place
from nano import LIFT, STL, A, B, axle, flexed, half, mesh, rotated
from nano import test_pin as pin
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
    data = [l, r, pin(), pin()]
    with ZipFile(PROJECT / f"{m.name}.3mf") as z:
        root = ET.fromstring(z.read(MODEL))
        settings = json.loads(z.read(SETTINGS))
        assert settings["enable_support"] == "0" and settings["layer_height"] == "0.1"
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
            close(p.ray_cast((u, y, 12), (u, y, 0))[0].position[2], m.h - 0.20)
    for x in cols:
        close(key_centers(l if x < 0 else r, (x, -40, z), (x, 40, z), 1), rows)
    for p, u in ((l, -42.5), (r, 25.5)):
        close(p.ray_cast((u, 3.6, 12), (u, 3.6, 0))[0].position[2], m.h - 0.04)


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
    # Follower width in the rotated cam frame. 45 degree ramps turn excess
    # width into axial lift. Pocket half-flat = .20, seating clearance = .03.
    worst = 0
    for angle in np.linspace(0, 180, 721):
        theta = np.deg2rad(angle)
        lift = np.clip(
            2 * np.sin(theta) + 0.18 * abs(np.cos(theta)) - 0.20 - 0.03, 0, LIFT
        )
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
    close((l ^ rotated(r, m, 90)).volume(), 0.41472)


def test_filament(pair):
    m, l, r = pair
    for p in (l, r, flexed(l, LIFT)):
        close((p ^ axle(m)).volume(), 0)
    for p, y, d in [(l, 36, 2.05), (l, 29.8, 2.05), (r, 32, 1.95)]:
        for s in [-1, 1]:
            for x in [-2, 2]:
                close(
                    abs(p.ray_cast((0, s * y, m.h), (x, s * y, m.h))[0].position[0])
                    * 2,
                    d,
                )
