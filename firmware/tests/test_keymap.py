# SPDX-License-Identifier: MIT
"""The keymap generator, the keymap and figure it writes, and the documents
that point at them. tests/test_keymap_dts.py checks what the build compiled."""

import ast
import importlib.util
import re
from html.parser import HTMLParser

import gen_keymap as g
import host_layouts as hosts
import pytest
from keynames import compiled
from record import RECORD, ROOT

MODS = {
    "&kp LCTRL", "&kp RCTRL", "&kp LGUI", "&kp RGUI", "&kp LSHFT", "&kp RSHFT",
    "&kp LALT", "&kp RALT",
}  # fmt: skip
FLAT, MORPHS = g.bindings()
# The table as shipped: both corner keys empty. This is the reference the
# generator's MACROS table is compared with, so the checks hold for any table
# the owner writes there (firmware/README.md, マクロ枠).
EMPTY = {"binding": "&none", "label": "", "dts": ""}
SHIPPED_MACROS = {"MACRO1": EMPTY, "MACRO2": EMPTY}
SLOTS = {"MACRO1": 36, "MACRO2": 47}  # row 3, columns 0 and 11


def effective(layer, flat=FLAT):
    """48 bindings of a layer with its &trans filled from the layers below it
    that are on together with it."""
    below = {
        "US_BASE": [], "JIS_BASE": ["US_BASE"], "US_LOWER": ["US_BASE"],
        "JIS_LOWER": ["JIS_BASE", "US_BASE"],
    }[layer]  # fmt: skip
    out = list(flat[layer])
    for name in below:
        out = [flat[name][i] if b == "&trans" else b for i, b in enumerate(out)]
    return out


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


def readme_macros():
    """The MACROS example of firmware/README.md (マクロ枠), as written there."""
    text = (ROOT / "firmware" / "README.md").read_text()
    block = re.search(r"```python\n(MACROS = \{.*?\n\})\n```", text, re.DOTALL)[1]
    return ast.literal_eval(block.partition("=")[2].strip())


# The ZMK macro of the comment above MACROS in gen_keymap.py.
MY_MACRO = (
    "my_macro: my_macro {\n"
    '    compatible = "zmk,behavior-macro";\n'
    "    #binding-cells = <0>;\n"
    "    bindings = <&kp LG(SPACE)>;\n"
    "};"
)
TABLES = {
    "current": None,
    "shipped": lambda: SHIPPED_MACROS,
    "readme": readme_macros,
    "zmk-macro": lambda: {
        "MACRO1": readme_macros()["MACRO1"],
        "MACRO2": {"binding": "&my_macro", "label": "Spotlight", "dts": MY_MACRO},
    },
}


@pytest.fixture(scope="module", params=list(TABLES))
def generated(request, tmp_path_factory):
    """The generator with its MACROS table as it is now, the shipped table,
    the README's example, and a ZMK macro: every check below holds for any
    table."""
    make = TABLES[request.param]
    if make is None:
        return g
    return load_with(make(), tmp_path_factory.mktemp(request.param))


@pytest.fixture(scope="module")
def shipped(tmp_path_factory):
    """The generator with the shipped table, whatever MACROS says now."""
    return load_with(SHIPPED_MACROS, tmp_path_factory.mktemp("shipped-reference"))


def test_generated_files_are_current():
    assert g.KEYMAP.read_text() == g.keymap()
    assert g.HTML.read_text() == g.keymap_html()


def test_keymap_is_final_with_six_layers(generated):
    text = generated.keymap()
    assert "PROVISIONAL" not in text and "仮" not in generated.keymap_html()
    layers = re.findall(r"bindings = <\n(.*?)>;", text, re.DOTALL)
    assert len(layers) == len(generated.LAYERS) == 6
    for body in layers:
        assert len(re.findall(r"&\w+", body)) == generated.ROWS * generated.COLS
    for i, name in enumerate(generated.LAYERS):
        assert f"#define {name} {i}\n" in text
    assert (
        "if-layers = <US_LOWER RAISE>;" in text
        and "if-layers = <JIS_LOWER RAISE>;" in text
    )
    assert text.count("then-layer = <ADJUST>;") == 2


