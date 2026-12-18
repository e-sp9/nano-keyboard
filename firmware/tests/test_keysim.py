# SPDX-License-Identifier: MIT
"""ZMK's own keymap code, run by the build on the key scenarios
(firmware/keysim, record/keysim.txt), against the model in zmk_model.py, and
what the scenarios send to the host.

keysim compiles the pinned ZMK sources unchanged with nano_left's devicetree
and Kconfig. A scenario that typed a stray Space, left a layer on, or lost
the held Shift fails here, from the C code's own reports.
"""

from collections import Counter
from itertools import permutations

import gen_keymap as g
import gen_scenarios as gs
import host_layouts as hosts
import pytest
from record import RECORD, dts, linked
from zmk_model import Board, KeycodeEvent, Keymap, LayerEvent, PositionEvent

KM = Keymap(dts("nano_left"))
SCENARIOS = {s["name"]: s for s in gs.scenarios()}
LAYER = KM.layer
SPACE = 0x2C
SHIFT_BIT = {gs.LSHIFT: 0x02, gs.RSHIFT: 0x20}
MOD_BIT = {gs.CTRL: 0x01, gs.OPT: 0x04, gs.CMD: 0x08}


def load():
    listeners, traces, name = None, {}, None
    for line in (RECORD / "keysim.txt").read_text().splitlines():
        if line.startswith("listeners "):
            listeners = line.split()[1:]
        elif line.startswith("scenario "):
            name = line.split()[1]
            assert name not in traces, name
            traces[name] = []
        else:
            traces[name].append(line)
    return listeners, traces


LISTENERS, TRACES = load()


def reports(name):
    """(ms, page, modifiers, keys) of the keyboard and consumer reports of a
    scenario of the record, or of a trace."""
    out = []
    for line in TRACES[name] if isinstance(name, str) else name:
        words = line.split()
        if words[1] != "report":
            continue
        if words[2] == "07":
            mods = int(words[3].removeprefix("mods="), 16)
            keys = tuple(int(k, 16) for k in words[4].split("."))
        else:
            mods, keys = 0, tuple(int(k, 16) for k in words[3].split("."))
        out.append((int(words[0]), int(words[2], 16), mods, keys))
    return out


def new_keys(name):
    """(ms, usage, modifiers) of each key a keyboard report newly holds."""
    out, held = [], set()
    for t, page, mods, keys in reports(name):
        if page != 0x07:
            continue
        out += [(t, k, mods) for k in keys if k and k not in held]
        held = {k for k in keys if k}
    return out


def typed(name, table):
    """What the host types: each key down in a keyboard report gives
    table[usage][Shift], or None when another modifier is held or the table
    has no character for it."""
    return [
        table[k][1 if mods & 0x22 else 0] if k in table and not mods & ~0x22 else None
        for _, k, mods in new_keys(name)
    ]


def lines(name, word):
    trace = TRACES[name] if isinstance(name, str) else name
    return [line for line in trace if line.split()[1] == word]


def physical_events(name):
    events = [
        (int(time), kind, int(fields[0]))
        for time, kind, *fields in (line.split() for line in TRACES[name])
        if kind in ("press", "release")
    ]
    times = [time for time, _, _ in events]
    assert times == sorted(set(times)), name
    return [(kind, pos) for _, kind, pos in events]


def state(line):
    fields = dict(f.split("=") for f in line.split()[2:])
    return int(fields["layers"], 16), int(fields["locks"], 16), fields


def mode_state(mode):
    """layer state and locks in a mode with no key held"""
    jis = 1 << LAYER["JIS_BASE"]
    return (jis, jis) if mode == "jis" else (0, 0)


def us_twin(name):
    return name.replace("-jis-", "-us-")


def test_scenarios_file_is_current():
    assert gs.OUT.read_text() == gs.text()


def test_trace_has_every_scenario():
    assert list(TRACES) == list(SCENARIOS)
    for name, trace in TRACES.items():
        assert trace[0].split()[:2] == ["900", "state"], name
        assert trace[-1].split()[1] == "state", name


def test_no_scenario_logs_an_error():
    """keysim writes ZMK's LOG_ERR to the trace and fails the scenario, and
    the build stops; the model writes the same line."""
    for name in TRACES:
        assert not lines(name, "error"), name


