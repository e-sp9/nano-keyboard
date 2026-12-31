# SPDX-License-Identifier: MIT
"""Factory parts against the room under the board of cad/v2_architecture.py."""

import tomllib

import landpattern as lp
import pytest
import v2_architecture as v
from netlist import ROOT, load

N = load()
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
S = v.Spec()
ROOM = S.base - v.FLOOR


def test_room_under_the_board():
    assert pytest.approx(1.76) == ROOM
    # the raised floor over the USB label leaves 0.20 less
    assert ROOM - v.LABEL == pytest.approx(1.56)


@pytest.mark.parametrize(
    "part", [k for k, d in PARTS.items() if d["assembly"] == "PCBA" and k != "J1"]
)
def test_every_factory_part_fits(part):
    height = PARTS[part]["height"] + 0.10  # solder and board bow
    assert height <= ROOM - v.LABEL, part


def test_mcu_is_within_the_height_the_model_reserves():
    assert PARTS["U1"]["height"] <= 1.0
    assert PARTS["J_FPC"]["height"] == v.ZIF_H == 1.0


def test_connector_fits_the_envelope_of_the_model():
    """Body and pads of FH34SRJ inside the 8.8 x 4.5 box, mouth on its line."""
    fp = PARTS["J_FPC"]["footprint"]
    origin = v.STEM_X, v.ZIF_Y - 1.8
    x0, y0, _, x1, y1, _ = v.zif(S).bounding_box()
    for p in lp.pads(fp):
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = lp.place(
                    (p.x + sx * p.w / 2, p.y + sy * p.h / 2), origin, 180, back=True
                )
                assert x0 <= x <= x1 and y0 <= y <= y1, p


def test_switches_are_the_only_parts_on_top():
    """Everything the factory mounts is under the board; the 48 switches are
    soldered by hand afterwards."""
    hand = {r for r, c in N.comps.items() if c["Assembly"] == "HAND"}
    assert hand == {r for r in N.comps if r.startswith("SW")} and len(hand) == 48
    # the connector is an SMD part on the back too: its shell sits in the cut-out
    assert N.comps["J1"]["Assembly"] == "PCBA"
