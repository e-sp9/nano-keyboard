"""Dimensioned drawings of the manifold3d experiment. No GUI required."""

from functools import lru_cache
from unicodedata import normalize

import numpy as np
import step1_architecture as a
from PIL import Image, ImageDraw, ImageFont

S = a.Stack()
P = a.assembly()
OUT = a.ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)
INK = "#182e44"
SOFT = "#51687d"
SILVER = "#a6b7c5"
LIGHT = "#edf2f6"
TEAL = "#007f7b"
GREEN = "#69c5af"
AMBER = "#eeb654"
ORANGE = "#b45b16"
RED = "#c53338"
BLUE = "#38659b"
SCALE = 2
W, H = 1560, 1080


@lru_cache(None)
def font(size, bold):
    family = "ヒラギノ角ゴシック W" + ("6" if bold else "4") + ".ttc"
    try:
        return ImageFont.truetype(normalize("NFD", family), size * SCALE)
    except OSError:
        return ImageFont.truetype("NotoSansCJK-Regular.ttc", size * SCALE, index=0)


def txt(x, y, s, size=22, c=INK, bold=False, anchor="lm"):
    d.text((x * SCALE, y * SCALE), s, font=font(size, bold), fill=c, anchor=anchor)


def line(x, y, X, Y, color=SILVER, w=1):
    d.line((x * SCALE, y * SCALE, X * SCALE, Y * SCALE), color, round(w * SCALE))


def block(x, y, X, Y, color, edge=None, w=1):
    d.rectangle(
        (x * SCALE, y * SCALE, X * SCALE, Y * SCALE),
        fill=color,
        outline=edge,
        width=w * SCALE,
    )


def dot(x, y, r, color, edge=None):
    d.ellipse(
        ((x - r) * SCALE, (y - r) * SCALE, (x + r) * SCALE, (y + r) * SCALE),
        fill=color,
        outline=edge,
        width=2 * SCALE,
    )


def start(n, title, note):
    global im, d
    im = Image.new("RGB", (W * SCALE, H * SCALE), "white")
    d = ImageDraw.Draw(im)
    txt(52, 46, "NANO     /     STEP 01      +      " + n, 18, TEAL, True)
    txt(
        1508,
        46,
        "4 × 12    •    17.00     •     NOMINAL     /     mm",
        17,
        SOFT,
        False,
        "rm",
    )
    txt(52, 105, title, 37, INK, True)
    txt(52, 158, note, 21, SOFT)
    line(52, 193, 1508, 193)


def finish(name, foot):
    line(52, 1000, 1508, 1000)
    txt(52, 1038, foot, 18, SOFT)
    im.resize((W, H), Image.Resampling.LANCZOS).save(OUT / (name + ".png"))


def polygons(section, xy, color, edge=INK):
    for points in section.to_polygons():
        pts = [
            (round(x * SCALE), round(y * SCALE)) for x, y in (xy(*p) for p in points)
        ]
        d.polygon(pts, fill=color, outline=edge, width=2)


def xz(p, y):
    return p.rotate((-90, 0, 0)).slice(-y)


