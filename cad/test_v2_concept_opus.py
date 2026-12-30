"""Interference, pitch, stack, flex, wall and assembly checks for v2 concept A."""

from math import pi

import numpy as np
import pytest
import v2_concept_opus as v
from manifold3d import CrossSection as C
from manifold3d import Manifold as M
from nano import box, mesh, union
from step1_architecture import KEY, TRAVEL, Stack, axis, volume

LIMIT = 1e-3  # mm3, the acceptance limit for shared volume
SPECS = [v.Spec("cnc", "W"), v.Spec("cnc", "U"), v.Spec("print", "W")]
V1_CLOSED = 2 * (Stack(2).h + 0.10)  # 17.60, feet included


@pytest.fixture(scope="module", params=SPECS, ids=lambda s: f"{s.process}-{s.power}")
def build(request):
    s = request.param
    return s, (v.half(s, "R"), v.half(s, "L"))


def middle(part):
    b = np.array(part.bounding_box()).reshape(2, 3)
    return b.mean(axis=0)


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


def test_fine_sweep():
    s = v.Spec()
    clip = box(-6, v.FRONT - 1, 0, 6, v.REAR + 1, 9)
    right = union([p ^ clip for p in (v.half(s, "R") | v.shafts(s)).values()])
    left = union([p ^ clip for p in v.half(s, "L").values()])
    for opening in np.arange(0, 180.1, 2.5):
        assert volume(right ^ v.turn(left, s, opening)) < LIMIT, opening
        ribbon = v.Flex(s, opening)
        for part in (ribbon.solid(), ribbon.guard()):
            assert volume(part ^ right) < LIMIT, opening
            assert volume(part ^ v.turn(left, s, opening)) < LIMIT, opening


def test_checker_can_fail(build):
    """Moved parts must be reported, or zero above means nothing."""
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    parts["L_tray"] = parts["L_tray"].translate((0.05, 0, 0))
    assert sum(x for *_, x in v.collisions(parts)) > 1
    # No relief for the barrel, half open.
    blunt = halves[1]["tray"] + v.mirrored(box(0, 34, 2, 4, 36, s.h))
    assert volume(v.turn(blunt, s, 90) ^ halves[0]["tray"]) > 1


def test_full_stroke():
    s = v.Spec()
    halves = v.half(s, "R", TRAVEL), v.half(s, "L", TRAVEL)
    parts = v.assembly(s, 180, halves=halves)
    assert sum(x for *_, x in v.collisions(parts)) < LIMIT
    skirt = s.face + KEY - 2.25 - TRAVEL
    assert skirt - s.face == pytest.approx(0.079)


# Size -----------------------------------------------------------------------


def test_open_size_and_pitch(build):
    s, halves = build
    parts = v.assembly(s, 180, halves=halves)
    low, high = v.extent(parts.values())
    assert high - low == pytest.approx([207.0, 86.6, s.h + s.lug + v.FOOT])
    # The barrel is the only thing above the rim, and it is behind and in
    # front of the keys, never between them.
    above = box(-200, -200, s.h + 0.01, 200, 200, 50)
    for name, part in parts.items():
        over = part ^ above
        if not over.is_empty():
            x, y, _, X, Y, _ = over.bounding_box()
            assert max(-x, X) <= s.lug + 1e-6, name
            assert min(abs(y), abs(Y)) >= v.KEYS_Y - 1e-6, name

    centre = np.array(
        sorted(tuple(middle(p)[:2].round(6)) for k, p in parts.items() if "_key" in k)
    )
    assert len(centre) == 48
    columns = np.unique(centre[:, 0])
    rows = np.unique(centre[:, 1])
    assert len(columns) == 12 and len(rows) == 4
    assert np.diff(columns) == pytest.approx(17.0, abs=1e-6)
    assert np.diff(rows) == pytest.approx(17.0, abs=1e-6)
    # Sixth to seventh column, across the hinge.
    assert columns[6] - columns[5] == pytest.approx(17.0, abs=1e-6)


