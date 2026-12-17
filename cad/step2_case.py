"""Printable blanks and the corresponding finished assembly. All lengths in mm."""

import json
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from pathlib import Path

import step1_architecture as a
import step2_board as pcb
from nano import box, union

INPUT = Path(__file__).with_name("step2_fit.json")
J = a.PRODUCTION
END_WALL = 1.70
POST_DEPTH = 6.0


def closed_thickness(stack):
    """Outside of one foot to the opposite foot with the rims touching."""
    return 2 * (stack.h + a.FOOT)


class PrintStack(a.Stack):
    """Keep the closing rim and hinge on the same complete layer."""

    @property
    def h(self):
        return round(super().h, 1)

    @property
    def shoulder(self):
        return round(self.h - 1.70, 1)


@dataclass(frozen=True)
class Fit:
    cell: int
    pack_max: list[float]
    pin: float
    fixed_clearance: float
    running_clearance: float
    horizontal_loss: float
    pilot: float
    pilot_depth: float
    vertical_loss: float
    magnet_clearance: float
    cap_side: float
    cap_radius: float

    @property
    def nominal(self):
        return a.Stack(self.cell, max(0, self.pack_max[2] - self.cell))

    @property
    def stack(self):
        # Convert the input before addition. Never ceil a binary sum at a tie.
        height = Decimal(str(max(self.cell, self.pack_max[2])))
        offset = Decimal(str(a.FLOOR)) + Decimal("0.52")
        base = (height + offset).quantize(Decimal("0.1"), rounding=ROUND_CEILING)
        return PrintStack(self.cell, float(base - offset - self.cell))

    @property
    def holes(self):
        return self.pin + self.fixed_clearance, self.pin + self.running_clearance

    def __post_init__(self):
        l, w, t = self.pack_max
        f, r = self.holes
        if not (
            0 < l <= 55
            and 0 < w <= 41
            and 0 < t <= self.cell + 1
            and 1.45 <= self.pin <= 1.55
            and -0.05 <= self.fixed_clearance <= 0.1
            and 0.05 <= self.running_clearance <= 0.2
            and f <= r
            and 0 <= self.horizontal_loss <= 0.2
            and 0 <= self.vertical_loss <= 0.2
            and 0.9 <= self.pilot <= 1.1
            and 1.8 <= self.pilot_depth <= 2.1
            and 0.1 <= self.magnet_clearance <= 0.3
            and 15 <= self.cap_side <= 16.5
            and 0 < self.cap_radius <= 3
        ):
            raise ValueError("Outside fixture range")
        _ = self.stack


def read(path=INPUT):
    return Fit(**json.loads(path.read_text()))


def bosses(s):
    for x, y in a.PCB_SCREWS:
        yield x, y, s.base
    for x, y in a.CAP_SCREWS:
        yield x, y, s.shoulder


def drills(f, blank):
    """Undo the nominal cuts locally, then cut pilot or formed thread envelopes."""
    s = f.stack
    for x, y, z in bosses(s):
        yield (
            a.cyl(x, y, 0.65, z - 2.11, z),
            a.cyl(
                x,
                y,
                (f.pilot + f.vertical_loss) / 2 if blank else 0.6,
                z - f.pilot_depth,
                z + 0.1,
            ),
        )
    for i, (lo, hi) in enumerate(J.intervals):
        d = f.holes[int(i != 0)]
        d = d + f.horizontal_loss if blank else max(f.pin, d)
        yield (
            a.axis(0, s.h, 0.85, lo, hi),
            a.axis(0, s.h, d / 2, lo - 0.001, hi + 0.001),
        )


def pockets(f, blank):
    s = f.stack
    gap = f.magnet_clearance
    x = f.horizontal_loss if blank else 0
    z = f.vertical_loss if blank else 0
    for y in (-18, 18):

        def side(d, y=y):
            return a.cyl(-1.95, y, d / 2, 0, 1.15).rotate((0, 90, 0))

        yield "body", side(2.2), side(2 + gap + x)
    for y in (-36.15, 36.15):
        yield (
            "body",
            a.cyl(76, y, 1.1, s.h - 1.15, s.h),
            a.cyl(76, y, (2 + gap + z) / 2, s.h - 1.15, s.h),
        )
    yield (
        "endcap",
        a.cyl(a.HALL_X, 12, 1.6, s.h - 2.5, s.h),
        a.cyl(a.HALL_X, 12, (3 + gap + x) / 2, s.h - 2.5, s.h),
    )


