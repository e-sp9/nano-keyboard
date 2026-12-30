"""v2 concept A: one hinge axis, one USB-C, one MCU, no visible fastener. In mm.

Origin: the seam at x = 0, key rows centred on y = 0, case bottom at z = 0,
open flat on the table. The axis is the line x = 0, z = h, where the two
halves meet when closed. The right half is fixed; the left half folds over it.

Everything that is taller than a diode lives in the band behind the keys, so
neither the battery nor the module adds to the thickness. Run this file to
write the open and closed assemblies under .scratch/v2_proposal/solids/.
"""

import sys
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations
from math import cos, radians, sin

import numpy as np
import trimesh
from manifold3d import CrossSection as C
from manifold3d import Manifold as M
from manifold3d import OpType
from nano import PITCH, ROOT, along_y, both, box, centres, mesh, rounded, shell, union
from step1_architecture import (
    CAP,
    CORNER,
    KEY,
    PEG,
    axis,
    cyl,
    lands,
    rect,
    volume,
)

OUT = ROOT / ".scratch" / "v2_proposal" / "solids"
ANGLES = (0, 30, 60, 90, 135, 180)  # opening angle, 180 = flat on the table

# Outline of the open keyboard.
W, FRONT, REAR = 103.5, -39.6, 47.0
CORNER_R, BOTTOM_R, TOP_R = 5.0, 1.2, 0.30
SIDE_WALL, REAR_WALL = 1.5, 1.2
XI, YI = W - SIDE_WALL, REAR - REAR_WALL  # inside faces
KEYS_Y = 34.0  # half depth of the key window
BLOCK = 5.2  # solid hinge block next to the seam
WINDOW = 88.0  # right rear corner beyond this x is RF transparent

# Z stack, bottom up. KEY is the Kailh drawing value used by v1.
FILM, PCB, HALF_GAP, FOOT = 0.15, 0.80, 0.251, 0.20
BEAM = 0.80
SPINE = 0.15  # stainless angle that hides the key sides when closed
NOTCH = 3.0  # length of the tool notch at each end of it

# Hinge. Owner, start, end along y; F is the FPC bay.
PIN, SLEEVE = 2.0, 3.0
STOP_WALL = 0.80  # blind end that holds the pin axially
ENTRY = 1.20  # the board drops in this far forward, then slides back
TILT = 0.20  # headroom in the front slot while the board is lowered
LUGS = (
    ("R", 34.0, 36.0),
    ("F", 36.1, 43.0),
    ("L", 43.1, 44.8),
    ("R", 44.9, 46.9),
    ("L", -35.8, -34.0),
    ("R", -37.4, -35.9),
    ("L", -39.5, -37.5),
)
PINS = ((34.8, 45.8), (-38.8, -34.8))
PLUGS = ((45.8, 46.9), (-39.5, -38.8))

# Flexible circuit: 12 cores, 0.5 pitch, single copper layer.
CORES, FPC_W, FPC_T, GUARD = 12, 6.5, 0.12, 0.10
FPC_Y = (36.1 + 43.0) / 2
CHANNEL = (36.1, 43.0)
R_WRAP = SLEEVE / 2 + FPC_T / 2  # neutral line on the sleeve
R_MIN = 1.5
ZIF_X, ZIF_L, ZIF_W, ZIF_H, ZIF_Z = 13.5, 5.5, 11.0, 2.0, 0.40
LOOP_X = 20.0  # centre of the rolling loop when open

# Fasteners: four identical M1.6 x 4 low heads, under the rear feet.
SCREWS_X, SCREW_Y = (28.0, 80.4), 37.5
THREAD, LENGTH, HEAD, HEIGHT = 1.6, 4.0, 3.0, 0.60
INSERT, BOSS = 2.5, 2.4  # insert diameter, boss radius
TAB = (-4.4, -0.8, -2.5, 0.8)  # cover tab beside each boss, holds the board
FEET = {"rear": (3.5, 35.65, 87.0, 39.35), "front": (3.5, -37.95, 100.0, -34.25)}
RECESS = 0.15

