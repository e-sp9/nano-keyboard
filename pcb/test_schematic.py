# SPDX-License-Identifier: MIT
"""Connection rules for the schematic, checked on the netlist kicad-cli exports."""

import json
import os
import re
import tomllib
from pathlib import Path

import gen_schematic
import pytest
from netlist import ROOT, erc, load

N = load()
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
PADS = {int(k): v for k, v in PINMAP["pads"].items()}
U = PINMAP["module_ref"]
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
    # nothing is muted beyond the four checks KiCad 10 ignores by default
    assert {c["key"] for c in report["ignored_checks"]} == {
        "single_global_label",
        "four_way_junction",
        "simulation_model_issue",
        "footprint_filter",
    }


def test_charge_status_drives_only_the_led():
    assert net_of("U2", 3) == nodes(("U2", 3), ("D25", 1))  # cathode is pad 1
    assert net_of("D25", 2) == nodes(("D25", 2), ("R4", 2))
    # the LED is fed from behind R3, so CHG never sees the connector node
    assert N.net("R4", 1) == "VBUS_NRF" and value("R4") == "1k"
    assert ("R4", "1") not in N.on("VBUS")


def test_hall_output_reaches_only_resistor_and_slide_switch():
    assert net_of("U5", 2) == nodes(("U5", 2), ("R8", 1))
    assert value("R8") == "10k"
    assert net_of("R8", 2) == nodes(("R8", 2), ("SW26", 1))
    assert N.net("SW26", 3) == GND
    assert N.net("U5", 1) == "VBAT" and N.net("U5", 3) == GND


def always_on_domain():
    """Nets that can carry USB or battery voltage while the load switch is off.

    Walk from VBUS and the battery pad through every part except
    U3 (the load switch that isolates the rest), U6 (its diodes conduct from
    the data lines to VBUS only, USBLC6-2 data sheet p.1), J1 (separate
    contacts) and capacitors.
    """
    by_ref = {}
    for (ref, _pin), net in N.pins.items():
        by_ref.setdefault(ref, set()).add(net)
    blocked = {"U3", "U6", "J1", U}
    domain, todo = set(), ["VBUS", N.net("J2", 1), N.net("J2", 3)]
    while todo:
        net = todo.pop()
        if net in domain or net == GND:
            continue
        domain.add(net)
        for ref, _pin in N.on(net):
            if ref in blocked or ref.startswith("C"):
                continue
            todo.extend(by_ref[ref])
    return domain


def test_no_back_feed_into_the_module_when_closed():
    domain = always_on_domain()
    expected = {"VBUS", "VBUS_NRF", "VBAT", "/power/VBAT_SW", "/power/EN", "/power/TS"}
    expected |= {"/power/CHG", "/power/HALL_OUT", "/power/ISET", "/power/BAT_F"}
    expected |= {"/power/BAT_S", "/power/BAT_G", "/power/REV_DET", "/power/LED_A"}
    assert expected <= domain
    isolated = {"VDD", "/power/VSW", "VBAT_SENSE", "USB_DP", "USB_DM"}
    isolated |= {"USB_DP_ESD", "USB_DM_ESD", "/mcu/SWDIO", "/mcu/SWDCLK", "/mcu/RESET"}
    assert domain.isdisjoint(isolated)
    touching = {node for net in domain for node in N.on(net) if node[0] == U}
    assert touching == nodes((U, pad("VBUS")))
    assert net_of(U, pad("VBUS")) == nodes(
        (U, 32), ("R3", 2), ("C3", 1), ("TP6", 1), ("R4", 1)
    )
    assert N.net("R3", 1) == "VBUS" and value("R3") == "3.9"
    assert value("C3") == "4.7u 25V" and "0805" in N.comps["C3"]["footprint"]


