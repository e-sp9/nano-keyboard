# SPDX-License-Identifier: MIT
"""The keymap as the build compiled it (firmware/record/nano_left.dts), played
through the ZMK model in zmk_model.py, against what each host types
(firmware/keymap/host_layouts.py), and against the figure.

The left half is the central: it runs the keymap, the combos and the
hold-taps, and sends the reports to the host. tests/test_keysim.py checks the
model against ZMK's own C code.
"""

import itertools
import re
from html.parser import HTMLParser

import gen_devicetree
import gen_keymap as g
import gen_scenarios as gs
import host_layouts as hosts
import pytest
from keynames import compiled, param
from record import config, dts, linked
from zmk_model import (
    KEYBOARD_PAGE,
    SHIFT_BITS,
    Board,
    Keymap,
    bindings,
    numbers,
)

KM = Keymap(dts("nano_left"))
LAYER = KM.layer
CONTEXTS = ("Base", "Lower", "Raise", "Adjust")
MODES = ("US", "JIS")
LSPC = KM.find("US_BASE", "lt_spc", LAYER["US_LOWER"])[0]
RSPC = KM.find("US_BASE", "lt_spc", LAYER["RAISE"])[0]
LSHFT = KM.find("US_BASE", "kp", 0x700E1)[0]
LCTRL = KM.find("US_BASE", "kp", 0x700E0)[0]
LALT = KM.find("US_BASE", "kp", 0x700E2)[0]
LGUI = KM.find("US_BASE", "kp", 0x700E3)[0]
TOG = KM.find("ADJUST", "tog", LAYER["JIS_BASE"])[0]
HELD = {"Base": (), "Lower": (LSPC,), "Raise": (RSPC,), "Adjust": (LSPC, RSPC)}
POSITIONS = range(len(KM.layers[0]))

# The 22 characters: the key and Shift a US host and a JIS host type each with.
US_KEY = {
    "@": (0x1F, True), "^": (0x23, True), "&": (0x24, True), "*": (0x25, True),
    "(": (0x26, True), ")": (0x27, True), "-": (0x2D, False), "_": (0x2D, True),
    "=": (0x2E, False), "+": (0x2E, True), "[": (0x2F, False), "{": (0x2F, True),
    "]": (0x30, False), "}": (0x30, True), "\\": (0x31, False), "|": (0x31, True),
    ";": (0x33, False), ":": (0x33, True), "'": (0x34, False), '"': (0x34, True),
    "`": (0x35, False), "~": (0x35, True),
}  # fmt: skip
JIS_KEY = {
    "@": (0x2F, False), "^": (0x2E, False), "&": (0x23, True), "*": (0x34, True),
    "(": (0x25, True), ")": (0x26, True), "-": (0x2D, False), "_": (0x87, True),
    "=": (0x2D, True), "+": (0x33, True), "[": (0x30, False), "{": (0x30, True),
    "]": (0x32, False), "}": (0x32, True), "\\": (0x89, False), "|": (0x89, True),
    ";": (0x33, False), ":": (0x34, False), "'": (0x24, True), '"': (0x1F, True),
    "`": (0x2F, True), "~": (0x2E, True),
}  # fmt: skip
SYMBOLS = tuple(US_KEY)

# --- the layout, written out by hand --------------------------------------------
# What the compiled keymap must hold, written here from the agreed layout and the
# HID usage tables (keyboard page 0x07, consumer page 0x0C), without reading
# gen_keymap.py or anything it writes. A key moved or two keys swapped in the
# generator fail here at their positions, even after the keymap, the figure and
# the scenarios are generated again.
LAYER_ORDER = ("US_BASE", "JIS_BASE", "US_LOWER", "JIS_LOWER", "RAISE", "ADJUST")
SPACE_KEY = 0x7002C
MACRO_SLOTS = {"MACRO1": 36, "MACRO2": 47}  # row 3, columns 0 and 11
T = ("trans", ())


def K(use, shift=False):
    """&kp of a keyboard-page usage, LS() when shift."""
    return "kp", ((0x02000000 if shift else 0) | 0x70000 | use,)


def C(use):
    """&kp of a consumer-page usage."""
    return "kp", (0xC0000 | use,)


def BT(i):
    return "bt", (3, i)  # BT_SEL i (dt-bindings/zmk/bt.h)


