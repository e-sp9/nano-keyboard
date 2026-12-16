# SPDX-License-Identifier: MIT
"""Worst-case margins of the circuit. The numbers come from pcb/circuit.py."""

import circuit as c
import pytest
from netlist import load

N = load()


def test_board_values_match_the_schematic():
    values = {
        r: N.comps[r]["value"] for r in ("R3", "R4", "R5", "R6", "R7", "R8", "R9")
    }
    assert values == {
        "R3": "2.2",
        "R4": "1k",
        "R5": "6.2k",
        "R6": "4.7k",
        "R7": "240k",
        "R8": "10k",
        "R9": "2.2M",
    }
    assert (c.R_VBUS, c.R_LED, c.R_ISET, c.R_ISET2) == (2.2, 1e3, 6.2e3, 4.7e3)
    assert (c.R_TS, c.R_HALL, c.R_EN, c.R_TOP, c.R_BOTTOM) == (
        240e3,
        10e3,
        2.2e6,
        1e6,
        2.2e6,
    )
    assert N.comps["C3"]["value"] == "10u 10V" and c.C_VBUS_NRF == 10e-6
    assert N.comps["C1"]["value"] == "1u 50V" and c.C_VBUS_IN == 1e-6
    assert N.comps["C9"]["value"] == "12p" and c.C_XTAL == 12e-12
    assert N.comps["Y1"]["value"] == "32.768kHz 9pF" and c.XTAL["cl"] == 9e-12


@pytest.mark.parametrize(
    "closed,expected", [(False, (78.1, 87.1, 96.4)), (True, (181.0, 202.0, 223.5))]
)
def test_charge_current_stays_under_half_c(closed, expected):
    low, typ, high = c.charge_current(closed)
    assert [round(1000 * x, 1) for x in (low, typ, high)] == list(expected)
    assert c.K_ISET_RANGE[0] < low and high < c.K_ISET_RANGE[1]
    cells = c.CELLS_MAH["closed" if closed else "open"]
    for mah in cells:
        assert 1000 * high <= 0.5 * mah, mah
        # finish inside 80 % of the 10 h safety timer even at the lowest current
        assert c.charge_hours(mah, low) <= 0.8 * c.BQ_SAFETY_TIMER_H, mah
    if not closed:
        # the large cell must not be charged with the jumper open: the timer would expire
        assert c.charge_hours(550, low) > c.BQ_SAFETY_TIMER_H
        assert 1000 * c.charge_current(True)[2] > 0.5 * max(
            cells
        )  # and never the reverse


def test_charge_current_thresholds_and_heat():
    low, typ, high = c.charge_current(False)
    term = (c.BQ_TERM[0] * low, c.BQ_TERM[1] * typ, c.BQ_TERM[2] * high)
    assert [round(1000 * x, 2) for x in term] == [7.03, 8.71, 10.6]
    assert round(1000 * c.BQ_PRECHARGE[2] * high, 1) == 21.2
    assert c.parallel(c.R_ISET, c.R_ISET2) * (1 - c.R_TOL) > c.BQ_ISET_SHORT
    # closed and charging, the load is the always-on parts only
    assert c.OFF_UA * 1e-6 < term[0] / 1000
    # open and connected, the average is far below the threshold but radio
    # bursts are not: termination is then not guaranteed and the timer ends the charge
    average = c.ZMK_CENTRAL * 1e-6
    burst = (c.NRF_TX_0DBM_DCDC + c.NRF_CPU_DCDC) * 3.0 / c.LDO_VOUT[1]
    assert average < term[0] / 10
    assert round(1000 * burst, 1) == 8.8 and burst > term[0]
    hot = c.bq_power(c.NRF_VBUS_OP[2], 3.4, c.charge_current(True)[2])
    assert round(hot, 2) == 0.47 and 45 + hot * c.BQ_THETA_JA < c.BQ_TJ_REG


