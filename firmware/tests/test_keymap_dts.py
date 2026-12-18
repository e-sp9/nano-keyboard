# SPDX-License-Identifier: MIT
"""The keymap as the build compiled it (firmware/record/nano_left.dts), played
through the ZMK model in zmk_model.py, against what each host types
(firmware/keymap/host_layouts.py).

The left half is the central: it runs the keymap, the combos and the
hold-taps, and sends the reports to the host.
"""

import re

import gen_devicetree
import gen_keymap as g
import host_layouts as hosts
import pytest
from record import config, dts, linked
from zmk_model import SHIFT_BITS, Board, Keymap, bindings, numbers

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
SKIP = {LSPC, RSPC, LSHFT}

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


def toggle_jis(board):
    """Both Spaces held (Adjust), US⇔JIS, then both released."""
    board.press(LSPC, hold=True)
    board.press(RSPC, hold=True)
    assert LAYER["ADJUST"] in board.state
    board.tap(TOG)
    board.release(LSPC)
    board.release(RSPC)


def board(mode, context, shift=False, extra=()):
    b = Board(KM)
    if mode == "JIS":
        toggle_jis(b)
    if context in ("Lower", "Adjust"):
        b.press(LSPC, hold=True)
    if context in ("Raise", "Adjust"):
        b.press(RSPC, hold=True)
    for pos in extra:
        b.press(pos)
    if shift:
        b.press(LSHFT)
    return b


def report(mode, context, shift, pos, extra=()):
    b = board(mode, context, shift, extra)
    r = b.tap(pos)
    return r, tuple(b.actions)


def char(r, table):
    """The character the host types for the report, None for no character."""
    if r is None:
        return None
    mods, keys = r
    if len(keys) != 1 or mods & ~SHIFT_BITS:
        return None
    page, use = keys[0]
    if page != 0x07 or use not in table:
        return None
    return table[use][1 if mods & SHIFT_BITS else 0]


def ways(mode, table):
    """character -> {(context, shift, position)} that types it."""
    out = {}
    for context in CONTEXTS:
        for shift in (False, True):
            for pos in range(48):
                if pos in SKIP:
                    continue
                c = char(report(mode, context, shift, pos)[0], table)
                if c is not None:
                    out.setdefault(c, set()).add((context, shift, pos))
    return out


US_WAYS = ways("US", hosts.US)


def test_layers_in_order():
    assert KM.layer_names == list(g.LAYERS)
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
    b = board(mode, context)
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
    assert board(mode, "Base").tap(LSPC) == (0, ((0x07, 0x2C),))
    assert board(mode, "Base").tap(RSPC) == (0, ((0x07, 0x2C),))


@pytest.mark.parametrize("left_first", (True, False))
def test_us_jis_toggle_goes_both_ways_and_leaves_no_layer_on(left_first):
    b = Board(KM)
    for expected in ({0, 1}, {0}, {0, 1}, {0}):
        first, second = (LSPC, RSPC) if left_first else (RSPC, LSPC)
        b.press(first, hold=True)
        b.press(second, hold=True)
        assert LAYER["ADJUST"] in b.state
        b.tap(TOG)
        b.release(first)
        b.release(second)
        assert b.state == expected
        assert b.locks == expected - {0}
        assert b.locked_by_conditional == set()
        assert b.held == {} and b.keys == [] and b.explicit == 0
        # the next key goes to the mode just chosen: Shift + ; is : on either host
        b.press(LSHFT)
        jis = expected == {0, 1}
        assert b.tap(g.position(";")) == (
            (0, ((7, 0x34),)) if jis else (2, ((7, 0x33),))
        )
        b.release(LSHFT)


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
    assert p["retro-tap"] is True
    assert "require-prior-idle-ms" not in p and "hold-trigger-key-positions" not in p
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
    """combo.c takes a combo only when the highest active layer is in its layers."""
    layers = numbers(KM.combos[0].props["layers"])
    assert (board(mode, context).highest() in layers) == (context == "Base")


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
    _, sources = linked("nano_left")
    for src in (
        "src/combo.c",
        "src/conditional_layer.c",
        "src/behaviors/behavior_hold_tap.c",
        "src/behaviors/behavior_mod_morph.c",
        "src/behaviors/behavior_toggle_layer.c",
    ):
        assert sources.get(("zmk", src), 0) > 0, src  # fmt: skip


def test_hold_tap_sees_a_press_before_combos_and_the_keymap():
    """Link order of the listeners: a press during an undecided Space reaches the
    combos only after the hold-tap has decided, so a combo sees the layer that
    the press will use (behavior_hold_tap.c captures and re-raises it)."""
    symbols, _ = linked("nano_left")
    order = [
        symbols[f"zmk_event_sub_{name}zmk_position_state_changed"]
        for name in ("behavior_hold_tap", "combo", "keymap")
    ]
    assert None not in order and order == sorted(order)


