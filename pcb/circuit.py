# SPDX-License-Identifier: MIT
"""Worst-case numbers for the nano circuit.

Every constant names the manufacturer document and page it was read from.
pcb/test_worst_case.py asserts the margins and pcb/DESIGN.md quotes the results.
Typical values are marked as such. They are estimates, not guarantees.
"""

from bisect import bisect_right
from math import exp, log, sqrt

from scipy.integrate import solve_ivp

# --- TI BQ21040, SLUSCE2D ---------------------------------------------------
# fast-charge factor in A*ohm for each band of programmed current in A, p.5
K_ISET_BANDS = {
    (0.060, 1.0): (490.0, 540.0, 590.0),
    (0.025, 0.060): (470.0, 527.0, 605.0),
    (0.010, 0.025): (340.0, 520.0, 685.0),
}
BQ_RISET = (675.0, 10.8e3)  # ohm, recommended range, p.4
BQ_TERM = (0.09, 0.10, 0.11)  # of the programmed current at RISET = 1 kohm, p.5
BQ_PRECHARGE = (0.18, 0.20, 0.22)  # of the programmed current, p.5
BQ_SHORT_SOURCE = (0.010, 0.015, 0.020)  # A into OUT below 0.8 V, p.5
BQ_SHORT_V = (0.75, 0.80, 0.85)  # V, p.5
BQ_VLOWV = (2.4, 2.5, 2.6)  # V, pre-charge to fast charge, p.5
BQ_VREG = (4.16, 4.20, 4.23)  # V, p.5
BQ_OVP = (6.5, 6.65, 6.8)  # V, p.4
BQ_OVP_BLANK = 113e-6  # s, p.6
BQ_VIN_DPM = (4.24, 4.30, 4.46)  # V, p.4
BQ_ABS = {"IN": 30.0, "OUT": 7.0, "CHG": 7.0, "TS": 7.0, "ISET": 7.0}  # V, p.3
BQ_ABS_MIN = -0.3  # V on every pin, p.3
BQ_CAP_RANGE = (1e-6, 10e-6)  # F, bypass capacitor expected on IN and on OUT, p.3
BQ_CHG_SINK_MAX = 0.015  # A, p.3
BQ_CHG_VOL = 0.4  # V at 5 mA, p.6
BQ_CHG_LEAK = 1e-6  # A into CHG at 5 V, p.6
BQ_ICC = 1e-3  # A max into IN with no load on OUT, p.5
BQ_ISET_SHORT = 540.0  # ohm, highest resistance treated as a short, p.4
BQ_TS_BIAS = (48e-6, 50e-6, 53e-6)  # A, p.5
# The bias folds back above about 1.425 V. The data sheet gives the current left
# at one voltage only, TS = 1.525 V, and no curve on either side of it.
BQ_TS_FOLDBACK_I = (4e-6, 5e-6, 6.5e-6)  # A sourced at TS = 1.525 V, p.5
BQ_TS_FOLDBACK_V = (1.425, 1.525)  # V, start of the fold-back and its test point, p.6
BQ_TS_COLD = (1.220, 1.250, 1.280)  # V, charge pending above, p.6
BQ_TS_HOT = (0.260, 0.275, 0.290)  # V, charge disabled below, p.6
BQ_TS_HYST = {"cold": 0.100, "hot": 0.020}  # V typical, p.6
BQ_TS_ENABLE = (0.080, 0.088, 0.096)  # V, the IC is disabled below, p.6
BQ_TS_TTDM = (1.550, 1.600, 1.650)  # V, timers and termination off above, p.6
BQ_TS_DEGLITCH = 0.030  # s, p.6
BQ_RTS_TI = 237e3  # ohm, the largest pull-down TI names to stay out of TTDM, p.3, p.15
BQ_TERM_DEGLITCH = 0.029  # s, p.6
BQ_SAFETY_TIMER_H = 10.0  # nominal, doubles in thermal regulation and IN-DPM, p.15
BQ_PRECHARGE_TIMER_H = 0.5  # p.15
BQ_THETA_JA = 130.8  # K/W, p.4
BQ_TJ_REG = 125.0  # degC, p.6
BQ_IOUT_PDWN = 1e-6  # A max from the cell with no input, p.5

# --- USB 2.0 specification, chapter 7.2 -------------------------------------
USB_UNIT_LOAD = 0.100  # A, absolute maximum until configured, 7.2.1 and Table 7-7
USB_SUSPEND = (0.5e-3, 2.5e-3)  # A, low-power and configured high-power, 7.2.3
USB_BYPASS_C_MAX = 10e-6  # F directly across VBUS, 7.2.4.1
USB_VBUS = (4.40, 5.25)  # V at a low-power port, Table 7-7
USB_C_VBUS_MAX = 5.5  # V, upper end of the range the nRF52840 accepts
USB_RP_LEGACY = (56e3, 0.20)  # ohm and tolerance, pull-up in an A-to-C cable

