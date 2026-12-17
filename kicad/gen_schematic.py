# SPDX-License-Identifier: MIT
"""Generate the nano KiCad 10 schematic, symbol library and project tables.

Pin assignment comes from pcb/pinmap.toml and part data from pcb/parts.toml.
Coordinates are in grid units of 1.27 mm. UUIDs are derived from names, so a
regenerated schematic keeps its links to the board file.

    python kicad/gen_schematic.py
"""

import itertools
import json
import tomllib
import uuid
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "kicad" / "nano"
LIB = ROOT / "kicad" / "lib"
G = 1.27
NS = uuid.UUID("6e616e6f-7374-4570-8232-6b6963616431")
PROJECT = "nano"
DATE = "2026-12-17"
REV = "A1 R3"
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
STD_LIBS = [
    "Button_Switch_SMD",
    "Capacitor_SMD",
    "Crystal",
    "Diode_SMD",
    "Fuse",
    "Jumper",
    "LED_SMD",
    "Package_TO_SOT_SMD",
    "RF_Module",
    "Resistor_SMD",
    "TestPoint",
]


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


def mm(v):
    s = f"{v * G:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


FONT = "(effects (font (size 1.27 1.27)))"


def font(justify=None, size=1.27, bold=False):
    b = " (bold yes)" if bold else ""
    j = f" (justify {justify})" if justify else ""
    return f"(effects (font (size {size} {size}){b}){j})"


# ---------------------------------------------------------------- symbols


@dataclass
class Pin:
    number: str
    name: str
    etype: str
    x: float
    y: float
    angle: int
    length: float = 2


@dataclass
class Sym:
    name: str
    prefix: str
    pins: list
    graphics: list = field(default_factory=list)
    ref_at: tuple = (0, 3)
    val_at: tuple = (0, -3)
    hide_names: bool = False
    hide_numbers: bool = False
    power: bool = False
    desc: str = ""
    name_offset: float = 0.4


def rect(x1, y1, x2, y2, fill="background"):
    return (
        f"(rectangle (start {mm(x1)} {mm(y1)}) (end {mm(x2)} {mm(y2)}) "
        f"(stroke (width 0.254) (type default)) (fill (type {fill})))"
    )


def poly(*pts, fill="none", width=0.254):
    p = " ".join(f"(xy {mm(x)} {mm(y)})" for x, y in pts)
    return (
        f"(polyline (pts {p}) (stroke (width {width}) (type default)) "
        f"(fill (type {fill})))"
    )


def circle(x, y, r, fill="none"):
    return (
        f"(circle (center {mm(x)} {mm(y)}) (radius {mm(r)}) "
        f"(stroke (width 0.254) (type default)) (fill (type {fill})))"
    )


def ic(name, prefix, w, left=(), right=(), top=(), bottom=(), h=None, desc=""):
    """Box symbol. Each side lists (number, name, type, offset)."""
    hw = w / 2
    ys = [p[3] for p in (*left, *right)] or [0]
    hh = h / 2 if h else max(abs(min(ys)), abs(max(ys))) + 2
    pins = [Pin(n, nm, t, -hw - 2, y, 0) for n, nm, t, y in left]
    pins += [Pin(n, nm, t, hw + 2, y, 180) for n, nm, t, y in right]
    pins += [Pin(n, nm, t, x, hh + 2, 270) for n, nm, t, x in top]
    pins += [Pin(n, nm, t, x, -hh - 2, 90) for n, nm, t, x in bottom]
    vx = max((x for *_, x in bottom), default=-hw - 1.5) + 1.5
    return Sym(
        name,
        prefix,
        pins,
        [rect(-hw, -hh, hw, hh)],
        ref_at=(-hw, hh + 1),
        val_at=(vx, -hh - 1),
        desc=desc,
    )


def two(name, prefix, graphics, horizontal, desc, names=("1", "2"), etype="passive"):
    """Two-terminal part with pins 3 grid units from the centre.

    Diodes pass names=("A", "K"). Their cathode is pad 1, as in KiCad's
    diode and LED footprints, so the left pin (anode) is number 2.
    """
    if horizontal:
        first, second = ("2", "1") if names == ("A", "K") else ("1", "2")
        pins = [
            Pin(first, names[0], etype, -3, 0, 0, 1),
            Pin(second, names[1], etype, 3, 0, 180, 1),
        ]
        return Sym(
            name, prefix, pins, graphics, (0, 2.2), (0, -2.2), True, True, desc=desc
        )
    pins = [
        Pin("1", names[0], etype, 0, 3, 270, 1),
        Pin("2", names[1], etype, 0, -3, 90, 1),
    ]
    g = [turn(s) for s in graphics]
    return Sym(name, prefix, pins, g, (1.6, 1), (1.6, -1), True, True, desc=desc)


def turn(shape):
    """Rotate a horizontal drawing primitive by 90 degrees (x, y) -> (-y, x)."""
    kind, args = shape
    if kind == "rect":
        x1, y1, x2, y2 = args
        return ("rect", (-y1, x1, -y2, x2))
    if kind == "poly":
        return ("poly", tuple((-y, x) for x, y in args))
    return ("circle", (-args[1], args[0], args[2]))


def draw(shape):
    kind, args = shape
    if kind == "rect":
        return rect(*args, fill="none")
    if kind == "poly":
        return poly(*args)
    return circle(*args)


R_G = [("rect", (-2, -0.8, 2, 0.8))]
C_G = [
    ("poly", ((-2, 0), (-0.4, 0))),
    ("poly", ((0.4, 0), (2, 0))),
    ("poly", ((-0.4, -1.4), (-0.4, 1.4))),
    ("poly", ((0.4, -1.4), (0.4, 1.4))),
]
D_G = [
    ("poly", ((-2, 0), (-0.9, 0))),
    ("poly", ((0.9, 0), (2, 0))),
    ("poly", ((-0.9, 1), (-0.9, -1), (0.9, 0), (-0.9, 1))),
    ("poly", ((0.9, 1), (0.9, -1))),
]
LED_G = [*D_G, ("poly", ((0.2, 1.4), (1, 2.2))), ("poly", ((-0.6, 1.4), (0.2, 2.2)))]
F_G = [("rect", (-2, -0.8, 2, 0.8)), ("poly", ((-2, 0), (2, 0)))]
JPO_G = [
    ("poly", ((-2, 0), (-1, 0))),
    ("poly", ((1, 0), (2, 0))),
    ("poly", ((-1, -1), (-1, 1), (-0.2, 1), (-0.2, -1), (-1, -1))),
    ("poly", ((0.2, -1), (0.2, 1), (1, 1), (1, -1), (0.2, -1))),
]
JPB_G = [*JPO_G, ("poly", ((-0.2, 0), (0.2, 0)))]
X_G = [
    ("poly", ((-2, 0), (-1, 0))),
    ("poly", ((1, 0), (2, 0))),
    ("poly", ((-1, -1.2), (-1, 1.2))),
    ("poly", ((1, -1.2), (1, 1.2))),
    ("rect", (-0.5, -1.4, 0.5, 1.4)),
]
PB_G = [
    ("poly", ((-2, 0), (-1.2, 0))),
    ("poly", ((1.2, 0), (2, 0))),
    ("poly", ((-1.2, 1), (1.2, 1))),
    ("poly", ((0, 1), (0, 1.8))),
    ("circle", (-1.2, 0, 0.3)),
    ("circle", (1.2, 0, 0.3)),
]


