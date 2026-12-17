"""Draw the actual project placements, assembly and sliced bearing roads."""

import itertools

import numpy as np
import render_step1 as r
import shapely as sh
import step1_architecture as a
import step2_board as pcb
import step2_case as t
from audit import roads
from nano import mesh
from PIL import Image, ImageColor, ImageDraw
from render_step1 import (
    AMBER,
    BLUE,
    GREEN,
    INK,
    LIGHT,
    ORANGE,
    SILVER,
    SOFT,
    TEAL,
    block,
    dot,
    line,
    txt,
    xz,
)
from step2_print import WORK

F = t.read()
S = F.stack
P = t.assembly(F)
P["main"] = pcb.substrate().translate((0, 0, S.base))
PARTS = {k: v.translate((0, 0, S.base)) for k, v in pcb.components().items()}
P.update(PARTS)


def start(n, title, subtitle):
    r.im = Image.new("RGB", (3120, 2160), "white")
    r.d = ImageDraw.Draw(r.im)
    txt(52, 46, "NANO     /     STEP 02-B      +      " + n, 18, TEAL, True)
    txt(
        1508,
        46,
        "A1 MINI     /     0.4     •     3 mm CELL     /     mm",
        17,
        SOFT,
        False,
        "rm",
    )
    txt(52, 105, title, 37, INK, True)
    txt(52, 158, subtitle, 21, SOFT)
    line(52, 193, 1508, 193)


def plates():
    start(
        "01",
        "試験片で寸法を選んでから、左右の本体を印刷する",
        "上がプレートの奥。左右は同じ形を 2 組印刷し、組み立てるときに片方を平面内で 180° 回します。",
    )
    for i, (name, items) in enumerate(t.layouts(F).items()):
        x = 53 + i * 370
        txt(x, 238, "0" + str(i + 1) + "    step2_" + name + ".3mf", 21, INK, True)
        size = 345
        block(x, 390, x + size, 735, LIGHT)
        for j in range(1, 6):
            pos = size * j / 6
            line(x + pos, 390, x + pos, 735, "white")
            line(x, 390 + pos, x + size, 390 + pos, "white")

        def bed(u, v, x=x, size=size):
            return (x + u * size / 180, 735 - v * size / 180)

        for j, (key, item) in enumerate(items.items()):
            obj = t.on_bed(*item)
            col = TEAL if key.lower().endswith("cover") else BLUE
            for h in (0.25, 0.9, 2, 3.55, 4.2, 5.1, 8.7, 9.25, 10):
                for loop in obj.slice(h).to_polygons():
                    pts = [tuple(round(c * 2) for c in bed(*pt)) for pt in loop]
                    r.d.polygon(
                        pts,
                        fill=col if h == 0.25 else None,
                        outline="white" if h > 0.25 else INK,
                        width=2,
                    )
            if not i:
                u, _, _, U, V, _ = obj.bounding_box()
                X, Y = bed((u + U) / 2, V)
                dot(X, Y - 9, 10, INK)
                txt(X, Y - 9, str(j + 1), 12, "white", True, "mm")
        for j, label in enumerate(
            [
                [
                    "1  電池    2・3  ヒンジ    4  ピン    5  ねじ",
                    "6・7  磁石    8・9  キー 4 個の板と台",
                    "10  固定段    11  端子の板    12  カバー",
                    "13・14  プラグ    15  ねじ試験用の座金",
                ],
                [
                    "基板モック 2 枚。板厚は 1.00。",
                    "片側 24 キー、位置決め穴は 48 個。",
                    "キー側を下にします。",
                ],
                [
                    "青は本体。底板を下にして印刷します。",
                    "緑はカバー。USB-C のある側面を下に",
                    "して印刷し、床と上の縁を立てます。",
                ],
                [
                    "旧版の本体があれば 04 だけで",
                    "モックとカバーが 2 組そろいます。",
                    "本体の印刷条件に合わせます。",
                ],
            ][i]
        ):
            txt(x, 787 + 46 * j, label, 16, INK)
    r.finish(
        "step2_plates",
        "プレートは各 180 × 180。試験片の番号と色は説明用です。試験片の径は、角の切り欠きを手前左にして左から読みます。",
    )