def test_usb_sink_terminations_and_esd_path():
    for cc, r in (("A5", "R1"), ("B5", "R2")):
        assert net_of("J1", cc) == nodes(("J1", cc), (r, 1))
        assert N.net(r, 2) == GND and value(r) == "5.1k"
    for a, b, esd_in, esd_out, name, series in (
        ("A6", "B6", 1, 6, "D+", "R15"),
        ("A7", "B7", 3, 4, "D-", "R16"),
    ):
        assert net_of("J1", a) == nodes(("J1", a), ("J1", b), ("U6", esd_in))
        # one resistor land in each data line, between U6 and the module
        assert net_of("U6", esd_out) == nodes(("U6", esd_out), (series, 1))
        assert net_of(series, 2) == nodes((series, 2), (U, pad(name)))
    r15, r16 = N.comps["R15"], N.comps["R16"]
    assert r15["value"] == r16["value"] == "0"
    assert r15["footprint"] == r16["footprint"] == "Resistor_SMD:R_0402_1005Metric"
    assert PARTS["R_0R"]["alt_lcsc"] == ["C25100"]  # 27 ohm for the comparison
    assert N.net("U6", 2) == GND and N.net("U6", 5) == "VBUS"
    assert {N.net("J1", p) for p in ("A4", "A9", "B4", "B9")} == {"VBUS"}
    assert {N.net("J1", p) for p in ("A1", "A12", "B1", "B12", "SH")} == {GND}
    for sbu in ("A8", "B8"):
        assert net_of("J1", sbu) == nodes(("J1", sbu))
    assert N.on("VBUS") == nodes(
        *[("J1", p) for p in ("A4", "A9", "B4", "B9")],
        ("C1", 1),
        ("TP1", 1),
        ("U2", 6),
        ("U6", 5),
        ("R3", 1),
    )


def test_battery_path_order():
    assert net_of("J2", 1) == nodes(("J2", 1), ("F1", 1))
    # drain of the pass FET on the cell side, with the source of the detector
    assert net_of("F1", 2) == nodes(("F1", 2), ("Q1", 3), ("Q3", 2))
    assert N.net("J2", 2) == GND
    assert N.on("VBAT") == nodes(
        ("JP4", 2), ("U2", 2), ("C2", 1), ("U5", 1), ("C4", 1), ("JP3", 1), ("TP2", 1)
    )
    assert value("F1") == "0.75A" and value("Q1") == "AO3401A"
    # the charger has its own capacitor on each side: C1 on IN, C2 on OUT
    assert N.net("C1", 1) == N.net("U2", 6) == "VBUS" and N.net("C1", 2) == GND
    assert N.net("C2", 1) == N.net("U2", 2) == "VBAT" and N.net("C2", 2) == GND
    assert value("C1") == value("C2") == "2.2u 50V"


def cell_island():
    """Nets a cell on the BAT+ pad reaches while JP4 is open.

    Every part passes from any of its pins to all the others, FET gates
    included, which errs toward a larger island. Ground ends the walk. J2 is
    left out because its pads are separate pieces of copper.
    """
    by_ref = {}
    for (ref, _pin), net in N.pins.items():
        by_ref.setdefault(ref, set()).add(net)
    island, parts, todo = set(), set(), [N.net("J2", 1)]
    while todo:
        net = todo.pop()
        if net in island or net == GND:
            continue
        island.add(net)
        for ref, _pin in N.on(net):
            parts.add(ref)
            if ref not in ("JP4", "J2"):
                todo.extend(by_ref[ref])
    return island, parts


def test_cell_reaches_vbat_only_through_jp4_which_ships_open():
    jp4 = N.comps["JP4"]
    assert jp4["footprint"] == "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm"
    assert jp4["value"] == "OPEN" and PARTS["JP_OPEN"]["assembly"] == "PAD"
    assert gen_schematic.PARTS["JP_OPEN"]["footprint"] == jp4["footprint"]
    assert (N.net("JP4", 1), N.net("JP4", 2)) == ("/power/BAT_S", "VBAT")
    island, parts = cell_island()
    assert island == {
        "/power/BAT_P",
        "/power/BAT_F",
        "/power/BAT_S",
        "/power/BAT_G",
        "/power/REV_DET",
    }
    # with JP4 open neither VBAT nor anything behind it belongs to the cell, USB or not
    assert island.isdisjoint({"VBAT", "VBUS", "VBUS_NRF", "VDD", "/power/TS"})
    assert parts == {"J2", "F1", "Q1", "Q2", "Q3", "R13", "R14", "JP4"}
    # what leaves the island: JP4 to VBAT, and R13 and the gate of Q3 to ground
    leaving = {
        (ref, N.net(ref, pin))
        for ref in parts - {"J2"}
        for (r, pin) in N.pins
        if r == ref and N.net(ref, pin) not in island
    }
    assert leaving == {("JP4", "VBAT"), ("R13", GND), ("Q3", GND)}
    # no test pad on these nets: the hand-over asks for probing on part pads instead
    assert not [ref for ref in parts if ref.startswith("TP")]