def two_h(name, prefix, g, desc, **kw):
    return two(name, prefix, [draw(s) for s in g], True, desc, **kw)


def two_v(name, prefix, g, desc, **kw):
    s = two(name, prefix, g, False, desc, **kw)
    s.graphics = [draw(x) for x in s.graphics]
    return s


def power_sym(name, up=True):
    if name == "PWR_FLAG":
        g = [poly((0, 0), (0, 1), (-0.8, 1.5), (0, 2), (0.8, 1.5), (0, 1))]
        pins = [Pin("1", "pwr", "power_out", 0, 0, 90, 0)]
        return Sym(name, "#FLG", pins, g, (0, 1.5), (0, 3), True, True, True)
    if up:
        g = [poly((0, 0), (0, 1.2)), poly((-1, 1.2), (1, 1.2))]
        val = (0, 2.2)
    else:
        g = [poly((0, 0), (0, -1), (1, -1), (0, -2), (-1, -1), (0, -1))]
        val = (0, -3)
    pins = [Pin("1", name, "power_in", 0, 0, 90 if up else 270, 0)]
    return Sym(name, "#PWR", pins, g, (0, -5), val, True, True, True)


def module_symbol():
    pads = {int(k): v for k, v in PINMAP["pads"].items()}
    ain = PINMAP["ain"]
    by_name = {}
    for num, nm in pads.items():
        by_name.setdefault(nm, []).append(num)
    special = [
        ("VDD", "power_in"),
        ("VDDH", "power_in"),
        ("DCCH", "passive"),
        ("VBUS", "power_in"),
        ("D+", "bidirectional"),
        ("D-", "bidirectional"),
        ("SWDIO", "bidirectional"),
        ("SWDCLK", "input"),
        ("P0.18", "bidirectional"),
        ("P0.00", "passive"),
        ("P0.01", "passive"),
        ("P0.09", "bidirectional"),
        ("P0.10", "bidirectional"),
    ]
    alias = {
        "P0.18": "P0.18/RESET",
        "P0.00": "P0.00/XL1",
        "P0.01": "P0.01/XL2",
        "P0.09": "P0.09/NFC1",
        "P0.10": "P0.10/NFC2",
    }
    left = [(by_name[nm][0], alias.get(nm, nm), t) for nm, t in special]
    p1 = sorted(nm for nm in by_name if nm.startswith("P1."))
    left += [(by_name[nm][0], nm, "bidirectional") for nm in p1]
    left += [(num, "GND", "power_in") for num in sorted(by_name["GND"])]
    used = {x[1].split("/")[0] for x in left}
    p0 = sorted(nm for nm in by_name if nm.startswith("P0.") and nm not in used)
    right = [
        (by_name[nm][0], f"{nm}/AIN{ain[nm]}" if nm in ain else nm, "bidirectional")
        for nm in p0
    ]
    assert len(left) + len(right) == 61 == len(pads)
    lt, rt = len(left) - 1, len(right) - 1
    return ic(
        "MDBT50Q-1MV2",
        "U",
        36,
        [(str(n), nm, t, lt - 2 * i) for i, (n, nm, t) in enumerate(left)],
        [(str(n), nm, t, rt - 2 * i) for i, (n, nm, t) in enumerate(right)],
        desc="Raytac MDBT50Q-1MV2 nRF52840 module, 61 pads",
    )


