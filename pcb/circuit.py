# SPDX-License-Identifier: MIT
"""Worst-case numbers for the nano circuit.

Every constant names the manufacturer document and page it was read from.
pcb/test_worst_case.py asserts the margins and pcb/DESIGN.md quotes the results.
"""

from math import exp, log, sqrt

import numpy as np
from scipy.integrate import solve_ivp

# --- TI BQ21040, SLUSCE2D ---------------------------------------------------
K_ISET = (490.0, 540.0, 590.0)  # A*ohm for 60 mA to 1 A, p.5
K_ISET_RANGE = (0.060, 1.0)  # A, p.5
BQ_TERM = (0.09, 0.10, 0.11)  # of the programmed current, p.5
BQ_PRECHARGE = (0.18, 0.20, 0.22)  # p.5
BQ_SHORT_SOURCE = (0.010, 0.015, 0.020)  # A into OUT below 0.8 V, p.5
BQ_VREG = (4.16, 4.20, 4.23)  # V, p.5
BQ_OVP = (6.5, 6.65, 6.8)  # V, p.4
BQ_ABS = {"IN": 30.0, "OUT": 7.0, "CHG": 7.0, "TS": 7.0, "ISET": 7.0}  # V, p.3
BQ_CHG_SINK_MAX = 0.015  # A, p.3
BQ_ISET_SHORT = 540.0  # ohm, highest resistance treated as a short, p.4
BQ_TS_BIAS = (48e-6, 50e-6, 53e-6)  # A, p.5
BQ_TS_COLD = (1.220, 1.250, 1.280)  # V, charge pending above, p.6
BQ_TS_HOT = (0.260, 0.275, 0.290)  # V, charge disabled below, p.6
BQ_TS_TTDM = (1.550, 1.600, 1.650)  # V, timers and termination off above, p.6
BQ_TS_FOLDBACK_V = (1.425, 1.525)  # V, the bias folds back inside this span, p.6
BQ_RTS_MAX = 258e3  # ohm, highest value that stays out of TTDM, p.4
BQ_SAFETY_TIMER_H = 10.0  # p.15
BQ_THETA_JA = 130.8  # K/W, p.4
BQ_TJ_REG = 125.0  # degC, p.6
BQ_IOUT_PDWN = 1e-6  # A from the cell with no input, p.5

# --- Nordic nRF52840 Product Specification v1.11 ------------------------------
NRF_VBUS_ABS = 5.8  # V, p.972
NRF_VBUS_OP = (4.35, 5.0, 5.5)  # V, p.971
NRF_VDD_OP = (1.7, 3.0, 3.6)  # V, p.971
NRF_VDD_ABS = 3.9  # V, p.972
NRF_IO_OVER_VDD = 0.3  # V above VDD, p.972
NRF_VBUS_SOURCE_R_MAX = 6.0  # ohm including the cable, p.157
NRF_USB_ACTIVE = 2.4e-3  # A from VBUS, p.80
NRF_LFXO = {
    "cl_max": 12.5e-12,
    "c0_max": 2e-12,
    "esr_max": 100e3,
    "pd_max": 0.5e-6,
}  # p.171
NRF_XL_PIN_C = 4e-12  # F, p.171
NRF_I_LFXO, NRF_I_LFRC = 0.23e-6, 0.7e-6  # A, p.171-172
NRF_LFRC_PPM = 500.0  # after calibration, p.172
NRF_RX_DCDC = 6.26e-3  # A at 3 V, 1 Mbps, p.78
NRF_TX_0DBM_DCDC = 6.40e-3  # A at 3 V, p.78
NRF_CPU_DCDC = 3.3e-3  # A at 3 V, CoreMark from flash, p.78
NRF_TX_ONLY_3V = 4.8e-3  # A, radio only, 0 dBm, REG1 DC/DC, 3 V on VDD, p.651
NRF_TX_ONLY_HV_5V = (
    3.0e-3  # A, radio only, 0 dBm, REG0 and REG1 DC/DC, 5 V on VDDH, p.651
)
NRF_SLEEP_NV, NRF_SLEEP_HV = 0.97e-6, 1.29e-6  # A, System ON idle, p.76
NRF_REG0_DROP = 0.3  # V between VDDH and the REG0 output, p.155
NRF_SAADC_SOURCE_R = {40: 800e3}  # ohm at the acquisition time in us, p.676
NRF_PULL = (11e3, 13e3, 16e3)  # ohm, p.371

