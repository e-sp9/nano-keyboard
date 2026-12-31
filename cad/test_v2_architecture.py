"""Outline, interference, stack, hinge, flex and assembly checks, v2 concept A."""

from math import pi

import numpy as np
import pytest
import v2_architecture as v
from manifold3d import CrossSection as C
from manifold3d import Manifold as M
from nano import box, mesh, rounded, union
from step1_architecture import CAP, KEY, LANDS, TRAVEL, Stack, axis, volume

LIMIT = 1e-3  # mm3, the acceptance limit for shared volume
SPECS = [v.Spec("cnc", "U"), v.Spec("cnc", "W"), v.Spec("print", "U")]
V1_CLOSED = 2 * (Stack(2).h + 0.10)  # 17.60, feet included
FACTORY = ("diodes", "ZIF", "USB", "esd", "regulator", "mcu", "module", "charger")


@pytest.fixture(scope="module", params=SPECS, ids=lambda s: f"{s.process}-{s.power}")
def build(request):
    s = request.param
    return s, (v.half(s, "R"), v.half(s, "L"))


def middle(part):
    b = np.array(part.bounding_box()).reshape(2, 3)
    return b.mean(axis=0)


# Seen from above ------------------------------------------------------------


def test_zero_bezel_outline(build):
    """48 keys and a hairline rim. No band, no frame, no hinge ears."""
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    low, high = v.extent(parts.values())
    size = high - low
    assert 205.5 <= size[0] <= 207.0 and 69.5 <= size[1] <= 71.0
    if not s.printed:
        assert size == pytest.approx([206.6, 70.6, s.h + s.lug + v.FOOT])
    # The shadow of the whole assembly is one plain rounded rectangle.
    shadow = union(list(parts.values())).project()
    plain = C([rounded(size[0], size[1], v.CORNER_R)])
    assert (shadow - plain).area() < 1e-3
    assert (plain - shadow).area() < 0.05
    # The same margin on all four sides, measured from the 17 mm grid.
    margin = (size[:2] - [12 * 17, 4 * 17]) / 2
    assert margin == pytest.approx([s.rim - 0.2] * 2)
    assert margin.max() <= 1.5
    # Keys reach the rim on every side: 0.15 to the largest measured cap.
    caps = [p for k, p in parts.items() if "_key" in k]
    a, b = v.extent(caps)
    assert b[:2] - a[:2] == pytest.approx([11 * 17 + CAP, 3 * 17 + CAP])
    assert (size[:2] - (b - a)[:2]) / 2 == pytest.approx([s.rim + 0.15] * 2)
    # Smaller than the first mock-up (211 x 74) and round 1 (207 x 86.6).
    assert size[0] < 211 and size[1] < 74


def test_only_keys_and_rim_show_from_above(build):
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    inside = C([rounded(2 * v.XI, 2 * v.YI, 1.5)])
    top = box(-200, -200, s.face + 2, 200, 200, 50)
    for name, part in parts.items():
        over = (part ^ top).project()
        if "_key" in name or over.is_empty():
            continue
        kind = name[2:]
        if kind == "tray":
            # Nothing of the case reaches over the key field.
            assert (over ^ inside).area() < 1e-3
        elif kind == "leaf":
            assert (
                over - C.square((0.40 if s.printed else 0.36, 70), center=True)
            ).area() < 1e-6
        else:
            # Black magnets between four caps, and the pins inside the lugs.
            assert kind.startswith(("shut", "pin")), name
            assert over.area() < 2.5


def test_pitch(build):
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    spots = [middle(p)[:2].round(6) for k, p in parts.items() if "_key" in k]
    assert len(spots) == 48
    columns, rows = (np.unique(np.array(spots)[:, i]) for i in (0, 1))
    assert len(columns) == 12 and len(rows) == 4
    assert np.diff(columns) == pytest.approx(17.0, abs=1e-6)
    assert np.diff(rows) == pytest.approx(17.0, abs=1e-6)
    # Sixth to seventh column, across the hinge.
    assert columns[6] - columns[5] == pytest.approx(17.0, abs=1e-6)


def test_hinge_stays_in_the_rim(build):
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    above = box(-200, -200, s.h + 0.01, 200, 200, 50)
    for name, part in parts.items():
        over = part ^ above
        if not over.is_empty():
            for piece in over.decompose():
                x, y, _, X, Y, _ = piece.bounding_box()
                assert max(-x, X) <= s.lug + 1e-6, name
                assert v.YI - 1e-7 <= min(abs(y), abs(Y)), name
                assert max(abs(y), abs(Y)) <= s.d + 1e-6, name
    assert 2 * s.lug < 3.4 or s.printed  # mm along x, 1.5 along y