def test_closed_thickness(build):
    s, halves = build
    parts = v.assembly(s, 0, halves=halves)
    low, high = v.extent(parts.values())
    size = high - low
    assert size[2] == pytest.approx(v.closed_thickness(s), abs=1e-6)
    assert size[2] == pytest.approx(2 * sum(s.stack.values()), abs=1e-6)
    assert V1_CLOSED == pytest.approx(17.6)
    assert size[2] < V1_CLOSED - 4.0
    assert size[:2] == pytest.approx([103.5 + s.lug, 86.6])
    if not s.printed:
        assert size[2] == pytest.approx(12.66)
    # Facing keys stay apart by the intended gap, with no spare air.
    pairs = [
        parts[f"R_key{r * 6 + c:02}"].min_gap(parts[f"L_key{r * 6 + 5 - c:02}"], 2)
        for r in range(4)
        for c in range(6)
    ]
    assert pairs == pytest.approx([0.502] * 24, abs=1e-6)
    assert 0.4 <= pairs[0] <= 0.6


def test_power_choice_costs_no_thickness():
    wireless, wired = v.Spec("cnc", "W"), v.Spec("cnc", "U")
    assert v.closed_thickness(wireless) == v.closed_thickness(wired)
    # Nothing taller than the switches sits under them.
    for s in (wireless, wired):
        right = v.half(s, "R")
        for name in ("USB", "ZIF", "cell", "module", "charger", "regulator", "mcu"):
            if name in right:
                assert right[name].bounding_box()[1] >= v.KEYS_Y, name
        room = s.h - s.cover - s.base
        assert room == pytest.approx(3.98)
    cell = v.half(wireless, "R")["cell"].bounding_box()
    assert wireless.h - wireless.cover - cell[5] >= 0.1 * v.CELL[4]  # swelling


def test_single_sided_board(build):
    s, halves = build
    for parts in halves:
        # Only the USB shell and the cell sit in cut-outs, below the top face.
        for name, part in parts.items():
            if name in (
                "diodes",
                "ZIF",
                "module",
                "charger",
                "regulator",
                "esd",
                "mcu",
            ):
                assert part.bounding_box()[2] >= s.face - 1e-9, name
        pegs = parts["key00"].bounding_box()[2]
        assert pegs - s.base == pytest.approx(0.20)  # 0.80 board, 0.60 pegs
        assert len(parts["pcb"].decompose()) == 1


# Hinge ----------------------------------------------------------------------


def test_flat_stop(build):
    s, halves = build
    right, left = halves
    touch = right["tray"].translate((-1e-3, 0, 0)) ^ left["tray"]
    area = volume(touch) / 1e-3
    assert area > 100  # mm2 of metal in contact at 180 degrees
    z = middle(touch)[2]
    assert s.h - z > 2.5  # lever arm below the axis
    # It cannot go past flat, nor past closed.
    assert volume(v.turn(left["tray"], s, 180.5) ^ right["tray"]) > 0.1
    assert volume(v.turn(left["tray"], s, -0.5) ^ right["tray"]) > 0.1
    # Support close to the seam, so typing in the middle cannot sag.
    for name in ("foot_front", "foot_rear"):
        assert right[name].bounding_box()[0] < 4.0


def test_pins_are_captive(build):
    s, halves = build
    solid = union([halves[0]["tray"], halves[1]["tray"]])
    parts = v.shafts(s)
    for i, inward in enumerate((-1, 1)):
        pin = parts[f"pin{i}"]
        assert volume(pin ^ solid) < LIMIT
        assert volume(pin.translate((0, 0.05 * inward, 0)) ^ solid) > 0.05
        assert volume(pin.translate((0, -0.05 * inward, 0)) ^ parts[f"plug{i}"]) > 0.05
    # They slide in from the ends while the halves are apart from the plugs.
    for reach in ((34.8, 70), (-70, -34.8)):
        assert volume(axis(0, s.h, v.PIN / 2, *reach) ^ solid) < LIMIT
    # A bent 0.8 wire reaches the inner end of each pin past caps and spine.
    rest = union([p for h in halves for p in h.values()])
    for reach in ((31.2, 34.79), (-34.79, -31.2)):
        assert volume(axis(0, s.h, 0.4, *reach) ^ rest) < LIMIT
    # Every lug has at least 0.8 mm of pin through it.
    for owner, a, b in v.LUGS:
        if owner != "F":
            grip = max(min(b, hi) - max(a, lo) for lo, hi in v.PINS)
            assert grip >= 0.8


