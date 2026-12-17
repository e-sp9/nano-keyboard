# SPDX-License-Identifier: MIT
"""Draw the module pads with their nets from pcb/pinmap.toml.

Pad positions are read from KiCad's RF_Module:Raytac_MDBT50Q footprint, so the
picture is to scale. The view is the module seen from its shield side, antenna
up, as on p.7 of the Raytac approval sheet.

    python kicad/pin_diagram.py
"""

import os
import re
import sys
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "kicad"))
from gen_schematic import module_nets

OUT = ROOT / "pcb" / "pin_diagram.png"
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
FOOTPRINTS = [
    os.environ.get("KICAD10_FOOTPRINT_DIR", ""),
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints",
    "/usr/share/kicad/footprints",
]
SCALE = 100  # px per mm
COLOURS = {
    "ROW": (38, 110, 190),
    "COL": (20, 140, 110),
    "power": (200, 60, 50),
    "USB": (150, 90, 190),
    "fixed": (210, 140, 20),
    "analog": (190, 70, 130),
    "open": (150, 150, 150),
}


def pads():
    for base in FOOTPRINTS:
        path = Path(base) / "RF_Module.pretty" / "Raytac_MDBT50Q.kicad_mod"
        if base and path.exists():
            text = path.read_text()
            found = re.findall(
                r'\(pad "(\d+)" smd \w+\s+\(at ([-\d.]+) ([-\d.]+)(?: ([-\d.]+))?\)\s+'
                r"\(size ([-\d.]+) ([-\d.]+)\)",
                text,
            )
            out = {}
            for n, x, y, angle, sx, sy in found:
                size = (
                    (float(sy), float(sx))
                    if float(angle or 0) % 180
                    else (float(sx), float(sy))
                )
                out[int(n)] = (float(x), float(y), *size)
            return out
    raise SystemExit("KiCad 10 footprint library not found")


def kind(net):
    if net is None:
        return "open"
    name = net[0]
    if name.startswith(("ROW", "COL")):
        return name[:3]
    if name in ("VDD", "GND", "VBUS_NRF"):
        return "power"
    if name.startswith("USB"):
        return "USB"
    return "analog" if name == "VBAT_SENSE" else "fixed"


def font(size):
    for name in ("DejaVuSans.ttf", "Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def main():
    geometry, nets, names = pads(), module_nets(), PINMAP["pads"]
    assert sorted(geometry) == list(range(1, 62))
    xs = [x for x, *_ in geometry.values()]
    ys = [y for _, y, *_ in geometry.values()]
    margin, top = 7.5, 6.0
    x0, y0 = min(xs) - margin, min(ys) - top
    w = int((max(xs) - min(xs) + 2 * margin) * SCALE)
    h = int((max(ys) - min(ys) + top + 4.2) * SCALE)
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    small, tiny, big = font(22), font(20), font(34)

    def px(x, y):
        return (x - x0) * SCALE, (y - y0) * SCALE

    left, right = min(xs) - 0.9, max(xs) + 0.9
    d.rectangle(
        [px(left, min(ys) - 4.6), px(right, max(ys) + 0.9)],
        outline=(60, 60, 60),
        width=3,
    )
    d.rectangle(
        [px(left + 1.5, min(ys) - 4.2), px(right - 1.5, min(ys) - 2.6)],
        outline=(120, 120, 120),
    )
    d.text(px(-1.2, min(ys) - 3.9), "ANT", fill=(90, 90, 90), font=big)
    d.text((20, 14), "MDBT50Q-1MV2  shield side, antenna up", fill="black", font=big)
    for num, (x, y, sx, sy) in sorted(geometry.items()):
        net = nets[num]
        colour = COLOURS[kind(net)]
        d.rectangle(
            [px(x - sx / 2, y - sy / 2), px(x + sx / 2, y + sy / 2)], fill=colour
        )
        pin = names[str(num)]
        label = f"{num} {pin}" + (f"  {net[0]}" if net and net[0] != pin else "")
        outer = y >= max(ys) - 0.1  # bottom edge row reads downward, inner rows upward
        if not outer and not min(xs) + 2 < x < max(xs) - 2:  # two columns on each side
            edge = min(abs(x - min(xs)), abs(x - max(xs))) < 0.2
            if edge:  # edge pads are labelled outside the outline, inner pads inside
                at, anchor = (
                    ((left - 0.15, y), "rm") if x < 0 else ((right + 0.15, y), "lm")
                )
            elif x < 0:
                at, anchor = (x + sx / 2 + 0.15, y), "lm"
            else:
                at, anchor = (x - sx / 2 - 0.15, y), "rm"
            d.text(px(*at), label, fill=colour, font=small, anchor=anchor)
            continue
        tile = Image.new("RGBA", (460, 30), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((0, 15), label, fill=colour, font=tiny, anchor="lm")
        turned = tile.rotate(-90 if outer else 90, expand=True)
        cx, cy = px(x, y)
        gap = int(sy / 2 * SCALE) + 8
        im.paste(
            turned,
            (int(cx - 15), int(cy + gap if outer else cy - gap - turned.height)),
            turned,
        )
    im.save(OUT)
    print(OUT.relative_to(ROOT), im.size)


if __name__ == "__main__":
    main()