# Motion ---------------------------------------------------------------------


@pytest.mark.parametrize("opening", v.ANGLES)
def test_no_interference(build, opening):
    s, halves = build
    parts = v.assembly(s, opening, halves=halves)
    assert sum("_key" in k for k in parts) == 48 and len(parts) > 85
    assert all(p.volume() > 0 for p in parts.values())
    shared = list(v.collisions(parts, floor=0.0))
    assert sum(volume for *_, volume in shared) < LIMIT
    # Also as one boolean between everything that turns and everything that stays.
    fixed = union([p for k, p in parts.items() if k.startswith("R_")])
    moving = union([p for k, p in parts.items() if k.startswith("L_")])
    assert volume(fixed ^ moving) < LIMIT
    assert volume(parts["fpc"] ^ (fixed + moving)) < LIMIT


@pytest.mark.parametrize("process", ["cnc", "print"])
@pytest.mark.parametrize("travel", [0, TRAVEL / 2, TRAVEL])
def test_wired_sweep(process, travel):
    s = v.Spec(process)
    halves = v.half(s, "R", travel), v.half(s, "L", travel)
    worst = 0.0
    for opening in range(0, 181, 5):
        parts = v.assembly(s, opening, halves=halves)
        shared = list(v.collisions(parts, floor=0))
        total = sum(x for *_, x in shared)
        assert total < 1e-6, (opening, shared)
        worst = max(worst, total)
    print(f"{process} U {travel:.1f} mm, 37 angles, max overlap {worst:.6f} mm3")


def test_fine_sweep():
    s = v.Spec()
    clip = box(-16, -99, -1, 16, 99, 12)
    right = union([p ^ clip for p in (v.half(s, "R") | v.shafts(s)).values()])
    left = union([p ^ clip for p in v.half(s, "L").values()])
    for opening in np.arange(0, 180.1, 2.5):
        turned = v.turn(left, s, opening)
        assert volume(right ^ turned) < LIMIT, opening
        flex = union(list(v.Flex(s, opening).parts().values()))
        assert volume(flex ^ right) < LIMIT, opening
        assert volume(flex ^ turned) < LIMIT, opening


def test_checker_can_fail(build):
    """Moved parts must be reported, or zero above means nothing."""
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    parts["L_tray"] = parts["L_tray"].translate((0.05, 0, 0))
    assert sum(x for *_, x in v.collisions(parts)) > 1
    # No relief for the lug, half open.
    blunt = halves[1]["tray"] + v.mirrored(box(0, 33.8, 6, 2, 34.4, s.h))
    assert volume(v.turn(blunt, s, 90) ^ halves[0]["tray"]) > 0.5


@pytest.mark.parametrize("opening", v.ANGLES)
def test_full_stroke(build, opening):
    """All keys held at the bottom of the stroke, folded or not."""
    s = build[0]
    halves = v.half(s, "R", TRAVEL), v.half(s, "L", TRAVEL)
    parts = v.assembly(s, opening, halves=halves)
    assert sum(x for *_, x in v.collisions(parts)) < LIMIT
    # The connector under one key: below its frame and its lowest skirt.
    shell = halves[0]["USB"].bounding_box()[5]
    skirt = s.face + KEY - 2.25 - TRAVEL
    assert s.face - shell == pytest.approx(0.05)
    assert skirt - shell == pytest.approx(0.129)
    assert halves[0]["USB"].min_gap(halves[0]["key04"], 1) >= 0.05 - 1e-6


# Thickness ------------------------------------------------------------------


def test_closed_thickness(build):
    s, halves = build
    parts = v.assembly(s, 0, halves=halves)
    low, high = v.extent(parts.values())
    size = high - low
    assert size[2] == pytest.approx(v.closed_thickness(s), abs=1e-6)
    assert size[2] == pytest.approx(16.0, abs=1e-6)
    assert size[2] < V1_CLOSED - 1.5
    assert size[:2] == pytest.approx([s.w + s.lug, 2 * s.d])
    # Facing keys stay apart by the intended gap, with no spare air.
    pairs = [
        parts[f"R_key{r * 6 + c:02}"].min_gap(parts[f"L_key{r * 6 + 5 - c:02}"], 2)
        for r in range(4)
        for c in range(6)
    ]
    assert pairs == pytest.approx([2 * v.HALF_GAP] * 24, abs=1e-6)
    assert 0.4 <= pairs[0] <= 0.6


