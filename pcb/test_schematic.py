# SPDX-License-Identifier: MIT
"""Connection rules for the schematic, checked on the netlist kicad-cli exports."""

import json
import os
import re
import tomllib
from collections import Counter
from pathlib import Path

import gen_schematic
import pytest
from netlist import ROOT, erc, load

N = load()
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
PADS = {int(k): v for k, v in PINMAP["pads"].items()}
U = PINMAP["mcu_ref"]
GND = "GND"


def pad(name):
    (found,) = [n for n, v in PADS.items() if v == name]
    return found


def nodes(*pairs):
    return frozenset((ref, str(pin)) for ref, pin in pairs)


def net_of(ref, pin):
    return N.on(N.net(ref, pin))


def value(ref):
    return N.comps[ref]["value"]


def test_erc_has_no_violations_or_exclusions():
    found, excluded, report = erc()
    assert report["kicad_version"] == "10.0.8"
    assert report["included_severities"] == ["error", "warning", "exclusion"]
    assert found == [] and excluded == []
    project = json.loads((ROOT / "kicad" / "nano" / "nano.kicad_pro").read_text())
    assert project["erc"]["erc_exclusions"] == []
    assert "rule_severities" not in project["erc"]
    # nothing is muted beyond the four checks KiCad 10 ignores by default
    assert {c["key"] for c in report["ignored_checks"]} == {
        "single_global_label",
        "four_way_junction",
        "simulation_model_issue",
        "footprint_filter",
    }


def test_only_the_agreed_semiconductors():
    """MCU with its Flash, one regulator, one clamp, one diode per key. No
    charger, radio, supervisor, load switch, sensor or battery part."""
    chips = {r: N.comps[r]["Part"] for r in N.comps if r[0] in "UQ"}
    assert chips == {"U1": "U1", "U2": "U2", "U3": "U3", "U4": "U4"}
    diodes = Counter(N.comps[r]["Part"] for r in N.refs("D"))
    assert diodes == {"D_KEY": 48}
    assert {r.rstrip("0123456789") for r in N.comps} == {
        "C",
        "D",
        "F",
        "H",
        "J",
        "JP",
        "R",
        "SW",
        "TP",
        "U",
        "Y",
    }
    # no header for a probe: SWD is two bare test pads
    assert {N.comps[f"TP{i}"]["Signal"] for i in (7, 8)} == {"SWCLK", "SWDIO"}
    assert PARTS["TP"]["assembly"] == "PAD"


def test_usb_input():
    for cc, r in (("A5", "R1"), ("B5", "R2")):
        esd = PINMAP["esd"]["CC1" if cc == "A5" else "CC2"]
        assert net_of("J1", cc) == nodes(("J1", cc), (r, 1), ("U4", esd))
        assert N.net(r, 2) == GND and value(r) == "5.1k"
    for a, b, name, far, near, esd in (
        ("A6", "B6", "USB_DP", "R5", "R3", PINMAP["esd"]["USB_DP"]),
        ("A7", "B7", "USB_DM", "R6", "R4", PINMAP["esd"]["USB_DM"]),
    ):
        assert net_of("J1", a) == nodes(("J1", a), ("J1", b), ("U4", esd), (far, 1))
        assert net_of(far, 2) == nodes((far, 2), (near, 1))
        assert net_of(near, 2) == nodes((near, 2), (U, pad(name)))
        assert (value(near), value(far)) == ("22", "5.1")
    assert N.net("U4", 2) == GND and N.net("U4", 5) == "VBUS"
    assert {N.net("J1", p) for p in ("A1", "A12", "B1", "B12", "SH")} == {GND}
    for sbu in ("A8", "B8"):
        assert net_of("J1", sbu) == nodes(("J1", sbu))