S = True  # with Shift
EXPECTED = {
    "US_BASE": (
        K(0x2B), K(0x14), K(0x1A), K(0x08), K(0x15), K(0x17),  # Tab Q W E R T
        K(0x1C), K(0x18), K(0x0C), K(0x12), K(0x13), K(0x2A),  # Y U I O P Bksp
        K(0xE0), K(0x04), K(0x16), K(0x07), K(0x09), K(0x0A),  # LCtrl A S D F G
        K(0x0B), K(0x0D), K(0x0E), K(0x0F), K(0x33), K(0x28),  # H J K L ; Enter
        K(0xE1), K(0x1D), K(0x1B), K(0x06), K(0x19), K(0x05),  # LShift Z X C V B
        K(0x11), K(0x10), K(0x36), K(0x37), K(0x38), K(0xE5),  # N M , . / RShift
        None, K(0x29), K(0x35), K(0xE2), K(0xE3),  # MACRO1 Esc ` LAlt LGUI
        ("lt_spc", (2, SPACE_KEY)),  # left Space, US_LOWER
        ("lt_spc", (4, SPACE_KEY)),  # right Space, RAISE
        K(0xE7), K(0xE6), K(0x34), K(0x2D), None,  # RGUI RAlt ' - MACRO2
    ),
    "US_LOWER": (
        K(0x35), K(0x1E), K(0x1F), K(0x20), K(0x21), K(0x22),  # ` 1 2 3 4 5
        K(0x23), K(0x24), K(0x25), K(0x26), K(0x27), K(0x4C),  # 6 7 8 9 0 Del
        T, K(0x1E, S), K(0x1F, S), K(0x20, S), K(0x21, S), K(0x22, S),  # ! @ # $ %
        K(0x23, S), K(0x24, S), K(0x25, S), K(0x26, S), K(0x27, S), T,  # ^ & * ( )
        T, K(0x2D, S), K(0x2E, S), K(0x2F, S), K(0x30, S), K(0x31, S),  # _ + { } |
        K(0x2D), K(0x2E), K(0x2F), K(0x30), K(0x31), T,  # - = [ ] \
        *[T] * 12,
    ),
    "RAISE": (
        T, K(0x3A), K(0x3B), K(0x3C), K(0x3D), K(0x3E),  # F1-F5
        K(0x3F), K(0x40), K(0x41), K(0x42), K(0x43), T,  # F6-F10
        T, K(0x44), K(0x45), C(0xB6), C(0xCD), C(0xB5),  # F11 F12, previous, play, next
        K(0x50), K(0x51), K(0x52), K(0x4F), T, T,  # left down up right
        T, C(0x70), C(0x6F), C(0xE2), C(0xEA), C(0xE9),  # brightness -+, mute, volume -+
        K(0x4A), K(0x4E), K(0x4B), K(0x4D), T, T,  # Home PgDn PgUp End
        *[T] * 12,
    ),
    "ADJUST": (
        ("bootloader", ()), BT(0), BT(1), BT(2), BT(3), BT(4),  # left: Q-T are BT 0-4
        T, T, T, T, ("sys_reset", ()), ("bootloader", ()),  # right: P resets
        T, ("sys_reset", ()), T, T, T, T,  # left: A resets
        ("out", (1,)), ("out", (2,)), ("out", (0,)), ("tog", (1,)), T, T,  # USB BLE toggle, US/JIS
        T, ("bt", (0, 0)), T, T, T, T,  # BT_CLR on Z
        *[T] * 18,
    ),
}  # fmt: skip
# JIS_BASE replaces the four symbols whose key changes and the left Space;
# JIS_LOWER is transparent where US_LOWER is.
JIS_BASE_KEYS = {22: ";", 38: "`", 45: "'", 46: "-"}
# Where each of the 22 symbols is typed from on Base and Lower: (context,
# Shift, position). The same in US mode on a US host and JIS mode on a JIS host.
REACH = {
    "@": {("Lower", False, 14), ("Lower", S, 14), ("Lower", S, 2)},
    "^": {("Lower", False, 18), ("Lower", S, 18), ("Lower", S, 6)},
    "&": {("Lower", False, 19), ("Lower", S, 19), ("Lower", S, 7)},
    "*": {("Lower", False, 20), ("Lower", S, 20), ("Lower", S, 8)},
    "(": {("Lower", False, 21), ("Lower", S, 21), ("Lower", S, 9)},
    ")": {("Lower", False, 22), ("Lower", S, 22), ("Lower", S, 10)},
    "-": {("Base", False, 46), ("Lower", False, 30), ("Lower", False, 46)},
    "_": {("Base", S, 46), ("Lower", False, 25), ("Lower", S, 25), ("Lower", S, 30), ("Lower", S, 46)},
    "=": {("Lower", False, 31)},
    "+": {("Lower", False, 26), ("Lower", S, 26), ("Lower", S, 31)},
    "[": {("Lower", False, 32)},
    "{": {("Lower", False, 27), ("Lower", S, 27), ("Lower", S, 32)},
    "]": {("Lower", False, 33)},
    "}": {("Lower", False, 28), ("Lower", S, 28), ("Lower", S, 33)},
    "\\": {("Lower", False, 34)},
    "|": {("Lower", False, 29), ("Lower", S, 29), ("Lower", S, 34)},
    ";": {("Base", False, 22)},
    ":": {("Base", S, 22)},
    "'": {("Base", False, 45), ("Lower", False, 45)},
    '"': {("Base", S, 45), ("Lower", S, 45)},
    "`": {("Base", False, 38), ("Lower", False, 0), ("Lower", False, 38)},
    "~": {("Base", S, 38), ("Lower", S, 0), ("Lower", S, 38)},
}  # fmt: skip


def start(mode):
    """A board just after boot; in JIS mode after switching with the keys."""
    b = Board(KM)
    if mode == "JIS":
        b.run(gs.JIS_PREFIX)
    return b


def held(mode, context, t=1000):
    """A board with the context's Spaces held past the tapping term."""
    b = start(mode)
    for i, pos in enumerate(HELD[context]):
        b.press(pos, t + 30 * i)
    b.wait(t + 300)
    return b