def case(f, blank=True):
    s = f.stack
    p = a.housing(s)
    # Both sides of the joint land on the same layer. Lower the counterbore
    # with the ear so that 1.00 of plastic remains under the screw head.
    p["body"] -= box(a.JOIN, -40, s.shoulder, a.W, 40, s.h + 1)
    p["endcap"] -= box(a.EDGE, -34.1, a.FLOOR, a.W - END_WALL, 34.1, s.face + 0.2)
    # Local reliefs preserve the board stops and the original body.
    p["endcap"] -= box(106.2, -30.5, 0.8, 106.8, -18.5, s.base + 0.4)
    # Keep the full mouth above the floor. Only the shell passes through
    # the low channel when withdrawing the 2 mm cover along X.
    p["endcap"] -= box(a.EDGE, -7, max(a.FLOOR, s.base - 3), 109, 7, s.face + 0.2)
    if s.base - 3 < a.FLOOR:
        p["endcap"] -= box(a.JOIN, -4.85, s.base - 3, 109, 4.85, a.FLOOR)
    p["endcap"] -= box(106.2, 19, 0.8, 106.6, 29, s.base + 0.4)
    p["endcap"] -= box(106.2, 21.7, s.base - 2.0, 109, 26.3, s.face + 0.2)
    for i, (x, y) in enumerate(a.CAP_SCREWS):
        seat = s.shoulder + 1
        ear = box(a.JOIN, y - 2.05, s.shoulder, a.JOIN + 5.7, y + 2.05, seat)
        p["endcap"] += ear - a.cyl(x, y, 0.7, s.shoulder - 0.1, seat + 0.1)
        p["endcap"] -= a.cyl(x, y, 1.05, seat, s.h + 1)
        p[f"cap_screw{i}"] = a.screw(x, y, seat)
    body = a.h1(s, p["body"], J)
    plugs, tools = zip(*drills(f, blank))
    p["body"] = (body + union(plugs)) - union(tools)
    for k, old, new in pockets(f, blank):
        if old.bounding_box() != new.bounding_box():
            p[k] = (p[k] + old) - new
    return p


def pins(f):
    return a.paired(a.axis(0, f.stack.h, f.pin / 2, J.start, J.start + J.length))


def assembly(f, travel=0, *, board=None, printed=False):
    s = f.stack
    p = pcb.keys(s, f, travel)
    if printed:
        p["main"] = pcb.mock().translate((0, 0, s.base))
    else:
        if board is None:
            board = pcb.substrate().translate((0, 0, s.base))
        p["main"] = board + union(list(pcb.components().values())).translate(
            (0, 0, s.base)
        )
    p.update(
        {k: v for k, v in a.electronics(s).items() if k in ("liner", "insulation")}
    )
    l, w, t = f.pack_max
    p["pack"] = a.rect(*a.BAY[:2], l, w, 0.85, 0.85 + t)
    return p | case(f, False)


def upright(part):
    """Place the outside of the removable cover on the bed."""
    return part.rotate((0, 90, 0)).translate((0, 0, a.W))


def pin_strip(f):
    s = f.stack
    strip = box(0, 0, 0, 36, POST_DEPTH, 1) - a.cyl(0, 0, 1.5, -1, 2)
    for i in range(6):
        fixed = i < 3
        d = f.holes[int(not fixed)] + f.horizontal_loss + (i % 3 - 1) * 0.05
        x = 3 + 6 * i
        w = 1.1 if fixed else 1.52
        # Brace along the insertion axis. Leave the bore open at the rear,
        # maintain the original eye thickness and the free lower quadrant.
        strip += box(x, w, 0, x + a.R, POST_DEPTH, s.h - 1.1)
        strip += box(x + 1.1, w, 0, x + a.R, POST_DEPTH, s.h)
        strip += (a.axis(x, s.h, a.R, 0, w) + box(x, 0, 0, x + a.R, w, s.h)) - a.axis(
            x, s.h, d / 2, -1, w + 1
        )
    return strip


def screw_strip(f):
    z = f.stack.base
    plate = box(0, 0, 0, 24, 16, 0.8) - a.cyl(0, 0, 1.5, -1, 1)
    for i in range(3):
        for j in range(2):
            x, y = 4 + 8 * i, 4 + 8 * j
            d = f.pilot + f.vertical_loss + (i - 1) * 0.05
            depth = (1.8, f.pilot_depth)[j]
            plate += a.cyl(x, y, 1.55, 0.7, z) - a.cyl(x, y, d / 2, z - depth, z + 0.1)
    return plate