def test_usb_sets_the_thickness():
    s = v.Spec()
    # Label, shell, solder and key leave nothing to take out in between.
    column = v.LABEL + v.SHELL_GAP + v.SHELL + v.SOLDER + KEY + v.HALF_GAP
    assert 2 * (v.FOOT + column) == pytest.approx(v.closed_thickness(s))
    # Shell and key alone, with no case at all, are already above 14.2.
    assert 2 * (v.SHELL + KEY) == pytest.approx(14.578)
    # The space this leaves under the board, and what else it could hold.
    assert s.base - v.FLOOR == pytest.approx(1.76)
    assert v.thickness_with(1.76) == pytest.approx(16.0)
    # Without a USB shell under a key: only the 1.0 connector for the ribbon,
    # over 0.35 of ribbon and sled.
    assert v.thickness_with(1.35) == pytest.approx(15.18)
    # MDBT50Q-1MV2, 2.25 at most, plus 0.10.
    assert v.thickness_with(2.35) == pytest.approx(17.18)


def test_wireless_fits_the_same_case():
    wired, wireless = v.Spec("cnc", "U"), v.Spec("cnc", "W")
    assert v.closed_thickness(wired) == v.closed_thickness(wireless)
    right = v.half(wireless, "R")
    cell = right["cell"].bounding_box()
    assert wireless.base - cell[5] >= 0.1 * v.CELL[4]  # swelling
    # No metal below, beside or right above the end of the module.
    x, y, z = v.WINDOW
    zone = box(x, -y, 0, 120, y, z)
    for name, part in right.items():
        if name.startswith(("tray", "open", "shut", "screw", "nut", "USB")):
            assert volume(zone ^ part) < LIMIT, name
    assert volume(zone ^ right["module"]) > 10


# Board ----------------------------------------------------------------------


def test_factory_parts_are_on_one_side(build):
    s, halves = build
    for parts in halves:
        assert len(parts["pcb"].decompose()) == 1
        x, y, _, X, Y, _ = parts["pcb"].bounding_box()
        assert X - x < 101 and Y - y < 68
        for name, part in parts.items():
            if name in FACTORY:
                z, Z = part.bounding_box()[2::3]
                # Only the USB shell and its tabs enter the board.
                assert Z <= s.base + 1e-9 or name == "USB", name
                assert z >= v.FLOOR + 0.3 or name == "USB", name
        # Pegs end inside the board, so the underside is free everywhere.
        assert parts["key00"].bounding_box()[2] - s.base == pytest.approx(0.20)
    # Before the switches, nothing stands on the upper face: one stencil pass.
    above = box(-200, -99, s.face, 200, 99, 50)
    for name in FACTORY:
        if name in halves[0]:
            assert (halves[0][name] ^ above).is_empty()


def lost_pads(key, cuts):
    """Share of each solder land of a switch that the cuts take away."""
    for x, y, w, d in LANDS:
        pad = C.square((w, d), center=True).translate((key[0] + x, key[1] + y))
        yield 1 - (pad - cuts).area() / pad.area()


def usb_cuts():
    m = v.MOUTH
    cut = [C.square((9.24, 40)).translate((v.USB_X - 4.62, m - 6.70))]
    for x, y, w, d in v.usb_slots(None):
        cut.append(C.square((w, d), center=True).translate((x, y)))
    return union_flat(cut)


def union_flat(parts):
    total = parts[0]
    for part in parts[1:]:
        total = total + part
    return total


def test_switch_lands_around_the_connector():
    cuts = usb_cuts()
    lost = list(lost_pads((v.USB_X, v.USB_Y), cuts))
    # Two mechanical corners lose a twentieth, both contacts stay whole.
    assert sorted(lost)[-2:] == pytest.approx([0.05, 0.05], abs=0.01)
    assert lost[4:] == pytest.approx([0, 0], abs=1e-6)
    for x in (59.5, 93.5):
        assert max(lost_pads((x, v.USB_Y), cuts)) == pytest.approx(0, abs=1e-6)
    # In the gap between two rows at the side the cut would take whole lands.
    side = cuts.translate((-v.USB_X, -v.MOUTH)).rotate(-90)
    side = side.translate((v.Spec().w - 0.1, 17.0))
    for y in (8.5, 25.5):
        assert max(lost_pads((93.5, y), side)) > 0.9


