# SPDX-License-Identifier: MIT
"""pinmap.toml, the schematic netlist and the ZMK devicetree must agree."""

import re
import tomllib

import gen_devicetree
import gen_footprints
import gen_schematic
import numpy as np
import step1_architecture as a
from netlist import ROOT, load

N = load()
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
PADS = {v: int(k) for k, v in PINMAP["pads"].items() if v.startswith("P")}
BOARD = ROOT / "firmware" / "boards" / "e-sp9" / "nano"
DTS = (BOARD / "nano-pins.dtsi").read_text()
U = PINMAP["module_ref"]
ROWS, COLS = PINMAP["matrix"]["rows"], PINMAP["matrix"]["cols"]


def block(name):
    return re.search(rf"{name}\s*=(.*?);", DTS, re.DOTALL).group(1)


def gpios(name, flags):
    found = re.findall(r"<&gpio(\d) (\d+) ([^>]+)>", block(name))
    assert all(f == flags for *_, f in found), found
    return [f"P{port}.{int(num):02d}" for port, num, _ in found]


def dts_transform():
    cells = re.findall(r"RC\((\d+),(\d+)\)", block("map"))
    grid = np.array(cells, dtype=int).reshape(ROWS, 2 * COLS, 2)
    return {(r, c): tuple(grid[r, c]) for r in range(ROWS) for c in range(2 * COLS)}


def test_rows_and_columns_match_in_all_three():
    rows = gpios("row-gpios", "(GPIO_ACTIVE_HIGH | GPIO_PULL_DOWN)")
    cols = gpios("col-gpios", "GPIO_ACTIVE_HIGH")
    assert rows == PINMAP["matrix"]["row_pins"]
    assert cols == PINMAP["matrix"]["col_pins"]
    for i, pin in enumerate(rows):
        assert N.net(U, PADS[pin]) == f"ROW{i}"
    for i, pin in enumerate(cols):
        assert N.net(U, PADS[pin]) == f"COL{i}"
    assert re.search(r'diode-direction = "(\w+)"', DTS).group(1) == "col2row"
    assert PINMAP["matrix"]["diode_direction"] == "col2row"
    # col2row drives the column and reads the row, so the cathode faces the row
    assert all(N.net(f"D{i + 1}", 1).startswith("ROW") for i in range(ROWS * COLS))


def test_battery_sense_matches_in_all_three():
    sense = PINMAP["signals"]["VBAT_SENSE"]
    assert int(re.search(r"io-channels = <&adc (\d+)>", DTS).group(1)) == sense["ain"]
    assert PINMAP["ain"][sense["pin"]] == sense["ain"]
    assert N.net(U, PADS[sense["pin"]]) == "VBAT_SENSE"
    out = int(re.search(r"output-ohms = <(\d+)>", DTS).group(1))
    full = int(re.search(r"full-ohms = <(\d+)>", DTS).group(1))
    assert (out, full) == (
        sense["bottom_ohms"],
        sense["top_ohms"] + sense["bottom_ohms"],
    )
    assert N.comps[sense["bottom_ref"]]["value"] == "150k" and out == 150_000
    assert N.comps[sense["top_ref"]]["value"] == "2.2M" and full - out == 2_200_000


def test_generated_files_are_current():
    """The committed files are exactly what the generators produce from pinmap.toml."""
    assert gen_devicetree.pins() == DTS
    assert gen_devicetree.layouts() == (BOARD / "nano-layouts.dtsi").read_text()
    files, _project, count = gen_schematic.build()
    assert count == len(N.comps) == 107
    for path, text in {**files, **gen_footprints.build()}.items():
        assert path.read_text() == text, path.name


def test_left_and_right_share_one_board_definition():
    left = (BOARD / "nano_left_nrf52840_zmk.dts").read_text()
    right = (BOARD / "nano_right_nrf52840_zmk.dts").read_text()
    assert '#include "nano.dtsi"' in left and '#include "nano.dtsi"' in right
    assert "col-offset" not in left
    assert (
        re.search(r"&matrix_transform0 \{\s*col-offset = <(\d+)>;", right).group(1)
        == "6"
    )
    assert '#include "nano-pins.dtsi"' in (BOARD / "nano.dtsi").read_text()
    conf = (BOARD / "Kconfig.defconfig").read_text()
    central = conf.split("if BOARD_NANO_LEFT\n")[1].split("endif")[0]
    assert "ZMK_SPLIT_ROLE_CENTRAL" in central


def keyboard_grid():
    xs = np.arange(-93.5, 94, 17)
    ys = np.arange(25.5, -26, -17)
    return {
        (float(x), float(y)): (r, c) for r, y in enumerate(ys) for c, x in enumerate(xs)
    }


def test_seats_and_rotation_cover_the_4_by_12_keyboard():
    """Derive both halves from the Step 1 solids and compare with the devicetree."""
    parts = a.keyboard(a.Stack())
    grid, table = keyboard_grid(), dts_transform()
    assert len(grid) == 48 and len(a.SEATS) == ROWS * COLS
    seen = {}
    for i, seat in enumerate(a.SEATS):
        sw = f"SW{i + 1}"
        r, c = divmod(i, COLS)
        assert N.comps[sw]["Seat"] == f"{seat[0]:g},{seat[1]:g}"
        assert (N.net(sw, 1), N.net(f"D{i + 1}", 1)) == (f"COL{c}", f"ROW{r}")
        key = parts[f"PG{i:02}"]
        for side, solid, offset in (("R", key, COLS), ("L", a.opposite(key), 0)):
            x0, y0, _, x1, y1, _ = solid.bounding_box()
            centre = (round((x0 + x1) / 2, 6), round((y0 + y1) / 2, 6))
            position = grid[centre]
            assert position not in seen, (position, sw, side)
            seen[position] = (side, sw)
            # the half reports RC(r, c); the right half adds col-offset
            assert table[position] == (r, c + offset), (side, sw, position)
            assert (side == "L") == (position[1] < COLS)
    assert set(seen) == set(grid.values())


def test_rotation_reverses_rows_and_columns_on_the_left():
    table = dts_transform()
    for r in range(ROWS):
        for c in range(COLS):
            assert table[(r, c)] == (ROWS - 1 - r, COLS - 1 - c)
            assert table[(r, c + COLS)] == (r, c + COLS)
    assert gen_devicetree.transform(ROWS, COLS)[0][0] == (3, 5)
    cols = int(re.search(r"columns = <(\d+)>", DTS).group(1))
    rows = int(re.search(r"rows = <(\d+)>", DTS).group(1))
    assert (rows, cols) == (ROWS, 2 * COLS)


def test_keymap_has_48_bindings_per_layer():
    keymap = (BOARD / "nano.keymap").read_text()
    # the layers of the keymap node; behaviors and combos have bindings too
    keymap = keymap[keymap.index('compatible = "zmk,keymap";') :]
    layers = re.findall(r"bindings = <(.*?)>;", keymap, re.DOTALL)
    assert len(layers) >= 2
    for body in layers:
        assert len(re.findall(r"&\w+", body)) == 48
    layout = (BOARD / "nano-layouts.dtsi").read_text()
    assert layout.count("&key_physical_attrs") == 48
