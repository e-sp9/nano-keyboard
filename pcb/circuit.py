# SPDX-License-Identifier: MIT
"""Worst-case numbers for the nano v2 wired circuit.

Every constant names the manufacturer document it was read from.
pcb/test_circuit.py asserts the margins and pcb/DESIGN.md quotes the results.
Values marked "assumed" are deliberate over-estimates, not data sheet limits.

    python pcb/circuit.py
"""

import tomllib
from itertools import pairwise
from math import inf, log
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MATRIX = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())["matrix"]

# --- USB 2.0 specification, 7.2 and USB Type-C specification, 4.4 ------------
VBUS_MAX = 5.5  # V at the source, Type-C table 4-2
VBUS_MIN = 4.0  # V, lowest VBUS a sink must accept below 3 A, Type-C table 4-2
USB_UNIT_LOAD = 0.100  # A until configured, USB 2.0 table 7-7
USB_BYPASS = (1e-6, 10e-6)  # F seen on VBUS, USB 2.0 table 7-7

# --- TI TLV767, SBVS264 ------------------------------------------------------
LDO_VIN_ABS = 18.0  # V, 6.1
LDO_VIN = (2.5, 16.0)  # V, 6.3
LDO_CIN_MIN = 1.0e-6  # F, 6.3
LDO_COUT_MIN = 0.5e-6  # F effective, 6.3
LDO_ACCURACY = 0.01  # VIN 3.0 V or more, 1 mA to 1 A, 6.5
LDO_RDSON = 1.4  # ohm: 1.4 V maximum dropout at 1 A, DRV package, 6.5
LDO_THETA_JA = 77.7  # K/W, DRV package, 6.4
LDO_SOFT_START = 500e-6  # s typical, p.1

# --- Raspberry Pi RP2040 data sheet, 5.5.3 and 5.6 ---------------------------
VIH, VIL = 2.0, 0.8  # V at IOVDD = 3.3 V, table 646
IOVDD_ABS = 3.63  # V, table 643
RPD = (50e3, 80e3)  # ohm, pull-down, table 646
I_PIN_LEAK = 1e-6  # A, table 646
# Largest average currents in A, table 658. DVDD is the busiest row, measured
# with a 48 MHz system clock. The firmware runs at 125 MHz, so all of it is
# scaled, the leakage that does not grow with the clock included. The other two
# belong to the USB drive of the boot ROM
CLOCK_MHZ, MEASURED_MHZ = 125, 48
RP2040_LOAD = {
    "DVDD": 16.6e-3 * CLOCK_MHZ / MEASURED_MHZ,
    "IOVDD": 4.3e-3,
    "USB_VDD": 2.0e-3,
}
VREG_LIMIT = 100e-3  # A, on-chip regulator, table 193
BOOTSEL_LOAD = (14.7 + 4.3 + 2.0) * 1e-3  # A, table 658, waiting for a UF2
FLASH_WRITE = 25e-3  # A maximum, W25Q16JV Rev. G 10.4
VOL_DRIVE = (0.5, 4e-3)  # V at A, table 646 with the 4 mA drive setting

# --- 1N4148WS, JCET ----------------------------------------------------------
DIODE_VF = 0.715  # V maximum at 1 mA. The scan current is below 0.1 mA
DIODE_LEAK = 25e-9  # A maximum at 20 V
DIODE_CT = 2e-12  # F maximum at 0 V

# --- resettable fuse SMD0805B050TF, Brightking -------------------------------
PTC_R = (0.15, 0.85)  # ohm, lowest as delivered and highest after a trip
PTC_HOLD, PTC_TRIP, PTC_VMAX = 0.5, 1.0, 6.0

# --- SRV05-4-P-T7, ProTek ----------------------------------------------------
TVS_VRWM, TVS_VBR = 5.0, 6.0  # V

# --- Samsung CL21B105KBFNNN, 1 uF 50 V X7R 0805, DC bias graph -----------------
# (V, share of the capacitance at 0 V), read from the numbers behind the graph
X7R_1U_50V = (
    (0.0, 1.0000),
    (1.0, 1.0074),
    (2.23, 1.0074),
    (3.15, 0.9995),
    (4.19, 0.9868),
    (5.0, 0.9753),
    (6.01, 0.9596),
    (7.28, 0.9385),
    (8.0, 0.9261),
    (9.34, 0.9027),
    (10.9, 0.8738),
    (13.19, 0.8304),
    (16.0, 0.7772),
    (19.34, 0.7125),
    (23.09, 0.6406),
)
# CL10A105KB8NNN, 1 uF 50 V X5R 0603, kept to show why it was not chosen
X5R_1U_50V = (
    (0.0, 1.0000),
    (1.0, 0.9938),
    (2.2, 0.9201),
    (3.0, 0.8451),
    (3.8, 0.7670),
    (5.0, 0.6557),
    (6.01, 0.5728),
    (7.28, 0.4857),
    (8.59, 0.4078),
    (10.9, 0.3229),
    (13.19, 0.2581),
    (16.0, 0.1999),
    (19.34, 0.1592),
    (23.09, 0.1284),
)
VBUS_CAPS = 2  # C1 and C2
C_TOLERANCE = 0.10
C_10U_AT_3V3 = 0.44  # CL10A106KP8NNN, share left at 3.3 V
C_1U_AT_1V1 = 0.966  # CL05A105KA5NQN, share left at 1.1 V

