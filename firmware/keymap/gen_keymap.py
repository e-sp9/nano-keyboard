# SPDX-License-Identifier: MIT
"""The nano keymap, and the files generated from it.

    firmware/boards/e-sp9/nano/nano.keymap   the keymap for ZMK
    firmware/keymap/keymap.html              the keymap as a figure

    python firmware/keymap/gen_keymap.py

The layers are written for a host set to the US (ANSI) layout. For a host set
to the Japanese (JIS) layout, the Adjust layer toggles US-on-JIS mode: JIS_BASE
and JIS_LOWER, generated from US_BASE and US_LOWER, send the JIS key for each
US character (JIS_OF), so every key types what its US label says.

英数 and かな are the D+F and J+K combos. They send HID LANG2 and LANG1: macOS
and iPadOS read them as the JIS 英数 and かな keys, and Android maps them to
KEYCODE_EISU and KEYCODE_KANA (Linux KEY_HANJA / KEY_HANGEUL,
frameworks/base/data/keyboards/Generic.kl).
"""

import html
import re
from pathlib import Path

import host_layouts

# ---------------------------------------------------------------------------
# The macro keys at the two ends of the bottom row: MACRO1 is row 3, column 0
# and MACRO2 row 3, column 11. Edit this table only, then run this script and
# rebuild (firmware/README.md, キーマップ).
#
#   binding  any ZMK binding, for example "&kp LC(LA(SPACE))" (Ctrl+Opt+Space,
#            a shortcut a dictation app can be set to listen for) or "&my_macro"
#   label    the text on the figure
#   dts      devicetree for a behavior the binding uses, placed in the keymap's
#            behaviors node. A ZMK macro that sends Cmd+Space:
#                my_macro: my_macro {
#                    compatible = "zmk,behavior-macro";
#                    #binding-cells = <0>;
#                    bindings = <&kp LG(SPACE)>;
#                };
#
# Both start as &none, so a corner key pressed by mistake does nothing. On a
# JIS host the binding is sent as written; a macro that types symbols uses the
# US key for them.
MACROS = {
    "MACRO1": {"binding": "&none", "label": "", "dts": ""},
    "MACRO2": {"binding": "&none", "label": "", "dts": ""},
}
# ---------------------------------------------------------------------------

# Both Space keys: tap for Space, hold for a layer (firmware/README.md, Space の
# 長押し). ZMK app/src/behaviors/behavior_hold_tap.c:
#   balanced         hold once another key is pressed and released inside the
#                    hold, or at tapping-term-ms; a roll (Space released first)
#                    stays Space
#   tapping-term-ms  200: the timer turns a Space held alone into the layer at
#                    0.2 s, and the layer is on from then
#   quick-tap-ms     150: Space pressed again less than 0.15 s after the press
#                    of its own tap, with no other key between, stays Space, so
#                    holding it repeats Space, past 0.2 s too
# retro-tap is not set. With it, a hold decided by the timer leaves the layer
# off until another key comes and types Space on its own release; when both
# Spaces were held and let go without another key, the Space pressed second
# typed a Space if it was released first (two of the four orders). Without it,
# a hold past 0.2 s types nothing, whichever Space is released first, unless
# quick-tap made it Space. Released at exactly 0.2 s, a Space is a tap or a
# hold depending on whether the release or the timer is handled first.
# require-prior-idle-ms is not set: it would turn Space pressed soon after a
# letter into a tap, so Lower and Raise could not be held right after typing.
SPACE_HOLD_TAP = {
    "flavor": "balanced",
    "tapping-term-ms": 200,
    "quick-tap-ms": 150,
}

# 英数 and かな, on the two base layers only (LalaPad Gen2, KobitoKey).
COMBOS = (
    ("eisu", ("D", "F"), "&kp LANG2"),
    ("kana", ("J", "K"), "&kp LANG1"),
)
COMBO_TIMEOUT_MS = 50

ROOT = Path(__file__).resolve().parents[2]
KEYMAP = ROOT / "firmware" / "boards" / "e-sp9" / "nano" / "nano.keymap"
HTML = ROOT / "firmware" / "keymap" / "keymap.html"
ROWS, COLS = 4, 12

# Layer order is priority: JIS_BASE overlays US_BASE, and every upper layer
# lies over both. ADJUST is on while Lower and Raise are both held.
LAYERS = ("US_BASE", "JIS_BASE", "US_LOWER", "JIS_LOWER", "RAISE", "ADJUST")