# --- Nordic nRF52840 Product Specification v1.11 ------------------------------
NRF_VBUS_ABS = 5.8  # V, p.972
NRF_VBUS_OP = (4.35, 5.0, 5.5)  # V, p.971
NRF_VDD_OP = (1.7, 3.0, 3.6)  # V, p.971
NRF_VDD_ABS = 3.9  # V, p.972
NRF_IO_OVER_VDD = 0.3  # V above VDD, p.972
NRF_VBOR_ON = (1.57, 1.60, 1.63)  # V, brown-out reset in System ON, p.156
NRF_POF_TOL, NRF_POF_HYST = 0.05, (0.040, 0.050, 0.060)  # power-fail comparator, p.156
NRF_POF_STEPS = (1.7, 2.8)  # V, lowest and highest threshold setting, p.97
NRF_VBOR_OFF = (1.2, 1.62)  # V, brown-out reset in System OFF, p.156
NRF_VDD_POR = 1.75  # V needed during power-on reset, p.971
NRF_VDD_RISE_MAX = 0.060  # s from 0 V to 1.7 V, p.971
NRF_VBUS_SOURCE_R_MAX = 6.0  # ohm including the cable, p.157
NRF_USB_VBUS = {"active": 2.4e-3, "suspend": 262e-6}  # A typical, p.80
NRF_USB_VDD_ACTIVE = 7.73e-3  # A typical from VDD with the LDO, p.80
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
NRF_SAADC_REF = 0.6  # V, internal reference, p.676
NRF_PULL = (11e3, 13e3, 16e3)  # ohm, p.371

# --- Vishay SiP32431, document 66597 Rev. G -----------------------------------
SIP_ABS = 6.0  # V on IN, ON/OFF and OUT, p.2
SIP_VIN = (1.5, 5.5)  # V, p.2
SIP_RON = {4.2: 0.250, 3.0: 0.290}  # ohm max, SC-70-6 at 25 degC, p.3
SIP_OFF = {"3V3": 100e-9, "5V": 1e-6}  # A max, supply and switch leakage, p.3
SIP_OFF_TYP = 0.01e-9 + 0.2e-9  # A typical at 3.3 V, supply plus switch, p.3
SIP_EN_LEAK = {3.3: 100e-9, 5.5: 1e-6}  # A max by ON/OFF voltage, p.3
SIP_RISE = (140e-6, 180e-6)  # s typical and maximum at 10 ohm, p.3
SIP_TURN_OFF = 10e-6  # s maximum delay, p.3


def sip_vih(vin):  # p.3
    return 1.8 if vin >= 4.2 else 1.5 if vin >= 2.7 else 1.3


def sip_vil(vin):  # p.3
    return 0.6 if vin >= 2.7 else 0.4 if vin >= 1.8 else 0.3


# --- TI DRV5032FA, SLVSDC7H ---------------------------------------------------
HALL_VCC_ABS = 5.5  # V, p.4
HALL_VOH_DROP = 0.35  # V below VCC at 1 mA, p.5
HALL_VOL = 0.30  # V at 1 mA, p.5
HALL_ICC = {"3V": (1.6e-6, 3.5e-6), "5V": (2.3e-6, None)}  # A typ and max, p.5
HALL_PERIOD = (0.027, 0.050, 0.075)  # s between magnetic samples, p.5

# --- Torex XC6206P332, ETR0305_004b -------------------------------------------
LDO_VOUT = (3.234, 3.300, 3.366)  # V at 30 mA and VIN = 4.3 V, 25 degC, p.5
LDO_VIN = (1.8, 6.0)  # V, p.4
LDO_VIN_ABS = 7.0  # V, p.3
LDO_OUT_OVER_IN = 0.3  # V the output may sit above the input, p.3
LDO_DROPOUT_30MA = (0.075, 0.350)  # V typ and max at 25 degC, p.5
LDO_IQ = (1.0e-6, 3.0e-6)  # A typ and max, p.4
LDO_ISHORT_TYP = 0.100  # A into a shorted output, typical only, p.5

# --- ST USBLC6-2, DS4260 Rev 7 ------------------------------------------------
ESD_VBR_MIN = 6.0  # V at 1 mA, p.2
ESD_VRM = 5.25  # V, leakage 150 nA max, p.2
ESD_LEAK = 150e-9  # A, p.2
ESD_SURGE = (5.0, 17.0, 20e-6)  # A, V and s of the rated 8/20 us pulse, p.2

# --- AOS AO3401A Rev 3.1 (P) and AO3400A (N) -----------------------------------
PFET_VGS_ABS, PFET_VDS_ABS = 12.0, 30.0  # V, p.1
PFET_VTH = (0.5, 0.9, 1.3)  # V magnitude at 250 uA, p.2
PFET_RON = {2.5: 0.085, 4.5: 0.060}  # ohm max by gate drive, p.1
PFET_IDSS = {25: 1e-6, 55: 5e-6}  # A max at 30 V by temperature, p.2
PFET_IGSS = 100e-9  # A max at 12 V, p.2
PFET_CISS = 645e-12  # F, p.2
NFET_VGS_ABS, NFET_VDS_ABS = 12.0, 30.0  # V, AO3400A p.1
NFET_VTH = (0.65, 1.05, 1.45)  # V at 250 uA, AO3400A p.2
NFET_RON_2V5 = 0.048  # ohm max, AO3400A p.1
NFET_IGSS = 100e-9  # A max, AO3400A p.2
NFET_IDSS = {25: 1e-6, 55: 5e-6}  # A max at 30 V by temperature, AO3400A p.2

# --- Littelfuse 466 series, 0466.750 ------------------------------------------
FUSE_RATING = 0.75  # A, p.1
FUSE_I2T = 0.0276  # A^2 s nominal melting, p.1
FUSE_COLD_R = 0.106  # ohm, p.1
FUSE_OPEN = {2.0: 5.0, 3.0: 0.2}  # multiple of rating -> seconds max, p.1

# --- Epson FC-135, FC-135_E_Ver2.0 --------------------------------------------
XTAL = {"cl": 9e-12, "c0": 1.0e-12, "c1": 3.4e-15, "esr": 70e3, "dl_max": 0.5e-6}  # p.2
XTAL_TOL_PPM, XTAL_AGE_PPM, XTAL_PARABOLA = 20.0, 3.0, 0.04  # p.2
XTAL_TURNOVER = (20.0, 25.0, 30.0)  # degC, p.2

