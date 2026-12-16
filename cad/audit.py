"""Inspect relative extrusion paths, including the bearing seats, at actual layer heights."""

import json
import re
from collections import defaultdict
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import shapely as sh
from bambu import WORK, place
from nano import (
    EDGE,
    GRIP_Y,
    KERF,
    LEAF_CLEAR,
    LEAF_Y,
    PIN_Y,
    ROOT_X,
    STOP_Y,
    TIP_Y,
    TOOTH_IN,
    TOOTH_OUT,
    A,
    B,
)
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def roads(lines, *, features=False):
    layers = defaultdict(list)
    x = y = z = 0
    width = 0.42
    kind = "Custom"
    for line in lines:
        if line.startswith("; FEATURE:"):
            kind = line.split(":")[1].strip()
        if line.startswith("; Z_HEIGHT:"):
            z = float(line.split(":")[1])
        if line.startswith("; LINE_WIDTH:"):
            width = float(line.split(":")[1])
        if z and kind != "Custom":
            assert not line.startswith("M82")
        if not line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        params = {
            k: float(v)
            for k, v in re.findall(r"([XYE])([-+.\d]+)", line.partition(";")[0])
        }
        u, v = params.get("X", x), params.get("Y", y)
        if z and kind != "Custom" and params.get("E", 0) > 0 and (u, v) != (x, y):
            assert line.startswith(("G0 ", "G1 ")) and "Support" not in kind
            layers[z].append(
                [x, y, u, v, width, kind] if features else [x, y, u, v, width]
            )
        x, y = u, v
    return layers


def contacts(tree, radius, cur, w):
    i, j = tree.query(cur, predicate="dwithin", distance=w + radius.max())
    touch = sh.distance(cur[i], tree.geometries[j]) <= w[i] + radius[j] + 1e-6
    return i[touch], j[touch]


def feature_checks(m, layers):
    # Work on the exported paths in bed coordinates, including extrusion widths.
    best = np.full((4, 2), np.inf)  # blind journal, rotating bearing, short grip, mouth
    peaks = np.zeros((2, 3))  # cap, home bar, mating rim
    slit = np.full(2, np.inf)
    wall = np.zeros(2)
    tooth = []
    bar_layers = [[], []]
    for level, segments in layers.items():
        a = np.array(segments)
        cur = sh.linestrings(a[:, :4].reshape(-1, 2, 2))
        w = a[:, 4] / 2
        dz = max(0, m.h - level, level - 0.1 - m.h)
        for k, (_, x, y) in enumerate(place(m)[:2]):
            if level >= m.h - 0.5:
                sx = -1 if k == 0 else 1
                for i, (u, v) in enumerate([(25.5, 8.5), (25.5, 3.6), (45, 36)]):
                    patch = sh.box(
                        x + sx * u - 2.5, y + v - 0.65, x + sx * u + 2.5, y + v + 0.65
                    )
                    if (sh.distance(cur, patch) <= w).any():
                        peaks[k, i] = max(peaks[k, i], level)
                        if i == 1 and level > m.h - 0.30:
                            bar_layers[k].append(level)
            for j, sign in enumerate((-1, 1)):

                def point(u, v, x=x, y=y, sign=sign):
                    return x + u, y + v * sign

                if k == 0:
                    # Follow the slot around the tooth to its open end.
                    mid = LEAF_Y - KERF / 2
                    bend = -(LEAF_CLEAR + TOOTH_OUT) / 2

                    def room(end, point=point, mid=mid, bend=bend, cur=cur, w=w):
                        path = sh.LineString(
                            [
                                point(ROOT_X, mid),
                                point(bend, mid),
                                point(bend, end),
                                point(0.5, end),
                            ]
                        )
                        return 2 * (sh.distance(cur, path) - w).min()

                    slit[j] = min(slit[j], max(room(mid), room(LEAF_Y - 1.10)))
                # Cross the printed crest .10 mm behind its tip on both
                # layers adjoining the axis. Account for rounding at the ends.
                if k == 0 and m.h <= level <= m.h + 0.10:
                    probe = sh.LineString(
                        [
                            point(-TOOTH_OUT - 0.25, TIP_Y + 0.10),
                            point(-TOOTH_IN + 0.14, TIP_Y + 0.10),
                        ]
                    )
                    ids = sh.distance(cur, probe) <= w
                    printed = sh.intersection(
                        probe, sh.union_all(sh.buffer(cur[ids], w[ids]))
                    )
                    tooth.append(float(printed.length))
                if dz > 1.35:
                    continue
                # Clip to the axial span before measuring radii. Otherwise the
                # blind wall qualifies as a spurious radial obstruction.
                axis = sh.LineString([point(0, STOP_Y - 1), point(0, EDGE + 0.5)])
                pick = sh.distance(cur, axis) < 1.65
                if not pick.any():
                    continue
                deposit = sh.union_all(sh.buffer(cur[pick], w[pick], quad_segs=16))
                if k == 0 and level == m.h:
                    wall[j] = sh.length(
                        sh.intersection(
                            deposit,
                            sh.LineString([point(0, STOP_Y - 1), point(0, PIN_Y)]),
                        )
                    )
                spans = (
                    [
                        (0, PIN_Y, GRIP_Y - 0.65),
                        (2, GRIP_Y - 0.65, GRIP_Y + 0.65),
                        (3, GRIP_Y + 0.65, EDGE + 0.5),
                    ]
                    if k == 0
                    else [(1, PIN_Y, EDGE + 0.5)]
                )
                for index, lo, hi in spans:
                    material = sh.intersection(
                        deposit, sh.box(*point(-1.5, lo), *point(1.5, hi))
                    )
                    if not material.is_empty:
                        dx = sh.distance(material, axis)
                        best[index, j] = min(best[index, j], 2 * np.hypot(dx, dz))
    print(
        m.name,
        "heights (cap / bar / rim)",
        peaks.tolist(),
        "slits",
        slit,
        "walls",
        wall,
        "diameters (inner / rotating / grip / entry)",
        best.tolist(),
        "tooth",
        tooth,
        flush=True,
    )
    assert len(tooth) == 4 and min(tooth) >= 1.20
    assert all(
        len(zs) == 2 and np.allclose(zs, [m.h - 0.20, m.h - 0.10]) for zs in bar_layers
    )
    clearance = sum(peaks[:, 2] - peaks[:, 1])
    assert clearance >= 0.15 and np.allclose(peaks, [m.h - 0.30, m.h - 0.10, m.h])
    assert np.all((slit > 0.50) & (slit < 0.70))
    assert np.all((wall > 0.55) & (wall < 0.85))
    assert np.all((best[[0, 1, 3]] > 1.75) & (best[[0, 1, 3]] < 2.1))
    assert np.all((best[2] > 1.60) & (best[2] < 1.75))
    return float(clearance)


