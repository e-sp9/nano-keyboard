# SPDX-License-Identifier: MIT
"""Worst-case margins of the circuit. The numbers come from pcb/circuit.py.

Several tests also evaluate the circuit as it was before the review
(240 kohm on TS, 6.2 kohm on ISET, the gate of the pass FET on ground, the
1 Mohm / 2.2 Mohm divider) and assert that the same check fails there.
"""

import itertools
import re

import circuit as c
import pytest
from netlist import ROOT, load

N = load()
MS = 1e-3
BOARD = ROOT / "firmware" / "boards" / "e-sp9" / "nano"
# every extreme of the three FET thresholds, plus the typical set
CORNERS = [
    *itertools.product(
        (c.PFET_VTH[0], c.PFET_VTH[2]),
        (c.PFET_VTH[0], c.PFET_VTH[2]),
        (c.NFET_VTH[0], c.NFET_VTH[2]),
    ),
    (c.PFET_VTH[1], c.PFET_VTH[1], c.NFET_VTH[1]),
]


def test_board_values_match_the_schematic():
    refs = ("R3", "R4", "R5", "R7", "R8", "R9", "R10", "R11", "R13", "R14")
    values = {r: N.comps[r]["value"] for r in (*refs, "R15", "R17")}
    assert values == {
        "R3": "2.2",
        "R4": "1k",
        "R5": "7.5k",
        "R7": "220k",
        "R8": "10k",
        "R9": "330k",
        "R10": "2.2M",
        "R11": "150k",
        "R13": "10k",
        "R14": "2.2M",
        "R15": "0",
        "R17": "1k",
    }
    assert (c.R_VBUS, c.R_LED, c.R_ISET, c.R_TS) == (2.2, 1e3, 7.5e3, 220e3)
    assert (c.R_HALL, c.R_EN, c.R_TOP, c.R_BOTTOM) == (10e3, 330e3, 2.2e6, 150e3)
    assert (c.R_GATE, c.R_DETECT, c.R_USB_SERIES, c.R_SWD) == (10e3, 2.2e6, 0.0, 1e3)
    for ref, name in (("C1", c.C_VBUS_IN), ("C2", c.C_OUT), ("C3", c.C_VBUS_NRF)):
        assert N.comps[ref]["MPN"] == name, ref
    assert N.comps["C3"]["value"] == "4.7u 25V" and c.MLCC[c.C_VBUS_NRF][0] == 4.7e-6
    assert N.comps["C1"]["value"] == "1u 50V" and c.MLCC[c.C_VBUS_IN][0] == 1e-6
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
    # the firmware of the left half declares bMaxPower in units of 2 mA
    text = (BOARD / "nano_left_nrf52840_zmk_defconfig").read_text()
    declared = 2e-3 * int(
        re.search(r"^CONFIG_USB_MAX_POWER=(\d+)$", text, re.MULTILINE)[1]
    )
    assert total <= declared <= c.USB_UNIT_LOAD
    assert (
        "CONFIG_USB_MAX_POWER"
        not in (BOARD / "nano_right_nrf52840_zmk_defconfig").read_text()
    )  # the right half does not enumerate
    # suspend is not supported: the charger alone takes more than the limit
    assert c.charge_current()[0] > max(c.USB_SUSPEND)


def test_usb_bypass_capacitance_and_inrush():
    nominal, charge = c.usb_bypass()
    assert round(1e6 * nominal, 2) == 6.27 and nominal < c.USB_BYPASS_C_MAX
    assert round(1e6 * charge, 1) == 28.7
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
    assert state["v_full_bias"] > c.BQ_TS_FOLDBACK_V[1]  # the bias does fold back
    assert state["pending"] and state["out_of_ttdm"]
    assert c.BQ_TS_COLD[2] < state["v_min"]  # charging waits
    assert round(state["v_max"], 3) == 1.525 and state["v_max"] < c.BQ_TS_TTDM[0]
    assert round(c.BQ_TS_FOLDBACK_I[2] * c.spread(c.R_TS)[2], 3) == 1.448
    assert c.ts_short()  # 0 V is below the enable threshold: the IC is off
    # 240 kohm and even TI's 237 kohm leave no margin once 1 % parts are counted
    for r in (240e3, c.BQ_RTS_TI):
        assert not c.ts_open(r)["out_of_ttdm"], r
    assert c.BQ_TS_FOLDBACK_I[2] * c.BQ_RTS_TI < c.BQ_TS_TTDM[0]  # exact value only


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


