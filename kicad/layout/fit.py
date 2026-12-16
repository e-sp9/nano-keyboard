# SPDX-License-Identifier: MIT
"""Load the substrate and substitute the actual placement in both case models."""

from pathlib import Path

import step1_architecture as a
import step2_check as check
from layout_check import clearance, fitted
from OCP.Bnd import Bnd_Box
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepBuilderAPI import BRepBuilderAPI_GTransform
from OCP.gp import gp_GTrsf
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer


def finished(src, dst):
    # KiCad's board-only shape ends at the inside faces of the external foil.
    reader = STEPControl_Reader()
    assert reader.ReadFile(str(src)) == IFSelect_RetDone and reader.TransferRoots()
    body = reader.OneShape()
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(body, box, False, False)
    lo, hi = box.CornerMin().Z(), box.CornerMax().Z()
    assert abs(lo) < 1e-6 and abs(hi - (2 * 0.0994 + 0.7000 + 2 * 0.0152)) < 1e-6, (
        lo,
        hi,
    )
    tr = gp_GTrsf()
    tr.SetValue(3, 3, a.PCB / (hi - lo))
    out = STEPControl_Writer()
    out.Transfer(BRepBuilderAPI_GTransform(body, tr, True).Shape(), STEPControl_AsIs)
    assert out.Write(str(dst)) == IFSelect_RetDone


def verify(path, s, f=None):
    board = check.bare_board(path, (0, 0, s.base))
    check.check_height(board, s)
    replace = set(a.electronics(s)) - {"liner", "insulation", "pack", "SWD"}
    parts = fitted(s)
    for travel in (0, 0.9, a.TRAVEL):
        if f:
            p = check.t.assembly(f, travel)
            pins = check.t.pins(f)
        else:
            p = a.assembly(s, travel)
            pins = a.pins(s)
        for key in replace:
            p.pop(key)
        p.update(parts, main=board)
        collisions = list(a.overlaps(p | {"pins": pins}))
        assert not collisions, (travel, collisions)
        if f:
            check.clearance(f, p)
        if f and not travel:
            check.service(p)
    print(
        "printed" if f else "nominal",
        s.base,
        "no interference",
        clearance(s, check.t.case(f, False) if f else None),
    )


if __name__ == "__main__":
    folder = Path(".scratch/a2")
    path = folder / "fit.step"
    finished(folder / "nano.step", path)
    for cell in (2, 3):
        verify(path, a.Stack(cell))
    fit = check.t.read(check.t.INPUT)
    verify(path, fit.stack, fit)