def magnet_strip(f, trigger=False):
    h = 5.5 if trigger else 5
    plate = box(0, 0, 0, 24, 8, h) - a.cyl(0, 0, 1.5, -1, 6)
    for i in range(3):
        x = 4 + 8 * i
        d = (3 if trigger else 2) + f.magnet_clearance + (i - 1) * 0.10
        # Horizontal mouths on the front edge. Vertical mouths on the top.
        plate -= a.axis(
            x,
            2.5 if trigger else 1.95,
            (d + f.horizontal_loss) / 2,
            -1,
            2.50 if trigger else 1.15,
        )
        if not trigger:
            plate -= a.cyl(x, 5, (d + f.vertical_loss) / 2, 3.85, 6)
    # One dot for N, two for S (reference sockets on the trigger block).
    if trigger:
        for x, y in [(4, 3.5), (20, 3.5), (20, 5.25)]:
            plate -= a.cyl(x, y, 0.65, h - 0.6, h + 0.1)
    return plate


def plug(s, thickness):
    # Shell gauge + symmetric cable jacket. Put the back of the jacket down.
    nose = a.rect(a.W - 3.3, 0, 6.6, 8.94, s.usb_axis - 1.58, s.usb_axis + 1.58)
    jacket = a.cable(s, thickness) ^ box(a.W, -7, -2, a.W + 6, 7, 10)
    return (nose + jacket).rotate((0, 90, 0))


def coupons(f, b, c, d):
    s = f.stack
    # Keep the full seam and both screw shoulders for the USB trial.
    shoe = b ^ box(88, -39, -1, 102, 39, 14)
    shoe += box(88, -10, 0.7, 94, 10, s.base)
    # Support the cut-out board at the nominal height.
    usb = d ^ box(88, -10, -1, 109, 10, 2)
    corner = d ^ box(1, 1, -1, 33, 33, 2)
    keybase = box(1, 1, 0, 33, 33, 0.8) + a.cyl(17, 17, 1.55, 0.7, s.base)
    keybase += a.paired(box(1, 14, 0.7, 33, 16, s.base)).translate((0, 17, 0))
    keybase -= a.cyl(
        17, 17, (f.pilot + f.vertical_loss) / 2, s.base - f.pilot_depth, s.base + 0.1
    )
    return {
        "bay": (b ^ box(18, -23, -1, 77.5, 23, s.base + 0.1), 12, 13),
        "fork": (b ^ box(-2, 28, -1, 24, 39, 14), 14, 69),
        "eye": (b ^ box(-2, -39, -1, 24, -28, 14), 47, 69),
        "pins": (pin_strip(f), 12, 91),
        "threads": (screw_strip(f), 55, 91),
        "small": (magnet_strip(f), 85, 91),
        "large": (magnet_strip(f, True), 85, 108),
        "keys": (corner, 12, 119),
        "base": (keybase, 53, 119),
        "rail": (shoe, 120, 40),
        "port": (usb, 85, 52),
        "cover": (upright(c), 147, 40),
        "slim": (plug(s, 5), 120, 130),
        "thick": (plug(s, 6.5), 145, 130),
        "washer": (a.cyl(0, 0, 3, 0, 1) - a.cyl(0, 0, 0.7, -1, 2), 93, 129),
    }


def layouts(f):
    p = case(f)
    b, c, d = p["body"], p["endcap"], pcb.substrate(f.vertical_loss)
    mock = pcb.mock(f.vertical_loss).rotate((180, 0, 0))
    boards = {side + "Mock": (mock, 24, y) for side, y in [("R", 16), ("L", 96)]}
    return {
        "fit": coupons(f, b, c, d),
        "dummy": boards,
        "case": {
            side + key: (part, x, y)
            for side, y in [("R", 10), ("L", 93)]
            for key, part, x in [("Body", b, 20), ("Cover", upright(c), 137)]
        },
        "update": boards
        | {side + "Cover": (upright(c), 144, y) for side, y in [("R", 10), ("L", 93)]},
    }


def on_bed(part, x, y):
    u, v, w = part.bounding_box()[:3]
    return part.translate((x - u, y - v, -w))
