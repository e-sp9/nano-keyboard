# SPDX-License-Identifier: MIT
"""Worst-case margins of the circuit. The numbers come from pcb/circuit.py.

Several tests also evaluate the circuit as it was before the reviews
(6.2 kohm on ISET, 1 uF on the charger, 2.2 ohm in front of the module, the
gate of the pass FET on ground, 2.2 Mohm on the detector, the 1 Mohm /
2.2 Mohm divider) and assert that the same check fails there.

The reversed-cell tests cover steady states. Nothing here is a statement about
the instant a cell touches the pads of a board that already has USB power.
"""

import re

import circuit as c
import pytest
from netlist import ROOT, load

N = load()
BOARD = ROOT / "firmware" / "boards" / "e-sp9" / "nano"
RECORD = ROOT / "firmware" / "record"


def test_board_values_match_the_schematic():
    refs = ("R3", "R4", "R5", "R7", "R8", "R9", "R10", "R11", "R13", "R14")
    values = {r: N.comps[r]["value"] for r in (*refs, "R15", "R17")}
    assert values == {
        "R3": "3.9",
        "R4": "1k",
        "R5": "7.5k",
        "R7": "220k",
        "R8": "10k",
        "R9": "330k",
        "R10": "2.2M",
        "R11": "150k",
        "R13": "10k",
        "R14": "1M",
        "R15": "0",
        "R17": "1k",
    }
    assert (c.R_VBUS, c.R_LED, c.R_ISET, c.R_TS) == (3.9, 1e3, 7.5e3, 220e3)
    assert N.comps["R3"]["MPN"] == "0603WAF390KT5E"
    assert (c.R_HALL, c.R_EN, c.R_TOP, c.R_BOTTOM) == (10e3, 330e3, 2.2e6, 150e3)
    assert (c.R_GATE, c.R_DETECT, c.R_USB_SERIES, c.R_SWD) == (10e3, 1.0e6, 0.0, 1e3)
    for ref, name in (("C1", c.C_VBUS_IN), ("C2", c.C_OUT), ("C3", c.C_VBUS_NRF)):
        assert N.comps[ref]["MPN"] == name, ref
    assert N.comps["C3"]["value"] == "4.7u 25V" and c.MLCC[c.C_VBUS_NRF][0] == 4.7e-6
    for ref in ("C1", "C2"):
        assert N.comps[ref]["value"] == "2.2u 50V", ref
    assert c.MLCC[c.C_VBUS_IN][0] == c.MLCC[c.C_OUT][0] == 2.2e-6
    for ref in ("C5", "C6", "C7"):
        assert N.comps[ref]["MPN"] == "CL10A105KB8NNNC", ref
    assert N.comps["C8"]["MPN"] == "CL10A106KP8NNNC"
    assert N.comps["C9"]["value"] == "12p" and c.C_XTAL == 12e-12
    assert N.comps["Y1"]["value"] == "32.768kHz 9pF" and c.XTAL["cl"] == 9e-12
    assert N.comps["Q1"]["MPN"] == N.comps["Q2"]["MPN"] == "AO3401A"
    assert N.comps["Q3"]["MPN"] == "AO3400A"


# --- charge current and USB ----------------------------------------------------


def test_charge_current_fits_the_small_cells():
    low, typ, high = c.charge_current()
    assert [round(1000 * x, 1) for x in (low, typ, high)] == [64.5, 72.0, 79.7]
    assert c.BQ_RISET[0] <= c.R_ISET <= c.BQ_RISET[1]
    assert c.R_ISET * (1 - c.R_TOL) > c.BQ_ISET_SHORT
    for mah in c.CELLS_MAH:
        assert 1000 * high <= c.CELL_CHARGE_C * mah, mah
        # done inside 60 % of the nominal timer, which may run at half speed
        assert c.charge_hours(mah, low) <= 0.6 * c.BQ_SAFETY_TIMER_H, mah
    assert round(1000 * high / min(c.CELLS_MAH), 2) == 0.38  # C rate, 210 mAh
    # a 550 mAh cell on this resistor would outlast the nominal timer
    assert c.charge_hours(550, low) > c.BQ_SAFETY_TIMER_H
    # the variant for large cells is another build, not a setting on this board
    assert [round(1000 * x) for x in c.charge_current(3.3e3)] == [147, 164, 181]