def section():
    start(
        "02",
        "電池の上と横に空間を残し、リードを段の切り欠きに通す",
        "右半分の X–Z 断面。ねじは Y = 16.9、電池と出口は Y = 0 を重ねています。左下は高さを拡大しました。",
    )

    def cut(x, y, scale, x0, y0, keys):
        def pt(u, v):
            return x + (u - x0) * scale, y - v * scale

        for k, c in keys:
            r.polygons(xz(P[k], 0 if k == "pack" else y0), pt, c)
        return pt

    keys = [
        ("body", SILVER),
        ("endcap", GREEN),
        ("liner", BLUE),
        ("pack", AMBER),
        ("insulation", BLUE),
        ("main", TEAL),
    ]
    txt(62, 243, "01    ねじの先はボスの中に収まる", 24, INK, True)
    cut(
        79,
        391,
        12.9,
        0,
        16.9,
        keys
        + [
            ("pcb_screw0", INK),
            ("pcb_screw1", INK),
            ("pcb_screw2", INK),
            ("pcb_screw3", INK),
        ],
    )
    txt(80, 431, "床 0.80", 20, SOFT)
    txt(678, 431, "302535    36 × 24.5 × 3", 21, ORANGE, True, "mm")
    txt(1154, 431, "ねじのかかり 1.50", 20, SOFT)
    line(52, 471, 1508, 471)
    txt(62, 515, "02    電池の右端とリード出口", 23, INK, True)
    # Clip to the magnified field.
    clip = a.box(63.5, -1, -0.1, 81, 1, 6)
    for k, c in keys + [("J2.3", INK)]:
        r.polygons(
            xz(P[k] ^ clip, 0), lambda u, v: (74 + (u - 63.5) * 39, 948 - v * 68), c
        )
    block(
        74 + 2 * 39, 948 - (S.base - 1.4) * 68, 74 + 13.7 * 39, 880, "#d9f1ef", TEAL, 2
    )
    txt(364, 813, "リード", 19, TEAL, True, "mm")
    txt(380, 715, "空き 0.45", 18, INK, True)
    txt(380, 608, "基板 1.00", 19, "white", True)
    txt(360, 923, "床 0.80", 18, INK, True)
    txt(76, 563, "青は上 0.10、下 0.05 の絶縁材", 17, BLUE)
    txt(821, 515, "03    回転側の軸受けと積層方向", 23, INK, True)
    with (WORK / "case" / "plate_1.gcode").open() as file:
        layers = roads(file)
    for z, rows in layers.items():
        if z < S.h - 1.71 or z > S.h + 1.71:
            continue
        prev = z - 0.1
        for u, v, U, V, width in rows:
            if (
                min(v, V) > 12.5
                or max(v, V) < 11.7
                or min(u, U) > 24.5
                or max(u, U) < 19.5
            ):
                continue
            road = sh.LineString([(u, v), (U, V)]).buffer(width / 2)
            cross = road & sh.LineString([(19.8, 12.1), (23.9, 12.1)])
            if cross.is_empty:
                continue
            left, _, right, _ = cross.bounds
            block(
                1021 + (left - 21.7) * 93,
                764 - (z - S.h) * 93,
                1021 + (right - 21.7) * 93,
                764 - (prev - S.h) * 93,
                TEAL if left < 21.7 else BLUE,
                "white",
            )
    dot(1021, 764, 0.75 * 93, LIGHT, INK)
    txt(1021, 764, "φ1.50", 20, INK, True, "mm")
    for j, label in enumerate(
        [
            "本体は床を下に置く",
            "輪の肉厚 0.90",
            "軸の高さで外周 2 本",
            "水平穴は手で仕上げる",
        ]
    ):
        txt(1240, 672 + 50 * j, label, 19, INK, j == 1)
    r.finish(
        "step2_section",
        "右下は G-code の線幅と層厚を矩形で表示。左下の薄緑は配線用に空けた範囲です。リードの曲げと絶縁材の厚さは現物で確認します。",
    )


