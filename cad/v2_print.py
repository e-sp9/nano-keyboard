"""A1 mini plates for the wired v2. Positions are lower left bounds in mm."""

import argparse
import json
from math import sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import bambu
import numpy as np
import shapely as sh
import step2_print
import v2_architecture as v
import v2_spring as spring
from nano import box
from step2_paths import floating
from step2_paths import gauge as bore

LAYER = 0.19

S = v.Spec("print")
WORK = bambu.WORK / "v2"
USB_CUT = box(63, 15, -1, 90, 37, 11)
HINGE_CUT = (box(-3, -37, -1, 10, 37, 11) + box(8, -32, -1, 19, 33, 11)) + box(
    16, 24, -1, 38, 31, 11
)


def gauge():
    """Windowed PCB surrogate. The shoe, anchor and spring post face down in use."""
    plate = box(6, -32.9, S.base, 9.8, 33.65, S.face)
    plate += box(0.9, -25, S.base, 19, 32.5, S.face)
    plate += box(5, 30, S.base, 9.8, v.TONGUE[2], S.face)
    plate += box(16, 24, S.base, 38, 31, S.face)
    plate -= box(3.2, -20, 0, 15, 30.3, 8)
    for angle in (0, 180):
        x = v.Flex(S, angle).stem_end
        plate -= box(x - 0.3, 30, 0, x + 0.3, 32, 8)
    # Reduce gauge thickness by 0.05 so the shoe projects eight layers.
    # Nine layers would leave no space for the film.
    plate -= box(0, -34, S.face - 0.05, 40, 35, 5)
    return (
        plate
        + v.shoe(S).translate((0, 0, 1e-6))
        + v.carriers(S)["anchor"]
        + v.carriers(S)["post"]
    )


def paper_template():
    """Full-size open ribbon, trimmed at the anchors. No connector tails."""
    film = v.Flex(S, 180).parts()["fpc"]
    plan = (film ^ box(-20, v.ANCHOR[1], 0, 20, 31, 5)).slice(v.FPC_Z)
    rings = plan.to_polygons()
    assert len(rings) == 1 + 2 * (v.STRANDS - 1)
    outline = " ".join(
        "M" + " ".join(f"{x + 25:.4f},{35 - y:.4f}" for x, y in ring) + "Z"
        for ring in rings
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="70mm" viewBox="0 0 50 70">\n'
        f'<path d="{outline}" fill="none" stroke="black" stroke-width="0.06"/>\n'
        '<path d="M15 62v2m0-1h20m0-1v2" stroke="black" stroke-width="0.1"/>\n'
        '<text x="25" y="67" font-size="2.5" text-anchor="middle">20 mm</text></svg>\n'
    )


def layouts():
    right, left = (v.tray(S, side)[0] for side in "RL")
    board = v.board(S, "R") ^ USB_CUT
    coupons = {
        "USB_bay": (right ^ USB_CUT, 56, 29),
        "USB_board": (board, 88, 29),
    }
    case = {}
    bar, stop = sorted(v.leaf(S).decompose(), key=lambda p: -p.volume())
    sled = v.Flex(S, 180).pull()[0]
    sample = spring.spring()
    for i, (side, body) in enumerate(zip("RL", (right, left))):

        def hand(part, side=side):
            return part if side == "R" else v.mirrored(part)

        coupons[f"hinge_{side}"] = hand(body ^ HINGE_CUT), 6 + 45 * i, 56
        coupons[f"gauge_{side}"] = hand(gauge()).rotate((180, 0, 0)), 96 + 41 * i, 58
        case[f"tray_{side}"] = hand(body), 9, 13 + i * 81
        x = 126 + i * 23
        case[f"guide_{side}"] = v.shoe(S).rotate((180, 0, 0)), x, 107
        coupons[f"spring_{side}"] = sample, 15, 18 + i * 17
        case[f"spring_{side}"] = sample, 126, 140 + i * 17
        for name, part in v.carriers(S).items():
            case[f"{name}_{side}"] = part, x, 120 if name == "anchor" else 130
        for plate, X, Y in ((case, x, 26), (coupons, 120 + i * 21, 32)):
            plate[f"sled_{side}"] = sled, X, Y
            front = bar if plate is case else bar ^ box(-1, -36, 0, 1, -30.1, 10)
            plate[f"retainer_{side}"] = front.rotate((0, -90, 0)), X + 9, Y
            plate[f"stop_{side}"] = stop.rotate((0, -90, 0)), X, Y + 10
    return {"v2_01_coupons": coupons, "v2_02_case_u": case}


def wall_patch(roads, x, y, width, depth):
    """Clip the indicated Arachne line widths, including overlapping end caps."""
    edges = sh.linestrings(roads[:, :4].reshape(-1, 2, 2))
    area = sh.box(x - width, y - depth, x + width, y + depth)
    keep = sh.distance(edges, area) <= roads[:, 4] / 2
    return sh.union_all(sh.buffer(edges[keep], roads[keep, 4] / 2, quad_segs=16)) & area


