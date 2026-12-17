# SPDX-License-Identifier: MIT
"""Keymap options for the 4 x 12 nano, and the files generated from them.

The owner picks one option; until then option A is the default and every
generated file says the layout is provisional. Writes:

    firmware/boards/e-sp9/nano/nano.keymap   the default option for ZMK
    firmware/keymap/options.html             all options side by side

    python firmware/keymap/gen_keymap.py [A|B|C]

Hosts are expected to use the US (ANSI) layout for this keyboard. 英数 and
かな send HID LANG2 and LANG1: macOS and iPadOS read them as the JIS 英数
and かな keys, and Android maps them to KEYCODE_EISU and KEYCODE_KANA
(Linux KEY_HANJA / KEY_HANGEUL, frameworks/base/data/keyboards/Generic.kl).
"""

import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEYMAP = ROOT / "firmware" / "boards" / "e-sp9" / "nano" / "nano.keymap"
HTML = ROOT / "firmware" / "keymap" / "options.html"
ROWS, COLS = 4, 12
DEFAULT = "A"

# token: (ZMK binding, label, kind). kind drives the colour in the HTML and
# the rule that modifier and layer keys stay transparent on upper layers.
KEYS = {
    "_": ("&trans", "", "trans"),
    "TAB": ("&kp TAB", "Tab", "edit"),
    "ESC": ("&kp ESC", "Esc", "edit"),
    "BSPC": ("&kp BSPC", "Bksp", "edit"),
    "DEL": ("&kp DEL", "Del", "edit"),
    "RET": ("&kp RET", "Enter", "edit"),
    "SPC": ("&kp SPACE", "Space", "edit"),
    "CTRL": ("&kp LCTRL", "Ctrl", "mod"),
    "RCTRL": ("&kp RCTRL", "Ctrl", "mod"),
    "OPT": ("&kp LALT", "Opt", "mod"),
    "ROPT": ("&kp RALT", "Opt", "mod"),
    "CMD": ("&kp LGUI", "Cmd", "mod"),
    "RCMD": ("&kp RGUI", "Cmd", "mod"),
    "SHIFT": ("&kp LSHFT", "Shift", "mod"),
    "RSHIFT": ("&kp RSHFT", "Shift", "mod"),
    "EISU": ("&kp LANG2", "英数", "ime"),
    "KANA": ("&kp LANG1", "かな", "ime"),
    "LOWER": ("&mo 1", "Lower", "layer"),
    "RAISE": ("&mo 2", "Raise", "layer"),
    "EISU_LOWER": ("&lt 1 LANG2", "英数｜Lower", "layer"),
    "KANA_RAISE": ("&lt 2 LANG1", "かな｜Raise", "layer"),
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
    "BOOT": ("&bootloader", "書き込み\nモード", "system"),
    "RESET": ("&sys_reset", "再起動", "system"),
}
# Profiles 0-4 (CONFIG_BT_MAX_CONN gives ZMK five). Names are the owner's hosts.
HOSTS = ("Mac", "iPad", "Z Fold", "スマホ", "予備")
for i, name in enumerate(HOSTS):
    KEYS[f"BT{i}"] = (f"&bt BT_SEL {i}", f"BT {i}\n{name}", "system")

PUNCT = {
    ";": ("SEMI", ";"), "'": ("SQT", "'"), '"': ("DQT", '"'), ",": ("COMMA", ","),
    ".": ("DOT", "."), "/": ("FSLH", "/"), "-": ("MINUS", "-"), "=": ("EQUAL", "="),
    "[": ("LBKT", "["), "]": ("RBKT", "]"), "\\": ("BSLH", "\\"), "`": ("GRAVE", "`"),
    "!": ("EXCL", "!"), "@": ("AT", "@"), "#": ("HASH", "#"), "$": ("DOLLAR", "$"),
    "%": ("PRCNT", "%"), "^": ("CARET", "^"), "&": ("AMPS", "&"), "*": ("STAR", "*"),
    "(": ("LPAR", "("), ")": ("RPAR", ")"), "UNDER": ("UNDER", "_"), "+": ("PLUS", "+"),
    "|": ("PIPE", "|"), "~": ("TILDE", "~"),
}
for token, (code, label) in PUNCT.items():
    KEYS[token] = (f"&kp {code}", label, "char")