# Hinge ----------------------------------------------------------------------


def test_truncated_bore():
    s = v.Spec("print")
    profile = v.pin_section(s)
    assert s.lug == 1.77
    assert profile.bounds() == pytest.approx((-0.87, -0.98, 0.87, 1.020366), abs=1e-6)
    points = profile.to_polygons()[0]
    roof = points[points[:, 1] > 1]
    assert np.ptp(roof[:, 0]) == pytest.approx(0.64)
    slopes = np.diff(np.vstack([points, points[0]]), axis=0)
    long = slopes[np.linalg.norm(slopes, axis=1) > 0.3]
    assert np.sort(abs(long[:, 1])) == pytest.approx(
        [0, 0.87 / np.sqrt(2) - 0.32, 0.87 / np.sqrt(2) - 0.32]
    )
    assert s.lug - np.linalg.norm(points, axis=1).max() >= 0.70
    assert (C.circle(0.86, 128) - profile).is_empty()
    cnc = v.Spec()
    assert v.pin_section(cnc).to_polygons()[0] == pytest.approx(
        C.circle(0.82, 64).to_polygons()[0]
    )
    for side, (a, b) in zip("RL", s.lugs):
        # Section the actual tray inside each lug, away from the blind end.
        body = v.tray(s, side)[0].rotate((-90, 0, 0))
        section = body.slice(-(a + b) / 2).translate((0, -s.h))
        opening = C.circle(1.2, 64) - section
        assert (opening - profile).area() + (profile - opening).area() < 1e-6


def test_stops(build):
    s, halves = build
    right, left = halves
    touch = right["tray"].translate((-1e-3, 0, 0)) ^ left["tray"]
    area = volume(touch) / 1e-3
    assert area > 100  # mm2 of metal in contact at 180 degrees
    if s.printed:
        assert area > 128
        for body in (right["tray"], v.mirrored(left["tray"])):
            for z in (0.01, 0.1, 0.24, 0.26):
                assert body.slice(z).bounds()[0] == pytest.approx(max(0, 0.25 - z))
    assert s.h - middle(touch)[2] > 3.5  # lever arm below the axis
    # Closed, the rims meet all the way round.
    over = v.turn(left["tray"], s, 0).translate((0, 0, -1e-3))
    rim = volume(over ^ right["tray"]) / 1e-3
    assert rim > 150
    # It cannot go past flat, nor past closed.
    assert volume(v.turn(left["tray"], s, 180.5) ^ right["tray"]) > 0.1
    assert volume(v.turn(left["tray"], s, -0.5) ^ right["tray"]) > 0.1
    # Support close to the seam, so typing in the middle cannot sag.
    for name in ("foot_front", "foot_rear"):
        assert right[name].bounding_box()[0] < 4.0


def test_pins_are_captive(build):
    s, halves = build
    trays = halves[0]["tray"] + halves[1]["tray"]
    leaves = halves[0]["leaf"] + halves[1]["leaf"]
    for i, out in enumerate((1, -1)):
        pin = v.shafts(s)[f"pin{i}"]
        assert volume(pin ^ trays) < LIMIT
        # Outwards: the blind end of the outer lug. Inwards: the leaf ends.
        assert (
            volume(pin.translate((0, (0.15 if s.printed else 0.10) * out, 0)) ^ trays)
            > 0.05
        )
        assert volume(pin.translate((0, -0.30 * out, 0)) ^ leaves) > 0.005
        # Before the boards go in, the pin slides out towards the keys.
        for reach in np.linspace(0, 1.4, 8):
            moved = pin.translate((0, -reach * out, 0))
            assert volume(moved ^ trays) < LIMIT
    # Grip in both lugs, and no hole in the outer face.
    y, Y = v.shafts(s)["pin0"].bounding_box()[1::3]
    for a, b in s.lugs:
        assert min(Y, b) - max(y, a) >= 0.45 - 1e-7
    outside = box(-3, s.d - 0.05, 0, 3, s.d + 1, 20)
    assert volume(axis(0, s.h, 0.8, s.d - 0.05, s.d) - (trays ^ outside)) < LIMIT