def test_usb_hot_plug_with_the_typical_capacitor_curves():
    c_in, c_pin = c.mlcc(c.C_VBUS_IN), c.mlcc(c.C_VBUS_NRF)
    connector, pin = c.hot_plug_worst(c_in, c_pin)
    assert pin < c.NRF_VBUS_OP[2] + 0.01
    # the connector node rings higher than a fixed capacitance would predict
    assert 8.5 < connector < 9.5 < c.BQ_ABS["IN"]
    # the capacitance left at the bias is what matters once the node is charged
    assert round(1e6 * c.mlcc_effective(c.C_VBUS_NRF, 5.5), 2) == 3.01
    assert round(1e6 * c.mlcc_effective(c.C_VBUS_IN, 5.5), 2) == 0.61
    assert round(1e6 * c.mlcc_effective("CL10A106KP8NNNC", 5.5), 2) == 2.54


def test_usb_hot_plug_at_the_lowest_effective_capacitance():
    """C3 held at its floor for the whole transient, C1 at its largest value."""
    floor = c.mlcc_floor(c.C_VBUS_NRF)
    assert round(floor, 3) == 0.77
    c_in = c.mlcc(c.C_VBUS_IN, 1 + c.MLCC_TOL, constant=0.0)
    c_pin = c.mlcc(c.C_VBUS_NRF, floor, constant=c.USB_C_VBUS_MAX)
    assert round(1e6 * c_pin(0), 2) == 2.32
    connector, pin = c.hot_plug_worst(c_in, c_pin)
    assert pin < c.NRF_VBUS_OP[2] + 0.01 < c.NRF_VBUS_ABS
    assert connector < c.BQ_ABS["IN"]
    # CHG hangs on the protected node through the LED, so it cannot rise above it
    assert N.net("R4", 1) == N.net("C3", 1) == "VBUS_NRF"
    assert pin < c.BQ_ABS["CHG"] - 1.0
    # the LED branch as a load only lowers the peak
    assert c.hot_plug_worst(c_in, c_pin, led=True)[1] <= pin
    # the same floor with the voltage-dependent curve
    curve = c.mlcc(c.C_VBUS_NRF, floor)
    assert c.hot_plug_worst(c.mlcc(c.C_VBUS_IN, 1 + c.MLCC_TOL), curve)[1] < 5.51
    # the 10 uF 0603 part of the earlier circuit overshoots under the same test
    old = "CL10A106KP8NNNC"
    old_pin = c.mlcc(old, c.mlcc_floor(old), constant=c.USB_C_VBUS_MAX)
    assert round(1e6 * old_pin(0), 2) == 1.9
    assert c.hot_plug_worst(c_in, old_pin)[1] > c.NRF_VBUS_OP[2] + 0.04


def test_ring_energy_against_the_esd_array():
    """U6 clamps the connector node. The energy is far below its rated surge."""
    amps, volts, seconds = c.ESD_SURGE
    rated = 0.5 * amps * volts * seconds
    assert round(1e6 * c.ring_energy(), 1) == 16.6 and c.ring_energy() < rated / 20
    assert c.BQ_OVP_BLANK > 20e-6  # a ring of a few microseconds does not trip OVP
    assert c.R_VBUS + 0.5 < c.NRF_VBUS_SOURCE_R_MAX
    drop = (c.NRF_USB_VBUS["active"] + c.led_current(c.USB_C_VBUS_MAX)) * c.R_VBUS
    assert drop < 0.015


# --- reverse-connected cell ----------------------------------------------------