# Magnets, all N52. Poles face the seam (open) or the closing plane (closed).
SEAM_MAGNETS = ((35.6, 45.6), (-37.9, -34.9))  # y range, 2 x 2 section
SHUT_FRONT = (96.5, -36.35, 3.0, 4.0)  # x, y, diameter, length
SHUT_REAR = (80.4, 42.85, 4.0, 3.0)
SKIN = 0.80
SCOOP = (80.0, 1.0, 9.0, 1.1)  # x, depth, half length, height of the nail recess

USB_X = 71.0
MOUTH = REAR - 0.10
CELL = (31.5, 34.4, 63.9, 45.4, 3.5)
MODULE = (85.1, 34.1, 100.6, 44.6, 2.25)


@dataclass(frozen=True)
class Spec:
    """`cnc` is 6061 with a moulded band cover. `print` is A1 mini PLA."""

    process: str = "cnc"
    power: str = "W"  # W: BLE + cell, U: wired only

    def __post_init__(self):
        if self.process not in ("cnc", "print") or self.power not in ("W", "U"):
            raise ValueError(self)

    @property
    def printed(self):
        return self.process == "print"

    @property
    def floor(self):
        return 1.20 if self.printed else 0.80

    @property
    def bore(self):  # diameter; the printed hole closes by about 0.10
        return 2.20 if self.printed else 2.06

    @property
    def lug(self):  # barrel radius
        return self.bore / 2 + (1.20 if self.printed else 0.82)

    @property
    def relief(self):
        return self.lug + (0.20 if self.printed else 0.15)

    @property
    def play(self):  # extra axial gap taken off each lug face
        return 0.05 if self.printed else 0.0

    @property
    def cover(self):
        return 1.20

    @property
    def base(self):
        return self.floor + FILM

    @property
    def face(self):
        return self.base + PCB

    @property
    def clamp(self):
        """Where the cover boss lands on the floor boss."""
        return seat(self) + (1.20 if self.printed else 0.80)

    @property
    def h(self):
        return round(self.face + KEY + HALF_GAP, 6)

    @property
    def fpc_z(self):
        return self.h - R_WRAP

    @property
    def stack(self):
        """One half, outside of the foot to the closing plane."""
        return {
            "foot": FOOT,
            "floor": self.floor,
            "film": FILM,
            "pcb": PCB,
            "switch": KEY - 0.70,
            "keycap roof": 0.70,
            "half gap": HALF_GAP,
        }

    @property
    def window(self):
        return self.power == "W" and not self.printed


def mirrored(p):
    return p.mirror((1, 0, 0))


def corner_box(x, y, X, Y, r, z, Z):
    """Box with only its outer rear corner rounded, to follow the case."""
    flat = C([[(x, y), (X, y), (X, Y - r), (X - r, Y), (x, Y)]]) + C.circle(
        r, 64
    ).translate((X - r, Y - r))
    return flat.extrude(Z - z).translate((0, 0, z))


def strip(area, z, Z, inset=0.0):
    x, y, X, Y = area
    return rect(
        (x + X) / 2,
        (y + Y) / 2,
        X - x - 2 * inset,
        Y - y - 2 * inset,
        z,
        Z,
        (Y - y) / 2 - inset - 1e-3,
    )


def outer(s):
    """The whole open case as one convex, soft-edged block."""
    steps = [radians(a) for a in range(0, 91, 10)]
    low = [(BOTTOM_R * (1 - cos(a)), BOTTOM_R * (1 - sin(a))) for a in steps]
    high = [
        (s.h - TOP_R * (1 - sin(a)), TOP_R * (1 - cos(a)))
        for a in (radians(b) for b in range(0, 91, 15))
    ]
    return shell(0, (FRONT + REAR) / 2, 2 * W, REAR - FRONT, CORNER_R, low + high)


def lug_span(s, a, b):
    """Printed lugs lose a little width, except on the faces nobody touches."""
    outer_end = max(abs(a), abs(b)) > 46 or min(a, b) < -39
    inner_end = KEYS_Y in (a, -b)
    first = 0 if (inner_end if a > 0 else outer_end) else s.play
    last = 0 if (outer_end if a > 0 else inner_end) else s.play
    return a + first, b - last