def test_readme_counts_the_scenarios():
    readme = (RECORD.parent / "README.md").read_text()
    assert f"{len(SCENARIOS)} の打ち方" in readme


def test_keysim_calls_the_listeners_in_the_firmwares_order():
    """keysim links ZMK's listeners in the firmware's order (the addresses in
    the link map), which is the model's."""
    symbols, _ = linked("nano_left")
    events = {
        "behavior_hold_tap": (
            "zmk_keycode_state_changed",
            "zmk_position_state_changed",
        ),
        "combo": ("zmk_keycode_state_changed", "zmk_position_state_changed"),
        "conditional_layer": ("zmk_layer_state_changed",),
        "hid_listener": ("zmk_keycode_state_changed",),
        "keymap": ("zmk_position_state_changed",),
    }
    firmware = sorted(
        (symbols[f"zmk_event_sub_{name}{event}"], f"{name}/{event}")
        for name, evs in events.items()
        for event in evs
    )
    assert LISTENERS == [name for _, name in firmware]
    event = {
        KeycodeEvent: "zmk_keycode_state_changed",
        PositionEvent: "zmk_position_state_changed",
        LayerEvent: "zmk_layer_state_changed",
    }
    assert LISTENERS == [f"{name}/{event[kind]}" for name, kind in Board.SUBSCRIPTIONS]


GROUPS = sorted({s["group"] for s in SCENARIOS.values()})


@pytest.mark.parametrize("group", GROUPS)
def test_model_follows_zmk_line_for_line(group):
    """Every press, behavior call, hold-tap decision, layer change and report,
    with its time, is the same in the model as in ZMK's C code."""
    for name, s in SCENARIOS.items():
        if s["group"] == group:
            assert Board(KM).run(s["steps"]) == TRACES[name], name


def test_every_scenario_ends_with_nothing_held_or_left_on():
    for name, s in SCENARIOS.items():
        layers, locks, fields = state(TRACES[name][-1])
        assert fields["keys"] == "00.00.00.00.00.00", name
        assert fields["explicit"] == fields["mods"] == "00", name
        mode = s["mode"]
        toggled = s["group"] == "both-toggle" or (
            s["group"] == "key" and s["context"] == "adjust" and s["pos"] == gs.TOG
        )
        if toggled:
            mode = "us" if mode == "jis" else "jis"
        assert (layers, locks) == mode_state(mode), name


# --- B1: the Space holds ----------------------------------------------------------


@pytest.mark.parametrize(
    "name", [n for n, s in SCENARIOS.items() if s["group"] == "hold"]
)
def test_a_space_held_alone_is_its_layer_from_the_term_and_types_nothing(name):
    s = SCENARIOS[name]
    (pos,) = s["spaces"]
    layer = {
        (gs.LSPC, "us"): "US_LOWER",
        (gs.LSPC, "jis"): "JIS_LOWER",
        (gs.RSPC, "us"): "RAISE",
        (gs.RSPC, "jis"): "RAISE",
    }[(pos, s["mode"])]
    assert f"{1000 + gs.TERM} layer {LAYER[layer]} on" in TRACES[name]
    assert f"1500 layer {LAYER[layer]} off" in TRACES[name]
    assert reports(name) == []


@pytest.mark.parametrize(
    "name", [n for n, s in SCENARIOS.items() if s["group"] == "both-cancel"]
)
def test_both_spaces_held_and_let_go_in_any_order_type_nothing(name):
    """Pressed 30 ms apart and released either way round: each Space is its
    layer at its own term, so Adjust is on from 1230 ms, and nothing is
    typed. (With retro-tap, two of the four orders typed a Space.)"""
    trace = TRACES[name]
    assert f"{1030 + gs.TERM} layer {LAYER['ADJUST']} on" in trace
    assert not any(SPACE in keys for _, _, _, keys in reports(name))
    assert reports(name) == []