def inspect(m):
    d = WORK / m.name
    status = json.loads((d / "result.json").read_text())
    assert (
        status["return_code"] == 0 and not status["sliced_plates"][0]["warning_message"]
    )
    with ZipFile(d / "sliced.3mf") as z:
        info = ET.fromstring(z.read("Metadata/slice_info.config"))
        flags = {a.get("key"): a.get("value") for a in info.findall("plate/metadata")}
        assert flags["outside"] == flags["support_used"] == "false"
        assert len(info.findall("plate/object[@skipped='false']")) == 4
        lines = z.read("Metadata/plate_1.gcode").decode().splitlines()
    for key, value in {
        "curr_bed_type": "Textured PEI Plate",
        "wall_loops": "4",
        "enable_support": "0",
        "wall_generator": "arachne",
        "layer_height": "0.1",
        "enable_arc_fitting": "0",
        "elefant_foot_compensation": "0.15",
        "seam_position": "back",
    }.items():
        assert f"; {key} = {value}" in lines, key
    layers = roads(lines)
    gap = feature_checks(m, layers)
    previous = None
    floating = []
    for level, segments in layers.items():
        a = np.array(segments)
        cur = sh.linestrings(a[:, :4].reshape(-1, 2, 2))
        w = a[:, 4] / 2
        tree = sh.STRtree(cur)
        if previous is not None:
            i, j = contacts(tree, w, cur, w)
            graph = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(w),) * 2)
            n, labels = connected_components(graph, directed=False)
            supported, _ = contacts(*previous, cur, w)
            for label in np.setdiff1d(np.arange(n), labels[supported]):
                floating.append([level, sh.total_bounds(cur[labels == label]).tolist()])
        else:
            assert level == 0.2
        previous = tree, w
    print(
        m.name,
        flags["prediction"],
        flags["weight"],
        len(layers),
        "floating",
        len(floating),
        floating[:5],
        "home gap",
        round(gap, 3),
        flush=True,
    )
    assert len(layers) == round(10 * (m.h + 2.1)) - 1
    assert not floating


if __name__ == "__main__":
    for model in A, B:
        inspect(model)
