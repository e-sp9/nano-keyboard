"""Reproduce the first-order engineering estimates in hardware-architecture.md."""

from math import dist, hypot, pi

import pytest
from step1_architecture import FLOOR, KEY, PCB, POLES, TRAVEL, Stack, assembly, opposite

# µA, ZMK Power Profiler baseline plus estimated board currents.
ON = 1 + 1.6 + 1.5 + 1 + 3 + 0.1  # LDO, Hall, divider, charger, PCM, load switch
OFF = 1.6 + 1 + 3 + 0.01
SERIES, PULLDOWN = 10e3, 2.2e6
ON += 3.7e6 / (SERIES + PULLDOWN)
CENTRAL = 490 + 23 + 380 * 0.02 + ON
PERIPHERAL = 20 + 365 * 0.02 + ON


def interval(capacity, active):
    daily_mah = (3 * active + 21 * OFF) / 1000 + capacity * 0.05 / 30
    return capacity * 0.85 / daily_mah


@pytest.mark.parametrize(
    "capacity,left,right", [(210, 87, 308), (240, 97, 324), (550, 178, 408)]
)
def test_battery_estimates(capacity, left, right):
    assert (round(CENTRAL), round(PERIPHERAL), round(OFF, 1)) == (530, 37, 5.6)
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
    p = assembly(s)

    def centre(solid):
        b = solid.bounding_box()
        return tuple((b[i] + b[i + 3]) / 2 for i in range(3))

    sensor = (*centre(p["Hall"])[:2], s.base - 0.6)
    # Ideal N52 cylinder normal to the sensor. Gap to the nearest face.
    trigger = p["trigger"].bounding_box()
    r, t, br = (trigger[3] - trigger[0]) / 2, trigger[5] - trigger[2], 1430
    gap = 2 * s.h - trigger[5] - sensor[2]
    field = br / 2 * ((gap + t) / hypot(gap + t, r) - gap / hypot(gap, r))
    assert field > 4.8

    # Flat keyboard. Sum maximum dipole magnitudes, allowing no cancellation
    # between retaining pairs or with the two triggers. Round volumes up
    # from the polygonal mesh to the full nominal cylinders.
    def bound(magnet, vol):
        return 2 * br * vol / (4 * pi * dist(sensor, centre(magnet)) ** 3)

    retention = sum(
        bound(magnet, pi) for k in POLES for magnet in (p[k], opposite(p[k]))
    )
    triggers = sum(
        bound(magnet, pi * r * r * t)
        for magnet in (p["trigger"], opposite(p["trigger"]))
    )
    earth = 0.065
    assert field == pytest.approx(7.49, abs=0.005)
    assert retention == pytest.approx(0.020, abs=0.001)
    assert triggers == pytest.approx(0.221, abs=0.001)
    assert retention + triggers + earth < 0.5  # FA minimum release threshold


def test_hall_enable():
    # VBAT-domain levels. DRV5032FA VOH and VOL at 1 mA, SiP32431 VIH
    # and VIL. Allow 1% resistor variation on each side of the divider.
    high = (2.7 - 0.35) * (0.99 * PULLDOWN) / (0.99 * PULLDOWN + 1.01 * SERIES)
    assert high > 1.8
    low = 0.30 * (1.01 * PULLDOWN) / (1.01 * PULLDOWN + 0.99 * SERIES)
    assert low < 0.6
    assert 4.2 / (SERIES * 0.99) < 1e-3  # both throws touching during slide