# --- TDK B57861S0103F040, cell thermistor, data sheet of January 2018 ----------
# R/T characteristic 8016 as RT / R25, p.6
NTC_8016 = {
    -20: 9.707,
    -15: 7.293,
    -10: 5.533,
    -5: 4.232,
    0: 3.265,
    5: 2.539,
    10: 1.990,
    15: 1.571,
    20: 1.249,
    25: 1.0,
    30: 0.8057,
    35: 0.6531,
    40: 0.5327,
    45: 0.4369,
    50: 0.3603,
    55: 0.2986,
    60: 0.2488,
    65: 0.2083,
    70: 0.1752,
}
NTC_R25, NTC_B, NTC_TOL, NTC_B_TOL = 10e3, 3988.0, 0.01, 0.01  # p.3
NTC_HEAD = (2.41, 6.5)  # mm, largest diameter and length, p.2
# thermistors with a lower B, for comparison only (B-parameter model)
NTC_OTHER = {"103AT-2": 3435.0, "NCP15XH103": 3380.0}

# --- ABLIC S-8261, Rev.5.5, a representative pack protection IC ----------------
# After over-discharge the pack terminals are pulled together inside the pack.
PCM_PULL = (78e3, 300e3, 1.31e6)  # ohm between VM and VDD, -40 to 85 degC, p.9
PCM_CHARGER_DETECT = 0.7  # V the charger must exceed the cell to release it, p.8
PCM_UVP = (2.3, 3.0)  # V, over-discharge detection of the listed variants, p.4-5

# --- Samsung MLCC, capacitance against DC bias at 25 degC ----------------------
# Typical curves of the Samsung component library, read on 2026-12-17.
MLCC_BIAS_V = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12)
MLCC = {
    "CL10A105KB8NNNC": (  # 1 uF 50 V X5R 0603: C5, C6, C7, and C1, C2 before this revision
        1e-6,
        (
            1.0,
            0.994,
            0.936,
            0.845,
            0.748,
            0.656,
            0.574,
            0.504,
            0.443,
            0.386,
            0.35,
            0.29,
        ),
    ),
    "CL10A106KP8NNNC": (  # 10 uF 10 V X5R 0603: C8, and C3 before this revision
        10e-6,
        (
            1.0,
            0.891,
            0.67,
            0.488,
            0.365,
            0.283,
            0.225,
            0.184,
            0.153,
            0.131,
            0.112,
            0.112,
        ),
    ),
    "CL21A225KBQNNNE": (  # 2.2 uF 50 V X5R 0805: C1, C2
        2.2e-6,
        (
            1.0,
            1.023,
            1.027,
            1.003,
            0.965,
            0.917,
            0.866,
            0.813,
            0.76,
            0.701,
            0.656,
            0.574,
        ),
    ),
    "CL21B225KAFVPNE": (  # 2.2 uF 25 V X7R 0805, considered for C1 and C2
        2.2e-6,
        (
            1.0,
            0.997,
            0.987,
            0.957,
            0.912,
            0.857,
            0.801,
            0.746,
            0.692,
            0.637,
            0.597,
            0.519,
        ),
    ),
    "CL21A475KAQNNNE": (  # 4.7 uF 25 V X5R 0805: C3
        4.7e-6,
        (
            1.0,
            0.999,
            0.95,
            0.866,
            0.772,
            0.682,
            0.599,
            0.529,
            0.467,
            0.409,
            0.372,
            0.308,
        ),
    ),
    "CL21A106KAYNNNE": (  # 10 uF 25 V X5R 0805, considered for C3
        10e-6,
        (
            1.0,
            0.973,
            0.873,
            0.736,
            0.605,
            0.497,
            0.412,
            0.348,
            0.297,
            0.252,
            0.225,
            0.188,
        ),
    ),
}
# lowest capacitance against 25 degC between -10 and 60 degC, same library
MLCC_TEMP = {
    "CL10A105KB8NNNC": 0.978,
    "CL21A225KBQNNNE": 0.949,
    "CL21B225KAFVPNE": 0.970,
    "CL10A106KP8NNNC": 0.923,
    "CL21A475KAQNNNE": 0.951,
    "CL21A106KAYNNNE": 0.928,
}
MLCC_TOL = 0.10
MLCC_AGING = 0.90  # assumed loss over the product life, not a Samsung figure
MLCC_CLASS_TEMP = 0.85  # X5R and X7R keep within 15 % of the 25 degC value without bias
MLCC_HEIGHT = {"0603": 0.9, "0805": 1.40}  # mm maximum, Samsung thickness codes 8 and Q
MLCC_HEIGHT_BY_PART = {"CL21A225KBQNNNE": 1.40, "CL21B225KAFVPNE": 1.35}  # mm maximum