# --- Vishay SiP32431, document 66597 Rev. G -----------------------------------
SIP_ABS = 6.0  # V on IN, ON/OFF and OUT, p.2
SIP_VIN = (1.5, 5.5)  # V, p.2
SIP_RON_4V2 = 0.250  # ohm max, SC-70-6 at 4.2 V, p.3
SIP_OFF_LEAK = 1e-6  # A max at 5 V, p.3
SIP_RISE = 140e-6  # s typical, p.3


def sip_vih(vin):  # p.3
    return 1.8 if vin >= 4.2 else 1.5 if vin >= 2.7 else 1.3


def sip_vil(vin):  # p.3
    return 0.6 if vin >= 2.7 else 0.4 if vin >= 1.8 else 0.3


# --- TI DRV5032FA, SLVSDC7H ---------------------------------------------------
HALL_VCC_ABS = 5.5  # V, p.4
HALL_VOH_DROP = 0.35  # V below VCC at 1 mA, p.5
HALL_VOL = 0.30  # V at 1 mA, p.5
HALL_ICC = {"3V": (1.6e-6, 3.5e-6), "5V": (2.3e-6, None)}  # A typ and max, p.5

# --- Torex XC6206P332, ETR0305_004b -------------------------------------------
LDO_VOUT = (3.234, 3.300, 3.366)  # V, p.5
LDO_VIN_MAX, LDO_VIN_ABS = 6.0, 7.0  # V, p.1 and p.3
LDO_DROPOUT_30MA = (0.075, 0.350)  # V typ and max, p.5
LDO_IQ = (1.0e-6, 3.0e-6)  # A typ and max, p.4

# --- ST USBLC6-2, DS4260 Rev 7 ------------------------------------------------
ESD_VBR_MIN = 6.0  # V at 1 mA, p.2
ESD_VRM = 5.25  # V, leakage 150 nA max, p.2

# --- AOS AO3401A, Rev 3.1 -----------------------------------------------------
PFET_VGS_ABS, PFET_VDS_ABS = 12.0, 30.0  # V, p.1
PFET_VTH = (0.5, 0.9, 1.3)  # V magnitude, p.2
PFET_RON_2V5 = 0.085  # ohm max, p.1

# --- Littelfuse 466 series, 0466.750 ------------------------------------------
FUSE_RATING = 0.75  # A, p.1
FUSE_I2T = 0.0276  # A^2 s nominal melting, p.1
FUSE_COLD_R = 0.106  # ohm, p.1
FUSE_OPEN = {2.0: 5.0, 3.0: 0.2}  # multiple of rating -> seconds max, p.1

# --- Epson FC-135, FC-135_E_Ver2.0 --------------------------------------------
XTAL = {"cl": 9e-12, "c0": 1.0e-12, "c1": 3.4e-15, "esr": 70e3, "dl_max": 0.5e-6}  # p.2
XTAL_TOL_PPM, XTAL_AGE_PPM, XTAL_PARABOLA = 20.0, 3.0, 0.04  # p.2

# --- Murata NCP15XH103F03RC ---------------------------------------------------
NTC_R25, NTC_B, NTC_TOL = 10e3, 3380.0, 0.01

# --- values on this board -----------------------------------------------------
R_ISET, R_ISET2 = 6.2e3, 4.7e3
R_TS = 240e3
R_HALL, R_EN = 10e3, 2.2e6
R_TOP, R_BOTTOM = 1e6, 2.2e6
R_LED, LED_VF = 1e3, (1.6, 2.0, 2.4)
R_VBUS, C_VBUS_NRF, C_VBUS_IN = 2.2, 10e-6, 1e-6
C_XTAL = 12e-12
R_TOL = 0.01
R_TC = 100e-6 * 25  # 0402 thick film, 25 K either side of 25 degC
CELLS_MAH = {"open": (210, 230, 240), "closed": (550,)}


