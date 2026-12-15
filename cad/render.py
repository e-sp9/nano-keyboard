"""Orthographic product studies drawn from the same solids as the STLs."""

import os
import sys
import tempfile
from pathlib import Path

import mitsuba as mi
import numpy as np
from nano import LIFT, PIN_LENGTH, ROOT, A, B, axle, half, mesh, rotated, shell
from PIL import Image, ImageDraw, ImageFont

mi.set_variant(
    os.environ.get(
        "NANO_VARIANT", "metal_ad_rgb" if sys.platform == "darwin" else "scalar_rgb"
    )
)
T = mi.ScalarTransform4f
OUT = ROOT / "docs/images"
OUT.mkdir(parents=True, exist_ok=True)
SAMPLES = int(os.getenv("NANO_SPP", "256"))
SILVER = (0.55, 0.572, 0.60)
SLATE = (0.073, 0.096, 0.117)
REF = (0.23, 0.38, 0.39)
GOLD = (0.83, 0.34, 0.079)
INK = "#1d282e"
GRAY = "#4c626b"
BG = "#f7f8f8"


def shoot(items, width, size, eye, focus=(0, 0, 0), up=(0, 0, 1), k=1, desk=True):
    def rgb(c):
        return {"type": "rgb", "value": list(c)}

    def area(pos, w, h, light):
        frame = T().look_at(
            origin=np.multiply(pos, k).tolist(), target=[0, 0, 0], up=[0, 0, 1]
        )
        return {
            "type": "rectangle",
            "to_world": frame @ T().scale([w * k / 2, h * k / 2, 1]),
            "emitter": {"type": "area", "radiance": rgb(light)},
        }

    frame = T().look_at(
        origin=list(np.add(focus, eye)), target=list(focus), up=list(up)
    )
    scene = {
        "type": "scene",
        "integrator": {"type": "path", "max_depth": 6, "hide_emitters": True},
        "sensor": {
            "type": "orthographic",
            "to_world": frame @ T().scale([width / 2, width / 2, 1]),
            "film": {
                "type": "hdrfilm",
                "pixel_format": "rgba",
                "width": size[0],
                "height": size[1],
                "rfilter": {"type": "gaussian"},
            },
            "sampler": {"type": "independent"},
        },
        "sky": {"type": "constant", "radiance": rgb((0.17, 0.19, 0.22))},
        "key": area([-380, -295, 500], 560, 420, [6.8, 6.52, 6.2]),
        "rim": area([75, 460, 235], 540, 140, [4.4, 4.6, 5.0]),
        "fill": area([450, -145, 270], 320, 450, [1.6, 1.68, 1.82]),
    }
    if desk:
        scene["table"] = {
            "type": "rectangle",
            "to_world": T().translate([0, 0, -0.01]) @ T().scale([4000, 4000, 1]),
            "bsdf": {"type": "diffuse", "reflectance": rgb((0.79, 0.80, 0.81))},
        }
    with tempfile.TemporaryDirectory() as d:
        for i, (part, colour) in enumerate(items):
            path = Path(d) / f"p{i}.ply"
            mesh(part).export(path)
            scene[f"p{i}"] = {
                "type": "ply",
                "filename": str(path),
                "face_normals": True,
                "bsdf": {
                    "type": "roughplastic",
                    "distribution": "ggx",
                    "alpha": 0.235,
                    "diffuse_reflectance": rgb(colour),
                },
            }
        model = mi.load_dict(scene)
        linear = np.mean(
            [
                np.array(mi.render(model, spp=min(16, SAMPLES - i), seed=i + 13))
                for i in range(0, SAMPLES, 16)
            ],
            axis=0,
        )
    light = (linear[:, :, :3] + (1 - linear[:, :, 3:4]) * 0.924) * 1.29
    mapped = (light / (1 + 0.22 * light)).clip(0, 1)
    return Image.fromarray(
        np.uint8(
            255
            * np.where(
                mapped < 0.00313, mapped * 12.92, 1.055 * mapped ** (1 / 2.4) - 0.055
            )
            + 0.5
        )
    )


def label(im, x, y, s, size=30, bold=False, c=INK, anchor="lm"):
    try:
        font = ImageFont.truetype("HelveticaNeue.ttc", size, index=int(bold))
    except OSError:
        font = ImageFont.truetype(
            "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size
        )
    ImageDraw.Draw(im).text((x, y), s, font=font, fill=c, anchor=anchor)


def board(h, title, sub):
    im = Image.new("RGB", (2000, h), BG)
    label(im, 70, 76, "nano", 60, True)
    label(im, 260, 80, title, 36)
    label(im, 1930, 80, sub, 28, False, GRAY, "rm")
    ImageDraw.Draw(im).line([72, 143, 1928, 143], fill="#ced6d7", width=2)
    return im


def assembly(m, angle=180):
    return [
        (p, c)
        for p, c in [
            (half(m, True), SILVER if m == A else SLATE),
            (rotated(half(m, False), m, angle), SILVER if m == A else SLATE),
            (axle(m), GOLD),
        ]
    ]


def save(im, name):
    im.save(OUT / (name + ".png"))
    print(name, flush=True)