def library():
    P, PI, PO = "passive", "power_in", "power_out"
    syms = [
        power_sym("GND", up=False),
        *[power_sym(n) for n in ("VBUS", "VBUS_NRF", "VBAT", "VDD")],
        power_sym("PWR_FLAG"),
        two_h("R_H", "R", R_G, "Resistor, horizontal"),
        two_v("R", "R", R_G, "Resistor"),
        two_v("C", "C", C_G, "Capacitor"),
        two_h("D_H", "D", D_G, "Diode, horizontal", names=("A", "K")),
        two_h("LED_H", "D", LED_G, "LED, horizontal", names=("A", "K")),
        two_h("Fuse_H", "F", F_G, "Fuse, horizontal"),
        two_h("JP_Bridged_H", "JP", JPB_G, "Solder jumper, bridged"),
        two_h("JP_Open_H", "JP", JPO_G, "Solder jumper, open"),
        two_h("Crystal_H", "Y", X_G, "Crystal, 2 terminals"),
        two_h("SW_Push_H", "SW", PB_G, "Push switch"),
        Sym(
            "TP",
            "TP",
            [Pin("1", "1", P, 0, 0, 90, 1)],
            [circle(0, 1.6, 0.6)],
            (0, 3.4),
            (0, 4.8),
            True,
            True,
            desc="Test pad",
        ),
        Sym(
            "MountingHole",
            "H",
            [],
            [circle(0, 0, 1.2), circle(0, 0, 0.5)],
            (0, 2.4),
            (0, -2.4),
            desc="Mounting hole, no connection",
        ),
        Sym(
            "SW_Key",
            "SW",
            [
                Pin("1", "1", P, -5, 0, 0, 2),
                Pin("2", "2", P, 5, 0, 180, 2),
                Pin("3", "FRAME", P, 0, -4, 90, 2),
            ],
            [
                rect(-3, -2, 3, 2, fill="none"),
                poly((-3, 0), (-1.4, 0)),
                poly((1.4, 0), (3, 0)),
                poly((-1.4, 0), (1.2, 1.2)),
            ],
            (0, 3),
            (0, 4.4),
            True,
            False,
            desc="Kailh PG1316S key switch, pad 3 is the metal frame",
        ),
        ic(
            "SW_SPDT",
            "SW",
            10,
            [("1", "1", P, 2), ("3", "3", P, -2)],
            [("2", "COM", P, 0)],
            bottom=[("SH", "SH", P, 3)],
            desc="SPDT slide switch with shell tabs",
        ),
        ic(
            "Q_PMOS_GSD",
            "Q",
            6,
            [("3", "D", P, 0)],
            [("2", "S", P, 0)],
            bottom=[("1", "G", "input", 0)],
            h=4,
            desc="P-channel MOSFET, SOT-23 pins 1 G, 2 S, 3 D",
        ),
        ic(
            "Q_NMOS_GSD",
            "Q",
            6,
            [("2", "S", P, 0)],
            [("3", "D", P, 0)],
            bottom=[("1", "G", "input", 0)],
            h=4,
            desc="N-channel MOSFET, SOT-23 pins 1 G, 2 S, 3 D",
        ),
        ic(
            "BQ21040",
            "U",
            14,
            [("6", "VIN", PI, 2), ("1", "TS", P, 0), ("4", "ISET", P, -2)],
            [("2", "OUT", PO, 2), ("3", "CHG", "open_collector", -2)],
            bottom=[("5", "GND", PI, 0)],
            desc="TI BQ21040 single-cell Li-ion charger, SOT-23-6",
        ),
        ic(
            "SiP32431",
            "U",
            14,
            [("4", "IN", PI, 2), ("3", "ON/OFF", "input", -2)],
            [("1", "OUT", PO, 2), ("6", "N/C", "no_connect", -2)],
            bottom=[("2", "GND", PI, -2), ("5", "GND", PI, 2)],
            desc="Vishay SiP32431 load switch, SC-70-6",
        ),
        ic(
            "XC6206",
            "U",
            12,
            [("3", "VIN", PI, 0)],
            [("2", "VOUT", PO, 0)],
            bottom=[("1", "VSS", PI, 0)],
            h=4,
            desc="Torex XC6206 LDO, SOT-23 pins 1 VSS, 2 VOUT, 3 VIN",
        ),
        ic(
            "DRV5032",
            "U",
            12,
            [("1", "VCC", PI, 0)],
            [("2", "OUT", "output", 0)],
            bottom=[("3", "GND", PI, 0)],
            h=4,
            desc="TI DRV5032 Hall switch, SOT-23 pins 1 VCC, 2 OUT, 3 GND",
        ),
        ic(
            "USBLC6-2SC6",
            "U",
            10,
            [("1", "IO1", P, 1), ("3", "IO2", P, -1)],
            [("6", "IO1", P, 1), ("4", "IO2", P, -1)],
            top=[("5", "VBUS", P, 0)],
            bottom=[("2", "GND", PI, 0)],
            desc="ST USBLC6-2SC6 ESD protection, SOT-23-6",
        ),
        ic(
            "USB_C_16P",
            "J",
            16,
            right=[
                (num, nm, P, 16 - 2 * i)
                for i, (num, nm) in enumerate(
                    [
                        ("A4", "VBUS"),
                        ("A9", "VBUS"),
                        ("B4", "VBUS"),
                        ("B9", "VBUS"),
                        ("A5", "CC1"),
                        ("B5", "CC2"),
                        ("A6", "D+"),
                        ("B6", "D+"),
                        ("A7", "D-"),
                        ("B7", "D-"),
                        ("A8", "SBU1"),
                        ("B8", "SBU2"),
                        ("A1", "GND"),
                        ("A12", "GND"),
                        ("B1", "GND"),
                        ("B12", "GND"),
                        ("SH", "SHELL"),
                    ]
                )
            ],
            desc="USB Type-C receptacle, 16 contacts, USB 2.0",
        ),
        ic(
            "BAT_PADS",
            "J",
            10,
            right=[
                ("1", "BAT+", P, 2),
                ("3", "TS", P, 0),
                ("2", "BAT-", P, -2),
                ("4", "NTC-", P, -4),
            ],
            desc="Battery and thermistor lead pads",
        ),
        ic(
            "SWD_PADS",
            "J",
            12,
            right=[
                ("3", "VDD", P, 4),
                ("1", "SWDIO", P, 2),
                ("2", "SWDCLK", P, 0),
                ("5", "RESET", P, -2),
                ("4", "GND", P, -4),
            ],
            desc="SWD probe pads",
        ),
        module_symbol(),
    ]
    return {s.name: s for s in syms}


def prop(name, value, x, y, hide=False, justify=None, ang=0):
    h = " (hide yes)" if hide else ""
    return (
        f"(property {q(name)} {q(value)} (at {mm(x)} {mm(y)} {ang}){h} "
        f"(show_name no) (do_not_autoplace no) {font(justify)})"
    )


def sym_sexpr(s, lib_id):
    """Symbol definition for the library file or for lib_symbols."""
    base = s.name
    out = [f"(symbol {q(lib_id)}"]
    if s.power:
        out.append("(power global)")
    if s.hide_numbers:
        out.append("(pin_numbers (hide yes))")
    hn = " (hide yes)" if s.hide_names else ""
    out.append(f"(pin_names (offset {s.name_offset}){hn})")
    out.append(
        "(exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) "
        "(duplicate_pin_numbers_are_jumpers no)"
    )
    j = "left" if s.prefix in ("U", "J", "Q") or s.name in ("R", "C") else None
    out.append(prop("Reference", s.prefix, *s.ref_at, hide=s.power, justify=j))
    out.append(prop("Value", s.name, *s.val_at, justify=j))
    out.append(prop("Footprint", "", 0, 0, hide=True))
    out.append(prop("Datasheet", "", 0, 0, hide=True))
    out.append(prop("Description", s.desc or s.name, 0, 0, hide=True))
    out.append(f"(symbol {q(base + '_0_1')}")
    out.extend(s.graphics)
    out.append(")")
    out.append(f"(symbol {q(base + '_1_1')}")
    for p in s.pins:
        out.append(
            f"(pin {p.etype} line (at {mm(p.x)} {mm(p.y)} {p.angle}) "
            f"(length {mm(p.length)}) (name {q(p.name)} {FONT}) "
            f"(number {q(p.number)} {FONT}))"
        )
    out.append(")")
    out.append("(embedded_fonts no)")
    out.append(")")
    return "\n".join(out)


# ----------------------------------------------------------------- sheets

LIBRARY = library()
ROOT_UUID = uid("root")