def spread(nominal):
    d = R_TOL + R_TC
    return nominal * (1 - d), nominal, nominal * (1 + d)


def parallel(a, b):
    return a * b / (a + b)


def charge_current(jumper_closed):
    """(min, typ, max) fast-charge current in A."""
    lo = [spread(R_ISET)[i] for i in range(3)]
    if jumper_closed:
        other = spread(R_ISET2)
        lo = [parallel(lo[i], other[i]) for i in range(3)]
    return K_ISET[0] / lo[2], K_ISET[1] / lo[1], K_ISET[2] / lo[0]


def charge_hours(capacity_mah, current_a, factor=1.5):
    """Constant-current time plus the taper, as a multiple of capacity / current."""
    return factor * capacity_mah / (current_a * 1000)


def ntc_temperature(r):
    return 1 / (1 / 298.15 + log(r / NTC_R25) / NTC_B) - 273.15


def ts_window():
    """Board temperatures in degC at which charging is allowed: (cold, hot) x (min, typ, max)."""

    def at(v, bias, pull):
        r = v / bias  # the threshold as a resistance, thermistor in parallel with R7
        return ntc_temperature(r * pull / (pull - r))

    cold = [
        at(BQ_TS_COLD[0], BQ_TS_BIAS[2], R_TS * 0.99),
        at(BQ_TS_COLD[1], BQ_TS_BIAS[1], R_TS),
        at(BQ_TS_COLD[2], BQ_TS_BIAS[0], R_TS * 1.01),
    ]
    hot = [
        at(BQ_TS_HOT[2], BQ_TS_BIAS[0], R_TS * 1.01),
        at(BQ_TS_HOT[1], BQ_TS_BIAS[1], R_TS),
        at(BQ_TS_HOT[0], BQ_TS_BIAS[2], R_TS * 0.99),
    ]
    return sorted(cold), sorted(hot)


def ts_open():
    """With no thermistor R7 alone loads TS.

    The full bias would lift TS far above the fold-back span, so TS settles
    inside it. That is above the cold threshold (charging waits) and below
    the TTDM threshold (timers and termination stay on) while R7 stays under
    the limit TI gives for staying out of TTDM.
    """
    full_bias = BQ_TS_BIAS[0] * R_TS * 0.99
    return {
        "r_max": R_TS * 1.01,
        "v_full_bias": full_bias,
        "v_settle": BQ_TS_FOLDBACK_V,
    }


def enable_levels(vbat):
    """EN voltage with the Hall output high and low, worst case, in V."""
    high = (vbat - HALL_VOH_DROP) * (0.99 * R_EN) / (0.99 * R_EN + 1.01 * R_HALL)
    low = HALL_VOL * (1.01 * R_EN) / (1.01 * R_EN + 0.99 * R_HALL)
    return high, low


def divider(vbat):
    """(min, typ, max) voltage at the ADC pin."""
    ratios = [
        R_BOTTOM * b / (R_BOTTOM * b + R_TOP * t)
        for b, t in ((0.99, 1.01), (1, 1), (1.01, 0.99))
    ]
    return tuple(vbat * k for k in ratios)


def ldo_dropout(load_a):
    """Worst-case dropout, scaled from the 30 mA limit."""
    return LDO_DROPOUT_30MA[1] * load_a / 0.030


def hot_plug(vs, cable_h, cable_ohm, c_in=C_VBUS_IN, c_pin=C_VBUS_NRF, r=R_VBUS):
    """Peak voltages (connector node, nRF pin) after a step of vs through a cable."""

    def rhs(_t, y):
        i, v, vn = y
        branch = (v - vn) / r
        return [(vs - cable_ohm * i - v) / cable_h, (i - branch) / c_in, branch / c_pin]

    span = 40 * max(sqrt(cable_h * c_in), r * c_pin)
    s = solve_ivp(
        rhs, [0, span], [0, 0, 0], max_step=span / 20000, rtol=1e-8, atol=1e-10
    )
    return float(s.y[1].max()), float(s.y[2].max())