def test_reverse_cell_cut_off_does_not_depend_on_the_charger():
    """Q3 senses the cell side against ground, so the charger cannot defeat it."""
    cell_side = N.net("F1", 2)
    source = net_of("Q1", 2)
    assert source == nodes(("Q1", 2), ("Q2", 2), ("R14", 1), ("JP4", 1))
    gate = net_of("Q1", 1)
    assert gate == nodes(("Q1", 1), ("Q2", 3), ("R13", 1))
    assert N.net("R13", 2) == GND and value("R13") == "10k"  # on by default
    detect = net_of("Q2", 1)
    assert detect == nodes(("Q2", 1), ("Q3", 3), ("R14", 2))
    assert value("R14") == "1M"  # the helper stays off unless Q3 pulls its gate
    assert N.net("Q3", 1) == GND and N.net("Q3", 2) == cell_side
    assert value("Q2") == "AO3401A" and value("Q3") == "AO3400A"
    assert {N.comps[q]["footprint"].split(":")[1] for q in ("Q1", "Q2", "Q3")} == {
        "SOT-23"
    }
    # the gate of the pass FET is not tied to ground directly any more
    assert ("Q1", "1") not in N.on(GND)
    # the jumper that joins the cell sits between the FET and the charger output
    assert N.net("JP4", 2) == "VBAT"


def test_cut_off_separates_always_on_parts_from_the_load():
    assert net_of("U3", 4) == nodes(("U3", 4), ("JP3", 2), ("C5", 1))
    vsw = net_of("U3", 1)
    assert vsw == nodes(("U3", 1), ("C6", 1), ("U4", 3), ("R10", 1), ("TP3", 1))
    # nothing discharges VSW: a pull-down there could hold VDD above the LDO input
    assert not any(N.net(r, 2) == GND for r, pin in vsw if r.startswith("R"))
    assert N.net("U4", 2) == "VDD" and N.net("U4", 1) == GND
    assert N.on("VDD") == nodes(
        ("U4", 2), ("C7", 1), ("C8", 1), (U, pad("VDD")), (U, pad("VDDH")), ("J3", 3)
    )
    assert {N.net("U3", 2), N.net("U3", 5)} == {GND}
    assert net_of("U3", 6) == nodes(("U3", 6))
    assert net_of(U, pad("DCCH")) == nodes((U, pad("DCCH")))


def test_enable_has_pull_down():
    assert net_of("U3", 3) == nodes(("U3", 3), ("SW26", 2), ("R9", 1), ("TP4", 1))
    assert N.net("R9", 2) == GND and value("R9") == "330k"


def test_battery_divider_feeds_an_analog_input():
    sense = PINMAP["signals"]["VBAT_SENSE"]
    assert sense["pin"] in PINMAP["ain"] and PINMAP["ain"][sense["pin"]] == sense["ain"]
    top, bottom = sense["top_ref"], sense["bottom_ref"]
    assert N.on("VBAT_SENSE") == nodes((top, 2), (bottom, 1), (U, pad(sense["pin"])))
    assert N.net(top, 1) == N.net("U3", 1) and N.net(bottom, 2) == GND
    scale = {"k": 1e3, "M": 1e6}
    ohms = {r: float(value(r)[:-1]) * scale[value(r)[-1]] for r in (top, bottom)}
    assert ohms == {top: sense["top_ohms"], bottom: sense["bottom_ohms"]}
    assert ohms == {top: 2.2e6, bottom: 150e3}


def test_charge_current_has_one_fixed_resistor():
    """No jumper, switch or second resistor can change the charge current."""
    iset = net_of("U2", 4)
    assert iset == nodes(("U2", 4), ("R5", 1), ("TP5", 1))
    assert value("R5") == "7.5k" and N.net("R5", 2) == GND
    assert not {"R6", "JP1"} & set(N.comps)
    jumpers = N.refs("JP")
    assert jumpers == ["JP3", "JP4"]  # neither is near ISET or TS
    for jp in jumpers:
        assert not {N.net(jp, 1), N.net(jp, 2)} & {N.net("U2", 4), N.net("U2", 1)}
    # JP3 ships bridged and is cut for an ammeter. JP4 ships open.
    assert "Bridged" in N.comps["JP3"]["footprint"]
    assert "Open" in N.comps["JP4"]["footprint"]
    # nothing switches the charger off or away from the cell
    assert N.on("VBUS") >= nodes(("U2", 6), ("J1", "A4"))