class Sheet:
    def __init__(self, key, file, title, page, paper="A3"):
        self.key, self.file, self.title, self.page, self.paper = (
            key,
            file,
            title,
            page,
            paper,
        )
        self.items, self.segs, self.pinpos, self.used = [], [], [], set()
        self.npwr = 0
        self.parts = []
        self.sheet_uuid = uid("sheet", key)
        self.path = (
            "/" + ROOT_UUID if key == "root" else f"/{ROOT_UUID}/{self.sheet_uuid}"
        )

    def _inst(self, sym, ref, x, y, value, fields, dnp=False, hide_value=False):
        s = LIBRARY[sym]
        self.used.add(sym)
        u = uid(self.key, "sym", ref)
        left = sym_justify(s)
        out = [
            (
                f"(symbol (lib_id {q('nano:' + sym)}) (at {mm(x)} {mm(y)} 0) (unit 1) "
                f"(body_style 1) (exclude_from_sim no) (in_bom yes) (on_board yes) "
                f"(in_pos_files yes) (dnp {'yes' if dnp else 'no'}) (uuid {q(u)})"
            ),
            prop("Reference", ref, x + s.ref_at[0], y - s.ref_at[1], s.power, left),
            prop("Value", value, x + s.val_at[0], y - s.val_at[1], hide_value, left),
        ]
        for k in ("Footprint", "Datasheet", "Description"):
            out.append(prop(k, fields.get(k, ""), x, y, hide=True))
        for k, v in fields.items():
            if k not in ("Footprint", "Datasheet", "Description"):
                at = fields.get("_at", {}).get(k)
                if k == "_at":
                    continue
                if at:
                    out.append(prop(k, v, x + at[0], y - at[1]))
                else:
                    out.append(prop(k, v, x, y, hide=True))
        for p in s.pins:
            out.append(
                f"(pin {q(p.number)} (uuid {q(uid(self.key, 'pin', ref, p.number))}))"
            )
            self.pinpos.append((x + p.x, y - p.y))
        out.append(
            f"(instances (project {q(PROJECT)} (path {q(self.path)} "
            f"(reference {q(ref)}) (unit 1))))"
        )
        out.append(")")
        self.items.append("\n".join(out))
        return {p.number: (x + p.x, y - p.y) for p in s.pins}

    def place(self, sym, ref, x, y, part, extra=None, value=None, hide_value=False):
        d = PARTS[part]
        fields = {
            "Footprint": d["footprint"],
            "Datasheet": d["datasheet"],
            "Description": d["description"],
            "MPN": d["mpn"],
            "Manufacturer": d["manufacturer"],
            "LCSC": d["lcsc"],
            "Assembly": d["assembly"],
            "Part": part,
        }
        fields.update(extra or {})
        self.parts.append((ref, part))
        dnp = d["assembly"] == "DNP"
        return self._inst(sym, ref, x, y, value or d["value"], fields, dnp, hide_value)

    def power(self, x, y, name):
        self.npwr += 1
        ref = f"#PWR{self.page}{self.npwr:03d}"
        self._inst(name, ref, x, y, name, {"Description": f"Power symbol {name}"})

    def flag(self, x, y):
        self.npwr += 1
        ref = f"#FLG{self.page}{self.npwr:03d}"
        self._inst(
            "PWR_FLAG", ref, x, y, "PWR_FLAG", {"Description": "ERC power source"}
        )

    def wire(self, *pts):
        for a, b in itertools.pairwise(pts):
            assert a != b and (a[0] == b[0] or a[1] == b[1]), (a, b)
            self.segs.append((a, b))

    def rail(self, *pts):
        """Collinear points, joined end to end so every tap is a wire end."""
        pts = sorted(set(pts))
        self.wire(*pts)

    def gnd(self, x, y):
        self.power(x, y, "GND")

    def shunt(self, sym, ref, x, y, part, **kw):
        """Vertical two-terminal part from (x, y) down to ground."""
        p = self.place(sym, ref, x, y + 3, part, **kw)
        self.gnd(x, y + 6)
        return p

    def label(self, x, y, name, ang=0):
        j = {
            0: "left bottom",
            180: "right bottom",
            90: "left bottom",
            270: "right bottom",
        }[ang]
        self.items.append(
            f"(label {q(name)} (at {mm(x)} {mm(y)} {ang}) {font(j)} "
            f"(uuid {q(uid(self.key, 'label', name, x, y))}))"
        )

    def glabel(self, x, y, name, ang=0, shape="bidirectional"):
        j = "left" if ang in (0, 90) else "right"
        self.items.append(
            f"(global_label {q(name)} (shape {shape}) (at {mm(x)} {mm(y)} {ang}) "
            f"(fields_autoplaced yes) {font(j)} "
            f"(uuid {q(uid(self.key, 'glabel', name, x, y))}) "
            f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at {mm(x)} {mm(y)} 0) '
            f"(hide yes) (show_name no) (do_not_autoplace no) {font(j)}))"
        )

    def nc(self, x, y):
        self.items.append(
            f"(no_connect (at {mm(x)} {mm(y)}) (uuid {q(uid(self.key, 'nc', x, y))}))"
        )

    def text(self, x, y, s, size=1.27, bold=False):
        self.items.append(
            f"(text {q(s)} (exclude_from_sim no) (at {mm(x)} {mm(y)} 0) "
            f"{font('left bottom', size=size, bold=bold)} "
            f"(uuid {q(uid(self.key, 'text', x, y, s))}))"
        )

    def note(self, x, y, lines, title=None):
        if title:
            self.text(x, y, title, bold=True)
            y += 3
        for i, line in enumerate(lines):
            self.text(x, y + 2 * i, line)

    def child(self, sheet, x, y, w, h):
        u = sheet.sheet_uuid
        self.items.append(
            f"(sheet (at {mm(x)} {mm(y)}) (size {mm(w)} {mm(h)}) (exclude_from_sim no) "
            f"(in_bom yes) (on_board yes) (dnp no) (fields_autoplaced yes) "
            f"(stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0)) (uuid {q(u)}) "
            f'(property "Sheetname" {q(sheet.key)} (at {mm(x)} {mm(y - 0.6)} 0) '
            f"(show_name no) (do_not_autoplace no) {font('left bottom')}) "
            f'(property "Sheetfile" {q(sheet.file)} (at {mm(x)} {mm(y + h + 0.6)} 0) '
            f"(show_name no) (do_not_autoplace no) {font('left top')}) "
            f"(instances (project {q(PROJECT)} (path {q('/' + ROOT_UUID)} "
            f"(page {q(sheet.page)})))))"
        )

    def check(self):
        ends = Counter(p for seg in self.segs for p in seg)
        pins = set(self.pinpos)

        def inside(p, seg):
            (x1, y1), (x2, y2) = seg
            if p in seg:
                return False
            if x1 == x2 == p[0]:
                return min(y1, y2) < p[1] < max(y1, y2)
            return y1 == y2 == p[1] and min(x1, x2) < p[0] < max(x1, x2)

        for seg in self.segs:
            for p in (*ends, *pins):
                assert not inside(p, seg), (self.key, "tap inside a wire", p, seg)
        for p in ends:
            if ends[p] + (p in pins) >= 3:
                self.items.append(
                    f"(junction (at {mm(p[0])} {mm(p[1])}) (diameter 0.9144) (color 0 0 0 0) "
                    f"(uuid {q(uid(self.key, 'junction', *p))}))"
                )

    def render(self, comment):
        self.check()
        wires = [
            f"(wire (pts (xy {mm(a[0])} {mm(a[1])}) (xy {mm(b[0])} {mm(b[1])})) "
            f"(stroke (width 0) (type default)) (uuid {q(uid(self.key, 'wire', a, b))}))"
            for a, b in self.segs
        ]
        libs = "\n".join(sym_sexpr(LIBRARY[n], "nano:" + n) for n in sorted(self.used))
        tail = '(sheet_instances (path "/" (page "1")))' if self.key == "root" else ""
        return "\n".join(
            [
                (
                    '(kicad_sch (version 20260306) (generator "eeschema") '
                    f'(generator_version "10.0") (uuid {q(uid("file", self.key))}) '
                    f"(paper {q(self.paper)})"
                ),
                (
                    f"(title_block (title {q('nano 左右共通基板　' + self.title)}) "
                    f"(date {q(DATE)}) (rev {q(REV)}) "
                    f'(company "nano (e-sp9/nano-keyboard)") (comment 1 {q(comment)}) '
                    '(comment 2 "KiCad 10.0.8 / kicad/gen_schematic.py で生成"))'
                ),
                f"(lib_symbols\n{libs}\n)",
                *self.items,
                *wires,
                tail,
                "(embedded_fonts no)",
                ")",
            ]
        )