def test_closed_spine(build):
    s, halves = build
    parts = v.assembly(s, 0, halves=halves)
    leaves = [parts["R_leaf"], parts["L_leaf"]]
    for name, part in parts.items():
        if "_key" in name:
            assert min(part.min_gap(p, 5) for p in leaves) >= 0.15 - 1e-7, name
            assert part.min_gap(parts["fpc"], 5) >= 0.10, name
    # The black ribbon lies behind the seam face, inside the outline.
    assert parts["fpc"].bounding_box()[0] >= 0.10
    # Seen square on, only the parting line is left between the halves.
    near = box(-3, -40, -1, 1, 40, 2 * s.h + 1)
    names = ("R_tray", "L_tray", "R_leaf", "L_leaf", "R_shoe", "L_shoe", "fpc")
    names += tuple(k for k in parts if "_veil" in k)
    skin = union([parts[k] for k in names]) ^ near
    seen = skin.rotate((0, 90, 0)).project()
    back = C.square((2 * s.h, 67.2)).translate((0, -33.6))
    open_area = (back - seen).area()
    slits = 0.101 * 67.2 + 2 * 1.2 * s.h  # parting line, ribbon sides
    assert open_area <= slits + 10 * 2 * 0.25  # and round the magnets


# Flexible circuit -----------------------------------------------------------


def bend_radius(path, reach=0.25):
    """Circle through points 0.25 mm before and after, all along the path."""
    run = np.r_[0, np.hypot(*np.diff(path, axis=0).T).cumsum()]
    at = np.arange(reach, run[-1] - reach, 0.02)
    a, b, c = (
        np.column_stack([np.interp(at + d, run, path[:, i]) for i in (0, 1)])
        for d in (-reach, 0, reach)
    )
    u, w, d = b - a, c - b, c - a
    cross = np.abs(u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0])
    size = [np.hypot(*q.T) for q in (u, w, d)]
    return size[0] * size[1] * size[2] / (2 * np.maximum(cross, 1e-9))


@pytest.mark.parametrize("opening", np.arange(0, 181, 15))
def test_flex_path(opening):
    s = v.Spec()
    f = v.Flex(s, float(opening))
    assert v.R_WRAP >= v.R_MIN
    assert bend_radius(f.path).min() >= v.R_MIN
    # One fixed length at every angle: the stems give what the fold takes.
    assert f.length == pytest.approx(v.Flex(s, 180).length, abs=1e-9)
    run = np.hypot(*np.diff(f.path, axis=0).T).sum()
    assert run == pytest.approx(f.length, abs=0.01)
    # The strands bend sideways within what copper and polyimide can repeat.
    edge, copper = f.strain
    assert edge < 0.005 and copper < 0.0025
    assert f.travel == pytest.approx(5.97, abs=0.01)
    assert abs(f.offset) <= f.travel / 2 + 0.01


def test_flex_layout(build):
    s, halves = build
    assert v.FPC_W == pytest.approx((v.CORES + 1) * 0.5)
    for opening in v.ANGLES:
        parts = v.Flex(s, opening).parts()
        assert len(parts["fpc"].decompose()) == 1
        # Ribbon and strands never leave the lowest 0.4 of the case, except
        # at the seam and at the connectors.
        flat = parts["fpc"] ^ box(3.1, -22, -1, 40, 40, 9)
        assert flat.bounding_box()[5] <= v.FLOOR + 0.16
        # The spring always pulls: longer when closed, never slack.
        x, *_, X, _, _ = parts["R_sled"].bounding_box()
        assert x >= 3.05 and X < 15.0
        for name, part in halves[0].items():
            if not name.startswith(("ZIF", "shoe", "anchor")):
                assert parts["fpc"].min_gap(part, 1) >= 0.049, name
    # A rolling loop of the same radius would need this much height.
    assert 2 * v.R_WRAP + v.FPC_T == pytest.approx(3.2)
    assert s.base - v.FLOOR < 3.2 - 1.4


def test_ribbon_and_shoe_drop_in_from_above(build):
    s, halves = build
    y = v.FPC_Y
    above = box(0, y - 2.75, v.FPC_Z - 0.06, 3.0, y + 2.75, s.h + 5)
    for h in halves:
        tray = h["tray"] if h is halves[0] else v.mirrored(h["tray"])
        assert volume(above ^ tray) == 0


# Walls ----------------------------------------------------------------------


