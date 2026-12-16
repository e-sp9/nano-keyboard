"""Step 1 nominal solids, in mm. X runs from the seam to the right edge.

The left PCBA is a rotation about Z. No mirroring of parts or footprints.
Run this file to generate a review scene and motion data under .scratch/.
"""

import csv
from dataclasses import dataclass
from itertools import combinations
from math import cos, radians, sin

import numpy as np
import trimesh
from manifold3d import CrossSection as C
from manifold3d import Error
from manifold3d import Manifold as M
from nano import ROOT, along_y, box, centres, rounded, union

OUT = ROOT / ".scratch" / "step1"
ANGLES = np.linspace(0, 180, 721)  # rotation from flat
W, D = 108.0, 38.2
R, BORE, RELIEF = 1.70, 0.80, 1.95
FLOOR, FOOT, PCB = 0.80, 0.10, 1.0
TRAVEL, KEY, CAP = 1.80, 3.429 + 0.70, 16.30
SEATS = [(x, y) for x, y, _ in centres(False)]
CORNER = 1.40  # minimum accepted cap radius, check incoming parts
PCB_SCREWS = [(x, y) for x in (17, 85) for y in (-17, 17)]
JOIN, EDGE, LIP = W - 13.1, W - 1.8, W - 6.1
CAP_SCREWS = [(JOIN + 2.8, y) for y in (-36.15, 36.15)]
# JCIS type 1 pan head M1.2 x 2.5, dimensions in mm
THREAD, LENGTH, HEAD, HEIGHT = 1.2, 2.5, 1.80, 0.50
RECESS = 0.65
PIN, PRESS = 1.5, 0.005  # diametral interference target before pressing
FEET = [(x, y) for x in (7, 86) for y in (-30, 30)]
BAY = (47.5, 0, 56, 42)
ANT = (EDGE - 3.8, -34.5, -1, W + 1, -14.5, 12)
HALL_X, HALL_Y = W - 3.6, -12
# Local outward face (-X for open, +Z for closed), before rotating left.
POLES = {"open0": "S", "open1": "N", "close0": "S", "close1": "N"}
MOUTH = W - 0.1
PEG = [(-5.8, -2.75, 0.50), (5.8, 2.75, 0.60)]  # Cartesian, not KiCad screen Y
LANDS = [(x, y, 2, 2) for x in (-6.35, 6.35) for y in (-6, 6)] + [
    (x, -2.65, 1.55, 2) for x in (-2.5, 2.5)
]


@dataclass(frozen=True)
class Stack:
    cell: float = 2.0
    extra: float = 0.0  # measured thickness above the nominal cell

    def __post_init__(self):
        if self.cell not in (2, 3) or self.extra < 0:
            raise ValueError("Choose 2 or 3 mm and a nonnegative allowance")

    @property
    def base(self):
        return FLOOR + self.cell + self.extra + 0.52

    @property
    def face(self):
        return self.base + PCB

    @property
    def h(self):
        return self.face + KEY + 0.251

    @property
    def usb_axis(self):
        return self.base + 0.80 - 3.16 / 2


@dataclass(frozen=True)
class Hinge:
    edge: float = D
    length: float = 4.0
    gap: float = 0.14

    @property
    def start(self):
        return self.edge - self.length - 0.10

    @property
    def inner(self):
        return self.start + 1.10

    @property
    def outer(self):
        return self.edge - 1.20

    @property
    def intervals(self):
        # Outer fork at +Y, single moving eye at -Y on the same part.
        return [
            (self.start, self.inner),
            (self.outer, self.edge),
            (-self.outer + self.gap, -self.inner - self.gap),
        ]


PRODUCTION = Hinge()


def cyl(x, y, r, z, Z, top=None):
    return M.cylinder(Z - z, r, r if top is None else top, 48).translate((x, y, z))


def axis(x, z, r, a, b):
    return along_y(C.circle(r, 64), a, b, z).translate((x, 0, 0))