def sym_justify(s):
    if s.prefix in ("U", "J", "Q") or s.name in ("R", "C"):
        return "left"
    return None


# ------------------------------------------------------------- the design


def power_sheet():
    s = Sheet("power", "power.kicad_sch", "USB・充電・電源", "2")
    t = s.text
    t(12, 14, "USB・充電・電源の遮断・3.3 V", 2.54, True)

    # USB-C input and ESD protection
    t(12, 36, "USB-C 入力（Sink。CC1 と CC2 に各 5.1 kΩ）", bold=True)
    j1 = s.place("USB_C_16P", "J1", 30, 62, "J1")
    vb = [j1[k] for k in ("A4", "A9", "B4", "B9")]
    for p in vb:
        s.wire(p, (44, p[1]))
    s.rail(*[(44, p[1]) for p in vb])
    s.rail((44, 46), (52, 46), (60, 46), (68, 46), (76, 46))
    s.flag(52, 46)
    s.shunt("C", "C1", 60, 46, "C_2U2")
    s.place("TP", "TP1", 68, 46, "TP", {"Signal": "VBUS"})
    s.power(76, 46, "VBUS")
    s.place("TP", "TP7", 84, 50, "TP", {"Signal": "GND（TP1 の隣）"})
    s.wire((84, 50), (84, 52))
    s.gnd(84, 52)
    s.wire(j1["A5"], (46, 54), (70, 54))
    s.label(46, 54, "CC1")
    s.shunt("R", "R1", 70, 54, "R_5K1")
    s.wire(j1["B5"], (54, 56), (64, 56))
    s.label(54, 56, "CC2")
    s.shunt("R", "R2", 64, 56, "R_5K1")
    for a, b, name in (("A6", "B6", "USB_DP_CONN"), ("A7", "B7", "USB_DM_CONN")):
        ya, yb = j1[a][1], j1[b][1]
        s.wire(j1[a], (44, ya), (46, ya))
        s.wire(j1[b], (44, yb), (44, ya))
        s.label(46, ya, name)
    s.nc(*j1["A8"])
    s.nc(*j1["B8"])
    gp = [j1[k] for k in ("A1", "A12", "B1", "B12", "SH")]
    for p in gp:
        s.wire(p, (44, p[1]))
    s.rail(*[(44, p[1]) for p in gp], (44, 80))
    s.gnd(44, 80)
    s.wire((44, 80), (50, 80))
    s.flag(50, 80)

    u6 = s.place("USBLC6-2SC6", "U6", 96, 92, "U6")
    s.wire(u6["1"], (87, 91))
    s.label(87, 91, "USB_DP_CONN", 180)
    s.wire(u6["3"], (87, 93))
    s.label(87, 93, "USB_DM_CONN", 180)
    s.wire(u6["6"], (105, 91))
    s.glabel(105, 91, "USB_DP_ESD")
    s.wire(u6["4"], (105, 93))
    s.glabel(105, 93, "USB_DM_ESD")
    s.power(*u6["5"], "VBUS")
    s.gnd(*u6["2"])
    t(84, 102, "D+ と D- は U6 の端子を通り抜け、R15 と R16 を経てモジュールへ")

    # nRF52840 VBUS input filter
    t(124, 36, "nRF52840 の VBUS 入力（挿入時の過渡を抑える）", bold=True)
    s.power(128, 46, "VBUS")
    r3 = s.place("R_H", "R3", 134, 46, "R_3R9")
    s.wire((128, 46), r3["1"])
    s.rail(r3["2"], (140, 46), (146, 46), (152, 46), (158, 46))
    s.flag(140, 46)
    s.shunt("C", "C3", 146, 46, "C_4U7")
    s.place("TP", "TP6", 152, 46, "TP", {"Signal": "VBUS_NRF"})
    s.power(158, 46, "VBUS_NRF")
    s.place("TP", "TP8", 166, 50, "TP", {"Signal": "GND（TP6 の隣）"})
    s.wire((166, 50), (166, 52))
    s.gnd(166, 52)

    # charger
    t(12, 110, "充電（BQ21040。CHG は LED 専用で GPIO に入れない）", bold=True)
    u2 = s.place("BQ21040", "U2", 60, 130, "U2")
    s.wire(u2["6"], (45, 128))
    s.power(45, 128, "VBUS")
    s.rail(u2["2"], (78, 128), (84, 128), (90, 128))
    s.shunt("C", "C2", 78, 128, "C_2U2")
    s.place("TP", "TP2", 84, 128, "TP", {"Signal": "VBAT"})
    s.power(90, 128, "VBAT")
    s.wire(u2["3"], (71, 132))
    s.label(71, 132, "CHG")
    s.gnd(*u2["5"])
    s.wire(u2["1"], (49, 130))
    s.label(49, 130, "TS", 180)
    s.rail(u2["4"], (45, 132), (37, 132))
    s.shunt("R", "R5", 45, 132, "R_7K5")
    s.place("TP", "TP5", 37, 132, "TP", {"Signal": "ISET"})
    s.label(47, 132, "ISET")
    s.power(45, 118, "VBUS_NRF")
    r4 = s.place("R_H", "R4", 50, 118, "R_1K")
    s.wire((45, 118), r4["1"])
    d25 = s.place("LED_H", "D25", 59, 118, "D_CHG")
    s.wire(r4["2"], d25["2"])
    s.label(54, 118, "LED_A")
    s.wire(d25["1"], (64, 118))
    s.label(64, 118, "CHG")

    # battery temperature sense
    t(12, 152, "電池温度（NTC は電池に貼り、J2 の TS と NTC- につなぐ）", bold=True)
    s.rail((20, 156), (26, 156))
    s.label(20, 156, "TS", 180)
    s.shunt("R", "R7", 26, 156, "R_220K")

    # battery, fuse and reverse-polarity cut-off
    t(110, 110, "電池・ヒューズ・逆接時の遮断", bold=True)
    j2 = s.place("BAT_PADS", "J2", 116, 130, "J2")
    f1 = s.place("Fuse_H", "F1", 136, 128, "F1")
    s.wire(j2["1"], (127, 128), f1["1"])
    s.label(127, 128, "BAT_P")
    q1 = s.place("Q_PMOS_GSD", "Q1", 152, 128, "Q_P")
    s.rail(f1["2"], (141, 128), (143, 128), q1["3"])
    s.label(143, 128, "BAT_F")
    s.wire(j2["3"], (125, 130))
    s.label(125, 130, "TS")
    # both ground pads: the cell's negative lead and the thermistor's second lead
    s.wire(j2["2"], (125, 132))
    s.wire(j2["4"], (125, 134))
    s.wire((125, 132), (125, 134), (125, 136))
    s.gnd(125, 136)
    # Q1 conducts while its gate rests at ground through R13
    s.wire(q1["1"], (152, 136))
    s.rail((147, 136), (150, 136), (152, 136))
    s.label(150, 136, "BAT_G", 180)
    s.shunt("R", "R13", 147, 136, "R_10K")
    q2 = s.place("Q_PMOS_GSD", "Q2", 158, 140, "Q_P")
    s.wire((152, 136), (152, 140), q2["3"])
    # JP4 ships open: the cell reaches VBAT only after the polarity check closes it.
    # Its cell side carries the source of Q1, the source of Q2 and the pull-up of its gate.
    jp4 = s.place("JP_Open_H", "JP4", 176, 128, "JP_OPEN", {"Signal": "電池の接続"})
    s.rail(q1["2"], (160, 128), (163, 128), (169, 128), jp4["1"])
    s.label(160, 128, "BAT_S")
    s.wire((163, 128), q2["2"])
    s.wire(jp4["2"], (182, 128))
    s.power(182, 128, "VBAT")
    r14 = s.place("R", "R14", 169, 144, "R_1M")
    s.wire((169, 128), r14["1"])
    # Q3 conducts only while the cell side is below ground and then turns Q2 on
    q3 = s.place("Q_NMOS_GSD", "Q3", 150, 150, "Q_N")
    s.rail(q3["3"], (158, 150), (169, 150))
    s.label(164, 150, "REV_DET")
    s.wire(q2["1"], (158, 150))
    s.wire(r14["2"], (169, 150))
    s.wire((141, 128), (141, 150), q3["2"])
    s.gnd(*q3["1"])

    # Hall sensor, manual switch and enable
    t(
        12,
        174,
        "開閉の検出と手動スイッチ（EN。ホール出力は GPIO に入れない）",
        bold=True,
    )
    u5 = s.place("DRV5032", "U5", 30, 182, "U5")
    s.rail((12, 182), (16, 182), u5["1"])
    s.power(12, 182, "VBAT")
    s.shunt("C", "C4", 16, 182, "C_100N")
    s.gnd(*u5["3"])
    r8 = s.place("R_H", "R8", 56, 182, "R_10K")
    s.wire(u5["2"], (40, 182), r8["1"])
    s.label(40, 182, "HALL_OUT")
    sw = s.place("SW_SPDT", "SW26", 80, 184, "SW_PWR")
    s.wire(r8["2"], (61, 182), sw["1"])
    s.label(61, 182, "EN_HALL")
    s.wire(sw["3"], (71, 186), (71, 188))
    s.gnd(71, 188)
    s.gnd(*sw["SH"])
    s.rail(sw["2"], (93, 184), (99, 184), (105, 184))
    s.shunt("R", "R9", 93, 184, "R_330K")
    s.place("TP", "TP4", 99, 184, "TP", {"Signal": "EN"})
    s.label(105, 184, "EN")

    # load switch, LDO and battery divider
    t(190, 110, "電源の遮断・3.3 V・電池電圧の分圧（遮断の後ろ）", bold=True)
    s.power(192, 128, "VBAT")
    jp3 = s.place("JP_Bridged_H", "JP3", 198, 128, "JP_BRIDGED", {"Signal": "負荷電流"})
    s.wire((192, 128), jp3["1"])
    u3 = s.place("SiP32431", "U3", 224, 130, "U3")
    s.rail(jp3["2"], (205, 128), (211, 128), u3["4"])
    s.label(202, 128, "VBAT_SW")
    s.shunt("C", "C5", 205, 128, "C_1U")
    s.flag(211, 128)
    s.wire(u3["3"], (213, 132))
    s.label(213, 132, "EN", 180)
    s.gnd(*u3["2"])
    s.gnd(*u3["5"])
    u4 = s.place("XC6206", "U4", 285, 128, "U4")
    s.rail(u3["1"], (237, 128), (241, 128), (249, 128), u4["3"])
    s.place("TP", "TP3", 237, 128, "TP", {"Signal": "VSW"})
    s.shunt("C", "C6", 241, 128, "C_1U")
    s.label(254, 128, "VSW")
    r10 = s.place("R", "R10", 249, 131, "R_2M2")
    r11 = s.place("R", "R11", 249, 137, "R_150K")
    assert r10["1"] == (249, 128) and r10["2"] == r11["1"]
    s.gnd(*r11["2"])
    s.wire(r10["2"], (253, 134))
    s.glabel(253, 134, "VBAT_SENSE", shape="output")
    s.gnd(*u4["1"])
    s.rail(u4["2"], (299, 128), (307, 128))
    s.shunt("C", "C7", 299, 128, "C_1U")
    s.power(307, 128, "VDD")

    s.note(
        124,
        62,
        [
            "VBUS は J1 から U2 の VIN、U6、R3 だけに入る。LED は R3 の後ろの VBUS_NRF から点ける。",
            "R3 3.9 Ω と C3 4.7 µF で挿入時の振動を抑え、モジュールの VBUS と U2 の CHG を守る。",
            "充電電流は 540 / R5 = 72 mA（最大 80 mA）。VBUS から取る電流は計算上の最大で 87.1 mA。",
            "TS には R7 だけを載せる。NTC は電池に貼り、J2 の TS と NTC- にはんだ付けする。",
            "NTC がないと TS は 1.28 V と 1.525 V の間で止まり、充電は待機のままになる。",
            "JP4 は出荷時に開。USB を抜いて電池をはんだ付けし、極性を測ってから JP4 をつなぐ。",
            "Q1 は D が電池側、S が BAT_S。ゲートは R13 で GND へ落ち、通常は導通する。",
            "電池を逆につなぐと Q3 が導通して Q2 が Q1 のゲートを S へつなぎ、定常の状態では USB の有無によらず遮断する。",
            "USB を挿したまま電池をつないだり外したりしない（つないだ瞬間は回路で守れない）。",
            "EN = High で U3 が ON。閉じると U5 の出力が Low になり、U3 より後ろが 0 V になる。",
            "数値の根拠と測定手順は pcb/DESIGN.md と pcb/BRINGUP.md。",
        ],
        "回路の要点",
    )
    s.note(
        190,
        152,
        [
            "TP1 VBUS　TP2 VBAT　TP3 VSW　TP4 EN　TP5 ISET　TP6 VBUS_NRF　TP7、TP8 GND",
            "JP3 負荷電流の測定（短絡。切ると電流計を入れられる）",
            "JP4 電池の接続（出荷時は開。極性を確かめてからつなぐ。開いた状態で電流計を入れられる）",
            "C1 2.2 µF は U2 の VIN、C2 2.2 µF は U2 の OUT、C5 は U3 の IN、C6 は U4 の VIN、C7 は U4 の VOUT の直近。",
            "R6、RT1、JP1、JP2 は欠番（回路レビューを受けて削除した）。",
        ],
        "テストポイントとジャンパー",
    )
    return s