def crystal_load(c_pcb):
    return (C_XTAL + NRF_XL_PIN_C + c_pcb) / 2


def crystal_pull_ppm(cl):
    """Frequency offset from the nominal load, in ppm."""
    c0, c1, nominal = XTAL["c0"], XTAL["c1"], XTAL["cl"]
    return 1e6 * c1 / 2 * (1 / (c0 + cl) - 1 / (c0 + nominal))


def inrush_i2t(c, v, r):
    """I^2 t of charging c to v through r: the energy lost in r, divided by r."""
    return 0.5 * c * v * v / r


# --- power budget, same assumptions as cad/test_step1_budget.py -------------
ZMK_CENTRAL = 490 + 23 + 380 * 0.02  # uA at 3.3 V
ZMK_PERIPHERAL = 20 + 365 * 0.02
OFF_UA = 1.6 + 1 + 3 + 0.01  # Hall, charger, pack protection, load switch
USE_H, CLOSED_H, USABLE, SELF_DISCHARGE = 3, 21, 0.85, 0.05


def board_on_ua(vbat=3.7):
    """Always-on parts plus the divider, EN pull-down and LDO while open, in uA."""
    return (
        LDO_IQ[0] * 1e6
        + 1.6
        + 1e6 * vbat / (R_TOP + R_BOTTOM)
        + 1
        + 3
        + 0.1
        + 1e6 * vbat / (R_HALL + R_EN)
    )


def interval_days(capacity_mah, active_ua):
    daily = (
        USE_H * active_ua + CLOSED_H * OFF_UA
    ) / 1000 + capacity_mah * SELF_DISCHARGE / 30
    return capacity_mah * USABLE / daily


def supply_options(vbat=3.7):
    """Battery current of each supply architecture relative to the adopted one.

    Adopted: load switch, XC6206, VDD and VDDH at 3.3 V. The LDO passes the
    load current, so the cell supplies the current the SoC draws at 3.3 V.
    Alternatives feed the cell to VDDH. With REG0 as a DC/DC converter the
    cell supplies the radio power Nordic lists for 5 V on VDDH, divided by
    the cell voltage. With REG0 as an LDO the current is unchanged.
    """
    adopted = NRF_TX_ONLY_3V * 3.0 / LDO_VOUT[1]
    hv_dcdc = NRF_TX_ONLY_HV_5V * 5.0 / vbat
    return {"ldo": 1.0, "reg0_dcdc": hv_dcdc / adopted, "reg0_ldo": 1.0}


def supply_average_ua(option, central, vbat=3.7):
    """Average current while open, in uA, for the adopted supply or VDDH from the cell."""
    radio = ZMK_CENTRAL if central else ZMK_PERIPHERAL
    board = board_on_ua(vbat)
    if option == "ldo":
        return radio + board
    # no XC6206 and no divider (VDDH is measured inside the SoC), REG0 adds its own
    board -= LDO_IQ[0] * 1e6 + 1e6 * vbat / (R_TOP + R_BOTTOM)
    board += (NRF_SLEEP_HV - NRF_SLEEP_NV) * 1e6
    return radio * supply_options(vbat)[option] + board


def lfrc_penalty_ua(interval_s=0.2325, peripheral=True):
    """Extra average current when both ends keep time with 500 ppm instead of 20 ppm."""

    def window(ppm_each):
        return 2 * 2 * ppm_each * 1e-6 * interval_s  # both sides, both edges

    extra_rx = (window(NRF_LFRC_PPM) - window(20)) * NRF_RX_DCDC / interval_s
    osc = NRF_I_LFRC - NRF_I_LFXO
    return (extra_rx if peripheral else 0) * 1e6 + osc * 1e6


def bq_power(vin, vout, current_a):
    return (vin - vout) * current_a


def ntc_resistance(celsius):
    return NTC_R25 * exp(NTC_B * (1 / (celsius + 273.15) - 1 / 298.15))


SWEEP = [
    (cable_h, cable_ohm)
    for cable_h in np.array([0.3, 1.0, 2.0]) * 1e-6
    for cable_ohm in (0.1, 0.25, 0.5)
]