def thickness(part, extra=2500):
    """Distance through the part to a roughly parallel face, by ray casting."""
    m = mesh(part)
    tri, normal, area = m.triangles, m.face_normals, m.area_faces
    rng = np.random.default_rng(7)
    first = np.flatnonzero(area > 1e-3)
    pick = np.r_[first, rng.choice(len(area), extra, p=area / area.sum())]
    uv = rng.random((len(pick), 2))
    uv[uv.sum(axis=1) > 1] = 1 - uv[uv.sum(axis=1) > 1]
    uv[: len(first)] = 1 / 3
    t = tri[pick]
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    at = t[:, 0] + uv[:, :1] * (t[:, 1] - t[:, 0]) + uv[:, 1:] * (t[:, 2] - t[:, 0])
    found = np.full(len(at), np.inf)
    for i in range(0, len(at), 256):
        ray = -normal[pick[i : i + 256]][:, None]
        source = at[i : i + 256][:, None] + ray * 1e-5
        p = np.cross(ray, e2[None])
        det = (p * e1).sum(axis=-1)
        miss = np.abs(det) < 1e-12
        det = np.where(miss, 1.0, det)
        q = source - tri[None, :, 0]
        u = (q * p).sum(axis=-1) / det
        q = np.cross(q, e1[None])
        w = (ray * q).sum(axis=-1) / det
        r = (e2 * q).sum(axis=-1) / det
        hit = ~miss & (u >= 0) & (w >= 0) & (u + w <= 1) & (r > 0)
        r = np.where(hit, r, np.inf)
        j = r.argmin(axis=1)
        k = np.arange(len(j))
        parallel = (normal[j] * ray[:, 0]).sum(axis=1) > 0.94
        found[i : i + 256][parallel] = r[k, j][parallel]
    return at, found


def test_wall_measurement():
    plate = M.cube((20, 10, 0.7))
    assert thickness(plate, 200)[1].min() == pytest.approx(0.7, abs=1e-4)


# Places in the 6061 case under 0.80, and why they may be.
THIN = {
    # Two lugs share one rim: 0.60 and 0.80, the outer one with a 0.30 skin.
    "hinge": lambda s, p: (
        (p[:, 0] < s.relief + 0.05)
        & (abs(p[:, 1]) > v.YI - 0.05)
        & (p[:, 2] > s.h - s.relief - 0.05)
    ),
}


@pytest.mark.parametrize("process", ["cnc", "print"])
@pytest.mark.parametrize("side", ["R", "L"])
def test_case_walls(process, side):
    s = v.Spec(process)
    at, wall = thickness(v.tray(s, side)[0])
    at[:, 0] = abs(at[:, 0])
    listed = np.any([f(s, at) for f in THIN.values()], axis=0)
    assert wall[~listed].min() >= 0.80 - 0.005
    assert wall[listed].min() >= 0.30 - 0.005
    assert s.lug - s.bore / 2 >= 0.80


def test_pockets_open_to_the_top(build):
    """One undercut in the whole case: the slot under the rear rim."""
    s, _ = build
    for side in "RL":
        body, window = v.tray(s, side)
        body = body + window
        for z in np.arange(v.BOTTOM_R, s.h - 0.7, 0.10):
            here, over = body.slice(z), body.slice(z + 0.10)
            hidden = over - here
            zone = C.square((200, 0.57)).translate((0, v.YI - 0.01))
            lug = C.square((2 * s.lug + 0.02, 200), center=True)
            mouth = C.square((9.4, 9)).translate((v.USB_X - 4.7, v.YI))
            assert (hidden - zone - lug - mouth).area() < 0.02, (side, z)


# Fasteners and assembly -----------------------------------------------------


def test_fasteners(build):
    s, halves = build
    screws = [p for h in halves for k, p in h.items() if k.startswith("screw")]
    assert len(screws) == 4
    assert len({round(p.volume(), 6) for p in screws}) == 1
    assert v.SEAT + v.LENGTH - v.CLAMP >= v.THREAD  # 1.70 of thread in steel
    assert v.SEAT + v.LENGTH < s.face - 0.10  # and clear of the switch
    for h in halves:
        for i in range(2):
            # Seen from below, the head is wholly behind the rubber foot.
            head = h[f"screw{i}"] ^ box(-200, -99, 0, 200, 99, v.SEAT - 0.01)
            assert (head.project() - h["foot_front"].project()).area() < 1e-6
            assert head.bounding_box()[2] >= v.RECESS + 0.09
    # Outside, the case has one opening: the USB mouth.
    for h, side in zip(halves, "RL"):
        case = h["tray"] + h.get("window", M()) + h.get("label", M())
        skin = v.outer(s) ^ box(-200, s.d - 0.20, 0.01, 200, 99, s.h)
        half = box(2, -99, -1, 200, 99, 50)
        if side == "L":
            half = v.mirrored(half)
        missing = (skin ^ half) - case
        if side == "R":
            mouth = box(v.USB_X - 4.6, 0, 0.1, v.USB_X + 4.6, 99, s.face + 0.08)
            assert missing.volume() > 5
            missing -= mouth
        assert missing.volume() < LIMIT
        front = v.outer(s) ^ box(-200, -99, 0.01, 200, -s.d + 0.20, s.h)
        assert ((front ^ half) - case).volume() < LIMIT