def module_nets():
    """Pad number -> (net, kind) from pinmap.toml."""
    pads = {int(k): v for k, v in PINMAP["pads"].items()}
    by_pin = {}
    m = PINMAP["matrix"]
    for i, p in enumerate(m["row_pins"]):
        by_pin[p] = (f"ROW{i}", "global")
    for i, p in enumerate(m["col_pins"]):
        by_pin[p] = (f"COL{i}", "global")
    by_pin[PINMAP["signals"]["VBAT_SENSE"]["pin"]] = ("VBAT_SENSE", "global")
    by_pin[PINMAP["signals"]["STAT_LED"]["pin"]] = ("STAT_LED", "local")
    fx = PINMAP["fixed"]
    for net in ("XL1", "XL2", "RESET", "SWDIO", "SWDCLK"):
        by_pin[fx[net]] = (net, "local")
    by_pin[fx["USB_DP"]] = ("USB_DP", "global")
    by_pin[fx["USB_DM"]] = ("USB_DM", "global")
    by_pin[fx["VBUS_NRF"]] = ("VBUS_NRF", "power")
    for p in fx["VDD"]:
        by_pin[p] = ("VDD", "power")
    by_pin[fx["GND"]] = ("GND", "power")
    assert len(by_pin) == len(set(by_pin)), "duplicate pin use"
    return {n: by_pin.get(name) for n, name in pads.items()}


