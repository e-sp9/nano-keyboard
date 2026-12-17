"""Case fit gauges, in board coordinates (back face at z=0, keys up)."""

import json
from math import ceil
from pathlib import Path

import step1_architecture as a
from manifold3d import CrossSection, FillRule
from nano import box, union

DATA = json.loads(Path(__file__).with_name("step2_board.json").read_text())


def substrate(loss=0):
    sheet = CrossSection([DATA["outline"]], FillRule.EvenOdd).extrude(DATA["thickness"])
    tools = []
    for x, y, *dims, _ in DATA["holes"]:
        if len(dims) == 1:
            tools.append(a.cyl(x, y, (dims[0] + loss) / 2, -0.1, 1.1))
        else:
            w, h = dims
            r = (h + loss) / 2
            tools.append(
                a.cyl(x - (w - h) / 2, y, r, -0.1, 1.1)
                + box(x - (w - h) / 2, y - r, -0.1, x + (w - h) / 2, y + r, 1.1)
                + a.cyl(x + (w - h) / 2, y, r, -0.1, 1.1)
            )
    return sheet - union(tools)


def components():
    """Enclose all populated GLB meshes and the missing parts' drawing limits.

    These are swept *external* envelopes. They need not fit inside their own
    land patterns (e.g. a shifted USB shell may overlap the substrate).
    """
    out = {}
    for ref, (x, y, z, X, Y, _) in DATA["glb"].items():
        allowance = 0.05
        height = ceil((-z + 0.10) * 10 - 1e-6) / 10
        if ref == "U1":
            # Raytac Ver.L p.7 gives an overall size tolerance. Envelope
            # either edge taking the entire +0.20, plus placement ±0.10.
            allowance = 0.30
            height = 2.40  # 2.25 + 0.035 seating + solder, rounded up
        out[ref] = box(
            x - allowance, y - allowance, -height, X + allowance, Y + allowance, 0
        )
    for name, (x, y, w, h) in DATA["pads"].items():
        out[name] = (
            a.cyl(x, y, w / 2, -1.3, 0)
            if name == "J2.2"
            else a.rect(x, y, w, h, -1.3, 0)
        )

    # C2906289 p.6. Include the mounting flanges and rear contact row.
    x, y, angle, _ = DATA["refs"]["J1"]
    assert angle == -90
    out["J1"] = union(
        [
            box(x - 6.9, y - 4.645, -2.9, x + 0.1, y + 4.645, 1),
            box(x - 8, y - 3.7, -0.5, x - 6, y + 3.7, 0),
            *[
                a.rect(u, v, w + 0.2, 1.9, -1.2, 0)
                for u, v, w, *_, ref in DATA["holes"]
                if ref == "J1"
            ],
        ]
    )
    x, y, angle, _ = DATA["refs"]["SW25"]
    assert angle == 180
    out["SW25"] = a.rect(x, y, 5.15, 5.15, -1.6, 0) + a.rect(x, y, 6.75, 4.5, -0.4, 0)
    # C431540 p.1. Include terminals, ±0.30 mounting float, full 1.90 travel.
    x, y, angle, _ = DATA["refs"]["SW26"]
    assert angle == -90
    out["SW26"] = box(x - 3, y - 4.4, -1.7, x + 1.75, y + 4.4, 0)
    out["lever"] = box(x + 1, y - 1.95, -1.7, x + 3.35, y + 1.95, 0)
    return out


# Tiny stencil, specified in rows so the archive never depends on host fonts.
FONT = {
    "0": "75557",
    "1": "26227",
    "2": "71747",
    "3": "71717",
    "4": "55711",
    "5": "74717",
    "6": "74757",
    "7": "71111",
    "8": "75757",
    "9": "75717",
    "A": "75755",
    "B": "65756",
    "C": "74447",
    "D": "65556",
    "E": "74647",
    "F": "74644",
    "J": "11157",
    "K": "55655",
    "M": "9FF99",
    "O": "75557",
    "S": "74717",
    "U": "55557",
    "W": "999F6",
}


def mark(text, x, y, z, pitch):
    cells = []
    for char in text:
        width = 4 if char in "MW" else 3
        if char != " ":
            for j, bits in enumerate(FONT[char]):
                for i in range(width):
                    if int(bits, 16) & (1 << (width - 1 - i)):
                        u, v = x + i * pitch, y + j * pitch
                        cells.append(
                            box(
                                u - 0.01,
                                v - 0.01,
                                z - 0.1,
                                u + pitch + 0.01,
                                v + pitch + 0.01,
                                z + 0.3,
                            )
                        )
        x += (width + 1) * pitch
    return union(cells)


def mock(loss=0):
    parts = components()
    # Fill above the protruding handle to start it directly on the bed.
    # This extra material is only on the mock, outside the PCB outline.
    x, y, *_ = DATA["refs"]["SW26"]
    parts["bridge"] = box(x + 1.5, y - 1.95, 0, x + 3.35, y + 1.95, 1)
    blank = substrate(loss) + union(list(parts.values()))
    return blank - union(
        [
            mark("MOCK " + DATA["commit"][:7].upper(), 21, -2, 0, 0.8),
            mark("J2", 72, -1.5, 0, 0.55),
            mark("SW25", 78, 29.8, 0, 0.55),
            mark("SW26", 96, 29.8, 0, 0.55),
            mark("J1", 102.1, -1.6, -2.9, 0.65),
            mark("U1", 95, -26, parts["U1"].bounding_box()[2], 0.65),
        ]
    )


def keys(s, f, travel):
    """Kailh drawing p.1 maxima around each KiCad footprint, plus the measured cap."""
    z = s.face
    # Keep the nominal skirt bottom for the screw test, envelop the top
    # with maximum frame height, stroke and the Step 1 cap roof.
    top = z + 1.65 + 2.0 + 0.70 - travel
    fixed = a.rect(0, 0, 13.60, 13.05, z, z + 1.65)
    scissor = a.rect(0, 0, 13.51, 13.05, z + 1.4, top - 0.70)
    skirt = a.rect(
        0, 0, f.cap_side, f.cap_side, z + a.KEY - travel - 2.25, top, f.cap_radius
    )
    pins = union([a.cyl(x, y, r, z - 0.70, z + 0.1) for x, y, r in a.PEG])
    key = union([fixed, scissor, skirt, a.lands(z), pins])
    parts = {}
    for i in range(24):
        x, y, angle, layer = DATA["refs"][f"SW{i + 1}"]
        assert layer == "F.Cu" and angle == 0
        parts[f"PG{i:02}"] = key.translate((x, y, 0))
    return parts