def test_usb_input_stays_under_one_unit_load():
    parts = c.usb_input()
    total = sum(parts.values())
    assert {k: round(1e3 * v, 2) for k, v in parts.items()} == {
        "charge": 79.66,
        "charger": 1.0,
        "led": 3.94,
        "module": 2.4,
        "cable_pull_up": 0.11,
        "esd": 0.0,
    }
    assert round(1e3 * total, 1) == 87.1
    assert total < c.USB_UNIT_LOAD - 0.010  # more than 10 mA to spare
    # the resistor of the earlier circuit breaks the same check
    assert sum(c.usb_input(6.2e3).values()) > c.USB_UNIT_LOAD
    # and so would the variant for large cells: it needs a source that grants more
    assert sum(c.usb_input(3.3e3).values()) > c.USB_UNIT_LOAD
    # every image that enumerates declares bMaxPower in units of 2 mA, as the
    # build generated it (firmware/record); the right half's image does not
    for image in ("nano_left", "nano_left-logging", "nano_right-logging"):
        text = (RECORD / f"{image}.config").read_text()
        declared = 2e-3 * int(
            re.search(r"^CONFIG_USB_MAX_POWER=(\d+)$", text, re.MULTILINE)[1]
        )
        assert total <= declared <= c.USB_UNIT_LOAD, image
    for image in ("nano_right", "settings_reset"):
        assert "CONFIG_USB_MAX_POWER" not in (RECORD / f"{image}.config").read_text()
    # suspend is not supported: the charger alone takes more than the limit
    assert c.charge_current()[0] > max(c.USB_SUSPEND)


def test_usb_bypass_capacitance_and_inrush():
    nominal, charge = c.usb_bypass()
    # C1 and C3 at +10 %. C3 sits behind R3 and is counted all the same
    assert round(1e6 * nominal, 2) == 7.59 and nominal < c.USB_BYPASS_C_MAX
    assert round(1e6 * charge, 1) == 36.4
    assert charge < c.USB_BYPASS_C_MAX * c.USB_VBUS[1]  # 52.5 uC
    # 10 uF on the protected node put the nominal sum over the limit
    assert c.MLCC["CL10A106KP8NNNC"][0] + c.MLCC[c.C_VBUS_IN][0] > c.USB_BYPASS_C_MAX


def test_termination_precharge_and_heat():
    low, typ, high = c.charge_current()
    term = (c.BQ_TERM[0] * low, c.BQ_TERM[1] * typ, c.BQ_TERM[2] * high)
    assert [round(1000 * x, 2) for x in term] == [5.81, 7.2, 8.76]
    assert round(1000 * c.BQ_PRECHARGE[2] * high, 1) == 17.5
    # closed and charging, the load is the always-on parts only
    assert c.OFF_UA * 1e-6 < term[0] / 1000
    # open and connected, the average is far below the threshold but radio
    # bursts are not: termination is then not guaranteed
    average = c.ZMK_CENTRAL * 1e-6
    burst = (c.NRF_TX_0DBM_DCDC + c.NRF_CPU_DCDC) * 3.0 / c.LDO_VOUT[1]
    assert average < term[0] / 10
    assert round(1000 * burst, 1) == 8.8 and burst > term[0]
    # the LED is not a load on OUT, so OUT current = cell current + JP3 current
    assert N.net("R4", 1) != "VBAT"
    # heat is highest where fast charge starts, not at 3.4 V
    hot = c.bq_power(c.USB_C_VBUS_MAX, c.BQ_VLOWV[0], high)
    assert round(hot, 3) == 0.247
    for ambient in (c.CELL_CHARGE_TEMP[1], c.TEMP_RANGE[1]):
        assert ambient + hot * c.BQ_THETA_JA < c.BQ_TJ_REG - 30
    # the earlier design at its high setting would have reached the limit there
    assert 45 + c.bq_power(5.5, 2.4, 0.2235) * c.BQ_THETA_JA > c.BQ_TJ_REG


# --- battery temperature -------------------------------------------------------


def test_cell_thermistor_window_over_the_whole_range():
    possible_low, possible_high, sure_low, sure_high = c.ts_window()
    assert [round(x, 1) for x in (possible_low, possible_high)] == [1.0, 41.9]
    assert [round(x, 1) for x in (sure_low, sure_high)] == [5.2, 35.8]
    low, high = c.CELL_CHARGE_TEMP
    assert possible_low - low >= 0.9 and high - possible_high >= 3.0
    for t in range(int(c.TEMP_RANGE[0]), int(c.TEMP_RANGE[1]) + 1):
        possible, certain = c.ts_charge(float(t))
        assert not (certain and not possible)
        if t <= low or t >= high:
            assert not possible, t  # never outside the limits of the cell
        if 6 <= t <= 35:
            assert certain, t  # room temperature always charges
    cold, hot = c.ts_resume()
    assert [round(cold, 1), round(hot, 1)] == [4.8, 36.8]
    assert c.NTC_HEAD[0] < 3.0  # the head is thinner than the 3 mm cell it lies beside


