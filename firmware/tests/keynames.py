# SPDX-License-Identifier: MIT
"""The values the devicetree compiler writes for the binding parameters the
generator uses (firmware/keymap/gen_keymap.py), from the pinned ZMK headers."""

import re

import gen_keymap as g

# ZMK key names the generator uses -> (page << 16 | usage), keys.h of ZMK 603bc3c
NAMED = {
    "TAB": 0x7002B, "ESC": 0x70029, "BSPC": 0x7002A, "DEL": 0x7004C, "RET": 0x70028,
    "SPACE": 0x7002C, "LCTRL": 0x700E0, "LSHFT": 0x700E1, "LALT": 0x700E2, "LGUI": 0x700E3,
    "RCTRL": 0x700E4, "RSHFT": 0x700E5, "RALT": 0x700E6, "RGUI": 0x700E7, "LEFT": 0x70050,
    "DOWN": 0x70051, "UP": 0x70052, "RIGHT": 0x7004F, "HOME": 0x7004A, "END": 0x7004D,
    "PG_UP": 0x7004B, "PG_DN": 0x7004E, "C_MUTE": 0xC00E2, "C_VOL_DN": 0xC00EA,
    "C_VOL_UP": 0xC00E9, "C_BRI_DN": 0xC0070, "C_BRI_UP": 0xC006F, "C_PREV": 0xC00B6,
    "C_PLAY_PAUSE": 0xC00CD, "C_NEXT": 0xC00B5, "INT1": 0x70087, "INT3": 0x70089,
    "NON_US_HASH": 0x70032, "LANG1": 0x70090, "LANG2": 0x70091,
}  # fmt: skip
NAMED.update({f"F{i}": 0x70039 + i for i in range(1, 13)})
NAMED.update({c: 0x70004 + i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")})
NAMED.update({f"N{d}": 0x7001E + (d - 1) % 10 for d in range(10)})
for code, use in g.ZMK_USAGE.items():
    NAMED.setdefault(code, 0x70000 | use)
NAMED.update({"COMMA": 0x70036, "DOT": 0x70037, "FSLH": 0x70038})
for code, base in g.SHIFTED.items():
    NAMED[code] = 0x2000000 | NAMED[base]
LAYER_PARAM = {name: i for i, name in enumerate(g.LAYERS)}
BT = {"BT_SEL": 3}  # dt-bindings/zmk/bt.h; BT_CLR is "BT_CLR_CMD 0"
OUT = {"OUT_TOG": 0, "OUT_USB": 1, "OUT_BLE": 2}  # dt-bindings/zmk/outputs.h
# dt-bindings/zmk/modifiers.h: LC(code) is (MOD_LCTL << 24 | code), and so on
MODIFIER = {
    "LC": 0x01, "LS": 0x02, "LA": 0x04, "LG": 0x08,
    "RC": 0x10, "RS": 0x20, "RA": 0x40, "RG": 0x80,
}  # fmt: skip


def param(word):
    """A binding parameter as the devicetree compiler writes it. The modifier
    functions nest and OR their bits into the top byte, as modifiers.h does."""
    if m := re.fullmatch(r"([LR][CSAG])\((.*)\)", word):
        return (MODIFIER[m[1]] << 24) | param(m[2])
    for table in (NAMED, LAYER_PARAM, BT, OUT):
        if word in table:
            return table[word]
    return int(word, 0)


def compiled(binding):
    name, *words = binding.replace("BT_CLR", "0 0").split()
    return name[1:], tuple(param(w) for w in words)
