# SPDX-License-Identifier: MIT
"""Generate the five project footprints and the local SW26 variant.

See pcb/HANDOVER_A2.md for sources and the two edge-clearance trims.
Footprints are drawn as seen from the mounting side.

    python kicad/gen_footprints.py
"""

import itertools
import os
import re
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pcb"))
from netlist import kicad_cli

OUT = Path(__file__).resolve().parent / "lib" / "nano.pretty"
NS = uuid.UUID("6e616e6f-6670-4472-a166-742d6c616e64")
DRAFT = "DRAFT, verify against the drawing before layout. "


def uid(*key):
    return str(uuid.uuid5(NS, "/".join(str(k) for k in key)))


def f(v):
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def text(name, kind, value, x, y, layer, hide=False):
    h = " (hide yes)" if hide else ""
    return (
        f'(property "{kind}" "{value}" (at {f(x)} {f(y)} 0) (layer "{layer}"){h} '
        f'(uuid "{uid(name, kind)}") (effects (font (size 1 1) (thickness 0.15))))'
    )


def line(name, i, layer, x1, y1, x2, y2, w=0.1):
    return (
        f"(fp_line (start {f(x1)} {f(y1)}) (end {f(x2)} {f(y2)}) "
        f'(stroke (width {w}) (type solid)) (layer "{layer}") (uuid "{uid(name, "l", i)}"))'
    )


def box(name, tag, layer, x1, y1, x2, y2, w=0.1):
    pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
    return [
        line(name, f"{tag}{i}", layer, *a, *b, w)
        for i, (a, b) in enumerate(itertools.pairwise(pts))
    ]


def smd(name, num, shape, x, y, w, h, paste=True, i=0):
    layers = '"F.Cu" "F.Mask" "F.Paste"' if paste else '"F.Cu" "F.Mask"'
    return (
        f'(pad "{num}" smd {shape} (at {f(x)} {f(y)}) (size {f(w)} {f(h)}) '
        f'(layers {layers}) (uuid "{uid(name, "pad", num, i)}"))'
    )


def npth(name, i, x, y, d):
    return (
        f'(pad "" np_thru_hole circle (at {f(x)} {f(y)}) (size {f(d)} {f(d)}) '
        f'(drill {f(d)}) (layers "*.Cu" "*.Mask") (uuid "{uid(name, "npth", i)}"))'
    )


def slot(name, i, num, x, y, dw, dh, ring=0.25):
    return (
        f'(pad "{num}" thru_hole oval (at {f(x)} {f(y)}) '
        f"(size {f(dw + 2 * ring)} {f(dh + 2 * ring)}) (drill oval {f(dw)} {f(dh)}) "
        f'(layers "*.Cu" "*.Mask") (uuid "{uid(name, "slot", i)}"))'
    )


def footprint(name, descr, datasheet, attr, body, ref_y=-2, val_y=2):
    return "\n".join(
        [
            (
                f'(footprint "{name}" (version 20260206) (generator "pcbnew") '
                f'(generator_version "10.0") (layer "F.Cu")'
            ),
            f'(descr "{DRAFT}{descr}")',
            '(tags "nano")',
            text(name, "Reference", "REF**", 0, ref_y, "F.SilkS"),
            text(name, "Value", name, 0, val_y, "F.Fab"),
            text(name, "Datasheet", datasheet, 0, 0, "F.Fab", hide=True),
            text(name, "Description", descr, 0, 0, "F.Fab", hide=True),
            f"(attr {attr})",
            "(duplicate_pad_numbers_are_jumpers no)",
            *body,
            "(embedded_fonts no)",
            ")",
        ]
    )