def test_missing_or_shorted_thermistor_never_charges():
    state = c.ts_open()
    # the full bias into 220 kohm would pass every threshold, so the pin folds back
    assert state["v_full_bias"] > c.BQ_TS_TTDM[2]
    # at 1.28 V the pull-down takes far less than the full bias: TS lies above
    assert round(1e6 * state["load_at_cold"], 2) == 5.89 and state["above_cold"]
    assert state["load_at_cold"] < c.BQ_TS_BIAS[0] / 8
    # at 1.525 V it takes more than the pin sources there: TS lies below
    assert round(1e6 * state["load_at_foldback"], 3) == 6.846
    assert state["load_at_foldback"] > c.BQ_TS_FOLDBACK_I[2] and state["below_foldback"]
    assert state["bracket"] == (c.BQ_TS_COLD[2], c.BQ_TS_FOLDBACK_V[1]) == (1.28, 1.525)
    # inside the bracket charging waits, and the timers and termination stay on
    assert state["bracket"][1] == state["ceiling"] < c.BQ_TS_TTDM[0]
    assert c.ts_short()  # 0 V is below the enable threshold: the IC is off
    # With 237 kohm or 240 kohm at 1 % the comparison at 1.525 V goes the other
    # way. The data sheet then does not say where TS stops, and the ceiling it
    # allows lies above the lowest TTDM threshold. That is why R7 is 220 kohm.
    for r in (c.BQ_RTS_TI, 240e3):
        other = c.ts_open(r)
        assert other["above_cold"] and other["bracket"] is None, r
        assert other["ceiling"] > c.BQ_TS_TTDM[0], r
    assert round(c.ts_open(c.BQ_RTS_TI)["ceiling"], 2) == 1.56
    # TI's figure holds for a resistor of exactly 237 kohm
    assert c.BQ_TS_FOLDBACK_I[2] * c.BQ_RTS_TI < c.BQ_TS_TTDM[0]


def test_two_thermistors_would_charge_a_frozen_cell():
    """Why the board carries no thermistor of its own (see test_schematic.py)."""
    possible_low, possible_high, _a, _b = c.ts_window(sensors=2)
    assert possible_low < c.TEMP_RANGE[0] and possible_high < 26
    assert c.ts_charge(-10.0, sensors=2)[0] and not c.ts_charge(-10.0)[0]
    assert not N.refs("RT")


def test_thermistor_and_pull_down_choice():
    # a lower B value lets charging start below 0 degC with the same pull-down
    for name, b in c.NTC_OTHER.items():
        assert c.ts_window(b=b)[0] < c.CELL_CHARGE_TEMP[0], name
        assert c.ts_window(b=b)[1] > 44, name
    # the pull-down costs between 2.5 and 2.8 K of margin at the cold end
    no_pull = c.ts_window(r_pull=None)
    assert 2.5 < no_pull[0] - c.ts_window()[0] < 2.8
    # with the pull-down missing (one fault) the window still fits the cell
    assert no_pull[0] > c.CELL_CHARGE_TEMP[0] and no_pull[1] < c.CELL_CHARGE_TEMP[1]
    # 220 kohm against 240 kohm moves the cold end by a quarter of a kelvin
    assert 0.2 <= c.ts_window(r_pull=240e3)[0] - c.ts_window()[0] <= 0.3


# --- USB hot plug --------------------------------------------------------------


def test_charger_capacitors_keep_one_microfarad():
    """C1 and C2 at their bias, with tolerance, temperature and ageing against them."""
    need, most = c.BQ_CAP_RANGE
    floors = {}
    for ref, name, volts in (
        ("C1", c.C_VBUS_IN, c.USB_C_VBUS_MAX),
        ("C2", c.C_OUT, c.BQ_VREG[2]),
    ):
        assert N.comps[ref]["MPN"] == name == "CL21A225KBQNNNE"
        assert N.comps[ref]["footprint"] == "Capacitor_SMD:C_0805_2012Metric"
        floors[ref] = c.mlcc_effective(name, volts, c.mlcc_floor(name))
        # the limit of the temperature class in place of the typical curve
        by_class = (1 - c.MLCC_TOL) * c.MLCC_CLASS_TEMP * c.MLCC_AGING
        assert c.mlcc_effective(name, volts, by_class) > 1.3 * need, ref
        assert c.MLCC[name][0] * (1 + c.MLCC_TOL) < most / 4, ref
    assert {k: round(1e6 * v, 2) for k, v in floors.items()} == {"C1": 1.51, "C2": 1.61}
    assert min(floors.values()) > 1.5 * need
    assert round(c.mlcc_floor(c.C_OUT), 3) == 0.769
    # the 1 uF 0603 part of the earlier revision kept about half of what TI expects
    old = "CL10A105KB8NNNC"
    assert round(1e6 * c.mlcc_effective(old, 5.5, c.mlcc_floor(old)), 2) == 0.49
    assert round(1e6 * c.mlcc_effective(old, 4.23, c.mlcc_floor(old)), 2) == 0.58
    assert c.mlcc_effective(old, 4.23) < need  # even without tolerance: 0.73 uF
    # the X7R 25 V candidate passes as well, with less left at the bias
    x7r = "CL21B225KAFVPNE"
    assert round(1e6 * c.mlcc_effective(x7r, 5.5, c.mlcc_floor(x7r)), 2) == 1.43
    assert round(1e6 * c.mlcc_effective(x7r, 4.23, c.mlcc_floor(x7r)), 2) == 1.55
    heights = c.MLCC_HEIGHT_BY_PART
    assert heights[c.C_OUT] == c.MLCC_HEIGHT["0805"] == 1.40 >= heights[x7r]