@pytest.mark.parametrize("vth", CORNERS)
def test_reversed_cell_is_cut_off_with_and_without_usb(vth):
    for v_cell in c.CELL_V:
        events = [
            (0, False, "reversed", v_cell, 0),
            (20 * MS, True, "reversed", v_cell, 0),
        ]
        no_usb, usb = c.reverse_path("negative_detect", events, vth)
        # without USB only leakage flows, out of the board into the BAT+ pad
        assert 0 <= no_usb["i_pack"] <= c.reverse_blocked_current(v_cell, usb=False)
        assert no_usb["v"] > -0.5  # held by the substrate diodes at a few microamperes
        # with USB the charger output recovers and the cell still sees leakage only
        assert 0 <= usb["i_pack"] <= c.reverse_blocked_current(v_cell, usb=True)
        assert usb["v"] > c.BQ_VREG[0] and usb["g"] > usb["v"] - 0.05
        assert usb["x"] < -v_cell + 0.1
    # the bound itself: about 5 uA at 25 degC
    assert round(1e6 * c.reverse_blocked_current(), 1) == 4.9


@pytest.mark.parametrize("vth", CORNERS)
def test_reversed_cell_attached_while_usb_is_present(vth):
    events = [(0, True, "none", 0, 0), (20 * MS, True, "reversed", 3.7, 0)]
    before, after = c.reverse_path("negative_detect", events, vth)
    assert before["v"] > c.BQ_VREG[0] and abs(before["b"] - before["v"]) < 0.01
    assert 0 <= after["i_pack"] <= c.reverse_blocked_current(3.7)
    assert after["v"] > c.BQ_VREG[0]


@pytest.mark.parametrize("vth", CORNERS)
def test_correct_and_over_discharged_packs_still_charge(vth):
    full = c.charge_current()[2]
    cases = {
        "cell first": [(0, False, "normal", 3.0, 0), (20 * MS, True, "normal", 3.0, 0)],
        "usb first": [(0, True, "none", 0, 0), (20 * MS, True, "normal", 3.0, 0)],
    }
    for pull in (c.PCM_PULL[0], c.PCM_PULL[2]):
        cases[f"tripped {pull:.0f}"] = [
            (0, False, "tripped", c.PCM_UVP[0], pull),
            (20 * MS, True, "tripped", c.PCM_UVP[0], pull),
        ]
    for name, events in cases.items():
        end = c.reverse_path("negative_detect", events, vth)[-1]
        assert end["i_pack"] > 0.99 * full, name
        assert end["g"] < 0.01 and abs(end["x"] - end["v"]) < 0.01, name


def test_why_the_other_cut_off_circuits_were_not_used():
    reversed_cell = [
        (0, False, "reversed", 3.7, 0),
        (20 * MS, True, "reversed", 3.7, 0),
    ]
    # gate on ground: USB turns the FET on and the charger discharges the cell
    no_usb, usb = c.reverse_path("gate_grounded", reversed_cell)
    assert abs(no_usb["i_pack"]) < 1e-6
    assert usb["i_pack"] > c.BQ_SHORT_SOURCE[0] and usb["v"] < c.BQ_VLOWV[0]
    # ADI AN-171 figure 7 cuts a reversed cell off ...
    assert c.reverse_path("an171_pmos", reversed_cell)[-1]["i_pack"] < 20e-6
    # ... but can latch off on a pack whose protection has opened
    tripped = [
        (0, False, "tripped", c.PCM_UVP[0], c.PCM_PULL[0]),
        (20 * MS, True, "tripped", c.PCM_UVP[0], c.PCM_PULL[0]),
    ]
    stuck = c.reverse_path("an171_pmos", tripped, (c.PFET_VTH[2], c.PFET_VTH[0], 1.05))
    assert stuck[-1]["i_pack"] < 20e-6 and stuck[-1]["v"] > c.BQ_VREG[0]
    fine = c.reverse_path("an171_pmos", tripped, (c.PFET_VTH[0], c.PFET_VTH[2], 1.05))
    assert fine[-1]["i_pack"] > 0.05


