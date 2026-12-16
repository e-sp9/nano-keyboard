"""Local probes in bed coordinates. Use the deposited paths, not preset wall count."""

import numpy as np
import shapely as sh
from audit import contacts, roads
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from step2_case import J


def paths(lines):
    features = roads(lines, features=True)
    layers = {}
    walls = {}
    for z, segments in features.items():
        a = np.array([s[:5] for s in segments])
        assert 0 < z <= 180 and (a[:, 4] > 0).all()
        radius = a[:, 4, None] / 2
        assert (a[:, :4] >= radius).all() and (a[:, :4] <= 180 - radius).all()
        layers[z] = a
        walls[z] = a[
            [s[5] in ("Inner wall", "Outer wall", "Overhang wall") for s in segments]
        ]
    assert list(layers) == sorted(layers) and min(layers) == 0.2
    return layers, walls


def floating(layers):
    # Components may bridge, but must touch at least one road below.
    prev = None
    for level, a in layers.items():
        cur = sh.linestrings(a[:, :4].reshape(-1, 2, 2))
        w = a[:, 4] / 2
        tree = sh.STRtree(cur)
        if prev is not None:
            supported, _ = contacts(*prev, cur, w)
            if len(set(supported)) != len(cur):
                i, j = contacts(tree, w, cur, w)
                graph = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(w),) * 2)
                n, labels = connected_components(graph, directed=False)
                for label in np.setdiff1d(np.arange(n), labels[supported]):
                    yield level, sh.total_bounds(cur[labels == label]).tolist()
        prev = tree, w


def crossings(a, y, x0, x1):
    b = a[(a[:, 1] > y) != (a[:, 3] > y)]
    x = b[:, 0] + (b[:, 2] - b[:, 0]) * (y - b[:, 1]) / (b[:, 3] - b[:, 1])
    return np.unique(x[(x0 < x) & (x < x1)].round(4))


def gauge(layers, x, lo, hi, h):
    # Conservative inscribed diameter of a stack of constant-width ribbons.
    best = np.inf
    prev = 0
    for z, a in layers.items():
        dz = max(0, prev - h, h - z)
        prev = z
        if dz > 1.2:
            continue
        cur = sh.linestrings(a[:, :4].reshape(-1, 2, 2))
        axis = sh.LineString([(x, lo), (x, hi)])
        take = sh.distance(cur, axis) < 1.6
        if not take.any():
            continue
        material = sh.union_all(
            sh.buffer(cur[take], a[take, 4] / 2, quad_segs=16)
        ) & sh.box(x - 1.6, lo, x + 1.6, hi)
        if not material.is_empty:
            best = min(best, 2 * np.hypot(dz, material.distance(axis)))
    assert np.isfinite(best)
    return round(float(best), 3)


def bearing(walls, x, y, h):
    below = max(z for z in walls if z <= h + 1e-6)
    above = min(z for z in walls if z > h + 1e-6)
    for lo, hi in J.intervals:
        mid = y + (lo + hi) / 2
        # Below the axis the +X side merges into the solid frame.
        for z, sign in [(below, -1), (above, -1), (above, 1)]:
            hits = crossings(walls[z], mid, *sorted([x, x + sign * 1.71]))
            yield len(hits)


def pilot_diameters(layers, x, y, top):
    # Last 1.5 mm of engagement, regardless of the overrun below it.
    samples = []
    for z, a in layers.items():
        if top - 1.5 < z <= top + 0.05:
            lines = sh.linestrings(a[:, :4].reshape(-1, 2, 2))
            samples.append(
                [
                    2
                    * (
                        sh.distance(lines, sh.Point(x + 4 + i * 8, y + 12))
                        - a[:, 4] / 2
                    ).min()
                    for i in range(3)
                ]
            )
    values = np.min(samples, axis=0)
    assert np.all((values > 0.5) & (values < 1.5)), values
    return values.round(3).tolist()


def inspect_plate(name, items, layers, walls, s):
    assert not list(floating(layers))
    if name == "fit":
        print("pilot gauges", pilot_diameters(layers, *items["threads"][1:], s.base))
        _, x, y = items["pins"]
        print(
            "pin gauges",
            [
                gauge(layers, x + 3 + i * 6, y, y + (1.1 if i < 3 else 1.52), s.h)
                for i in range(6)
            ],
        )
    for key, (_, x, y) in items.items():
        if key.endswith("Body"):
            axis = x + 1.7
            yc = y + 38.2
            counts = list(bearing(walls, axis, yc, s.h))
            assert min(counts) >= 2, counts
            floor = [
                z
                for z, a in layers.items()
                if len(crossings(a, yc + 0.26, axis + 31, axis + 63))
            ]
            assert floor == [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], floor
            print(
                key,
                "floor",
                len(floor),
                "bearing",
                counts,
                "gauges",
                [gauge(layers, axis, yc + lo, yc + hi, s.h) for lo, hi in J.intervals],
            )
        if key.lower().endswith("cover"):
            counts = [
                len(crossings(a, y + 20.74, x, x + 0.8))
                for z, a in walls.items()
                if 2 <= z <= 13.1
            ]
            assert len(counts) == 112 and min(counts) >= 2, counts
            print(key, "floor", len(counts), min(counts))
