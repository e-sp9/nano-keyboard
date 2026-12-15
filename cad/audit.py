"""Inspect relative extrusion paths, including the bearing seats, at actual layer heights."""

import json
import re
from collections import defaultdict
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import shapely as sh
from bambu import WORK, place
from nano import A, B
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def roads(lines):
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
            layers[z].append([x, y, u, v, width])
        x, y = u, v
    return layers


def contacts(tree, radius, cur, w):
    i, j = tree.query(cur, predicate="dwithin", distance=w + radius.max())
    touch = sh.distance(cur[i], tree.geometries[j]) <= w[i] + radius[j] + 1e-6
    return i[touch], j[touch]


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
    }.items():
        assert f"; {key} = {value}" in lines, key
    layers = roads(lines)
    best = np.full((2, 2), np.inf)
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
        dz = max(0, m.h - level, level - 0.1 - m.h)
        if dz > 1.3:
            continue
        for k, (_, x, y) in enumerate(place(m)[:2]):
            for j, sign in enumerate((-1, 1)):
                probe = sh.LineString([(x, y + sign * 28.75), (x, y + sign * 37.5)])
                dx = (sh.distance(cur, probe) - w).clip(0).min()
                best[k, j] = min(best[k, j], np.hypot(dx, dz))
    print(
        m.name,
        flags["prediction"],
        flags["weight"],
        len(layers),
        "floating",
        len(floating),
        floating[:5],
        "free diameter",
        best * 2,
        flush=True,
    )
    assert len(layers) == round(10 * (m.h + 2.1)) - 1
    assert not floating and best.min() > 0.875 and best.max() < 1.2


if __name__ == "__main__":
    for model in A, B:
        inspect(model)