# --- values on this board -----------------------------------------------------
R_ISET = 7.5e3
R_TS = 220e3
R_HALL, R_EN = 10e3, 330e3
R_TOP, R_BOTTOM = 2.2e6, 150e3
R_LED, LED_VF = 1e3, (1.6, 2.0, 2.4)
R_VBUS = 3.9
# UNI-ROYAL 0603 below 10 ohm: 1 % and 400 ppm/K, over 35 K either side of 25 degC
R_VBUS_TOL = 0.01 + 400e-6 * 35
C_VBUS_IN, C_VBUS_NRF = "CL21A225KBQNNNE", "CL21A475KAQNNNE"
C_OUT = "CL21A225KBQNNNE"  # C2 on the charger output
R_GATE, R_DETECT = 10e3, 1.0e6
# lowest insulation resistance between two nets that the layout has to keep
BOARD_INSULATION = 100e6
# pass values in A for the measured current of a reversed cell, by temperature.
# The test looks for a protection that does not work (milliamperes, or current
# in the charging direction), so these sit above the design figures. The
# procedure decides at room temperature. The 55 degC value is for reference,
# should a warm board be measured: the procedure does not ask for it.
REVERSE_PASS = {25: 15e-6, 55: 20e-6}
R_SWD, R_USB_SERIES = 1e3, 0.0
C_XTAL, C_XTAL_TOL = 12e-12, 0.05
R_TOL = 0.01
R_TC_PER_K = 100e-6  # 0402 thick film
R_TC = R_TC_PER_K * 25  # 25 K either side of 25 degC
CELLS_MAH = (210, 230, 240)  # the first prototype takes cells in this range
CELL_CHARGE_C = 0.5  # assumed limit of the cell, to be read from its data sheet
CELL_CHARGE_TEMP = (0.0, 45.0)  # degC, assumed limit of the cell
CELL_V = (2.5, 4.25)  # V at the pads, from the protection cut-off to a full cell
TEMP_RANGE = (-10.0, 60.0)  # degC, the span every check covers


def spread(nominal, drift=R_TC):
    d = R_TOL + drift
    return nominal * (1 - d), nominal, nominal * (1 + d)


def drift_at(celsius):
    """Resistor drift to allow for at one temperature: the usual 25 K span at least.

    A check at 55 degC lies 30 K from 25 degC, past the span R_TC covers.
    """
    return R_TC_PER_K * max(25.0, abs(celsius - 25.0))


def parallel(a, b):
    return a * b / (a + b)


# --- charge current -----------------------------------------------------------


def k_iset(current):
    for (low, high), k in K_ISET_BANDS.items():
        if low <= current <= high:
            return k
    raise ValueError(current)


def charge_current(r_iset=R_ISET):
    """(min, typ, max) fast-charge current in A for a 1 % programming resistor."""
    low, typ, high = spread(r_iset)
    k = k_iset(540.0 / typ)
    return k[0] / high, k[1] / typ, k[2] / low


def charge_hours(capacity_mah, current_a, factor=1.5):
    """Constant-current time plus the taper, as a multiple of capacity / current."""
    return factor * capacity_mah / (current_a * 1000)


def bq_power(vin, vout, current_a):
    return (vin - vout) * current_a


# --- battery temperature ------------------------------------------------------


def ntc_ratio(celsius, b_shift=0.0):
    """RT / R25 of the 8016 curve, with the B value moved by a fraction b_shift."""
    temps = sorted(NTC_8016)
    i = min(max(bisect_right(temps, celsius) - 1, 0), len(temps) - 2)
    t0, t1 = temps[i], temps[i + 1]
    x0, x1, x = (1 / (t + 273.15) for t in (t0, t1, celsius))
    ln = log(NTC_8016[t0]) + (log(NTC_8016[t1]) - log(NTC_8016[t0])) * (x - x0) / (
        x1 - x0
    )
    return exp(ln * (1 + b_shift))


def ntc_span(celsius, b=None):
    """(min, typ, max) resistance in ohm at a temperature, tolerances included."""
    if b is None:
        mid = ntc_ratio(celsius)
        ends = [ntc_ratio(celsius, s) for s in (-NTC_B_TOL, NTC_B_TOL)]
    else:
        swing = b * (1 / (celsius + 273.15) - 1 / 298.15)
        mid = exp(swing)
        ends = [exp(swing * (1 + s)) for s in (-NTC_B_TOL, NTC_B_TOL)]
    low, high = min(ends) * (1 - NTC_TOL), max(ends) * (1 + NTC_TOL)
    return NTC_R25 * low, NTC_R25 * mid, NTC_R25 * high


def ts_voltage(r_sensor, r_pull):
    """(min, typ, max) TS voltage before the bias folds back. r_pull may be None."""
    out = []
    for i, r in enumerate(r_sensor):
        pull = None if r_pull is None else spread(r_pull)[i]
        load = r if pull is None else parallel(r, pull)
        out.append(BQ_TS_BIAS[i] * load)
    return tuple(out)


def ts_charge(celsius, sensors=1, r_pull=R_TS, b=None):
    """Whether charging can happen and whether it surely happens at a cell temperature.

    sensors is the number of identical thermistors in parallel on TS.
    """
    v_low, _typ, v_high = ts_voltage(
        [r / sensors for r in ntc_span(celsius, b)], r_pull
    )
    possible = v_high > BQ_TS_HOT[0] and v_low < BQ_TS_COLD[2]
    certain = v_low > BQ_TS_HOT[2] and v_high < BQ_TS_COLD[0]
    return possible, certain


def ts_window(sensors=1, r_pull=R_TS, b=None, step=0.05):
    """Cell temperatures in degC: (possible low, possible high, certain low, certain high)."""
    grid = [-25 + step * i for i in range(int(100 / step) + 1)]
    flags = [ts_charge(t, sensors, r_pull, b) for t in grid]
    possible = [t for t, f in zip(grid, flags, strict=True) if f[0]]
    certain = [t for t, f in zip(grid, flags, strict=True) if f[1]]
    return min(possible), max(possible), min(certain), max(certain)


def ts_resume():
    """Typical temperatures in degC at which a stopped charge resumes: (cold, hot)."""

    def at(v):
        r = v / BQ_TS_BIAS[1]
        r = r * R_TS / (R_TS - r)
        lo, hi = -25.0, 75.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if NTC_R25 * ntc_ratio(mid) > r:
                lo = mid
            else:
                hi = mid
        return lo

    return (
        at(BQ_TS_COLD[1] - BQ_TS_HYST["cold"]),
        at(BQ_TS_HOT[1] + BQ_TS_HYST["hot"]),
    )