def opened(top):
    titles = ["A   /   Zero bezel", "B   /   Edge band"]
    items = []
    for i, m in enumerate([A, B]):
        shift = (0, 49 - 98 * i, 0)
        items.extend((p.translate(shift), c) for p, c in assembly(m))
    if top:
        im = board(1460, "Open   /   180°", "4 × 12      ·      17.0 mm pitch")
        im.paste(shoot(items, 260, (1600, 1240), [0, 0, 400], up=[0, 1, 0]), (340, 180))
        for i, m in enumerate([A, B]):
            y = 495 + 604 * i
            label(im, 60, y - 52, titles[i], 31, True)
            label(im, 60, y + 4, f"{int(2 * m.width)} × 74 mm", 29)
            label(im, 60, y + 51, f"{m.h:.1f} mm rim", 28, c=GRAY)
        save(im, "open_top")
    else:
        im = board(1430, "Open   /   Profile", "A    Silver      ·      B    Charcoal")
        im.paste(
            shoot(items, 300, (2000, 1250), [-164, -440, 345], focus=(0, 0, 3)),
            (0, 180),
        )
        save(im, "open")


def closed():
    im = board(1090, "Folded   /   0°", "Equal scale      ·      mm")
    ref = shell(0, 0, 158, 68, 7, [(0, 0.85), (0.85, 0), (11.25, 0), (12.1, 0.85)])
    models = [
        [(p.translate((m.width / 2, 0, 0)), c) for p, c in assembly(m, 0)]
        for m in (A, B)
    ] + [[(ref, REF)]]
    centers = [326, 900, 1574]
    for i, (title, dims, t, parts) in enumerate(
        zip(
            ["A   /   Zero bezel", "B   /   Edge band", "Reference block"],
            ["105.5 × 74", "113 × 74", "158 × 68"],
            ["16.0", "12.0", "12.1"],
            models,
        )
    ):
        x = centers[i]
        w = [550, 590, 750][i]
        label(im, x, 221, title, 35, True, anchor="mm")
        for y, height, eye in [(268, 405, [-95, -380, 369])]:
            shot = shoot(parts, w / 4, (w, height), eye, focus=(0, 0, 8))
            im.paste(shot, (x - w // 2, y))
        label(im, x, 720, dims, 32, c=GRAY, anchor="mm")
        label(im, x, 1006, t, 43, True, anchor="mm")
    profiles = [
        (p.translate(((x - 1000) / 4, 0, 0)), c)
        for x, parts in zip(centers, models)
        for p, c in parts
    ]
    im.paste(
        shoot(profiles, 500, (2000, 148), [0, -520, 0], focus=(0, 0, 8), desk=False),
        (0, 801),
    )
    save(im, "folded")


def hinge():
    im = board(
        1550, "Hinge   /   180°", f"B    ·    One {PIN_LENGTH:.2f} mm pin at each end"
    )
    items = assembly(B)
    # Expose the shaft on one side of the joint without moving the mating faces.
    detail = [(items[0][0], SILVER), (items[1][0], REF), items[2]]
    im.paste(
        shoot(
            detail, 33, (2000, 756), [-20, -67, 76], focus=(-1.5, -33.8, 5.1), k=0.12
        ),
        (0, 176),
    )
    label(im, 76, 1000, "01    Flat stop", 38, True)
    label(im, 1030, 1000, "02    Spring detent", 38, True)
    label(im, 76, 1056, "Section through the inner keys", 28, c=GRAY)
    label(im, 1030, 1056, "Axial section through the cam", 28, c=GRAY)
    draw = ImageDraw.Draw(im)

    def section(shape, origin, scale, colour):
        x0, y0 = origin
        for path in shape.to_polygons():
            points = [(x0 + x * scale, y0 - z * scale) for x, z in path]
            draw.polygon(points, fill=colour, outline="#26363c", width=2)

    for (p, _), c in zip(detail, ["#c3cbd1", "#699898", "#e59445"]):
        xz = p.rotate((90, 0, 0)).slice(8.5).mirror((0, 1))
        section(xz ^ rectangle(-9, 0, 9, 8.2), (508, 1420), 47, c)
        yz = p.transform([[0, 1, 0, 0], [0, 0, 1, 0], [1, 0, 0, 0]])
        section(
            yz.slice(-1.65) ^ rectangle(-37, 4, -31, 8.2),
            (1466 + 34 * 74, 1418 + 4 * 74),
            74,
            c,
        )
    draw.line((508, 1218, 508, 1402), fill="#ca6019", width=7)
    label(im, 76, 1480, "Faces meet at the centreline", 28)
    label(
        im,
        1030,
        1480,
        f"Leaf travel   {LIFT:.2f} mm     /     Pin diameter   1.75 mm",
        28,
    )
    save(im, "hinge")


def rectangle(x, y, X, Y):
    from manifold3d import CrossSection as C

    return C.square((X - x, Y - y)).translate((x, y))


if __name__ == "__main__":
    for name in sys.argv[1:] or ["top", "open", "folded", "hinge"]:
        {
            "top": lambda: opened(True),
            "open": lambda: opened(False),
            "folded": closed,
            "hinge": hinge,
        }[name]()