def pg1316s():
    """Kailh CPG1316S01D02 data sheet p.1, land pattern recommendation."""
    n = "Kailh_PG1316S_CPG1316S01D02"
    body = [
        smd(n, "1", "rect", -2.5, 2.65, 1.55, 2.0),
        smd(n, "2", "rect", 2.5, 2.65, 1.55, 2.0),
        *[
            smd(n, "3", "rect", x, y, 2.0, 2.0, i=i)
            for i, (x, y) in enumerate([(-6.35, -6), (6.35, -6), (-6.35, 6), (6.35, 6)])
        ],
        npth(n, 0, 5.8, -2.75, 1.25),
        npth(n, 1, -5.8, 2.75, 1.05),
        *box(n, "fab", "F.Fab", -6.75, -6.5, 6.75, 6.5),
        *box(n, "crt", "F.CrtYd", -7.5, -7.15, 7.5, 7.15, 0.05),
    ]
    return n, footprint(
        n,
        "Kailh PG1316S key switch. Lands 4x 2.0x2.0 at (6.35, 6.00), 2x 1.55x2.00 "
        "at (2.50, 2.65), locating holes 1.25 and 1.05. Request NPTH tolerance per HANDOVER_A2. Courtyard is the "
        "board-level frame and lands. No holes in the lands.",
        "https://www.kailhswitch.com/uploads/15927/files/CPG1316S01D02-data-sheet.pdf",
        "smd",
        body,
        -9,
        9,
    )


def usb_c():
    """SHOU HAN TYPE-C 16P CB0.8 073 drawing p.6, recommended PCB layout."""
    n = "USB_C_SHOUHAN_TYPE-C-16P-CB0.8-073"
    leads = {
        "A1": -3.325,
        "B12": -3.075,
        "A4": -2.525,
        "B9": -2.275,
        "B8": -1.75,
        "A5": -1.25,
        "B7": -0.75,
        "A6": -0.25,
        "A7": 0.25,
        "B6": 0.75,
        "A8": 1.25,
        "B5": 1.75,
        "B4": 2.275,
        "A9": 2.525,
        "B1": 3.075,
        "A12": 3.325,
    }
    body = [smd(n, k, "rect", x, -7.35, 0.3, 0.9) for k, x in leads.items()]
    i = 0
    for x in (-5.62, 5.62):
        for y, length in ((-2.1, 1.8), (-6.1, 1.4)):
            body.append(slot(n, i, "SH", x, y, 0.6, length))
            i += 1
    body += box(n, "cut", "Dwgs.User", -4.62, -6.7, 4.62, 0)
    body += box(n, "fab", "F.Fab", -4.47, -6.5, 4.47, 0)
    body += box(n, "crt", "F.CrtYd", -6.5, -7.95, 6.5, 0.5, 0.05)
    return n, footprint(
        n,
        "USB Type-C receptacle sunk 0.80 into the board. Origin on the board edge, "
        "mouth toward +Y. Cut-out 9.24 x 6.70 on Dwgs.User. Leads at 6.90 to 7.80 "
        "from the edge, slots 0.60 x 1.80 at 2.10 and 0.60 x 1.40 at 6.10, rows "
        "11.24 apart. Recommended board thickness is 0.80.",
        "https://datasheet.lcsc.com/datasheet/pdf/a7b245053bc71f176d30e4c6f44292bc.pdf",
        "smd",
        body,
        -9.5,
        2,
    )


def bat_pads():
    n = "BAT_WirePads_4"
    body = [
        smd(n, "1", "rect", 0, -1.6, 2.4, 1.6, paste=False),
        smd(n, "2", "circle", -0.7, 1.6, 1.8, 1.8, paste=False),
        smd(n, "3", "rect", 1.0, 0.6, 1.0, 1.0, paste=False),
        smd(n, "4", "rect", 1.0, 2.0, 1.0, 1.0, paste=False),
        *box(n, "crt", "F.CrtYd", -1.9, -2.7, 1.9, 2.8, 0.05),
    ]
    return n, footprint(
        n,
        "Battery and thermistor lead pads for the back side. 1 BAT+ rectangle "
        "2.4x1.6, 2 BAT- round 1.8, 3 TS square 1.0, 4 NTC- square 1.0 (ground, "
        "the second thermistor lead). Origin at X 78.5, Y 0 of the Step 1 model.",
        "docs/hardware-architecture.md",
        "exclude_from_pos_files exclude_from_bom",
        body,
        -3.6,
        3.8,
    )


