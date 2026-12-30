# SPDX-License-Identifier: MIT
"""Generate the project footprints of the nano v2 wired board.

Drawing sources and the one trimmed land are in pcb/DATASHEETS.md.
Footprints are drawn as seen from the mounting side. KiCad counts Y downward,
so +Y is the front edge of the keyboard for a part on F.Cu.

    python kicad/gen_footprints.py
"""

import itertools
import uuid
from pathlib import Path

OUT = Path(__file__).resolve().parent / "lib" / "nano.pretty"
NS = uuid.UUID("6e616e6f-6670-4472-a166-742d6c616e64")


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


def slot(name, i, num, x, y, dw, dh, ring=0.25, short=0.0):
    """Plated slot. `short` trims the annular ring at the +Y end only.

    The ring is open to solder on the mounting side. On the other side the mask
    covers it up to 0.05 from the hole, because the switch frame and the groove
    of the case lie 0.05 or less above it.
    """
    shift = f" (offset 0 {f(-short / 2)})" if short else ""
    half = (dh - dw) / 2
    pad = (
        f'(pad "{num}" thru_hole oval (at {f(x)} {f(y)}) '
        f"(size {f(dw + 2 * ring)} {f(dh + 2 * ring - short)}) "
        f"(drill oval {f(dw)} {f(dh)}{shift}) "
        f'(layers "*.Cu" "F.Mask") (uuid "{uid(name, "slot", i)}"))'
    )
    hole = line(name, f"mask{i}", "B.Mask", x, y - half, x, y + half, dw + 0.1)
    return [pad, hole]