def tray(s, side):
    """Return the metal body and the RF corner, in +x coordinates."""
    h, f = s.h, s.floor
    solid = outer(s) ^ box(0, FRONT - 1, -1, W + 1, REAR + 1, h + 1)
    edge = C.hull_points(
        np.array([(-1, -1), (0.25, -1), (0.25, 0), (0, 0.25), (-1, 0.25)])
    )
    body = solid - along_y(edge, FRONT - 1, REAR + 1, 0)

    # One pocket from above: key window, then the band behind it.
    body -= box(-1, -KEYS_Y, s.face - SPINE, XI, KEYS_Y, h + 1)
    body -= box(BEAM, -KEYS_Y, f, XI, KEYS_Y, h)
    body -= corner_box(BLOCK, KEYS_Y - 0.1, XI, YI, 3.7, f, h + 1)
    # The front edge of the board tucks under the front rail.
    lip = -KEYS_Y - 0.7 - ENTRY
    body -= box(6, lip, s.base, 94, -KEYS_Y + 0.1, s.face + TILT)

    x, y, X, Y = FEET["rear"]
    body += box(BLOCK - 0.1, y - 0.4, f - 0.1, X + 0.4, Y + 0.4, s.base)
    for u in SCREWS_X:
        body += cyl(u, SCREW_Y, BOSS, f - 0.1, s.clamp)
    for area in FEET.values():
        body -= strip(area, -1, RECESS)
    for u in SCREWS_X:
        body -= cyl(u, SCREW_Y, HEAD / 2 + 0.1, 0, seat(s))
        body -= cyl(u, SCREW_Y, THREAD / 2 + 0.1, 0, 5)

    # Barrel. Each lug is a plain cylinder grown out of its own block.
    for owner, a, b in LUGS:
        if owner == side:
            body += axis(0, h, s.lug, *lug_span(s, a, b))
        else:
            # The end lugs also clear the case face behind them.
            far = 1.0 if max(abs(a), abs(b)) > 46 or min(a, b) < -39 else 0.1
            lo, hi = (a - 0.1, b + far) if a > 0 else (a - far, b + 0.1)
            body -= axis(0, h, s.relief, lo, hi)
    body -= axis(0, h, s.bore / 2, PINS[0][0], REAR + 1)
    body -= axis(0, h, s.bore / 2, FRONT - 1, PINS[1][1])
    # Push-out holes behind each pin, reached from the key side.
    body -= axis(0, h, 0.5, 33.0, 35.0) + axis(0, h, 0.5, -35.0, -33.0)
    # FPC channel through the hinge block, open at the top for the cutter and
    # for laying the ribbon in. A tongue of the cover closes it.
    a, b = CHANNEL
    body -= box(-0.1, a, s.fpc_z - FPC_T / 2 - GUARD - 0.17, BLOCK + 0.1, b, h + 1)

    for a, b in SEAM_MAGNETS:
        body -= box(-0.1, a - 0.05, 0.85, 2.15, b + 0.05, 2.95)
    x, y, d, _ = SHUT_FRONT
    body -= cyl(x, y, d / 2 + 0.05, 0, h - SKIN)
    # Shallow crescent in the front edge, so a nail can open the closed case.
    x, deep, reach, tall = SCOOP
    r = (reach**2 + deep**2) / (2 * deep)
    body -= M.cylinder(tall + 1, r, circular_segments=720).translate(
        (x, FRONT + deep - r, h - tall)
    )

    window = M()
    if side == "R":
        body -= usb_opening(s)
        if s.window:
            zone = box(WINDOW, KEYS_Y, -1, W + 1, REAR + 1, h + 1)
            # The floor under the last key row belongs to the keep-out too.
            zone += box(WINDOW, KEYS_Y - 0.9, -1, XI, KEYS_Y + 0.1, f + 0.01)
            window = (body ^ zone) + (
                # Bonding flange behind the metal wall.
                box(WINDOW - 3.4, YI - 1.0, s.face + 0.1, WINDOW + 1, YI, h - 1.25)
            )
            body -= zone
    return body, window