def test_cell_thermistor_is_the_only_one():
    """TS carries the pull-down and the pad for the thermistor on the cell.

    With no thermistor part on the board, a board sensor and a cell sensor
    can never be connected together.
    """
    ts = net_of("U2", 1)
    assert ts == nodes(("U2", 1), ("R7", 1), ("J2", 3))
    assert value("R7") == "220k" and N.net("R7", 2) == GND
    # the second lead of the thermistor has its own ground pad beside TS
    assert N.net("J2", 4) == GND and N.comps["J2"]["footprint"] == "nano:BAT_WirePads_4"
    pins = {p.number: p.name for p in gen_schematic.LIBRARY["BAT_PADS"].pins}
    assert pins == {"1": "BAT+", "2": "BAT-", "3": "TS", "4": "NTC-"}
    assert not N.refs("RT") and "JP2" not in N.comps
    assert not [r for r, c in N.comps.items() if "NTC" in c["value"].upper()]
    assert not [r for r, c in N.comps.items() if "NCP15" in c["MPN"]]
    assert "RT" not in PARTS


def test_reset_and_crystal_pins_have_no_other_use():
    fixed = PINMAP["fixed"]
    assert net_of(U, pad(fixed["RESET"])) == nodes((U, 40), ("SW25", 1), ("J3", 5))
    assert N.net("SW25", 2) == GND
    assert net_of(U, pad(fixed["XL1"])) == nodes((U, 17), ("Y1", 1), ("C9", 1))
    assert net_of(U, pad(fixed["XL2"])) == nodes((U, 18), ("Y1", 2), ("C10", 1))
    assert {N.net("C9", 2), N.net("C10", 2)} == {GND}
    assert value("C9") == value("C10") == "12p"
    # a series resistor between each probe pad and the module limits a fault current
    assert net_of(U, pad("SWDIO")) == nodes((U, 51), ("R17", 2))
    assert net_of(U, pad("SWDCLK")) == nodes((U, 53), ("R18", 2))
    assert net_of("J3", 1) == nodes(("J3", 1), ("R17", 1))
    assert net_of("J3", 2) == nodes(("J3", 2), ("R18", 1))
    assert value("R17") == value("R18") == "1k"
    assert N.net("J3", 4) == GND and N.net("J3", 3) == "VDD"


def test_matrix_has_one_diode_per_key_in_one_direction():
    rows, cols = PINMAP["matrix"]["rows"], PINMAP["matrix"]["cols"]
    seen = set()
    for i in range(rows * cols):
        sw, d = f"SW{i + 1}", f"D{i + 1}"
        r, c = divmod(i, cols)
        assert N.comps[sw]["Key"] == f"R{r}C{c}"
        assert N.net(sw, 1) == f"COL{c}"
        assert net_of(sw, 2) == nodes((sw, 2), (d, 2))  # anode (pad 2) at the switch
        assert N.net(d, 1) == f"ROW{r}"  # cathode (pad 1) at the row
        assert N.net(sw, 3) == GND
        assert value(d) == "1N4148WT"
        seen.add((N.net(sw, 1), N.net(d, 1)))
    assert len(seen) == rows * cols == 24
    assert len(N.refs("D")) == 26  # 24 key diodes, charge LED, unpopulated LED
    for r in range(rows):
        assert len(N.on(f"ROW{r}")) == cols + 1
    for c in range(cols):
        assert len(N.on(f"COL{c}")) == rows + 1


def expected_module_nets():
    m, fixed = PINMAP["matrix"], PINMAP["fixed"]
    want = {p: f"ROW{i}" for i, p in enumerate(m["row_pins"])}
    want |= {p: f"COL{i}" for i, p in enumerate(m["col_pins"])}
    want[PINMAP["signals"]["VBAT_SENSE"]["pin"]] = "VBAT_SENSE"
    want[PINMAP["signals"]["STAT_LED"]["pin"]] = "/mcu/STAT_LED"
    for net in ("XL1", "XL2", "RESET", "SWDIO", "SWDCLK"):
        want[fixed[net]] = f"/mcu/{net}"
    want[fixed["USB_DP"]], want[fixed["USB_DM"]] = "USB_DP", "USB_DM"
    want[fixed["VBUS_NRF"]] = "VBUS_NRF"
    want |= {p: "VDD" for p in fixed["VDD"]}
    want[fixed["GND"]] = GND
    return want


def test_every_module_pad_is_assigned_or_left_open():
    want = expected_module_nets()
    assert set(want) <= set(PADS.values())  # every used pin exists on the module
    assert sorted(PADS) == list(range(1, 62))
    for num, name in PADS.items():
        got = N.net(U, num)
        if name in want:
            assert got == want[name], (num, name)
        else:
            assert got.startswith("unconnected-") and len(N.on(got)) == 1, (num, name)
    assert N.comps[U]["footprint"] == "RF_Module:Raytac_MDBT50Q"