def ts_open(r_pull=R_TS):
    """TS with no thermistor: the pull-down alone loads the pin.

    The data sheet fixes two points of the current the pin sources: the full
    bias below the fold-back, and BQ_TS_FOLDBACK_I at TS = 1.525 V. TS settles
    where that current equals the current of the pull-down. Comparing the two
    at the highest cold threshold and at 1.525 V shows on which side of each
    the balance lies. Nothing is known about the curve between the two points
    or above 1.525 V, so the result is a bracket and not a voltage.
    """
    r_min, _typ, r_max = spread(r_pull)
    load_cold = BQ_TS_COLD[2] / r_min  # the most the pull-down takes at 1.28 V
    load_fold = BQ_TS_FOLDBACK_V[1] / r_max  # the least it takes at 1.525 V
    above_cold = load_cold < BQ_TS_BIAS[0]
    below_fold = load_fold > BQ_TS_FOLDBACK_I[2]
    return {
        "v_full_bias": BQ_TS_BIAS[0] * r_min,
        "load_at_cold": load_cold,
        "load_at_foldback": load_fold,
        "above_cold": above_cold,  # charging waits
        "below_foldback": below_fold,  # and TS stays under the TTDM threshold
        "bracket": (BQ_TS_COLD[2], BQ_TS_FOLDBACK_V[1])
        if above_cold and below_fold
        else None,
        # if the pin sources no more above 1.525 V than at 1.525 V, TS cannot pass this
        "ceiling": max(BQ_TS_FOLDBACK_V[1], BQ_TS_FOLDBACK_I[2] * r_max),
    }


def ts_short():
    """TS shorted to ground: the IC is disabled below the enable threshold."""
    return 0.0 < BQ_TS_ENABLE[0]


# --- USB input current --------------------------------------------------------


def led_current(v_supply, vf=LED_VF[0]):
    return max(0.0, (v_supply - vf) / (R_LED * (1 - R_TOL)))


def usb_input(r_iset=R_ISET, vbus=USB_C_VBUS_MAX):
    """Largest current the board takes from VBUS while it charges, by consumer, in A."""
    rp, tol = USB_RP_LEGACY
    return {
        "charge": charge_current(r_iset)[2],
        "charger": BQ_ICC,
        "led": led_current(vbus),
        "module": NRF_USB_VBUS["active"],
        "cable_pull_up": vbus / (rp * (1 - tol) + 5.1e3 * (1 - R_TOL)),
        "esd": ESD_LEAK,
    }


def usb_bypass():
    """Capacitance across VBUS, C3 behind R3 included.

    Returns (largest nominal sum in F, charge to 5.25 V in C).
    """
    total, charge = 0.0, 0.0
    for name in (C_VBUS_IN, C_VBUS_NRF):
        total += MLCC[name][0] * (1 + MLCC_TOL)
        cap = mlcc(name, 1 + MLCC_TOL)
        n = 525
        charge += sum(cap((i + 0.5) * 0.01) * 0.01 for i in range(n))
    return total, charge


# --- USB hot plug -------------------------------------------------------------


def mlcc(name, scale=1.0, constant=None):
    """Capacitance in F as a function of the voltage across the part."""
    nominal, table = MLCC[name]
    if constant is not None:
        value = nominal * scale * mlcc_ratio(name, constant)
        return lambda _v: value

    def cap(v):
        return nominal * scale * _bias(table, abs(v))

    return cap


def _bias(table, v):
    if v >= MLCC_BIAS_V[-1]:
        return table[-1]
    i = bisect_right(MLCC_BIAS_V, v) - 1
    span = MLCC_BIAS_V[i + 1] - MLCC_BIAS_V[i]
    return table[i] + (table[i + 1] - table[i]) * (v - MLCC_BIAS_V[i]) / span


def mlcc_ratio(name, v):
    return _bias(MLCC[name][1], v)


def mlcc_floor(name):
    """Scale for the lowest capacitance: tolerance, temperature and ageing together."""
    return (1 - MLCC_TOL) * MLCC_TEMP[name] * MLCC_AGING


def mlcc_effective(name, v, scale=1.0):
    return MLCC[name][0] * scale * mlcc_ratio(name, v)


def r_vbus():
    """(min, typ, max) of R3 in ohm."""
    return R_VBUS * (1 - R_VBUS_TOL), R_VBUS, R_VBUS * (1 + R_VBUS_TOL)


def hot_plug(vs, cable_h, cable_ohm, c_in, c_pin, r=R_VBUS, led=False):
    """Peak voltages (connector node, protected node) after a step of vs through a cable.

    c_in and c_pin are functions of voltage. With led the indicator branch
    loads the protected node, which only lowers the peak.
    """

    def rhs(_t, y):
        i, v, vn = y
        branch = (v - vn) / r
        load = led_current(vn) if led else 0.0
        return [
            (vs - cable_ohm * i - v) / cable_h,
            (i - branch) / c_in(v),
            (branch - load) / c_pin(vn),
        ]

    span = 60 * max(sqrt(cable_h * 1e-6), r * 5e-6)
    s = solve_ivp(rhs, [0, span], [0, 0, 0], max_step=span / 3000, rtol=1e-7, atol=1e-9)
    return float(s.y[1].max()), float(s.y[2].max())


CABLES = [(h * 1e-6, r) for h in (0.3, 1.0, 2.0) for r in (0.1, 0.25, 0.5)]


def hot_plug_worst(c_in, c_pin, vs=USB_C_VBUS_MAX, **kw):
    peaks = [hot_plug(vs, h, r, c_in, c_pin, **kw) for h, r in CABLES]
    return max(p[0] for p in peaks), max(p[1] for p in peaks)