@pytest.mark.parametrize(
    "name", [n for n, s in SCENARIOS.items() if s["group"] == "both-toggle"]
)
def test_both_spaces_and_us_jis_switch_the_mode_in_any_order(name):
    assert reports(name) == []
    first = state(TRACES[name][0])[:2]
    last = state(TRACES[name][-1])[:2]
    assert first == mode_state(SCENARIOS[name]["mode"])
    assert last == mode_state("us" if SCENARIOS[name]["mode"] == "jis" else "jis")


def test_rolls_and_the_balanced_hold():
    assert typed("roll-space-then-a", hosts.US) == [" ", "a"]
    assert typed("roll-a-then-space", hosts.US) == ["a", " "]
    # another key pressed and released inside the hold: Lower before 0.2 s
    assert "1100 decide 41 hold-interrupt" in TRACES["balanced-hold-before-term"]
    assert typed("balanced-hold-before-term", hosts.US) == ["!"]
    # both pressed, the second let go at once: Lower, then the right Space's tap
    assert typed("both-short-release-second-first", hosts.US) == [" "]


def test_quick_tap_counts_from_the_press_of_the_tap():
    """The same Space pressed again less than quick-tap-ms after the press of
    its tap is Space at once; at quick-tap-ms it is undecided again."""
    early, late = (f"quick-tap-{gs.QUICK - 1}", f"quick-tap-{gs.QUICK}")
    assert f"{1000 + gs.QUICK - 1} decide 41 tap" in TRACES[early]
    assert typed(early, hosts.US) == [" ", " "]
    assert not lines(early, "layer")
    assert f"{1000 + gs.QUICK + gs.TERM} decide 41 hold-timer" in TRACES[late]
    assert typed(late, hosts.US) == [" "]
    # another key between the two presses: not a quick tap
    other = "quick-tap-after-another-key"
    assert f"{1100 + gs.TERM} decide 41 hold-timer" in TRACES[other]
    assert typed(other, hosts.US) == [" ", "a"]


@pytest.mark.parametrize(
    "name", [n for n, s in SCENARIOS.items() if s["group"] == "combo"]
)
def test_combo_timeout_counts_from_the_first_press(name):
    """combo.c: the second key counts while first press + timeout-ms >
    its press, so 49 ms is the combo and 50 ms the two letters."""
    s = SCENARIOS[name]
    lang = {"eisu": 0x91, "kana": 0x90}
    sent = {k for _, _, _, keys in reports(name) for k in keys if k}
    if s["combo"] and s["gap"] < g.COMBO_TIMEOUT_MS:
        assert sent == {lang[s["combo"]]}, name
    elif s["combo"]:
        letters = {"eisu": "df", "kana": "jk"}[s["combo"]]
        assert typed(name, hosts.US) == list(letters), name
    else:  # on Lower: the Lower keys, no LANG2
        assert typed(name, hosts.US) == ["#", "$"]


# --- B2: Shift held over two keys ------------------------------------------------------

OVERLAP_TYPED = {
    ("lower", "2", "["): ["@", "{"],
    ("lower", "6", "]"): ["^", "}"],
    ("lower", "2", "\\"): ["@", "|"],
    ("lower", "@", "["): ["@", "{"],
    ("lower", "^", "]"): ["^", "}"],
    ("base", ";", "A"): [":", "A"],
}


def overlap_scenarios():
    out = []
    for name, s in SCENARIOS.items():
        if s["group"] != "overlap":
            continue
        find = gs.lower if s["layer"] == "lower" else gs.base
        for (layer, c1, c2), chars in OVERLAP_TYPED.items():
            if layer == s["layer"] and s["keys"] == (find(c1), find(c2)):
                out.append((name, chars))
    assert len(out) == len(gs.OVERLAPS) * 2 * 2 * 2
    return out


@pytest.mark.parametrize("name,expected", overlap_scenarios())
def test_the_next_key_keeps_the_held_shift(name, expected):
    """Shift held, a symbol, then the next key before the symbol is let go
    (released first or last): both characters as on a US host, and the second
    key's report carries the Shift that is held."""
    s = SCENARIOS[name]
    if s["mode"] == "us":
        assert typed(name, hosts.US) == expected
    else:
        for table in (hosts.WINDOWS_JIS, hosts.MACOS_JIS_BACKSLASH):
            assert typed(name, table) == expected
    second = [r for r in reports(name) if r[0] == 1400]  # the second key's press
    assert second[0][2] & 0x22 == SHIFT_BIT[s["shift"]], (name, second)


