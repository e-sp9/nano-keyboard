"""v2 architecture, zero bezel: 48 keys, a 1.5 mm rim and nothing else. In mm.

Origin: the seam at x = 0, key rows centred on y = 0, case bottom at z = 0,
open flat on the table. The axis is the line x = 0, z = h, where the two
halves meet when closed. The right half is fixed; the left half folds over it.

All parts except the switches hang from the underside of the board. The USB-C
shell under a rear key sets the thickness of both halves. Run this file to
write the open and closed assemblies under .scratch/v2/solids/.
"""

import sys
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations
from math import atan2, cos, hypot, pi, radians, sin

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

OUT = ROOT / ".scratch" / "v2" / "solids"
ANGLES = (0, 30, 60, 90, 135, 180)  # opening angle, 180 = flat on the table

# Plan view. The rim follows the largest measured cap (16.30) at 0.15.
XI, YI = 101.80, 33.80  # inside faces of the rim
CORNER_R, BOTTOM_R, TOP_R = 3.0, 1.0, 0.60
STEP_Y = 33.0  # below the board the front wall is this thick
TONGUE = (5.0, 98.5, 34.25)  # rear edge of the board, held under the rim
GROOVE = (2.5, 98.8, 34.35)

# Z stack, bottom up. KEY is the Kailh drawing value used by v1.
FLOOR, PCB, HALF_GAP, FOOT = 0.90, 0.80, 0.211, 0.20
SHELL, SHELL_GAP, SOLDER = 3.16, 0.05, 0.05
LABEL = 0.20  # stainless plate that closes the case under the USB shell
BEAM, BEAM_TOP = 0.80, 2.50
LEAF = 0.15  # black stainless angle, hides the key sides when closed
RECESS = 0.10

# Hinge. The right lugs sit inside the left ones; both fit in the rim.
PIN, LUG_WALL, RELIEF, SKIN = 1.60, 0.82, 0.15, 0.30
PRINT_BORE, ARC_SHIFT, BRIDGE = 1.74, 0.11, 0.64
SEAM_BEVEL, BED_BEVEL = 0.25, 0.20

# Flexible circuit: 10 cores, 0.5 pitch, two per slit strand, one layer.
CORES, FPC_W, FPC_T, FPC_Y = 10, 5.5, 0.10, 27.0
FPC_Z = FLOOR + 0.10
SHOE_R = 1.50  # guides the ribbon round each case edge
R_WRAP = SHOE_R + FPC_T / 2  # neutral line on the shoe
R_MIN = 1.5
SPINE_X = 0.16  # ribbon centre behind the closed spine
STRANDS, STRAND_W, STRAND_P = 5, 0.80, 1.0
STEM_X = 9.0  # centre of the strands half way through the travel
ANCHOR = (-21.0, -23.0)  # bonded to a block under the board
ZIF_Y, ZIF_L, ZIF_W, ZIF_H = -26.0, 4.5, 8.8, 1.0
SLED = 5.0
POST_X, SPRING_D = 36.0, 1.2

# Fasteners: two M1.6 x 2.5 low heads per half, under the front foot.
SCREWS = ((25.5, -30.3), (76.5, -30.3))
THREAD, LENGTH, HEAD, HEIGHT = 1.6, 2.5, 3.0, 0.60
NUT, SPIGOT, BOSS = 3.5, 2.2, 2.4
SEAT, CLAMP = RECESS + HEIGHT + 0.10, 1.60
FOOT_Y = (27.9, 32.7)

STARS = [(PITCH * i, PITCH * j) for i in range(1, 6) for j in (-1, 0, 1)]
LOCATORS = ((42.5, -23.0), (93.5, -23.0))  # hidden under two switches

# Magnets, all N52.
OPEN_Y = ((-30.0, -20.0), (6.0, 16.0))  # 10 x 1.5 x 2 beside the seam
OPEN_X, OPEN_Z = (0.10, 2.10), (0.95, 2.45)
SHUT_X, SHUT_D, SHUT_L = 85.0, 1.5, 5.0  # upright, between four caps
SHUT_Y = (-17.0, 17.0)

