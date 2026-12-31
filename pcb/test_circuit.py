# SPDX-License-Identifier: MIT
"""Margins of the worst-case numbers in circuit.py, and their part values."""

import tomllib

import circuit as c
import pytest
from netlist import ROOT, load

N = load()
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())


def value(ref):
    return N.comps[ref]["value"]


def test_hot_plug_stays_below_the_regulator_limits():
    peak = c.hot_plug_peak(c.X7R_1U_50V)
    assert peak == pytest.approx(11.3, abs=0.1)
    assert peak < c.LDO_VIN[1] < c.LDO_VIN_ABS  # 16 V recommended, 18 V absolute
    # a constant capacitor doubles the source, which checks the integral
    assert c.hot_plug_peak(((0, 1.0), (30, 1.0)), 5.5) == pytest.approx(11.0, abs=0.01)
    # the X5R 0603 of the same value would leave only 1 V to the 16 V limit
    assert c.hot_plug_peak(c.X5R_1U_50V) == pytest.approx(15.0, abs=0.1)
    # C1 and C2 are the parts the proof is about
    for ref in ("C1", "C2"):
        assert N.comps[ref]["MPN"].startswith("CL21B105KBFNNN")
        assert N.net(ref, 1) == "VBUS_F" == N.net("U3", 6) == N.net("U3", 4)


def test_vbus_capacitance_meets_usb_and_the_regulator():
    low, high = c.vbus_capacitance()
    assert c.USB_BYPASS[0] <= low < high <= c.USB_BYPASS[1]
    assert low >= c.LDO_CIN_MIN
    on_vbus = {r for net in ("VBUS", "VBUS_F") for r, _ in N.on(net)}
    assert {r for r in on_vbus if r.startswith("C")} == {"C1", "C2"}


def test_supply():
    s = c.supply()
    assert s["load"] == pytest.approx(0.0745, abs=1e-4) and s["load"] < c.USB_UNIT_LOAD
    assert c.RP2040_LOAD["DVDD"] < c.VREG_LIMIT / 2
    assert s["headroom"] > 0.45  # V left above the dropout at the lowest VBUS
    assert s["out"][1] < c.IOVDD_ABS
    assert 3.0 <= s["out"][0]  # W25Q16JV at 133 MHz, 10.2
    assert s["rise"] < 15  # K
    assert s["cout"] >= c.LDO_COUT_MIN
    # the fuse carries the load for ever and opens on a short
    assert s["load"] * 5 < c.PTC_HOLD < c.PTC_TRIP
    assert c.PTC_VMAX >= c.VBUS_MAX
    # the clamp does not conduct at the highest legal VBUS
    assert c.TVS_VBR > c.VBUS_MAX > c.TVS_VRWM


def test_matrix_levels_and_timing():
    m = c.matrix()
    assert m["high"] > c.VIH + 0.4
    assert m["idle"] < c.VIL / 4
    assert m["rise"] < c.MATRIX["before_read_us"] * 1e-6 / 2
    assert m["fall"] < c.MATRIX["settle_us"] * 1e-6
    assert m["coupled"] < c.VIL
    assert m["scan"] < 1e-3  # ZMK scans once per ms while a key is down
    # the numbers belong to the parts on the board
    assert value("D1") == "1N4148WS"
    assert {value(f"R{i}") for i in range(11, 21)} == {"1k"}


def test_usb_series_resistance():
    """Hardware design with RP2040, USB: 27 ohm in each line."""
    for a, b in (("R3", "R5"), ("R4", "R6")):
        assert float(value(a)) + float(value(b)) == pytest.approx(27, abs=0.27)


def test_crystal_margin_is_recorded():
    adopted, reference = (
        c.crystal(*c.CRYSTALS[k]) for k in ("TX322512M4DBDE2T", "ABM8-272-T3")
    )
    # more gain needed than the reference, hence the longer start-up delay
    # (nano_rp2040_zmk.dts) and the check in BRINGUP.md
    assert 1 < adopted / reference < 2
    # two 15 pF in series, plus 2.5 pF of stray, make the 10 pF of the crystal
    assert value("C16") == value("C17") == "15p"
    assert 15 / 2 + 2.5 == c.CRYSTALS["TX322512M4DBDE2T"][2]