def swd_pads():
    n = "SWD_Pads_1x05_P2.54mm"
    body = [
        smd(n, str(i + 1), "circle", 0, 2.54 * (i - 2), 1.3, 1.3, paste=False)
        for i in range(5)
    ]
    # pin 1 mark: a triangle beside pad 1 that points at it, on silk and on the fab layer
    tip, y1 = -0.95, -5.08
    for layer, back, half in [("F.SilkS", -1.35, 0.21), ("F.Fab", -1.75, 0.45)]:
        mark = [(tip, y1), (back, y1 - half), (back, y1 + half), (tip, y1)]
        body += [
            line(n, f"pin1{layer}{i}", layer, *p, *q, 0.12)
            for i, (p, q) in enumerate(itertools.pairwise(mark))
        ]
    body += box(n, "crt", "F.CrtYd", -0.85, -6, 0.85, 6, 0.05)
    return n, footprint(
        n,
        "Five probe pads 1.3 at 2.54 pitch for the back side. 1 SWDIO, 2 SWDCLK, "
        "3 VDD (measure only), 4 GND, 5 RESET. Origin at X 80.5, Y -9.92 of the "
        "Step 1 model, pad 1 toward +Y. A triangle on the silkscreen marks pad 1.",
        "docs/hardware-architecture.md",
        "exclude_from_pos_files exclude_from_bom",
        body,
        -7,
        7,
    )


def hole():
    n = "MountingHole_1.4mm_M1.2"
    body = [
        npth(n, 0, 0, 0, 1.4),
        *box(n, "crt", "F.CrtYd", -0.9, -0.9, 0.9, 0.9, 0.05),
    ]
    return n, footprint(
        n,
        "Clearance hole 1.40 for an M1.2 pan head screw. Head 1.80 on the key "
        "side, boss 3.10 on the back side. Not plated.",
        "docs/hardware-architecture.md",
        "exclude_from_pos_files exclude_from_bom",
        body,
    )


def slide():
    """KiCad 10.0.8 library, CC BY-SA 4.0 with the KiCad exception."""
    name = "SW_SPDT_Shouhan_MSK12C02"
    if "KICAD10_FOOTPRINT_DIR" in os.environ:
        root = Path(os.environ["KICAD10_FOOTPRINT_DIR"])
    else:
        lib = (
            "SharedSupport/footprints"
            if sys.platform == "darwin"
            else "share/kicad/footprints"
        )
        root = Path(kicad_cli()).resolve().parents[1] / lib
    src = (root / "Button_Switch_SMD.pretty" / (name + ".kicad_mod")).read_text()
    pattern = r'(\(pad "SH" smd roundrect\s+\(at -?3.675 )1.1\)(\s+\(size 1.05 )0.7\)'
    modified, count = re.subn(pattern, r"\g<1>1.075)\g<2>0.65)", src)
    assert count == 2
    holes = r"(\(pad \"\" np_thru_hole circle\s+\(at -?1.5 0\)\s+\(size )0.85 0.85\)(\s+\(drill )0.85\)"
    modified, count = re.subn(holes, r"\g<1>1.1 1.1)\g<2>1.1)", modified)
    assert count == 2
    return name + "_Edge", modified.replace(
        '"' + name + '"', '"' + name + '_Edge"'
    ).rstrip()


def build():
    """Every footprint as {path: text}."""
    made = [make() for make in (pg1316s, usb_c, bat_pads, swd_pads, hole, slide)]
    return {OUT / f"{name}.kicad_mod": body + "\n" for name, body in made}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for path, text in build().items():
        path.write_text(text)
        print(path.stem)


if __name__ == "__main__":
    main()
