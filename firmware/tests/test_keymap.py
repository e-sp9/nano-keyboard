# SPDX-License-Identifier: MIT
"""The keymap generator, the keymap and figure it writes, and the documents
that point at them. tests/test_keymap_dts.py checks what the build compiled."""

import importlib.util
import re
from html.parser import HTMLParser

import gen_keymap as g
import host_layouts as hosts
import pytest
from record import RECORD, ROOT

MODS = {
    "&kp LCTRL", "&kp RCTRL", "&kp LGUI", "&kp RGUI", "&kp LSHFT", "&kp RSHFT",
    "&kp LALT", "&kp RALT",
}  # fmt: skip
FLAT, MORPHS = g.bindings()


def effective(layer):
    """48 bindings of a layer with its &trans filled from the layers below it
    that are on together with it."""
    below = {
        "US_BASE": [], "JIS_BASE": ["US_BASE"], "US_LOWER": ["US_BASE"],
        "JIS_LOWER": ["JIS_BASE", "US_BASE"],
    }[layer]  # fmt: skip
    out = list(FLAT[layer])
    for name in below:
        out = [FLAT[name][i] if b == "&trans" else b for i, b in enumerate(out)]
    return out


def test_generated_files_are_current():
    assert g.KEYMAP.read_text() == g.keymap()
    assert g.HTML.read_text() == g.keymap_html()


def test_keymap_is_final_with_six_layers():
    text = g.KEYMAP.read_text()
    assert "PROVISIONAL" not in text and "仮" not in g.HTML.read_text()
    layers = re.findall(r"bindings = <\n(.*?)>;", text, re.DOTALL)
    assert len(layers) == len(g.LAYERS) == 6
    for body in layers:
        assert len(re.findall(r"&\w+", body)) == g.ROWS * g.COLS
    for i, name in enumerate(g.LAYERS):
        assert f"#define {name} {i}\n" in text
    assert (
        "if-layers = <US_LOWER RAISE>;" in text
        and "if-layers = <JIS_LOWER RAISE>;" in text
    )
    assert text.count("then-layer = <ADJUST>;") == 2


@pytest.mark.parametrize("layer", ("US_BASE", "JIS_BASE"))
def test_base_keeps_independent_modifiers(layer):
    flat = effective(layer)
    # Cmd, Ctrl, Shift and Opt each have a key of their own, never a hold-tap
    for left, right in (
        ("LCTRL", "RCTRL"),
        ("LGUI", "RGUI"),
        ("LSHFT", "RSHFT"),
        ("LALT", "RALT"),
    ):
        assert f"&kp {left}" in flat or f"&kp {right}" in flat, (layer, left)
    assert not any(b.startswith(("&mt", "&lt ")) for b in flat)
    assert sum(b in MODS for b in flat) >= 6
    # MacBook order from the middle out: Space, Cmd, Opt on each side
    lower = "JIS_LOWER" if layer == "JIS_BASE" else "US_LOWER"
    assert flat[36:48] == [
        "&none", "&kp ESC", flat[38], "&kp LALT", "&kp LGUI", f"&lt_spc {lower} SPACE",
        "&lt_spc RAISE SPACE", "&kp RGUI", "&kp RALT", flat[45], flat[46], "&none",
    ]  # fmt: skip
    for key in ("&kp RET", "&kp BSPC", "&kp ESC", "&kp TAB"):
        assert key in flat, (layer, key)
    # 英数 and かな are combos on both base layers
    assert [c[2] for c in g.COMBOS] == ["&kp LANG2", "&kp LANG1"]


@pytest.mark.parametrize("mode", ("US", "JIS"))
def test_upper_layers_keep_modifiers_and_reach_every_symbol(mode):
    rows = g.layers()
    base = rows["US_BASE"]
    for name in ("US_LOWER", "RAISE", "ADJUST"):
        for r in range(g.ROWS):
            for c in range(g.COLS):
                if g.KEYS[base[r][c]][2] in g.KEEP_THROUGH:
                    assert rows[name][r][c] == "_"
                    if name == "US_LOWER":
                        assert FLAT[f"{mode}_LOWER"][r * g.COLS + c] == "&trans"
    reach = g.us_reach()
    for c in "`1234567890-=[]\\;',./~!@#$%^&*()_+{}|:\"<>?":
        assert reach.get(c), (mode, c)


def test_adjust_layer_has_profiles_pairing_jis_toggle_and_both_halves_can_reboot():
    adjust = FLAT["ADJUST"]
    for i in range(5):
        assert f"&bt BT_SEL {i}" in adjust
    for key in (
        "&bt BT_CLR",
        "&out OUT_USB",
        "&out OUT_BLE",
        "&out OUT_TOG",
        "&tog JIS_BASE",
    ):
        assert adjust.count(key) == 1, key
    # &bootloader and &sys_reset act on the half whose key was pressed
    for behavior in ("&bootloader", "&sys_reset"):
        cols = {i % g.COLS for i, b in enumerate(adjust) if b == behavior}
        assert min(cols) < 6 <= max(cols), behavior
    assert len(g.HOSTS) == 5