def seat(s):
    """Underside of the screw heads, 0.10 above the feet."""
    return RECESS + HEIGHT + 0.10


def usb_axis(s):
    return s.face - 0.80 + 3.16 / 2


def usb_opening(s):
    slot = C([rounded(8.94 + 0.24, 3.16 + 0.24, 1.42)])
    return along_y(slot, YI - 0.1, REAR + 1, usb_axis(s)).translate((USB_X, 0, 0))


def cover(s):
    """Lid of the band. Two bosses take the screws, two ribs hold the board."""
    h, low = s.h, s.h - s.cover
    lid = corner_box(BLOCK + 0.05, KEYS_Y + 0.05, XI - 0.05, YI - 0.05, 3.65, low, h)
    a, b = CHANNEL
    lid += box(s.relief, a + 0.05, low, BLOCK + 0.1, b - 0.05, h)
    bottom = s.clamp
    for x in SCREWS_X:
        lid += cyl(x, SCREW_Y, BOSS, bottom, low + 0.1)
        # A tab in its own slot stops the board and takes the USB plug force.
        u, v, U, V = TAB
        lid += box(x + u, SCREW_Y + v, s.base + 0.1, x + U, SCREW_Y + V, low + 0.1)
        lid += box(x + U - 0.1, SCREW_Y + v, bottom + 0.1, x, SCREW_Y + V, low + 0.1)
        lid -= cyl(x, SCREW_Y, INSERT / 2, bottom - 0.1, bottom + 3.0)
        lid -= cyl(x, SCREW_Y, THREAD / 2 + 0.1, bottom, seat(s) + LENGTH + 0.1)
    for a, b in ((20.0, 24.5), (78.0, 84.0)):
        lid += box(a, KEYS_Y + 0.1, s.face, b, KEYS_Y + 1.1, low + 0.1)
    x, y, d, t = SHUT_REAR
    lid += cyl(x, y, d / 2 + 0.85, h - SKIN - t, low + 0.1)
    return lid - cyl(x, y, d / 2 + 0.05, 0, h - SKIN)


def board(s, side):
    """Two layers, parts on the top face only."""
    b, t = s.base, s.face
    # The front corners stay clear of the rail while the board is forward.
    front = -KEYS_Y + 0.1 + ENTRY
    plate = box(BEAM + 0.05, front, b, 101.3, KEYS_Y + 1.2, t)
    plate += box(6.1, -KEYS_Y - 0.6, b, 93.9, front + 0.1, t)
    if side == "R":
        plate += box(5.4, 35.0, b, 30.9, 45.4, t)
        if s.power == "W":
            plate -= box(30.9, KEYS_Y + 0.1, b - 1, 64.5, 50, t + 1)
        else:
            plate += box(30.0, 35.0, b, 65.0, 45.4, t)
        plate += corner_box(64.5, 35.0, 101.3, 45.4, 3.6, b, t)
        plate -= box(USB_X - 4.62, 40.2, b - 1, USB_X + 4.62, 50, t + 1)
        for x in (USB_X - 5.62, USB_X + 5.62):
            for y, length in ((MOUTH - 2.1, 1.8), (MOUTH - 6.1, 1.4)):
                plate -= rect(x, y, 0.60, length, b - 1, t + 1, 0.295)
    else:
        plate += box(5.4, 35.0, b, ZIF_X + 0.5, 45.4, t)
        for x in SCREWS_X:
            plate += box(x - 5.6, 35.0, b, x + 3.8, 42.4, t)
    plate -= box(-1, KEYS_Y - 0.1, b - 1, 5.4, 50, t + 1)
    for x in SCREWS_X:
        ends = [cyl(x, y, 2.7, b - 1, t + 1) for y in (SCREW_Y, SCREW_Y + ENTRY)]
        plate -= union(ends).hull()
        u, v, U, V = TAB
        y, Y = SCREW_Y + v - 0.1, SCREW_Y + V + 0.1
        plate -= box(x + u - 0.1, y, b - 1, x + U + 0.3, Y, t + 1)
    return plate