# token: (ZMK binding, label, kind). kind picks the colour in the figure, and
# modifier and layer keys stay transparent on the upper layers.
KEYS = {
    "_": ("&trans", "", "trans"),
    "TAB": ("&kp TAB", "Tab", "edit"),
    "ESC": ("&kp ESC", "Esc", "edit"),
    "BSPC": ("&kp BSPC", "Bksp", "edit"),
    "DEL": ("&kp DEL", "Del", "edit"),
    "RET": ("&kp RET", "Enter", "edit"),
    "CTRL": ("&kp LCTRL", "Ctrl", "mod"),
    "OPT": ("&kp LALT", "Opt", "mod"),
    "ROPT": ("&kp RALT", "Opt", "mod"),
    "CMD": ("&kp LGUI", "Cmd", "mod"),
    "RCMD": ("&kp RGUI", "Cmd", "mod"),
    "SHIFT": ("&kp LSHFT", "Shift", "mod"),
    "RSHIFT": ("&kp RSHFT", "Shift", "mod"),
    "LSPC": ("&lt_spc US_LOWER SPACE", "Space\n長押し Lower", "layer"),
    "RSPC": ("&lt_spc RAISE SPACE", "Space\n長押し Raise", "layer"),
    "LEFT": ("&kp LEFT", "←", "nav"),
    "DOWN": ("&kp DOWN", "↓", "nav"),
    "UP": ("&kp UP", "↑", "nav"),
    "RIGHT": ("&kp RIGHT", "→", "nav"),
    "HOME": ("&kp HOME", "Home", "nav"),
    "END": ("&kp END", "End", "nav"),
    "PGUP": ("&kp PG_UP", "PgUp", "nav"),
    "PGDN": ("&kp PG_DN", "PgDn", "nav"),
    "MUTE": ("&kp C_MUTE", "Mute", "media"),
    "VOLDN": ("&kp C_VOL_DN", "Vol−", "media"),
    "VOLUP": ("&kp C_VOL_UP", "Vol+", "media"),
    "BRIDN": ("&kp C_BRI_DN", "Bri−", "media"),
    "BRIUP": ("&kp C_BRI_UP", "Bri+", "media"),
    "PREV": ("&kp C_PREV", "⏮", "media"),
    "PLAY": ("&kp C_PLAY_PAUSE", "⏯", "media"),
    "NEXT": ("&kp C_NEXT", "⏭", "media"),
    "BT_CLR": ("&bt BT_CLR", "接続先の\nペア消去", "system"),
    "OUT_USB": ("&out OUT_USB", "USB へ", "system"),
    "OUT_BLE": ("&out OUT_BLE", "BT へ", "system"),
    "OUT_TOG": ("&out OUT_TOG", "USB⇔BT", "system"),
    "JIS_TOG": ("&tog JIS_BASE", "US⇔JIS\nホスト\n配列", "host"),
    # &bootloader and &sys_reset act on the half whose key was pressed
    # (behavior_reset.c, locality event source). The left half holds the layer
    # state, so only its reset brings US mode back.
    "BOOT_L": ("&bootloader", "左を\n書き込み\nモード", "system"),
    "BOOT_R": ("&bootloader", "右を\n書き込み\nモード", "system"),
    "RESET_L": ("&sys_reset", "左を\n再起動", "system"),
    "RESET_R": ("&sys_reset", "右を\n再起動", "system"),
}
for token, spec in MACROS.items():
    KEYS[token] = (spec["binding"], spec["label"] or "マクロ\n（空き）", "macro")
# Profiles 0-4 (CONFIG_BT_MAX_CONN gives ZMK five). Names are the owner's hosts.
HOSTS = ("Mac", "iPad", "Z Fold", "スマホ", "予備")
for i, name in enumerate(HOSTS):
    KEYS[f"BT{i}"] = (f"&bt BT_SEL {i}", f"BT {i}\n{name}", "system")

# Character keys: token -> ZMK key code. The US host types the label.
CHARS = {
    ";": "SEMI",
    "'": "SQT",
    ",": "COMMA",
    ".": "DOT",
    "/": "FSLH",
    "-": "MINUS",
    "=": "EQUAL",
    "[": "LBKT",
    "]": "RBKT",
    "\\": "BSLH",
    "`": "GRAVE",
    "!": "EXCL",
    "@": "AT",
    "#": "HASH",
    "$": "DOLLAR",
    "%": "PRCNT",
    "^": "CARET",
    "&": "AMPS",
    "*": "STAR",
    "(": "LPAR",
    ")": "RPAR",
    "UNDER": "UNDER",
    "+": "PLUS",
    "{": "LBRC",
    "}": "RBRC",
    "|": "PIPE",
}
for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    CHARS[c] = c
for d in range(10):
    CHARS[str(d)] = f"N{d}"
for token, code in CHARS.items():
    KEYS[token] = (f"&kp {code}", "_" if token == "UNDER" else token, "char")
for f in range(1, 13):
    KEYS[f"F{f}"] = (f"&kp F{f}", f"F{f}", "nav")

# What a ZMK key code types on a US host: (without Shift, with Shift). A code
# that carries Shift itself (AT is LS(N2)) types the second either way.
US_KEYS = {
    "N1": "1!",
    "N2": "2@",
    "N3": "3#",
    "N4": "4$",
    "N5": "5%",
    "N6": "6^",
    "N7": "7&",
    "N8": "8*",
    "N9": "9(",
    "N0": "0)",
    "MINUS": "-_",
    "EQUAL": "=+",
    "LBKT": "[{",
    "RBKT": "]}",
    "BSLH": "\\|",
    "SEMI": ";:",
    "SQT": "'\"",
    "GRAVE": "`~",
    "COMMA": ",<",
    "DOT": ".>",
    "FSLH": "/?",
}
SHIFTED = {
    "EXCL": "N1",
    "AT": "N2",
    "HASH": "N3",
    "DOLLAR": "N4",
    "PRCNT": "N5",
    "CARET": "N6",
    "AMPS": "N7",
    "STAR": "N8",
    "LPAR": "N9",
    "RPAR": "N0",
    "UNDER": "MINUS",
    "PLUS": "EQUAL",
    "LBRC": "LBKT",
    "RBRC": "RBKT",
    "PIPE": "BSLH",
}

# The 22 characters a JIS host types from a different key, or with a different
# Shift, than a US host: (ZMK key code, Shift) that types each on a JIS host
# (firmware/keymap/host_layouts.py has the sources). Every other character is
# on the same key on both. ] and } use NON_US_HASH (0x32), the usage of the JIS
# む key next to Enter; Windows and macOS read 0x31 as the same key. \ uses the
# ¥ key (INT3): Windows types a backslash, macOS types ¥ unless the Japanese
# input source is set to type a backslash with it.
JIS_OF = {
    "@": ("LBKT", False),
    "^": ("EQUAL", False),
    "&": ("N6", True),
    "*": ("SQT", True),
    "(": ("N8", True),
    ")": ("N9", True),
    "-": ("MINUS", False),
    "_": ("INT1", True),
    "=": ("MINUS", True),
    "+": ("SEMI", True),
    "[": ("RBKT", False),
    "{": ("RBKT", True),
    "]": ("NON_US_HASH", False),
    "}": ("NON_US_HASH", True),
    "\\": ("INT3", False),
    "|": ("INT3", True),
    ";": ("SEMI", False),
    ":": ("SQT", False),
    "'": ("N7", True),
    '"': ("N2", True),
    "`": ("LBKT", True),
    "~": ("EQUAL", True),
}