def test_battery_temperature_window():
    cold, hot = c.ts_window()
    assert [round(t, 1) for t in cold] == [-1.3, 0.2, 2.3]
    assert [round(t, 1) for t in hot] == [38.1, 40.9, 44.4]
    assert hot[2] < 45 and cold[0] > -2
    assert round(c.ntc_resistance(0)) == 28224 and round(c.ntc_resistance(45)) == 4903
    state = c.ts_open()
    assert state["r_max"] <= c.BQ_RTS_MAX
    assert state["v_full_bias"] > state["v_settle"][1]  # the bias does fold back
    assert c.BQ_TS_COLD[2] < state["v_settle"][0]  # charging waits
    assert state["v_settle"][1] < c.BQ_TS_TTDM[0]  # timers and termination stay on
    # a 3-wire pack in parallel with the board thermistor reads hot and stops the charge
    both = c.parallel(c.NTC_R25 / 2, c.R_TS) * c.BQ_TS_BIAS[2]
    assert both < c.BQ_TS_HOT[0]


@pytest.mark.parametrize("vbat", [2.7, 3.0, 3.7, 4.23])
def test_enable_thresholds(vbat):
    high, low = c.enable_levels(vbat)
    assert high > c.sip_vih(vbat) and low < c.sip_vil(vbat)
    assert vbat / (c.R_HALL * 0.99) < 1e-3  # both throws bridged while sliding
    assert c.SIP_VIN[0] <= vbat <= c.SIP_VIN[1]


def test_absolute_maximum_ratings():
    vbat, vbus = c.BQ_VREG[2], c.NRF_VBUS_OP[2]
    assert vbus < c.NRF_VBUS_ABS and vbus < c.ESD_VBR_MIN and vbus < c.BQ_OVP[0]
    assert vbus < c.BQ_ABS["CHG"]  # LED off, CHG floats up to VBUS
    assert vbat < min(
        c.BQ_ABS["OUT"], c.SIP_ABS, c.HALL_VCC_ABS, c.LDO_VIN_MAX, c.PFET_VGS_ABS
    )
    assert c.LDO_VOUT[2] < c.NRF_VDD_OP[2] < c.NRF_VDD_ABS
    # reverse-connected cell with USB present: source follower, drain at -VBAT
    assert vbat + c.PFET_VTH[2] < c.PFET_VDS_ABS
    led = (vbus - c.LED_VF[0]) / (c.R_LED * (1 - c.R_TOL))
    assert round(1000 * led, 1) == 3.9 and led < c.BQ_CHG_SINK_MAX


def test_battery_divider_and_adc():
    low, _typ, high = c.divider(c.BQ_VREG[2])
    assert round(high, 3) == 2.926
    vdd_min = c.LDO_VOUT[0]
    assert (
        high < vdd_min + c.NRF_IO_OVER_VDD and high < 3.6
    )  # gain 1/6, 0.6 V reference
    assert c.parallel(c.R_TOP, c.R_BOTTOM) <= c.NRF_SAADC_SOURCE_R[40]
    # worst case into the pin while VDD is still at 0 V during start-up
    assert c.BQ_VREG[2] / (c.R_TOP * 0.99) < 5e-6
    assert round(1e6 * 3.7 / (c.R_TOP + c.R_BOTTOM), 2) == 1.16
    assert low > 0


def test_ldo_dropout_keeps_the_soc_running():
    peak = c.NRF_TX_0DBM_DCDC + c.NRF_CPU_DCDC
    drop = c.ldo_dropout(peak) + peak * c.SIP_RON_4V2
    assert round(drop, 3) == 0.116
    assert 3.0 - drop > c.NRF_VDD_OP[0] + 1.0  # at a 3.0 V cell
    assert c.LDO_VOUT[0] + drop < 3.5  # in regulation above a 3.5 V cell