# --- matrix and ribbon -------------------------------------------------------
R_SERIES = 1000.0  # ohm, R11 to R20 in every ribbon line
C_ROW = 120e-12  # F, assumed: 12 diodes (24 pF), 0.3 m of trace, pin and ribbon
C_ROW_MIN = 60e-12  # F, assumed lower bound, the worse case for coupling
RIBBON_LENGTH = 0.15  # m, longer than any core of the CAD model
C_COUPLING = 0.7e-10 * RIBBON_LENGTH  # F, assumed 0.7 pF/cm to the next core

# --- JLCPCB flexible board capability, single layer, 18 um copper ------------
FLEX_EDGE = 0.30  # mm, copper to outline or slot
FLEX_TRACE = 0.0889  # mm, 3.5 mil trace and space


def share(curve, v):
    """Linear interpolation of a capacitance curve."""
    for (v0, c0), (v1, c1) in pairwise(curve):
        if v0 <= v <= v1:
            return c0 + (c1 - c0) * (v - v0) / (v1 - v0)
    raise ValueError(v)


def hot_plug_peak(curve, source=VBUS_MAX, step=1e-3):
    """Highest voltage a capacitor can reach through a lossless cable.

    The inductor current is zero again when the source has delivered as much
    energy as the capacitor holds: integral of (source - v) C(v) dv = 0. The
    inductance and the size of the capacitor cancel out. Any resistance, the
    fuse and the clamp included, only lowers the result.
    """
    energy, v = 0.0, 0.0
    while v < curve[-1][0] - step:
        mid = v + step / 2
        energy += (source - mid) * share(curve, mid) * step
        v += step
        if v > source and energy <= 0:
            return v
    return inf


def vbus_capacitance():
    """Smallest and largest capacitance on VBUS over tolerance and bias."""
    total = VBUS_CAPS * 1e-6
    high = max(c for _, c in X7R_1U_50V)
    return (
        total * (1 - C_TOLERANCE) * share(X7R_1U_50V, VBUS_MAX),
        total * (1 + C_TOLERANCE) * high,
    )


def supply():
    load = sum(RP2040_LOAD.values()) + FLASH_WRITE
    lowest = VBUS_MIN - load * PTC_R[1]
    return {
        "load": load,
        "ldo_in_min": lowest,
        "headroom": lowest - 3.3 * (1 + LDO_ACCURACY) - load * LDO_RDSON,
        "out": (3.3 * (1 - LDO_ACCURACY), 3.3 * (1 + LDO_ACCURACY)),
        "rise": (VBUS_MAX - 3.3 * (1 - LDO_ACCURACY)) * load * LDO_THETA_JA,
        "cout": 10e-6 * (1 - C_TOLERANCE) * C_10U_AT_3V3,
    }


def matrix():
    """Row levels and times, for a key on the left half unless noted."""
    vdd_min, vdd_max = supply()["out"]
    out = VOL_DRIVE[0] / VOL_DRIVE[1]  # output resistance of a driving pin
    series = out + 2 * R_SERIES  # column line and row line
    high = (vdd_min - DIODE_VF) * RPD[0] / (RPD[0] + series)
    high_max = vdd_max * RPD[1] / (RPD[1] + series)
    idle = (I_PIN_LEAK + 12 * DIODE_LEAK) * RPD[1]
    source = series * RPD[0] / (series + RPD[0])
    return {
        "high": high,
        "idle": idle,
        "rise": source * 2 * C_ROW * log(high / (high - VIH)),
        "fall": RPD[1] * C_ROW * log(high_max / (VIL - idle)),
        "coupled": vdd_max * C_COUPLING / (C_COUPLING + C_ROW_MIN) + idle,
        "scan": MATRIX["cols"]
        * (MATRIX["settle_us"] + MATRIX["before_read_us"])
        * 1e-6,
    }


def strand(cores=2, edge=FLEX_EDGE, trace=FLEX_TRACE):
    """Narrowest ribbon strand that holds this many cores, in mm."""
    return 2 * edge + (2 * cores - 1) * trace


def strand_edge(width, cores=2, trace=FLEX_TRACE):
    """Copper to slit distance left in a strand of this width, in mm."""
    return (width - (2 * cores - 1) * trace) / 2


# Pierce start-up: the gain needed grows with ESR * (C0 + CL)^2.
def crystal(esr, c0, cl):
    return esr * (c0 + cl) ** 2


# Raspberry Pi's recommended ABM8-272-T3 against the adopted TX322512M4DBDE2T
CRYSTALS = {"ABM8-272-T3": (50, 3, 10), "TX322512M4DBDE2T": (60, 5, 10)}


def main():
    print(f"hot plug, 2x CL21B105KBFNNN  {hot_plug_peak(X7R_1U_50V):.1f} V")
    print(f"hot plug, CL10A105KB8NNN     {hot_plug_peak(X5R_1U_50V):.1f} V")
    print(
        "VBUS capacitance  {:.2f} to {:.2f} uF".format(
            *(c * 1e6 for c in vbus_capacitance())
        )
    )
    for name, d in (("supply", supply()), ("matrix", matrix())):
        for k, v in d.items():
            print(f"{name:7} {k:11} {v}")
    a, b = (crystal(*CRYSTALS[k]) for k in ("TX322512M4DBDE2T", "ABM8-272-T3"))
    print(f"crystal gain ratio {a / b:.2f}")
    print(
        f"strand needed {strand():.3f} mm, edge left at 0.80 {strand_edge(0.80):.3f} mm"
    )


if __name__ == "__main__":
    main()