def report(mode, context, shift, pos, extra=()):
    """The first report the host gets for a tap of pos while the context, the
    extra keys and (if shift) the left Shift are held: (modifiers, keys), with
    the keys as (page, usage); None for no report. And the other actions."""
    b = held(mode, context)
    t = b.now
    for i, other in enumerate(extra):
        b.press(other, t + 5 * i)
    if shift:
        b.press(LSHFT, t + 20)
    before = len(b.reports)
    b.press(pos, t + 50)
    b.release(pos, t + 80)
    if not b.reports[before:]:
        return None, tuple(b.actions)
    page, mods, keys = b.reports[before]
    return (mods, tuple((page, k) for k in keys if k)), tuple(b.actions)


def char(r, table):
    """The character the host types for the report, None for no character."""
    if r is None:
        return None
    mods, keys = r
    if len(keys) != 1 or mods & ~SHIFT_BITS:
        return None
    page, use = keys[0]
    if page != KEYBOARD_PAGE or use not in table:
        return None
    return table[use][1 if mods & SHIFT_BITS else 0]


def free(context, shift):
    """Every position that is not held in the state."""
    busy = set(HELD[context]) | ({LSHFT} if shift else set())
    return [p for p in POSITIONS if p not in busy]


def ways(mode, table, contexts=CONTEXTS):
    """character -> {(context, shift, position)} that types it."""
    out = {}
    for context in contexts:
        for shift in (False, True):
            for pos in free(context, shift):
                c = char(report(mode, context, shift, pos)[0], table)
                if c is not None:
                    out.setdefault(c, set()).add((context, shift, pos))
    return out


US_WAYS = ways("US", hosts.US)


def got(layer, pos):
    b = KM.layers[LAYER[layer]][pos]
    return b.behavior, b.params


@pytest.mark.parametrize(
    "pos",
    [p for p in range(48) if p not in MACRO_SLOTS.values()],
    ids=lambda p: f"p{p}",
)
def test_base_layer_holds_the_layout(pos):
    """Each of the 46 keys of the base layer (the corners are the macro slots)
    against the layout written out above; the Spaces with their layers."""
    assert got("US_BASE", pos) == EXPECTED["US_BASE"][pos]
    jis = got("JIS_BASE", pos)
    if pos == 41:
        assert jis == ("lt_spc", (3, SPACE_KEY))  # JIS_LOWER
    elif pos in JIS_BASE_KEYS:
        assert KM.compatible(jis[0]) == "zmk,behavior-mod-morph"
    else:
        assert jis == T


@pytest.mark.parametrize("layer", ("US_LOWER", "RAISE", "ADJUST"))
def test_upper_layers_hold_the_layout(layer):
    wrong = [pos for pos in range(48) if got(layer, pos) != EXPECTED[layer][pos]]
    assert wrong == [], (layer, wrong)
    if layer == "US_LOWER":
        trans = [pos for pos in range(48) if got("JIS_LOWER", pos) == T]
        assert trans == [pos for pos in range(48) if EXPECTED[layer][pos] == T]


@pytest.mark.parametrize("mode", MODES)
def test_symbols_are_typed_from_the_layout(mode):
    """The 22 symbols on Base and Lower, from the keys written out above, in
    US mode on a US host and in JIS mode on a JIS host."""
    for table in (
        (hosts.US,) if mode == "US" else (hosts.WINDOWS_JIS, hosts.MACOS_JIS_BACKSLASH)
    ):
        places = US_WAYS if mode == "US" else ways(mode, table, ("Base", "Lower"))
        for symbol, expected in REACH.items():
            found = {p for p in places[symbol] if p[0] in ("Base", "Lower")}
            assert found == expected, (mode, symbol)


def test_layers_in_order():
    assert KM.layer_names == list(LAYER_ORDER) == list(g.LAYERS)
    assert all(len(layer) == 48 for layer in KM.layers)
    # the JIS layers sit right above the US layer they stand for
    assert (
        LAYER["JIS_BASE"] == LAYER["US_BASE"] + 1
        and LAYER["JIS_LOWER"] == LAYER["US_LOWER"] + 1
    )
    assert max(LAYER.values()) == LAYER["ADJUST"]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("context", CONTEXTS)
def test_space_holds_reach_each_layer(mode, context):
    b = held(mode, context)
    lower = "JIS_LOWER" if mode == "JIS" else "US_LOWER"
    base = {LAYER["US_BASE"]} | ({LAYER["JIS_BASE"]} if mode == "JIS" else set())
    expected = {
        "Base": base,
        "Lower": base | {LAYER[lower]},
        "Raise": base | {LAYER["RAISE"]},
        "Adjust": base | {LAYER[lower], LAYER["RAISE"], LAYER["ADJUST"]},
    }[context]
    assert b.state == expected
    # tapped, each Space types a space in every mode
    for pos in (LSPC, RSPC):
        assert report(mode, "Base", False, pos)[0] == (0, ((7, 0x2C),))