def test_every_binding_has_the_value_the_compiler_writes(generated):
    """keynames.compiled reads every binding, nested modifier functions such as
    LC(LA(SPACE)) included, so the compiled keymap can be checked against it
    (tests/test_keymap_dts.py)."""
    flat, morphs = generated.bindings()
    for name in generated.LAYERS:
        for binding in flat[name]:
            compiled(binding)
    for normal, shifted in morphs.values():
        compiled(normal), compiled(shifted)


@pytest.mark.parametrize("layer", ("US_BASE", "JIS_BASE"))
def test_base_keeps_independent_modifiers(generated, layer):
    flat = effective(layer, generated.bindings()[0])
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
    macro1, macro2 = (generated.MACROS[m]["binding"] for m in ("MACRO1", "MACRO2"))
    assert flat[36:48] == [
        macro1, "&kp ESC", flat[38], "&kp LALT", "&kp LGUI", f"&lt_spc {lower} SPACE",
        "&lt_spc RAISE SPACE", "&kp RGUI", "&kp RALT", flat[45], flat[46], macro2,
    ]  # fmt: skip
    for key in ("&kp RET", "&kp BSPC", "&kp ESC", "&kp TAB"):
        assert key in flat, (layer, key)
    # 英数 and かな are combos on both base layers
    assert [c[2] for c in generated.COMBOS] == ["&kp LANG2", "&kp LANG1"]


def test_macro_slots_hold_the_table(generated, shipped):
    """The corner keys are what the table says, and the reference table is
    empty at both ends. firmware/dist/SHA256SUMS and record/nano_left.dts
    pin what this commit ships (tests/test_images.py)."""
    assert shipped.MACROS == SHIPPED_MACROS
    for token, pos in SLOTS.items():
        assert generated.position(token) == pos
        assert (
            generated.bindings()[0]["US_BASE"][pos]
            == generated.MACROS[token]["binding"]
        )
        assert shipped.bindings()[0]["US_BASE"][pos] == "&none"


@pytest.mark.parametrize("mode", ("US", "JIS"))
def test_upper_layers_keep_modifiers_and_reach_every_symbol(generated, mode):
    rows = generated.layers()
    flat = generated.bindings()[0]
    base = rows["US_BASE"]
    for name in ("US_LOWER", "RAISE", "ADJUST"):
        for r in range(generated.ROWS):
            for c in range(generated.COLS):
                if generated.KEYS[base[r][c]][2] in generated.KEEP_THROUGH:
                    assert rows[name][r][c] == "_"
                    if name == "US_LOWER":
                        assert flat[f"{mode}_LOWER"][r * generated.COLS + c] == "&trans"
    reach = generated.us_reach()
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


def test_jis_layers_follow_the_us_layers(generated):
    flat, morphs = generated.bindings()
    for us, jis in (("US_BASE", "JIS_BASE"), ("US_LOWER", "JIS_LOWER")):
        for i, (a, b) in enumerate(zip(flat[us], flat[jis], strict=True)):
            if a.startswith("&lt_spc"):
                assert (
                    b == "&lt_spc JIS_LOWER SPACE"
                    if a.endswith("US_LOWER SPACE")
                    else b in ("&trans", a)
                )
            elif b != a and b != "&trans":
                # only character keys change, to a JIS key or a mod-morph
                assert a.startswith("&kp ") and g.us_chars(a.split()[1]), (jis, i, a, b)
    # one mod-morph per key: JIS_BASE's four, and JIS_LOWER's own, ` and - too
    assert set(morphs) == set(MORPHS) == {
        *(f"jis_{c}" for c in ("semi", "sqt", "minus", "grave")),
        *(f"jis_lower_{c}" for c in ("grave", "n2", "n6", "n7", "n8", "n9", "n0", "at", "caret",
                                     "minus", "equal")),
    }  # fmt: skip
    used = [b[1:] for name in generated.LAYERS for b in flat[name] if b[1:] in morphs]
    assert sorted(used) == sorted(morphs)