def test_usb_hot_plug_with_the_typical_capacitor_curves():
    c_in, c_pin = c.mlcc(c.C_VBUS_IN), c.mlcc(c.C_VBUS_NRF)
    connector, pin = c.hot_plug_worst(c_in, c_pin)
    assert pin < c.NRF_VBUS_OP[2] + 0.01
    # the connector node rings higher than a fixed capacitance would predict
    assert 8.5 < connector < 9.5 < c.BQ_ABS["IN"]
    # the capacitance left at the bias is what matters once the node is charged
    assert round(1e6 * c.mlcc_effective(c.C_VBUS_NRF, 5.5), 2) == 3.01
    assert round(1e6 * c.mlcc_effective(c.C_VBUS_IN, 5.5), 2) == 1.96
    assert round(1e6 * c.mlcc_effective("CL10A106KP8NNNC", 5.5), 2) == 2.54


def test_usb_hot_plug_at_the_capacitor_corners():
    """R3 at its lowest, C1 at its largest, C3 held at its floor for the whole transient."""
    assert round(c.r_vbus()[0], 3) == 3.806
    floor = c.mlcc_floor(c.C_VBUS_NRF)
    c_pin = c.mlcc(c.C_VBUS_NRF, floor, constant=c.USB_C_VBUS_MAX)
    assert round(floor, 3) == 0.77 and round(1e6 * c_pin(0), 2) == 2.32
    connector, pin = c.hot_plug_corner()
    assert (round(connector, 2), round(pin, 2)) == (9.33, 5.52)
    # at least 0.2 V under the absolute maximum of the module's VBUS pin
    assert pin <= c.NRF_VBUS_ABS - 0.2 - 0.08
    assert connector < c.BQ_ABS["IN"] / 3
    # CHG hangs on the protected node through the LED, so it cannot rise above it
    assert N.net("R4", 1) == N.net("C3", 1) == "VBUS_NRF"
    assert pin < c.BQ_ABS["CHG"] - 1.0
    # the LED branch as a load only lowers the peak
    r = c.r_vbus()[0]
    c_in = c.mlcc(c.C_VBUS_IN, 1 + c.MLCC_TOL, constant=0.0)
    held, alone = c.hot_plug_worst(c_in, c_pin, r=r)
    assert (
        c.hot_plug_worst(c_in, c_pin, r=r, led=True)[1] <= alone == pytest.approx(pin)
    )
    # the two peaks belong to different corners: the pin is highest with C1 held
    # at its largest value, the connector node with C1 following its bias curve
    assert round(held, 2) == 8.86
    derated = c.hot_plug_worst(c.mlcc(c.C_VBUS_IN, 1 + c.MLCC_TOL), c_pin, r=r)
    assert round(derated[0], 2) == 9.33 and derated[0] == pytest.approx(connector)
    assert round(derated[1], 2) == 5.51
    # C1 and C3 keep no part of the charger's input path in series: U2 takes VBUS directly
    assert N.net("U2", 6) == N.net("C1", 1) == N.net("R3", 1) == "VBUS"


@pytest.mark.parametrize(
    ("ohms", "passes", "peak"),
    [(2.2, False, 6.07), (3.3, True, 5.55), (3.9, True, 5.52), (4.7, True, 5.50)],
)
def test_resistor_in_front_of_the_module(ohms, passes, peak):
    """Why R3 went from 2.2 to 3.9 ohm when C1 grew, and why not higher."""
    _connector, pin = c.hot_plug_corner(ohms)
    assert round(pin, 2) == peak
    assert (pin <= c.NRF_VBUS_ABS - 0.2) == passes
    if ohms == 2.2:
        assert pin > c.NRF_VBUS_ABS  # past the rating itself with the 2.2 uF C1
    # what is left for the cable and the source out of the 6 ohm Nordic allows
    left = c.NRF_VBUS_SOURCE_R_MAX - ohms * (1 + c.R_VBUS_TOL)
    assert (left >= 2.0) == (ohms <= 3.9)


def test_ring_energy_and_the_resistor_in_front_of_the_module():
    """C1 at the supply voltage holds far less than the rated surge of U6.

    A comparison of scale. It is not the most C1 stores while the plug rings.
    """
    amps, volts, seconds = c.ESD_SURGE
    rated = 0.5 * amps * volts * seconds
    assert round(1e6 * c.ring_energy(), 1) == 36.6 and c.ring_energy() < rated / 20
    assert c.ring_energy() == 0.5 * 2.2e-6 * (1 + c.MLCC_TOL) * c.USB_C_VBUS_MAX**2
    assert c.BQ_OVP_BLANK > 20e-6  # a ring of a few microseconds does not trip OVP
    assert round(c.NRF_VBUS_SOURCE_R_MAX - c.r_vbus()[2], 2) == 2.01
    # the module still sees its minimum at the lowest voltage of a low-power port
    assert round(c.vbus_at_module(), 3) == 4.379 > c.NRF_VBUS_OP[0] + 0.025
    # one plug: 23 W for some microseconds and a quarter of a millijoule at most
    power, energy = c.r_vbus_pulse(9.33)
    assert round(power, 1) == 22.9 and round(1e3 * energy, 3) == 0.225