def module(parts, side):
    """What is lowered as one piece. The rear row of caps comes later."""
    names = ("pcb", "shoe", "anchor", "post", "nut0", "nut1", "shut0", "shut1", "tape")
    load = [parts[k] for k in (*names, *FACTORY) if k in parts]
    rear = v.seats(side)[0][1]
    for i, (x, y) in enumerate(v.seats(side)):
        key = parts[f"key{i:02}"]
        if y == rear:
            key = key ^ box(x - 6.76, y - 7.4, 0, x + 6.76, y + 7.4, 99)
            key = key ^ box(-200, -99, 0, 200, y + 7.01, 99)
        load.append(key)
    flex = v.Flex(v.Spec(), 180)
    ribbon = [flex.flat(), *flex.pull()]
    load += ribbon if side == "R" else [v.mirrored(p) for p in ribbon]
    return union(load)


def pose(load, s, tilt, back=0.0, lift=0.0):
    """Turn about the rear edge of the board, front end up."""
    y, z = v.TONGUE[2], (s.base + s.face) / 2
    turned = load.translate((0, -y, -z)).rotate((-tilt, 0, 0))
    return turned.translate((0, y - back, z + lift))


def insertion():
    """Tilt, distance forward of the slot, height above it."""
    steep = 11.0
    steps = [(steep, 1.7, z) for z in np.linspace(12, 0, 13)]
    steps += [(steep, b, 0) for b in np.linspace(1.7, 0.4, 9)]
    steps += [(a, 0.4, 0) for a in np.linspace(steep, 5, 9)]
    steps += [(5, b, 0) for b in np.linspace(0.4, 0, 5)]
    return steps + [(a, 0, 0) for a in np.linspace(5, 0, 21)]


def test_board_goes_in(build):
    """Rear edge down into the slot under the rim, then lower the front."""
    s, halves = build
    for side, parts in zip("RL", halves):
        case = parts["tray"] + parts["leaf"] + parts.get("window", M())
        load = module(parts, side)
        for step in insertion():
            assert volume(pose(load, s, *step) ^ case) < LIMIT, (side, step)
        # The label goes on last, the shell passes its opening before.
        if "label" in parts:
            away = parts["label"].translate((0, 0, -0.5))
            assert volume(away ^ union([case, load])) < LIMIT


def test_board_is_held(build):
    _, halves = build
    for parts in halves:
        case, plate = parts["tray"], parts["pcb"]
        # Rear edge under the rim, front screws into steel nuts on the board.
        assert volume(plate.translate((0, 0, 0.15)) ^ case) > 3
        assert volume(plate.translate((0, 0, -0.10)) ^ case) > 3
        # Plug forces: the slot bottom, the front step and the locators.
        assert volume(plate.translate((0, 0.20, 0)) ^ case) > 3
        assert volume(plate.translate((0, -0.20, 0)) ^ case) > 3
        assert volume(plate.translate((0.20, 0, 0)) ^ case) > 0.05
        assert volume(plate.translate((-0.20, 0, 0)) ^ case) > 0.05
        for i in range(2):
            nut = parts[f"nut{i}"]
            assert volume(nut.translate((0, 0, -0.1)) ^ case) > 0.3


def test_usb_mouth():
    s = v.Spec()
    right = v.half(s, "R")
    assert right["USB"].min_gap(right["tray"], 1) >= 0.09
    assert right["USB"].min_gap(right["label"], 1) == pytest.approx(0.05)
    assert s.d - v.MOUTH == pytest.approx(0.15)
    # On a table only a plug body up to 4.06 thick fits below its axis.
    assert 2 * (v.usb_axis(s) + v.FOOT) == pytest.approx(4.06)