def section():
    start(
        "01    /    SECTION",
        "電池の厚さに合わせて、底トレイの深さを変える",
        "右半分の断面。寸法の基準は底板の外面。2 種類のケースで同じ 1.00 mm 厚の基板を使う。",
    )
    txt(52, 240, "A    電池の上に 0.37 mm の空間を残す", 23, INK, True)

    def xy(x, z):
        return 55 + (x - 18) * 19, 482 - z * 19

    cut = a.box(18, -38, -1, 69, 38, 12)
    for z in (0, 0.8, S.base, S.face, S.h):
        line(55, xy(0, z)[1], 1024, xy(0, z)[1])
    for k, color in [
        ("tray", SILVER),
        ("pad", ORANGE),
        ("pack", AMBER),
        ("main", GREEN),
        ("insulation", TEAL),
    ] + [(f"PG{i:02}", "#d5e1eb") for i in range(7, 11)]:
        polygons(xz(P[k] ^ cut, 8.5), xy, color)
    for x in (25.5, 42.5, 59.5):
        for u, _, r in a.PEG:
            block(*xy(x + u - r, S.face), *xy(x + u + r, S.face - 0.6), TEAL)
        X, Y = xy(x, S.face + a.KEY - a.TRAVEL)
        line(X - 115, Y, X + 115, Y, BLUE, 2)
        txt(X, Y - 21, "↓   1.80", 16, BLUE, True, "mm")
    txt(*xy(45, 1.85), "203040    /    2.00", 18, INK, True, "mm")
    txt(
        55,
        531,
        "Y = 8.5     •     ボスは前後から投影。青線は底打ち時のキー上端。",
        18,
        SOFT,
    )
    txt(1070, 235, "層の厚さ", 18, SOFT, True)
    for i, (k, v) in enumerate(
        [
            ("縁までの余裕", "0.251"),
            ("キー", "4.129"),
            ("共通基板", "1.00"),
            ("絶縁と空間", "0.47"),
            ("電池", "2.00  /  3.00"),
            ("固定材と底板", "0.85"),
            ("片側の厚さ", "8.70  /  9.70"),
        ]
    ):
        y = 281 + i * 43
        txt(1070, y, k, 19, INK, i == 6)
        txt(1500, y, v, 21, TEAL if i == 6 else INK, True, "rm")
        if i == 5:
            line(1070, y + 20, 1500, y + 20)
    line(52, 593, 1508, 593)
    txt(55, 643, "B    USB-C を基板の裏から 0.80 mm 沈める", 23, INK, True)

    def side(x, z):
        return 55 + (x - 93) * 28, 949 - z * 28

    mask = a.box(93, -1, -1, 116, 1, 11)
    for k, color in [
        ("tray", SILVER),
        ("endcap", "#afdce6"),
        ("main", GREEN),
        ("USB", AMBER),
    ]:
        polygons(xz(P[k] ^ mask, 0), side, color)
    polygons(xz(a.cable(S, 5) ^ mask, 0), side, LIGHT)
    line(55, 952, 702, 952, INK, 2)
    txt(*side(104.3, S.usb_axis), "USB-C", 19, INK, True, "mm")
    txt(*side(111.9, S.usb_axis), "外被 5.0", 18, INK, True, "mm")
    txt(*side(96.4, 5.2), "主基板", 18, TEAL, True, "mm")
    txt(*side(104.8, 6.5), "樹脂", 18, INK, True, "mm")
    txt(757, 719, "2 mm の電池と標準の足で、端子中心は机上 2.64 mm。", 21, INK, True)
    txt(757, 768, "外被厚 5.0 mm なら机まで 0.14 mm。6.5 mm なら 0.61 mm 重なる。", 19)
    txt(757, 820, "厚いプラグを使う場合は、足の出を 0.10 から 0.80 mm に増やす。", 19)
    txt(757, 900, "標準の足で閉じた厚さ    17.60  /  19.60 mm", 24, TEAL, True)
    finish(
        "step1_section",
        "厚さは公称値。USB-C の図は Y = 0 の断面で、プラグは外被のみ。電池の寸法には保護回路と外装を含める。",
    )


def plan():
    start(
        "02    /    PACKING",
        "右半分の部品配置と、外端の樹脂カバー",
        "キー側から透かして見る。左半分は基板を 180° 回し、閉じたときにホールセンサーと相手の磁石を合わせる。",
    )

    def xy(x, y):
        return 65 + x * 9.65, 592 - y * 9.65

    def area(bounds, col, edge=INK):
        x, y, _, X, Y, _ = bounds
        block(*xy(x, Y), *xy(X, y), col, edge)

    area((0, -a.D, 0, a.W, a.D, 0), SILVER)
    area((94.5, -a.D, 0, a.W, a.D, 0), "#9ed9e8")
    polygons(P["main"].slice(S.base + 0.5), xy, LIGHT, SOFT)
    for x, y in a.SEATS:
        area((x - 8.15, y - 8.15, 0, x + 8.15, y + 8.15, 0), None, "#c3cfd8")
    area(P["insulation"].bounding_box(), "#fff3d4", ORANGE)
    for k, v in P.items():
        if k.startswith(("RC", "D")) or k in (
            "BQ21040",
            "XC6206",
            "NTC",
            "AO3401A",
            "crystal",
            "LED",
            "SiP32431",
            "USBLC6",
            "fuse",
            "leads",
            "reset",
        ):
            area(v.bounding_box(), "#aec2dd")
    for k, col in [("pack", AMBER), ("Raytac", GREEN), ("Hall", RED)]:
        area(P[k].bounding_box(), col)
    area((102, -34.5, 0, 105.8, -14.5, 0), "#70d5ef", TEAL)
    polygons(P["USB"].slice(S.base - 0.3), xy, AMBER)
    polygons(P["slide"].slice(S.base - 0.4), xy, TEAL)
    for i in range(len(a.SEATS)):
        for contour in P[f"PG{i:02}"].slice(S.face - 0.3).to_polygons():
            X, Y = xy(*contour.mean(axis=0))
            dot(X, Y, 5.5, TEAL, "white")
    for i in range(2):
        for k in ("open", "close"):
            area(P[k + str(i)].bounding_box(), RED)
    dot(*xy(a.HALL_X, -12), 19, RED)
    for x, y in a.SCREWS:
        X, Y = xy(x, y)
        dot(X, Y, 13, INK)
        line(X - 6, Y, X + 6, Y, "white", 2)
        line(X, Y - 6, X, Y + 6, "white", 2)
    for i in range(5):
        dot(*xy(84, -15 + i * 2.54), 6, BLUE)
    for x, y, t in [
        (45, 2, "203040   /   40 × 30"),
        (45, -2, "2.00 mm"),
        (45, 18, "62 × 42"),
        (96.2, -24.5, "BLE"),
        (104, 0, "USB"),
        (86, -19, "SWD"),
    ]:
        txt(*xy(x, y), t, 16, INK, True, "mm")
    for y in (-36.1, 36.1):
        area((-1.7, y - 1.9, 0, 1.7, y + 1.9, 0), BLUE)
    for i, (c, label, sub) in enumerate(
        [
            (TEAL, "位置決めボス", "各キーに 2 本ずつ"),
            (AMBER, "電池と USB-C", "主基板の裏側に配置"),
            (GREEN, "無線モジュール", "15.50 × 10.50"),
            ("#70d5ef", "アンテナの下", "全層で銅箔を除く"),
            ("#aec2dd", "電源・制御部品", "上下の列にダイオード"),
            (RED, "磁石とセンサー", "外端の四角がセンサー"),
            (INK, "皿ねじ 6 本", "前後の枠を底から固定"),
            (BLUE, "ヒンジと SWD 端子", "折り目に軸、右に 5 端子"),
        ]
    ):
        y = 258 + 90 * i
        dot(1156, y, 8, c)
        txt(1180, y, label, 20, INK, True)
        txt(1180, y + 32, sub, 18, SOFT)
    finish(
        "step1_packing",
        "単位 mm。配線前の部品配置。青緑の丸は基板内のボス。電池の上に部品は実装しない。",
    )


