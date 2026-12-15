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
GAP = 0.32
LIFT = 0.68 - GAP
NEAR = 28.8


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
    # Tangent shoulders and a 1 mm bridge above the round gauge.
    crown = C.square((1.0, 1.19)).translate((-0.50, 0))
    profile = (C.circle(radius, 64) + crown).hull()
    return along_y(profile, a, b, h)


def knuckle(a, b, h, left):
    # +x web. Lower left tangent grows at 45 degrees.
    disc = C.circle(R, 64)
    web = C.square((R, 3.1)).translate((0, -3.1))
    shape = along_y((disc + web).hull(), a, b, h)
    return shape.mirror((1, 0, 0)) if left else shape


def centres(left):
    for row in range(4):
        for col in range(6):
            yield (
                (col - 5.5 if left else col + 0.5) * PITCH,
                (1.5 - row) * PITCH,
                row == 1 and col == (3 if left else 1),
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
    if not left:
        blank = blank.mirror((1, 0, 0))
    pads = []
    for x, y, home in centres(left):
        top = h - 0.20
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
                    [(top - 0.06, 0), (top + 0.10, 0), (top + 0.16, 0.1)],
                )
            )
    body = union([blank, *pads])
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
        # Full-depth kerf leaves two independent leaf springs in the front/back rims.
        body -= both(
            box(-18, 34.38, -1, 3, 35, h + 3)
            + M.cylinder(h + 5, 0.54, circular_segments=36).translate((-18, 34.69, -1))
        )
        body -= both(box(-2.48, 31, h - 3.55, 3, 35, h + 3))
        inner = knuckle(NEAR, 31, h, True)
        end = knuckle(35, 37, h, True)
        # Axial trapezoidal follower on the free leaf, opposite a diametral track.
        tooth = along_x(
            [(35.08, -0.94), (34.32, -0.18), (34.32, 0.18), (35.08, 0.94)],
            -2.00,
            -1.20,
            h,
        )
        body += both(inner + end + tooth)
        body -= both(bore(1.025, NEAR - 0.24, 38, h))
    else:
        body -= both(box(-3, NEAR - 0.32, h - 3.55, 2.48, 38, h + 3))
        # Rebuild the web down to the exposed seat, and back into the deck.
        lug = knuckle(31.30, 35 - GAP, h, False) + box(
            0, 31.3, h - 3.65, R, 35 - GAP, h - 0.1
        )
        track = along_x(
            [(35, -0.91), (34.29, -0.20), (34.29, 0.20), (35, 0.91)], -3, 3, h
        )
        body += both(lug - track)
        body -= both(bore(0.975, 31.2, 34.8, h))
    return body.simplify(1e-6)


def rotated(body, m, angle):
    """Opening angle, 180 at rest on table."""
    return (
        body.translate((0, 0, -m.h)).rotate((0, angle - 180, 0)).translate((0, 0, m.h))
    )


def flexed(body, lift):
    # Equivalent tip deflection, axial only. The cam stays normal to the shaft.
    def warp(p):
        q = p.copy()
        x, y, z = p.T
        t = np.clip((x + 18) / 15.8, 0, 1)
        spring = (np.abs(y) >= 34.99) | (
            (np.abs(y) >= 34.31) & (x >= -2.11) & (x <= -1.19) & (z > 0)
        )
        q[:, 1] += np.sign(y) * spring * lift * t * t * (3 - t) / 2
        return q

    return body.warp_batch(warp) if lift else body


def axle(m):
    return both(along_y(C.circle(0.875, 48), 28.75, 36.95, m.h))


def test_pin():
    # D section on the bed for adhesion, 1.7 mm circumscribed diameter.
    return M.cylinder(8.2, 0.85, circular_segments=40).rotate((0, 90, 0)).translate(
        (-4.1, 0, 0.68)
    ) ^ box(-5, -2, 0, 5, 2, 2)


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
    save(test_pin(), STL / "pin.stl")