def test_closed_spine_hides_the_keys(build):
    s, halves = build
    parts = v.assembly(s, 0, halves=halves)
    strips = [parts["R_spine"], parts["L_spine"]]
    for name, part in parts.items():
        if "_key" in name:
            assert min(part.min_gap(p, 5) for p in strips) >= 0.15, name
    # Seen square on, only the parting line is left between the halves.
    near = box(-3, -40, -1, 1, 40, 2 * s.h + 1)  # leave out the far walls
    skin = union([parts["R_tray"], parts["L_tray"], *strips]) ^ near
    seen = skin.rotate((0, 90, 0)).project()
    back = C.square((2 * s.h, 67.6)).translate((0, -33.8))
    notches = 2 * v.NOTCH * 0.8  # tool access to the pins
    assert (back - seen).area() <= 0.101 * 67.6 + notches
    assert strips[0].min_gap(strips[1], 1) == pytest.approx(0.10)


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


@pytest.mark.parametrize("opening", v.ANGLES)
def test_flex_path(build, opening):
    s, halves = build
    f = v.Flex(s, opening)
    assert min(f.radii.values()) >= v.R_MIN
    measured = bend_radius(f.path)
    # Straight runs next to a bend give a larger circle, never a smaller one.
    assert measured.min() >= v.R_MIN
    assert measured.min() == pytest.approx(min(f.radii.values()), rel=0.02)
    # One fixed length: the loop returns exactly what the sleeve takes.
    assert f.length == pytest.approx(v.Flex(s, 180).length, abs=1e-6)
    assert np.hypot(*np.diff(f.path, axis=0).T).sum() == pytest.approx(
        f.length, abs=0.02
    )
    # The loop rolls inside its bay and never reaches the bend by the ZIF.
    assert f.loop_x > 17.3
    assert f.loop_x + f.loop_r < v.SCREWS_X[0] - v.BOSS

    parts = v.assembly(s, opening, halves=halves)
    ribbon, guard = parts.pop("fpc"), parts.pop("guard")
    for name, part in parts.items():
        if name == "R_sleeve":
            continue
        for flex in (ribbon, guard):
            assert volume(flex ^ part) < LIMIT, name
        if name.endswith(("tray", "cover")):
            assert ribbon.min_gap(part, 1) >= 0.15, name


def test_flex_stays_below_the_barrel(build):
    s, halves = build
    closed = v.assembly(s, 0, halves=halves)
    reach = min(closed[k].bounding_box()[0] for k in ("fpc", "guard"))
    assert -reach <= s.lug - 0.10
    assert v.FPC_W == pytest.approx((v.CORES + 1) * 0.5)
    # With the cover off, the channel is open upward over its whole length:
    # no slot has to be cut through the hinge block.
    a, b = v.CHANNEL
    floor = s.fpc_z - v.FPC_T / 2 - v.GUARD - 0.1
    above = box(0.01, a + 0.01, floor, v.BLOCK, b - 0.01, s.h + 5)
    assert volume(above ^ halves[0]["tray"]) == 0
    assert volume(above ^ halves[0]["cover"]) > 10
    # Flat on the table the ribbon is straight under the sleeve and unloaded.
    assert "sleeve" not in v.Flex(s, 180).radii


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


def usb_lip(at):
    return (abs(at[:, 0] - v.USB_X) < 4.7) & (at[:, 1] > 45.7) & (at[:, 2] < 0.95)


def test_wall_measurement():
    plate = M.cube((20, 10, 0.7))
    assert thickness(plate, 200)[1].min() == pytest.approx(0.7, abs=1e-4)


@pytest.mark.parametrize("side", ["R", "L"])
def test_machined_walls(side):
    """6061 at 0.80 or more. The lip under the USB mouth is the one exception."""
    s = v.Spec()
    body, window = v.tray(s, side)
    at, wall = thickness(body)
    keep = ~usb_lip(at)
    assert wall[keep].min() >= 0.80 - 0.005
    assert wall.min() >= 0.50
    for part in [v.cover(s)] + ([window] if s.window and side == "R" else []):
        assert thickness(part)[1].min() >= 0.80 - 0.005
    assert s.lug - s.bore / 2 >= 0.80