@pytest.mark.parametrize(
    "name", [n for n, s in SCENARIOS.items() if s["group"] == "modifier"]
)
def test_ctrl_opt_and_cmd_stay_with_shift_and_the_symbol(name):
    s = SCENARIOS[name]
    bit = MOD_BIT[s["mod"]]
    sent = [r for r in reports(name) if r[0] == 1350]  # the symbol's press
    assert sent[0][2] & bit and sent[0][2] & ~0x22 == bit, (name, sent)
    assert sent[-1][2] == bit | 0x02, name  # with Shift held again after the key
    _, _, us_mods, us_keys = next(r for r in reports(us_twin(name)) if r[0] == 1350)
    char = hosts.US[us_keys[0]][bool(us_mods & 0x22)]
    _, _, mods, keys = sent[0]
    table = hosts.WINDOWS_JIS if s["mode"] == "jis" else hosts.US
    assert table[keys[0]][bool(mods & 0x22)] == char, name


@pytest.mark.parametrize("mode", ("us", "jis"))
@pytest.mark.parametrize("order", ("ab", "ba"))
@pytest.mark.parametrize(
    "layer,a,b,expected",
    [
        ("base", 45, 13, "'a"),
        ("base", 13, 45, "a'"),
        ("base", 38, 13, "`a"),
        ("lower", 31, 30, "=-"),
        ("lower", 30, 31, "-="),
    ],
)
def test_keys_with_an_implicit_shift_overlapped(mode, order, layer, a, b, expected):
    """Both keys type their characters while their physical presses overlap."""
    name = f"implicit-{mode}-{layer}-p{a}-p{b}-release-{order}"
    assert state(TRACES[name][0])[:2] == mode_state(mode), name
    table = hosts.US if mode == "us" else hosts.WINDOWS_JIS
    assert typed(name, table) == list(expected), name

    x, y = (a, b) if order == "ab" else (b, a)
    events = [(kind, pos) for kind, pos in physical_events(name) if pos in (a, b)]
    assert events == [("press", a), ("press", b), ("release", x), ("release", y)], name


# --- two keys of one symbol (second review, stop 1) ------------------------------------

TWIN_TYPED = {
    ("-", "none"): ["-", "-"], ("-", "before"): ["_", "_"], ("-", "between"): ["-", "_"],
    ("`", "none"): ["`", "`"], ("`", "before"): ["~", "~"], ("`", "between"): ["`", "~"],
}  # fmt: skip
TWIN_NAMES = [name for name in TRACES if name.startswith("twin-")]
TWIN_PAIRS = {(30, 46): "-", (0, 38): "`"}


def test_twin_scenarios_cover_every_order():
    """2 pairs, 2 press orders, Shift not held, held first or pressed between,
    2 release orders: 24 in each mode."""
    modes = {mode_state(mode): mode for mode in ("us", "jis")}
    expected = Counter(
        (mode, symbol, presses, shift, releases)
        for mode in modes.values()
        for pair, symbol in TWIN_PAIRS.items()
        for presses in permutations(pair)
        for shift in ("none", "before", "between")
        for releases in permutations(pair)
    )
    actual = Counter()
    for name in TWIN_NAMES:
        mode = modes[state(TRACES[name][0])[:2]]
        events = physical_events(name)
        presses = tuple(pos for kind, pos in events if kind == "press")
        releases = tuple(pos for kind, pos in events if kind == "release")
        assert events == [("press", pos) for pos in presses] + [
            ("release", pos) for pos in releases
        ], name
        assert presses[0] == releases[-1] == 41, name  # Left Space holds Lower.
        presses, releases = presses[1:], releases[:-1]

        shift = "none"
        if 24 in presses:
            shift_index = presses.index(24)
            assert shift_index in (0, 1) and releases[-1] == 24, name
            shift = "before" if shift_index == 0 else "between"
            presses = presses[:shift_index] + presses[shift_index + 1 :]
            releases = releases[:-1]

        symbol = TWIN_PAIRS[tuple(sorted(presses))]
        actual[mode, symbol, presses, shift, releases] += 1

    assert actual == expected