USB_X, USB_Y = 76.5, 25.5  # the key above the connector
MOUTH = 35.15
CELL = (20.5, -15.0, 64.5, 15.0, 1.5)
MODULE = (92.9, -4.0, 100.9, 4.0, 1.0)
WINDOW = (95.0, 7.0, 3.3)  # x from, half width, height of the RF slot


@dataclass(frozen=True)
class Spec:
    """`cnc` is 6061. `print` is A1 mini PLA with a rim 0.2 mm thicker."""

    process: str = "cnc"
    power: str = "U"  # U: wired only, W: BLE + cell

    def __post_init__(self):
        if self.process not in ("cnc", "print") or self.power not in ("W", "U"):
            raise ValueError(self)

    @property
    def printed(self):
        return self.process == "print"

    @property
    def rim(self):
        return 1.70 if self.printed else 1.50

    @property
    def w(self):  # one half, seam to outer face
        return XI + self.rim

    @property
    def d(self):  # half of the depth
        return YI + self.rim

    @property
    def lugs(self):
        """End faces along y: right lug, then left lug."""
        a, b = (0.75, 0.85) if self.printed else (0.60, 0.70)
        return (YI, YI + a), (YI + b, self.d)

    @property
    def bore(self):  # horizontal width at the pin axis
        return PRINT_BORE if self.printed else PIN + 0.04

    @property
    def lug(self):  # barrel radius
        return 1.77 if self.printed else self.bore / 2 + LUG_WALL

    @property
    def relief(self):
        return self.lug + RELIEF

    @property
    def face(self):
        """Top of the board: the USB shell hangs from it down to the label."""
        return round(LABEL + SHELL_GAP + SHELL + SOLDER, 6)

    @property
    def base(self):
        return round(self.face - PCB, 6)

    @property
    def h(self):
        return round(self.face + KEY + HALF_GAP, 6)

    @property
    def stack(self):
        """One half, outside of the foot to the closing plane."""
        return {
            "foot": FOOT,
            "floor": FLOOR,
            "parts": self.base - FLOOR,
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


def pin_section(s):
    """XZ cutter. Keep the axis on a layer boundary, with half a layer
    of relief above and below it. End the 45 degree tangents on a flat."""
    r = s.bore / 2
    if not s.printed:
        return C.circle(r, 64)
    t = np.radians(np.linspace(180, 360, 33))
    bottom = np.column_stack((r * np.cos(t), r * np.sin(t) - ARC_SHIFT))
    t = np.radians(np.linspace(0, 45, 9))
    shoulder = np.column_stack((r * np.cos(t), r * np.sin(t) + ARC_SHIFT))
    top = ARC_SHIFT + r * 2**0.5 - BRIDGE / 2
    roof = [(BRIDGE / 2, top), (-BRIDGE / 2, top)]
    return C([np.vstack((bottom, shoulder, roof, shoulder[::-1] * [-1, 1]))])


def bed_bevel(part):
    """Relieve the four edges of a rectangular footprint, in print orientation."""
    x, y, z, X, Y, Z = part.bounding_box()
    w, d = X - x, Y - y
    b = BED_BEVEL
    limit = (
        C.square((w, d), center=True)
        .extrude(b, scale_top=(1 - 2 * b / w, 1 - 2 * b / d))
        .mirror((0, 0, 1))
        .translate(((x + X) / 2, (y + Y) / 2, z + b))
    )
    if Z > z + b + 1e-6:
        limit += box(x, y, z + b, X, Y, Z)
    return part ^ limit


def slab(x, y, X, Y, z, Z, r):
    """Box with its two outer corners rounded."""
    flat = C([rounded(2 * X, Y - y, r)]) ^ C.square((X - x, Y - y)).translate(
        (x, (y - Y) / 2)
    )
    return flat.extrude(Z - z).translate((0, (y + Y) / 2, z))


def feet(s, side):
    """Rubber strips. The rear right one leaves room for the USB label."""
    a, b = FOOT_Y
    strips = {"front": (3.5, -b, 99.0, -a)}
    if side == "R":
        strips["rear"] = (3.5, a, USB_X - 10.5, b)
        strips["corner"] = (USB_X + 10.5, a, 99.0, b)
    else:
        strips["rear"] = (3.5, a, 99.0, b)
    return strips


def strip(area, z, Z, inset=0.0):
    x, y, X, Y = area
    r = (Y - y) / 2 - inset - 1e-3
    size = X - x - 2 * inset, Y - y - 2 * inset
    return rect((x + X) / 2, (y + Y) / 2, *size, z, Z, r)


def outer(s):
    """The whole open case as one convex, soft-edged block."""
    low = [
        (BOTTOM_R * (1 - cos(a)), BOTTOM_R * (1 - sin(a)))
        for a in (radians(b) for b in range(0, 91, 10))
    ]
    high = [
        (s.h - TOP_R * (1 - sin(a)), TOP_R * (1 - cos(a)))
        for a in (radians(b) for b in range(0, 91, 10))
    ]
    return shell(0, 0, 2 * s.w, 2 * s.d, CORNER_R, low + high)


def pillars(s, side):
    """Board supports. The cell of the wireless build displaces two."""
    gone = ((34, 0), (51, 0)) if s.power == "W" and side == "R" else ()
    return [p for p in STARS if p not in gone]


def tray(s, side):
    """Return the metal body and the RF window, in +x coordinates."""
    h, f = s.h, FLOOR
    half = box(0, -99, -1, 200, 99, h + 1)
    body = outer(s) ^ half
    c = SEAM_BEVEL
    edge = C.hull_points(np.array([(-1, -1), (c, -1), (c, 0), (0, c), (-1, c)]))
    body -= along_y(edge, -99, 99, 0)

    # One pocket, all of it open to the top.
    body -= slab(-1, -YI, XI, YI, BEAM_TOP, h + 1, 1.5)
    body -= slab(BEAM, -YI, XI, YI, f, h, 1.5)
    room = slab(BEAM, -YI, XI, YI, f - 0.1, s.face, 1.5)
    inside = box(3.0, -YI - 0.1, f - 0.1, 100.0, -STEP_Y, s.base + 0.65)
    inside += box(3.0, -STEP_Y - 0.1, f - 0.1, 100.0, -STEP_Y + 0.7, s.base)
    for x, y in pillars(s, side):
        inside += cyl(x, y, 1.5, f - 0.1, s.base)
    for x, y in LOCATORS:
        inside += cyl(x, y, 1.5, f - 0.1, s.base)
        inside += cyl(x, y, 0.75, s.base - 0.1, s.base + 0.60)
    for x, y in SCREWS:
        inside += cyl(x, y, BOSS, f - 0.1, CLAMP)
    body += inside ^ room
    # Slot under the rear rim. It holds the board down along its whole length.
    x, X, Y = GROOVE
    # 3.528 clears the PLA slice plane at 3.525 without coinciding with
    # the USB crown at 3.530 (a degenerate edge on float32 STL export).
    body -= box(
        x, YI - 0.1, s.base - 0.05, X, Y, s.face + (0.068 if s.printed else 0.05)
    )

    # The first PLA layer already covers the 0.10 rebate. Use a 0.20
    # adhesive foot directly on the flat base instead.
    if not s.printed:
        for area in feet(s, side).values():
            body -= strip(area, -1, RECESS)
    for x, y in SCREWS:
        body -= cyl(x, y, HEAD / 2 + 0.1, -1, SEAT)
        body -= cyl(x, y, THREAD / 2 + 0.1, 0, 5)

    # Lugs, each grown out of the rim of its own half.
    right, left = s.lugs
    a, b = right if side == "R" else left
    # Match the fixed-point CrossSection edge at YI before exporting float32 STL.
    if side == "R":
        a = room.bounding_box()[4]
    body += both(axis(0, h, s.lug, a, b))
    middle = (right[1] + left[0]) / 2
    a, b = (middle, 99) if side == "R" else (YI - 0.1, middle)
    body -= both(axis(0, h, s.relief, a, b))
    # The pin goes in from the key side; the outer lug is blind.
    body -= both(along_y(pin_section(s), YI - 0.1, s.d - SKIN, h))

    # The ribbon and its shoe drop into this notch from above.
    body -= box(-1, FPC_Y - 3.5, f, BEAM + 0.1, FPC_Y + 3.0, h)
    for a, b in OPEN_Y:
        body -= box(-1, a - 0.05, f, BEAM + 0.1, b + 0.05, h)

    window = M()
    if side == "R":
        body = usb_bay(s, body)
        if s.window:
            x, y, z = WINDOW
            zone = box(x, -y, -1, 200, y, z)
            window = body ^ zone
            body -= zone
    return body, window


def usb_axis(s):
    return LABEL + SHELL_GAP + SHELL / 2


def label_area(s):
    return box(USB_X - 9, 26.0, -1, USB_X + 9, 99, LABEL)


def usb_opening(s):
    """Rounded at the top. The label plate closes the bottom."""
    y, Y, z = YI - 0.1, s.d + 1, usb_axis(s)
    slot = C([rounded(8.94 + 0.24, 3.16 + 0.24, 1.42)])
    hole = along_y(slot, y, Y, z).translate((USB_X, 0, 0))
    return hole + box(USB_X - slot.bounds()[2], y, -1, USB_X + slot.bounds()[2], Y, z)


def usb_bay(s, body):
    pad = box(USB_X - 10, 25.5, FLOOR - 0.1, USB_X + 10, YI + 0.1, FLOOR + LABEL)
    body += pad
    body -= label_area(s)
    body -= box(USB_X - 4.75, 27.8, -1, USB_X + 4.75, YI + 0.1, 2)
    # Second pass of the slot cutter, for the solder tabs of the shell.
    y, z = MOUTH - 1.10, s.base
    body -= box(USB_X - 6.6, YI - 0.1, z - 1.15, USB_X + 6.6, y, z)
    return body - usb_opening(s)


def label(s):
    """Engraved plate under the connector, flush with the case."""
    return (outer(s) ^ label_area(s)) - box(-99, -99, -1, 200, 26.05, 1)


def usb_slots(s, w=0.60, short=0.0):
    for u in (-5.62, 5.62):
        for setback, length in ((2.1, 1.8), (6.1, 1.4)):
            yield USB_X + u, MOUTH - setback, w, length - short


def board(s, side):
    """Two layers. Factory parts below, switches above."""
    b, t = s.base, s.face
    x, X, Y = TONGUE
    plate = slab(0.90, -STEP_Y + 0.10, 101.65, YI - 0.15, b, t, 1.4)
    plate += box(x, 30, b, X, Y, t)
    if side == "R":
        plate -= box(USB_X - 4.62, MOUTH - 6.70, b - 1, USB_X + 4.62, 99, t + 1)
        for slot in usb_slots(s):
            plate -= rect(*slot, b - 1, t + 1, 0.295)
    for x, y in SCREWS:
        plate -= cyl(x, y, SPIGOT / 2 + 0.05, b - 1, t + 1)
    for x, y in LOCATORS:
        plate -= cyl(x, y, 0.80, b - 1, t + 1)
    for y in SHUT_Y:
        plate -= cyl(SHUT_X, y, SHUT_D / 2 + 0.03, b - 1, t + 1)
    for (x, y), pegs in zip(seats(side), key_pegs(side)):
        for u, v, r in pegs:
            hole = cyl(x + u, y + v, r + 0.02, b - 1, t + 1)
            plate -= hole if side == "R" else mirrored(hole)
    return plate


def seats(side):
    return [(x, y) for x, y, _ in centres(side == "L")]


def key_pegs(side):
    """The peg beside a USB tab is cut off that one switch."""
    for x, y in seats(side):
        above_usb = side == "R" and (x, y) == (USB_X, USB_Y)
        yield PEG[:1] if above_usb else PEG


def switch(s, travel=0.0, pegs=PEG):
    """Kailh envelope with the largest measured cap, as in v1."""
    z = s.face
    return union(
        [
            rect(0, 0, 13.5, 13, z, z + 1.6),
            rect(0, 0, 13.31, 13, z + 1.4, z + KEY - 0.70 - travel),
            rect(0, 0, CAP, CAP, z + KEY - 2.25 - travel, z + KEY - travel, CORNER),
            lands(z),
            *[cyl(u, v, r, z - 0.60, z + 0.1) for u, v, r in pegs],
        ]
    )


def diodes(s, side):
    """One SOD-523 per key, clear of the pillars, the cell and the ribbon."""
    z, spots = s.base, []
    for x, y in seats(side):
        spots.append((x, np.sign(y) * (20.0 if abs(y) > 17 else 16.2)))
    part = rect(0, 0, 2.0, 0.8, z - 0.70, z)
    return union([part.translate((x, y, 0)) for x, y in spots])


def zif(s):
    """Generic 0.5 mm, 10 way, 1.0 high. The mouth faces the rear."""
    z, y = s.base, ZIF_Y
    body = rect(STEM_X, y - ZIF_L / 2, ZIF_W, ZIF_L, z - ZIF_H, z)
    slot = z - ZIF_H / 2
    return body - rect(
        STEM_X, y - 1.0, FPC_W + 0.2, 3.0 + 1.0, slot - 0.15, slot + 0.15
    )


def usb(s):
    """SHOU HAN C2906289 hung from the underside, shell sunk 0.80."""
    z, x, m = s.base - SOLDER, USB_X, MOUTH
    shape = C([rounded(8.94, SHELL, 1.30)])
    parts = [
        along_y(shape, m - 6.5, m, usb_axis(s)).translate((x, 0, 0)),
        box(x - 3.52, m - 7.8, z - 0.25, x + 3.52, m - 6.4, z),
    ]
    for u, y, w, length in usb_slots(s, 0.28, 0.6):
        parts.append(rect(u, y, w, length, z - 0.3, z + 0.70, 0.135))
        inner = x + (u - x) * 0.89
        parts.append(rect(inner, y, 1.65, length + 0.6, z - 1.0, z))
    return union(parts)


def electronics(s):
    z = s.base
    parts = {"USB": usb(s), "esd": rect(USB_X, 23.6, 2.9, 2.8, z - 1.10, z)}
    # Black polyimide between the shell and the switch frame above it.
    x, y, z0 = USB_X, MOUTH - 6.4, s.face - 0.045
    parts["tape"] = box(x - 4.4, y, z0, x + 4.4, YI, z0 + 0.04)
    parts["regulator"] = rect(59.5, 26.0, 2.9, 2.8, z - 1.10, z)
    if s.power == "W":
        x, y, X, Y, t = CELL
        parts["cell"] = box(x, y, FLOOR + 0.05, X, Y, FLOOR + 0.05 + t)
        x, y, X, Y, t = MODULE
        parts["module"] = box(x, y, z - t, X, Y, z)
        parts["charger"] = rect(76.5, 8.5, 3.2, 3.2, z - 1.0, z)
    else:
        parts["mcu"] = rect(59.5, 8.5, 7.0, 7.0, z - 0.85, z)
    return parts


def leaf(s):
    """Angle bonded to the seam beam. Its ends keep the pins in."""
    x, y, z = 0.02, YI - 0.20, s.base - LEAF
    if s.printed:
        # Lay both pin retainers flat. One first layer and a foot on the beam.
        angle = box(0, -y, BEAM_TOP, 0.2, y, s.h - 0.05)
        angle += box(0, -y, BEAM_TOP, BEAM, y, BEAM_TOP + 0.6)
    else:
        angle = box(x, -y, z, x + LEAF, y, s.h - 0.05) + box(x, -y, z, 2.2, y, s.base)
    angle -= box(-1, FPC_Y - 3.6, 0, 3, FPC_Y + 3.1, 99)
    if s.printed:
        # The two one-layer faces flank the FPC slot and retain the pins.
        return union(
            [
                bed_bevel(p.rotate((0, -90, 0))).rotate((0, 90, 0))
                for p in angle.decompose()
            ]
        )
    return angle


def shoe(s):
    """Moulded guide under the board edge; the ribbon turns on its corner."""
    x, z, X, Z = SPINE_X + FPC_T / 2, FPC_Z + FPC_T / 2, 3.0, s.base
    t = np.radians(np.linspace(180, 270, 46))
    curve = np.column_stack((np.cos(t), np.sin(t))) * SHOE_R
    curve += [x + SHOE_R, z + SHOE_R]
    flat = C([np.vstack(([(x, Z)], curve, [(X, z), (X, Z)]))])
    guide = along_y(flat, FPC_Y - 2.9, FPC_Y + 2.9, 0)
    if s.printed:
        # The board side touches the bed. Leave the ribbon radius intact below.
        guide = bed_bevel(guide.rotate((180, 0, 0))).rotate((180, 0, 0))
    return guide


def carriers(s):
    """What holds the ribbon to the board, so both go in together."""
    a, b = ANCHOR
    size = FPC_W, a - b, FPC_Z + FPC_T / 2, s.base
    return {
        "anchor": rect(STEM_X, (a + b) / 2, *size),
        "post": cyl(POST_X, FPC_Y, 0.6, FPC_Z + 0.2, s.base),
    }


def fasteners(s, side):
    parts = {}
    for i, (x, y) in enumerate(SCREWS):
        parts[f"screw{i}"] = cyl(x, y, HEAD / 2, SEAT - HEIGHT, SEAT) + cyl(
            x, y, THREAD / 2, SEAT, SEAT + LENGTH
        )
        top = s.face - 0.10
        parts[f"nut{i}"] = (
            cyl(x, y, NUT / 2, CLAMP, s.base) + cyl(x, y, SPIGOT / 2, CLAMP, top)
        ) - cyl(x, y, THREAD / 2, 0, 9)
    for name, area in feet(s, side).items():
        parts[f"foot_{name}"] = strip(area, -FOOT, 0 if s.printed else RECESS, 0.05)
    x, X = OPEN_X
    z, Z = OPEN_Z
    for i, (a, b) in enumerate(OPEN_Y):
        parts[f"open{i}"] = box(x, a, z, X, b, Z)
        # Black film over the magnet, just below the seam face.
        parts[f"veil{i}"] = box(0.02, a, z, 0.08, b, Z)
    for i, y in enumerate(SHUT_Y):
        parts[f"shut{i}"] = cyl(SHUT_X, y, SHUT_D / 2, s.base, s.base + SHUT_L)
    return parts


def half(s, side, travel=0.0):
    """All bodies that move with one half, at the open position."""
    body, window = tray(s, side)
    parts = {"tray": body, "pcb": board(s, side), "leaf": leaf(s), "shoe": shoe(s)}
    parts |= {"ZIF": zif(s), **carriers(s), **fasteners(s, side)}
    if side == "R":
        parts |= electronics(s) | {"label": label(s)}
        if s.window:
            parts["window"] = window
    else:
        parts = {k: mirrored(v) for k, v in parts.items()}
    for i, ((x, y), pegs) in enumerate(zip(seats(side), key_pegs(side))):
        parts[f"key{i:02}"] = switch(s, travel, pegs).translate((x, y, 0))
    parts["diodes"] = diodes(s, side)
    return parts


def shafts(s):
    """Two plain pins. The leaf ends and the blind lugs keep them in."""
    # Leave room for the wider Arachne line at the blind end.
    clearance = 0.10 if s.printed else 0.02
    pin = axis(0, s.h, PIN / 2, YI, s.d - SKIN - clearance)
    return {"pin0": pin, "pin1": pin.mirror((0, 1, 0))}


def turn(part, s, opening):
    """Fold the left half up and over the axis."""
    return (
        part.translate((0, 0, -s.h))
        .rotate((0, 180 - opening, 0))
        .translate((0, 0, s.h))
    )


# Flexible circuit -----------------------------------------------------------


def arc(cx, cz, r, a, b, step=2.0):
    """Chords tangent to the circle, so a ribbon never cuts the shoe."""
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
    """Exact ribbon shape. It is pulled taut round one shoe in each half.

    Closing draws the ribbon out. Each half gives half of it: the stem moves
    towards the seam and the slit strands behind it bend in their own plane,
    so the slack never needs height.
    """

    s: Spec
    opening: float

    @property
    def wrap(self):
        return radians(180 - self.opening)

    @property
    def centre(self):
        """Right shoe, on the ribbon's neutral line."""
        return SPINE_X + R_WRAP, FPC_Z + R_WRAP

    def drawn(self, wrap):
        x, z = self.centre
        lever, lead = hypot(x, self.s.h - z), atan2(x, self.s.h - z)
        return 2 * lever * sin(wrap / 2 + lead) + R_WRAP * wrap - 2 * x

    @property
    def travel(self):
        """Stem movement of one half between open and closed."""
        return self.drawn(pi) / 2

    @property
    def offset(self):
        """Stem position from the middle of its travel, + away from the seam."""
        return self.travel / 2 - self.drawn(self.wrap) / 2

    @property
    def stem_end(self):
        return STEM_X + (STRAND_P * (STRANDS - 1) + STRAND_W) / 2 + self.offset

    def fold(self, path):
        """Left frame to the right frame, about the axis."""
        t, h = self.wrap, self.s.h
        x, z = path[:, 0], path[:, 1] - h
        return np.column_stack((x * cos(t) + z * sin(t), h - x * sin(t) + z * cos(t)))

    @cached_property
    def path(self):
        """From the right stem to the left stem, in the x-z plane."""
        x, z = self.centre
        if self.wrap:
            on = arc(x, z, R_WRAP, -90, -90 - np.degrees(self.wrap) / 2)
        else:
            on = np.array([(x, z - R_WRAP)])
        right = np.vstack(([(self.stem_end, FPC_Z)], on))
        left = self.fold(right * [-1, 1])
        return np.vstack((right, left[::-1]))

    @property
    def length(self):
        """Stem to stem along the neutral line."""
        return 2 * self.stem_end + self.drawn(self.wrap)

    def bow(self, y):
        """Sideways shift of a strand, a beam clamped at both ends."""
        root = FPC_Y - FPC_W / 2
        t = np.clip((root - y) / (root - ANCHOR[0]), 0, 1)
        return self.offset * (1 - 3 * t**2 + 2 * t**3)

    @property
    def strain(self):
        """Largest strain at the strand edge and at the copper edge."""
        span = FPC_Y - FPC_W / 2 - ANCHOR[0]
        edge = 3 * STRAND_W * abs(self.offset) / span**2
        return edge, edge * 0.45 / STRAND_W  # two 0.15 traces, 0.15 apart

    def flat(self):
        """Strands, anchor and tail of one half, in +x coordinates."""
        root, a, b = FPC_Y - FPC_W / 2, *ANCHOR
        y = np.linspace(root, a, 40)
        t, w = FPC_T / 2, STRAND_W / 2
        plan = [C.square((FPC_W, a - b + 0.1)).translate((STEM_X - FPC_W / 2, b - 0.1))]
        for i in range(STRANDS):
            x = STEM_X + STRAND_P * (i - (STRANDS - 1) / 2) + self.bow(y)
            for j in range(len(y) - 1):
                k = j + 1
                plan.append(
                    C.hull_points(
                        np.array(
                            [
                                (x[j] - w, y[j] + 0.01),
                                (x[j] + w, y[j] + 0.01),
                                (x[k] + w, y[k]),
                                (x[k] - w, y[k]),
                            ]
                        )
                    )
                )
        sheet = C.batch_boolean(plan, OpType.Add).extrude(FPC_T)
        up = self.s.base - ZIF_H / 2
        tail = np.vstack(
            ([(b, FPC_Z)], ess(b, FPC_Z, ZIF_Y, up, 2.0), [(ZIF_Y - 2.3, up)])
        )
        side = along_y(ribbon(tail, FPC_T), -STEM_X - FPC_W / 2, -STEM_X + FPC_W / 2, 0)
        return sheet.translate((0, 0, FPC_Z - t)) + side.rotate((0, 0, 90))

    def pull(self):
        """Sled and extension spring of one half, in +x coordinates."""
        top, end = FPC_Z + FPC_T / 2, self.stem_end
        sled = box(
            end - SLED,
            FPC_Y - 2.6,
            top,
            end,
            FPC_Y + 2.6,
            top + (0.20 if self.s.printed else 0.15),
        )
        if self.s.printed:
            sled = bed_bevel(sled)
        sled += box(
            end - 0.8,
            FPC_Y - 0.4,
            top + (BED_BEVEL if self.s.printed else 0),
            end,
            FPC_Y + 0.4,
            top + 1.2,
        )
        z, r = top + 0.2 + SPRING_D / 2, SPRING_D / 2
        coil = M.cylinder(POST_X - 0.6 - end, r, r, 24) - M.cylinder(
            99, r - 0.15, r - 0.15, 24
        )
        return sled, coil.rotate((0, 90, 0)).translate((end, FPC_Y, z))

    def parts(self):
        """The one-piece circuit, both sleds and both springs, folded."""
        s = self.s
        place = {"R": lambda p: p, "L": lambda p: turn(mirrored(p), s, self.opening)}
        band = along_y(
            ribbon(self.path, FPC_T), FPC_Y - FPC_W / 2, FPC_Y + FPC_W / 2, 0
        )
        sled, coil = self.pull()
        found = {}
        for side, put in place.items():
            band += put(self.flat())
            found |= {f"{side}_sled": put(sled), f"{side}_spring": put(coil)}
        return {"fpc": band, **found}


def ribbon(path, t):
    """Constant thickness band along a path, as a flat section."""
    keep = np.r_[True, np.hypot(*np.diff(path, axis=0).T) > 1e-6]
    path = path[keep]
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
    return C.batch_boolean(quads, OpType.Add)


# Assembly and checks --------------------------------------------------------


def assembly(s=Spec(), opening=180, travel=0.0, halves=None):
    right, left = halves or (half(s, "R", travel), half(s, "L", travel))
    parts = {f"R_{k}": v for k, v in (right | shafts(s)).items()}
    parts |= {f"L_{k}": turn(v, s, opening) for k, v in left.items()}
    return parts | Flex(s, opening).parts()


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


def thickness_with(room):
    """Closed thickness if the space under the board were `room` high."""
    return 2 * (FOOT + FLOOR + room + PCB + KEY + HALF_GAP)


# Grams per mm3. Switch and passives are estimates, the rest is volume.
DENSITY = {"6061": 2.70e-3, "PLA": 1.24e-3, "FR4": 1.85e-3}
SWITCH_G, CAP_G = 0.75, 0.42


def mass(s):
    metal = DENSITY["PLA" if s.printed else "6061"]
    total = 48 * (SWITCH_G + CAP_G)
    for side in "RL":
        for k, v in half(s, side).items():
            if k == "tray":
                total += v.volume() * metal
            elif k == "pcb":
                total += v.volume() * DENSITY["FR4"]
            elif k.startswith(("open", "shut")):
                total += v.volume() * 7.5e-3
            elif k.startswith(("screw", "nut", "leaf", "label", "post")):
                total += v.volume() * 8.0e-3
            elif k.startswith(("foot", "shoe", "anchor", "window")):
                total += v.volume() * 1.2e-3
            elif k == "cell":
                total += v.volume() * 2.0e-3
        total += 2.0  # connectors, MCU, springs and passives per half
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
    print(f"  mass about {mass(s):.0f} g, flex travel {Flex(s, 0).travel:.2f} mm")
    if s.printed:
        folder = OUT / "stl"
        folder.mkdir(parents=True, exist_ok=True)
        for side, parts in zip("RL", halves):
            mesh(parts["tray"]).export(folder / f"{side}_tray.stl")


if __name__ == "__main__":
    chosen = [Spec(*a.split("-")) for a in sys.argv[1:]]
    for spec in chosen or [Spec(), Spec("cnc", "W"), Spec("print", "U")]:
        generate(spec)