# --- reverse-connected cell ----------------------------------------------------


def test_reversed_cell_steady_state_with_and_without_usb():
    for v_cell in (c.PCM_UVP[0], *c.CELL_V):
        assert c.reverse_detected(v_cell), v_cell
    bound = {
        (t, usb): round(1e6 * c.reverse_steady_current(usb=usb, celsius=t), 2)
        for t in (25, 55)
        for usb in (True, False)
    }
    # design figures: about 10 uA at 25 degC and about 14 uA at 55 degC
    assert bound == {
        (25, True): 9.97,
        (25, False): 5.65,
        (55, True): 13.98,
        (55, False): 9.65,
    }
    # the 55 degC column takes R14 over 30 K, not the usual 25 K
    assert c.drift_at(25) == c.R_TC and c.drift_at(55) == pytest.approx(30 * 100e-6)
    assert c.spread(c.R_DETECT, c.drift_at(55))[0] == pytest.approx(0.987e6)
    # the measured pass values leave 5 uA or more above the design figures
    assert c.REVERSE_PASS == {25: 15e-6, 55: 20e-6}
    for t in (25, 55):
        worst = max(bound[(t, True)], bound[(t, False)])
        assert worst <= 1e6 * c.REVERSE_PASS[t] - 5, t
    # what the test is there to find, the earlier circuit with USB, is far above them
    assert c.gate_on_ground()[1] > 100 * c.REVERSE_PASS[55]
    # R14 sets most of it: 8.59 uA of the 9.97 uA
    assert (
        round(1e6 * (c.BQ_VREG[2] + c.CELL_V[1]) / c.spread(c.R_DETECT)[0], 2) == 8.59
    )
    # the board is one assumed path of 100 Mohm. A second one from ground to
    # REV_DET, beside the guard, adds 0.04 uA: no margin is claimed at 10 uA
    two_paths = c.reverse_steady_current(ground_path=c.BOARD_INSULATION)
    assert round(1e6 * two_paths, 2) == 10.01
    # the nets the calculation assumes: gate, source, drain of each FET
    local = {
        q: [N.net(q, pin).split("/")[-1] for pin in (1, 2, 3)]
        for q in ("Q1", "Q2", "Q3")
    }
    assert local == {
        "Q1": ["BAT_G", "BAT_S", "BAT_F"],
        "Q2": ["REV_DET", "BAT_S", "BAT_G"],
        "Q3": ["GND", "BAT_F", "REV_DET"],
    }
    assert {N.net("R14", 1), N.net("R14", 2)} == {"/power/BAT_S", "/power/REV_DET"}
    assert {N.net("R13", 1), N.net("R13", 2)} == {"/power/BAT_G", "GND"}


def test_reversed_cell_ratings_in_the_steady_state():
    stress = c.reverse_stress()
    assert round(stress["pass_vds"], 2) == 8.48
    assert stress["pass_vds"] < c.PFET_VDS_ABS / 3
    assert stress["helper_vgs"] < c.PFET_VGS_ABS - 3
    assert stress["detector_vgs"] < c.NFET_VGS_ABS / 2
    assert c.BQ_VREG[2] < c.NFET_VGS_ABS / 2  # gate of Q3 in normal use
    # the detector and the helper have more drive than they need at the lowest cell voltage
    assert c.NFET_VTH[2] < c.PCM_UVP[0] - 0.8
    assert c.PFET_VTH[2] < c.PCM_UVP[0] - 0.8
    # no USB: VBAT stays inside the -0.3 V rating of the parts on it
    assert round(c.reverse_rail_dip(), 3) == -0.097
    assert round(c.reverse_rail_dip(celsius=25), 3) == -0.056
    assert c.reverse_rail_dip() > c.BQ_ABS_MIN + 0.2
    # 100 kohm in place of R13 would have reached the rating at 25 degC
    assert c.reverse_rail_dip(celsius=25) * 100e3 / c.R_GATE < c.BQ_ABS_MIN - 0.2
    # leakage of the helper lifts the gate of the pass FET by 50 mV at most
    assert c.PFET_IDSS[55] * c.R_GATE <= 0.05
    assert c.BQ_VLOWV[0] - c.PFET_IDSS[55] * c.R_GATE - 0.5 > c.PFET_VTH[2]
    # with USB the charger feeds R13 through Q2: under half a milliampere, not cell current
    assert c.BQ_VREG[2] / c.spread(c.R_GATE)[0] < 0.5e-3