def test_reverse_cut_off_ratings_and_fuse():
    stress = c.reverse_stress()
    assert round(stress["pass_vds"], 2) == 8.48
    assert stress["pass_vds"] < c.PFET_VDS_ABS / 3
    assert stress["helper_vgs"] < c.PFET_VGS_ABS - 3
    assert stress["detector_vgs"] < c.NFET_VGS_ABS / 2
    assert c.BQ_VREG[2] < c.NFET_VGS_ABS / 2  # gate of Q3 in normal use
    # the detector needs less than the lowest cell voltage to turn on
    assert c.NFET_VTH[2] < c.CELL_V[0] - 1.0
    assert c.PFET_VTH[2] < c.CELL_V[0] + c.PFET_VTH[0]  # helper drive when it must act
    # leakage of the helper lifts the gate of the pass FET by 50 mV at most
    assert c.PFET_IDSS[55] * c.R_GATE <= 0.05
    assert c.BQ_VLOWV[0] - c.PFET_IDSS[55] * c.R_GATE - 0.5 > c.PFET_VTH[2]
    # reversed cell without USB: VBAT stays inside the -0.3 V rating of the parts on it
    assert round(c.reverse_rail_dip(), 3) == -0.07
    assert c.reverse_rail_dip() > c.BQ_ABS_MIN / 3
    # 100 kohm in the same place would have let it reach the rating at 25 degC
    assert (c.CELL_V[1] / c.spread(c.R_DETECT)[0] + c.PFET_IDSS[25]) * 101.25e3 > 0.29
    assert c.PFET_IGSS * c.R_DETECT < c.PFET_VTH[0] / 2  # the helper stays off
    # hot attach: the output capacitor empties into the cell before the FET opens
    loop = c.FUSE_COLD_R + c.PFET_RON[4.5]
    dump = c.inrush_i2t(c.MLCC[c.C_OUT][0] * 1.1, stress["pass_vds"], loop)
    assert dump < c.FUSE_I2T / 50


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
    # reset is certain below the lowest brown-out threshold, and the SoC keeps
    # running above the highest one: no state in between needs a discharge circuit
    assert c.NRF_VBOR_ON[0] < c.NRF_VBOR_ON[2] < c.NRF_VDD_OP[0]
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
    excess, v_cell_min, fault = c.swd_levels()
    assert round(excess, 3) == 0.231 and excess < c.NRF_IO_OVER_VDD
    assert round(v_cell_min, 2) == 3.6  # keep the supply at or above 3.7 V
    assert round(1e3 * fault, 1) == 3.5  # a probe on an unpowered board
    assert N.net("J3", 3) == "VDD"  # measured, never fed: see the hand-over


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


def test_regulator_estimate_and_guarantee():
    peak = c.NRF_TX_0DBM_DCDC + c.NRF_CPU_DCDC
    estimate = c.ldo_dropout(peak) + peak * c.SIP_RON[4.2]
    assert round(estimate, 3) == 0.116  # an estimate, not a Torex figure
    # what the data sheets do guarantee: 350 mV at 30 mA, at 25 degC
    path = c.SIP_RON[3.0] + c.FUSE_COLD_R + c.PFET_RON[2.5]
    guaranteed = 3.0 - c.LDO_DROPOUT_30MA[1] - 0.030 * path
    assert round(guaranteed, 2) == 2.64 and guaranteed > c.NRF_VDD_POR
    assert c.LDO_OUT_OVER_IN == 0.3


def test_fuse_survives_inrush_and_opens_on_a_short():
    switch_on = c.inrush_i2t(2e-6, c.BQ_VREG[2], c.SIP_RON[4.2])
    connect = c.inrush_i2t(3e-6, c.BQ_VREG[2], c.FUSE_COLD_R + c.PFET_RON[2.5])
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
    assert round(typical, 2) == 2.6 and round(ceiling, 1) == 7.7
    # the LED and the divider are not on the cell while closed
    assert N.net("R4", 1) != "VBAT" and N.net("R10", 1) != "VBAT"
