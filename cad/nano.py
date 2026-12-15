"""All dimensions in mm. Local origin at the centre of the open case on the table."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection as C
from manifold3d import Manifold as M
from manifold3d import OpType

ROOT = Path(__file__).resolve().parents[1]
STL = ROOT / "stl"


@dataclass(frozen=True)
class Model:
    name: str
    width: float  # half
    h: float  # closing plane

    @property
    def band(self):
        return self.name == "edge_band"


A = Model("zero_bezel", 105.5, 8.0)
B = Model("edge_band", 113.0, 6.0)
PITCH = 17.0
R = 2.1
EDGE = 37.0
ROOT_X = -26.0
LEAF_Y = EDGE - 2.0
KERF = 0.62
RELIEF = 0.54
GAP = 0.30
LIFT = 0.28
TOOTH_IN, TOOTH_OUT = 1.04, 2.54
LEAF_CLEAR = TOOTH_OUT + 0.80
TOOTH_HALF = 0.18
TIP_Y = LEAF_Y - GAP - LIFT
TRACK_HALF = 0.20
SEAT = 0.04
NEAR = 30.0
INNER_END = NEAR + 2.05
LUG_START, LUG_END = INNER_END + GAP, LEAF_Y - GAP
CAP_R = 1.20
CLEAR = 0.35
KEY_LIMIT = NEAR - CAP_R - CLEAR - 0.12
STOP_Y = NEAR + 0.70
PIN_Y = STOP_Y + 0.45
PIN_LENGTH = EDGE - PIN_Y
GRIP_Y = (EDGE + LEAF_Y) / 2
GRIP_HALF = 0.32
GRIP_WIDTH = 1.74
FOOT = 0.38


def union(parts):
    return M.batch_boolean(parts, OpType.Add)


def box(x, y, z, X, Y, Z):
    return M.cube((X - x, Y - y, Z - z)).translate((x, y, z))


def both(obj):
    return obj + obj.mirror((0, 1, 0))


def rounded(w, d, r, steps=10):
    t = (np.arange(4)[:, None] + np.linspace(0, 1, steps + 1)) * np.pi / 2
    u = np.stack((np.cos(t), np.sin(t)), axis=2)
    return (
        u * r
        + np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]])[:, None, :]
        * [w / 2 - r, d / 2 - r]
    ).reshape(-1, 2)


def shell(x, y, w, d, r, levels):
    # Successive, convex bevels. The radius shrinks with the inset.
    return M.hull_points(
        np.vstack(
            [
                np.column_stack((p, np.full(len(p), z)))
                for z, inset in levels
                for p in [rounded(w - 2 * inset, d - 2 * inset, r - inset) + [x, y]]
            ]
        )
    )


def along_y(section, y0, y1, z):
    return section.extrude(y1 - y0).rotate((90, 0, 0)).translate((0, y1, z))


def along_x(points, x0, x1, h):
    # Local (y,z) into world axes.
    c = C.hull_points(np.array(points))
    return c.extrude(x1 - x0).rotate((90, 0, 90)).translate((x0, 0, h))


def bore(radius, a, b, h):
    # Raise the roof above the gauge and limit the flat bridge to .66 mm.
    crown = C.square((0.66, 1.27)).translate((-0.33, 0))
    profile = (C.circle(radius, 64) + crown).hull()
    return along_y(profile, a, b, h)


def knuckle(a, b, h, left, radius=R):
    # +x web. Lower left tangent grows at 45 degrees.
    disc = C.circle(radius, 64)
    web = C.square((radius, 3.1)).translate((0, -3.1))
    shape = along_y((disc + web).hull(), a, b, h)
    return shape.mirror((1, 0, 0)) if left else shape


def grip():
    # The short land grips only two sides of the filament. Leave relief above
    # and below. Both ends have a lead-in for installation / removal.
    y0, y1 = GRIP_Y - GRIP_HALF, GRIP_Y + GRIP_HALF
    a = GRIP_WIDTH / 2
    cheek = C.hull_points(
        np.array([(a, y0), (a, y1), (1.3, y1 + 0.44), (1.3, y0 - 0.44)])
    ).extrude(12)
    return cheek + cheek.mirror((1, 0, 0))


def cut_corner(limit, extent):
    # Cutter in +x,+y. Boundary y = x + limit.
    return C.hull_points(
        np.array([(0, limit), (extent, limit + extent), (extent, 40), (0, 40)])
    ).extrude(15)


def centres(left):
    for row in range(4):
        for col in range(6):
            yield (
                (col - 5.5 if left else col + 0.5) * PITCH,
                (1.5 - row) * PITCH,
                row == 1 and col == (4 if left else 1),
            )


def half(m, left):
    w, h = m.width, m.h
    deck = h - 1.65
    # Crop the rounded blank through its midsection for a square stop face.
    raw = shell(
        0,
        0,
        2 * w,
        74,
        4,
        [(0, 0.32), (0.32, 0), (h - 0.35, 0), (h - 0.12, 0.12), (h, 0.36)],
    )
    pocket = shell(0, 0, 205, 69.4, 1.6, [(deck, 0), (h + 0.5, 0)])
    blank = (raw - pocket) ^ box(-w - 1, -38, -1, 0, 38, h + 1)
    # At the seam, trim only the bottom .38 mm. Preserve the stop above it.
    foot = C.hull_points(np.array([(-FOOT, 0), (0, 0), (0, FOOT)]))
    blank -= along_y(foot, -38, 38, 0)
    if not left:
        blank = blank.mirror((1, 0, 0))
    pads = []
    for x, y, home in centres(left):
        top = h - 0.30
        pads.append(
            shell(
                x,
                y,
                15.6,
                15.6,
                1.6,
                [
                    (deck - 0.1, 0),
                    (top - 0.45, 0.06),
                    (top - 0.16, 0.17),
                    (top - 0.045, 0.31),
                    (top, 0.48),
                ],
            )
        )
        if home:
            pads.append(
                shell(
                    x,
                    y - 4.9,
                    4.4,
                    0.88,
                    0.42,
                    [(top - 0.06, 0), (top + 0.10, 0), (top + 0.20, 0.1)],
                )
            )
    relief = both(cut_corner(KEY_LIMIT, 7))
    keys = union(pads) - (relief.mirror((1, 0, 0)) if left else relief)
    body = blank + keys
    if m.band:
        if left:
            port = (
                shell(0, 0, 9.3, 3.1, 1.5, [(0, 0), (0.8, 0)])
                .rotate((90, 0, 90))
                .translate((-w - 0.1, 0, 2.95))
            )
            body -= port
        else:
            body -= box(107.45, -38, h - 0.42, 108.10, 38, h + 1)
    if left:
        # The round termination is tangent to the leaf, entirely on the case side.
        slit = box(ROOT_X, LEAF_Y - KERF, -1, 3, LEAF_Y, h + 3)
        slit += M.cylinder(h + 5, RELIEF, circular_segments=48).translate(
            (ROOT_X, LEAF_Y - RELIEF, -1)
        )
        body -= both(slit)
        body -= both(box(-LEAF_CLEAR, INNER_END, h - 3.55, 3, LEAF_Y, h + 3))
        # Taper the blind end of the barrel to follow the cap chamfer.
        inner = (
            knuckle(NEAR, NEAR + 0.01, h, True, CAP_R)
            + knuckle(NEAR + R - CAP_R, INNER_END, h, True)
        ).hull()
        end = knuckle(LEAF_Y, EDGE, h, True)
        root_y = LEAF_Y + 0.08
        base = TOOTH_HALF + root_y - TIP_Y
        tooth = along_x(
            [
                (root_y, -base),
                (TIP_Y, -TOOTH_HALF),
                (TIP_Y, TOOTH_HALF),
                (root_y, base),
            ],
            -TOOTH_OUT,
            -TOOTH_IN,
            h,
        )
        body += both(inner + end + tooth)
        body -= both(bore(1.025, STOP_Y, EDGE + 1, h) - grip())
    else:
        opening = cut_corner(NEAR - CAP_R - CLEAR, TOOTH_OUT + CLEAR)
        opening ^= box(-1, NEAR - GAP, h - 3.55, 3, 38, h + 3)
        body -= both(opening)
        # Rebuild the web down to the exposed seat.
        lug = knuckle(LUG_START, LUG_END, h, False) + box(
            0, LUG_START, h - 3.65, R, LUG_END, h - 0.1
        )
        base = LEAF_Y - TIP_Y + SEAT + TRACK_HALF
        track = along_x(
            [
                (LEAF_Y, -base),
                (TIP_Y - SEAT, -TRACK_HALF),
                (TIP_Y - SEAT, TRACK_HALF),
                (LEAF_Y, base),
            ],
            -3,
            3,
            h,
        )
        body += both(lug - track)
        body -= both(bore(1.01, LUG_START - 0.10, LUG_END + 0.10, h))
    return body.simplify(1e-6)


def rotated(body, m, angle):
    """Opening angle, 180 at rest on table."""
    return (
        body.translate((0, 0, -m.h)).rotate((0, angle - 180, 0)).translate((0, 0, m.h))
    )


def cam_lift(angle):
    # Maximum projected tooth half-height, converted 1:1 by the 45° ramps.
    # Only the portion facing the barrel can load the spring.
    theta = np.deg2rad(angle)
    return np.clip(
        min(TOOTH_OUT, R) * np.sin(theta)
        + TOOTH_HALF * abs(np.cos(theta))
        - TRACK_HALF
        - SEAT,
        0,
        LIFT,
    )


def flexed(body, lift):
    # Equivalent tip deflection, axial only. The cam stays normal to the shaft.
    def warp(p):
        q = p.copy()
        x, y, _ = p.T
        t = np.clip((x - ROOT_X) / (-TOOTH_OUT - ROOT_X), 0, 1)
        eps = 1e-6
        spring = (np.abs(y) >= LEAF_Y - eps) | (
            (np.abs(y) >= TIP_Y - eps)
            & (x >= -TOOTH_OUT - eps)
            & (x <= -TOOTH_IN + eps)
        )
        q[:, 1] += np.sign(y) * spring * lift * t * t * (3 - t) / 2
        return q

    return body.warp_batch(warp) if lift else body


def shaft(m):
    return along_y(C.circle(0.875, 64), PIN_Y, EDGE, m.h)


def axle(m):
    return both(shaft(m))


def gauge_pin():
    # D section on the bed for adhesion, 1.6 mm circumscribed diameter.
    return M.cylinder(PIN_LENGTH, 0.80, circular_segments=40).rotate(
        (0, 90, 0)
    ).translate((-PIN_LENGTH / 2, 0, 0.64)) ^ box(-5, -2, 0, 5, 2, 2)


def mesh(body):
    s = body.to_mesh()
    return trimesh.Trimesh(
        vertices=s.vert_properties[:, :3], faces=s.tri_verts, process=False
    )


def save(body, path):
    assert body.status().name == "NoError"
    mesh(body).export(path)
    back = trimesh.load_mesh(path)
    print(
        path.name,
        back.is_volume,
        back.body_count,
        back.bounds.tolist(),
        len(back.faces),
    )
    assert back.is_volume and back.body_count == 1


if __name__ == "__main__":
    STL.mkdir(exist_ok=True)
    for m in A, B:
        for left in (True, False):
            save(half(m, left), STL / f"{m.name}_{'L' if left else 'R'}.stl")
    save(gauge_pin(), STL / "pin.stl")