# Places on the A1 mini version that stay under 1.2, and why they may.
PRINT_THIN = {
    "seam beam": lambda p: (p[:, 0] < 0.9) & (abs(p[:, 1]) < 34.1) & (p[:, 2] < 2.1),
    "pin stop": lambda p: (abs(p[:, 0]) < 2.4) & (abs(p[:, 1]) < 34.9),
    "seam magnets": lambda p: (p[:, 0] < 2.3) & (p[:, 2] < 4.2),
    "front magnet": lambda p: (abs(p[:, 0] - 96.5) < 1.8) & (p[:, 1] < -33.9),
    "usb lip": lambda p: (abs(p[:, 0] - v.USB_X) < 4.7) & (p[:, 1] > 45.7),
}


@pytest.mark.parametrize("side", ["R", "L"])
def test_printed_walls(side):
    s = v.Spec("print", "W")
    assert s.floor == s.cover == v.REAR_WALL == 1.20 <= v.SIDE_WALL
    assert s.lug - s.bore / 2 == pytest.approx(1.20)
    at, wall = thickness(v.tray(s, side)[0])
    at[:, 0] = abs(at[:, 0])
    listed = np.any([f(at) for f in PRINT_THIN.values()], axis=0)
    assert wall[~listed].min() >= 1.20 - 0.01
    assert wall[~usb_lip(at)].min() >= 0.80 - 0.005  # two 0.42 lines


# Fasteners and assembly -----------------------------------------------------


def test_fasteners(build):
    s, halves = build
    screws = [p for h in halves for k, p in h.items() if k.startswith("screw")]
    assert len(screws) == 4
    assert len({round(p.volume(), 6) for p in screws}) == 1
    grip = v.seat(s) + v.LENGTH - s.clamp
    assert grip >= 1.7 * v.THREAD  # 2.8 or more in the insert or tapped boss
    for h in halves:
        foot = h["foot_rear"]
        for i, x in enumerate(v.SCREWS_X):
            # Seen from below, the head is wholly behind the rubber foot.
            head = h[f"screw{i}"] ^ box(-200, -99, 0, 200, 99, v.seat(s) - 0.01)
            assert (head.project() - foot.project()).area() < 1e-6
            assert head.bounding_box()[2] >= v.RECESS + 0.09
            hole = box(x - 3, v.SCREW_Y - 3, 0, x + 3, v.SCREW_Y + 3, 0.02)
            assert volume(hole ^ h["cover"]) == 0
    # No opening of any kind in the top, front or side faces.
    top = halves[1]["cover"].slice(s.h - 0.05)
    assert top.num_contour() == 1


def pose(load, s, inside, tilt):
    """Front edge this far under the rail, rear raised by tilt degrees."""
    at_tip = load.translate((0, v.KEYS_Y + 0.6, -s.base)).rotate((tilt, 0, 0))
    return at_tip.translate((0, -v.KEYS_Y - inside, s.base + 1e-4))


def leaning(inside):
    """Steepest tilt that the front slot allows at this depth, with reserve."""
    return min(14.0, np.degrees(np.arctan(0.80 * v.TILT / inside)))


def test_board_goes_in(build):
    """Tilt the front edge under the rail, lower, then slide back 1.2 mm.

    The front row of caps is fitted afterwards; the bare switches clear.
    """
    s, halves = build
    for side, parts in zip("RL", halves):
        case = parts["tray"]
        if "window" in parts:
            case = case + parts["window"]
        names = ("pcb", "USB", "ZIF", "module", "charger", "regulator", "esd", "mcu")
        load = [parts[k] for k in names if k in parts]
        bare = v.rect(0, 0, 13.5, 13, s.face, s.face + KEY - 0.70)
        load += [bare.translate((x, y, 0)) for x, y in v.seats(side)]
        load = union(load)
        depth = 0.6 + v.ENTRY
        steps = [(i, leaning(i)) for i in np.linspace(0.05, depth, 24)]
        # The rear edge is still well above the USB opening here.
        assert (v.REAR + v.KEYS_Y) * np.sin(np.radians(steps[-1][1])) > 5.0
        steps += [(depth, a) for a in np.linspace(steps[-1][1], 0, 8)]
        steps += [(i, 0) for i in np.linspace(depth, 0.6, 7)]
        for step in steps:
            assert volume(pose(load, s, *step) ^ case) < LIMIT, (side, step)