def test_parts_fit_the_a1_mini():
    s = v.Spec("print")
    for side in "RL":
        body = v.half(s, side)["tray"]
        b = np.array(body.bounding_box()).reshape(2, 3)
        size = np.sort((b[1] - b[0])[:2])
        assert size[1] < 180 - 10 and size[0] < 180 - 10
        assert len(body.decompose()) == 1
        assert mesh(body).is_volume
    # Both trays on one plate with 5 mm between them.
    assert 2 * 71.0 + 5 < 180
    assert s.w + s.lug < 180


# Numbers quoted in the proposal ---------------------------------------------


BR, MU0 = 1.43, 4e-7 * pi  # N52


def sheet(z, area, shared):
    """Pull between two charged faces z apart, from their autocorrelation."""
    return BR**2 / (4 * pi * MU0) * 1e-6 * (shared * z / area**1.5).sum()


def bar_pull(a, b, long, gap):
    """Two equal bar magnets, faces a by b, attracting across the gap."""
    n = 1200
    u, w = (np.arange(n) + 0.5) * a / n, (np.arange(n) + 0.5) * b / n
    shared = 4 * np.outer(a - u, b - w) * a * b / n**2
    far = np.add.outer(u**2, w**2)
    f = [sheet(z, far + z * z, shared) for z in (gap, gap + long, gap + 2 * long)]
    return f[0] - 2 * f[1] + f[2]


def disc_pull(d, long, gap):
    n = 20000
    q = (np.arange(n) + 0.5) * d / n
    same = d * d / 2 * np.arccos(q / d) - q / 2 * np.sqrt(d * d - q * q)
    shared = same * 2 * pi * q * d / n
    f = [sheet(z, q * q + z * z, shared) for z in (gap, gap + long, gap + 2 * long)]
    return f[0] - 2 * f[1] + f[2]


def holding():
    """Moments about the axis in N mm, free space, no friction."""
    s = v.Spec()
    gap = 2 * v.OPEN_X[0]
    opened = sum(bar_pull(b - a, 1.5, 2.0, gap) for a, b in v.OPEN_Y)
    apart = 2 * (s.h - s.base - v.SHUT_L)
    return {
        "open": opened * (s.h - sum(v.OPEN_Z) / 2),
        "shut": len(v.SHUT_Y) * disc_pull(v.SHUT_D, v.SHUT_L, apart) * v.SHUT_X,
        "weight": v.mass(s) / 2 * 9.81e-3 * s.w / 2,
    }


def test_magnets_hold_both_ends():
    # The two formulas agree on magnets of equal face area.
    side = 4 * (pi / 4) ** 0.5
    assert bar_pull(side, side, 3, 1.6) == pytest.approx(disc_pull(4, 3, 1.6), rel=0.03)
    hold = holding()
    assert hold["open"] > 50
    assert hold["shut"] > 2 * hold["weight"]


def ribbon_pull():
    """Tension that bends the ribbon fully onto the shoe, from its energy."""
    stiffness = 4000 * v.FPC_W * v.FPC_T**3 / 12  # N mm2, polyimide 4 GPa
    return stiffness / (2 * v.R_WRAP**2)


def stop_arm(s):
    """Distance from the axis to the resultant on the 180 degree stop."""
    touch = v.half(s, "R")["tray"].translate((-1e-3, 0, 0)) ^ v.half(s, "L")["tray"]
    z = np.arange(0.05, s.h, 0.05)
    area = np.array([touch.slice(h).area() for h in z])
    arm = s.h - z  # pressure grows with the distance from the axis
    return (area * arm**2).sum() / (area * arm).sum()


def test_strength():
    s = v.Spec()
    # 5 N pressed on the outer edge while the other half is held flat.
    pull = 5 * s.w / stop_arm(s) / 2  # N at each end
    assert pull == pytest.approx(40, abs=1)
    (a, b), (c, d) = s.lugs
    grip = min(b - a, d - v.SKIN - c)
    bearing = pull / (v.PIN * grip)
    offset = (c + d - v.SKIN) / 2 - (a + b) / 2
    bending = pull * offset / (2 * s.lug * (b - a) ** 2 / 6)
    assert bearing < 60 and bending < 275 / 2  # MPa, 6061-T6 yields at 275
    assert ribbon_pull() == pytest.approx(0.38, abs=0.01)