BASE = """
    TAB    Q   W E   R   T      Y    U    I    O    P    BSPC
    CTRL   A   S D   F   G      H    J    K    L    ;    RET
    SHIFT  Z   X C   V   B      N    M    ,    .    /    RSHIFT
    MACRO1 ESC ` OPT CMD LSPC   RSPC RCMD ROPT '    -    MACRO2
"""
LOWER = """
    `  1     2 3 4 5    6 7 8 9 0  DEL
    _  !     @ # $ %    ^ & * ( )  _
    _  UNDER + { } |    - = [ ] \\ _
    _  _     _ _ _ _    _ _ _ _ _  _
"""
RAISE = """
    _ F1    F2    F3   F4    F5       F6   F7   F8   F9    F10 _
    _ F11   F12   PREV PLAY  NEXT     LEFT DOWN UP   RIGHT _   _
    _ BRIDN BRIUP MUTE VOLDN VOLUP    HOME PGDN PGUP END   _   _
    _ _     _     _    _     _        _    _    _    _     _   _
"""
ADJUST = """
    BOOT_L BT0     BT1 BT2 BT3 BT4    _       _       _       _       RESET_R BOOT_R
    _      RESET_L _   _   _   _      OUT_USB OUT_BLE OUT_TOG JIS_TOG _       _
    _      BT_CLR  _   _   _   _      _       _       _       _       _       _
    _      _       _   _   _   _      _       _       _       _       _       _
"""
KEEP_THROUGH = {"mod", "layer"}


def grid(text):
    rows = [line.split() for line in text.strip().splitlines()]
    assert len(rows) == ROWS and all(len(r) == COLS for r in rows), rows
    for row in rows:
        for token in row:
            assert token in KEYS, token
    return rows


def position(token):
    """Key position on the base layer (the index in the keymap and in the
    matrix transform)."""
    rows = grid(BASE)
    found = [
        r * COLS + c for r in range(ROWS) for c in range(COLS) if rows[r][c] == token
    ]
    assert len(found) == 1, (token, found)
    return found[0]


def us_chars(code):
    """Characters a US host types for a ZMK key code: (without Shift, with Shift)."""
    if code in SHIFTED:
        c = US_KEYS[SHIFTED[code]][1]
        return c, c
    if code in US_KEYS:
        return tuple(US_KEYS[code])
    return None


def kp(code, shift):
    return f"&kp LS({code})" if shift else f"&kp {code}"


# The behavior that taps a key without the held Shift (firmware/src/
# behavior_unshifted_tap.c). The mod-morphs keep Shift (keep-mods), so ZMK's
# one global modifier mask is never left set while a key is held; only the
# three characters a JIS host types without Shift (@, ^ and :) take Shift away,
# for the press of their own key only.
UNSHIFTED_TAP = "unshifted_tap"


def shifted_binding(code, shift):
    """The binding a mod-morph sends while Shift is held: the held Shift types
    the shifted character, and a key that must go without Shift is tapped
    without it."""
    return f"&kp {code}" if shift else f"&{UNSHIFTED_TAP} {code}"


def jis_key(char):
    if char in JIS_OF:
        return JIS_OF[char]
    for code, pair in US_KEYS.items():
        if char in pair:
            return code, pair.index(char) == 1
    raise KeyError(char)


# One mod-morph per layer and key. behavior_mod_morph.c keeps one pressed
# binding in each instance: while one key holds it, a second key on the same
# instance is refused (-ENOTSUP, "Can't press the same mod-morph twice") and
# types nothing, and the first release ends both. JIS_LOWER's ` and - (0 and
# 30) are also on JIS_BASE (38 and 46), which shows through JIS_LOWER's bottom
# row, so each layer has mod-morphs of its own.
MORPH_PREFIX = {"JIS_BASE": "jis_", "JIS_LOWER": "jis_lower_"}


def morph_name(code, layer="JIS_BASE"):
    return MORPH_PREFIX[layer] + code.lower()


def jis_binding(token, layer="JIS_BASE"):
    """The JIS_BASE or JIS_LOWER binding for a key of US_BASE or US_LOWER, and the
    mod-morph it needs: (binding, None), or (binding, (name, normal, shifted)).
    None for a key the JIS host types the same way as the US host."""
    binding = KEYS[token][0]
    if not binding.startswith("&kp "):
        return None
    code = binding.split()[1]
    chars = us_chars(code)
    if chars is None:
        return None
    (k0, s0), (k1, s1) = jis_key(chars[0]), jis_key(chars[1])
    if k0 == k1 and s1:
        # one JIS key, and Shift gives the second character as on the US host
        same = (k0, s0) == ((SHIFTED[code], True) if code in SHIFTED else (code, False))
        return None if same else (kp(k0, s0), None)
    # Shift changes the key, or must be taken away: mod-morph on Shift
    name = morph_name(code, layer)
    return f"&{name}", (name, kp(k0, s0), shifted_binding(k1, s1))


def layers():
    base, lower = grid(BASE), grid(LOWER)
    out = {"US_BASE": base, "US_LOWER": lower}
    out["RAISE"], out["ADJUST"] = grid(RAISE), grid(ADJUST)
    for name in ("US_LOWER", "RAISE", "ADJUST"):
        for r in range(ROWS):
            for c in range(COLS):
                if KEYS[base[r][c]][2] in KEEP_THROUGH:
                    assert out[name][r][c] == "_", (name, r, c, out[name][r][c])
    return out