def twin_check(name, trace):
    """Both presses type the symbol, each with a key down in a report at the
    moment of its press."""
    s = SCENARIOS[name]
    tables = (
        (hosts.US,)
        if s["mode"] == "us"
        else (hosts.WINDOWS_JIS, hosts.MACOS_JIS, hosts.MACOS_JIS_BACKSLASH)
    )
    presses = [int(line.split()[0]) for line in trace if line.split()[1:] in (
        ["press", str(s["keys"][0])], ["press", str(s["keys"][1])])]  # fmt: skip
    return (
        all(typed(trace, t) == TWIN_TYPED[(s["symbol"], s["shift"])] for t in tables)
        and [t for t, _, _ in new_keys(trace)] == presses
    )


@pytest.mark.parametrize("name", TWIN_NAMES)
def test_two_keys_of_one_symbol_both_type_it(name):
    """` and - on Lower and on the bottom row, which shows through Lower, held
    together in every order: each press sends a new key down and both type the
    symbol, in ZMK's C code, in US mode and in JIS mode; no error."""
    assert twin_check(name, TRACES[name])
    assert not lines(name, "error")


def test_a_shared_mod_morph_loses_the_second_key():
    """The twin scenarios catch the c5fa79e keymap. With Lower's ` and - put
    back on the base layer's mod-morphs, the model refuses the second press
    with ZMK's error and types one character in all 24 JIS scenarios; US mode,
    which has no mod-morph, types both in all 24."""
    km = Keymap(dts("nano_left"))
    base, lower = km.layers[LAYER["JIS_BASE"]], km.layers[LAYER["JIS_LOWER"]]
    for _, char in gs.TWINS:
        lower[gs.lower(char)] = base[gs.base(char)]
    lost = kept = 0
    for name in TWIN_NAMES:
        board = Board(km)
        trace = board.run(SCENARIOS[name]["steps"])
        if SCENARIOS[name]["mode"] == "jis":
            assert "Can't press the same mod-morph twice" in board.errors, name
            assert len(typed(trace, hosts.WINDOWS_JIS)) == 1, name
            lost += not twin_check(name, trace)
        else:
            assert board.errors == [] and twin_check(name, trace), name
            kept += 1
    assert (lost, kept) == (24, 24)


# --- every key ---------------------------------------------------------------------------


def actions(name):
    """Behaviors keysim does not build: Bluetooth, outputs, reset, bootloader."""
    modeled = {
        "key_press",
        "momentary_layer",
        "toggle_layer",
        "transparent",
        "none",
        "lt_spc",
        "unshifted_tap",
    }
    return [
        line.split(maxsplit=1)[1]
        for line in lines(name, "invoke")
        if line.split()[2] not in modeled and not line.split()[2].startswith("jis_")
    ]


@pytest.mark.parametrize("context", list(gs.CONTEXTS))
def test_every_key_types_the_same_in_both_modes(context):
    """Every key that is not held, with and without Shift, in ZMK's C code:
    JIS mode on a JIS host types what US mode types on a US host; a key that
    types no character sends the same reports and actions."""
    for name, s in SCENARIOS.items():
        if s["group"] != "key" or s["mode"] != "jis" or s["context"] != context:
            continue
        us = us_twin(name)
        expected = typed(us, hosts.US)
        if any(c is not None for c in expected):
            for table in (hosts.WINDOWS_JIS, hosts.MACOS_JIS_BACKSLASH):
                assert typed(name, table) == expected, name
        else:
            assert [r[1:] for r in reports(name)] == [r[1:] for r in reports(us)], name
        assert actions(name) == actions(us), name


def test_every_key_scenario_covers_every_free_position():
    for mode in ("us", "jis"):
        for context, spaces in gs.CONTEXTS.items():
            for shift in (False, True):
                got = sorted(
                    s["pos"]
                    for s in SCENARIOS.values()
                    if s["group"] == "key"
                    and (s["mode"], s["context"], s["shift"]) == (mode, context, shift)
                )
                busy = set(spaces) | ({gs.LSHIFT} if shift else set())
                assert got == [p for p in range(48) if p not in busy]