@pytest.mark.parametrize("left_first", (True, False))
def test_us_jis_toggle_goes_both_ways_and_leaves_no_layer_on(left_first):
    b = Board(KM)
    t = 1000
    for expected in ({0, 1}, {0}, {0, 1}, {0}):
        first, second = (LSPC, RSPC) if left_first else (RSPC, LSPC)
        b.press(first, t)
        b.press(second, t + 30)
        b.wait(t + 300)
        assert LAYER["ADJUST"] in b.state
        b.press(TOG, t + 340)
        b.release(TOG, t + 380)
        b.release(first, t + 500)
        b.release(second, t + 550)
        assert b.state == expected
        assert b.locks == expected - {0}
        assert b.locked_by_conditional == 0
        assert b.held == set() and b.keys == [] and b.explicit == 0
        assert not any(k == 0x2C for _, _, keys in b.reports for k in keys)
        # the next key goes to the mode just chosen: Shift + ; is : on either host
        before = len(b.reports)
        b.press(LSHFT, t + 600)
        b.press(g.position(";"), t + 620)
        b.release(g.position(";"), t + 640)
        b.release(LSHFT, t + 660)
        jis = expected == {0, 1}
        _, mods, keys = b.reports[before + 1]
        assert (mods, keys[0]) == ((0, 0x34) if jis else (2, 0x33))
        t += 1000


def test_conditional_layers():
    assert sorted(KM.conditional, key=lambda c: sorted(c[0])) == [
        (frozenset({LAYER["US_LOWER"], LAYER["RAISE"]}), LAYER["ADJUST"]),
        (frozenset({LAYER["JIS_LOWER"], LAYER["RAISE"]}), LAYER["ADJUST"]),
    ]


def test_space_hold_tap_settings():
    node = KM.behaviors["lt_spc"]
    p = node.props
    assert KM.compatible("lt_spc") == "zmk,behavior-hold-tap"
    assert p["flavor"] == '"balanced"'
    assert (
        numbers(p["tapping-term-ms"]) == [200] == [g.SPACE_HOLD_TAP["tapping-term-ms"]]
    )
    assert numbers(p["quick-tap-ms"]) == [150] == [g.SPACE_HOLD_TAP["quick-tap-ms"]]
    # retro-tap typed a Space when both Spaces were held and let go in two of
    # the four orders (tests/test_keysim.py); a hold past the term types nothing
    assert "retro-tap" not in p and not g.SPACE_HOLD_TAP.get("retro-tap")
    for prop in (
        "require-prior-idle-ms",
        "hold-trigger-key-positions",
        "hold-while-undecided",
        "global-quick-tap",
    ):
        assert prop not in p, prop
    assert [b.behavior for b in bindings(p["bindings"])] == ["mo", "kp"]
    space = 0x7002C
    us, jis = KM.layers[LAYER["US_BASE"]], KM.layers[LAYER["JIS_BASE"]]
    assert us[LSPC].params == (LAYER["US_LOWER"], space)
    assert us[RSPC].params == (LAYER["RAISE"], space)
    assert (
        jis[LSPC].params == (LAYER["JIS_LOWER"], space)
        and jis[RSPC].behavior == "trans"
    )
    # no other hold-tap: the modifiers are keys of their own
    holds = {
        b.behavior for layer in KM.layers for b in layer if b.behavior in KM.behaviors
    }
    assert {h for h in holds if KM.compatible(h) == "zmk,behavior-hold-tap"} == {
        "lt_spc"
    }