def bindings():
    """Layer -> 48 bindings, and the mod-morphs the JIS layers use. Each
    mod-morph is on one key only (MORPH_PREFIX); a key code that comes twice
    in one layer gets a mod-morph per position."""
    rows = layers()
    morphs = {}
    where = {}  # mod-morph -> its position
    out = {}
    for name in LAYERS:
        if name.startswith("JIS_"):
            layer = []
            for i, token in enumerate(flat(rows[name.replace("JIS_", "US_")])):
                jis = jis_binding(token, name)
                if token == "LSPC":
                    layer.append("&lt_spc JIS_LOWER SPACE")
                elif jis is None:
                    layer.append("&trans" if name == "JIS_BASE" else KEYS[token][0])
                elif jis[1] is None:
                    layer.append(jis[0])
                else:
                    morph, normal, shifted = jis[1]
                    if where.setdefault(morph, i) != i:
                        morph = f"{morph}_p{i}"
                        where[morph] = i
                    morphs[morph] = (normal, shifted)
                    layer.append(f"&{morph}")
            out[name] = layer
        else:
            out[name] = [KEYS[t][0] for t in flat(rows[name])]
    used = {}
    for layer in out.values():
        for i, binding in enumerate(layer):
            if binding[1:] in morphs:
                used.setdefault(binding[1:], set()).add(i)
    assert all(len(p) == 1 for p in used.values()), used
    return out, morphs


def behaviors_dts(morphs):
    ht = SPACE_HOLD_TAP
    lines = [
        "        lt_spc: lt_spc {",
        '            compatible = "zmk,behavior-hold-tap";',
        '            display-name = "Space Layer-Tap";',
        "            #binding-cells = <2>;",
        f'            flavor = "{ht["flavor"]}";',
        f"            tapping-term-ms = <{ht['tapping-term-ms']}>;",
        f"            quick-tap-ms = <{ht['quick-tap-ms']}>;",
    ]
    if ht.get("require-prior-idle-ms") is not None:
        lines.append(
            f"            require-prior-idle-ms = <{ht['require-prior-idle-ms']}>;"
        )
    if ht.get("retro-tap"):
        lines.append("            retro-tap;")
    lines += ["            bindings = <&mo>, <&kp>;", "        };"]
    if any(f"&{UNSHIFTED_TAP} " in shifted for _, shifted in morphs.values()):
        lines += [
            "",
            f"        {UNSHIFTED_TAP}: {UNSHIFTED_TAP} {{",
            '            compatible = "e-sp9,behavior-unshifted-tap";',
            "            #binding-cells = <1>;",
            "        };",
        ]
    for name, (normal, shifted) in sorted(morphs.items()):
        lines += [
            "",
            f"        {name}: {name} {{",
            '            compatible = "zmk,behavior-mod-morph";',
            "            #binding-cells = <0>;",
            f"            bindings = <{normal}>, <{shifted}>;",
            "            mods = <(MOD_LSFT|MOD_RSFT)>;",
            "            keep-mods = <(MOD_LSFT|MOD_RSFT)>;",
            "        };",
        ]
    for spec in MACROS.values():
        if spec["dts"].strip():
            lines.append("")
            lines += [
                "        " + line.strip() for line in spec["dts"].strip().splitlines()
            ]
    return "\n".join(lines)


def combos_dts():
    blocks = []
    for name, keys, binding in COMBOS:
        positions = " ".join(str(position(k)) for k in keys)
        blocks.append(
            f"        {name} {{\n"
            f"            timeout-ms = <{COMBO_TIMEOUT_MS}>;\n"
            f"            key-positions = <{positions}>;\n"
            f"            bindings = <{binding}>;\n"
            f"            layers = <US_BASE JIS_BASE>;\n"
            f"        }};"
        )
    return "\n\n".join(blocks)


def layer_dts(name, flat):
    width = [max(len(flat[r * COLS + c]) for r in range(ROWS)) for c in range(COLS)]
    lines = []
    for r in range(ROWS):
        cells = [flat[r * COLS + c].ljust(width[c]) for c in range(COLS)]
        lines.append(
            f"                {' '.join(cells[:6])}   {' '.join(cells[6:])}".rstrip()
        )
    return (
        f"        {name.lower()} {{\n"
        f'            display-name = "{name}";\n'
        f"            bindings = <\n"
        + "\n".join(lines)
        + "\n            >;\n        };"
    )


def keymap():
    flat, morphs = bindings()
    defines = "\n".join(f"#define {name} {i}" for i, name in enumerate(LAYERS))
    body = "\n\n".join(layer_dts(name, flat[name]) for name in LAYERS)
    return f"""/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Generated by firmware/keymap/gen_keymap.py. Do not edit.
 * The figure is firmware/keymap/keymap.html.
 */

#include <behaviors.dtsi>
#include <dt-bindings/zmk/bt.h>
#include <dt-bindings/zmk/keys.h>
#include <dt-bindings/zmk/outputs.h>

{defines}

/ {{
    behaviors {{
{behaviors_dts(morphs)}
    }};

    combos {{
        compatible = "zmk,combos";

{combos_dts()}
    }};

    conditional_layers {{
        compatible = "zmk,conditional-layers";

        adjust_us {{
            if-layers = <US_LOWER RAISE>;
            then-layer = <ADJUST>;
        }};

        adjust_jis {{
            if-layers = <JIS_LOWER RAISE>;
            then-layer = <ADJUST>;
        }};
    }};

    keymap {{
        compatible = "zmk,keymap";

{body}
    }};
}};
"""


# --- figure ----------------------------------------------------------------