@pytest.mark.parametrize(
    "table",
    ("Windows JIS", "macOS JIS（¥ キーを \\ に設定）"),
    ids=("windows", "macos-backslash"),
)
def test_jis_mode_types_what_us_mode_types_on_every_key(table):
    """Every key in every layer and Shift state: US mode on a US host and JIS
    mode on a JIS host give the same character, or the same report."""
    for context in CONTEXTS:
        for shift in (False, True):
            for pos in range(48):
                if pos in SKIP:
                    continue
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


def test_mod_morphs_keep_cmd_ctrl_and_opt():
    morphs = {
        label
        for label, node in KM.behaviors.items()
        if node.props["compatible"] == '"zmk,behavior-mod-morph"'
    }
    assert len(morphs) == 13
    for label in morphs:
        node = KM.behaviors[label]
        assert numbers(node.props["mods"]) == [SHIFT_BITS]
        assert numbers(node.props["keep-mods"]) == [
            0
        ]  # masks the Shifts and nothing else
    positions = [
        (layer, pos)
        for layer in ("JIS_BASE", "JIS_LOWER")
        for pos, b in enumerate(KM.layers[LAYER[layer]])
        if b.behavior in morphs
    ]
    assert len(positions) == 4 + 13 - 2  # base 4, Lower 11; ` and - are on both
    for layer, pos in positions:
        context = "Base" if layer == "JIS_BASE" else "Lower"
        for shift in (False, True):
            r, _ = report("JIS", context, shift, pos, extra=(LCTRL, LALT, LGUI))
            assert r[0] & 0x0D == 0x0D, (layer, pos, shift, r)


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


def test_macro_slots_are_the_table_at_the_top():
    base = KM.layers[LAYER["US_BASE"]]
    for token, pos in (("MACRO1", 36), ("MACRO2", 47)):
        assert g.position(token) == pos  # row 3, columns 0 and 11
        binding = g.MACROS[token]["binding"]
        assert base[pos].behavior == binding.split()[0][1:]
        for layer in g.LAYERS[1:]:
            assert KM.layers[LAYER[layer]][pos].behavior == "trans", (layer, token)
        if binding == "&none":  # as shipped: nothing is sent
            assert (
                board("US", "Base").tap(pos) is None
                and board("JIS", "Base").tap(pos) is None
            )


def test_right_half_runs_no_keymap():
    """The right half only scans and sends positions; the left half runs the
    keymap, the combos and the hold-taps."""
    symbols, sources = linked("nano_right")
    for name in ("behavior_hold_tap", "combo", "keymap"):
        assert symbols[f"zmk_event_sub_{name}zmk_position_state_changed"] is None
    for src in (
        "src/keymap.c",
        "src/combo.c",
        "src/behaviors/behavior_hold_tap.c",
        "src/behaviors/behavior_mod_morph.c",
    ):
        assert ("zmk", src) not in sources, src  # fmt: skip


# ZMK key names the generator uses -> (page << 16 | usage), keys.h of ZMK 603bc3c
NAMED = {
    "TAB": 0x7002B, "ESC": 0x70029, "BSPC": 0x7002A, "DEL": 0x7004C, "RET": 0x70028,
    "SPACE": 0x7002C, "LCTRL": 0x700E0, "LSHFT": 0x700E1, "LALT": 0x700E2, "LGUI": 0x700E3,
    "RSHFT": 0x700E5, "RALT": 0x700E6, "RGUI": 0x700E7, "LEFT": 0x70050, "DOWN": 0x70051,
    "UP": 0x70052, "RIGHT": 0x7004F, "HOME": 0x7004A, "END": 0x7004D, "PG_UP": 0x7004B,
    "PG_DN": 0x7004E, "C_MUTE": 0xC00E2, "C_VOL_DN": 0xC00EA, "C_VOL_UP": 0xC00E9,
    "C_BRI_DN": 0xC0070, "C_BRI_UP": 0xC006F, "C_PREV": 0xC00B6, "C_PLAY_PAUSE": 0xC00CD,
    "C_NEXT": 0xC00B5, "INT1": 0x70087, "INT3": 0x70089, "NON_US_HASH": 0x70032,
    "LANG1": 0x70090, "LANG2": 0x70091,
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


def param(word):
    if word.startswith("LS(") and word.endswith(")"):
        return 0x2000000 | NAMED[word[3:-1]]
    for table in (NAMED, LAYER_PARAM, BT, OUT):
        if word in table:
            return table[word]
    return int(word)


def compiled(binding):
    name, *words = binding.replace("BT_CLR", "0 0").split()
    return name[1:], tuple(param(w) for w in words)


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
    assert set(morphs) == {
        label
        for label, node in KM.behaviors.items()
        if node.props["compatible"] == '"zmk,behavior-mod-morph"'
    }