def exploded():
    start(
        "03",
        "本体に基板を載せ、外側からカバーを差し込む",
        "右半分を手前から見た分解図。電池の上下の絶縁材と配線は省略しています。テープの位置は右の平面図で確認します。",
    )
    canvas = np.asarray(r.im).copy()
    depth = np.full(canvas.shape[:2], -np.inf)

    def draw(obj, colour, dx=0, dz=0):
        m = mesh(obj)
        x, y, z = m.vertices.T
        x = x + dx
        z = z + dz
        X = (166 + 5.60 * (x + 0.46 * y)) * 2
        Y = (813 - 5.75 * (0.61 * y + z)) * 2
        Z = 0.46 * x - y + 0.61 * z
        rgb = np.array(ImageColor.getrgb(colour))
        for tri, n in zip(m.faces, m.face_normals):
            if n @ [0.46, -1, 0.61] <= 0:
                continue
            u, v = X[tri], Y[tri]
            i, j = int(u.min()), int(v.min())
            w, h = int(u.max()) + 1, int(v.max()) + 1
            yy, xx = np.ogrid[j:h, i:w]
            den = (v[1] - v[2]) * (u[0] - u[2]) + (u[2] - u[1]) * (v[0] - v[2])
            if abs(den) < 1e-7:
                continue
            p = ((v[1] - v[2]) * (xx - u[2]) + (u[2] - u[1]) * (yy - v[2])) / den
            q = ((v[2] - v[0]) * (xx - u[2]) + (u[0] - u[2]) * (yy - v[2])) / den
            b = 1 - p - q
            score = p * Z[tri[0]] + q * Z[tri[1]] + b * Z[tri[2]]
            visible = (
                (p >= -1e-6) & (q >= -1e-6) & (b >= -1e-6) & (score > depth[j:h, i:w])
            )
            depth[j:h, i:w][visible] = score[visible]
            canvas[j:h, i:w][visible] = np.clip(
                rgb * (0.68 + 0.38 * (n @ [-0.32, -0.24, 0.91])), 0, 255
            )

    draw(P["body"], SILVER)
    draw(P["pack"], AMBER, dz=25)
    draw(P["main"], TEAL, dz=48)
    for component in PARTS.values():
        draw(component, BLUE, dz=48)
    draw(P["endcap"], GREEN, dx=22, dz=7)
    for k, v in P.items():
        if k.startswith("PG"):
            draw(v, "#d6e4ed", dz=67)
        if k.startswith("pcb_screw"):
            draw(v, INK, dz=59)
        if k.startswith("cap_screw"):
            draw(v, INK, 22, 22)
        if k in a.POLES:
            draw(v, ORANGE)
    draw(t.pins(F), INK)
    r.im = Image.fromarray(canvas)
    r.d = ImageDraw.Draw(r.im)
    for y, label, col in [
        (283, "キー 24 個", INK),
        (481, "基板", TEAL),
        (649, "電池", ORANGE),
        (843, "本体", SOFT),
    ]:
        txt(53, y, label, 19, col, True)
    txt(837, 610, "カバー", 19, TEAL, True)
    line(1035, 231, 1035, 961)
    txt(1070, 256, "金属テープを貼る範囲", 24, INK, True)
    txt(1070, 303, "上が後ろ（＋Y）", 18, SOFT)

    def plan(u, v):
        return 1074 + u * 3.85, 514 - v * 3.85

    def area(x, y, X, Y, c):
        block(*plan(x, Y), *plan(X, y), c)

    area(0, -a.D, 108, a.D, GREEN)
    area(0, -a.D, a.JOIN, a.D, BLUE)
    for y in (-36.15, 36.15):
        area(a.JOIN, y - 2.05, a.JOIN + 5.6, y + 2.05, BLUE)
    area(102.4, -34.5, 108, -14.5, AMBER)
    for y, p in [(18, "N"), (-18, "S")]:
        for x, Y in ((0, y), (76, 2 * y)):
            u, v = plan(x, Y)
            dot(u + 9, v, 12, "white")
            txt(u + 9, v, p, 15, INK, True, "mm")
    for j, (col, label) in enumerate(
        [
            (BLUE, "本体と固定段に貼る"),
            (GREEN, "樹脂カバーには貼らない"),
            (AMBER, "アンテナの周囲は金属禁止"),
        ]
    ):
        block(1075, 712 + j * 48, 1097, 734 + j * 48, col)
        txt(1113, 724 + j * 48, label, 18, INK)
    txt(1074, 888, "N・S は磁石の露出面の極性。", 18, SOFT)
    txt(1074, 928, "左半分はこの図を 180° 回します。", 18, SOFT)
    r.finish(
        "step2_exploded",
        "金属テープは無線試験のときだけ使います。固定段は X = 100.50 まで。端子やねじ、基板、電池や配線に触れないようにします。",
    )