CSS = """
:root { --gap: 4px; font-family: "Hiragino Sans", "Noto Sans JP", system-ui, sans-serif; }
* { box-sizing: border-box; }
body { margin: 0 auto; padding: 24px; color: #1d1d1f; background: #fafafa; line-height: 1.6; max-width: 980px; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 18px; margin: 36px 0 6px; border-top: 1px solid #d2d2d7; padding-top: 16px; }
h3 { font-size: 15px; margin: 20px 0 6px; }
p { margin: 6px 0; max-width: 62em; overflow-wrap: anywhere; }
code { font-family: ui-monospace, Menlo, monospace; font-size: 12px; background: #eef0f3; padding: 0 3px; border-radius: 3px; overflow-wrap: anywhere; }
.note { color: #6e6e73; font-size: 13px; }
.board { display: flex; flex-wrap: wrap; gap: 12px 28px; margin: 8px 0 4px; }
.half { flex: 0 1 344px; min-width: 0; display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: var(--gap); }
.k { aspect-ratio: 1 / 1; min-width: 0; border-radius: 6px; border: 1px solid #c7c7cc; background: #fff; display: flex; align-items: center; justify-content: center; text-align: center; font-size: 12px; white-space: pre-line; line-height: 1.2; overflow: hidden; overflow-wrap: anywhere; }
.k.mod { background: #dbe8ff; border-color: #8fb0ea; font-weight: 600; }
.k.layer { background: #e4dcff; border-color: #a596e0; font-size: 11px; }
.k.edit { background: #eef0f3; }
.k.nav, .k.media { background: #e3f4ea; border-color: #93c9a8; }
.k.system { background: #fde7e7; border-color: #e59a9a; font-size: 11px; }
.k.host { background: #ffe3c2; border-color: #e7a865; font-size: 11px; font-weight: 600; }
.k.macro { background: #fff6cc; border-color: #d9bd4a; font-size: 11px; }
.k.jis { background: #ffd9e6; border-color: #e07aa0; font-weight: 600; }
.k.combo { box-shadow: inset 0 -4px 0 #e7a865; }
.k.trans { background: transparent; border-style: dashed; color: #aeaeb2; }
.legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 12px; margin: 8px 0; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend i { width: 14px; height: 14px; border-radius: 3px; border: 1px solid #c7c7cc; display: inline-block; }
table { border-collapse: collapse; margin: 8px 0; font-size: 13px; }
th, td { border: 1px solid #d2d2d7; padding: 3px 8px; text-align: left; vertical-align: top; }
th { background: #f0f0f3; }
td.c { text-align: center; font-family: ui-monospace, Menlo, monospace; font-size: 14px; }
td:first-child, td code { white-space: nowrap; }
.wide { overflow-x: auto; max-width: 100%; }
@media (max-width: 720px) {
  body { padding: 16px 12px; }
  .wide table, .wide tbody, .wide tr, .wide td { display: block; width: 100%; }
  .wide tr:first-child { display: none; }
  .wide tr { border: 1px solid #d2d2d7; border-radius: 6px; margin: 0 0 8px; padding: 4px 8px; background: #fff; }
  .wide td { border: 0; padding: 2px 0; }
  .wide td::before { content: attr(data-label); display: block; font-size: 11px; font-weight: 600; color: #6e6e73; font-family: "Hiragino Sans", "Noto Sans JP", system-ui, sans-serif; }
  .wide td.c { text-align: left; }
  td:first-child, td code { white-space: normal; }
}
@media (max-width: 480px) {
  .k { font-size: 10px; border-radius: 5px; }
  .k.layer, .k.system, .k.host, .k.macro { font-size: 9px; }
}
"""


# The layers ZMK looks through for a key, top first, while each state of the
# figure is held (keymap.c takes the highest active layer whose binding is not
# &trans). In JIS mode JIS_BASE and JIS_LOWER lie over the US layers they stand
# for and type the same characters, so the figure shows the US tokens.
STACKS = {
    "Base": ("US_BASE",),
    "Lower": ("US_LOWER", "US_BASE"),
    "Raise": ("RAISE", "US_BASE"),
    "Adjust": ("ADJUST", "RAISE", "US_LOWER", "US_BASE"),
}


def shown(context):
    """48 (token, through): the token a key acts as while the context is held,
    and whether the top layer is transparent there."""
    rows = layers()
    stack = [flat(rows[name]) for name in STACKS[context]]
    out = []
    for i in range(ROWS * COLS):
        token = next((layer[i] for layer in stack if layer[i] != "_"), "_")
        out.append((token, stack[0][i] == "_"))
    return out


def board(context, mode, kinds=None):
    """The 48 keys of a context. A transparent key shows the key it acts as,
    dashed."""
    keys = shown(context)
    halves = []
    for lo, hi in ((0, 6), (6, COLS)):
        cells = []
        for r in range(ROWS):
            for c in range(lo, hi):
                i = r * COLS + c
                token, through = keys[i]
                _, label, kind = KEYS[token]
                if through:
                    kind = "trans"
                if kinds and i in kinds:
                    kind = kinds[i]
                cells.append(
                    f'<div class="k {kind}" data-pos="{i}">{html.escape(label)}</div>'
                )
        halves.append('<div class="half">' + "".join(cells) + "</div>")
    return (
        f'<div class="board" data-context="{context}" data-mode="{mode}">'
        + "".join(halves)
        + "</div>"
    )


def flat(rows):
    return [t for row in rows for t in row]


def us_reach():
    """Character -> the ways to type it from the base and Lower layers, without
    Shift first. A key whose character Shift does not change is listed once."""
    rows = layers()
    reach = {}
    for layer, shift in (
        ("Base", False),
        ("Base", True),
        ("Lower", False),
        ("Lower", True),
    ):
        for token in flat(rows["US_BASE" if layer == "Base" else "US_LOWER"]):
            binding = KEYS[token][0]
            chars = (
                us_chars(binding.split()[-1]) if binding.startswith("&kp ") else None
            )
            if chars is None or (shift and chars[0] == chars[1]):
                continue
            way = ("Lower + " if layer == "Lower" else "") + (
                "Shift + " if shift else ""
            )
            ways = reach.setdefault(chars[shift], [])
            if way + KEYS[token][1] not in ways:
                ways.append(way + KEYS[token][1])
    return reach


def symbol_rows():
    reach = us_reach()
    out = []
    for char, (code, shift) in JIS_OF.items():
        ways = reach[char]
        us = jis_us_key(char)
        jis = HID_NAMES[code] + (" + Shift" if shift else "")
        usage = ZMK_USAGE[code]
        hosts = {
            name: table[usage][shift] for name, table in host_layouts.JIS_HOSTS.items()
        }
        out.append((char, " / ".join(ways[:2]), us, jis, hosts))
    return out