def seats(side):
    return [(x, y) for x, y, _ in centres(side == "L")]


def switch(s, travel=0.0):
    """Kailh envelope with the largest measured cap, as in v1."""
    z = s.face
    return union(
        [
            rect(0, 0, 13.5, 13, z, z + 1.6),
            rect(0, 0, 13.31, 13, z + 1.4, z + KEY - 0.70 - travel),
            rect(0, 0, CAP, CAP, z + KEY - 2.25 - travel, z + KEY - travel, CORNER),
            lands(z),
            *[cyl(u, v, r, z - 0.60, z + 0.1) for u, v, r in PEG],
        ]
    )


def diodes(s, side):
    """SOD-523 in the star between four caps, the rest under the band cover."""
    z = s.face
    spots = [(PITCH * i, PITCH * j) for i in range(1, 6) for j in (-1, 0, 1)]
    row = {
        "R": (7, 10, 26.2, 29.8, 65.8, 68.3, 70.8, 73.3, 75.8),
        "L": (16, 18.4, 26.2, 29.8, 34, 40, 46, 52, 58),
    }
    spots += [(x, KEYS_Y + 0.65) for x in row[side]]
    part = rect(0, 0, 2.0, 0.8, z, z + 0.70)
    placed = union([part.translate((x, y, 0)) for x, y in spots])
    assert len(spots) == 24
    return placed if side == "R" else mirrored(placed)


def zif(s):
    """Generic 0.5 mm, 12 way, 2.0 high. The mouth faces -x."""
    z = s.face
    x, y = ZIF_X, FPC_Y
    body = box(x, y - ZIF_W / 2, z, x + ZIF_L, y + ZIF_W / 2, z + ZIF_H)
    return body - box(
        x - 1,
        y - FPC_W / 2 - 0.1,
        z + ZIF_Z - 0.15,
        x + 2.6,
        y + FPC_W / 2 + 0.1,
        z + ZIF_Z + 0.15,
    )


def usb(s):
    # SHOU HAN C2906289 p.6, drawn for a 0.80 board: shell sunk 0.80.
    z = s.face
    x = USB_X
    shape = C([rounded(8.94, 3.16, 1.30)])
    parts = [
        along_y(shape, MOUTH - 6.5, MOUTH, usb_axis(s)).translate((x, 0, 0)),
        box(x - 3.52, MOUTH - 7.8, z, x + 3.52, MOUTH - 6.4, z + 0.25),
    ]
    for u in (-5.62, 5.62):
        for y, length in ((MOUTH - 2.1, 1.8), (MOUTH - 6.1, 1.4)):
            parts.append(rect(x + u, y, 0.28, length - 0.6, z - 0.70, z + 0.3, 0.135))
            parts.append(rect(x + u * 0.89, y, 1.65, length, z, z + 1.0))
    return union(parts)


def electronics(s):
    z = s.face
    parts = {"USB": usb(s), "ZIF": zif(s)}
    if s.power == "W":
        x, y, X, Y, t = CELL
        parts["cell"] = box(x, y, s.base + 0.05, X, Y, s.base + 0.05 + t)
        x, y, X, Y, t = MODULE
        parts["module"] = box(x, y, z, X, Y, z + t)
        for name, u in (("charger", 66.2), ("regulator", 69.5), ("esd", 72.8)):
            parts[name] = rect(u, 37.2, 3.2, 3.2, z, z + 1.45)
    else:
        parts["mcu"] = rect(50, 40, 9.2, 9.2, z, z + 1.60)
        parts["regulator"] = rect(60, 40, 3.2, 3.2, z, z + 1.40)
    return parts


def spine(s):
    """Angle glued to the seam beam, level with the board and below the rim."""
    x, y, low = 0.02, KEYS_Y - 0.1, s.face - SPINE
    wall = box(x, -y, low, x + SPINE, y, s.h - 0.05)
    # Notches at both ends let a bent 0.8 wire reach the push-out holes.
    wall -= both(box(-1, y - NOTCH, s.h - 0.45, 1, y + 1, s.h))
    return wall + box(x, -y, low, BEAM, y, s.face)