def test_combos_for_eisu_and_kana():
    layout = dts("nano_left")
    keys = re.findall(
        r"< &key_physical_attrs 0x64 0x64 (0x[0-9a-f]+) (0x[0-9a-f]+) ", layout
    )
    keys = [(int(x, 0) // 100, int(y, 0) // 100) for x, y in keys]
    transform = numbers(
        re.search(r"keymap_transform_0 \{.*?map = (<[^>]*>);", layout, re.DOTALL)[1]
    )
    assert len(keys) == len(transform) == 48
    # the compiled transform is the board's matrix wiring (gen_devicetree.py)
    m = gen_devicetree.PINMAP["matrix"]
    wiring = [
        (r << 8) | c
        for row in gen_devicetree.transform(m["rows"], m["cols"])
        for r, c in row
    ]
    assert transform == wiring
    found = {}
    for combo in KM.combos:
        positions = numbers(combo.props["key-positions"])
        (binding,) = bindings(combo.props["bindings"])
        found[combo.name] = positions, binding
        assert numbers(combo.props["timeout-ms"]) == [50] == [g.COMBO_TIMEOUT_MS]
        assert numbers(combo.props["layers"]) == [LAYER["US_BASE"], LAYER["JIS_BASE"]]
        assert (
            "require-prior-idle-ms" not in combo.props
            and "slow-release" not in combo.props
        )
    letters = {"D": 0x70007, "F": 0x70009, "J": 0x7000D, "K": 0x7000E}
    for name, (a, b), code in (("eisu", "DF", 0x70091), ("kana", "JK", 0x70090)):
        positions, binding = found[name]
        assert binding.behavior == "kp" and binding.params == (code,)
        # the positions are D and F (J and K) on the base layer, home row of each hand
        assert [KM.layers[0][p].params[0] for p in positions] == [
            letters[a],
            letters[b],
        ]
        assert [keys[p] for p in positions] == [divmod(p, 12)[::-1] for p in positions]
        assert all(keys[p][1] == 1 for p in positions)
        assert positions == [g.position(a), g.position(b)]
    assert set(found) == {"eisu", "kana"}


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("context", CONTEXTS)
def test_combos_work_on_the_base_layers_only(mode, context):
    """combo.c takes a combo only when the highest active layer is in its
    layers: D and F pressed 10 ms apart send LANG2 on Base only."""
    b = held(mode, context)
    t = b.now
    before = len(b.reports)
    d, f = g.position("D"), g.position("F")
    b.press(d, t + 10)
    b.press(f, t + 20)
    b.release(d, t + 60)
    b.release(f, t + 70)
    sent = {k for _, _, keys in b.reports[before:] for k in keys if k}
    if context == "Base":
        assert 0x91 in sent and not sent & {0x07, 0x09}  # LANG2, no d or f
    else:
        assert 0x91 not in sent


def test_combo_kconfig_and_sources():
    cfg = config("nano_left")
    assert int(cfg["CONFIG_ZMK_COMBO_MAX_PRESSED_COMBOS"]) >= 1
    # deprecated sizes: 0 lets ZMK size the tables from the devicetree
    assert (
        cfg["CONFIG_ZMK_COMBO_MAX_COMBOS_PER_KEY"]
        == cfg["CONFIG_ZMK_COMBO_MAX_KEYS_PER_COMBO"]
        == "0"
    )
    assert cfg["CONFIG_ZMK_BEHAVIOR_HOLD_TAP"] == "y"
    assert cfg["CONFIG_ZMK_SPLIT_ROLE_CENTRAL"] == "y"
    # the model's report sizes are the build's
    assert cfg["CONFIG_ZMK_HID_REPORT_TYPE_HKRO"] == "y"
    assert int(cfg["CONFIG_ZMK_HID_KEYBOARD_REPORT_SIZE"]) == 6
    assert int(cfg["CONFIG_ZMK_HID_CONSUMER_REPORT_SIZE"]) == 6
    assert cfg.get("CONFIG_ZMK_HID_SEPARATE_MOD_RELEASE_REPORT", "n") == "n"
    _, sources = linked("nano_left")
    for src in (
        ("zmk", "src/combo.c"),
        ("zmk", "src/conditional_layer.c"),
        ("zmk", "src/behaviors/behavior_hold_tap.c"),
        ("zmk", "src/behaviors/behavior_mod_morph.c"),
        ("zmk", "src/behaviors/behavior_toggle_layer.c"),
        ("nano", "src/behavior_unshifted_tap.c"),
    ):
        assert sources.get(src, 0) > 0, src


def test_listeners_run_in_the_models_order():
    """Link order of the listeners (event_manager.c walks them by address): a
    press during an undecided Space reaches the combos only after the hold-tap
    has decided, so a combo sees the layer the press will use; a key code
    reaches hold-tap and combos before hid_listener sends it."""
    symbols, _ = linked("nano_left")
    order = [
        symbols[f"zmk_event_sub_{name}{event}"]
        for name, event in (
            ("behavior_hold_tap", "zmk_keycode_state_changed"),
            ("behavior_hold_tap", "zmk_position_state_changed"),
            ("combo", "zmk_keycode_state_changed"),
            ("combo", "zmk_position_state_changed"),
            ("conditional_layer", "zmk_layer_state_changed"),
            ("hid_listener", "zmk_keycode_state_changed"),
            ("keymap", "zmk_position_state_changed"),
        )
    ]
    assert None not in order
    assert all(a < b for a, b in itertools.pairwise(order)), order
    assert [name for name, _ in Board.SUBSCRIPTIONS] == [
        "behavior_hold_tap",
        "behavior_hold_tap",
        "combo",
        "combo",
        "conditional_layer",
        "hid_listener",
        "keymap",
    ]


@pytest.mark.parametrize(
    "table",
    ("Windows JIS", "macOS JIS（¥ キーを \\ に設定）"),
    ids=("windows", "macos-backslash"),
)
def test_jis_mode_types_what_us_mode_types_on_every_key(table):
    """Every key that is not held, in every state and Shift: US mode on a US
    host and JIS mode on a JIS host give the same character, or the same
    report and actions."""
    for context in CONTEXTS:
        for shift in (False, True):
            for pos in free(context, shift):
                us, us_actions = report("US", context, shift, pos)
                jis, jis_actions = report("JIS", context, shift, pos)
                where = (context, shift, pos)
                expected = char(us, hosts.US)
                if expected is None:
                    assert jis == us, where
                    if pos != TOG:
                        assert jis_actions == us_actions, where
                else:
                    assert char(jis, hosts.JIS_HOSTS[table]) == expected, where


def test_macos_default_types_yen_for_backslash_only():
    differ = set()
    for c, places in US_WAYS.items():
        for context, shift, pos in places:
            got = char(report("JIS", context, shift, pos)[0], hosts.MACOS_JIS)
            if got != c:
                differ.add((c, got))
    assert differ == {("\\", "¥")}


@pytest.mark.parametrize("symbol", SYMBOLS)
def test_each_symbol_key_and_shift(symbol):
    places = US_WAYS[symbol]
    # reachable from the base or the Lower layer
    assert {c for c, _, _ in places} & {"Base", "Lower"}, symbol
    for context, shift, pos in places:
        us, _ = report("US", context, shift, pos)
        jis, _ = report("JIS", context, shift, pos)
        for r, (use, shifted) in ((us, US_KEY[symbol]), (jis, JIS_KEY[symbol])):
            mods, keys = r
            assert keys == ((0x07, use),), (symbol, context, shift, pos, r)
            assert bool(mods & SHIFT_BITS) == shifted and not mods & ~SHIFT_BITS, (
                symbol,
                r,
            )
    # what each JIS host types for the key
    use, shifted = JIS_KEY[symbol]
    assert hosts.WINDOWS_JIS[use][shifted] == symbol
    assert hosts.MACOS_JIS_BACKSLASH[use][shifted] == symbol
    assert hosts.MACOS_JIS[use][shifted] == ("¥" if symbol == "\\" else symbol)


def test_backslash_differs_by_host_as_documented():
    use, shifted = JIS_KEY["\\"]
    assert (use, shifted) == (0x89, False)  # INT3, the ¥ key
    assert hosts.WINDOWS_JIS[use][0] == "\\"
    assert hosts.MACOS_JIS[use][0] == "¥"
    assert hosts.MACOS_JIS_BACKSLASH[use][0] == "\\"
    # | and _ are the same on both
    assert hosts.WINDOWS_JIS[0x89][1] == hosts.MACOS_JIS[0x89][1] == "|"
    assert hosts.WINDOWS_JIS[0x87][1] == hosts.MACOS_JIS[0x87][1] == "_"
    # ] and } on NON_US_HASH: both hosts read 0x31 the same way
    for table in (hosts.WINDOWS_JIS, hosts.MACOS_JIS):
        assert table[0x32] == table[0x31] == ("]", "}")


@pytest.mark.parametrize("layer", ("RAISE", "ADJUST"))
def test_raise_and_adjust_hold_none_of_the_symbols(layer):
    for b in KM.layers[LAYER[layer]]:
        assert b.behavior in {
            "trans",
            "kp",
            "bt",
            "out",
            "tog",
            "bootloader",
            "sys_reset",
        }, b
        if b.behavior == "kp":
            page, use = (b.params[0] >> 16) & 0xFF, b.params[0] & 0xFFFF
            assert not (page == 0x07 and use in hosts.US), b


@pytest.mark.parametrize("mode", MODES)
def test_every_symbol_has_the_same_fingering_in_both_modes(mode):
    places = ways(mode, hosts.US if mode == "US" else hosts.WINDOWS_JIS)
    for symbol in SYMBOLS:
        assert places[symbol] == US_WAYS[symbol], symbol


MORPHS = {
    label
    for label, node in KM.behaviors.items()
    if node.props["compatible"] == '"zmk,behavior-mod-morph"'
}


def test_mod_morphs_keep_shift_and_cmd_ctrl_and_opt():
    """No mod-morph masks a modifier: keep-mods is both Shifts, so ZMK's global
    mask (hid.c) is never left set while a symbol key is held. A JIS key that
    goes without Shift is the unshifted tap."""
    assert len(MORPHS) == 15
    unshifted = set()
    for label in MORPHS:
        node = KM.behaviors[label]
        assert numbers(node.props["mods"]) == [SHIFT_BITS]
        assert numbers(node.props["keep-mods"]) == [SHIFT_BITS]
        normal, shifted = bindings(node.props["bindings"])
        assert normal.behavior == "kp"
        assert shifted.behavior in ("kp", "unshifted_tap")
        if shifted.behavior == "unshifted_tap":
            unshifted.add(shifted.params[0] & 0xFFFF)
        else:  # the held Shift types the character: no Shift of its own
            assert shifted.params[0] >> 24 == 0, label
    assert KM.compatible("unshifted_tap") == "e-sp9,behavior-unshifted-tap"
    # @ (LBKT), ^ (EQUAL) and : (SQT) only
    assert unshifted == {0x2F, 0x2E, 0x34}
    positions = [
        (layer, pos)
        for layer in ("JIS_BASE", "JIS_LOWER")
        for pos, b in enumerate(KM.layers[LAYER[layer]])
        if b.behavior in MORPHS
    ]
    assert len(positions) == len(MORPHS) == 4 + 11  # base 4, Lower 11
    for layer, pos in positions:
        context = "Base" if layer == "JIS_BASE" else "Lower"
        for shift in (False, True):
            r, _ = report("JIS", context, shift, pos, extra=(LCTRL, LALT, LGUI))
            assert r[0] & 0x0D == 0x0D, (layer, pos, shift, r)


def shared_mod_morphs(layers):
    """Mod-morphs that two positions can press at once: {label: positions}.

    behavior_mod_morph.c keeps one pressed binding per instance; while one key
    holds it, a second key on it is refused ("Can't press the same mod-morph
    twice") and types nothing, and the first release ends both. A mod-morph
    reached from two positions in one of the 8 states (US or JIS, Base, Lower,
    Raise or Adjust held) is one of these, and so is a mod-morph on two
    positions of any layers: a key held while the layer changes keeps the
    binding of its press (keymap.c), so a key of the new layer could press the
    same instance."""
    shared = {}
    for mode in MODES:
        for context in CONTEXTS:
            seen = {}
            for pos in POSITIONS:
                for layer in layers_on(mode, context):
                    b = layers[layer][pos]
                    if b.behavior != "trans":
                        break
                if b.behavior in MORPHS:
                    seen.setdefault(b.behavior, set()).add(pos)
            for label, where in seen.items():
                if len(where) > 1:
                    shared.setdefault(label, set()).update(where)
    anywhere = {}
    for layer in layers:
        for pos, b in enumerate(layer):
            if b.behavior in MORPHS:
                anywhere.setdefault(b.behavior, set()).add(pos)
    for label, where in anywhere.items():
        if len(where) > 1:
            shared.setdefault(label, set()).update(where)
    return shared


def test_no_two_keys_share_a_mod_morph():
    """Every mod-morph of the compiled keymap is on one position only, in each
    of the 8 states and across all layers; none is a combo's binding or inside
    another mod-morph. With c5fa79e's sharing put back (Lower's ` and - on the
    base layer's mod-morphs), the check finds both."""
    assert shared_mod_morphs(KM.layers) == {}
    on_one_key = {
        b.behavior for layer in KM.layers for b in layer if b.behavior in MORPHS
    }
    assert on_one_key == MORPHS
    for combo in KM.combos:
        assert not {b.behavior for b in bindings(combo.props["bindings"])} & MORPHS
    for label in MORPHS:
        inner = bindings(KM.behaviors[label].props["bindings"])
        assert not {b.behavior for b in inner} & MORPHS
    old = [list(layer) for layer in KM.layers]
    jis_base, jis_lower = old[LAYER["JIS_BASE"]], old[LAYER["JIS_LOWER"]]
    jis_lower[0], jis_lower[30] = jis_base[38], jis_base[46]
    assert shared_mod_morphs(old) == {
        jis_base[38].behavior: {0, 38},
        jis_base[46].behavior: {30, 46},
    }


def test_shortcuts_with_shift_change_in_jis_mode():
    """Documented: Cmd+Shift+; sends Cmd and the : key, Ctrl+Shift+2 Ctrl and @."""
    semi = g.position(";")
    assert report("US", "Base", True, semi, extra=(LGUI,))[0] == (
        0x08 | 0x02,
        ((0x07, 0x33),),
    )
    assert report("JIS", "Base", True, semi, extra=(LGUI,))[0] == (
        0x08,
        ((0x07, 0x34),),
    )
    two = 2  # row 0, column 2 of Lower
    assert report("US", "Lower", True, two, extra=(LCTRL,))[0] == (
        0x01 | 0x02,
        ((0x07, 0x1F),),
    )
    assert report("JIS", "Lower", True, two, extra=(LCTRL,))[0] == (
        0x01,
        ((0x07, 0x2F),),
    )
    quote = g.position("'")
    assert report("JIS", "Base", False, quote, extra=(LGUI,))[0] == (
        0x08 | 0x02,
        ((0x07, 0x24),),
    )


def test_unshifted_tap_sends_the_held_shift_again():
    """Shift+2 in JIS mode: @ without Shift, pressed and released, then the
    held Shift again; nothing is left masked."""
    b = held("JIS", "Lower")
    t = b.now
    b.press(LSHFT, t)
    before = len(b.reports)
    b.press(2, t + 50)
    assert b.reports[before:] == [
        (7, 0x00, (0x2F, 0, 0, 0, 0, 0)),
        (7, 0x00, (0, 0, 0, 0, 0, 0)),
        (7, 0x02, (0, 0, 0, 0, 0, 0)),
    ]
    assert b.masked == 0
    b.release(2, t + 100)
    assert len(b.reports) == before + 3  # the release sends nothing


@pytest.mark.parametrize("token", MACRO_SLOTS)
def test_macro_slots_are_the_table_at_the_top(token):
    """Each corner key is what the MACROS table of gen_keymap.py says now, as
    shipped (&none) or as the owner set it (firmware/README.md, マクロ枠), and
    is transparent on every other layer. An empty slot (&none) sends nothing in
    any state of either mode; &kp sends its key and modifiers; any other
    behavior is called with the slot's position."""
    pos = MACRO_SLOTS[token]
    assert g.position(token) == pos
    binding = g.MACROS[token]["binding"]
    assert got("US_BASE", pos) == compiled(binding)
    for layer in LAYER_ORDER[1:]:
        assert got(layer, pos) == T, (layer, token)
    behavior, params = compiled(binding)
    for mode in MODES:
        for context in CONTEXTS:
            r, actions = report(mode, context, False, pos)
            if behavior == "none":
                assert (r, actions) == (None, ()), (mode, context)
            elif behavior == "kp":
                page, use, mods = (
                    (params[0] >> 16) & 0xFF,
                    params[0] & 0xFFFF,
                    params[0] >> 24,
                )
                assert r == (mods, ((page, use),)), (mode, context)
            else:
                assert actions[0][:3] == (KM.device(behavior), params, True)


def test_right_half_runs_no_keymap():
    """The right half only scans and sends positions; the left half runs the
    keymap, the combos and the hold-taps."""
    symbols, sources = linked("nano_right")
    for name in ("behavior_hold_tap", "combo", "keymap"):
        assert symbols[f"zmk_event_sub_{name}zmk_position_state_changed"] is None
    for src in (
        ("zmk", "src/keymap.c"),
        ("zmk", "src/combo.c"),
        ("zmk", "src/behaviors/behavior_hold_tap.c"),
        ("zmk", "src/behaviors/behavior_mod_morph.c"),
        ("nano", "src/behavior_unshifted_tap.c"),
    ):
        assert src not in sources, src


def test_parameters_follow_modifiers_h():
    assert param("LC(LA(SPACE))") == 0x0507002C
    assert param("LS(MINUS)") == 0x0207002D
    assert param("LG(LS(N4))") == 0x0A070021
    assert param("RA(RS(RC(RG(A))))") == 0xF0070004
    assert compiled("&kp LC(LA(SPACE))") == ("kp", (0x0507002C,))
    assert compiled("&my_macro") == ("my_macro", ())
    assert compiled("&lt_spc JIS_LOWER SPACE") == ("lt_spc", (3, 0x7002C))


def test_compiled_keymap_is_the_generated_keymap():
    """Every binding of every layer in the build record is what gen_keymap.py
    writes today, and so are the mod-morphs and the hold-tap."""
    flat, morphs = g.bindings()
    for name in g.LAYERS:
        got = [(b.behavior, b.params) for b in KM.layers[LAYER[name]]]
        assert got == [compiled(b) for b in flat[name]], name
    for label, (normal, shifted) in morphs.items():
        node = KM.behaviors[label]
        expected = [compiled(normal), compiled(shifted)]
        assert [
            (b.behavior, b.params) for b in bindings(node.props["bindings"])
        ] == expected
    assert set(morphs) == MORPHS
    props = KM.behaviors["lt_spc"].props
    for key, value in g.SPACE_HOLD_TAP.items():
        if isinstance(value, bool):
            assert (key in props) == value, key
        elif isinstance(value, int):
            assert numbers(props[key]) == [value], key
        else:
            assert props[key] == f'"{value}"', key
    assert ("retro-tap" in props) == bool(g.SPACE_HOLD_TAP.get("retro-tap"))


# --- the figure ---------------------------------------------------------------


class Boards(HTMLParser):
    """The boards of keymap.html: (context, mode) -> [(label, kind)] by position."""

    def __init__(self):
        super().__init__()
        self.boards = {}
        self.key = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "data-context" in a:
            self.board = self.boards.setdefault(
                (a["data-context"], a["data-mode"]), [None] * 48
            )
        if "data-pos" in a:
            self.key = (int(a["data-pos"]), a["class"].split()[1])
            self.board[self.key[0]] = ("", self.key[1])

    def handle_endtag(self, tag):
        if tag == "div":
            self.key = None

    def handle_data(self, data):
        if self.key:
            pos, kind = self.key
            self.board[pos] = (self.board[pos][0] + data, kind)


def layers_on(mode, context):
    """The layers keymap.c looks through, top first."""
    lower = {"US": "US_LOWER", "JIS": "JIS_LOWER"}[mode]
    names = {
        "Base": [],
        "Lower": [lower],
        "Raise": ["RAISE"],
        "Adjust": ["ADJUST", "RAISE", lower],
    }[context]
    names += ["JIS_BASE", "US_BASE"] if mode == "JIS" else ["US_BASE"]
    return [LAYER[n] for n in names]


def effective(mode, context, pos):
    for layer in layers_on(mode, context):
        b = KM.layers[layer][pos]
        if b.behavior != "trans":
            return layer, b
    raise AssertionError((mode, context, pos))


LABELS = {}
for _binding, _label, _kind in g.KEYS.values():
    if _binding != "&trans":
        LABELS.setdefault(_label, set()).add(compiled(_binding))


@pytest.mark.parametrize("mode", MODES)
def test_figure_shows_what_each_key_does(mode):
    """Every key of the 6 boards of keymap.html, in US mode and in JIS mode:
    the label is what the compiled keymap does there with the board's Spaces
    held. A character key types the label's character on that mode's host,
    with and without Shift, as a US host types it from the key the label
    names; any other key is the binding the label stands for. A dashed key is
    transparent on the layer the board holds."""
    figure = Boards()
    figure.feed(g.HTML.read_text())
    assert len(figure.boards) == 6
    host = hosts.US if mode == "US" else hosts.WINDOWS_JIS
    for (context, _board_mode), keys in figure.boards.items():
        for pos, (label, kind) in enumerate(keys):
            where = (mode, context, _board_mode, pos, label)
            _, binding = effective(mode, context, pos)
            top = layers_on(mode, context)[0]
            if context != "Base":
                assert (kind == "trans") == (KM.layers[top][pos].behavior == "trans")
            token = [t for t, spec in g.KEYS.items() if spec[1] == label]
            us_chars = {
                g.us_chars(g.KEYS[t][0].split()[1])
                for t in token
                if g.KEYS[t][0].startswith("&kp ")
            } - {None}
            if us_chars:
                (expected,) = us_chars
                if pos in HELD[context]:
                    continue
                got = tuple(
                    char(report(mode, context, shift, pos)[0], host)
                    for shift in (False, True)
                )
                assert got == expected, where
            else:
                b = (binding.behavior, binding.params)
                if mode == "JIS" and b[0] == "lt_spc" and b[1][0] == LAYER["JIS_LOWER"]:
                    b = ("lt_spc", (LAYER["US_LOWER"], b[1][1]))
                assert b in LABELS[label], where