def leads():
    start(
        "04",
        "302535 の余長は、電池の右側で平らに曲げる",
        "右半分の収容部を上から見た図。基板は省略し、裏の端子位置を重ねています。左は図を 180° 回します。",
    )

    def point(x, y):
        return 60 + (x - 17) * 15, 608 - y * 15

    def area(x, y, X, Y, color, edge=None):
        block(*point(x, Y), *point(X, y), color, edge)

    # Exact rib contour in the plane of the leads.
    frame = P["body"] ^ a.box(17, -23, 1, 81, 23, 3)
    r.polygons(frame.slice(2), point, SILVER)
    area(19, -21.5, 76, 21.5, "white")
    area(19.5, -21, 75.5, 21, "#e2eff7", BLUE)
    x, y, _, X, Y, _ = P["pack"].bounding_box()
    area(x, y, X, Y, AMBER, ORANGE)
    txt(*point(47.5, 2), "302535", 38, INK, True, "mm")
    txt(*point(47.5, -1), "36 × 24.5 × 3", 22, INK, False, "mm")
    area(19.5, -8, x - 1, 8, GREEN, TEAL)
    for sign in [-1, 1]:
        lo, hi = sorted([sign * 21, sign * (Y + 1)])
        area(35.5, lo, 59.5, hi, GREEN, TEAL)
        txt(*point(47.5, (lo + hi) / 2), "24 × 7.75", 21, INK, True, "mm")
        lo, hi = sorted([sign * Y, sign * (Y - 4)])
        area(X + 1, lo, 75.5, hi, GREEN, TEAL)
        txt(*point(71, (lo + hi) / 2), "9 × 4", 18, INK, True, "mm")
    txt(*point(24, 0), "9 × 16", 20, INK, True, "mm")
    txt(*point(47.5, 24.3), "絶縁範囲 56 × 42", 19, BLUE, True, "mm")
    txt(*point(70.6, 15), "余長", 19, BLUE, True, "mm")
    line(*point(70.6, 13.8), *point(65.8, 13.8), BLUE, 1)
    line(*point(65.8, 13.8), *point(65.8, 6.5), BLUE, 1)
    line(*point(65.8, 6.5), *point(70.5, 6.5), BLUE, 1)
    # A bundle centreline, not an electrical diagram or a prescribed bend radius.
    curve = [(X, 0), (X + 0.5, 0)]
    for u, v, lo, hi in [
        (66, 2.25, -90, 0),
        (70.5, 4.25, 180, 0),
        (75, 2.25, 180, 270),
    ]:
        radius = 2.25
        for angle in np.radians(np.linspace(lo, hi, 50)):
            curve.append((u + radius * np.cos(angle), v + radius * np.sin(angle)))
    curve.append((77.2, 0))
    for p, q in itertools.pairwise(curve):
        line(*point(*p), *point(*q), BLUE, 7)
    for name in ("J2.1", "J2.2", "J2.3", "J2.4"):
        r.polygons(P[name].slice(S.base - 0.4), point, INK)
    txt(*point(78.6, 5), "BAT+", 16, INK, True, "mm")
    txt(*point(79.2, -5), "BAT−", 16, INK, True, "mm")
    txt(*point(74, -3.7), "TS / NTC−", 14, INK, True, "mm")
    line(1054, 232, 1054, 956)
    for idx, (title, details, col) in enumerate(
        [
            (
                "側面の絶縁材",
                [
                    "緑の 5 枚を絶縁シートに固定。",
                    "高さは粘着層込み 2.5 以下。",
                    "電池の四辺とは 1.0 空けます。",
                ],
                TEAL,
            ),
            (
                "リードの余長",
                [
                    "青線は束の経路の例です。",
                    "電池の上には重ねません。",
                    "出口の幅 6 を空けます。",
                ],
                BLUE,
            ),
            (
                "基板を下ろす前に",
                [
                    "配線がリブや電池を押す場合は",
                    "取り付けを中止してください。",
                    "端子は基板の表示と照合します。",
                ],
                ORANGE,
            ),
        ]
    ):
        top = 286 + idx * 237
        txt(1092, top, title, 24, col, True)
        for j, label in enumerate(details):
            txt(1092, top + 54 + j * 41, label, 16, INK)
    r.finish(
        "step2_leads",
        "電池とリードの最大寸法を測り、メーカー指定の曲げ半径と膨張余裕を優先します。絶縁範囲の右端は X = 75.5、出口の外端は X = 77.2 です。",
    )


