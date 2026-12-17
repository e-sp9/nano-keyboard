"""Local probes in bed coordinates. Use the deposited paths, not preset wall count."""

import numpy as np
import shapely as sh
import step1_architecture as arch
from audit import contacts, roads
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from step2_case import END_WALL, J


def paths(lines):
    features = roads(lines, features=True)
    layers = {}
    walls = {}
    for z, segments in features.items():
        a = np.array([s[:5] for s in segments])
        assert 0 < z <= 180 and (a[:, 4] > 0).all(), ("invalid height or width", z)
        radius = a[:, 4, None] / 2
        assert (a[:, :4] >= radius).all() and (a[:, :4] <= 180 - radius).all(), (
            "out of bed",
            z,
        )
        layers[z] = a
        walls[z] = a[
            [s[5] in ("Inner wall", "Outer wall", "Overhang wall") for s in segments]
        ]
    assert list(layers) == sorted(layers) and min(layers) == 0.2, (
        "unexpected first layer or order"
    )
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
    assert np.isfinite(best), ("missing bearing", x, lo, hi)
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


def post_capacity(layer, x, y, h):
    # Section modulus at the bottom of the first layer above the 1 mm base.
    # Integrate y² dA around the centroid from the actual buffered paths.
    region = sh.box(x - 2, y - 0.25, x + 2, y + 6.25)
    lines = sh.linestrings(layer[:, :4].reshape(-1, 2, 2))
    pick = sh.intersects(lines, region)
    root = sh.union_all(sh.buffer(lines[pick], layer[pick, 4] / 2)) & region
    assert root.geom_type == "Polygon" and not root.is_empty, (
        x,
        y,
        "disconnected post",
    )
    cy = root.centroid.y

    def moment(ring):
        pts = np.asarray(ring.coords) - [x, cy]
        u, v = pts[:-1].T
        U, V = pts[1:].T
        return np.sum((u * V - U * v) * (v * v + v * V + V * V)) / 12

    inertia = abs(moment(root.exterior) + sum(moment(p) for p in root.interiors))
    modulus = inertia / max(cy - root.bounds[1], root.bounds[3] - cy)
    return 25 * modulus / (h - 1)


def top_layer(layers, x, y):
    """Test deposited material, including line widths, in descending Z order."""
    for z, a in reversed(layers.items()):
        local = a[
            (a[:, [0, 2]].min(axis=1) < x + 1)
            & (a[:, [0, 2]].max(axis=1) > x - 1)
            & (a[:, [1, 3]].min(axis=1) < y + 1)
            & (a[:, [1, 3]].max(axis=1) > y - 1)
        ]
        if not len(local):
            continue
        roads = sh.linestrings(local[:, :4].reshape(-1, 2, 2))
        if (sh.distance(roads, sh.Point(x, y)) <= local[:, 4] / 2).any():
            return z
    raise AssertionError(f"no deposit at ({x:.3f}, {y:.3f})")


def datums(key, layers, x, y, f):
    s, ref = f.stack, f.nominal

    def probe(label, points, expected, design):
        measured = [top_layer(layers, x + u, y + 38.2 + v) for u, v in points]
        print(
            f"{key} {label}: {design:.4f} -> {measured[0]:.2f} mm ({measured[0] - design:+.4f}, {len(points)} probes)"
        )
        assert np.allclose(measured, expected, atol=1e-6, rtol=0), (
            key,
            label,
            measured,
            expected,
        )

    if key.endswith("Mock"):
        # The key side is on the bed. Y is reversed in this orientation.
        for u, v, h in [
            (48, 6, 1.0),
            (96, -22, 3.4),
            (102, 2, 3.9),
            (77.5, -2, 2.3),
            (80.6, 24, 2.6),
            (107, 24, 2.7),
        ]:
            measured = top_layer(layers, x + u - 0.85, y + 33.5 - v)
            assert measured == h, (key, u, v, h, measured)
    if key.endswith("Body"):
        x += 1.7
        probe(
            "PCB",
            [
                (18.4, 0),
                (76.6, 10),
                (1.6, 0),
                *((u + 1.1, v) for u, v in arch.PCB_SCREWS),
            ],
            s.base,
            ref.base,
        )
        probe(
            "shoulder",
            [(u + 1.5, v + 1.2) for u, v in arch.CAP_SCREWS],
            s.shoulder,
            ref.h - arch.RECESS - 1,
        )
        probe("rim", [(50, -36.5), (50, 36.5)], s.h, ref.h)
    if key.lower().endswith("cover"):
        # USB opening, on the centre line. Include half of each deposited
        # ribbon. A 2 mm stack needs a continuous single wall to the seam.
        for z, a in layers.items():
            cy = y + 38.2
            crossing = a[(a[:, 1] > cy) != (a[:, 3] > cy)]
            u, v, U, V, w = crossing.T
            x_at = u + (cy - v) * (U - u) / (V - v) - x
            low = x_at[(x_at > 0) & (x_at < 3)]
            assert len(low), (key, z, "missing USB sill")
            edge = max((x_at + w / 2)[(x_at > 0) & (x_at < 3)])
            assert edge <= s.base - 3 + 0.05, (key, z, "USB opening", edge)
        probe("U1 wall", [(1.7, -24.5)], 1.20, 1.75)
        probe("SW26 wall", [(1.7, 20.5)], 1.40, 1.75)
        probe(
            "end wall",
            [(2.2, -10), (2.2, -32), (2.2, 15)],
            END_WALL,
            arch.W - arch.EDGE - 0.05,
        )


def inspect_plate(name, items, layers, walls, f):
    s = f.stack
    islands = list(floating(layers))
    assert not islands, (name, "floating islands", islands[:5])

    if name == "fit":
        print("pilot gauges", pilot_diameters(layers, *items["threads"][1:], s.base))
        _, x, y = items["pins"]
        limit = min(post_capacity(layers[1.1], x + 3 + 6 * i, y, s.h) for i in range(6))
        print(f"post bending at 25 MPa: {limit:.2f} N")
        assert limit >= 20, ("pin post below 20 N", limit)
        print(
            "pin gauges",
            [
                gauge(layers, x + 3 + i * 6, y, y + (1.1 if i < 3 else 1.52), s.h)
                for i in range(6)
            ],
        )
    for key, (_, x, y) in items.items():
        datums(key, layers, x, y, f)
        if key.endswith("Body"):
            axis = x + 1.7
            yc = y + 38.2
            counts = list(bearing(walls, axis, yc, s.h))
            assert min(counts) >= 2, (key, "bearing paths", counts)
            floor = [
                z
                for z, a in layers.items()
                if len(crossings(a, yc + 0.26, axis + 31, axis + 63))
            ]
            assert floor == [0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], (
                key,
                "floor layers",
                floor,
            )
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
            assert len(counts) == 112 and min(counts) >= 2, (
                key,
                "cover floor paths",
                counts,
            )
            print(key, "floor", len(counts), min(counts))