def test_supply_path():
    """Connector, clamp, fuse, capacitors, regulator, in this order."""
    vbus = [("J1", p) for p in ("A4", "A9", "B4", "B9")]
    assert N.on("VBUS") == nodes(*vbus, ("U4", 5), ("F1", 1), ("TP1", 1))
    assert N.on("VBUS_F") == nodes(
        ("F1", 2), ("C1", 1), ("C2", 1), ("U3", 6), ("U3", 4), ("TP2", 1)
    )
    assert {N.net("U3", p) for p in (3, 5, 7)} == {GND}
    assert N.net("U3", 1) == N.net("U3", 2) == N.net("C3", 1) == "+3V3"
    assert value("U3") == "TLV76733" and value("C3") == "10u"
    # +1V1 comes from the MCU itself and feeds nothing else
    supply = {ref for ref, _ in N.on("+1V1")}
    assert supply == {U, "C11", "C12", "C15", "TP4"}


def test_every_supply_pad_has_its_capacitor():
    near = {
        N.comps[r]["Near"]: (r, value(r), N.net(r, 1))
        for r in N.refs("C")
        if N.comps[r].get("Near")
    }
    wanted = {
        pad: name for pad, name in PADS.items() if N.net(U, pad) in ("+3V3", "+1V1")
    }
    # 48 (USB_VDD) and 49 (IOVDD) are neighbours and share one
    covered = {int(k.split("-")[1]) for k in near if "、" not in k}
    covered |= {48, 49}
    assert covered == set(wanted)
    assert near["U1-45"][1] == near["U1-44"][1] == "1u"
    for key, (_, _, net) in near.items():
        assert net == N.net(U, re.findall(r"\d+", key)[1])
    assert N.net("C13", 1) == N.net("U2", 8) == "+3V3"


def test_flash():
    order = {1: "SS", 2: "SD1", 3: "SD2", 5: "SD0", 6: "SCLK", 7: "SD3"}
    for pin, name in order.items():
        got = {n for n in net_of("U2", pin) if n[0] in ("U1", "U2")}
        assert got == nodes(("U2", pin), (U, pad(f"QSPI_{name}")))
    assert N.net("U2", 8) == "+3V3" and {N.net("U2", 4), N.net("U2", 9)} == {GND}


def test_boot_reset_and_crystal():
    ss, run = N.net(U, pad("QSPI_SS")), N.net(U, pad("RUN"))
    assert N.on(ss) == nodes((U, pad("QSPI_SS")), ("U2", 1), ("R8", 2), ("R9", 1))
    assert N.net("R8", 1) == "+3V3" and value("R8") == "10k"
    assert value("R9") == "1k" and N.net("R9", 2) == N.net("JP1", 1)
    assert N.net("JP1", 2) == N.net("JP2", 2) == GND
    assert N.on(run) == nodes((U, pad("RUN")), ("R10", 2), ("JP2", 1))
    assert N.net("R10", 1) == "+3V3" and value("R10") == "10k"
    assert N.comps["JP1"]["value"] == "BOOT" and N.comps["JP2"]["value"] == "RESET"
    # bare pads on the back, no button to buy
    for ref in ("JP1", "JP2"):
        assert N.comps[ref]["footprint"] == "nano:ShortPads_2x_P1.8mm"
    assert net_of(U, pad("XIN")) == nodes((U, pad("XIN")), ("Y1", 1), ("C16", 1))
    assert net_of(U, pad("XOUT")) == nodes((U, pad("XOUT")), ("R7", 2))
    assert net_of("Y1", 3) == nodes(("Y1", 3), ("C17", 1), ("R7", 1))
    assert {N.net(r, 2) for r in ("C16", "C17", "Y1")} | {N.net("Y1", 4)} == {GND}
    assert value("R7") == "1k"


def test_matrix_has_one_diode_per_key_in_one_direction():
    seen = set()
    for r in range(4):
        for c in range(12):
            left = c < 6
            i = r * 6 + c % 6 + 1 + (100 if left else 0)
            sw, d = f"SW{i}", f"D{i}"
            col = f"L_COL{c}" if left else f"RCOL{c - 6}"
            row = f"L_ROW{r}" if left else f"ROW{r}"
            assert N.comps[sw]["Key"] == f"R{r}C{c}"
            assert N.net(sw, 1) == col
            assert net_of(sw, 2) == nodes((sw, 2), (d, 2))  # anode at the switch
            assert N.net(d, 1) == row  # cathode at the row
            assert N.net(sw, 3) == ("/left/L_FRAME" if left else GND)
            seen.add((col, row))
    assert len(seen) == 48