def hot_plug_corner(r_nominal=R_VBUS, c_in=C_VBUS_IN, c_pin=C_VBUS_NRF):
    """Highest peaks (connector node, protected node) over the capacitor corners.

    R3 is at its lowest value. C1 takes its largest value with and without the
    bias curve, C3 its floor held for the whole transient and its typical curve.
    """
    r = r_nominal * (1 - R_VBUS_TOL)
    first = [mlcc(c_in, 1 + MLCC_TOL, constant=0.0), mlcc(c_in, 1 + MLCC_TOL)]
    second = [
        mlcc(c_pin, mlcc_floor(c_pin), constant=USB_C_VBUS_MAX),
        mlcc(c_pin),
    ]
    peaks = [hot_plug_worst(a, b, r=r) for a in first for b in second]
    return max(p[0] for p in peaks), max(p[1] for p in peaks)


def ring_energy(vs=USB_C_VBUS_MAX):
    """Energy in J that C1 holds at the supply voltage, at its largest nominal value.

    A scale to set beside the rated surge of U6 and nothing more. The connector
    node passes the supply voltage while the plug rings, so this is neither the
    most C1 stores during the transient nor a bound on what U6 absorbs.
    """
    c = MLCC[C_VBUS_IN][0] * (1 + MLCC_TOL)
    return 0.5 * c * vs * vs


def r_vbus_pulse(v_peak):
    """(peak power in W, energy in J) R3 takes when a plug charges C3 through it.

    The energy is that of charging C3 from a source that steps to v_peak, the
    highest voltage the connector node reaches, which is more than it gets.
    """
    c3 = MLCC[C_VBUS_NRF][0] * (1 + MLCC_TOL)
    return v_peak**2 / r_vbus()[0], 0.5 * c3 * v_peak**2


def vbus_at_module(v_port=USB_VBUS[0]):
    """Lowest voltage in V on the module's VBUS pin behind R3, LED lit."""
    current = NRF_USB_VBUS["active"] + led_current(v_port)
    return v_port - current * r_vbus()[2]


# --- reverse-connected cell ---------------------------------------------------
# Steady states only. What happens in the microseconds after a reversed cell
# touches the pads of a board that already has USB power depends on the gate
# capacitances and on the inductance of the leads. That is not modelled here and
# the circuit does not protect against it: see pcb/DESIGN.md.
#
# Nets: the BAT+ pad reaches BAT_F through the fuse. Q1 has its drain on BAT_F,
# its source on BAT_S and its gate on BAT_G, which R13 ties to ground. Q2 has its
# source on BAT_S, its drain on BAT_G and its gate on REV_DET, which R14 ties to
# BAT_S. Q3 has its gate on ground, its source on BAT_F and its drain on REV_DET.
# JP4 joins BAT_S to VBAT.


def reverse_detected(v_cell):
    """Whether a cell reversed at v_cell turns Q3 and Q2 on for every threshold.

    Q3 sees v_cell from gate to source. Q2 then sees at least v_cell less the
    drop that pulls VBAT below ground, from source to gate.
    """
    q3 = v_cell > NFET_VTH[2]
    q2 = v_cell + reverse_rail_dip(v_cell) > PFET_VTH[2]
    return q3 and q2


def reverse_steady_current(v_cell=CELL_V[1], usb=True, celsius=25, ground_path=None):
    """Design figure in A for the current through a reversed cell once the path is cut.

    The sum of the data-sheet limits of the parts and of one assumed leakage
    path. Every term flows out of the board into the BAT+ pad, which discharges
    the cell: R14 through Q3, the drain leakage of Q1, the gate leakage of the
    three FETs and the insulation of the board. No node of the board lies below
    the BAT+ pad, so nothing can flow the other way.

    Two inputs are assumptions and not limits. AOS gives the gate leakage at
    25 degC and VDS = 0 only, and the same figure is used at 55 degC. The board
    counts as a single path of BOARD_INSULATION across the full voltage.
    ground_path adds a second path in ohm from ground to the negative nets,
    which carries the cell voltage: the guard and ground both leaking into
    REV_DET. The pass values of the bring-up procedure are REVERSE_PASS, looser
    than this figure.
    """
    across = (BQ_VREG[2] if usb else 0.0) + v_cell
    return (
        across / spread(R_DETECT, drift_at(celsius))[0]
        + PFET_IDSS[celsius]
        + 2 * PFET_IGSS
        + NFET_IGSS
        + across / BOARD_INSULATION
        + (v_cell / ground_path if ground_path else 0.0)
    )


def reverse_rail_dip(v_cell=CELL_V[1], celsius=55):
    """Lowest BAT_S in V with a reversed cell and nothing else feeding it.

    This is VBAT with JP4 closed and no USB, and the cell side of JP4 while it
    is open. R14, the leakage of Q1 and two gates draw their current from
    ground through R13 and Q2, so the node sits that drop below ground.
    """
    drift = drift_at(celsius)
    current = (
        v_cell / spread(R_DETECT, drift)[0]
        + PFET_IDSS[celsius]
        + 2 * PFET_IGSS
        + v_cell / BOARD_INSULATION
    )
    return -current * spread(R_GATE, drift)[2]


def reverse_stress(v_cell=CELL_V[1]):
    """Largest steady voltages in V across the three FETs with a reversed cell and USB."""
    across = BQ_VREG[2] + v_cell
    return {"pass_vds": across, "helper_vgs": across, "detector_vgs": v_cell}


