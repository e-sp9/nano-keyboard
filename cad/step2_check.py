"""Check the fitted assembly and optionally substitute a bare board STEP (mm)."""

import argparse
from io import BytesIO
from pathlib import Path

import numpy as np
import step1_architecture as a
import step2_board as pcb
import step2_case as t
import trimesh
from manifold3d import Mesh64

EPS = 1e-7


def bare_board(path, offset):
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.StlAPI import StlAPI_Writer

    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != IFSelect_RetDone or not reader.TransferRoots():
        raise ValueError(path)
    shape = reader.OneShape()
    BRepMesh_IncrementalMesh(shape, 0.002, False, 0.05, False)
    buf = BytesIO()
    assert StlAPI_Writer().Write(shape, buf), (path, "failed to tessellate STEP")
    buf.seek(0)
    mesh = trimesh.load_mesh(buf, file_type="stl")
    if not mesh.is_volume or mesh.body_count != 1:
        raise ValueError("Export only the single bare substrate with cutouts")
    board = a.M(
        Mesh64(np.array(mesh.vertices), np.array(mesh.faces, dtype=np.uint64))
    ).translate(offset)
    assert a.volume(board) > 0, (path, "empty substrate")
    return board


def service(p):
    cover = p["endcap"] + p["trigger"]
    mounted = {
        k: v
        for k, v in p.items()
        if k not in ("body", "pack", "liner", "endcap", "trigger", *a.POLES)
        and not k.startswith(("foot", "pcb_screw", "cap_screw"))
    }
    base = a.union([p["body"], *(p[k] for k in a.POLES), p["pack"], p["liner"]])
    for dx in np.arange(0.25, 14.25, 0.25):
        moving = cover.translate((dx, 0, 0))
        for k, v in (mounted | {"base": base}).items():
            if v.bounding_box()[3] >= a.JOIN:
                assert a.volume(v ^ moving) <= EPS, (k, dx)
    for dz in np.arange(0.25, 12.25, 0.25):
        for k, v in mounted.items():
            assert a.volume(v.translate((0, 0, dz)) ^ base) <= EPS, (k, dz)


def clearance(f, p):
    s = f.stack
    # Keep all four side allowances within the insulated rectangle.
    x, y, z, X, Y, Z = p["pack"].bounding_box()
    keep = a.box(x - 0.5, y - 0.5, z, X + 0.5, Y + 0.5, Z + 0.30)
    assert a.volume(keep - a.rect(*a.BAY, z, s.base)) <= EPS, (
        "pack and clearance outside insulated bay",
        f.pack_max,
        a.BAY,
    )
    # Continuous clear prism for the leads to the inside edge of the terminals.
    lead = a.box(X, -2.5, 1, 77.2, 2.5, s.base - 1.4)
    for k, v in p.items():
        if k != "pack":
            assert a.volume(v ^ keep) <= EPS, (k, "pack clearance")
            assert a.volume(v ^ lead) <= EPS, (k, "lead passage")
    assert Z + 0.3 <= s.base - 0.1 + EPS, ("gap above pack", s.base - 0.1 - Z)


def sweep(f, p):
    # Step 1 clip, but rotate the measured pin with the fork.
    h = f.stack.h
    clip = a.paired(a.box(-2, 32.4, h - 3.5, 3, 40, h + 2))
    right = a.union([v ^ clip for v in p.values()])
    left = a.opposite(right)
    shaft = a.axis(0, h, f.pin / 2, t.J.start, t.J.start + t.J.length)
    for angle in a.ANGLES:
        moving = a.fold(right, 0, h, angle)
        yield (
            a.volume(left ^ moving),
            a.volume(left ^ a.fold(shaft, 0, h, angle)),
            a.volume(a.opposite(shaft) ^ moving),
        )


def check(f, board=None, *, printed=False):
    for travel in (0, 0.9, 1.8):
        p = t.assembly(f, travel, board=board, printed=printed)
        collisions = list(a.overlaps(p | {"pins": t.pins(f)}))
        assert not collisions, (travel, collisions)
        clearance(f, p)
        if not travel:
            service(p)
            results = np.array(list(sweep(f, p)))
            assert results.shape == (721, 3), ("incomplete sweep", results.shape)
            assert results.max() <= EPS, ("hinge interference", results.max())
        if travel == a.TRAVEL:
            gap = min(p[k].min_gap(p["pcb_screw0"], 1) for k in p if k.startswith("PG"))
    return results.max(), gap


def check_height(board, stack):
    lo, hi = board.bounding_box()[2::3]
    if not np.allclose([lo, hi], [stack.base, stack.face], atol=1e-5, rtol=0):
        raise ValueError(
            f"STEP Z={lo:.4f}..{hi:.4f} mm (thickness {hi - lo:.4f}), expected {stack.base:.4f}..{stack.face:.4f} mm. Check bare board thickness, orientation and --fit. --offset only translates; change its Z by {stack.base - lo:+.4f} mm for the bottom face."
        )


def gaps(f):
    p = t.assembly(f)
    obstacles = p["body"] + p["endcap"] + p["pack"]
    for ref, part in pcb.components().items():
        mounted = part.translate((0, 0, f.stack.base))
        yield ref, mounted.min_gap(obstacles, 100)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", type=Path, default=t.INPUT)
    parser.add_argument("--board", type=Path)
    parser.add_argument("--offset", nargs=3, type=float, default=(0, 0, 0))
    args = parser.parse_args()
    f = t.read(args.fit)
    board = None
    if args.board:
        board = bare_board(args.board, args.offset)
        check_height(board, f.stack)
        for x, y in a.SEATS:
            assert (
                a.volume(a.lands(f.stack.face - 0.08).translate((x, y, 0)) - board)
                <= EPS
            ), (x, y)
    peak, gap = check(f, board)
    print("721 poses, max volume (mm³)", peak, "bottomed key gap (mm)", gap)
    for ref, distance in gaps(f):
        print(f"{ref} {distance:.3f} mm")


if __name__ == "__main__":
    main()