def test_usb_hot_plug_does_not_overshoot_the_soc_pin():
    peaks = [c.hot_plug(c.NRF_VBUS_OP[2], h, r) for h, r in c.SWEEP]
    assert max(p[1] for p in peaks) < c.NRF_VBUS_OP[2] + 0.01
    assert (
        7.5 < max(p[0] for p in peaks) < c.BQ_ABS["IN"]
    )  # the connector node does ring
    # holds while C3 keeps a quarter of its value under bias, fails near 15 %
    quarter = [c.hot_plug(5.5, h, r, c_pin=0.25 * c.C_VBUS_NRF)[1] for h, r in c.SWEEP]
    assert max(quarter) < c.NRF_VBUS_ABS - 0.25
    weak = [c.hot_plug(5.5, h, r, c_pin=0.15 * c.C_VBUS_NRF)[1] for h, r in c.SWEEP]
    assert max(weak) > c.NRF_VBUS_ABS
    # without R3 the pin would follow the connector node
    assert c.R_VBUS + 0.5 < c.NRF_VBUS_SOURCE_R_MAX
    assert c.NRF_USB_ACTIVE * c.R_VBUS < 0.01


def test_fuse_survives_inrush_and_opens_on_a_short():
    switch_on = c.inrush_i2t(2e-6, c.BQ_VREG[2], c.SIP_RON_4V2)
    connect = c.inrush_i2t(3e-6, c.BQ_VREG[2], c.FUSE_COLD_R + c.PFET_RON_2V5)
    assert max(switch_on, connect) < c.FUSE_I2T / 50
    assert c.charge_current(True)[2] < 0.75 * c.FUSE_RATING
    assert c.FUSE_OPEN[3.0] == 0.2 and 3.0 * c.FUSE_RATING == 2.25


def test_crystal_load_and_limits():
    loads = [c.crystal_load(pcb) for pcb in (0.5e-12, 1.5e-12, 2.5e-12)]
    assert [round(1e12 * x, 2) for x in loads] == [8.25, 8.75, 9.25]
    pull = [c.crystal_pull_ppm(x) for x in loads]
    assert max(abs(p) for p in pull) < 15
    temperature = c.XTAL_PARABOLA * 35**2  # -10 and +60 degC around the 25 degC peak
    total = max(abs(p) for p in pull) + c.XTAL_TOL_PPM + c.XTAL_AGE_PPM + temperature
    assert total < 100  # CONFIG_CLOCK_CONTROL_NRF_K32SRC_100PPM
    assert c.XTAL["cl"] <= c.NRF_LFXO["cl_max"] and c.XTAL["c0"] <= c.NRF_LFXO["c0_max"]
    assert (
        c.XTAL["esr"] <= c.NRF_LFXO["esr_max"]
        and c.XTAL["dl_max"] >= c.NRF_LFXO["pd_max"]
    )


def test_power_budget_and_options():
    central = c.ZMK_CENTRAL + c.board_on_ua()
    peripheral = c.ZMK_PERIPHERAL + c.board_on_ua()
    assert (round(central), round(peripheral), round(c.OFF_UA, 1)) == (530, 37, 5.6)
    days = {
        m: (round(c.interval_days(m, central)), round(c.interval_days(m, peripheral)))
        for m in (210, 240, 550)
    }
    assert days == {210: (87, 309), 240: (97, 325), 550: (178, 408)}
    # internal RC instead of the crystal
    extra = c.lfrc_penalty_ua()
    assert round(extra, 1) == 12.5
    assert round(c.interval_days(210, peripheral + extra)) == 290
    # the cell on VDDH with REG0 as a DC/DC converter
    ratio = c.supply_options()["reg0_dcdc"]
    assert round(ratio, 3) == 0.929
    alt = c.supply_average_ua("reg0_dcdc", central=True)
    assert round(alt) == 491 and round(c.interval_days(210, alt)) == 92
    assert round(c.supply_average_ua("reg0_ldo", central=True)) == 528
    # at a nearly empty cell the converter has no advantage left
    assert c.supply_options(vbat=3.4)["reg0_dcdc"] > 1.0


def test_closed_board_current_limit():
    # Hall at 3 V (max), charger with no input, load switch off, all at their limits
    worst = c.HALL_ICC["3V"][1] + c.BQ_IOUT_PDWN + c.SIP_OFF_LEAK
    typical = c.HALL_ICC["3V"][0] + c.BQ_IOUT_PDWN + 0.01e-6
    assert round(1e6 * worst, 1) == 5.5 and round(1e6 * typical, 2) == 2.61
