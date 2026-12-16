# SPDX-License-Identifier: MIT
"""The lead pads and the probe pads, read back from the footprint files.

Nothing here imports kicad/gen_footprints.py. The numbers come from the
.kicad_mod files as KiCad will load them, and are compared with the Step 1
solids. A footprint on the back side is mirrored in X when it is placed, and
KiCad counts Y downward, so a pad at (x, y) lands at (X0 - x, Y0 - y) in the
Step 1 model.
"""

import re

import pytest
import step1_architecture as a
from netlist import ROOT, load

N = load()
LIB = ROOT / "kicad" / "lib" / "nano.pretty"
PAD = re.compile(
    r'\(pad "(\w*)" (\w+) (\w+) \(at (-?[\d.]+) (-?[\d.]+)\) '
    r"\(size ([\d.]+) ([\d.]+)\) \(layers ([^)]*)\)"
)
LINE = re.compile(
    r"\(fp_line \(start (-?[\d.]+) (-?[\d.]+)\) \(end (-?[\d.]+) (-?[\d.]+)\) "
    r'\(stroke [^)]*\) \(type \w+\)\) \(layer "([^"]+)"\)'
)
BAT_ORIGIN = (78.5, 0.0)  # pcb/HANDOVER_A2.md
SWD_ORIGIN = (80.5, -9.92)
RIB_GAP = (75.0, 79.0, 3.0)  # the cut in the rib for the leads: X from, X to, |Y|


def pads(name):
    text = (LIB / f"{name}.kicad_mod").read_text()
    found = {}
    for num, kind, shape, x, y, w, h, layers in PAD.findall(text):
        assert num not in found, num
        found[num] = {
            "kind": kind,
            "shape": shape,
            "at": (float(x), float(y)),
            "size": (float(w), float(h)),
            "layers": set(re.findall(r'"([^"]+)"', layers)),
        }
    return found


def lines(name, layer):
    text = (LIB / f"{name}.kicad_mod").read_text()
    return [
        ((float(x1), float(y1)), (float(x2), float(y2)))
        for x1, y1, x2, y2, on in LINE.findall(text)
        if on == layer
    ]


def model(origin, at):
    return origin[0] - at[0], origin[1] - at[1]


def footprint_of(ref):
    lib, name = N.comps[ref]["footprint"].split(":")
    assert lib == "nano"
    return name


def box_of(solid):
    x0, y0, _z0, x1, y1, _z1 = solid.bounding_box()
    return ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0, y1 - y0)


def test_battery_pads_sit_where_step1_put_them():
    name = footprint_of("J2")
    assert name == "BAT_WirePads_4"
    found = pads(name)
    assert sorted(found) == ["1", "2", "3", "4"]
    shapes = {k: (v["shape"], v["size"]) for k, v in found.items()}
    assert shapes == {
        "1": ("rect", (2.4, 1.6)),  # BAT+, the long one
        "2": ("circle", (1.8, 1.8)),  # BAT-, the round one
        "3": ("rect", (1.0, 1.0)),  # TS
        "4": ("rect", (1.0, 1.0)),  # NTC-, ground for the second thermistor lead
    }
    for num, p in found.items():
        # copper and mask only: hand-soldered wires, no paste and no hole
        assert p["kind"] == "smd" and p["layers"] == {"F.Cu", "F.Mask"}, num
    parts = a.electronics(a.Stack())
    for num, key in (("1", "BAT+"), ("2", "BAT-"), ("3", "TS")):
        centre, size = box_of(parts[key])
        assert model(BAT_ORIGIN, found[num]["at"]) == pytest.approx(centre), key
        assert found[num]["size"] == pytest.approx(size), key
    # the net of each pad, so that the names above are the ones the schematic uses
    nets = {num: N.net("J2", num).split("/")[-1] for num in found}
    assert nets == {"1": "BAT_P", "2": "GND", "3": "TS", "4": "GND"}


