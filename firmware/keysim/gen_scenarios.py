# SPDX-License-Identifier: MIT
"""The key scenarios keysim runs through ZMK's C sources at build time and
tests/zmk_model.py runs through the model (tests/test_keysim.py).

    python firmware/keysim/gen_scenarios.py

writes firmware/keysim/scenarios.txt. Each scenario starts from boot, in US
mode; a JIS scenario first switches to JIS mode with the keys (both Spaces,
US⇔JIS). Times are in milliseconds.
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "keymap"))

import gen_keymap as g

OUT = HERE / "scenarios.txt"

LSPC, RSPC = g.position("LSPC"), g.position("RSPC")
LSHIFT, RSHIFT = g.position("SHIFT"), g.position("RSHIFT")
CTRL, OPT, CMD = g.position("CTRL"), g.position("OPT"), g.position("CMD")
TOG = g.flat(g.layers()["ADJUST"]).index("JIS_TOG")
SPACES = {"left": LSPC, "right": RSPC}
SHIFTS = {"lshift": LSHIFT, "rshift": RSHIFT}
TERM = g.SPACE_HOLD_TAP["tapping-term-ms"]
QUICK = g.SPACE_HOLD_TAP["quick-tap-ms"]
COMBO = g.COMBO_TIMEOUT_MS


def lower(char):
    return g.flat(g.layers()["US_LOWER"]).index(char)


def base(char):
    return g.position(char)


# Both Spaces, US⇔JIS, both released: JIS mode from here on.
JIS_PREFIX = (
    ("press", LSPC, 100),
    ("press", RSPC, 130),
    ("press", TOG, 400),
    ("release", TOG, 420),
    ("release", LSPC, 500),
    ("release", RSPC, 520),
)


def scenario(name, mode, steps, **meta):
    """The trace starts at 900 ms, after the keys that set the mode."""
    steps = (
        (JIS_PREFIX if mode == "jis" else ()) + (("trace", None, 900),) + tuple(steps)
    )
    return {"name": name, "mode": mode, "steps": steps, **meta}


def space_holds():
    """B1: a Space held past the tapping term, alone or both, and released
    without another key, in every order; both Spaces and US⇔JIS."""
    out = []
    for mode in ("us", "jis"):
        for side, pos in SPACES.items():
            out.append(
                scenario(
                    f"hold-{side}-{mode}",
                    mode,
                    (("press", pos, 1000), ("release", pos, 1500)),
                    group="hold",
                    spaces=(pos,),
                )
            )
        for first in ("left", "right"):
            a = SPACES[first]
            b = RSPC if a == LSPC else LSPC
            for release in ("first", "second"):
                x, y = (a, b) if release == "first" else (b, a)
                for toggle in (False, True):
                    steps = [("press", a, 1000), ("press", b, 1030)]
                    if toggle:
                        steps += [("press", TOG, 1340), ("release", TOG, 1380)]
                    steps += [("release", x, 1500), ("release", y, 1550)]
                    kind = "both-toggle" if toggle else "both-cancel"
                    out.append(
                        scenario(
                            f"{kind}-{mode}-{first}-first-release-{release}",
                            mode,
                            steps,
                            group=kind,
                            spaces=(a, b),
                        )
                    )
    return out


def space_timing():
    """Rolls, the balanced hold before the tapping term, quick-tap at its
    boundary (from the press of the tap), a short both-Space press."""
    a = base("A")
    return [
        scenario(
            "roll-space-then-a",
            "us",
            (
                ("press", LSPC, 1000),
                ("press", a, 1050),
                ("release", LSPC, 1080),
                ("release", a, 1120),
            ),
            group="timing",
        ),
        scenario(
            "roll-a-then-space",
            "us",
            (
                ("press", a, 1000),
                ("press", LSPC, 1030),
                ("release", a, 1060),
                ("release", LSPC, 1090),
            ),
            group="timing",
        ),
        scenario(
            "balanced-hold-before-term",
            "us",
            (
                ("press", LSPC, 1000),
                ("press", a, 1050),
                ("release", a, 1100),
                ("release", LSPC, 1150),
            ),
            group="timing",
        ),
        *(
            scenario(
                f"quick-tap-{gap}",
                "us",
                (
                    ("press", LSPC, 1000),
                    ("release", LSPC, 1050),
                    ("press", LSPC, 1000 + gap),
                    ("release", LSPC, 1700),
                ),
                group="quick-tap",
                gap=gap,
            )
            for gap in (QUICK - 1, QUICK)
        ),
        scenario(
            "quick-tap-after-another-key",
            "us",
            (
                ("press", LSPC, 1000),
                ("release", LSPC, 1050),
                ("press", a, 1070),
                ("release", a, 1080),
                ("press", LSPC, 1100),
                ("release", LSPC, 1700),
            ),
            group="quick-tap",
            gap=None,
        ),
        scenario(
            "both-short-release-second-first",
            "us",
            (
                ("press", LSPC, 1000),
                ("press", RSPC, 1030),
                ("release", RSPC, 1100),
                ("release", LSPC, 1500),
            ),
            group="timing",
        ),
    ]


def combos():
    """B7: the second key of a combo before and at the timeout, from the first
    press; and a combo pressed while Lower is held."""
    out = []
    for mode in ("us", "jis"):
        for name, (k1, k2) in (("eisu", ("D", "F")), ("kana", ("J", "K"))):
            for gap in (COMBO - 1, COMBO):
                out.append(
                    scenario(
                        f"combo-{name}-{mode}-{gap}",
                        mode,
                        (
                            ("press", base(k1), 1000),
                            ("press", base(k2), 1000 + gap),
                            ("release", base(k1), 1100),
                            ("release", base(k2), 1110),
                        ),
                        group="combo",
                        combo=name,
                        gap=gap,
                    )
                )
    out.append(
        scenario(
            "combo-eisu-us-on-lower",
            "us",
            (
                ("press", LSPC, 1000),
                ("press", base("D"), 1300),
                ("press", base("F"), 1310),
                ("release", base("D"), 1400),
                ("release", base("F"), 1410),
                ("release", LSPC, 1500),
            ),
            group="combo",
            combo=None,
            gap=10,
        )
    )
    return out


# B2: Shift held, a symbol whose JIS key goes without Shift, then the next key
# pressed before the first is released.
OVERLAPS = (
    ("lower", "2", "["),
    ("lower", "6", "]"),
    ("lower", "2", "\\"),
    ("lower", "@", "["),
    ("lower", "^", "]"),
    ("base", ";", "A"),
)


def overlaps():
    out = []
    for mode in ("us", "jis"):
        for shift_name, shift in SHIFTS.items():
            for layer, c1, c2 in OVERLAPS:
                find = lower if layer == "lower" else base
                a, b = find(c1), find(c2)
                for order in ("ab", "ba"):
                    x, y = (a, b) if order == "ab" else (b, a)
                    steps = [("press", LSPC, 1000)] if layer == "lower" else []
                    steps += [
                        ("press", shift, 1300),
                        ("press", a, 1350),
                        ("press", b, 1400),
                        ("release", x, 1450),
                        ("release", y, 1500),
                        ("release", shift, 1550),
                    ]
                    if layer == "lower":
                        steps.append(("release", LSPC, 1600))
                    out.append(
                        scenario(
                            f"overlap-{mode}-{shift_name}-{layer}-p{a}-p{b}-release-{order}",
                            mode,
                            steps,
                            group="overlap",
                            shift=shift,
                            keys=(a, b),
                            layer=layer,
                        )
                    )
    return out


def modifiers():
    """Ctrl, Opt and Cmd stay on the symbols that change Shift; and the keys
    a JIS host types with an implicit Shift (', `, = and -) overlapped."""
    out = []
    for mode in ("us", "jis"):
        for name, mod in (("ctrl", CTRL), ("opt", OPT), ("cmd", CMD)):
            for c in ("2", "6", "7"):
                out.append(
                    scenario(
                        f"mod-{mode}-{name}-shift-lower-p{lower(c)}",
                        mode,
                        (
                            ("press", LSPC, 1000),
                            ("press", mod, 1300),
                            ("press", LSHIFT, 1320),
                            ("press", lower(c), 1350),
                            ("release", lower(c), 1400),
                            ("release", LSHIFT, 1450),
                            ("release", mod, 1500),
                            ("release", LSPC, 1600),
                        ),
                        group="modifier",
                        mod=mod,
                        key=lower(c),
                    )
                )
        for layer, c1, c2 in (
            ("base", "'", "A"),
            ("base", "A", "'"),
            ("base", "`", "A"),
            ("lower", "=", "-"),
            ("lower", "-", "="),
        ):
            find = lower if layer == "lower" else base
            a, b = find(c1), find(c2)
            for order in ("ab", "ba"):
                x, y = (a, b) if order == "ab" else (b, a)
                steps = [("press", LSPC, 1000)] if layer == "lower" else []
                steps += [
                    ("press", a, 1350),
                    ("press", b, 1400),
                    ("release", x, 1450),
                    ("release", y, 1500),
                ]
                if layer == "lower":
                    steps.append(("release", LSPC, 1600))
                out.append(
                    scenario(
                        f"implicit-{mode}-{layer}-p{a}-p{b}-release-{order}",
                        mode,
                        steps,
                        group="implicit",
                        keys=(a, b),
                        layer=layer,
                    )
                )
    return out


# Two keys that type the same symbol on Lower, both held: ` and - are on Lower
# (0 and 30) and on the base layer's bottom row (38 and 46), which shows
# through Lower. In c5fa79e the JIS keys shared one mod-morph, and the second
# press typed nothing.
TWINS = (("minus", "-"), ("grave", "`"))
TWIN_SHIFTS = ("none", "before", "between")


def twins():
    """Each pair, pressed either way round, with Shift not held, held before
    the first key, or pressed between the two; released either way round."""
    out = []
    for mode in ("us", "jis"):
        for name, char in TWINS:
            pair = (lower(char), base(char))
            for first in pair:
                a, b = first, pair[1] if first == pair[0] else pair[0]
                for shift in TWIN_SHIFTS:
                    keys = (
                        (LSHIFT, a, b)
                        if shift == "before"
                        else (a, LSHIFT, b)
                        if shift == "between"
                        else (a, b)
                    )
                    for order in ("ab", "ba"):
                        x, y = (a, b) if order == "ab" else (b, a)
                        steps = [("press", LSPC, 1000)]
                        steps += [
                            ("press", k, 1300 + 30 * i) for i, k in enumerate(keys)
                        ]
                        steps += [("release", x, 1600), ("release", y, 1630)]
                        if shift != "none":
                            steps.append(("release", LSHIFT, 1660))
                        steps.append(("release", LSPC, 1900))
                        out.append(
                            scenario(
                                f"twin-{mode}-{name}-p{a}-p{b}-shift-{shift}-release-{order}",
                                mode,
                                steps,
                                group="twin",
                                symbol=char,
                                keys=(a, b),
                                shift=shift,
                            )
                        )
    return out


CONTEXTS = {
    "base": (),
    "lower": (LSPC,),
    "raise": (RSPC,),
    "adjust": (LSPC, RSPC),
}


def every_key():
    """Every key alone in every state: mode, held Spaces, Shift or not. A key
    the state holds is left out."""
    out = []
    for mode in ("us", "jis"):
        for context, spaces in CONTEXTS.items():
            for shift in (False, True):
                for pos in range(g.ROWS * g.COLS):
                    if pos in spaces or (shift and pos == LSHIFT):
                        continue
                    steps = [("press", s, 1000 + 30 * i) for i, s in enumerate(spaces)]
                    if shift:
                        steps.append(("press", LSHIFT, 1300))
                    steps += [("press", pos, 1350), ("release", pos, 1400)]
                    if shift:
                        steps.append(("release", LSHIFT, 1450))
                    steps += [
                        ("release", s, 1500 + 30 * i) for i, s in enumerate(spaces)
                    ]
                    out.append(
                        scenario(
                            f"key-{mode}-{context}-{'shift' if shift else 'plain'}-p{pos}",
                            mode,
                            steps,
                            group="key",
                            context=context,
                            shift=shift,
                            pos=pos,
                        )
                    )
    return out


def scenarios():
    return [
        *space_holds(),
        *space_timing(),
        *combos(),
        *overlaps(),
        *modifiers(),
        *twins(),
        *every_key(),
    ]


def text():
    lines = [
        "# Generated by firmware/keysim/gen_scenarios.py. Do not edit.",
        "# scenario <name>; press|release <position> <ms>, wait <ms>, trace <ms>; end",
    ]
    for s in scenarios():
        lines.append(f"scenario {s['name']}")
        lines += [
            f"{kind} {t}" if pos is None else f"{kind} {pos} {t}"
            for kind, pos, t in s["steps"]
        ]
        lines.append("end")
    return "\n".join(lines) + "\n"


def main():
    OUT.write_text(text())
    print(OUT.relative_to(HERE.parents[1]))


if __name__ == "__main__":
    main()
