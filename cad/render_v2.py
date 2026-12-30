"""Mitsuba scene for v2 concept A: anodised metal, black band, soft studio light."""

import os
import tempfile
import time
from pathlib import Path

import matplotlib
import mitsuba as mi
import numpy as np
import trimesh
import v2_architecture as v
from manifold3d import CrossSection as C
from manifold3d import FillRule
from manifold3d import Manifold as M
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from nano import along_y, box, mesh, rounded, shell, union
from PIL import Image

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as P
from PIL import ImageDraw, ImageFont

mi.set_variant(os.environ.get("NANO_VARIANT", "metal_ad_rgb"))
T = mi.ScalarTransform4f
OUT = v.ROOT / "docs" / "images"


def rgb(*c):
    return {"type": "rgb", "value": list(c)}


def metal(alpha, tint):
    return {
        "type": "roughconductor",
        "material": "Al",
        "distribution": "ggx",
        "alpha": alpha,
        "specular_reflectance": rgb(*tint),
    }


def plastic(alpha, c, ior=1.5):
    return {
        "type": "roughplastic",
        "distribution": "ggx",
        "alpha": alpha,
        "int_ior": ior,
        "diffuse_reflectance": rgb(*c),
    }


MAT = {
    "tray": metal(0.32, (0.115, 0.118, 0.125)),
    "label": metal(0.30, (0.34, 0.34, 0.35)),
    "leaf": plastic(0.30, (0.014, 0.014, 0.015)),
    "shoe": plastic(0.35, (0.012, 0.012, 0.013)),
    "pcb": plastic(0.30, (0.008, 0.009, 0.009)),
    "key": plastic(0.32, (0.020, 0.021, 0.024)),
    "legend": {"type": "diffuse", "reflectance": rgb(0.62, 0.63, 0.65)},
    "pin": metal(0.12, (0.72, 0.72, 0.72)),
    "shut": {"type": "diffuse", "reflectance": rgb(0.004, 0.004, 0.004)},
    "fpc": plastic(0.28, (0.014, 0.013, 0.012)),
    "foot": plastic(0.45, (0.030, 0.031, 0.033)),
    "veil": plastic(0.35, (0.012, 0.012, 0.013)),
    "USB": metal(0.16, (0.62, 0.62, 0.63)),
    "tongue": plastic(0.3, (0.012, 0.012, 0.012)),
    "other": plastic(0.3, (0.05, 0.05, 0.05)),
}

LEG = [
    ["tab", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "del"],
    ["ctrl", "A", "S", "D", "F", "G", "H", "J", "K", "L", ";", "ret"],
    ["shift", "Z", "X", "C", "V", "B", "N", "M", ",", ".", "/", "shift"],
    ["", "esc", "`", "opt", "cmd", "英数", "かな", "cmd", "opt", "'", "-", ""],
]
FACE = FontProperties(family="Helvetica Neue", weight="medium")
JP = FontProperties(fname="/System/Library/Fonts/ヒラギノ角ゴシック W4.ttc")


def glyph(text, z):
    jp = any(ord(c) > 0x2000 for c in text)
    size = 3.6 if len(text) == 1 else 2.2
    p = TextPath((0, 0), text, size=size, prop=JP if jp else FACE)
    polys = [q[:-1] if np.allclose(q[0], q[-1]) else q for q in p.to_polygons()]
    c = C([np.asarray(q) for q in polys if len(q) > 2], FillRule.EvenOdd)
    x, y, X, Y = c.bounds()
    dy = -(y + Y) / 2 if len(text) > 1 or not text.isalnum() else -1.25
    return c.translate((-(x + X) / 2, dy)).extrude(0.02).translate((0, 0, z))


def cap(s):
    """What the 16.30 envelope holds: a 16.0 cap, soft edge, shallow dish."""
    top = s.face + v.KEY
    e = [
        (top - 0.45 * (1 - np.sin(t)), 0.45 * (1 - np.cos(t)))
        for t in np.linspace(0, np.pi / 2, 7)
    ]
    body = shell(0, 0, 16.0, 16.0, 1.6, [(top - 2.25, 0.10)] + e)
    r = 200.0
    return body - M.sphere(r, 512).translate((0, 0, top + r - 0.16)), top - 0.155