def mcu_sheet():
    s = Sheet("mcu", "mcu.kicad_sch", "無線モジュール", "3")
    t = s.text
    t(12, 14, "無線モジュール MDBT50Q-1MV2（nRF52840）", 2.54, True)
    u1 = s.place("MDBT50Q-1MV2", "U1", 165, 110, "U1")
    nets = module_nets()
    sym = LIBRARY["MDBT50Q-1MV2"]
    side = {p.number: p.angle for p in sym.pins}
    vdd, gnd = [], []
    for num, net in nets.items():
        x, y = u1[str(num)]
        left = side[str(num)] == 0
        if net is None:
            s.nc(x, y)
        elif net[0] == "VDD":
            vdd.append((x, y))
        elif net[0] == "GND":
            gnd.append((x, y))
        elif net[0] == "VBUS_NRF":
            s.wire((x, y), (x - 12, y))
            s.power(x - 12, y, "VBUS_NRF")
        else:
            ang = 180 if left else 0
            step = 4 if net[1] == "global" or not left else 16
            end = (x - step, y) if left else (x + step, y)
            s.wire((x, y), end)
            if net[1] == "global":
                shape = "input" if net[0] == "VBAT_SENSE" else "bidirectional"
                s.glabel(*end, net[0], ang, shape)
            else:
                s.label(*end, net[0], ang)
    vdd.sort(key=lambda p: p[1])
    (x, y0), (_, y1) = vdd
    s.wire((x, y1), (141, y1), (141, y0))
    s.rail((107, y0), (113, y0), (141, y0), (x, y0))
    s.power(107, y0, "VDD")
    s.shunt("C", "C8", 113, y0, "C_10U")
    gnd.sort(key=lambda p: p[1])
    for p in gnd:
        s.wire(p, (141, p[1]))
    s.rail(*[(141, p[1]) for p in gnd], (141, gnd[-1][1] + 2))
    s.gnd(141, gnd[-1][1] + 2)

    t(40, 54, "32.768 kHz 水晶（負荷容量 9 pF）", bold=True)
    y1 = s.place("Crystal_H", "Y1", 60, 64, "Y1")
    s.rail((43, 64), (47, 64), y1["1"])
    s.label(43, 64, "XL1", 180)
    s.shunt("C", "C9", 47, 64, "C_12P")
    s.rail(y1["2"], (73, 64), (77, 64))
    s.shunt("C", "C10", 73, 64, "C_12P")
    s.label(77, 64, "XL2")

    t(40, 86, "リセット", bold=True)
    sw = s.place("SW_Push_H", "SW25", 60, 94, "SW_RESET")
    s.wire((53, 94), sw["1"])
    s.label(53, 94, "RESET", 180)
    s.wire(sw["2"], (67, 94), (67, 96))
    s.gnd(67, 96)

    t(40, 106, "SWD のプローブパッド（VDD は測定専用。外から給電しない）", bold=True)
    j3 = s.place("SWD_PADS", "J3", 55, 118, "J3")
    s.wire(j3["3"], (67, 114))
    s.power(67, 114, "VDD")
    for k, net in (("1", "SWDIO_J"), ("2", "SWDCLK_J"), ("5", "RESET")):
        s.wire(j3[k], (67, j3[k][1]))
        s.label(67, j3[k][1], net)
    s.wire(j3["4"], (67, 122), (67, 124))
    s.gnd(67, 124)
    # series resistors limit the current when a probe drives the pads without VDD
    for ref, y, net in (("R17", 114, "SWDIO"), ("R18", 120, "SWDCLK")):
        r = s.place("R_H", ref, 96, y, "R_1K")
        s.wire((89, y), r["1"])
        s.label(89, y, net + "_J", 180)
        s.wire(r["2"], (103, y))
        s.label(103, y, net)

    t(40, 134, "状態表示 LED 用の未実装ランド（載せるかは未定）", bold=True)
    r12 = s.place("R_H", "R12", 50, 142, "R_1K_DNP")
    s.wire((43, 142), r12["1"])
    s.label(43, 142, "STAT_LED", 180)
    d26 = s.place("LED_H", "D26", 59, 142, "D_STAT")
    s.wire(r12["2"], d26["2"])
    s.wire(d26["1"], (67, 142), (67, 144))
    s.gnd(67, 144)

    t(40, 156, "USB の直列抵抗（既定は 0 Ω。27 Ω と載せ替えて比べる）", bold=True)
    for ref, y, net in (("R15", 164, "USB_DP"), ("R16", 170, "USB_DM")):
        r = s.place("R_H", ref, 60, y, "R_0R")
        s.wire((53, y), r["1"])
        s.glabel(53, y, net + "_ESD", 180)
        s.wire(r["2"], (67, y))
        s.glabel(67, y, net)

    s.note(
        230,
        50,
        [
            "VDD と VDDH を 3.3 V につなぐ（Normal Voltage mode）。DCCH は未接続。",
            "モジュール内蔵のインダクタで REG1 の DC/DC を使う。外付けインダクタは不要。",
            "行列、VBAT_SENSE、STAT_LED の端子は pcb/pinmap.toml が正。",
            "入れ替えたら kicad/gen_schematic.py と firmware/gen_devicetree.py を再実行する。",
            "未使用端子は未接続。ファームウェアでは設定しない。",
            "P0.18 はリセット、P0.00 と P0.01 は水晶に固定。",
            "C8 は VDD と VDDH の端子の直近。C9、C10、Y1 は XL1 と XL2 の端子の直近。",
            "R15 と R16 は D+ と D- に対称に置く。R17 と R18 は J3 の近くに置く。",
            "J3 の VDD は電圧を測るためのパッド。プローブの電源をつながない。",
        ],
        "モジュールまわりの要点",
    )
    return s