def jis_us_key(char):
    for code, pair in US_KEYS.items():
        if char in pair:
            return HID_NAMES[code] + (" + Shift" if pair.index(char) else "")
    raise KeyError(char)


ZMK_USAGE = {
    "N2": 0x1F,
    "N6": 0x23,
    "N7": 0x24,
    "N8": 0x25,
    "N9": 0x26,
    "N0": 0x27,
    "MINUS": 0x2D,
    "EQUAL": 0x2E,
    "LBKT": 0x2F,
    "RBKT": 0x30,
    "BSLH": 0x31,
    "NON_US_HASH": 0x32,
    "SEMI": 0x33,
    "SQT": 0x34,
    "GRAVE": 0x35,
    "INT1": 0x87,
    "INT3": 0x89,
}
HID_NAMES = {code: f"{code} (0x{usage:02X})" for code, usage in ZMK_USAGE.items()}
HID_NAMES.update(
    {
        "N1": "N1",
        "N3": "N3",
        "N4": "N4",
        "N5": "N5",
        "COMMA": "COMMA",
        "DOT": "DOT",
        "FSLH": "FSLH",
    }
)


def esc(text):
    return html.escape(text, quote=False)


def para(*sentences, note=False):
    cls = ' class="note"' if note else ""
    return f"<p{cls}>{''.join(sentences)}</p>"


def table(head, rows):
    """A table; on a narrow screen each row becomes a card, and data-label puts
    the column name above each cell."""
    th = "".join(f"<th>{h}</th>" for h in head)
    labels = [html.escape(html.unescape(re.sub(r"<[^>]+>", "", h))) for h in head]

    def cell(c, label):
        if c.startswith("<td"):
            return c.replace("<td", f'<td data-label="{label}"', 1)
        return f'<td data-label="{label}">{c}</td>'

    body = "".join(
        "<tr>"
        + "".join(cell(c, label) for c, label in zip(row, labels, strict=True))
        + "</tr>"
        for row in rows
    )
    return f'<div class="wide"><table><tr>{th}</tr>{body}</table></div>'


def code(text):
    return f"<code>{esc(text)}</code>"


SOURCES = (
    (
        "https://www.usb.org/sites/default/files/documents/hut1_12v2.pdf",
        "USB HID Usage Tables 1.12",
        (
            "キーボードのページ。0x31 は AT-101 の位置 29、0x32 は位置 42（Enter の隣）。"
            "0x87 は International1、0x89 は International3、0x90 と 0x91 は LANG1 と LANG2"
        ),
    ),
    (
        "https://download.microsoft.com/download/1/6/1/161ba512-40e2-4cc9-843a-923143f3456c/translate.pdf",
        "Microsoft: USB HID to PS/2 Scan Code Translation Table",
        "0x31 と 0x32 はどちらもスキャンコード 2B。0x87（ろ）は 73、0x89（¥）は 7D",
    ),
    (
        "https://github.com/microsoft/Windows-driver-samples/blob/main/input/layout/fe_kbds/jpn/106/kbd106.c",
        "Microsoft: kbd106.c と WDK の kbd.h（KBD_TYPE 8）",
        (
            "Windows の 106 キーボードの配列。2B は VK_OEM_6（] と }）、73 は VK_OEM_102（\\ と _）、"
            "7D は VK_OEM_5（\\ と |）"
        ),
    ),
    (
        "https://github.com/apple-oss-distributions/IOHIDFamily/blob/main/IOHIDFamily/Cosmo_USB2ADB.c",
        "Apple: IOHIDFamily の Cosmo_USB2ADB.c",
        "macOS のキーコード。0x31 と 0x32 は 0x2A、0x87 は 0x5E（ろ）、0x89 は 0x5D（¥）",
    ),
    (
        "",
        "macOS 27.2.1 の UCKeyTranslate",
        "ABC 配列を JIS のキーボードの種類で引いた文字。¥ キーは ¥ と |、ろキーは _ と _",
    ),
    (
        "https://support.apple.com/ja-jp/guide/japanese-input-method/jpim662a12b9/mac",
        "Apple: Macの日本語入力ソース設定を変更する",
        "「“¥”キーで入力する文字」で、¥ キーが ¥ と \\ のどちらを出すかを選ぶ",
    ),
)