def dress(s, side):
    """Visible bodies of one half, by material."""
    out = []
    parts = v.half(s, side)
    key, z = cap(s)
    rows = v.seats(side)
    for i, (x, y) in enumerate(rows):
        out.append(("key", key.translate((x, y, 0))))
        col = round(x / 17 + 5.5)
        row = round(1.5 - y / 17)
        t = LEG[row][col]
        if t:
            out.append(("legend", glyph(t, z).translate((x, y, 0))))
    out.append(
        (
            "other",
            union([v.rect(x, y, 13.4, 12.9, s.face, s.face + 1.6) for x, y in rows]),
        )
    )
    for k, p in parts.items():
        if k.startswith(
            (
                "key",
                "insert",
                "open",
                "screw",
                "nut",
                "post",
                "anchor",
                "ZIF",
                "diodes",
                "mcu",
                "esd",
                "regulator",
            )
        ):
            continue
        if k == "USB":
            m = along_y(
                C([rounded(8.34, 2.56, 1.05)]),
                v.MOUTH - 5.8,
                v.MOUTH + 1,
                v.usb_axis(s),
            ).translate((v.USB_X, 0, 0))
            out.append(("USB", p - m))
            ax = v.usb_axis(s)
            out.append(
                (
                    "tongue",
                    box(
                        v.USB_X - 3.3,
                        v.MOUTH - 6,
                        ax - 0.35,
                        v.USB_X + 3.3,
                        v.MOUTH - 0.7,
                        ax + 0.35,
                    ),
                )
            )
            continue
        name = next((q for q in ("foot", "veil", "shut") if k.startswith(q)), k)
        out.append((name if name in MAT else "other", p))
    return out


def scene(s, opening):
    items = dress(s, "R") + [(k.rstrip("01"), p) for k, p in v.shafts(s).items()]
    items += [(k, v.turn(p, s, opening)) for k, p in dress(s, "L")]
    return items + [("fpc", v.Flex(s, opening).parts()["fpc"])]


def smooth(part, angle=11.5):
    m = mesh(part)
    m.merge_vertices()
    return trimesh.graph.smooth_shade(m, angle=np.radians(angle))