def test_jis_layers_follow_the_us_layers():
    for us, jis in (("US_BASE", "JIS_BASE"), ("US_LOWER", "JIS_LOWER")):
        for i, (a, b) in enumerate(zip(FLAT[us], FLAT[jis], strict=True)):
            if a.startswith("&lt_spc"):
                assert (
                    b == "&lt_spc JIS_LOWER SPACE"
                    if a.endswith("US_LOWER SPACE")
                    else b in ("&trans", a)
                )
            elif b != a and b != "&trans":
                # only character keys change, to a JIS key or a mod-morph
                assert a.startswith("&kp ") and g.us_chars(a.split()[1]), (jis, i, a, b)
    assert set(MORPHS) == {
        f"jis_{c}" for c in ("semi", "sqt", "minus", "grave", "n2", "n6", "n7", "n8", "n9", "n0",
                             "at", "caret", "equal")
    }  # fmt: skip


def load_with(macros, folder):
    """gen_keymap.py with only its MACROS table replaced, as the owner would edit it."""
    source = (ROOT / "firmware" / "keymap" / "gen_keymap.py").read_text()
    start = source.index("MACROS = {")
    end = source.index("\n}\n", start) + 3
    path = folder / "gen_keymap_edited.py"
    path.write_text(source[:start] + f"MACROS = {macros!r}\n" + source[end:])
    spec = importlib.util.spec_from_file_location("gen_keymap_edited", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_macro_table_is_the_one_place_to_change(tmp_path):
    macro = (
        "my_macro: my_macro {\n"
        '    compatible = "zmk,behavior-macro";\n'
        "    #binding-cells = <0>;\n"
        "    bindings = <&kp LG(SPACE)>;\n"
        "};"
    )
    edited = load_with({
        "MACRO1": {"binding": "&kp LC(LA(SPACE))", "label": "音声入力", "dts": ""},
        "MACRO2": {"binding": "&my_macro", "label": "Spotlight", "dts": macro},
    }, tmp_path)  # fmt: skip
    flat, _ = edited.bindings()
    for layer in g.LAYERS:
        changed = [
            i
            for i, (a, b) in enumerate(zip(FLAT[layer], flat[layer], strict=True))
            if a != b
        ]
        assert changed == ([36, 47] if layer == "US_BASE" else []), layer
    assert (
        flat["US_BASE"][36] == "&kp LC(LA(SPACE))"
        and flat["US_BASE"][47] == "&my_macro"
    )
    text = edited.keymap()
    behaviors = text[text.index("behaviors {") : text.index("combos {")]
    assert (
        "my_macro: my_macro {" in behaviors
        and "bindings = <&kp LG(SPACE)>;" in behaviors
    )
    page = edited.keymap_html()
    assert "音声入力" in page and "Spotlight" in page and "&amp;my_macro" in page


class Figure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.boards, self.tables, self.links, self.headings = (
            [],
            [],
            [],
            [],
            [],
        )
        self.text = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag not in ("meta", "br", "i"):
            self.stack.append(tag)
        if "board" in a.get("class", "").split():
            self.boards.append(0)
        if tag == "div" and "k" in a.get("class", "").split() and self.boards:
            self.boards[-1] += 1
        if tag == "table":
            self.tables.append(0)
        if tag == "tr":
            self.tables[-1] += 1
        if tag == "a":
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        if tag in ("meta", "br", "i"):
            return
        assert self.stack.pop() == tag, tag

    def handle_data(self, data):
        self.text += data
        if self.stack and self.stack[-1] in ("h1", "h2", "h3"):
            self.headings.append(data)


def test_figure_shows_every_layer_and_the_jis_mode():
    f = Figure()
    f.feed(g.HTML.read_text())
    assert f.stack == []  # every tag closed in order
    assert f.boards == [48] * 6
    for heading in ("Base（US）", "Space の長押しと Adjust", "英数とかな（コンボ）", "両端のマクロ枠",
                    "Lower（数字と記号）", "Raise（移動、F キー、音量）", "JIS 配列のホストで使う（US-on-JIS モード）",
                    "22 の記号", "OS による違いと注意", "出典"):  # fmt: skip
        assert any(heading in h for h in f.headings), heading
    assert 23 in f.tables  # the 22 symbols and the header row
    for word in ("balanced", "tapping-term-ms", "quick-tap-ms", "retro-tap", "require-prior-idle-ms",
                 "LANG2", "LANG1", "50 ms", "MACROS", "INT3", "INT1", "NON_US_HASH", "US⇔JIS"):  # fmt: skip
        assert word in f.text, word
    assert all(link.startswith("https://") for link in f.links) and len(f.links) == 5
    for name in hosts.JIS_HOSTS:
        assert name in f.text


def test_documents_point_at_the_figure():
    for path in ("README.md", "firmware/README.md", "firmware/FLASHING.md"):
        text = (ROOT / path).read_text()
        assert "keymap.html" in text, path
        assert "options.html" not in text, path
    assert not (ROOT / "firmware" / "keymap" / "options.html").exists()


def test_no_local_paths_or_addresses_in_what_is_shipped():
    files = [
        g.KEYMAP,
        g.HTML,
        *RECORD.iterdir(),
        ROOT / "firmware" / "dist" / "NOTICE.md",
    ]
    for path in files:
        text = path.read_text(errors="replace")
        for pattern in (r"/Users/", r"/home/", r"[A-Za-z]:\\Users", r"\.scratch/"):
            assert not re.search(pattern, text), (path.name, pattern)
    for path in (g.KEYMAP, g.HTML):
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", path.read_text()), path.name