def test_detector_pull_up_keeps_the_helper_off_in_normal_use():
    """R14: leakage from REV_DET to ground must not turn Q2 on."""
    drop = c.detect_leak_drop()
    assert round(drop, 3) == 0.245 and drop <= c.PFET_VTH[0] / 2
    # 2.2 Mohm, the earlier value, lets the same leakage reach the lowest threshold
    assert round(c.detect_leak_drop(2.2e6), 2) == 0.54 > c.PFET_VTH[0]
    assert N.comps["R14"]["value"] == "1M" and N.comps["R14"]["MPN"] == "0402WGF1004TCE"
    assert c.BOARD_INSULATION == 100e6
    # 100 Mohm is the condition to keep. Q2 would start to conduct near 13 Mohm
    assert round(c.detect_leak_limit() / 1e6, 1) == 12.7
    assert c.BOARD_INSULATION > 7 * c.detect_leak_limit()
    # a 10 Mohm meter from REV_DET to ground would do what the leakage must not
    meter = c.BQ_VREG[1] * c.R_DETECT / (c.R_DETECT + 10e6)
    assert round(meter, 2) == 0.38 and drop + meter > c.PFET_VTH[0]


def test_normal_and_tripped_packs_are_never_cut_off():
    """Q3 conducts only with its source below ground, whatever the rest of the board does."""
    # a pack the right way round, its protection open or not, never pulls BAT+ below ground
    assert c.NFET_VTH[0] >= 0.65
    assert c.detect_leak_drop() < c.PFET_VTH[0]  # so Q2 stays off
    # Q1 then has VBAT as its drive: it conducts from the threshold on, in pre-charge
    assert c.PFET_VTH[2] < c.BQ_VLOWV[0] - 1.0
    # without USB the body diode of Q1 lifts BAT_S past that threshold
    assert c.PCM_UVP[0] - 0.8 > c.PFET_VTH[2]
    assert N.net("Q1", 3) == N.net("F1", 2) and N.net("Q1", 2) == N.net("JP4", 1)


def test_polarity_reading_before_jp4_is_closed():
    for v_cell in (3.0, 3.7, 4.25):
        assert c.polarity_check(v_cell, backwards=False) == (v_cell, v_cell)
        pad, jumper = c.polarity_check(v_cell, backwards=True)
        assert pad == -v_cell and -0.06 < jumper < 0
        hot = c.polarity_check(v_cell, backwards=True, celsius=55)[1]
        assert -0.1 < hot < jumper
    assert round(c.polarity_check(3.7, True)[1], 3) == -0.050
    # the pass value of the procedure, 3.0 V or more on both points, cannot be met backwards
    assert c.polarity_check(c.CELL_V[1], True, 55)[1] < 3.0 - 3.0


def test_why_the_other_cut_off_circuits_were_not_used():
    # gate on ground: with USB the charger lifts VBAT to the threshold of Q1 and
    # then drives its current through the reversed cell
    v_on, current = c.gate_on_ground()
    assert v_on < c.BQ_VLOWV[0] and current >= 0.010
    # ADI AN-171 figure 7 has an off state that holds with a pack whose
    # protection has opened: the helper keeps more drive than its threshold
    for pull in c.PCM_PULL:
        assert c.an171_latch(r_pull=pull) > c.PFET_VTH[2], pull
    assert round(c.an171_latch(), 2) == 3.86
    # this board has no such state: see test_normal_and_tripped_packs_are_never_cut_off


def test_hot_attach_is_outside_what_the_circuit_covers():
    """Only the share of C2 is computed. The rest is in the reviewers' transient models."""
    assert round(1e6 * c.hot_attach_c2_charge(), 1) == 20.5
    # 9.3 uC with the 1 uF part the first transient calculations assumed
    assert round(1e6 * 1e-6 * 1.1 * (c.BQ_VREG[2] + c.CELL_V[1]), 1) == 9.3
    # the recalculation quoted in the design document takes C2, C4 and C5 in parallel
    assert [N.comps[r]["value"] for r in ("C2", "C4", "C5")] == [
        "2.2u 50V",
        "100n",
        "1u 50V",
    ]
    assert N.net("C2", 1) == N.net("C4", 1) == N.net("JP3", 1) == "VBAT"
    assert N.net("C5", 1) == N.net("JP3", 2)
    assert sum(c.C_VBAT_NOMINAL) == pytest.approx(3.3e-6)


# --- enable input and switch-off -------------------------------------------------


@pytest.mark.parametrize("vbat", [2.5, 2.7, 3.0, 3.7, 4.23])
def test_enable_thresholds(vbat):
    high, low = c.enable_levels(vbat)
    assert high > c.sip_vih(vbat) and low < c.sip_vil(vbat)
    assert vbat / (c.R_HALL * 0.99) < 1e-3  # both throws bridged while sliding
    assert c.SIP_VIN[0] <= vbat <= c.SIP_VIN[1]


def test_enable_does_not_float_while_the_switch_travels():
    worst = c.enable_floating()
    assert round(worst, 3) == 0.334
    assert worst < c.sip_vil(c.CELL_V[0]) == 0.4  # at the limit Vishay gives for 5.5 V
    # 2.2 Mohm held only against the 3.3 V row of the data sheet
    assert c.enable_floating(2.2e6, c.SIP_EN_LEAK[3.3]) < 0.4 < c.enable_floating(2.2e6)
    assert c.enable_floating(470e3) > 0.4
    # the price: current through the pull-down while the board is on
    assert round(1e6 * c.enable_current(3.7), 1) == 10.9
    assert round(1e6 * c.enable_current(3.7, 2.2e6), 1) == 1.7


