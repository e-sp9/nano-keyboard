"""Reproduce the first-order engineering estimates in hardware-architecture.md."""

from math import hypot, pi

import pytest
from step1_architecture import FLOOR, KEY, PCB, TRAVEL, Stack

# µA, ZMK Power Profiler baseline plus estimated board currents.
ON = 1 + 1.6 + 1.5 + 1 + 3 + 0.1  # LDO, Hall, divider, charger, PCM, load switch
OFF = 1.6 + 1 + 3 + 0.01
CENTRAL = 490 + 23 + 380 * 0.02 + ON
PERIPHERAL = 20 + 365 * 0.02 + ON


def interval(capacity, active):
    daily_mah = (3 * active + 21 * OFF) / 1000 + capacity * 0.05 / 30
    return capacity * 0.85 / daily_mah


@pytest.mark.parametrize(
    "capacity,left,right", [(210, 87, 311), (240, 97, 327), (550, 178, 410)]
)
def test_battery_estimates(capacity, left, right):
    assert (round(CENTRAL), round(PERIPHERAL), round(OFF, 1)) == (529, 36, 5.6)
    assert round(interval(capacity, CENTRAL)) == left
    assert round(interval(capacity, PERIPHERAL)) == right


def test_charge_current_range():
    # Typical current alone would understate the limit required of the pack.
    minimum, typical, maximum = (1000 * k / 5100 for k in (490, 540, 590))
    assert (round(minimum), round(typical), round(maximum)) == (96, 106, 116)
    assert maximum > 210 * 0.5


def test_pcb_choice():
    def deflection(t):
        rigidity = 22000 * t**3 / (12 * (1 - 0.15**2))
        return 0.0147 * 5 * 51**2 / rigidity

    assert deflection(0.8) == pytest.approx(0.20, abs=0.005)
    assert deflection(PCB) == pytest.approx(0.10, abs=0.005)
    assert PCB - 0.1 - (0.6 + 0.1) == pytest.approx(0.2)
    assert KEY - TRAVEL - 2.25 == pytest.approx(0.079)
    assert KEY - TRAVEL - 0.2 - 2.25 < 0


@pytest.mark.parametrize("cell", [2, 3])
def test_stack_and_hall(cell):
    s = Stack(cell)
    assert s.base - FLOOR - cell - 0.05 - 0.10 == pytest.approx(0.37)
    assert s.base - FLOOR - 2.36 == pytest.approx(cell - 1.84)
    # N52 nominal remanence, ideal cylinder. Does not model nearby metal.
    r, t, br = 2, 2, 1430
    gap = s.h + 0.5 - (s.base - 0.6)
    field = br / 2 * ((gap + t) / hypot(gap + t, r) - gap / hypot(gap, r))
    stray = br * (pi * r * r * t) / (4 * pi * 24**3)
    assert field > 4.8
    assert stray < 0.5