def detect_leak_drop(r_detect=R_DETECT, v_bat=BQ_VREG[2]):
    """Largest voltage in V by which leakage pulls REV_DET below BAT_S in normal use.

    The gate of Q2 leaks to its drain and the drain of Q3 to its gate, both at
    ground, and the board leaks from REV_DET to ground. Q2 must stay off, so
    this has to remain below its lowest threshold. The gate figures are
    25 degC limits: AOS gives none for other temperatures.
    """
    leak = PFET_IGSS + NFET_IGSS + v_bat / BOARD_INSULATION
    return leak * spread(r_detect)[2]


def detect_leak_limit(r_detect=R_DETECT, v_bat=BQ_VREG[2]):
    """Insulation in ohm from REV_DET to ground at which Q2 would start to conduct.

    A plain estimate: the leakage that pulls REV_DET down by the lowest
    threshold of Q2, with the two gate limits of detect_leak_drop and without
    the body diode of Q3. BOARD_INSULATION is the condition the layout and the
    acceptance test keep, several times above this.
    """
    vth = PFET_VTH[0]
    return (v_bat - vth) / (vth / spread(r_detect)[2] - PFET_IGSS - NFET_IGSS)


def polarity_check(v_cell, backwards, celsius=25):
    """What a meter reads against ground before JP4 is closed, in V.

    Returns (BAT+ pad, cell side of JP4). With the cell the right way round Q1
    conducts and both read the cell voltage. Backwards, the pad reads the
    negative cell voltage and the path is cut, so the jumper reads the small
    drop across R13.
    """
    if backwards:
        return -v_cell, reverse_rail_dip(v_cell, celsius)
    return v_cell, v_cell


def gate_on_ground():
    """The earlier circuit with USB present: gate of Q1 on ground, no Q2 or Q3.

    The charger sources current into a low output. VBAT rises to the threshold
    of Q1 and the FET then passes that current through the reversed cell.
    Returns (highest VBAT in V at which Q1 conducts, lowest such current in A).
    """
    low = min(BQ_SHORT_SOURCE[0], BQ_PRECHARGE[0] * charge_current()[0])
    return PFET_VTH[2], low


# nominal capacitance from VBAT to ground with JP3 and JP4 closed: C2, C4 and C5
C_VBAT_NOMINAL = (2.2e-6, 0.1e-6, 1.0e-6)


def hot_attach_c2_charge(v_cell=CELL_V[1]):
    """Charge in C the output capacitor can hold against a reversed cell.

    Only the share of C2. The charge that crosses the cell when a reversed cell
    touches a board with USB power also depends on C4, C5, the charger and the
    FETs, which this file does not model, so this is not a bound on the total.
    pcb/DESIGN.md quotes a reviewer's transient calculation as an example.
    """
    return MLCC[C_OUT][0] * (1 + MLCC_TOL) * (BQ_VREG[2] + v_cell)


def an171_latch(v_bat=BQ_VREG[0], r_pull=PCM_PULL[0], r_bleed=1e6):
    """Gate drive in V of the helper FET in ADI AN-171 figure 7 while the path is off.

    There the helper's gate is the cell side. With a pack whose protection has
    opened, the pack pulls that node low through r_pull and only the bleed
    resistor lifts it. If the result exceeds the helper's threshold the path
    stays off although the cell is the right way round.
    """
    return v_bat * r_bleed / (r_pull + r_bleed)


# --- enable input and switch-off ----------------------------------------------


def enable_levels(vbat, r_en=R_EN, leak=SIP_EN_LEAK[5.5]):
    """EN voltage with the Hall output high and low, worst case, in V."""
    up, down = spread(R_HALL)[2], spread(r_en)[0]
    high = (vbat - HALL_VOH_DROP) * down / (down + up) - leak * parallel(up, down)
    up, down = spread(R_HALL)[0], spread(r_en)[2]
    low = HALL_VOL * down / (down + up) + leak * parallel(up, down)
    return high, low


def enable_floating(r_en=R_EN, leak=SIP_EN_LEAK[5.5]):
    """EN voltage while the slide switch touches neither throw, in V."""
    return leak * spread(r_en)[2]


def enable_current(vbat, r_en=R_EN):
    """Current through the EN pull-down while the board is on, in A."""
    return vbat / (R_HALL + r_en)


def brownout_time(load_a, c_farad, vdd=LDO_VOUT[2]):
    """Longest time in s from the load switch opening until the SoC is held in reset."""
    return c_farad * (vdd - NRF_VBOR_ON[0]) / load_a


def undefined_supply_time(load_a, c_farad):
    """Time in s VDD spends between the operating minimum and the lowest brown-out level.

    Nordic guarantees operation down to 1.7 V and reset below 1.57 V. In
    between the SoC may run or be in reset.
    """
    return c_farad * (NRF_VDD_OP[0] - NRF_VBOR_ON[0]) / load_a


def rail_capacitance():
    """(min, max) capacitance in F on VSW and VDD together, without the module's own."""
    names = ["CL10A105KB8NNNC", "CL10A105KB8NNNC", "CL10A106KP8NNNC"]  # C6, C7, C8
    low = sum(mlcc_effective(n, LDO_VOUT[1], mlcc_floor(n)) for n in names)
    high = sum(MLCC[n][0] * (1 + MLCC_TOL) for n in names)
    return low, high


# --- battery divider, analogue input and SWD ----------------------------------


def divider(vbat, top=R_TOP, bottom=R_BOTTOM):
    """(min, typ, max) voltage at the ADC pin."""
    t, b = spread(top), spread(bottom)
    ratios = [b[i] / (b[i] + t[2 - i]) for i in range(3)]
    return tuple(vbat * k for k in ratios)


def adc_step(top=R_TOP, bottom=R_BOTTOM, gain=1 / 6, bits=12):
    """Battery voltage in V that one ADC count stands for."""
    return NRF_SAADC_REF / gain / 2**bits * (top + bottom) / bottom


