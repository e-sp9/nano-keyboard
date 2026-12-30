# SPDX-License-Identifier: MIT
"""pinmap.toml, the schematic, the CAD model and the ZMK devicetree agree."""

import re
import tomllib

import gen_devicetree
import gen_footprints
import gen_schematic
import v2_architecture as v
from netlist import ROOT, load

N = load()
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
MATRIX = PINMAP["matrix"]
PADS = {name: int(k) for k, name in PINMAP["pads"].items() if name.startswith("GPIO")}
BOARD = ROOT / "firmware" / "boards" / "e-sp9" / "nano"
DTS = (BOARD / "nano-pins.dtsi").read_text()


def block(name):
    return re.search(rf"{name}\s*=(.*?);", DTS, re.DOTALL).group(1)


def gpios(name, flags):
    found = re.findall(r"<&gpio0 (\d+) ([^>]+)>", block(name))
    assert all(f == flags for _, f in found), found
    return [f"GPIO{num}" for num, _ in found]


def test_rows_and_columns_match_in_all_three():
    rows = gpios("row-gpios", "(GPIO_ACTIVE_HIGH | GPIO_PULL_DOWN)")
    cols = gpios("col-gpios", "GPIO_ACTIVE_HIGH")
    assert rows == MATRIX["row_pins"] and cols == MATRIX["col_pins"]
    for pin, net in zip(
        rows + cols, MATRIX["row_nets"] + MATRIX["col_nets"], strict=True
    ):
        assert N.net(PINMAP["mcu_ref"], PADS[pin]) == net
    assert MATRIX["diode_direction"] == "col2row"
    assert 'diode-direction = "col2row"' in DTS


def test_generated_files_are_current():
    """The committed files are exactly what the generators produce."""
    assert gen_devicetree.pins() == DTS
    assert gen_devicetree.layouts() == (BOARD / "nano-layouts.dtsi").read_text()
    files, _project, count = gen_schematic.build()
    assert count == len(N.comps) == 164
    footprints = gen_footprints.build()
    for path, text in {**files, **footprints}.items():
        assert path.read_text() == text, path.name
    lib = ROOT / "kicad" / "lib" / "nano.pretty"
    assert set(lib.iterdir()) == set(footprints)


def test_matrix_position_is_the_place_on_the_table():
    """Row 0 is the rear row and column 0 the leftmost, as the user sees the
    open keyboard: RC(r, c) in the devicetree, Key and Seat in the schematic,
    and the seats of the CAD model."""
    cells = [tuple(map(int, m)) for m in re.findall(r"RC\((\d+),(\d+)\)", block("map"))]
    spots = sorted(
        (seat for side in "LR" for seat in v.seats(side)), key=lambda p: (-p[1], p[0])
    )
    assert cells == [(r, c) for r in range(4) for c in range(12)]
    by_seat = {
        tuple(map(float, c["Seat"].split(","))): (ref, c["Key"])
        for ref, c in N.comps.items()
        if ref.startswith("SW")
    }
    assert len(spots) == len(by_seat) == 48
    for (r, c), seat in zip(cells, spots, strict=True):
        ref, key = by_seat[seat]
        assert key == f"R{r}C{c}", (seat, ref)
        # numbers: 1-24 on the right board, 101-124 on the left
        assert int(ref[2:]) == r * 6 + c % 6 + 1 + (100 if c < 6 else 0)
        assert (seat[0] < 0) == (c < 6)


def test_keymap_has_48_bindings_per_layer():
    keymap = (BOARD / "nano.keymap").read_text()
    # the layers of the keymap node; behaviors and combos have bindings too
    keymap = keymap[keymap.index('compatible = "zmk,keymap";') :]
    layers = re.findall(r"bindings = <(.*?)>;", keymap, re.DOTALL)
    assert len(layers) == 6
    for body in layers:
        assert len(re.findall(r"&\w+", body)) == 48
    layout = (BOARD / "nano-layouts.dtsi").read_text()
    assert layout.count("&key_physical_attrs") == 48