def rect(x, y, w, d, z, Z, r=0):
    if not r:
        return box(x - w / 2, y - d / 2, z, x + w / 2, y + d / 2, Z)
    return C([rounded(w, d, r)]).extrude(Z - z).translate((x, y, z))


def paired(p):
    return p + p.mirror((0, 1, 0))


def opposite(p):
    return p.rotate((0, 0, 180))


def lands(z):
    return union([rect(u, v, w, d, z, z + 0.07) for u, v, w, d in LANDS])


def usb_cut(z, front=MOUTH):
    # SHOU HAN CB0.8 073, p.6: 4.60 + 2.10, plus cutter relief.
    return rect(front - 2.7, 0, 8, 9.24, z - 0.1, z + 1.1) + paired(
        cyl(front - 6.7, 4.30, 0.30, z - 0.1, z + 1.1)
    )


def tab_positions():
    for y in (-5.62, 5.62):
        for setback, length in ((2.1, 1.8), (6.1, 1.4)):
            yield MOUTH - setback, y, length


def keyboard(s, travel=0, cap=CAP):
    z = s.face
    board = box(0.85, -33.5, s.base, EDGE, 33.5, z) + box(
        EDGE - 2.0, -6.75, s.base, MOUTH, 6.75, z
    )
    holes = [
        usb_cut(s.base),
        *[cyl(x, y, 0.70, s.base - 0.1, z + 0.1) for x, y in PCB_SCREWS],
        *[cyl(W - 3.4, y, 0.425, s.base - 0.1, z + 0.1) for y in (22.5, 25.5)],
    ]
    for x, y, length in tab_positions():
        holes.append(rect(x, y, length, 0.60, s.base - 0.1, z + 0.1, 0.295))
    pins = union([cyl(u, v, r, z - 0.60, z + 0.1) for u, v, r in PEG])
    drills = union([cyl(u, v, r + 0.02, s.base - 0.1, z + 0.1) for u, v, r in PEG])
    # One envelope per switch. Preserve the unmodified rounded skirt, metal
    # frame, upper hooks, scissors, anchors and two locating bosses.
    fixed = rect(0, 0, 13.5, 13, z, z + 1.6)
    moving = rect(0, 0, 13.31, 13, z + 1.4, z + KEY - 0.70 - travel)
    skirt = rect(0, 0, cap, cap, z + KEY - 2.25 - travel, z + KEY - travel, CORNER)
    switch = union([fixed, moving, skirt, lands(z), pins])
    parts = {}
    for i, (x, y) in enumerate(SEATS):
        holes.append(drills.translate((x, y, 0)))
        parts[f"PG{i:02}"] = switch.translate((x, y, 0))
    parts["main"] = board - union(holes)
    return parts


def usb(s):
    b = s.base
    items = [
        box(MOUTH - 6.5, -4.47, b - 2.36, MOUTH, 4.47, b + 0.80),
        box(MOUTH - 7.8, -3.52, b - 0.25, MOUTH - 6.4, 3.52, b),
    ]
    for x, y, length in tab_positions():
        items.extend(
            [
                rect(x, y, length - 0.60, 0.28, b - 0.25, b + 1.0, 0.135),
                rect(x, y / 5.62 * 5.0, length, 1.65, b - 1.0, b),
            ]
        )
    return union(items)