for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    KEYS[c] = (f"&kp {c}", c, "char")
for d in range(10):
    KEYS[str(d)] = (f"&kp N{d}", str(d), "char")
for f in range(1, 13):
    KEYS[f"F{f}"] = (f"&kp F{f}", f"F{f}", "nav")

LETTERS = """
    Q W E R T Y U I O P
    A S D F G H J K L ;
    Z X C V B N M , . /
"""

OPTIONS = {
    "A": {
        "title": "案 A　MacBook の並びに近づける（推奨）",
        "summary": (
            "Ctrl、Shift、Cmd、Opt を MacBook と同じ側に置き、Space の両隣に"
            "英数とかなを置きます。JIS 配列の Mac と同じ指の動きで入力を切り替え"
            "られます。押す長さで動きの変わるキーがないので、速く打っても誤って"
            "レイヤーに入りません。"
        ),
        "cost": "' は Lower に移ります。- は右下の角で、小指を下へ伸ばします。",
        "base": """
            TAB   Q   W   E    R     T   Y   U     I    O    P    BSPC
            CTRL  A   S   D    F     G   H   J     K    L    ;    RET
            SHIFT Z   X   C    V     B   N   M     ,    .    /    RSHIFT
            ESC   OPT CMD EISU LOWER SPC SPC RAISE KANA RCMD ROPT -
        """,
    },
    "B": {
        "title": "案 B　Planck 型に近づける",
        "summary": (
            "4 行 12 列の定番の並びです。英数とかなは Lower と Raise に重ね、"
            "短く押すと切り替え、長く押すとレイヤーに入ります。空いた位置に - と "
            "' と Ctrl を左右両方に置けます。"
        ),
        "cost": (
            "英数とかなが押す長さで変わります。長押しの判定は 0.2 秒で、ゆっくり"
            "押すと切り替えでなくレイヤーに入ることがあります。"
        ),
        "base": """
            ESC   Q   W   E   R          T   Y   U          I    O    P    BSPC
            TAB   A   S   D   F          G   H   J          K    L    ;    '
            SHIFT Z   X   C   V          B   N   M          ,    .    /    RET
            CTRL  OPT CMD -   EISU_LOWER SPC SPC KANA_RAISE RCMD ROPT RCTRL RSHIFT
        """,
    },
    "C": {
        "title": "案 C　Shift を親指に置く",
        "summary": (
            "左右の Shift を親指で押します。大文字や記号で小指を下げずに済み、"
            "Backspace も右の親指に来ます。英数とかなは独立したキーです。"
        ),
        "cost": (
            "Shift と Opt の位置が一般のキーボードと大きく変わり、慣れるまで"
            "時間がかかります。Space は左の親指だけです。"
        ),
        "base": """
            TAB  Q   W    E     R     T   Y    U      I     O    P    -
            CTRL A   S    D     F     G   H    J      K     L    ;    RET
            OPT  Z   X    C     V     B   N    M      ,     .    /    '
            ESC  CMD EISU LOWER SHIFT SPC BSPC RSHIFT RAISE KANA RCMD ROPT
        """,
    },
}

# Upper layers are shared. A position that is a modifier or layer key on the
# base layer stays transparent, so Cmd, Ctrl, Shift and Opt keep working.
LAYERS = {
    "lower": {
        "title": "Lower　数字と記号",
        "grid": """
            `  1 2 3 4 5 6     7 8 9 0 DEL
            _  ! @ # $ % ^     & * ( ) _
            _  ' " - = \\ UNDER + [ ] | _
            _  _ _ _ _ _ _     _ _ _ _ _
        """,
    },
    "raise": {
        "title": "Raise　移動、F キー、音量",
        "grid": """
            _ F1    F2    F3   F4    F5    F6   F7   F8   F9    F10 _
            _ F11   F12   PREV PLAY  NEXT  LEFT DOWN UP   RIGHT _   _
            _ BRIDN BRIUP MUTE VOLDN VOLUP HOME PGDN PGUP END   _   _
            _ _     _     _    _     _     _    _    _    _     _   _
        """,
    },
    "adjust": {
        "title": "Adjust（Lower と Raise を同時に押す）　接続先と書き込み",
        "grid": """
            BOOT BT0    BT1   BT2 BT3 BT4 _       _       _       _ RESET BOOT
            _    RESET  _     _   _   _   OUT_USB OUT_BLE OUT_TOG _ _     _
            _    BT_CLR _     _   _   _   _       _       _       _ _     _
            _    _      _     _   _   _   _       _       _       _ _     _
        """,
    },
}
KEEP_THROUGH = {"mod", "layer"}