def aperture(layers, x, lo, hi):
    """Clear width at the axis and clear height at x, over the pin's reach."""
    axis = sh.LineString([(x, lo), (x, hi)])
    left, right = [], []
    floor, ceiling = [], []
    previous = 0
    for z, roads in layers.items():
        if abs(z - S.h) < S.lug:
            patch = wall_patch(roads, x, (lo + hi) / 2, 2, (hi - lo) / 2)
            if previous <= S.h <= z:
                left.append((patch & sh.box(x - 2, lo, x, hi)).distance(axis))
                right.append((patch & sh.box(x, lo, x + 2, hi)).distance(axis))
            if patch.intersects(axis):
                if z <= S.h:
                    floor.append(z)
                else:
                    ceiling.append(previous)
        previous = z
    assert np.isfinite(left + right).all()
    return round(min(left) + min(right), 3), round(min(ceiling) - max(floor), 3)


def check_lug(layers, walls, side, x, y, sign):
    a, b = S.lugs[side == "L"]
    end = v.shafts(S)["pin0"].bounding_box()[4]
    lo, hi = sorted([y + sign * a, y + sign * min(b, end)])
    diameter = bore(layers, x, lo, hi, S.h)
    width, height = aperture(layers, x, lo, hi)
    assert 1.66 <= diameter <= width <= 1.76, (side, sign, diameter, width)
    assert height >= 1.90, (side, sign, height)
    mid = y + sign * (a + b) / 2
    section = sh.Polygon(v.pin_section(S).to_polygons()[0])
    count = 0
    for z, roads in walls.items():
        dz = z - LAYER / 2 - S.h
        if abs(dz) >= S.lug:
            continue
        material = wall_patch(roads, x, mid, 2.1, 0.6)
        outer = sqrt(S.lug**2 - dz**2)
        cut = section & sh.LineString([(-2, dz), (2, dz)])
        inner = 0 if cut.is_empty else cut.bounds[2]
        # Across the bore each ligament needs its own wall. Else the entire
        # crown or base must span the centre. Exclude the rounded wall tips.
        spans = [(-outer, -inner), (inner, outer)] if inner else [(-outer, outer)]
        for u, w in spans:
            inset = min(0.26, (w - u) * 0.32)
            line = sh.LineString([(x + u + inset, mid), (x + w - inset, mid)])
            assert material.covers(line), (side, sign, z, "broken lug", line - material)
        if side == "L" and inner:
            blind = y + sign * (S.d - v.SKIN / 2)
            assert material.covers(
                sh.LineString([(x - inner, blind), (x + inner, blind)])
            ), (side, sign, z, "blind wall")
        count += 1
    assert count == 18, count
    return width, height, diameter


def check_usb(walls, x, y):
    # Require continuous longitudinal walls anchored to both jambs. At the
    # first roof layer the rounded opening still spans about 6.3 mm.
    levels = []
    for z, roads in walls.items():
        if z - LAYER / 2 <= v.usb_axis(S) + (v.SHELL + 0.24) / 2 or z > S.h:
            continue
        patch = wall_patch(roads, x, y, 6, 1)
        rise = max(0, z - LAYER / 2 - (S.h - v.TOP_R))
        inset = v.TOP_R - sqrt(v.TOP_R**2 - rise**2)
        for offset in (-0.62, 0.62 - inset):
            line = sh.LineString([(x - 5, y + offset), (x + 5, y + offset)])
            assert patch.covers(line), (z, "USB roof", line - patch)
        levels.append(z)
    assert len(levels) == 22 and levels[0] == 3.81 and levels[-1] == 7.8, levels
    # Also require both inner tracks on the unsupported first span.
    for dy in (-0.225, 0.225):
        line = sh.LineString([(x - 3, y + dy), (x + 3, y + dy)])
        assert wall_patch(walls[levels[0]], x, y, 5, 1).covers(line), "USB inner bridge"
    return len(levels)


def check_spring(walls, x, y):
    """Require one continuous wall, two open eyes, and separated bends."""
    line = sh.LineString(spring.centreline() + (x, y))
    eyes = [sh.Point(x + dx, y) for dx in (0, spring.CENTRES)]
    widths = []
    mid = x + spring.CENTRES / 2
    for z, roads in walls.items():
        if z > spring.HEIGHT:
            break
        local = roads[(abs(roads[:, 0] - mid) < 13) & (abs(roads[:, 1] - y) < 6)]
        assert len(local) and local[:, 4].min() >= 0.42, (z, "thin spring")
        widths.append(local[:, 4])
        patch = wall_patch(local, mid, y, 13, 6)
        assert patch.geom_type == "Polygon" and patch.covers(line), (z, "broken spring")
        holes = [sh.Polygon(ring) for ring in patch.interiors]
        assert len(holes) == 2 and all(
            any(h.contains(eye) and h.boundary.distance(eye) >= 0.70 for h in holes)
            for eye in eyes
        ), (z, "bridged spring or blocked eye")
    assert len(widths) == 5
    return np.concatenate(widths)