def matrix_sheet():
    s = Sheet("matrix", "matrix.kicad_sch", "キーマトリクス", "4")
    t = s.text
    t(12, 14, "キーマトリクス 4 行 × 6 列（col2row）", 2.54, True)
    t(
        12,
        20,
        "行 0 は後ろ（Y = +25.5）、列 0 は合わせ目側（X = 8.5）。左手側は基板を 180° 回して使う。",
    )
    rows, cols = PINMAP["matrix"]["rows"], PINMAP["matrix"]["cols"]
    x0, y0, dx, dy = 34, 44, 44, 34
    for c in range(cols):
        cx = x0 + c * dx
        s.rail((cx, y0 - 8), *[(cx, y0 + r * dy) for r in range(rows)])
        s.glabel(cx, y0 - 8, f"COL{c}", 90)
    for r in range(rows):
        yr = y0 + r * dy
        taps = [(x0 + c * dx + 23, yr + 10) for c in range(cols)]
        s.rail((x0 - 8, yr + 10), *taps)
        s.glabel(x0 - 8, yr + 10, f"ROW{r}", 180)
        for c in range(cols):
            i = r * cols + c
            cx = x0 + c * dx
            x_mm, y_mm = 8.5 + 17 * c, 25.5 - 17 * r
            key = f"R{r}C{c}"
            sw = s.place(
                "SW_Key",
                f"SW{i + 1}",
                cx + 8,
                yr,
                "KEY",
                {
                    "Key": key,
                    "Seat": f"{x_mm:g},{y_mm:g}",
                    "_at": {"Key": (0, 4.4)},
                },
                hide_value=True,
            )
            d = s.place("D_H", f"D{i + 1}", cx + 18, yr, "D_KEY")
            s.wire((cx, yr), sw["1"])
            s.wire(sw["2"], d["2"])
            s.wire(d["1"], (cx + 23, yr), (cx + 23, yr + 10))
            s.gnd(*sw["3"])
    for i, (x, y) in enumerate([(17, -17), (17, 17), (85, -17), (85, 17)]):
        s.place(
            "MountingHole", f"H{i + 1}", 240 + 12 * i, 190, "H", {"Seat": f"{x},{y}"}
        )
    t(232, 184, "基板固定ねじ M1.2 の通し穴（X = 17、85。Y = ±17）", bold=True)
    s.note(
        34,
        186,
        [
            "列を High にして行を読む。ダイオードはスイッチ側がアノード、行側がカソード。",
            "SW の 3 番はスイッチの金属枠の固定ランド 4 か所で、GND につなぐ。",
            "SW(i+1) は cad/step1_architecture.py の SEATS[i] に載る。",
        ],
        "行列の要点",
    )
    return s


def root_sheet(children):
    s = Sheet("root", "nano.kicad_sch", "シートの一覧", "1", paper="A4")
    s.text(12, 16, "nano 左右共通基板（Step 2-A1　回路）", 2.54, True)
    s.note(
        12,
        22,
        [
            "4 行 × 6 列の片手分。同じ基板を 2 枚使い、左手側は Z 軸回りに 180° 回して取り付ける。",
            "シート間の信号はグローバルラベル、電源は電源シンボルでつなぐ。",
            "端子割り当ては pcb/pinmap.toml、部品は pcb/parts.toml が正。",
            "回路図は kicad/gen_schematic.py で生成する。",
        ],
    )
    for i, c in enumerate(children):
        s.child(c, 16 + 70 * i, 44, 60, 24)
        s.text(18, 80 + 3 * i, f"{c.key}　{c.title}（部品 {len(c.parts)} 個）")
    return s


def tables():
    sym = (
        "(sym_lib_table\n  (version 7)\n"
        '  (lib (name "nano")(type "KiCad")(uri "${KIPRJMOD}/../lib/nano.kicad_sym")'
        '(options "")(descr "nano project symbols"))\n)\n'
    )
    rows = [
        f'  (lib (name "{n}")(type "KiCad")'
        f'(uri "${{KICAD10_FOOTPRINT_DIR}}/{n}.pretty")(options "")(descr ""))'
        for n in STD_LIBS
    ]
    rows.append(
        '  (lib (name "nano")(type "KiCad")(uri "${KIPRJMOD}/../lib/nano.pretty")'
        '(options "")(descr "nano project footprints"))'
    )
    fp = "(fp_lib_table\n  (version 7)\n" + "\n".join(rows) + "\n)\n"
    return sym, fp


def project(children):
    return {
        "board": {"design_settings": {}},
        "erc": {"erc_exclusions": [], "meta": {"version": 0}},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": "nano.kicad_pro", "version": 3},
        "net_settings": {
            "classes": [
                {
                    "name": "Default",
                    "clearance": 0.13,
                    "track_width": 0.15,
                    "via_diameter": 0.5,
                    "via_drill": 0.3,
                }
            ],
            "meta": {"version": 4},
        },
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[ROOT_UUID, "Root"]] + [[c.sheet_uuid, c.key] for c in children],
        "text_variables": {},
    }


COMMENTS = {
    "root": "シートの一覧",
    "power": "USB-C、ESD、充電、逆接時の遮断、電源の遮断、3.3 V、分圧",
    "mcu": "MDBT50Q-1MV2、水晶、リセット、SWD、USB の直列抵抗、未実装の状態表示 LED",
    "matrix": "PG1316S 24 個とダイオード 24 個",
}


def build():
    """Every generated file as {path: text}."""
    children = [power_sheet(), mcu_sheet(), matrix_sheet()]
    root = root_sheet(children)
    refs = [r for sh in children for r, _ in sh.parts]
    assert len(refs) == len(set(refs)), "duplicate reference"
    files = {
        OUT / sh.file: sh.render(COMMENTS[sh.key]) + "\n" for sh in (root, *children)
    }
    lib = "\n".join(sym_sexpr(v, k) for k, v in LIBRARY.items())
    files[LIB / "nano.kicad_sym"] = (
        '(kicad_symbol_lib (version 20251024) (generator "kicad_symbol_editor") '
        f'(generator_version "10.0")\n{lib}\n)\n'
    )
    files[OUT / "sym-lib-table"], files[OUT / "fp-lib-table"] = tables()
    return files, project(children), len(refs)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    LIB.mkdir(parents=True, exist_ok=True)
    files, pro, count = build()
    for path, text in files.items():
        path.write_text(text)
    # KiCad rewrites the project file, so only create it when it is missing.
    if not (OUT / "nano.kicad_pro").exists():
        (OUT / "nano.kicad_pro").write_text(json.dumps(pro, indent=2) + "\n")
    print(f"{count} components on 3 sheets")


if __name__ == "__main__":
    main()
