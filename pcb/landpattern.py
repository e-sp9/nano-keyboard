# SPDX-License-Identifier: MIT
"""Read pads back from .kicad_mod files, the project's and KiCad's own."""

import re
from dataclasses import dataclass
from functools import cache
from math import cos, radians, sin
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NANO = ROOT / "kicad" / "lib" / "nano.pretty"
KICAD = (
    Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"),
    Path("/usr/share/kicad/footprints"),
)
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)')


def parse(text):
    """S-expression to nested lists of strings."""
    stack = [[]]
    for quoted, bracket, word in TOKEN.findall(text):
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(word or quoted)
    return stack[0][0]


@dataclass(frozen=True)
class Pad:
    number: str
    kind: str  # smd, thru_hole, np_thru_hole
    x: float  # y counts downward, as in the file
    y: float
    w: float
    h: float
    drill: tuple  # () or (width, height)
    offset: tuple  # copper centre relative to (x, y)
    layers: frozenset

    @property
    def soldered(self):
        """A surface pad that gets solder paste."""
        return self.kind == "smd" and "F.Paste" in self.layers


def find(footprint):
    lib, name = footprint.split(":")
    if lib == "nano":
        return NANO / f"{name}.kicad_mod"
    for base in KICAD:
        path = base / f"{lib}.pretty" / f"{name}.kicad_mod"
        if path.exists():
            return path
    raise FileNotFoundError(footprint)


@cache
def pads(footprint):
    found = []
    for item in parse(find(footprint).read_text()):
        if not isinstance(item, list) or item[0] != "pad":
            continue
        field = {part[0]: part[1:] for part in item[4:] if isinstance(part, list)}
        x, y, *_ = map(float, field["at"])
        w, h = map(float, field["size"])
        drill, offset = [], (0.0, 0.0)
        for v in field.get("drill", []):
            if isinstance(v, list):
                offset = tuple(map(float, v[1:]))
            elif v != "oval":
                drill.append(float(v))
        drill = (drill * 2)[:2] if drill else []
        layers = frozenset(field["layers"])
        found.append(Pad(item[1], item[2], x, y, w, h, tuple(drill), offset, layers))
    return tuple(found)


def place(point, origin, turn=0, back=False):
    """Footprint coordinates to the CAD frame, where +y is the rear edge.

    `turn` is counted anticlockwise as seen from the mounting side. On the back
    the part is seen from below, with the rear edge still up, so x is mirrored.
    """
    a = radians(turn)
    x, y = point[0], -point[1]
    x, y = x * cos(a) - y * sin(a), x * sin(a) + y * cos(a)
    return origin[0] + (-x if back else x), origin[1] + y