def audit(items, layers, walls):
    assert list(layers) == [round(0.2 + i * LAYER, 2) for i in range(50)]
    islands = list(floating(layers))
    assert not islands, islands
    diameters, springs = [], []
    for key, (part, u, w) in items.items():
        # Recover the CAD origin from the lower-left STL placement.
        low = part.bounding_box()
        width, depth, height = np.subtract(low[3:], low[:3])
        # Even the small post, slider and pin retainers must be printed from
        # the bed through their last expected layer.
        for z, roads in layers.items():
            if z - LAYER / 2 < height - 1e-6:
                assert (
                    (u <= roads[:, 0])
                    & (roads[:, 0] <= u + width)
                    & (w <= roads[:, 1])
                    & (roads[:, 1] <= w + depth)
                ).any(), (key, z, "missing extrusion")
        x, y = u - low[0], w - low[1]
        if key.startswith(("tray_", "hinge_")):
            for sign in (-1, 1):
                diameters.append(check_lug(layers, walls, key[-1], x, y, sign))
        if key in ("tray_R", "USB_bay"):
            roof = check_usb(walls, x + v.USB_X, y + (v.YI + S.d) / 2)
        if key.startswith("spring_"):
            springs.append(check_spring(walls, x, y))
    assert len(diameters) == 4 and len(springs) == 2
    widths = np.concatenate(springs)
    delta = max(spring.extension(v.Flex(S, a)) for a in range(0, 181, 5))
    strain = spring.bending_strain(delta)
    # Sensitivity check with the widest road applied uniformly.
    wide = spring.bending_strain(delta, widths.max())
    assert max(strain, wide) < 0.015
    print(
        f"{len(layers)} layers, floating islands 0, lug walls 4 x 18, "
        f"bores (XY, Z, inscribed) {diameters} mm, USB roof {roof} layers, "
        f"springs 2 x 5, width {widths.min():.3f}–{widths.max():.3f} mm, "
        f"strain {strain:.2%} (uniform max width {wide:.2%})"
    )


def inspect(folder, path, items):
    # v1's inspect() fixes the release height at 0.10. Keep its mesh, profile,
    # warning and path checks, substituting the v2 layer schedule.
    layers, walls = step2_print.inspect(folder, path, items, trial=True)
    status = json.loads((folder / "result.json").read_text())["sliced_plates"][0]
    step2_print.check_messages(path, status, (folder / "sliced.3mf.log").read_text())
    with ZipFile(folder / "sliced.3mf") as z:
        info = ET.fromstring(z.read("Metadata/slice_info.config"))
        flags = {e.get("key"): e.get("value") for e in info.findall("plate/metadata")}
        settings = set(z.read("Metadata/plate_1.gcode").decode().splitlines())
    for k, val in {
        "printer_settings_id": bambu.PRESETS["machine"],
        "print_settings_id": bambu.PRESETS["process"],
        "filament_settings_id": '"' + bambu.PRESETS["filament"] + '"',
        "curr_bed_type": "Textured PEI Plate",
        "initial_layer_print_height": "0.2",
        "layer_height": str(LAYER),
        "wall_generator": "arachne",
        "wall_loops": "4",
        "enable_support": "0",
        "brim_type": "no_brim",
        "elefant_foot_compensation": "0.15",
        "enable_arc_fitting": "0",
    }.items():
        assert f"; {k} = {val}" in settings, (k, val)
    audit(items, layers, walls)
    duration = int(flags["prediction"])
    weight = float(flags["weight"])
    assert 0 < duration and abs(duration - status["total_predication"]) < 1
    assert (
        0 < weight
        and abs(weight - sum(f["total_used_g"] for f in status["filaments"])) < 0.01
    )
    if "USB_bay" in items:
        assert duration <= 1800, "coupon plate exceeds 30 min"
    minutes, seconds = divmod(duration, 60)
    print(f"{path.name}: {minutes} min {seconds} s, {flags['weight']} g")
    return layers, walls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=bambu.PROJECT)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--compare",
        action="store_true",
        help="rebuild and compare without replacing the plates",
    )
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "fpc.svg").write_text(paper_template())
    with TemporaryDirectory(dir=WORK) as tmp:
        projects = layouts()
        for name, items in projects.items():
            folder = WORK / name
            folder.mkdir(exist_ok=True)
            path = args.out / (name + ".3mf")
            if args.compare or not args.verify:
                rebuilt = Path(tmp) / path.name
                step2_print.build(
                    folder, name, items, rebuilt, {"layer_height": str(LAYER)}
                )
                if args.compare:
                    assert rebuilt.read_bytes() == path.read_bytes(), path
                    print(f"{path.name}: byte-identical")
                else:
                    path = rebuilt
            inspect(folder, path, items)
        if not (args.verify or args.compare):
            args.out.mkdir(parents=True, exist_ok=True)
            for name in projects:
                path = Path(tmp) / (name + ".3mf")
                path.replace(args.out / path.name)


if __name__ == "__main__":
    main()