def test_thermistor_ground_pad_fits_beside_the_others():
    found = pads(footprint_of("J2"))
    x, y = model(BAT_ORIGIN, found["4"]["at"])
    w, h = found["4"]["size"]
    assert (x, y, w, h) == (77.5, -2.0, 1.0, 1.0)
    # inside the cut in the rib, half a millimetre clear of its edges
    x0, x1, half = RIB_GAP
    assert x0 + 0.5 <= x - w / 2 and x + w / 2 <= x1 - 0.5
    assert abs(y) + h / 2 <= half - 0.5
    # copper to copper: 0.4 mm to TS above it, 0.3 mm to the round ground pad,
    # which is the same net, and well clear of BAT+
    ts_x, ts_y = model(BAT_ORIGIN, found["3"]["at"])
    assert ts_x == x and (ts_y - 0.5) - (y + h / 2) == pytest.approx(0.4)
    neg_x, neg_y = model(BAT_ORIGIN, found["2"]["at"])
    assert abs(neg_y - y) < h / 2  # the nearest point of the square is on its side
    assert (neg_x - 0.9) - (x + w / 2) == pytest.approx(0.3)
    pos_y = model(BAT_ORIGIN, found["1"]["at"])[1]
    assert (pos_y - 0.8) - (y + h / 2) > 2.0


@pytest.mark.parametrize("cell", [2, 3])
def test_thermistor_ground_pad_touches_no_solid(cell):
    """A wire soldered on pad 4, modelled 1.3 mm tall like the other three."""
    found = pads(footprint_of("J2"))
    x, y = model(BAT_ORIGIN, found["4"]["at"])
    s = a.Stack(cell)
    for grow in (0.0, 0.5):  # the pad itself, then a blob of solder around it
        lead = a.rect(x, y, 1.0 + grow, 1.0 + grow, s.base - 1.3, s.base)
        hits = {
            key: a.volume(solid ^ lead)
            for key, solid in a.assembly(s).items()
            if a.volume(solid ^ lead) > 1e-7
        }
        assert hits == {}, grow


def test_probe_pads_and_the_pin_1_triangle():
    name = footprint_of("J3")
    found = pads(name)
    assert sorted(found) == ["1", "2", "3", "4", "5"]
    for num, p in found.items():
        assert (p["shape"], p["size"]) == ("circle", (1.3, 1.3)), num
        assert p["at"] == (0.0, pytest.approx(2.54 * (int(num) - 3))), num
    # the same five places as the Step 1 model, pad 1 toward +Y
    centres = sorted(model(SWD_ORIGIN, p["at"]) for p in found.values())
    step1 = sorted((80.5, -15 + 2.54 * i) for i in range(5))
    assert centres == [pytest.approx(c) for c in step1]
    assert model(SWD_ORIGIN, found["1"]["at"])[1] == max(c[1] for c in centres)
    nets = {num: N.net("J3", num).split("/")[-1] for num in found}
    assert nets == {
        "1": "SWDIO_J",
        "2": "SWDCLK_J",
        "3": "VDD",
        "4": "GND",
        "5": "RESET",
    }
    pad1 = found["1"]["at"]
    for layer in ("F.SilkS", "F.Fab"):
        segments = lines(name, layer)
        assert len(segments) == 3, layer
        corners = sorted({p for seg in segments for p in seg})
        assert len(corners) == 3, layer
        # one corner is the tip: level with pad 1 and 0.3 mm from its edge
        tip = max(corners)
        assert tip == (-0.95, pad1[1]) and pad1[0] - 0.65 - tip[0] == pytest.approx(0.3)
        # the other two are the base, further out and mirrored about that level
        (bx1, by1), (bx2, by2) = (c for c in corners if c != tip)
        assert bx1 == bx2 < tip[0] and by1 + by2 == pytest.approx(2 * pad1[1])
        # every corner is nearer to pad 1 than to pad 2
        pad2 = found["2"]["at"]
        for cx, cy in corners:
            assert abs(cy - pad1[1]) < abs(cy - pad2[1]), (layer, cx, cy)
    # on the silkscreen the triangle keeps clear of the pad copper
    assert all(max(p[0] for p in seg) <= -0.95 for seg in lines(name, "F.SilkS"))