def footprint(name, descr, datasheet, attr, body, ref_y=-2, val_y=2):
    return "\n".join(
        [
            (
                f'(footprint "{name}" (version 20260206) (generator "pcbnew") '
                f'(generator_version "10.0") (layer "F.Cu")'
            ),
            f'(descr "{descr}")',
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


def pg1316s(usb=False):
    """Kailh CPG1316S01D02 data sheet p.1, land pattern recommendation."""
    n = "Kailh_PG1316S_CPG1316S01D02" + ("_USB" if usb else "")
    body = [
        smd(n, "1", "rect", -2.5, 2.65, 1.55, 2.0),
        smd(n, "2", "rect", 2.5, 2.65, 1.55, 2.0),
        *[
            smd(n, "3", "rect", x, y, 2.0, 2.0, i=i)
            for i, (x, y) in enumerate([(-6.35, -6), (6.35, -6), (-6.35, 6), (6.35, 6)])
        ],
        npth(n, 1, -5.8, 2.75, 1.04),
    ]
    if not usb:
        body.append(npth(n, 0, 5.8, -2.75, 1.24))
    body += box(n, "fab", "F.Fab", -6.75, -6.5, 6.75, 6.5)
    body += box(n, "crt", "F.CrtYd", -7.5, -7.15, 7.5, 7.15, 0.05)
    note = (
        "The 1.20 peg at (5.80, -2.75) is cut off this one switch, because the "
        "USB-C tab slot is there. The 1.00 peg still locates it."
        if usb
        else "Locating holes 1.24 at (5.80, -2.75) and 1.04 at (-5.80, 2.75)."
    )
    return n, footprint(
        n,
        "Kailh PG1316S key switch. Lands 4x 2.0x2.0 at (6.35, 6.00), 2x 1.55x2.00 "
        f"at (2.50, 2.65). {note} No holes in the lands.",
        "https://www.kailhswitch.com/uploads/15927/files/CPG1316S01D02-data-sheet.pdf",
        "smd",
        body,
        -9,
        9,
    )


def pg1316s_usb():
    return pg1316s(usb=True)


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
        # the outer slots end 0.30 from the board edge, so their ring stops 0.20 short of it
        for y, length, short in ((-2.1, 1.8, 0.15), (-6.1, 1.4, 0.0)):
            body += slot(n, i, "SH", x, y, 0.6, length, short=short)
            i += 1
    body += box(n, "cut", "Dwgs.User", -4.62, -6.7, 4.62, -0.9)
    body += box(n, "fab", "F.Fab", -4.47, -6.5, 4.47, 0)
    body += box(n, "crt", "F.CrtYd", -6.5, -7.95, 6.5, 0.5, 0.05)
    return n, footprint(
        n,
        "USB Type-C receptacle sunk 0.80 into the board. Origin at the mouth, which "
        "faces +Y and stands 0.90 outside the board edge. Cut-out 9.24 wide, 6.70 "
        "deep from the mouth. Slots 0.60 x 1.80 at 2.10 and 0.60 x 1.40 at 6.10, "
        "rows 11.24 apart. Ring 0.25, 0.10 at the board edge, masked on the far side.",
        "https://datasheet.lcsc.com/datasheet/pdf/a7b245053bc71f176d30e4c6f44292bc.pdf",
        "smd",
        body,
        -9.5,
        2,
    )


def fpc():
    """Hirose FH34SRJ series catalogue p.3 and p.4, 10 contacts."""
    n = "Hirose_FH34SRJ-10S-0.5SH"
    body = [
        smd(n, str(k), "rect", 2.25 - 0.5 * (k - 1), -1.25, 0.3, 0.8)
        for k in range(1, 11)
    ]
    for i, x in enumerate((-3.25, 3.25)):
        body.append(smd(n, "MP", "rect", x, 1.25, 0.4, 0.8, i=i))
    body += box(n, "fab", "F.Fab", -3.5, -2.0, 3.5, 1.8)
    body += box(n, "crt", "F.CrtYd", -4.0, -2.4, 4.0, 2.3, 0.05)
    # pin 1 mark beside the pad, outside the body
    body.append(line(n, "pin1", "F.SilkS", 2.8, -1.65, 2.8, -0.85, 0.15))
    return n, footprint(
        n,
        "Hirose FH34SRJ-10S-0.5SH(50) FPC connector, 1.0 high, contacts on both "
        "faces. The ribbon enters from +Y and the lid opens at -Y. Pin 1 is at +X.",
        "https://www.hirose.com/product/series/FH34SRJ",
        "smd",
        body,
        -3.6,
        3.6,
    )


def short_pads():
    n = "ShortPads_2x_P1.8mm"
    body = [
        smd(n, "1", "rect", -0.9, 0, 1.2, 1.5, paste=False),
        smd(n, "2", "rect", 0.9, 0, 1.2, 1.5, paste=False),
        *box(n, "crt", "F.CrtYd", -1.75, -1.0, 1.75, 1.0, 0.05),
    ]
    return n, footprint(
        n,
        "Two bare pads 0.60 apart, bridged with tweezers. No part.",
        "pcb/BRINGUP.md",
        "exclude_from_pos_files exclude_from_bom",
        body,
    )


def hole(d, note):
    n = f"Hole_{d:.2f}mm"
    r = d / 2 + 0.25
    return n, footprint(
        n,
        f"Unplated hole {d:.2f}. {note}",
        "docs/v2-architecture.md",
        "exclude_from_pos_files exclude_from_bom",
        [npth(n, 0, 0, 0, d), *box(n, "crt", "F.CrtYd", -r, -r, r, r, 0.05)],
    )


def hole_screw():
    return hole(2.30, "The 2.2 spigot of the M1.6 nut passes through.")


def hole_locate():
    return hole(1.60, "A 1.5 pin of the case locates the board.")


def hole_magnet():
    return hole(1.56, "The 1.5 x 5 closing magnet stands in it.")


MAKERS = (
    pg1316s,
    pg1316s_usb,
    usb_c,
    fpc,
    short_pads,
    hole_screw,
    hole_locate,
    hole_magnet,
)


def build():
    """Every footprint as {path: text}."""
    return {OUT / f"{n}.kicad_mod": t + "\n" for n, t in (make() for make in MAKERS)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for path, text in build().items():
        path.write_text(text)
        print(path.stem)


if __name__ == "__main__":
    main()