def hinges():
    start(
        "03    /    KINEMATICS",
        "1 軸なら閉じ切れる。2 軸は途中で端面とキーが重なる",
        "Y = 34.4 の実断面。2 軸のリンクは端部から投影。橙はステンレスピン、赤は断面の重なり。",
    )
    f, pin, bar = a.h2(S)
    rows = list(a.sweep_h2(S, np.linspace(0, 180, 721)))
    good = list(a.sweep_h1(S, P, np.linspace(0, 180, 721)))
    for j, (fr, p) in enumerate([(P["frame"], a.pins(S)), (f, pin)]):
        y = 250 + j * 300
        txt(55, y, ["H1    /    1 軸", "H2    /    2 軸"][j], 24, INK, True)
        txt(55, y + 49, ["ナックル R1.70", "軸間 8.70"][j], 20, SOFT)
        txt(55, y + 88, ["上に 1.70 突出", "突出 0.00"][j], 20, SOFT)
        txt(55, y + 147, ["干渉なし", "干渉あり"][j], 24, [TEAL, RED][j], True)
        fixed = a.opposite(fr + P["tray"])
        for i, t in enumerate([0, 90, 180]):
            x = 480 + i * 405
            txt(x, y - 21, ["展開 180°", "中間 90°", "閉 0°"][i], 18, SOFT, True, "mm")
            z = S.h

            def move(obj, j=j, z=z, t=t):
                return a.double_pivot(obj, S, t) if j else a.fold(obj, 0, z, t)

            def xy(u, v, x=x, y=y):
                return x + 10 * u, y + 205 - 10 * v

            mask = a.box(-18, 33, -0.1, 18, 37, 19)
            moving = move(fr + P["tray"])
            for side, color in [
                (fixed, SILVER),
                (moving, GREEN),
                (fixed ^ moving, RED),
            ]:
                polygons(xz(side ^ mask, 34.4), xy, color)
            if j:
                polygons(xz(a.fold(bar, -z / 2, z / 2, t / 2), 37.5), xy, None, ORANGE)
                polygons(xz(a.opposite(pin), 34.4), xy, AMBER)
            polygons(xz(move(p), 34.4), xy, AMBER)
            txt(
                x,
                y + 237,
                f"{[good, rows][j][t * 4][1]:.3f} mm³",
                19,
                RED if j and t == 90 else TEAL,
                True,
                "mm",
            )
    line(52, 816, 1508, 816)
    txt(55, 862, "H2    左右の重なり体積", 20, INK, True)
    t_peak, v_peak, _ = max(rows, key=lambda row: row[1])
    txt(55, 912, f"最大 {v_peak:.3f} mm³", 26, RED, True)
    txt(55, 953, f"開き角 {180 - t_peak:.2f}°", 19, SOFT)
    for t, b, c in rows:
        x = 390 + t * 6
        line(x, 947, x, 947 - b * 0.38, RED, 2)
    for n in [180, 135, 90, 45, 0]:
        txt(390 + (180 - n) * 6, 971, str(n) + "°", 16, SOFT, False, "mm")
    finish(
        "step1_hinge_kinematics",
        "電池 2 mm 仕様の全幅での体積。0.25° 刻みの 721 姿勢。H2 は左右等角の理想同期、剛体リンク、角形端面を仮定。",
    )


if __name__ == "__main__":
    section()
    plan()
    hinges()