def fasteners(s):
    parts = {}
    for i, x in enumerate(SCREWS_X):
        z = seat(s)
        parts[f"screw{i}"] = cyl(x, SCREW_Y, HEAD / 2, z - HEIGHT, z) + cyl(
            x, SCREW_Y, THREAD / 2, z, z + LENGTH
        )
        low = s.clamp
        parts[f"insert{i}"] = cyl(x, SCREW_Y, INSERT / 2, low, low + 3.0) - cyl(
            x, SCREW_Y, THREAD / 2, low - 1, low + 4
        )
    for name, area in FEET.items():
        parts[f"foot_{name}"] = strip(area, -FOOT, RECESS, 0.05)
    for i, (a, b) in enumerate(SEAM_MAGNETS):
        parts[f"open{i}"] = box(0.10, a, 0.90, 2.10, b, 2.90)
        # Black film over the magnet, just below the seam face.
        parts[f"veil{i}"] = box(0.02, a, 0.90, 0.08, b, 2.90)
    x, y, d, t = SHUT_FRONT
    parts["shut0"] = cyl(x, y, d / 2, s.h - SKIN - t, s.h - SKIN)
    x, y, d, t = SHUT_REAR
    parts["shut1"] = cyl(x, y, d / 2, s.h - SKIN - t, s.h - SKIN)
    return parts


def half(s, side, travel=0.0):
    """All bodies that move with one half, at the open position."""
    body, window = tray(s, side)
    parts = {"tray": body, "cover": cover(s), "pcb": board(s, side)}
    parts |= {"spine": spine(s), **fasteners(s)}
    if side == "R":
        parts |= electronics(s)
        if s.window:
            parts["window"] = window
        drills = parts["pcb"]
    else:
        # Turned round: its mouth faces the loop, away from the seam.
        parts["ZIF"] = mirrored(zif(s)).translate((2 * ZIF_X, 0, 0))
        parts = {k: mirrored(v) for k, v in parts.items()}
        drills = parts["pcb"]
    key = switch(s, travel)
    pegs = union([cyl(u, v, r + 0.02, s.base - 1, s.face + 1) for u, v, r in PEG])
    for i, (x, y) in enumerate(seats(side)):
        parts[f"key{i:02}"] = key.translate((x, y, 0))
        drills -= pegs.translate((x, y, 0))
    parts["pcb"] = drills
    parts["diodes"] = diodes(s, side)
    return parts


def shafts(s):
    """Pins and blanking plugs. They stay with the right half."""
    parts = {}
    for i, ((a, b), (c, d)) in enumerate(zip(PINS, PLUGS)):
        parts[f"pin{i}"] = axis(0, s.h, PIN / 2, a, b)
        parts[f"plug{i}"] = axis(0, s.h, s.bore / 2 - 0.01, c, d)
    a, b = LUGS[1][1:]
    parts["sleeve"] = axis(0, s.h, SLEEVE / 2, a + 0.05, b - 0.05) - axis(
        0, s.h, PIN / 2 + 0.01, a - 1, b + 1
    )
    return parts


def turn(part, s, opening):
    """Fold the left half up and over the axis."""
    return (
        part.translate((0, 0, -s.h))
        .rotate((0, 180 - opening, 0))
        .translate((0, 0, s.h))
    )


# Flexible circuit -----------------------------------------------------------


def arc(cx, cz, r, a, b, step=2.0):
    """Chords tangent to the circle, so a ribbon never cuts the sleeve."""
    n = max(2, int(abs(b - a) / step) + 2)
    r /= cos(radians(b - a) / (n - 1) / 2)
    t = np.radians(np.linspace(a, b, n))
    return np.column_stack((cx + r * np.cos(t), cz + r * np.sin(t)))