def test_mcu_pads():
    m = PINMAP["matrix"]
    want = dict(zip(m["row_pins"], m["row_nets"], strict=True))
    want |= dict(zip(m["col_pins"], m["col_nets"], strict=True))
    assert len(want) == 16
    for net, pins in PINMAP["fixed"].items():
        for name in pins if isinstance(pins, list) else [pins]:
            want[name] = net
    assert sorted(PADS) == list(range(1, 58))
    for num, name in PADS.items():
        got = N.net(U, num)
        if name in want:
            assert got.split("/")[-1] == want[name], (num, name)
        else:
            assert re.fullmatch(r"GPIO\d+", name)
            assert got.startswith("unconnected-") and len(N.on(got)) == 1, (num, name)
    assert N.comps[U]["footprint"].startswith("Package_DFN_QFN:QFN-56-1EP_7x7mm")


def test_pin_choices_stay_inside_the_allowed_pool():
    m, swap = PINMAP["matrix"], PINMAP["swap"]
    gpio = [*m["row_pins"], *m["col_pins"]]
    assert len(set(gpio)) == len(gpio) and set(gpio) <= set(swap["gpio_pool"])
    assert set(swap["reserved"]).isdisjoint(gpio)
    assert set(swap["gpio_pool"]) | set(swap["reserved"]) == {
        v for v in PADS.values() if v.startswith("GPIO")
    }


@pytest.mark.parametrize(
    "tp,net",
    [
        ("TP1", "VBUS"),
        ("TP2", "VBUS_F"),
        ("TP3", "+3V3"),
        ("TP4", "+1V1"),
        ("TP5", "GND"),
        ("TP6", "GND"),
        ("TP7", "/mcu/SWCLK"),
        ("TP8", "/mcu/SWDIO"),
    ],
)
def test_test_points(tp, net):
    assert N.net(tp, 1) == net
    assert N.comps[tp]["footprint"] == "TestPoint:TestPoint_Pad_D1.5mm"


def test_diode_symbol_uses_pad_1_as_cathode():
    """KiCad's diode footprints number the cathode 1. The symbol must agree."""
    pins = {p.number: p.name for p in gen_schematic.LIBRARY["D_H"].pins}
    assert pins == {"1": "K", "2": "A"}


def kicad_symbol(library, name):
    found = [
        Path(c) / f"{library}.kicad_sym"
        for c in (
            os.environ.get("KICAD10_SYMBOL_DIR", ""),
            "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
            "/usr/share/kicad/symbols",
        )
        if c and (Path(c) / f"{library}.kicad_sym").exists()
    ]
    if not found:
        pytest.skip("KiCad symbol library not installed")
    text = found[0].read_text()
    body = text[text.index(f'(symbol "{name}"') :]
    end = body.find('\n\t(symbol "', 10)
    return {
        num: pin
        for pin, num in re.findall(
            r'\(name "([^"]*)"[\s\S]*?\(number "(\d+)"', body[:end]
        )
    }


def test_pad_table_matches_kicad_symbol_for_the_mcu():
    """KiCad's own RP2040 symbol is a second source for the 57 pad names."""
    theirs = kicad_symbol("MCU_RaspberryPi", "RP2040")
    assert len(theirs) == 57

    def plain(name):
        # KiCad writes GPIO26/ADC0, ~{QSPI_SS} and QSPI_SD0 with small variations
        name = re.sub(r"[~{}]", "", name).split("/")[0].split("_ADC")[0]
        return {"SWDIO": "SWD", "USB_D+": "USB_DP", "USB_D-": "USB_DM"}.get(name, name)

    for num, name in PADS.items():
        assert plain(theirs[str(num)]) == name, (num, theirs[str(num)], name)