def keymap_html():
    rows = layers()
    base = flat(rows["US_BASE"])
    lower = flat(rows["US_LOWER"])
    combo_keys = {position(k) for _, keys, _ in COMBOS for k in keys}
    jis_base = {i for i, t in enumerate(base) if t != "LSPC" and jis_binding(t)}
    jis_lower = {i for i, t in enumerate(lower) if jis_binding(t, "JIS_LOWER")}
    kinds = (
        ("mod", "修飾キー"),
        ("layer", "Space（長押しでレイヤー）"),
        ("char", "文字"),
        ("edit", "編集"),
        ("nav", "移動・F キー・音量"),
        ("system", "接続と書き込み"),
        ("host", "ホスト配列の切り替え"),
        ("macro", "マクロ枠"),
        ("jis", "JIS モードで送るキーが変わる"),
        ("trans", "下の層のまま"),
    )
    legend = "".join(f'<span><i class="k {k}"></i>{n}</span>' for k, n in kinds)
    ht = SPACE_HOLD_TAP
    hold = table(
        ("操作", "動き"),
        (
            ("左の Space を短く押す", "Space"),
            ("左の Space を長押し", "Lower（JIS モードでは JIS 用の Lower）"),
            ("右の Space を短く押す", "Space"),
            ("右の Space を長押し", "Raise"),
            ("左右の Space を両方とも長押し", "Adjust（US モードでも JIS モードでも）"),
            (
                "Space を長押しして、ほかのキーを押さずに離す（片方でも両方でも）",
                (
                    "同じ Space の前の押下から 150 ms 以上たってから押し、0.2 秒を超えて押し続けたときは、"
                    "何も入力しない。離す順にもよらない"
                ),
            ),
            (
                "Space を短く押して離し、すぐ同じ Space を押し直す",
                (
                    "前の押下から 150 ms 未満に押し直したときは Space。"
                    "0.2 秒を超えて押し続けても空白が入力され、レイヤーにならない"
                ),
            ),
        ),
    )
    settings = table(
        ("設定", "値", "理由"),
        (
            (
                code("flavor"),
                ht["flavor"],
                (
                    "Space を押したまま別のキーを押して離すと、0.2 秒より前でもその時点でレイヤーになる。"
                    "Space を先に離す速打ちの重なりは Space のまま"
                ),
            ),
            (
                code("tapping-term-ms"),
                str(ht["tapping-term-ms"]),
                (
                    "Space だけを押し続けると、0.2 秒でレイヤーになる。"
                    "両方の Space を押して Adjust に入るときも、それぞれの Space がこの時間でレイヤーになる。"
                    "ちょうど 0.2 秒で離したときは、タイマーと離した知らせのどちらが先に処理されるかで、"
                    "空白にもレイヤーにもなり得る"
                ),
            ),
            (
                code("quick-tap-ms"),
                str(ht["quick-tap-ms"]),
                (
                    "Space を短く押して離し、ほかのキーを打たずに同じ Space をもう一度押したとき、"
                    "前に押した時刻から 0.15 秒未満（150 ms 未満）なら Space に決まる。"
                    "0.2 秒を超えて押し続けてもレイヤーにならず、押し続ければ Space がくり返される"
                ),
            ),
            (
                code("retro-tap"),
                "使う" if ht.get("retro-tap") else "使わない",
                (
                    "同じ Space の前の押下から 150 ms 以上たってから押し、0.2 秒を超えて押し続けた Space は、"
                    "ほかのキーを押さずに離しても何も入力しない。"
                    "使うと、両方の Space を長押ししてやめたとき、離す順によって空白が 1 つ入る"
                ),
            ),
            (
                code("require-prior-idle-ms"),
                "使わない"
                if ht.get("require-prior-idle-ms") is None
                else str(ht["require-prior-idle-ms"]),
                (
                    "使うと、文字の直後に押した Space がすぐ Space に決まる。"
                    "文字を打った直後に Lower の数字や記号を打てなくなるため"
                ),
            ),
        ),
    )
    combos = table(
        ("同時に押すキー", "入力", "送るキー（HID）", "キーの位置番号"),
        tuple(
            (
                " + ".join(keys),
                label,
                f"{code(binding.split()[-1])}（0x{usage:02X}）",
                " と ".join(str(position(k)) for k in keys),
            )
            for (_, keys, binding), label, usage in zip(
                COMBOS, ("英数", "かな"), (0x91, 0x90), strict=True
            )
        ),
    )
    macros = table(
        ("名前", "位置", "いまの割り当て"),
        tuple(
            (token, where, code(MACROS[token]["binding"]))
            for token, where in (
                ("MACRO1", "Base の左下の角（4 行目の 1 列目）"),
                ("MACRO2", "Base の右下の角（4 行目の 12 列目）"),
            )
        ),
    )
    symbols = table(
        (
            "記号",
            "nano での打ち方",
            "US のホストに送るキー",
            "JIS のホストに送るキー",
            *(esc(name) for name in host_layouts.JIS_HOSTS),
        ),
        tuple(
            (
                f'<td class="c">{esc(char)}</td>',
                esc(ways),
                code(us),
                code(jis),
                *(f'<td class="c">{esc(out or "—")}</td>' for out in hosts.values()),
            )
            for char, ways, us, jis, hosts in symbol_rows()
        ),
    )
    differences = table(
        ("項目", "内容"),
        (
            (
                "] と }",
                (
                    "JIS の ] キー（Enter の左）が送る NON_US_HASH（0x32）を使う。Windows は 0x31 も 0x32 も"
                    "同じスキャンコード 0x2B として扱い、macOS も両方を同じキー（0x2A）として扱う"
                ),
            ),
            (
                "\\ と |",
                (
                    "¥ キー（INT3、0x89）を送る。Windows は \\ と |、macOS は ¥ と | を出す。"
                    "macOS で \\ を出すには、日本語入力ソースの設定で ¥ キーの文字を \\ にする"
                ),
            ),
            (
                "_",
                (
                    "ろキー（INT1、0x87）を Shift つきで送る。Windows も macOS も _ を出す。"
                    "Shift なしのろキーは、Windows が \\、macOS が _ を出す"
                ),
            ),
            (
                "Shift を使うショートカット",
                (
                    "Shift の扱いを変える記号のキーは、Shift を外したり足したりして送る。"
                    "たとえば JIS モードの Cmd+Shift+; は Cmd と : のキー、Ctrl+Shift+2 は Ctrl と @ のキーになる。"
                    "Cmd、Ctrl、Opt はそのまま送る。記号のキーを使うショートカットが効かないときは、US モードに戻して押す"
                ),
            ),
            (
                "Shift と @、^、:",
                (
                    "Shift を押したまま 2、6、; を押したとき（@、^、:）と、Lower の @ と ^ を Shift と押したときは、"
                    "Shift を外したキーを押した瞬間に押して離し、そのあと押している Shift をホストに送り直す。"
                    "Shift を外すのはこの 1 回の送信だけなので、続けて重ねて打った次のキーには Shift が付く。"
                    "Shift を押しているときのこの 3 つは、押し続けてもくり返さない"
                ),
            ),
            (
                "英数とかな",
                (
                    "どちらのモードでも LANG2 と LANG1 を送る。macOS と iPadOS は英数とかなのキーとして受け取る。"
                    "ほかの OS で切り替わるかは実機で確かめる"
                ),
            ),
        ),
    )
    sources = table(
        ("資料", "使ったところ"),
        tuple(
            (f'<a href="{url}">{esc(name)}</a>' if url else esc(name), esc(used))
            for url, name, used in SOURCES
        ),
    )
    parts = (
        "<!doctype html>",
        '<html lang="ja"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>nano のキーマップ</title>",
        f"<style>{CSS}</style></head><body>",
        "<h1>nano のキーマップ</h1>",
        para(
            "4 行 12 列、48 キーです。左の 6 列が左手側、右の 6 列が右手側です。",
            "US 配列の MacBook と同じ並びを基本にし、ホストの配列は US（英語）を前提にしています。",
            "JIS 配列のホストでは、Adjust 層で US-on-JIS モードに切り替えると同じ文字が出ます。",
            f"この図と ZMK のキーマップの生成元は {code('firmware/keymap/gen_keymap.py')} です。",
        ),
        f'<div class="legend">{legend}</div>',
        "<h2>Base（US）</h2>",
        board("Base", "US", kinds=dict.fromkeys(combo_keys, "combo")),
        para(
            "下線の付いた D と F、J と K は英数とかなのコンボです。",
            "Cmd、Ctrl、Shift、Opt はどれも独立したキーで、上の層でも同じ位置で働きます。",
            note=True,
        ),
        "<h2>Space の長押しと Adjust</h2>",
        hold,
        settings,
        "<h2>英数とかな（コンボ）</h2>",
        combos,
        para(
            f"1 つ目を離す前に、1 つ目のキーを押してから {COMBO_TIMEOUT_MS} ms 未満に 2 つ目を押すと働きます。",
            f"{COMBO_TIMEOUT_MS} ms ちょうどか、それより遅く押したときと、2 つ目を押す前に 1 つ目を離したときは、"
            "それぞれのキーの文字になります。",
            "働くのは Base（US と JIS）だけで、Lower、Raise、Adjust では D、F、J、K がその層のキーのままです。",
            f"速く打つと、pdf の d と f のように {COMBO_TIMEOUT_MS} ms 未満で続けて押した 2 文字が英数になることがあります。",
        ),
        "<h2>両端のマクロ枠</h2>",
        macros,
        para(
            f"どちらも初期値は {code('&none')} で、押しても何も起きません。",
            "角のキーは誤って押しやすいので、割り当てが決まるまでは何も送らない値にしました。",
            f"割り当ては {code('firmware/keymap/gen_keymap.py')} の先頭にある {code('MACROS')} の表だけを書き換えて変えます。",
            "たとえば音声入力のアプリに Ctrl+Opt+Space を割り当てたときの値は、",
            f"{code('&kp LC(LA(SPACE))')} です。",
            f"ZMK のマクロを使うときは、同じ表の {code('dts')} にマクロの定義を書きます。",
            "書き換えたあとは、生成とビルドのやり直しが必要です。",
        ),
        "<h2>Lower（数字と記号）</h2>",
        board("Lower", "US"),
        para(
            "Shift を併用すると US 配列と同じく、2 で @、- で _ のように出ます。",
            "Lower の Del は Bksp の位置にあり、カーソルの後ろの文字を消します。",
            note=True,
        ),
        "<h2>Raise（移動、F キー、音量）</h2>",
        board("Raise", "US"),
        "<h2>Adjust（左右の Space を両方とも長押し）</h2>",
        board("Adjust", "US"),
        para(
            "点線のキーは Adjust では透過で、Raise、Lower、Base の順に下の層のキーが働きます。",
            "図はその働くキーを示しています。",
            "Raise と Adjust の図は US モードでも JIS モードでも同じです。",
            "US⇔JIS は L の位置です。",
            note=True,
        ),
        para(
            "書き込みモードと再起動は、押した側の半分だけに働きます。",
            "そのため左右の両方に置き、図では「左を」「右を」で分けました。",
            "US と JIS のどちらのモードかは、左手側（ZMK の central）が覚えています。",
            "US に戻るのは、左を再起動したとき（A の位置）と、左右の電源を入れ直したときです。",
            "右を再起動しても（P の位置）、再起動するのは右手側だけで、JIS モードはそのまま残ります。",
            note=True,
        ),
        "<h2>JIS 配列のホストで使う（US-on-JIS モード）</h2>",
        para(
            "ホストの OS の配列が JIS のときは、Adjust 層の US⇔JIS を押してから両方の Space を離します。",
            "もう一度押すと US に戻ります。",
            "キーの位置と打ち方は US モードと同じです。",
            "US 配列と JIS 配列で出る文字の違う 22 の記号だけ、JIS のホストで同じ文字になるキーを送ります。",
        ),
        para(
            "HID の規格には、ホストの配列をキーボードに伝える仕組みがありません。",
            "そのため切り替えは手で行います。",
            "電源を入れ直したときと、左を再起動したときは US に戻ります。",
            "右だけを再起動したときは JIS モードのままです。",
            "ケースを閉じると電源が切れるので、開いたら切り替え直してください。",
        ),
        "<h3>JIS モードの Base（色の付いたキーが変わる）</h3>",
        board("Base", "JIS", kinds=dict.fromkeys(jis_base, "jis")),
        "<h3>JIS モードの Lower（色の付いたキーが変わる）</h3>",
        board("Lower", "JIS", kinds=dict.fromkeys(jis_lower, "jis")),
        "<h3>22 の記号</h3>",
        symbols,
        para(
            "右の 3 列は、JIS のホストがそのキーで出す文字です。",
            f"OS で違うのは {code(chr(92))} だけです。Windows は ¥ キー（INT3）で \\ を出し、macOS は ¥ を出します。",
            "macOS も日本語入力ソースの設定「“¥”キーで入力する文字」を \\ にすると \\ になります。",
            note=True,
        ),
        "<h3>OS による違いと注意</h3>",
        differences,
        "<h3>出典</h3>",
        sources,
        "</body></html>\n",
    )
    return "\n".join(parts)


def main():
    KEYMAP.write_text(keymap())
    HTML.write_text(keymap_html())
    print(f"{KEYMAP.relative_to(ROOT)}, {HTML.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