def electronics(s, nina=False):
    b = s.base
    # The 203040 is a bare-cell placeholder. Add measured pack allowance.
    length, width = (40, 30) if s.cell == 2 else (50, 34)
    parts = {
        "pack": rect(*BAY[:2], length, width, 0.85, 0.85 + s.cell + s.extra),
        "liner": rect(*BAY, FLOOR, 0.85),
        "insulation": rect(*BAY, b - 0.1, b),
        "USB": usb(s),
        "Hall": rect(HALL_X, HALL_Y, 3, 3, b - 1.12, b),
        "slide": union(
            [
                box(W - 6.25, 19.8, b - 1.5, EDGE - 0.2, 28.2, b),
                box(EDGE - 0.3, 22.55, b - 1.4, W - 0.55, 25.45, b - 0.1),
                *[cyl(W - 3.4, y, 0.375, b - 0.1, b + 0.55) for y in (22.5, 25.5)],
            ]
        ),
        "reset": rect(83, 24, 5.2, 5.2, b - 1.55, b),
        "SWD": union([cyl(80.5, -15 + 2.54 * i, 0.65, b - 0.05, b) for i in range(5)]),
        "BAT+": rect(78.5, 1.6, 2.4, 1.6, b - 1.3, b),
        "BAT-": cyl(79.2, -1.6, 0.9, b - 1.3, b),
        "TS": rect(77.5, -0.6, 1, 1, b - 1.3, b),
    }
    if nina:
        parts["NINA"] = box(EDGE - 15, -29.5, b - 2.63, EDGE, -19.5, b)
    else:
        parts["Raytac"] = box(EDGE - 15.5, -29.75, b - 2.25, EDGE, -19.25, b)
    for name, x, y, w, d, h in [
        ("BQ21040", 82, 6, 3.2, 3.2, 1.45),
        ("SiP32431", 85.5, 6, 2.5, 2.5, 1.1),
        ("XC6206", 92, 6, 3.2, 3.2, 1.4),
        ("USBLC6", 95, 0, 3.2, 3.2, 1.45),
        ("AO3401A", 84, 0, 3.2, 3.2, 1.3),
        ("fuse", 89, 0, 3.4, 1.8, 0.6),
        ("NTC", 78.5, 4, 1.1, 0.6, 0.55),
        ("LED", HALL_X, 8.5, 1.7, 0.9, 0.65),
        ("crystal", 94, -14, 3.3, 1.6, 0.95),
    ]:
        parts[name] = rect(x, y, w, d, b - h, b)
    for i in range(24):
        parts[f"D{i + 1}"] = rect(
            17 + 5 * (i % 12), -26 if i < 12 else 26, 2.4, 1.5, b - 0.8, b
        )
    for i in range(24):
        # Clear the mounting boss and the locating holes under the switches.
        x, y = 78.6 + 3.4 * (i % 6), 11 + 2.6 * (i // 6)
        if i in (1, 14, 20):
            x, y = W - 8.4, {1: 13.6, 14: 16.2, 20: 18.8}[i]
        parts[f"RC{i + 1}"] = rect(x, y, 2.4, 1.55, b - 0.85, b)
    return parts


def screw(x, y, seat):
    return cyl(x, y, THREAD / 2, seat - LENGTH, seat) + cyl(
        x, y, HEAD / 2, seat, seat + HEIGHT
    )


def blind(x, y, seat):
    # Major diameter envelope, with 0.5D overrun for the blind thread.
    return cyl(x, y, THREAD / 2, seat - LENGTH - THREAD / 2, seat)


def housing(s):
    h = s.h
    body = box(0, -D, 0, JOIN, D, FLOOR) + paired(box(0, 34.1, 0, JOIN, D, h))
    body += box(0, -33.5, 0, 2.4, 33.5, s.base)
    body += box(0, -33.5, 0, 0.8, 33.5, s.face - 0.1)  # insertion stop
    seats = rect(*BAY[:2], 59.4, 45.4, 0.7, s.base, 2) - rect(
        *BAY[:2], 57, 43, 0.6, s.base + 0.1, 1.5
    )
    body += seats - box(75, -3, 0, 79, 3, s.base + 0.1)
    body -= cyl(83, 24, 0.75, -1, 1)
    parts = {}
    for i, (x, y) in enumerate(FEET):
        body += cyl(x, y, 3.45, 0.7, 1.1)
        body -= cyl(x, y, 2.65, -1, 0.2)
        parts[f"foot{i}"] = cyl(x, y, 2.5, -FOOT, 0.2)
    for i, (x, y) in enumerate(PCB_SCREWS):
        body += cyl(x, y, 1.55, 0.7, s.base)
        body -= blind(x, y, s.face)
        parts[f"pcb_screw{i}"] = screw(x, y, s.face)

    end = box(JOIN, -D, 0, W, D, FLOOR) + box(EDGE + 0.05, -D, 0, W, D, h)
    end += box(LIP, -D, s.face + 0.2, W, D, h) + paired(box(JOIN, 34.1, 0, W, D, h))
    end -= box(EDGE, -7, s.base - 2.42, W + 1, 7, s.face + 0.20)
    end -= box(EDGE, 22, s.base - 1.7, W + 1, 26, s.base + 0.1)
    end -= cyl(HALL_X, -HALL_Y, 1.6, h - 2.50, h + 1)
    parts["trigger"] = cyl(HALL_X, -HALL_Y, 1.5, h - 2.50, h - 0.50)
    for i, (x, y) in enumerate(CAP_SCREWS):
        # Withdraw the cap along +X after removing the two top screws.
        seat = h - RECESS
        body += box(JOIN - 0.1, y - 2.05, 0, JOIN + 5.6, y + 2.05, seat - 1)
        body -= blind(x, y, seat)
        end -= box(JOIN - 0.2, y - 2.05, -1, JOIN + 5.7, y + 2.05, seat - 1)
        end -= cyl(x, y, 0.70, seat - 1.1, h + 1) + cyl(x, y, 1.05, seat, h + 1)
        parts[f"cap_screw{i}"] = screw(x, y, seat)

    for i, sign in enumerate((-1, 1)):
        y = sign * 18
        body -= cyl(-1.95, y, 1.10, -0.2, 1.15).rotate((0, 90, 0))
        parts[f"open{i}"] = cyl(-1.95, y, 1, 0.05, 1.05).rotate((0, 90, 0))
        y = sign * 36.15
        body -= cyl(76, y, 1.1, h - 1.15, h + 0.1)
        parts[f"close{i}"] = cyl(76, y, 1, h - 1.05, h - 0.05)
    parts.update(body=body, endcap=end)
    return parts


def h1(s, body, j, *, pressed=True):
    h = s.h
    # Through the outer lug first: the inner fork lug is the press seat.
    body -= axis(0, h, RELIEF, j.inner, j.outer)
    body -= axis(0, h, RELIEF, -40, -j.outer + j.gap)
    body -= axis(0, h, RELIEF, -j.inner - j.gap, -33.8)
    for a, b in j.intervals:
        body += axis(0, h, R, a, b) + box(0, a, h - 3, R, b, h)
    fixed = PIN if pressed else PIN - PRESS
    body -= axis(0, h, fixed / 2, 33.8, j.inner)
    body -= axis(0, h, BORE, j.inner, 40)
    return body - axis(0, h, BORE, -40, -33.8)


def assembly(s=Stack(), travel=0, nina=False):
    parts = {**keyboard(s, travel), **electronics(s, nina), **housing(s)}
    parts["body"] = h1(s, parts["body"], PRODUCTION)
    return parts


def pins(s, j=PRODUCTION):
    return paired(axis(0, s.h, PIN / 2, j.start, j.start + j.length))


def overlaps(parts):
    bounds = {k: v.bounding_box() for k, v in parts.items()}
    for a, b in combinations(parts, 2):
        A, B = bounds[a], bounds[b]
        if any(A[i] >= B[i + 3] or B[i] >= A[i + 3] for i in range(3)):
            continue
        v = volume(parts[a] ^ parts[b])
        if v > 1e-7:
            yield a, b, v


def volume(obj):
    assert obj.status() == Error.NoError, obj.status()
    return abs(obj.volume())


def fold(p, pivot_x, pivot_z, angle):
    return (
        p.translate((-pivot_x, 0, -pivot_z))
        .rotate((0, -angle, 0))
        .translate((pivot_x, 0, pivot_z))
    )


def h2(s):
    # End pockets are open to Y. Pin anchored in the rear of the pocket.
    a = s.h / 2
    frame = housing(s)["body"] - paired(box(-1, D - 1.6, -1, a + 2, D + 1, 12))
    frame -= paired(axis(a, a, BORE, 34, D + 1))
    eyes = axis(a, a, R, D - 1.4, D - 0.1) + axis(-a, a, R, D - 1.4, D - 0.1)
    link = eyes + box(-a, D - 1.4, a - R, a, D - 0.1, a + R)
    for x in (-a, a):
        link -= axis(x, a, BORE, 35, D + 1)
    link = paired(link)
    right = paired(axis(a, a, 0.75, D - 4, D))
    return frame, right, link


def double_pivot(p, s, angle):
    # Two revolutes, equal joint rotations (best-case external synchroniser).
    a = s.h / 2
    t = radians(angle / 2)
    return fold(p, a, a, angle).translate((2 * a * (cos(t) - 1), 0, 2 * a * sin(t)))


def cable(s, thickness):
    # Symmetric overmould, outside the mating shell. The plug nose is
    # excluded since the connector envelope already reserves this space.
    return rect(
        W + 8, 0, 16, 12, s.usb_axis - thickness / 2, s.usb_axis + thickness / 2
    )


def export(parts, name):
    folder = OUT / "solids"
    folder.mkdir(parents=True, exist_ok=True)
    scene = trimesh.Scene()
    for k, v in parts.items():
        assert volume(v) > 0, k
        mesh = v.to_mesh()
        obj = trimesh.Trimesh(
            mesh.vert_properties[:, :3] / 1000, mesh.tri_verts, process=False
        )
        scene.add_geometry(obj, node_name=k, geom_name=k)
    scene.export(folder / f"{name}.glb")


def sweep_h1(s, parts, angles, j=PRODUCTION):
    # Every body outside this band is in its own closed quadrant.
    # Keep the real lugs, adjacent caps, pin and stop faces in the sweep.
    clip = paired(box(-2, 32.4, s.h - 3.5, 3, 40, s.h + 2))
    right = union([v ^ clip for v in parts.values()])
    left = opposite(right)
    # Each pin is press-fitted to its fork. Its polygonal facets must
    # rotate with that fork, including at non-integer facet angles.
    shaft = axis(0, s.h, PIN / 2, j.start, j.start + j.length)
    for t in angles:
        moving = fold(right, 0, s.h, t)
        moving_pin = fold(shaft, 0, s.h, t)
        pin_volume = volume(moving_pin ^ left) + volume(opposite(shaft) ^ moving)
        yield t, volume(left ^ moving), pin_volume


def sweep_h2(s, angles):
    frame, pin, link = h2(s)
    parts = {
        **housing(s),
        **keyboard(s),
        **electronics(s),
        "body": frame,
        "pin": pin,
    }
    band = box(-1, -40, -1, s.h + 1, 40, 13)
    right = union([v ^ band for v in parts.values()])
    left = opposite(right)
    for t in angles:
        moving = double_pivot(right, s, t)
        bar = fold(link, -s.h / 2, s.h / 2, t / 2)
        yield t, volume(left ^ moving), volume(bar ^ left) + volume(bar ^ moving)


def generate():
    OUT.mkdir(parents=True, exist_ok=True)
    for cell in (2, 3):
        s = Stack(cell)
        p = assembly(s)
        export(
            {**p, **{f"L_{k}": opposite(v) for k, v in p.items()}, "pins": pins(s)},
            f"H1-{cell}mm",
        )
        frame, pin, links = h2(s)
        other = {**p, "body": frame, "pin": pin}
        export(
            {
                **other,
                **{f"L_{k}": opposite(v) for k, v in other.items()},
                "links": links,
            },
            f"H2-{cell}mm",
        )
        with (OUT / f"sweep-{cell}mm.csv").open("w", newline="") as out:
            log = csv.writer(out)
            log.writerow(
                [
                    "opening_deg",
                    "H1_body_mm3",
                    "H1_pin_mm3",
                    "H2_body_mm3",
                    "H2_link_mm3",
                ]
            )
            for (t, u, v), (_, b, c) in zip(
                sweep_h1(s, p, ANGLES), sweep_h2(s, ANGLES), strict=True
            ):
                log.writerow([180 - t, u, v, b, c])


if __name__ == "__main__":
    generate()