def grid(text):
    rows = [line.split() for line in text.strip().splitlines()]
    assert len(rows) == ROWS and all(len(r) == COLS for r in rows), rows
    for row in rows:
        for token in row:
            assert token in KEYS, token
    return rows


def letters_of(base):
    return [row[1:11] for row in base[:3]]


def layers(option):
    base = grid(OPTIONS[option]["base"])
    assert letters_of(base) == [line.split() for line in LETTERS.strip().splitlines()]
    out = {"default": base}
    for name, layer in LAYERS.items():
        rows = grid(layer["grid"])
        for r in range(ROWS):
            for c in range(COLS):
                if KEYS[base[r][c]][2] in KEEP_THROUGH:
                    assert rows[r][c] == "_", (option, name, r, c, rows[r][c])
        out[name] = rows
    return out


def keymap(option=DEFAULT):
    blocks = []
    for name, rows in layers(option).items():
        width = [max(len(KEYS[rows[r][c]][0]) for r in range(ROWS)) for c in range(COLS)]
        lines = []
        for r in range(ROWS):
            left = " ".join(KEYS[rows[r][c]][0].ljust(width[c]) for c in range(6))
            right = " ".join(KEYS[rows[r][c]][0].ljust(width[c]) for c in range(6, COLS))
            lines.append(f"                {left}   {right}".rstrip())
        blocks.append(
            f"        {name}_layer {{\n"
            f"            bindings = <\n" + "\n".join(lines) + "\n            >;\n        };"
        )
    body = "\n\n".join(blocks)
    return f"""/*
 * Copyright (c) 2026 e-sp9
 * SPDX-License-Identifier: MIT
 *
 * Generated by firmware/keymap/gen_keymap.py. Do not edit.
 *
 * PROVISIONAL: option {option} until the owner chooses one of the options in
 * firmware/keymap/options.html. Hosts use the US (ANSI) layout.
 */

#include <behaviors.dtsi>
#include <dt-bindings/zmk/bt.h>
#include <dt-bindings/zmk/keys.h>
#include <dt-bindings/zmk/outputs.h>

/ {{
    conditional_layers {{
        compatible = "zmk,conditional-layers";

        adjust {{
            if-layers = <1 2>;
            then-layer = <3>;
        }};
    }};

    keymap {{
        compatible = "zmk,keymap";

{body}
    }};
}};
"""


CSS = """
:root { --gap: 4px; --key: 54px; font-family: "Hiragino Sans", "Noto Sans JP", system-ui, sans-serif; }
body { margin: 24px; color: #1d1d1f; background: #fafafa; line-height: 1.6; }
h1 { font-size: 22px; margin: 0 0 4px; }
h2 { font-size: 18px; margin: 32px 0 4px; }
h3 { font-size: 15px; margin: 20px 0 6px; }
p { margin: 4px 0; max-width: 60em; }
.note { color: #6e6e73; font-size: 13px; }
.badge { display: inline-block; padding: 1px 8px; border-radius: 10px; background: #b42318; color: #fff; font-size: 12px; vertical-align: 2px; }
.board { display: flex; gap: 28px; margin: 8px 0 4px; }
.half { display: grid; grid-template-columns: repeat(6, var(--key)); gap: var(--gap); }
.k { height: var(--key); border-radius: 6px; border: 1px solid #c7c7cc; background: #fff; display: flex; align-items: center; justify-content: center; text-align: center; font-size: 12px; white-space: pre-line; line-height: 1.2; }
.k.mod { background: #dbe8ff; border-color: #8fb0ea; font-weight: 600; }
.k.ime { background: #ffe3c2; border-color: #e7a865; font-weight: 600; }
.k.layer { background: #e4dcff; border-color: #a596e0; }
.k.edit { background: #eef0f3; }
.k.nav, .k.media { background: #e3f4ea; border-color: #93c9a8; }
.k.system { background: #fde7e7; border-color: #e59a9a; font-size: 11px; }
.k.trans { background: transparent; border-style: dashed; color: #aeaeb2; }
.legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 12px; margin: 8px 0; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.legend i { width: 14px; height: 14px; border-radius: 3px; border: 1px solid #c7c7cc; display: inline-block; }
"""


