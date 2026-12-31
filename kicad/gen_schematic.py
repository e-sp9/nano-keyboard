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
DATE = "2026-12-31"
REV = "B1"
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
STD_LIBS = [
    "Capacitor_SMD",
    "Crystal",
    "Diode_SMD",
    "Fuse",
    "Package_DFN_QFN",
    "Package_SON",
    "Package_TO_SOT_SMD",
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
    diode footprints, so the left pin (anode) is number 2.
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
F_G = [("rect", (-2, -0.8, 2, 0.8)), ("poly", ((-2, 0), (2, 0)))]
JPO_G = [
    ("poly", ((-2, 0), (-1, 0))),
    ("poly", ((1, 0), (2, 0))),
    ("poly", ((-1, -1), (-1, 1), (-0.2, 1), (-0.2, -1), (-1, -1))),
    ("poly", ((0.2, -1), (0.2, 1), (1, 1), (1, -1), (0.2, -1))),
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


def mcu_symbol():
    """RP2040. Pad numbers and names come from pinmap.toml."""
    by_name = {}
    for num, name in PINMAP["pads"].items():
        by_name.setdefault(name, []).append(num)
    left = [
        ("XIN", "input"),
        ("XOUT", "output"),
        None,
        ("RUN", "input"),
        ("TESTEN", "input"),
        None,
        ("SWCLK", "input"),
        ("SWD", "bidirectional"),
        None,
        ("USB_DP", "bidirectional"),
        ("USB_DM", "bidirectional"),
        None,
        ("QSPI_SS", "bidirectional"),
        ("QSPI_SCLK", "output"),
        ("QSPI_SD0", "bidirectional"),
        ("QSPI_SD1", "bidirectional"),
        ("QSPI_SD2", "bidirectional"),
        ("QSPI_SD3", "bidirectional"),
    ]
    right = [(f"GPIO{i}", "bidirectional") for i in range(30)]
    top = [("IOVDD", i, "power_in") for i in range(6)]
    top += [("USB_VDD", 0, "power_in"), ("ADC_AVDD", 0, "power_in")]
    top += [("VREG_VIN", 0, "power_in"), ("VREG_VOUT", 0, "power_out")]
    top += [("DVDD", i, "power_in") for i in range(2)]
    pins = {
        "left": [
            (by_name[e[0]][0], e[0], e[1], 29 - 2 * i) for i, e in enumerate(left) if e
        ],
        "right": [(by_name[n][0], n, t, 29 - 2 * i) for i, (n, t) in enumerate(right)],
        "top": [(by_name[n][k], n, t, 4 * i - 22) for i, (n, k, t) in enumerate(top)],
        "bottom": [(by_name["GND"][0], "GND", "power_in", 0)],
    }
    assert sorted(int(p[0]) for side in pins.values() for p in side) == list(
        range(1, 58)
    )
    return ic("RP2040", "U", 52, h=74, desc="RP2040, QFN-56, 57 is the pad", **pins)


def library():
    P, PI, PO, IO = "passive", "power_in", "power_out", "bidirectional"
    syms = [
        power_sym("GND", up=False),
        *[power_sym(n) for n in ("VBUS", "VBUS_F", "+3V3", "+1V1")],
        power_sym("PWR_FLAG"),
        two_h("R_H", "R", R_G, "Resistor, horizontal"),
        two_v("R", "R", R_G, "Resistor"),
        two_v("C", "C", C_G, "Capacitor"),
        two_h("D_H", "D", D_G, "Diode, horizontal", names=("A", "K")),
        two_h("Fuse_H", "F", F_G, "Fuse, horizontal"),
        two_h("ShortPads_H", "JP", JPO_G, "Two bare pads to bridge with tweezers"),
        Sym(
            "Crystal_GND24_H",
            "Y",
            [
                Pin("1", "1", P, -3, 0, 0, 1),
                Pin("3", "3", P, 3, 0, 180, 1),
                Pin("2", "GND", P, -1, -4, 90, 2),
                Pin("4", "GND", P, 1, -4, 90, 2),
            ],
            [
                rect(-2, -2, 2, 2, fill="none"),
                poly((-2, 0), (-0.8, 0)),
                poly((0.8, 0), (2, 0)),
                poly((-0.8, -1), (-0.8, 1)),
                poly((0.8, -1), (0.8, 1)),
                rect(-0.4, -1.2, 0.4, 1.2, fill="none"),
            ],
            (0, 4.6),
            (0, 3.2),
            True,
            False,
            desc="Crystal, 1 and 3 resonator, 2 and 4 case",
        ),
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
            desc="Hole, no connection",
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
            "TLV76733",
            "U",
            16,
            [("6", "IN", PI, 2), ("4", "EN", "input", -2)],
            [("1", "OUT", PO, 2), ("2", "SNS", "input", -2)],
            bottom=[("3", "GND", PI, -4), ("5", "GND", PI, 0), ("7", "PAD", PI, 4)],
            desc="TI TLV767 fixed 3.3 V LDO, WSON-6, 7 is the pad",
        ),
        ic(
            "SRV05-4",
            "U",
            14,
            [("1", "IO1", P, 2), ("3", "IO2", P, -2)],
            [("6", "IO4", P, 2), ("4", "IO3", P, -2)],
            top=[("5", "REF", P, 0)],
            bottom=[("2", "GND", PI, 0)],
            desc="ESD clamp, 4 lines and the supply, SOT-23-6",
        ),
        ic(
            "W25Q16JV",
            "U",
            22,
            [("1", "/CS", "input", 5), ("6", "CLK", "input", 3)]
            + [
                ("5", "DI/IO0", IO, 1),
                ("2", "DO/IO1", IO, -1),
                ("3", "/WP/IO2", IO, -3),
                ("7", "/HOLD/IO3", IO, -5),
            ],
            top=[("8", "VCC", PI, 0)],
            bottom=[("4", "GND", PI, 3), ("9", "PAD", P, 7)],
            desc="Winbond 16 Mbit QSPI flash, USON-8, 9 is the pad",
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
            "FPC_10P",
            "J",
            10,
            right=[(str(k), str(k), P, 22 - 4 * k) for k in range(1, 11)],
            bottom=[("MP", "MP", P, 0)],
            desc="FPC connector, 10 contacts, MP is both solder tabs",
        ),
        mcu_symbol(),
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
        assembly = "no" if fields.get("Assembly") in ("HAND", "PAD", "MECH") else "yes"
        out = [
            (
                f"(symbol (lib_id {q('nano:' + sym)}) (at {mm(x)} {mm(y)} 0) (unit 1) "
                f"(body_style 1) (exclude_from_sim no) (in_bom {assembly}) (on_board yes) "
                f"(in_pos_files {assembly}) (dnp {'yes' if dnp else 'no'}) (uuid {q(u)})"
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
                    f"(title_block (title {q('nano v2 有線基板　' + self.title)}) "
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
    s = Sheet("power", "power.kicad_sch", "USB と電源", "2")
    t = s.text
    t(12, 14, "USB-C の入力・静電気保護・3.3 V", 2.54, True)

    t(12, 36, "USB-C 入力（Sink。CC1 と CC2 に各 5.1 kΩ）", bold=True)
    j1 = s.place("USB_C_16P", "J1", 30, 62, "J1")
    vb = [j1[k] for k in ("A4", "A9", "B4", "B9")]
    for p in vb:
        s.wire(p, (44, p[1]))
    s.rail(*[(44, p[1]) for p in vb])
    s.rail((44, 46), (52, 46), (60, 46), (68, 46))
    s.flag(52, 46)
    s.place("TP", "TP1", 60, 46, "TP", {"Signal": "VBUS"})
    s.power(68, 46, "VBUS")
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

    t(100, 36, "静電気保護（コネクタの直近に置く）", bold=True)
    u4 = s.place("SRV05-4", "U4", 124, 54, "U4")
    esd = PINMAP["esd"]
    name = {
        "CC1": "CC1",
        "CC2": "CC2",
        "USB_DP": "USB_DP_CONN",
        "USB_DM": "USB_DM_CONN",
    }
    for key, net in name.items():
        x, y = u4[str(esd[key])]
        left = x < 124
        end = x - 3 if left else x + 3
        s.wire((x, y), (end, y))
        s.label(end, y, net, 180 if left else 0)
    s.power(*u4["5"], "VBUS")
    s.gnd(*u4["2"])

    t(160, 36, "USB の直列抵抗（22 Ω と 5.1 Ω で 27.1 Ω。U1 の直近に置く）", bold=True)
    for row, (net, near, far) in enumerate(
        (("USB_DP", "R3", "R5"), ("USB_DM", "R4", "R6"))
    ):
        y = 50 + 10 * row
        r1 = s.place("R_H", far, 182, y, "R_5R1")
        r2 = s.place("R_H", near, 192, y, "R_22R")
        s.wire((175, y), r1["1"])
        s.label(175, y, net + "_CONN", 180)
        s.wire(r1["2"], r2["1"])
        s.wire(r2["2"], (199, y))
        s.glabel(199, y, net)

    t(12, 104, "過電流の保護と 3.3 V", bold=True)
    s.power(18, 120, "VBUS")
    f1 = s.place("Fuse_H", "F1", 26, 120, "F1")
    s.wire((18, 120), f1["1"])
    u3 = s.place("TLV76733", "U3", 84, 122, "U3")
    s.rail(f1["2"], (34, 120), (46, 120), (54, 120), (60, 120), (66, 120), u3["6"])
    s.shunt("C", "C1", 34, 120, "C_1U_VBUS")
    s.shunt("C", "C2", 46, 120, "C_1U_VBUS")
    s.place("TP", "TP2", 54, 120, "TP", {"Signal": "VBUS_F"})
    s.power(60, 120, "VBUS_F")
    s.flag(66, 120)
    s.wire(u3["4"], (72, 124))
    s.power(72, 124, "VBUS_F")
    s.wire(u3["2"], (98, 124), (98, 120))
    s.rail(u3["1"], (98, 120), (106, 120), (114, 120), (122, 120))
    s.shunt("C", "C3", 106, 120, "C_10U")
    s.place("TP", "TP3", 114, 120, "TP", {"Signal": "+3V3"})
    s.power(122, 120, "+3V3")
    for k in ("3", "5", "7"):
        s.gnd(*u3[k])
    s.place("TP", "TP5", 132, 120, "TP", {"Signal": "GND"})
    s.wire((132, 120), (132, 122))
    s.gnd(132, 122)

    s.note(
        12,
        150,
        [
            "電源は USB の 5 V だけ。電池、充電回路、電源スイッチ、無線はない。",
            "C1 と C2 は X7R 0805 50 V。電圧で容量が減りにくいので、抵抗がまったくないケーブルでも",
            "挿した瞬間の U3 の入力は 11.3 V までで、推奨の上限 16 V と絶対最大 18 V に届かない。",
            "X5R 0603 に替えると 15.0 V まで上がる。値が同じでも別の品番に替えない。",
            "F1 は 0.5 A まで保持し、1.0 A で切れる。冷めると元に戻る。",
            "U3 の出力は約 0.5 ms かけて立ち上がり、入力の振動が収まってから 3.3 V になる。",
            "数値の根拠は pcb/circuit.py と pcb/DESIGN.md、測り方は pcb/BRINGUP.md。",
        ],
        "回路の要点",
    )
    return s


def mcu_nets():
    """Pad number -> (net, kind) from pinmap.toml."""
    by_pin = {}
    m = PINMAP["matrix"]
    for net, pin in zip(m["row_nets"], m["row_pins"], strict=True):
        by_pin[pin] = (net, "global")
    for net, pin in zip(m["col_nets"], m["col_pins"], strict=True):
        by_pin[pin] = (net, "global")
    assert len(by_pin) == m["rows"] + m["cols"], "duplicate matrix pin"
    assert set(by_pin) <= set(PINMAP["swap"]["gpio_pool"]), "matrix pin outside pool"
    for net, pins in PINMAP["fixed"].items():
        if isinstance(pins, list):
            by_pin.update({p: (net, "power") for p in pins})
        else:
            by_pin[pins] = (net, "global" if net.startswith("USB_") else "local")
    return {n: by_pin.get(name) for n, name in PINMAP["pads"].items()}


def mcu_sheet():
    s = Sheet("mcu", "mcu.kicad_sch", "MCU と Flash", "3")
    t = s.text
    t(12, 14, "MCU（RP2040）と Flash", 2.54, True)
    x0, y0 = 150, 110
    u1 = s.place("RP2040", "U1", x0, y0, "U1")
    for num, net in mcu_nets().items():
        x, y = u1[num]
        if net is None:
            s.nc(x, y)
        elif net[1] == "power":
            if net[0] == "GND" and x < x0:  # TESTEN
                s.wire((x, y), (x - 3, y))
                s.gnd(x - 3, y)
            else:
                s.power(x, y, net[0])
        else:
            left = x < x0
            end = x - 4 if left else x + 4
            s.wire((x, y), (end, y))
            if net[1] == "global":
                s.glabel(end, y, net[0], 180 if left else 0)
            else:
                s.label(end, y, net[0], 180 if left else 0)

    t(12, 34, "12 MHz 水晶（負荷容量 10 pF）", bold=True)
    y1 = s.place("Crystal_GND24_H", "Y1", 36, 50, "Y1")
    s.rail((20, 50), (24, 50), y1["1"])
    s.label(20, 50, "XIN", 180)
    s.shunt("C", "C16", 24, 50, "C_15P")
    s.rail(y1["3"], (48, 50))
    s.shunt("C", "C17", 48, 50, "C_15P")
    r7 = s.place("R_H", "R7", 56, 50, "R_1K")
    s.wire((48, 50), r7["1"])
    s.wire(r7["2"], (63, 50))
    s.label(63, 50, "XOUT")
    s.wire(y1["2"], y1["4"])
    s.gnd(*y1["2"])

    t(12, 72, "Flash 2 MB", bold=True)
    u2 = s.place("W25Q16JV", "U2", 52, 94, "U2")
    s.wire(u2["1"], (26, 89), (18, 89))
    s.label(26, 89, "QSPI_SS")
    r8 = s.place("R", "R8", 18, 86, "R_10K")
    assert r8["2"] == (18, 89)
    s.power(*r8["1"], "+3V3")
    for pin, net in (
        ("6", "QSPI_SCLK"),
        ("5", "QSPI_SD0"),
        ("2", "QSPI_SD1"),
        ("3", "QSPI_SD2"),
        ("7", "QSPI_SD3"),
    ):
        x, y = u2[pin]
        s.wire((x, y), (x - 3, y))
        s.label(x - 3, y, net, 180)
    s.wire(u2["8"], (72, u2["8"][1]))
    s.power(*u2["8"], "+3V3")
    s.shunt("C", "C13", 72, u2["8"][1], "C_100N")
    s.gnd(*u2["4"])
    s.gnd(*u2["9"])

    t(12, 116, "書き込みとリセット（部品なし。ピンセットで短絡する）", bold=True)
    r9 = s.place("R_H", "R9", 32, 126, "R_1K")
    s.wire((25, 126), r9["1"])
    s.label(25, 126, "QSPI_SS", 180)
    jp1 = s.place("ShortPads_H", "JP1", 48, 126, "PADS_BOOT")
    s.wire(r9["2"], jp1["1"])
    s.label(37, 126, "BOOT")
    s.wire(jp1["2"], (55, 126), (55, 128))
    s.gnd(55, 128)
    r10 = s.place("R", "R10", 32, 141, "R_10K")
    s.power(*r10["1"], "+3V3")
    jp2 = s.place("ShortPads_H", "JP2", 48, 144, "PADS_RESET")
    assert r10["2"] == (32, 144)
    s.rail((25, 144), (32, 144), jp2["1"])
    s.label(25, 144, "RUN", 180)
    s.wire(jp2["2"], (55, 144), (55, 146))
    s.gnd(55, 146)

    t(12, 158, "予備の測定点（ふだんは使わない）", bold=True)
    for i, (ref, net) in enumerate((("TP7", "SWCLK"), ("TP8", "SWDIO"))):
        x = 24 + 14 * i
        s.place("TP", ref, x, 170, "TP", {"Signal": net})
        s.wire((x, 170), (x, 173))
        s.label(x, 173, net, 270)
    s.place("TP", "TP4", 52, 170, "TP", {"Signal": "+1V1"})
    s.wire((52, 170), (58, 170))
    s.power(58, 170, "+1V1")
    s.place("TP", "TP6", 66, 170, "TP", {"Signal": "GND"})
    s.wire((66, 170), (66, 172))
    s.gnd(66, 172)

    t(208, 34, "電源端子の直近に置くコンデンサ", bold=True)
    caps = (
        ("+3V3", "C4", "C_100N", "1"),
        ("+3V3", "C5", "C_100N", "10"),
        ("+3V3", "C6", "C_100N", "22"),
        ("+3V3", "C7", "C_100N", "33"),
        ("+3V3", "C8", "C_100N", "42"),
        ("+3V3", "C9", "C_100N", "48、49"),
        ("+3V3", "C10", "C_100N", "43"),
        ("+3V3", "C14", "C_1U", "44"),
        ("+1V1", "C15", "C_1U", "45"),
        ("+1V1", "C11", "C_100N", "23"),
        ("+1V1", "C12", "C_100N", "50"),
    )
    for i, (net, ref, part, pin) in enumerate(caps):
        x, y = 214 + 14 * (i % 6), 50 + 26 * (i // 6)
        s.power(x, y, net)
        s.shunt("C", ref, x, y, part, extra={"Near": f"U1-{pin}"})
        t(x - 3, y + 12, f"U1 の {pin} 番")

    s.note(
        208,
        108,
        [
            "行列の端子は pcb/pinmap.toml が正。入れ替えたら kicad/gen_schematic.py と",
            "firmware/gen_devicetree.py を再実行する。使わない GPIO は未接続のままにする。",
            "U1 は 1.1 V を内蔵レギュレータで作る。C15 は 45 番の直近、C14 は 44 番の直近。",
            "Flash が空のときは、USB を挿すだけでパソコンに書き込み用のドライブが現れる。",
            "2 回目からは JP1 をつないだまま USB を挿すか、JP1 をつないで JP2 に触れる。",
            "C16、C17、R7、Y1 は U1 の 20 番と 21 番の直近に置き、下に他の信号を通さない。",
            "TP7 と TP8 は銅箔だけ。書き込みに専用の機器は要らない。",
        ],
        "MCU まわりの要点",
    )
    return s


SEATS = {  # hole centres of the right board, from cad/v2_architecture.py
    "H_SCREW": ((25.5, -30.3), (76.5, -30.3)),
    "H_LOCATE": ((42.5, -23.0), (93.5, -23.0)),
    "H_MAGNET": ((85.0, -17.0), (85.0, 17.0)),
}


def connector(s, ref, x, y, nets, label):
    """FPC connector with one named wire per contact, top to bottom 1 to 10."""
    j = s.place("FPC_10P", ref, x, y, "J_FPC")
    for k in range(1, 11):
        label(j[str(k)], nets[k - 1], k)
    return j


def matrix_sheet(side):
    right = side == "R"
    if right:
        s = Sheet("right", "right.kicad_sch", "右のキーと FPC", "4")
    else:
        s = Sheet("left", "left.kicad_sch", "左のキーと FPC", "5")
    t = s.text
    m = PINMAP["matrix"]
    cores = PINMAP["fpc"]["cores"]
    cols = m["cols"] // 2
    row = "" if right else "L_"
    t(
        12,
        14,
        "右の基板　キー 24 個と FPC コネクタ"
        if right
        else "左の基板　キー 24 個と FPC コネクタ（電源と IC はない）",
        2.54,
        True,
    )
    t(12, 20, "行 0 は奥（Y = +25.5）。表から見た並びのまま描いている。")
    x0, y0, dx, dy = 34, 40, 44, 32
    base = 0 if right else 100
    for c in range(cols):
        cx = x0 + c * dx
        s.rail((cx, y0 - 8), *[(cx, y0 + r * dy) for r in range(m["rows"])])
        s.glabel(cx, y0 - 8, f"RCOL{c}" if right else f"L_COL{c}", 90)
    for r in range(m["rows"]):
        yr = y0 + r * dy
        taps = [(x0 + c * dx + 23, yr + 10) for c in range(cols)]
        s.rail((x0 - 8, yr + 10), *taps)
        s.glabel(x0 - 8, yr + 10, f"{row}ROW{r}", 180)
        for c in range(cols):
            i = r * cols + c + 1 + base
            cx = x0 + c * dx
            x_mm, y_mm = (8.5 if right else -93.5) + 17 * c, 25.5 - 17 * r
            part = "KEY_USB" if right and (r, c) == (0, 4) else "KEY"
            sw = s.place(
                "SW_Key",
                f"SW{i}",
                cx + 8,
                yr,
                part,
                {
                    "Key": f"R{r}C{c + (cols if right else 0)}",
                    "Seat": f"{x_mm:g},{y_mm:g}",
                    "_at": {"Key": (0, 4.8)},
                },
                hide_value=True,
            )
            d = s.place("D_H", f"D{i}", cx + 18, yr, "D_KEY")
            s.wire((cx, yr), sw["1"])
            s.wire(sw["2"], d["2"])
            s.wire(d["1"], (cx + 23, yr), (cx + 23, yr + 10))
            if right:
                s.gnd(*sw["3"])
            else:
                x, y = sw["3"]
                s.label(x, y, "L_FRAME", 270)

    if right:
        t(12, 172, "FPC コネクタ J2 と直列抵抗（R11〜R20 はすべて 1 kΩ）", bold=True)
        # contact 1 is the outermost core, x = 11.25
        nets = cores[::-1]

        def label(at, net, k):
            y = at[1]
            r = s.place("R_H", f"R{10 + k}", 48, y, "R_1K", hide_value=True)
            s.wire(at, r["1"])
            s.label(28, y, "FPC_" + net)
            s.wire(r["2"], (55, y))
            s.glabel(55, y, net)

        j = connector(s, "J2", 20, 196, nets, label)
        s.gnd(*j["MP"])
    else:
        t(12, 172, "FPC コネクタ J3", bold=True)

        def label(at, net, k):
            s.wire(at, (34, at[1]))
            s.glabel(34, at[1], "L_" + net.replace("LCOL", "COL"))

        j = connector(s, "J3", 20, 196, cores, label)
        x, y = j["MP"]
        s.wire((x, y), (x + 15, y))
        s.label(x + 15, y, "L_FRAME")

    t(150, 176, "基板の穴（めっきなし）", bold=True)
    i = 0
    for part, seats in SEATS.items():
        for x, y in seats:
            i += 1
            seat = f"{x if right else -x:g},{y:g}"
            s.place(
                "MountingHole",
                f"H{i + base}",
                144 + 14 * i,
                184,
                part,
                {"Seat": seat},
            )
    common = [
        "列を High にして行を読む。ダイオードはスイッチ側がアノード、行側がカソード。",
        "SW の 3 番はスイッチの金属枠を固定するランド 4 か所。",
    ]
    s.note(
        150,
        194,
        common
        + (
            [
                "SW5 は USB-C の真上。太い位置決めピンを切り、下に絶縁テープを貼ってから付ける。",
                "R11〜R20 は J2 の直近に置き、FPC から入る静電気と FPC の短絡から U1 を守る。",
                "J2 の n 番は左の J3 の 11 - n 番につながる（pcb/pinmap.toml の fpc）。",
            ]
            if right
            else [
                "左の基板には GND がない。金属枠は L_FRAME にまとめ、どの信号にもつながない。",
                "J3 の n 番は右の J2 の 11 - n 番につながる（pcb/pinmap.toml の fpc）。",
            ]
        ),
        "要点",
    )
    return s


def root_sheet(children):
    s = Sheet("root", "nano.kicad_sch", "シートの一覧", "1", paper="A4")
    s.text(12, 16, "nano v2 有線基板", 2.54, True)
    s.note(
        12,
        22,
        [
            "左右の基板を 1 枚のパネルとして製造し、10 芯の FPC 1 本でつなぐ。",
            "右の基板に USB-C と MCU があり、左の基板はキーとダイオードだけ。",
            "シート間の信号はグローバルラベル、電源は電源シンボルでつなぐ。",
            "端子割り当ては pcb/pinmap.toml、部品は pcb/parts.toml が正。",
            "回路図は kicad/gen_schematic.py で生成する。",
        ],
    )
    for i, c in enumerate(children):
        s.child(c, 14 + 52 * i, 50, 44, 22)
        s.text(14, 84 + 3 * i, f"{c.key}　{c.title}（部品 {len(c.parts)} 個）")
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
    "power": "USB-C、静電気保護、過電流の保護、3.3 V、USB の直列抵抗",
    "mcu": "RP2040、Flash 2 MB、12 MHz 水晶、書き込みとリセットのパッド",
    "right": "PG1316S 24 個、ダイオード 24 個、J2、直列抵抗 10 本",
    "left": "PG1316S 24 個、ダイオード 24 個、J3",
}


def build():
    """Every generated file as {path: text}."""
    children = [power_sheet(), mcu_sheet(), matrix_sheet("R"), matrix_sheet("L")]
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
    print(f"{count} components on 4 sheets")


if __name__ == "__main__":
    main()
