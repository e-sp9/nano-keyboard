# SPDX-License-Identifier: MIT
"""Keymap options and the default keymap generated from them."""

import re

import gen_keymap as g
import pytest

MODS = {"&kp LCTRL", "&kp RCTRL", "&kp LGUI", "&kp RGUI", "&kp LSHFT", "&kp RSHFT",
        "&kp LALT", "&kp RALT"}


def bindings(rows):
    return [[g.KEYS[t][0] for t in row] for row in rows]


def test_generated_files_are_current():
    assert g.KEYMAP.read_text() == g.keymap(g.DEFAULT)
    assert g.HTML.read_text() == g.options_html()


def test_default_keymap_is_marked_provisional():
    text = g.KEYMAP.read_text()
    assert f"PROVISIONAL: option {g.DEFAULT}" in text
    assert g.HTML.read_text().count('<span class="badge">仮</span>') == 1
    layers = re.findall(r"bindings = <(.*?)>;", text, re.DOTALL)
    assert len(layers) == 4
    for body in layers:
        assert len(re.findall(r"&\w+", body)) == g.ROWS * g.COLS
    assert "then-layer = <3>;" in text and "if-layers = <1 2>;" in text


@pytest.mark.parametrize("option", g.OPTIONS)
def test_every_option_keeps_independent_modifiers(option):
    base = bindings(g.layers(option)["default"])
    flat = [b for row in base for b in row]
    # Cmd, Ctrl, Shift and Opt each have a key of their own, never a hold-tap
    for left, right in (("LCTRL", "RCTRL"), ("LGUI", "RGUI"), ("LSHFT", "RSHFT"), ("LALT", "RALT")):
        assert f"&kp {left}" in flat or f"&kp {right}" in flat, (option, left)
    assert not any(b.startswith("&mt") for b in flat)
    assert sum(b in MODS for b in flat) >= 6
    # 英数 and かな are reachable on the base layer
    for code in ("LANG2", "LANG1"):
        assert any(b.split()[-1] == code for b in flat), (option, code)
    assert "&mo 1" in flat or any(b.startswith("&lt 1") for b in flat)
    assert "&mo 2" in flat or any(b.startswith("&lt 2") for b in flat)
    for key in ("&kp SPACE", "&kp RET", "&kp BSPC", "&kp ESC", "&kp TAB"):
        assert key in flat, (option, key)


@pytest.mark.parametrize("option", g.OPTIONS)
def test_upper_layers_keep_modifiers_and_reach_every_symbol(option):
    layers = g.layers(option)
    base = layers["default"]
    for name in ("lower", "raise", "adjust"):
        for r in range(g.ROWS):
            for c in range(g.COLS):
                if g.KEYS[base[r][c]][2] in g.KEEP_THROUGH:
                    assert layers[name][r][c] == "_"
    reachable = {g.KEYS[t][0] for rows in layers.values() for row in rows for t in row}
    for code in ("N0", "N9", "MINUS", "EQUAL", "LBKT", "RBKT", "BSLH", "SQT", "GRAVE", "SEMI",
                 "COMMA", "DOT", "FSLH", "DEL", "LEFT", "RIGHT", "UP", "DOWN", "F12"):
        assert f"&kp {code}" in reachable, (option, code)


def test_adjust_layer_has_profiles_pairing_and_both_halves_can_reboot():
    adjust = bindings(g.layers(g.DEFAULT)["adjust"])
    flat = [b for row in adjust for b in row]
    for i in range(5):
        assert f"&bt BT_SEL {i}" in flat
    assert "&bt BT_CLR" in flat and "&out OUT_USB" in flat and "&out OUT_BLE" in flat
    # &bootloader and &sys_reset act on the half whose key was pressed
    for behavior in ("&bootloader", "&sys_reset"):
        cols = {c for row in adjust for c, b in enumerate(row) if b == behavior}
        assert min(cols) < 6 <= max(cols), behavior
    assert len(g.HOSTS) == 5