def swd_levels(probe=(3.3, 0.05)):
    """Probe high level against VDD for a fixed 3.3 V probe.

    Returns the largest excess of the probe over VDD in V while the regulator
    is in regulation, an estimate of the cell voltage needed for that (the
    drop-out figure is a 25 degC value), and the current in A through a series
    resistor when the board has no supply. That current is limited, not safe:
    VDD + 0.3 V is exceeded on the pin whatever the resistor.
    """
    v_probe = probe[0] * (1 + probe[1])
    excess = v_probe - LDO_VOUT[0]
    path = SIP_RON[3.0] + FUSE_COLD_R + PFET_RON[2.5]
    v_cell_estimate = LDO_VOUT[0] + LDO_DROPOUT_30MA[1] + 0.030 * path
    fault = v_probe / (R_SWD * (1 - R_TOL))
    return excess, v_cell_estimate, fault


def ldo_dropout(load_a):
    """Dropout scaled from the 30 mA figure. An estimate: Torex gives one point at 25 degC."""
    return LDO_DROPOUT_30MA[1] * load_a / 0.030


# --- crystal ------------------------------------------------------------------


def crystal_load(c_pcb, c_shunt=C_XTAL):
    return (c_shunt + NRF_XL_PIN_C + c_pcb) / 2


def crystal_pull_ppm(cl):
    """Frequency offset from the nominal load, in ppm."""
    c0, c1, nominal = XTAL["c0"], XTAL["c1"], XTAL["cl"]
    return 1e6 * c1 / 2 * (1 / (c0 + cl) - 1 / (c0 + nominal))


def crystal_error_ppm():
    """(most negative, most positive) frequency error over tolerance, age and temperature."""
    loads = [
        crystal_load(pcb, C_XTAL * (1 + s * C_XTAL_TOL))
        for pcb in (0.5e-12, 2.5e-12)
        for s in (-1, 1)
    ]
    pull = [crystal_pull_ppm(x) for x in loads]
    fixed = XTAL_TOL_PPM + XTAL_AGE_PPM
    coldest = max(
        abs(t - turn)
        for t in TEMP_RANGE
        for turn in (XTAL_TURNOVER[0], XTAL_TURNOVER[2])
    )
    return min(pull) - fixed - XTAL_PARABOLA * coldest**2, max(pull) + fixed


def inrush_i2t(c, v, r):
    """I^2 t of charging c to v through r: the energy lost in r, divided by r."""
    return 0.5 * c * v * v / r


# --- power budget, same assumptions as cad/test_step1_budget.py -------------
ZMK_CENTRAL = 490 + 23 + 380 * 0.02  # uA at 3.3 V
ZMK_PERIPHERAL = 20 + 365 * 0.02
# Hall, charger, pack protection and load switch. Step 1 counted 0.01 uA for the
# load switch where Vishay gives 0.01 nA. The sum changes in the third decimal.
OFF_UA = 1.6 + 1 + 3 + SIP_OFF_TYP * 1e6
USE_H, CLOSED_H, USABLE, SELF_DISCHARGE = 3, 21, 0.85, 0.05
K32_PPM = 150  # CONFIG_CLOCK_CONTROL_NRF_K32SRC_150PPM in the board defconfig


def board_on_ua(vbat=3.7, r_en=R_EN, top=R_TOP, bottom=R_BOTTOM):
    """Always-on parts plus the divider, EN pull-down and LDO while open, in uA."""
    return (
        LDO_IQ[0] * 1e6
        + 1.6
        + 1e6 * vbat / (top + bottom)
        + 1
        + 3
        + 0.1
        + 1e6 * enable_current(vbat, r_en)
    )


def closed_board_ua():
    """Board current with the load switch off, in uA: (typical, sum of data-sheet limits).

    The limits are quoted at 3 V, 3.3 V or 30 V, not at one common condition, so
    the sum is a ceiling for planning and not a guaranteed value.
    """
    typical = HALL_ICC["3V"][0] + BQ_IOUT_PDWN + SIP_OFF_TYP
    limit = (
        HALL_ICC["3V"][1]
        + BQ_IOUT_PDWN
        + 2 * SIP_OFF["5V"]
        + PFET_IDSS[25]  # Q2, from BAT_S to BAT_G and on through R13
        + 2 * PFET_IGSS  # the gates of Q1 and Q2
        + NFET_IGSS  # the gate of Q3
    )
    return typical * 1e6, limit * 1e6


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
    radio = (ZMK_CENTRAL if central else ZMK_PERIPHERAL) + sleep_clock_ua(K32_PPM)
    board = board_on_ua(vbat)
    if option == "ldo":
        return radio + board
    # no XC6206 and no divider (VDDH is measured inside the SoC), REG0 adds its own
    board -= LDO_IQ[0] * 1e6 + 1e6 * vbat / (R_TOP + R_BOTTOM)
    board += (NRF_SLEEP_HV - NRF_SLEEP_NV) * 1e6
    return radio * supply_options(vbat)[option] + board


def sleep_clock_ua(ppm, interval_s=0.2325, reference=20.0):
    """Receive current in uA a peripheral adds when both ends declare ppm instead of reference."""

    def window(ppm_each):
        return 2 * 2 * ppm_each * 1e-6 * interval_s  # both sides, both edges

    return 1e6 * (window(ppm) - window(reference)) * NRF_RX_DCDC / interval_s


def lfrc_penalty_ua():
    """Extra average current of a peripheral on the internal RC oscillator, in uA."""
    return sleep_clock_ua(NRF_LFRC_PPM) + (NRF_I_LFRC - NRF_I_LFXO) * 1e6