def ess(x, z, X, Z, r):
    """Two tangent arcs joining horizontal runs at different heights."""
    rise = abs(Z - z)
    a = np.degrees(np.arccos(1 - rise / (2 * r)))
    run = 2 * r * sin(radians(a))
    up, ahead = np.sign(Z - z), np.sign(X - x)
    t = np.radians(np.linspace(0, a, 25))
    first = np.column_stack((r * np.sin(t), r * (1 - np.cos(t))))
    second = [run, rise] - first[::-1]
    path = np.vstack((first, second[1:]))
    start = x + ahead * (abs(X - x) - run) / 2
    return path * [ahead, up] + [start, z]


@dataclass(frozen=True)
class Flex:
    """Exact ribbon path. It only bends on the sleeve and rolls in the loop."""

    s: Spec
    opening: float

    @property
    def wrap(self):
        return radians(180 - self.opening)

    @property
    def low(self):
        return self.s.base + 0.35  # return run of the loop

    @property
    def loop_r(self):
        return (self.s.fpc_z - self.low) / 2

    @property
    def loop_x(self):
        # Closing draws R_WRAP * wrap from the loop, which rolls half as far.
        return LOOP_X - R_WRAP * self.wrap / 2

    @cached_property
    def right(self):
        z, end = self.s.fpc_z, self.s.face + ZIF_Z
        return np.vstack(([(0, z)], ess(6.0, z, 12.6, end, 3.0), [(ZIF_X + 2.5, end)]))

    @cached_property
    def left(self):
        """In the left half's own frame, from the sleeve to its connector."""
        z, end = self.s.fpc_z, self.s.face + ZIF_Z
        return np.vstack(
            (
                [(0, z)],
                arc(-self.loop_x, z - self.loop_r, self.loop_r, 90, 270),
                ess(-17.3, self.low, -13.9, end, 3.0),
                [(-ZIF_X + 2.5, end)],
            )
        )

    def fold(self, path):
        """Left frame to the right frame, about the axis."""
        t, h = self.wrap, self.s.h
        x, z = path[:, 0], path[:, 1] - h
        return np.column_stack((x * cos(t) + z * sin(t), h - x * sin(t) + z * cos(t)))

    @cached_property
    def path(self):
        on = arc(0, self.s.h, R_WRAP, -90, -90 - np.degrees(self.wrap))
        middle = on[1:-1] if self.wrap else on[:0]
        joined = np.vstack((self.right[::-1], middle, self.fold(self.left)))
        keep = np.r_[True, np.hypot(*np.diff(joined, axis=0).T) > 1e-6]
        return joined[keep]

    @property
    def length(self):
        chords = sum(
            np.hypot(*np.diff(p, axis=0).T).sum() for p in (self.right, self.left)
        )
        return chords + R_WRAP * self.wrap

    @property
    def radii(self):
        """Neutral line radius of each bend in the path."""
        r = {"loop": self.loop_r, "to right ZIF": 3.0, "to left ZIF": 3.0}
        return r | ({"sleeve": R_WRAP} if self.wrap else {})

    def solid(self):
        return ribbon(self.path, FPC_T, FPC_W)

    def guard(self):
        """Loose film outside the ribbon: bonded right, sliding left."""
        gap = (FPC_T + GUARD) / 2
        r, z = R_WRAP + gap, self.s.fpc_z - gap
        free = 12.0 - r * self.wrap
        on = arc(0, self.s.h, r, -90, -90 - np.degrees(self.wrap))
        tail = self.fold(np.array([(0, z), (-free, z)]))
        p = np.vstack(([(BLOCK - 0.2, z)], on if self.wrap else [(0, z)], tail[1:]))
        return ribbon(p, GUARD - 0.002, FPC_W)


def ribbon(path, t, w):
    d = np.diff(path, axis=0)
    d /= np.hypot(*d.T)[:, None]
    n = np.column_stack((-d[:, 1], d[:, 0]))
    m = np.vstack((n[:1], n[:-1] + n[1:], n[-1:]))
    m /= np.einsum("ij,ij->i", m, np.vstack((n[:1], n)))[:, None]
    quads = []
    for i in range(len(path) - 1):
        a, b = path[i], path[i + 1]
        u, v = m[i] * t / 2, m[i + 1] * t / 2
        quads.append(C.hull_points(np.array([a - u, b - v, b + v, a + u])))
    flat = C.batch_boolean(quads, OpType.Add)
    return along_y(flat, FPC_Y - w / 2, FPC_Y + w / 2, 0)