def test_macro_table_is_the_one_place_to_change(generated, shipped):
    """Against the shipped table, a table changes the two ends of US_BASE where
    its binding differs and nothing else; a ZMK macro's devicetree goes into
    the behaviors node; the figure shows the labels."""
    flat, _ = generated.bindings()
    reference, _ = shipped.bindings()
    expected = [
        pos
        for token, pos in SLOTS.items()
        if generated.MACROS[token]["binding"] != SHIPPED_MACROS[token]["binding"]
    ]
    for layer in g.LAYERS:
        changed = [
            i
            for i, (a, b) in enumerate(zip(reference[layer], flat[layer], strict=True))
            if a != b
        ]
        assert changed == (expected if layer == "US_BASE" else []), layer
    text = generated.keymap()
    behaviors = text[text.index("behaviors {") : text.index("combos {")]
    page = generated.keymap_html()
    for spec in generated.MACROS.values():
        if spec["dts"]:
            assert spec["dts"].splitlines()[0] in behaviors
        if spec["label"]:
            assert spec["label"] in page
    figure = Figure()
    figure.feed(page)
    assert figure.boards == [48] * 6


def test_readme_example_is_the_one_tested():
    example = readme_macros()
    assert example["MACRO1"]["binding"] == "&kp LC(LA(SPACE))"
    assert compiled(example["MACRO1"]["binding"]) == ("kp", (0x0507002C,))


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


def test_documents_state_what_the_firmware_does():
    """The wording follows the pinned ZMK: the second key of a combo counts
    less than timeout-ms after the first press (combo.c), quick-tap less than
    quick-tap-ms after the press of the tap (behavior_hold_tap.c), a hold past
    the term types nothing, and only the left half's reset brings US mode
    back (behavior_reset.c acts on the half that sent the key)."""
    figure = Figure()
    figure.feed(g.HTML.read_text())
    readme = (ROOT / "firmware" / "README.md").read_text()
    flashing = (ROOT / "firmware" / "FLASHING.md").read_text()
    for text in (figure.text, readme):
        assert f"{g.COMBO_TIMEOUT_MS} ms 未満" in text
        assert "1 つ目を離す前に" in text
        assert "0.15 秒未満（150 ms 未満）" in text
        assert not re.search(r"\d+ ms 以内|0\.15 秒以内", text)
        assert "何も入力しない" in text
    # a hold types nothing when the Space before it was pressed 150 ms or more
    # earlier; pressed again sooner, quick-tap makes it Space however long it
    # is held; released at exactly the term it can go either way
    for text in (figure.text, readme, flashing):
        assert "前の押下から 150 ms 以上" in text
        assert "0.2 秒を超えて押し続けても" in text
        assert not re.search(r"0\.2 秒以上押", text)
    for text in (figure.text, readme):
        assert "ちょうど 0.2 秒で離したときは" in text
    assert "ちょうど 0.2 秒で離したときは" in flashing
    assert "| 長押しをやめる |" in flashing
    row = flashing.split("| 長押しをやめる |")[1].splitlines()[0]
    assert "150 ms 以上" in row and "何も入力されない" in row
    row = flashing.split("| 押し直して長押し |")[1].splitlines()[0]
    assert "150 ms 未満" in row and "空白が入力される" in row
    adjust = g.flat(g.layers()["ADJUST"])
    assert (adjust[13], adjust[10]) == ("RESET_L", "RESET_R")  # A and P
    assert (
        g.KEYS["RESET_L"][1] == "左を\n再起動"
        and g.KEYS["RESET_R"][1] == "右を\n再起動"
    )
    assert g.KEYS["RESET_L"][1] in figure.text and g.KEYS["RESET_R"][1] in figure.text
    for text in (flashing, readme):
        assert "A の位置" in text and "P の位置" in text
    assert "「左を再起動」" in flashing and "「右を再起動」" in flashing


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