def test_switch_off_and_reset_conditions():
    low, high = c.rail_capacitance()
    assert [round(1e6 * x, 1) for x in (low, high)] == [4.7, 13.2]
    module = 10e-6  # allowance for the capacitors inside the module
    left = c.ZMK_CENTRAL * 1e-6
    right = c.ZMK_PERIPHERAL * 1e-6
    # from the load switch opening until the SoC is held in reset
    assert round(c.brownout_time(left, high + module), 2) == 0.08
    assert round(c.brownout_time(right, high + module), 2) == 1.53
    assert round(c.brownout_time(5e-6, high + module), 1) == 8.3
    # the Hall sensor adds its sampling period before EN falls
    assert c.HALL_PERIOD[2] + c.SIP_TURN_OFF < 0.1
    # Reset is certain below 1.57 V and operation above 1.70 V. In between
    # Nordic guarantees neither, and VDD passes through that span on every close.
    assert (c.NRF_VBOR_ON[0], c.NRF_VDD_OP[0]) == (1.57, 1.7)
    assert c.NRF_VBOR_ON[2] < c.NRF_VDD_OP[0]
    assert round(c.undefined_supply_time(5e-6, high + module), 2) == 0.6
    assert round(c.undefined_supply_time(right, high + module), 2) == 0.11
    assert round(1e3 * c.undefined_supply_time(left, high + module), 1) == 5.8
    # the firmware can be warned above the span: the lowest setting of the
    # power-fail comparator that clears 1.70 V with its 5 % tolerance is 1.8 V
    assert 1.7 * (1 - c.NRF_POF_TOL) < c.NRF_VDD_OP[0] < 1.8 * (1 - c.NRF_POF_TOL)
    assert c.NRF_POF_STEPS == (1.7, 2.8)
    assert c.NRF_VDD_POR < c.LDO_VOUT[0]
    # restart: the rail is back long before the 60 ms the SoC allows
    rise = c.SIP_RISE[1] + (high + module) * c.LDO_VOUT[2] / c.LDO_ISHORT_TYP
    assert rise < c.NRF_VDD_RISE_MAX / 50


# --- analogue input and SWD ------------------------------------------------------


def test_battery_divider_stays_under_300_mv():
    low, typ, high = c.divider(c.BQ_VREG[2])
    assert [round(x, 3) for x in (low, typ, high)] == [0.264, 0.27, 0.276]
    # never above VDD + 0.3 V, whatever VDD is: during start-up, switch-off, closed
    assert high < c.NRF_IO_OVER_VDD - 0.02
    assert c.parallel(c.R_TOP, c.R_BOTTOM) <= c.NRF_SAADC_SOURCE_R[40] / 5
    assert round(1e3 * c.adc_step(), 1) == 13.8  # battery volts per count
    assert round(1e6 * 3.7 / (c.R_TOP + c.R_BOTTOM), 2) == 1.57
    # the 1 Mohm / 2.2 Mohm divider put 2.9 V on the pin before VDD was up
    old = c.divider(c.BQ_VREG[2], 1e6, 2.2e6)[2]
    assert round(old, 2) == 2.93 and old > c.NRF_IO_OVER_VDD
    assert c.LDO_VIN[0] * 2.2 / 3.2 > c.NRF_IO_OVER_VDD  # LDO still off at 1.8 V in


def test_swd_with_a_fixed_3v3_probe():
    excess, v_cell_estimate, fault = c.swd_levels()
    assert round(excess, 3) == 0.231 and excess < c.NRF_IO_OVER_VDD
    assert round(v_cell_estimate, 2) == 3.6  # an estimate: the procedure asks for 3.7 V
    # On an unpowered board R17 and R18 only limit the current. The pin is still
    # above VDD + 0.3 V, so the procedure forbids connecting the probe then.
    assert round(1e3 * fault, 1) == 3.5 and c.NRF_IO_OVER_VDD < 3.3
    assert N.net("J3", 3) == "VDD"  # measured, never fed: see the hand-over
    # RESET has no series resistor: the pad goes straight to the module and SW25
    reset = N.net("J3", 5)
    assert {ref for ref, _ in N.on(reset)} == {"J3", "U1", "SW25"}


# --- ratings, regulator, fuse, crystal -------------------------------------------


def test_absolute_maximum_ratings():
    vbat, vbus = c.BQ_VREG[2], c.NRF_VBUS_OP[2]
    assert vbus < c.NRF_VBUS_ABS and vbus < c.ESD_VBR_MIN and vbus < c.BQ_OVP[0]
    assert vbus < c.BQ_ABS["CHG"]  # LED off, CHG floats up to the protected node
    assert vbat < min(
        c.BQ_ABS["OUT"], c.SIP_ABS, c.HALL_VCC_ABS, c.LDO_VIN[1], c.PFET_VGS_ABS
    )
    assert c.LDO_VOUT[2] < c.NRF_VDD_OP[2] < c.NRF_VDD_ABS
    led = c.led_current(vbus)
    assert round(1000 * led, 1) == 3.9 and led < c.BQ_CHG_SINK_MAX
    assert c.BQ_TS_FOLDBACK_V[1] < c.BQ_ABS["TS"]