def test_cover_locks_the_board(build):
    _, halves = build
    for parts in halves:
        fixed = union(
            [
                p
                for k, p in parts.items()
                if k not in ("cover", "shut1") and not k.startswith(("insert", "screw"))
            ]
        )
        for lift in np.linspace(0, 6, 13):
            assert volume(parts["cover"].translate((0, 0, lift)) ^ fixed) < LIMIT
        # USB insertion pushes the board forward. The tab stops it at once.
        pushed = parts["pcb"].translate((0, -0.30, 0))
        assert volume(pushed ^ parts["cover"]) > 0.05
        assert volume(parts["pcb"].translate((0, 0, 0.3)) ^ parts["cover"]) > 0.5


def test_usb_and_antenna():
    s = v.Spec()
    right = v.half(s, "R")
    mouth = v.usb_opening(s)
    assert volume(mouth ^ right["USB"]) > 1
    assert right["USB"].min_gap(right["tray"], 1) >= 0.09
    # Plug overmould up to 5.4 thick clears the table.
    assert 2 * (v.usb_axis(s) + v.FOOT) == pytest.approx(5.46)
    # No metal within the 12.4 x 3.8 keep-out of the module, floor to lid.
    _, y, X, Y, _ = v.MODULE
    zone = box(X - 3.8, (y + Y) / 2 - 6.2, 0, X, (y + Y) / 2 + 6.2, s.h)
    metal = [k for k in right if k.startswith(("tray", "open", "shut", "screw", "USB"))]
    for k in metal:
        assert volume(zone ^ right[k]) < LIMIT, k
        # The tray borders the zone on the key side; other metal is far away.
        assert k == "tray" or zone.min_gap(right[k], 40) > 14, k


def test_parts_fit_the_a1_mini():
    s = v.Spec("print", "W")
    for side in "RL":
        parts = v.half(s, side)
        for name in ("tray", "cover"):
            b = np.array(parts[name].bounding_box()).reshape(2, 3)
            size = np.sort((b[1] - b[0])[:2])
            assert size[1] < 180 - 10 and size[0] < 180 - 10, name
            assert len(parts[name].decompose()) == 1
            solid = mesh(parts[name])
            assert solid.is_volume
    # Both trays on one plate with 5 mm between them.
    assert 2 * 86.6 + 5 < 180
    assert 103.5 + s.lug < 180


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
    opened = sum(bar_pull(b - a, 2.0, 2.0, 0.20) for a, b in v.SEAM_MAGNETS)
    shut = [
        (x, disc_pull(d, long, 2 * v.SKIN))
        for x, _, d, long in (v.SHUT_FRONT, v.SHUT_REAR)
    ]
    return {
        "open": opened * (s.h - 1.90),
        "shut": sum(x * f for x, f in shut),
        "weight": v.mass(s) / 2 * 9.81e-3 * v.W / 2,
    }


def test_magnets_hold_both_ends():
    # The two formulas agree on magnets of equal face area.
    assert disc_pull(4, 3, 1.6) == pytest.approx(1.76, abs=0.03)
    side = 4 * (pi / 4) ** 0.5
    assert bar_pull(side, side, 3, 1.6) == pytest.approx(disc_pull(4, 3, 1.6), rel=0.03)
    hold = holding()
    assert hold["open"] > 15
    assert hold["shut"] > 4 * hold["weight"]


def test_strength_and_battery():
    s = v.Spec()
    # 5 N pressed on the outer edge while the other half is held flat.
    moment = 5 * v.W
    touch = v.half(s, "R")["tray"].translate((-1e-3, 0, 0)) ^ v.half(s, "L")["tray"]
    arm = s.h - middle(touch)[2]
    pull = moment / arm  # N, shared by pins in tension against the stop
    shear = pull / 2 / (pi * (v.PIN / 2) ** 2)
    bearing = pull / 2 / (v.PIN * 1.3)
    assert pull < 200 and shear < 40 and bearing < 80  # MPa, 6061-T6 yields at 275
    # v1's own profile for a central: 530 uA for 3 h, 5.6 uA otherwise.
    daily = 0.530 * 3 + 0.0056 * 21 + 100 * 0.05 / 30
    assert 100 * 0.85 / daily == pytest.approx(45, abs=1)