def board(rows, base=None):
    halves = []
    for lo, hi in ((0, 6), (6, COLS)):
        cells = []
        for r in range(ROWS):
            for c in range(lo, hi):
                token = rows[r][c]
                _, label, kind = KEYS[token]
                if token == "_" and base is not None:
                    _, label, kind = KEYS[base[r][c]]
                    kind = "trans"
                cells.append(f'<div class="k {kind}">{html.escape(label)}</div>')
        halves.append('<div class="half">' + "".join(cells) + "</div>")
    return '<div class="board">' + "".join(halves) + "</div>"


def options_html():
    legend = "".join(
        f'<span><i class="k {k}"></i>{n}</span>'
        for k, n in (
            ("mod", "修飾キー（独立）"), ("ime", "英数・かな"), ("layer", "レイヤー"),
            ("char", "文字"), ("edit", "編集"), ("nav", "移動・F キー"), ("system", "接続と書き込み"),
            ("trans", "下の層のまま"),
        )
    )
    parts = [
        "<!doctype html>",
        '<html lang="ja"><head><meta charset="utf-8">',
        "<title>nano キーマップの案（仮）</title>",
        f"<style>{CSS}</style></head><body>",
        '<h1>nano キーマップの案 <span class="badge">仮</span></h1>',
        "<p>4 行 12 列、48 キーです。左の 6 列が左手側、右の 6 列が右手側です。"
        "どの案も Cmd、Ctrl、Shift、Opt を独立したキーにし、英数とかなを置いています。"
        f"片田さんが選ぶまで、ファームウェアの既定は案 {DEFAULT} です。</p>",
        "<p class=\"note\">ホストの物理キーボードの配列は、Mac、iPad、Android とも英語（US）に"
        "する前提です。英数とかなは HID の LANG2 と LANG1 を送ります。Android はこれを "
        "EISU と KANA のキーとして受け取ります。どの機器で切り替わるかは、基板が届いた日に確かめる項目です。</p>",
        f'<div class="legend">{legend}</div>',
    ]
    for option, spec in OPTIONS.items():
        rows = grid(spec["base"])
        parts += [
            f"<h2>{html.escape(spec['title'])}</h2>",
            f"<p>{html.escape(spec['summary'])}</p>",
            f'<p class="note">引き換え：{html.escape(spec["cost"])}</p>',
            board(rows),
        ]
    base = grid(OPTIONS[DEFAULT]["base"])
    parts.append("<h2>上の層（3 案で共通）</h2>")
    parts.append(
        f"<p>上の層は 3 案で同じです。図は案 {DEFAULT} に重ねた場合で、点線のキーは下の層の"
        "まま働きます。修飾キーの位置はどの案でも下の層のままなので、Cmd を押しながら数字を"
        "打てます。書き込みモードと再起動は押した側の半分に働くので、左右の両方に置きました。</p>"
    )
    for name, layer in LAYERS.items():
        parts += [f"<h3>{html.escape(layer['title'])}</h3>", board(grid(layer["grid"]), base)]
    parts.append("</body></html>\n")
    return "\n".join(parts)


def main():
    option = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    for o in OPTIONS:
        layers(o)
    KEYMAP.write_text(keymap(option))
    HTML.write_text(options_html())
    print(f"{KEYMAP.name} (option {option}), {HTML.name}")


if __name__ == "__main__":
    main()