def test_regulator_drop_out_is_an_estimate():
    peak = c.NRF_TX_0DBM_DCDC + c.NRF_CPU_DCDC
    estimate = c.ldo_dropout(peak) + peak * c.SIP_RON[4.2]
    assert round(estimate, 3) == 0.116  # an estimate, not a Torex figure
    # Torex gives 350 mV at 30 mA for 25 degC and nothing for the output while
    # the input is below that. VDD at a low cell is measured in bring-up.
    assert c.LDO_DROPOUT_30MA == (0.075, 0.350)
    assert c.LDO_OUT_OVER_IN == 0.3


def test_fuse_survives_inrush_and_opens_on_a_short():
    switch_on = c.inrush_i2t(2e-6, c.BQ_VREG[2], c.SIP_RON[4.2])
    # closing JP4 on a correct cell charges C2, C4 and C5: 2.42 + 0.11 + 1.1 uF
    connect = c.inrush_i2t(3.7e-6, c.BQ_VREG[2], c.FUSE_COLD_R + c.PFET_RON[2.5])
    assert max(switch_on, connect) < c.FUSE_I2T / 50
    assert c.charge_current()[2] < 0.2 * c.FUSE_RATING
    assert c.FUSE_OPEN[3.0] == 0.2 and 3.0 * c.FUSE_RATING == 2.25


def test_crystal_load_and_clock_accuracy_setting():
    loads = [c.crystal_load(pcb) for pcb in (0.5e-12, 1.5e-12, 2.5e-12)]
    assert [round(1e12 * x, 2) for x in loads] == [8.25, 8.75, 9.25]
    low, high = c.crystal_error_ppm()
    assert [round(low, 1), round(high, 1)] == [-95.9, 42.9]
    # 100 ppm would leave 4 %: the firmware declares 150 ppm
    assert 100 - 5 < max(abs(low), high) < 100 < c.K32_PPM == 150
    for side in ("left", "right"):
        text = (BOARD / f"nano_{side}_nrf52840_zmk_defconfig").read_text()
        assert f"CONFIG_CLOCK_CONTROL_NRF_K32SRC_{c.K32_PPM}PPM=y" in text
        assert "K32SRC_100PPM" not in text
    assert c.XTAL["cl"] <= c.NRF_LFXO["cl_max"] and c.XTAL["c0"] <= c.NRF_LFXO["c0_max"]
    assert (
        c.XTAL["esr"] <= c.NRF_LFXO["esr_max"]
        and c.XTAL["dl_max"] >= c.NRF_LFXO["pd_max"]
    )


# --- power budget ----------------------------------------------------------------


def test_power_budget_and_options():
    clock = c.sleep_clock_ua(c.K32_PPM)
    assert round(clock, 2) == 3.26
    assert round(clock - c.sleep_clock_ua(100), 2) == 1.25  # cost of 150 over 100 ppm
    board = c.board_on_ua()
    assert round(board, 1) == 19.2
    assert round(board - c.board_on_ua(r_en=2.2e6, top=1e6, bottom=2.2e6), 1) == 9.6
    central = c.ZMK_CENTRAL + board + clock
    peripheral = c.ZMK_PERIPHERAL + board + clock
    assert (round(central), round(peripheral), round(c.OFF_UA, 1)) == (543, 50, 5.6)
    days = {
        m: (round(c.interval_days(m, central)), round(c.interval_days(m, peripheral)))
        for m in (210, 240, 550)
    }
    assert days == {210: (85, 289), 240: (95, 306), 550: (176, 395)}
    # internal RC instead of the crystal
    extra = c.lfrc_penalty_ua()
    assert round(extra, 1) == 12.5
    assert round(c.lfrc_penalty_ua() - clock, 1) == 9.2
    assert round(c.interval_days(210, peripheral - clock + extra)) == 277
    # the cell on VDDH with REG0 as a DC/DC converter
    ratio = c.supply_options()["reg0_dcdc"]
    assert round(ratio, 3) == 0.929
    assert c.supply_average_ua("ldo", central=True) == pytest.approx(central)
    alt = c.supply_average_ua("reg0_dcdc", central=True)
    assert round(alt) == 504 and round(c.interval_days(210, alt)) == 90
    assert round(c.supply_average_ua("reg0_ldo", central=True)) == 541
    # at a nearly empty cell the converter has no advantage left
    assert c.supply_options(vbat=3.4)["reg0_dcdc"] > 1.0


def test_closed_board_current_estimate_and_ceiling():
    typical, ceiling = c.closed_board_ua()
    assert round(typical, 2) == 2.6 and round(ceiling, 1) == 7.8
    # the LED and the divider are not on the cell while closed
    assert N.net("R4", 1) != "VBAT" and N.net("R10", 1) != "VBAT"