# Assembly and checks --------------------------------------------------------


def assembly(s=Spec(), opening=180, travel=0.0, halves=None):
    right, left = halves or (half(s, "R", travel), half(s, "L", travel))
    parts = {f"R_{k}": v for k, v in (right | shafts(s)).items()}
    parts |= {f"L_{k}": turn(v, s, opening) for k, v in left.items()}
    f = Flex(s, opening)
    return parts | {"fpc": f.solid(), "guard": f.guard()}


def collisions(parts, floor=1e-6):
    """Every pair whose boxes meet, with the volume they share."""
    bounds = {k: v.bounding_box() for k, v in parts.items()}
    for a, b in combinations(parts, 2):
        A, B = bounds[a], bounds[b]
        if any(A[i] >= B[i + 3] or B[i] >= A[i + 3] for i in range(3)):
            continue
        v = volume(parts[a] ^ parts[b])
        if v > floor:
            yield a, b, v


def extent(parts):
    b = np.array([p.bounding_box() for p in parts])
    return b[:, :3].min(axis=0), b[:, 3:].max(axis=0)


def closed_thickness(s):
    return 2 * sum(s.stack.values())


# Grams per mm3. Switch and passives are estimates, the rest is volume.
DENSITY = {"6061": 2.70e-3, "PA12": 1.02e-3, "PLA": 1.24e-3, "FR4": 1.85e-3}
SWITCH_G, CAP_G = 0.75, 0.42


def mass(s):
    metal = DENSITY["PLA" if s.printed else "6061"]
    lid = DENSITY["PLA" if s.printed else ("PA12" if s.power == "W" else "6061")]
    total = 48 * (SWITCH_G + CAP_G)
    for side in "RL":
        p = half(s, side)
        for k, v in p.items():
            if k == "tray":
                total += v.volume() * metal
            elif k in ("cover", "window"):
                total += v.volume() * lid
            elif k == "pcb":
                total += v.volume() * DENSITY["FR4"]
            elif k.startswith(("open", "shut")):
                total += v.volume() * 7.5e-3
            elif k.startswith(("screw", "insert", "spine")):
                total += v.volume() * 8.0e-3
            elif k.startswith("foot"):
                total += v.volume() * 1.2e-3
            elif k == "cell":
                total += v.volume() * 2.0e-3
        total += 2.5  # connectors, module and passives per half
    return total + sum(v.volume() * 7.9e-3 for v in shafts(s).values())


def export(parts, path):
    scene = trimesh.Scene()
    for name, part in parts.items():
        scene.add_geometry(mesh(part), node_name=name, geom_name=name)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene.export(path)


def generate(s=Spec()):
    halves = half(s, "R"), half(s, "L")
    for name, opening in (("open", 180), ("closed", 0)):
        parts = assembly(s, opening, halves=halves)
        export(parts, OUT / f"{s.process}-{s.power}-{name}.glb")
        low, high = extent(parts.values())
        worst = max((v for *_, v in collisions(parts)), default=0.0)
        size = " x ".join(f"{v:.2f}" for v in high - low)
        print(f"{s.process} {s.power} {name:6} {size}  overlap {worst:.6f} mm3")
    print(f"  mass about {mass(s):.0f} g, flex {Flex(s, 180).length:.2f} mm")
    if s.printed:
        folder = OUT / "stl"
        folder.mkdir(parents=True, exist_ok=True)
        for side, parts in zip("RL", halves):
            for name in ("tray", "cover"):
                mesh(parts[name]).export(folder / f"{side}_{name}.stl")


if __name__ == "__main__":
    chosen = [Spec(*a.split("-")) for a in sys.argv[1:]]
    for spec in chosen or [Spec(), Spec("cnc", "U"), Spec("print", "W")]:
        generate(spec)