def mounted():
    start(
        "05",
        "基板をリブに載せたときの部品の位置",
        "右半分をキー側から見た透視図。キーと基板の上の縁を省き、裏面の部品を重ねています。",
    )

    def plan(x, y):
        return 85 + x * 9.5, 600 - y * 9.5

    block(*plan(0, 38.2), *plan(108, -38.2), LIGHT)
    r.polygons(P["main"].slice(S.base + 0.5), plan, "#d4e9e8", TEAL)
    for k, c in [("body", SILVER), ("endcap", GREEN), ("pack", AMBER)]:
        r.polygons(P[k].slice(S.base - 0.7), plan, c)
    for k, v in PARTS.items():
        r.polygons(v.slice(S.base - 0.15), plan, ORANGE if k.startswith("J2") else BLUE)
    for x, y, *dims, ref in pcb.DATA["holes"]:
        if ref.startswith("H"):
            dot(*plan(x, y), 14, INK)
            dot(*plan(x, y), 6, "white")
        elif ref.startswith("SW") and ref != "SW26":
            dot(*plan(x, y), dims[0] * 4.75, "white", TEAL)
    txt(*plan(47.5, 0), "302535", 28, INK, True, "mm")
    for x, y, name in [(98.45, -24.5, "U1"), (104.5, 0, "J1")]:
        txt(*plan(x, y), name, 21, "white", True, "mm")
    for x, y, label in [(83, 24, "SW25"), (104.6, 24, "SW26"), (78, 1.6, "J2")]:
        line(*plan(x, y), *plan(x - 7, y + 7), INK, 2)
        txt(*plan(x - 7.5, y + 7), label, 19, INK, True, "rm")
    for i, (c, label) in enumerate(
        [
            (SILVER, "本体とリブ"),
            (GREEN, "カバー"),
            (BLUE, "裏面の部品"),
            (ORANGE, "J2 のはんだ"),
            (AMBER, "電池のダミー"),
            (INK, "基板ねじ 4 本"),
        ]
    ):
        y = 307 + 74 * i
        block(1170, y - 13, 1196, y + 13, c)
        txt(1215, y, label, 22, INK, True)
    txt(1170, 814, "リブの切り欠きと J2", 21, INK, True)
    txt(1170, 861, "最小 0.50", 27, ORANGE, True)
    r.finish(
        "step2_mounted",
        "白い小穴はキーの位置決め用です。SW25 は底板の穴、SW26 はカバーの溝に合わせます。電池とリードの位置は非導電性のダミーで試します。",
    )


def clearances():
    start(
        "06",
        "カバーと部品の隙間を断面で見る",
        "右半分の X–Z 断面。緑はカバー、青緑は基板、青は部品の最大外形と実装ずれを含む範囲です。",
    )
    for i, (y, name, keys, gap, notes) in enumerate(
        [
            (
                -24.5,
                "U1　無線モジュール",
                ["U1"],
                "壁まで 0.30",
                [
                    "壁厚 1.20。ねじの遊びで壁へ 0.10",
                    "寄っても 0.20 残ります。",
                ],
            ),
            (
                0,
                "J1　USB-C",
                ["J1"],
                "下端まで 0.10",
                [
                    "基板の裏から下へ 3.00 開けます。",
                    "電池 2 mm 用は中央の幅 9.70 だけ床厚 0.40。",
                ],
            ),
            (
                24,
                "SW26　電源スイッチ",
                ["SW26", "lever"],
                "つまみの下に 0.30",
                [
                    "溝幅 4.60、移動範囲は最大 3.90。",
                    "紙面の手前と奥に各 0.35 残ります。",
                ],
            ),
        ]
    ):
        x0 = 55 + 493 * i
        txt(x0, 251, name, 24, INK, True)
        txt(x0, 299, f"Y = {y:+.2f}", 18, SOFT)

        def pt(u, v, x0=x0):
            return x0 + (u - 97) * 38, 747 - v * 38

        clip = a.box(97, -35, -1, 109, 35, 11)
        for k, c in [("endcap", GREEN), ("main", TEAL), *((k, BLUE) for k in keys)]:
            r.polygons(xz(P[k] ^ clip, y), pt, c)
        line(*pt(97, 0), *pt(109, 0), INK, 2)
        u, v = [(106.65, 3.2), (107, 1.45), (107, 2.55)][i]
        dot(*pt(u, v), 5, ORANGE)
        line(*pt(u, v), *pt(108.65, v), ORANGE, 2)
        line(*pt(108.65, v), *pt(108.65, -1.7), ORANGE, 2)
        line(*pt(108.65, -1.7), x0 + 314, 812, ORANGE, 2)
        txt(x0, 812, gap, 25, ORANGE, True)
        for j, note in enumerate(notes):
            txt(x0, 884 + j * 40, note, 20, INK)
    r.finish(
        "step2_clearances",
        "モックでは SW26 のつまみの上を板厚まで埋め、印刷時の張り出しをなくしています。実際の動きと USB の抜き差しは実物で確認します。",
    )


if __name__ == "__main__":
    mounted()
    clearances()
    plates()
    section()
    exploded()
    leads()