def shoot(
    items,
    size,
    eye,
    focus=(0, 0, 0),
    up=(0, 0, 1),
    width=None,
    fov=None,
    desk=0.0,
    spp=96,
    lights=None,
    k=1.0,
    sky=0.30,
    bg=0.93,
    expo=1.18,
):
    t0 = time.time()

    def area(pos, w, h, light, target=(0, 0, 0)):
        frame = T().look_at(
            origin=[float(p * k) for p in pos], target=list(target), up=[0.01, 0, 1]
        )
        return {
            "type": "rectangle",
            "to_world": frame @ T().scale([w * k / 2, h * k / 2, 1]),
            "emitter": {"type": "area", "radiance": rgb(*light)},
        }

    frame = T().look_at(
        origin=[float(q) for q in np.add(focus, eye)],
        target=[float(q) for q in focus],
        up=list(up),
    )
    sensor = {
        "type": "perspective" if fov else "orthographic",
        "to_world": frame if fov else frame @ T().scale([width / 2, width / 2, 1]),
        "film": {
            "type": "hdrfilm",
            "pixel_format": "rgba",
            "width": size[0],
            "height": size[1],
            "rfilter": {"type": "gaussian"},
        },
        "sampler": {"type": "independent"},
    }
    if fov:
        sensor |= {"fov": fov, "fov_axis": "x", "near_clip": 1.0, "far_clip": 20000.0}
    sc = {
        "type": "scene",
        "integrator": {"type": "path", "max_depth": 7, "hide_emitters": True},
        "sensor": sensor,
        "sky": {"type": "constant", "radiance": rgb(sky, sky * 1.02, sky * 1.05)},
    }
    lights = lights or [
        ((-300, -160, 430), 460, 260, (5.6, 5.45, 5.2)),
        ((60, 460, 230), 700, 130, (4.0, 4.1, 4.3)),
        ((470, -80, 160), 160, 420, (2.0, 2.05, 2.2)),
        ((-80, -520, 120), 640, 60, (2.4, 2.4, 2.4)),
    ]
    for i, l in enumerate(lights):
        sc[f"l{i}"] = area(*l)
    if desk is not None:
        sc["desk"] = {
            "type": "rectangle",
            "to_world": T().translate([0, 0, desk - 0.004])
            @ T().scale([6000, 6000, 1]),
            "bsdf": {"type": "diffuse", "reflectance": rgb(0.80, 0.805, 0.81)},
        }
    group = {}
    for m, p in items:
        group.setdefault(m, []).append(p)
    with tempfile.TemporaryDirectory(dir=v.ROOT / ".scratch") as d:
        for m, ps in group.items():
            q = Path(d) / f"{m}.ply"
            trimesh.util.concatenate([smooth(p) for p in ps]).export(
                q, vertex_normal=True
            )
            sc[f"m_{m}"] = {"type": "ply", "filename": str(q), "bsdf": MAT[m]}
        model = mi.load_dict(sc)
        n = spp
        acc = 0
        for i in range(0, n, 16):
            acc = acc + np.array(mi.render(model, spp=16, seed=i + 7))
        lin = acc / (n / 16)
    c = (lin[:, :, :3] + (1 - lin[:, :, 3:4]) * bg) * expo
    c = c * (1 + c / 6.0) / (1 + c * 0.42)
    c = c.clip(0, 1)
    out = np.where(c < 0.00313, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    print(f"  shot {size} spp {n} {time.time() - t0:.1f}s", flush=True)
    return Image.fromarray(np.uint8(255 * out + 0.5))


def exterior():
    N = 96
    s = v.Spec()
    o = scene(s, 180)
    c = scene(s, 0)
    W = 3200
    M_ = 70
    INK, SUB, BG = "#1b2126", "#5a666e", (246, 247, 247)

    def font(sz, bold=False):
        return ImageFont.truetype(
            f"/System/Library/Fonts/ヒラギノ角ゴシック W{6 if bold else 3}.ttc", sz
        )

    im = Image.new("RGB", (W, 3120), BG)
    d = ImageDraw.Draw(im)

    def txt(x, y, t, sz=30, bold=False, c=INK, a="lm"):
        d.text((x, y), t, font=font(sz, bold), fill=c, anchor=a)

    def put(img, x, y, title, note=None):
        im.paste(img, (x, y))
        w = (
            max(
                d.textlength(title, font=font(34, True)),
                d.textlength(note, font=font(26)) if note else 0,
            )
            + 44
        )
        b = (x + 14, y + 12, int(x + 14 + w), y + (112 if note else 68))
        im.paste(
            Image.blend(
                im.crop(b), Image.new("RGB", (b[2] - b[0], b[3] - b[1]), BG), 0.86
            ),
            b[:2],
        )
        txt(x + 34, y + 41, title, 34, True)
        if note:
            txt(x + 34, y + 86, note, 26, c=SUB)

    txt(M_, 78, "nano v2  有線 U", 58, True)
    txt(
        W - M_,
        60,
        "開 206.6 × 70.6 × 7.80 mm（中央の前後端にある軸部だけ 9.44 mm、足を除く）",
        34,
        True,
        a="rm",
    )
    txt(
        W - M_,
        108,
        "閉 約 104.9 × 70.6 × 16.00 mm（ゴム足込み。軸部を除く幅は 103.3）",
        34,
        True,
        a="rm",
    )
    y = 160
    # 3. Perspective.
    put(
        shoot(o, (W, 1240), (-170, -430, 330), (0, -2, 1), fov=23.2, desk=-0.2, spp=N),
        0,
        y,
        "180° 開",
        "48 キー・17.0 mm ピッチ。蝶番をまたぐ 6–7 列目も 17.0 mm。外から見えるネジは 0 本",
    )
    y += 1240 + 20
    wh, h = (W - 20) // 2, 820
    put(
        shoot(c, (wh, h), (-230, -330, 180), (52, 0, 5), fov=18.5, desk=-0.2, spp=N),
        0,
        y,
        "0° 閉",
        "背の端に見える帯は FPC。上面の 2 本はゴム足",
    )
    put(
        shoot(o, (wh, h), (150, 330, 120), (66, 14, 1), fov=16.5, desk=-0.2, spp=N),
        wh + 20,
        y,
        "後ろ側の USB-C",
        "奥の列、右から 2 番目のキーの真下に 1 口だけ",
    )
    y += h + 20
    put(
        shoot(o, (wh, h), (-46, 66, 56), (2, 27, 5), fov=29, desk=-0.2, spp=N),
        0,
        y,
        "ヒンジ 180°（後ろから）",
        "軸受けは幅 3.3 × 奥行き 1.5。縁の厚さの中に収まる",
    )
    put(
        shoot(
            o,
            (wh, h),
            (-190, -300, -290),
            (-4, 0, 0),
            up=(0, 0, -1),
            fov=30,
            desk=None,
            spp=N,
            sky=0.5,
            lights=[
                ((-300, -260, -400), 460, 300, (5.0, 4.9, 4.7)),
                ((240, 380, -300), 500, 200, (3.6, 3.7, 3.9)),
            ],
        ),
        wh + 20,
        y,
        "底面（開いて裏返した状態）",
        "手前のゴム足の下に M1.6 が左右 2 本ずつ。右奥の板は USB の下をふさぐ銘板",
    )
    y += h + 20
    save(im, "exterior", 1600)


def save(im, name, width):
    im = im.convert("RGB").resize(
        (width, round(im.height * width / im.width)), Image.Resampling.LANCZOS
    )
    im.quantize(256, dither=Image.Dither.NONE).save(
        OUT / f"v2_{name}.png", optimize=True
    )


def sections():
    W, H = 3200, 4820
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor="#fbfcfc")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")
    F3 = FontProperties(fname="/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc")
    F6 = FontProperties(fname="/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc")
    INK, SUB, RED, BLUE = "#1b2126", "#5a666e", "#b4311c", "#1f5f8b"
    COL = {
        "R_tray": "#c3cad0",
        "L_tray": "#dfe4e8",
        "cover": "#4a5157",
        "window": "#4a5157",
        "pcb": "#2f7d57",
        "key": "#eceae4",
        "fpc": "#d4381c",
        "guard": "#f0b35a",
        "sleeve": "#8a5fa8",
        "pin": "#5d7f9c",
        "plug": "#9fb0bd",
        "ZIF": "#c9b27a",
        "open": "#c94f6d",
        "shut": "#c94f6d",
        "veil": "#111",
        "leaf": "#1f2a30",
        "shoe": "#8a5fa8",
        "anchor": "#8a5fa8",
        "sled": "#3b7f8c",
        "spring": "#3b7f8c",
        "post": "#3b7f8c",
        "nut": "#d9a92e",
        "label": "#7d8a94",
        "tape": "#111",
        "mcu": "#8d99a3",
        "esd": "#8d99a3",
        "regulator": "#8d99a3",
        "charger": "#8d99a3",
        "spine": "#1f2a30",
        "screw": "#22588a",
        "insert": "#d9a92e",
        "foot": "#2b2f33",
        "cell": "#7fb2d8",
        "module": "#8d99a3",
        "USB": "#a9b2b9",
        "diodes": "#333",
    }

    def colour(k):
        if k in COL:
            return COL[k]
        b = k[2:] if k[1:2] == "_" else k
        for q, value in COL.items():
            if b.startswith(q):
                return value
        return "#9aa4ab"

    def txt(x, y, t, s=26, bold=False, c=INK, ha="left", va="center", **k):
        ax.text(
            x,
            y,
            t,
            fontproperties=F6 if bold else F3,
            fontsize=s * 0.72,
            color=c,
            ha=ha,
            va=va,
            **k,
        )

    class View:
        def __init__(s, px, py, k, u, w):
            s.px, s.py, s.k, s.u, s.w = px, py, k, u, w

        def __call__(s, u, w):
            return s.px + (u - s.u) * s.k, s.py - (w - s.w) * s.k

    def cut(part, axis, at):
        if axis == "y":
            return part.rotate((-90, 0, 0)).slice(-at).to_polygons()
        else:
            c = part.rotate((0, -90, 0)).slice(at)
        return [np.column_stack((q[:, 1], -q[:, 0])) for q in c.to_polygons()]

    def draw(view, parts, axis, at, clip=None, alpha=1, z=2):
        for k, p in parts.items():
            b = p.bounding_box()
            i = 1 if axis == "y" else 0
            if not b[i] < at < b[i + 3]:
                continue
            if clip:
                p = p ^ box(*clip)
            polys = cut(p, axis, at)
            if not polys:
                continue
            vs, cs = [], []
            for q in polys:
                q = np.array([view(*r) for r in q])
                vs += [*q, q[0]]
                cs += [P.MOVETO] + [P.LINETO] * (len(q) - 1) + [P.CLOSEPOLY]
            ax.add_patch(
                PathPatch(
                    P(vs, cs),
                    fc=colour(k),
                    ec="#20272c",
                    lw=0.7,
                    alpha=alpha,
                    zorder=z + (2 if k in ("fpc", "guard") else 0),
                )
            )

    def note(x, y, X, Y, t, c=INK, ha="left", s=25, bold=False):
        ax.plot([x, X], [y, Y], color=c, lw=1.3, zorder=8)
        ax.plot([x], [y], "o", color=c, ms=4.5, zorder=8)
        txt(
            X + (8 if ha == "left" else -8 if ha == "right" else 0),
            Y,
            t,
            s,
            bold,
            c,
            ha,
            zorder=9,
            bbox={"fc": "#fbfcfc", "ec": "none", "pad": 1.5, "alpha": 0.9},
        )

    def dim(a, b, off, t, c=RED, side="v", s=27, tx=14):
        (x, y), (X, Y) = a, b
        if side == "v":
            u = x + off
            for w in (y, Y):
                ax.plot([x, u + np.sign(off) * 8], [w, w], color=c, lw=0.9, zorder=7)
            ax.annotate(
                "",
                (u, y),
                (u, Y),
                arrowprops={
                    "arrowstyle": "<->",
                    "color": c,
                    "lw": 1.4,
                    "shrinkA": 0,
                    "shrinkB": 0,
                },
                zorder=8,
            )
            txt(
                u + (tx if off > 0 else -tx),
                (y + Y) / 2,
                t,
                s,
                True,
                c,
                "left" if off > 0 else "right",
                zorder=9,
            )
        else:
            u = y + off
            for w in (x, X):
                ax.plot([w, w], [y, u + np.sign(off) * 8], color=c, lw=0.9, zorder=7)
            ax.annotate(
                "",
                (x, u),
                (X, u),
                arrowprops={
                    "arrowstyle": "<->",
                    "color": c,
                    "lw": 1.4,
                    "shrinkA": 0,
                    "shrinkB": 0,
                },
                zorder=8,
            )
            txt(
                (x + X) / 2,
                u + (-20 if off < 0 else 22),
                t,
                s,
                True,
                c,
                "center",
                zorder=9,
            )

    def head(y, t, n=""):
        ax.plot([60, W - 60], [y - 34, y - 34], color="#cfd6da", lw=1.5)
        txt(60, y, t, 36, True)
        if n:
            txt(60, y + 44, n, 25, c=SUB)

    s = v.Spec()
    halves = v.half(s, "R"), v.half(s, "L")
    A = {o: v.assembly(s, o, halves=halves) for o in (0, 30, 90, 135, 180)}
    h = s.h
    Y0 = s.d
    txt(60, 62, "nano v2 有線 U　断面図", 52, True)
    txt(
        900,
        68,
        "CAD の断面と平面図。単位 mm。構成 U（有線・電池なし）・アルミ 6061",
        30,
        c=SUB,
    )

    # 1. FPC through the seam -----------------------------------------------------
    y0 = 170
    head(
        y0,
        "① 中央の断面（FPC を通る面 y = 27.0）",
        "FPC は基板の下を通り、左右の樹脂ガイド（半径 1.50）に沿って 90° ずつ曲がる。閉じると両側から 5.97 ずつ引き出し、ばねが常に引き戻す",
    )
    k = 39
    cl = (-19.5, 20, -1, 19.5, 34, 40)
    q = View(800, 760, k, 0, 0)
    draw(q, A[180], "y", v.FPC_Y, clip=cl)
    txt(75, 300, "180° 開", 32, True, RED)
    note(
        *q(-1.0, v.FPC_Z),
        *q(-3.2, -1.5),
        "FPC 10 芯・0.5 ピッチ・厚 0.10",
        c=RED,
        ha="right",
    )
    note(*q(1.6, 1.9), *q(3.0, -1.5), "樹脂ガイド 半径 1.50")
    note(*q(12.5, 1.15), *q(12.0, -1.5), "引き出し部（スレッド）")
    note(*q(17.5, 1.9), *q(17.0, 9.6), "引きばね φ1.2", ha="center")
    note(
        *q(0.35, 6.5),
        *q(2.4, 9.6),
        "6–7 列目のキャップの隙間 0.70\n（公称キャップでは 1.00）",
        c=BLUE,
    )
    note(*q(-6.5, 3.1), *q(-7.5, 9.6), "基板 0.80", ha="center")
    note(*q(-15, 0.45), *q(-15.5, -1.5), "底板 0.90", ha="center")
    q = View(2010, 860, k, 0, 0)
    draw(q, A[0], "y", v.FPC_Y, clip=(-3, 20, -1, 24, 34, 40))
    txt(1760, 300, "0° 閉", 32, True, RED)
    note(
        *q(0.62, 1.44),
        *q(-1.6, 0.4),
        f"曲げの中立線\nR {v.R_WRAP:.2f}",
        c=RED,
        s=26,
        bold=True,
        ha="right",
    )
    note(
        *q(v.SPINE_X, h), *q(-1.6, h + 1.0), "背の面から\n0.11 内側", c=RED, ha="right"
    )

    dim(q(24, 0), q(24, 2 * h), 30, f"{2 * h:.2f}")
    txt(2010 + 24 * k + 44, 860 - h * k + 36, "足込み 16.00", 24, c=SUB)
    y1 = 1040
    txt(60, y1, "途中の角度（同じ断面）", 30, True)
    txt(
        440,
        y1,
        "FPC はどの角度でも張ったまま。たるみが合わせ目に挟まる形にならない",
        25,
        c=SUB,
    )
    for o, x, zc in ((135, 800, 1480), (90, 1740, 1520), (30, 2560, 1480)):
        q = View(x, zc, 19, 0, 0)
        draw(
            q, A[o], "y", v.FPC_Y, clip=(-19, 20, -1, 17 if o != 135 else 19, 34, 21.5)
        )
        xx = x - (690 if o == 135 else 420)
        txt(xx, 1110, f"{o}°", 32, True, RED)
        txt(xx, 1150, "干渉 0.000 mm³", 24, c=SUB)

    # 2. Plan below the board -----------------------------------------------------
    y2 = 1640
    head(
        y2,
        "② 基板の下の配置（右手側を上から透視。スイッチと基板を外した図）",
        "工場で載せる部品はすべて裏面。表面には 48 個のスイッチしかないので、はんだペーストは 1 回で刷れる",
    )

    def plan(view, parts, z, al=1.0, zo=3):
        for name, p in parts.items():
            polys = p.project().to_polygons()
            vs, cs = [], []
            for g in polys:
                g = np.array([view(*r) for r in g])
                vs += [*g, g[0]]
                cs += [P.MOVETO] + [P.LINETO] * (len(g) - 1) + [P.CLOSEPOLY]
            ax.add_patch(
                PathPatch(
                    P(vs, cs),
                    fc=colour(name),
                    ec="#20272c",
                    lw=0.7,
                    alpha=al,
                    zorder=zo,
                )
            )

    q = View(330, 2330, 13.6, 0, 0)
    R = halves[0]
    floor = R["tray"] ^ box(-5, -50, 0, 200, 50, 1.0)
    inner = R["tray"] ^ box(-5, -50, 1.3, 200, 50, 2.6)
    plan(q, {"L_tray": floor}, 0, 1, 2)
    plan(q, {"R_tray": inner}, 0, 1, 3)
    fx = v.Flex(s, 180)
    fc = v.Flex(s, 0)
    strip_ = box(
        0, v.FPC_Y - v.FPC_W / 2, 0.95, fx.stem_end, v.FPC_Y + v.FPC_W / 2, 1.05
    )
    plan(q, {"fpc": fc.flat()}, 0, 0.28, 4)
    plan(q, {"fpc": fx.flat() + strip_}, 0, 1, 5)
    sl, co = fx.pull()
    plan(q, {"sled": sl, "spring": co, "post": R["post"]}, 0, 1, 6)
    plan(
        q,
        {
            n: R[n]
            for n in (
                "ZIF",
                "USB",
                "mcu",
                "esd",
                "regulator",
                "diodes",
                "nut0",
                "nut1",
                "shoe",
                "anchor",
                "open0",
                "open1",
                "shut0",
                "shut1",
            )
        },
        0,
        1,
        6,
    )
    for X, Y in v.seats("R"):
        ax.add_patch(
            Rectangle(
                q(X - 8, Y + 8),
                16 * 13.6,
                16 * 13.6,
                fc="none",
                ec="#7a868e",
                lw=0.9,
                ls=(0, (4, 4)),
                zorder=7,
            )
        )
    note(*q(v.USB_X, 32), *q(63, 41), "USB-C（キーの真下、奥の縁に開口）", c=RED)
    note(*q(59.5, 8.5), *q(107, 10), "MCU（QFN 0.85）")
    note(*q(v.USB_X, 23.6), *q(107, 25.6), "ESD 保護")
    note(*q(28, 27), *q(20, 41), "引きばね φ1.2")
    note(*q(10.2, 5), *q(-3.2, 5), "切り込みを\n入れた FPC", c=RED, ha="right")
    note(
        *q(6, 14), *q(-3.2, 14), "閉じたときの\n位置（薄い赤）", c=RED, ha="right", s=22
    )
    note(*q(9, -28.5), *q(-3.2, -28), "ZIF 10 芯\n高さ 1.0", ha="right")
    note(*q(25.5, -30.3), *q(30, -40), "M1.6 の段付きナット 2 個")
    note(*q(76.5, -20), *q(81, -40), "ダイオード 24 個")
    note(*q(85, 17), *q(107, 17), "閉保持の磁石 φ1.5 × 5")
    note(*q(1.1, -25), *q(-3.2, -19), "開保持の磁石\n10 × 1.5 × 2", c=BLUE, ha="right")
    note(*q(68, 0), *q(107, 0), "基板を受ける柱 φ3")
    # strand detail
    bx = 2140
    ax.add_patch(Rectangle((bx, 1800), 1000, 980, fc="#f2f5f6", ec="none", zorder=0))
    txt(bx + 24, 1842, "余長を平面の中で吸収する", 29, True)
    for j, line in enumerate(
        (
            "U 字に巻いて転がすループは高さ 3.20 が必要。基板の下は 1.76 しかない。",
            "そこで FPC を幅 0.80 の 5 本に切り分け、床の上で横にたわませた。",
            f"動く量は片側 5.97。ひずみは銅の縁で最大 {fc.strain[1] * 100:.2f} %、FPC の縁で {fc.strain[0] * 100:.2f} %。",
            "高さは 0.10 で済み、部品やダイオードの下を通せる。",
        )
    ):
        txt(bx + 24, 1892 + 36 * j, line, 23, c=SUB)
    q = View(bx + 120, 2660, 9.2, 0, -24)
    for f, al in ((fx, 1), (v.Flex(s, 90), 0.5), (fc, 0.3)):
        plan(
            q,
            {
                "fpc": f.flat()
                + box(
                    0,
                    v.FPC_Y - v.FPC_W / 2,
                    0.95,
                    f.stem_end,
                    v.FPC_Y + v.FPC_W / 2,
                    1.05,
                )
            },
            0,
            al,
            4,
        )
    ax.plot([q(0, -31)[0]] * 2, [q(0, -31)[1], q(0, 33)[1]], color=INK, lw=1.6, ls="--")
    txt(*q(-0.6, -29), "継ぎ目", 22, ha="right")
    for f, t, yy, c in ((fx, "180°", 33.6, RED), (fc, "0°", 33.6, RED)):
        X = q(f.stem_end, 0)[0]
        ax.plot([X, X], [q(0, 30.2)[1], q(0, 32.4)[1]], color=c, lw=1.6)
        txt(X, q(0, yy)[1], t, 23, True, c, "center")
    txt(*q(24, 24), "左端がヒンジ側。閉じるほど\n左へ引き出される", 24)
    txt(*q(24, -22), "ここは基板側の\nブロックに接着", 24)
    txt(*q(24, 2), "たわむ長さ 45.3", 24, True)

    # 3. USB ----------------------------------------------------------------------
    y3 = 3010
    head(
        y3,
        "③ USB-C を通る断面（x = 76.5）　厚さの決まり方",
        "シェルの高さ 3.16 とキー 4.13 が縦に重なる。両側の合計だけで 14.58 になり、閉じて 14.2 以下にはできない",
    )
    k = 25.5
    q = View(180 + Y0 * k, 3660, k, 0, 0)
    draw(q, A[0], "x", v.USB_X)
    dim(q(-Y0, -v.FOOT), q(-Y0, 2 * h + v.FOOT), -28, "", tx=0)
    txt(128, 3660 - h * k, "16.00", 30, True, RED, ha="right")
    dim(q(-Y0, -0.5), q(Y0, -0.5), 44, "70.6", side="h")
    note(*q(-8.5, h), *q(-8.5, 17.6), "向き合うキーの隙間 0.42", c=RED, ha="center")
    note(*q(32, 1.8), *q(27.0, 17.6), "USB-C", ha="center")
    note(*q(-34.6, 10.0), *q(-28, 17.6), "縁の厚さ 1.50", ha="center")
    pressed = v.half(s, "R", 1.8)
    q = View(2170, 3660, 74, 24.6, 0)
    draw(
        q,
        {"R_" + a: b for a, b in pressed.items()},
        "x",
        v.USB_X,
        clip=(70, 24.6, -1, 82, 37, 6.6),
    )
    txt(2170, 3072, "キーを底まで押したときの拡大", 27, True)
    z0 = s.face
    dim(q(Y0, 0.25), q(Y0, 3.41), 34, "3.16")
    note(
        *q(28.9, z0 - 0.025),
        *q(25.0, 6.72),
        "スイッチ枠との隙間 0.05\n（黒い絶縁フィルムを貼る）",
        c=RED,
    )
    note(
        *q(33.0, z0 + 0.04),
        *q(33.0, 6.72),
        "キャップの裾まで 0.129",
        c=RED,
        ha="center",
    )
    note(*q(31, 0.1), *q(30.0, -0.75), "銘板 0.20（ステンレス）", ha="right")
    note(*q(32, 1.8), *q(33.0, -0.75), "USB-C のシェル")

    # 4. Lugs and screws ----------------------------------------------------------
    y4 = 3890
    head(y4, "④ 縁の中に収めた軸と、隠しネジ")
    k = 56
    q = View(330, 4640, k, 0, 0)
    draw(q, A[180], "y", 34.1, clip=(-3.6, 33, -1, 3.8, 36, 12))
    txt(75, 3980, "180°（y = 34.1 右の耳）", 27, True)
    note(*q(0, h), *q(1.7, h + 1.35), "φ1.6 軸")
    dim(q(-2.3, h), q(-2.3, h + s.lug), -24, f"{s.lug:.2f}")
    note(*q(0, 3), *q(-1.6, -0.75), "平らな面が当たり 180° で止まる", c=RED)
    q = View(840, 4680, 40, 0, 0)
    draw(q, A[0], "y", 34.1, clip=(-3, 33, -1, 6, 36, 20))
    txt(770, 3980, "0°", 27, True)
    q = View(1290, 4680, 96, 32.2, 3.9)
    draw(q, A[180], "x", 0.03, clip=(-1, 32.2, 4.2, 1, 40, 12))
    txt(1230, 3980, "軸に沿った断面（180°・後ろ側）", 27, True)
    note(
        *q(34.0, h),
        *q(32.5, 9.95),
        "φ1.6 × 1.18 ステンレス軸（内側から差し込む）",
        ha="left",
    )
    note(*q(35.15, h), *q(35.75, 7.3), "外側の皮 0.30\n外から穴は見えない", c=RED)
    note(*q(33.5, 7.0), *q(35.75, 8.6), "目隠し板の端が\n軸の抜け止め", c=BLUE)
    note(*q(34.1, h - 1.3), *q(35.75, 5.4), "右の耳 0.60")
    note(*q(34.9, h - 1.4), *q(35.75, 6.1), "左の耳 0.80")
    q = View(2120, 4650, 84, -35.6, 0)
    draw(q, A[180], "x", 25.5, clip=(20, -35.6, -1, 31, -26.2, 6.4))
    txt(2120, 3980, "隠しネジ（x = 25.5・手前側）", 27, True)
    note(
        *q(-30.3, 0.5), *q(-31.6, -0.62), "M1.6 × 2.5 低頭・計 4 本", c=RED, ha="right"
    )
    note(*q(-28.2, -0.05), *q(-27.6, -0.62), "ゴム足が頭を隠す", c=RED)
    note(*q(-29.2, 2.2), *q(-26.0, 2.2), "裏面の鋼製ナット\nねじの掛かり 1.70", s=24)
    note(
        *q(-33.2, 2.9), *q(-34.6, 6.9), "手前の段で前後の位置を決める", ha="left", s=24
    )

    fig.canvas.draw()
    save(Image.fromarray(np.asarray(fig.canvas.buffer_rgba())), "cross_sections", 2240)
    plt.close(fig)


if __name__ == "__main__":
    (v.ROOT / ".scratch").mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True, parents=True)
    sections()
    exterior()