def test_pin_choices_stay_inside_the_allowed_pools():
    m, swap = PINMAP["matrix"], PINMAP["swap"]
    gpio = [*m["row_pins"], *m["col_pins"], PINMAP["signals"]["STAT_LED"]["pin"]]
    sense = PINMAP["signals"]["VBAT_SENSE"]["pin"]
    assert len(set(gpio) | {sense}) == len(gpio) + 1  # no pin used twice
    assert set(gpio) <= set(swap["gpio_pool"]) and sense in swap["ain_pool"]
    assert set(swap["ain_pool"]) == set(PINMAP["ain"])
    assert set(swap["reserved"]).isdisjoint({*gpio, sense})
    assert set(swap["gpio_pool"]) | set(swap["reserved"]) == {
        v for v in PADS.values() if v.startswith("P")
    }
    assert swap["unused_policy"]


def test_unpopulated_status_led():
    led = PINMAP["signals"]["STAT_LED"]["pin"]
    assert net_of(U, pad(led)) == nodes((U, pad(led)), ("R12", 1))
    assert net_of("R12", 2) == nodes(("R12", 2), ("D26", 2)) and N.net("D26", 1) == GND
    assert N.comps["R12"]["dnp"] and N.comps["D26"]["dnp"]
    assert [r for r, c in N.comps.items() if c["dnp"]] == ["D26", "R12"]


@pytest.mark.parametrize(
    "tp,net",
    [
        ("TP1", "VBUS"),
        ("TP2", "VBAT"),
        ("TP3", "/power/VSW"),
        ("TP4", "/power/EN"),
        ("TP5", "/power/ISET"),
        ("TP6", "VBUS_NRF"),
        ("TP7", "GND"),  # beside TP1 for a short probe ground
        ("TP8", "GND"),  # beside TP6
    ],
)
def test_test_points(tp, net):
    assert N.net(tp, 1) == net
    assert N.comps[tp]["footprint"] == "TestPoint:TestPoint_Pad_D1.0mm"


def test_diode_symbols_use_pad_1_as_cathode():
    """KiCad's diode and LED footprints number the cathode 1. The symbols must agree."""
    for name in ("D_H", "LED_H"):
        pins = {p.number: (p.name, p.x) for p in gen_schematic.LIBRARY[name].pins}
        assert pins == {"1": ("K", 3), "2": ("A", -3)}
    # the open jumper is drawn without the bar that joins the two halves
    opened, bridged = (gen_schematic.LIBRARY[n] for n in ("JP_Open_H", "JP_Bridged_H"))
    assert len(bridged.graphics) == len(opened.graphics) + 1
    for ref in N.refs("D"):
        assert N.comps[ref]["footprint"].split(":")[0] in ("Diode_SMD", "LED_SMD")
    # three-pin parts: TO-236 for the TI and AOS parts, the wider body for Torex
    footprints = {r: N.comps[r]["footprint"].split(":")[1] for r in ("U4", "U5", "Q1")}
    assert footprints == {"U4": "SOT-23-3", "U5": "SOT-23", "Q1": "SOT-23"}
    # P- and N-channel FET share one pin order: 1 gate, 2 source, 3 drain
    for name in ("Q_PMOS_GSD", "Q_NMOS_GSD"):
        pins = {p.number: p.name for p in gen_schematic.LIBRARY[name].pins}
        assert pins == {"1": "G", "2": "S", "3": "D"}


def test_pad_table_matches_kicad_symbol_for_the_module():
    """KiCad's own MDBT50Q-1MV2 symbol is a second source for the 61 pad names."""
    candidates = [
        os.environ.get("KICAD10_SYMBOL_DIR", ""),
        "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
        "/usr/share/kicad/symbols",
    ]
    found = [Path(c) / "RF_Module.kicad_sym" for c in candidates if c]
    found = [f for f in found if f.exists()]
    if not found:
        pytest.skip("KiCad symbol library not installed")
    text = found[0].read_text()
    body = text[text.index('(symbol "MDBT50Q-1MV2"') :]
    body = body[: body.index('\n\t(symbol "', 10)]
    pins = re.findall(r'\(name "([^"]*)"[\s\S]*?\(number "(\d+)"', body)
    theirs = {int(num): name for name, num in pins}
    assert theirs == PADS
