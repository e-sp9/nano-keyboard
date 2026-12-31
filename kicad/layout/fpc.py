# SPDX-License-Identifier: MIT
"""Dimensioned flex enquiry drawing. Coordinates in mm, copper side up."""

import json

import numpy as np
import v2_architecture as v


def design():
    leg = v.STEM_X + v.Flex(v.Spec(), 180).offset
    a, b = v.ANCHOR
    up = v.Spec().base - v.ZIF_H / 2
    rise = np.vstack(
        ([(b, v.FPC_Z)], v.ess(b, v.FPC_Z, v.ZIF_Y, up, 2), [(v.ZIF_Y - 2.3, up)])
    )
    tail = a - b + np.linalg.norm(np.diff(rise, axis=0), axis=1).sum()
    span = v.FPC_Y - v.FPC_W / 2 - a
    root = tail + span
    tip = root + 5.5

    def half():
        return [
            (0, tip),
            (leg + 2.75, tip),
            (leg + 2.75, root),
            (leg + 2.45, root),
            (leg + 2.45, tail),
            (leg + 2.75, tail),
            (leg + 2.75, 0),
            (leg - 2.75, 0),
            (leg - 2.75, tail),
            (leg - 2.45, tail),
            (leg - 2.45, root),
            (0, root),
        ]

    def mirror(path):
        return path + [(-x, y) for x, y in reversed(path)]

    slots = []
    for sign in (-1, 1):
        for dx in (-1.5, -0.5, 0.5, 1.5):
            x = sign * (leg + dx)
            slots.append(
                [(x - 0.05, tail), (x + 0.05, tail), (x + 0.05, root), (x - 0.05, root)]
            )
    traces = []
    for k in range(10):
        x = leg - 2.25 + 0.5 * k
        strand = leg - 2 + k // 2 + (0.095 if k % 2 else -0.095)
        y = root + 2.75 + strand - leg
        chamfer = 0.18 + 0.08 * k
        path = [
            (x, 0.2),
            (x, tail - 1.8),
            (strand, tail - 0.5),
            (strand, y - chamfer),
            (strand - chamfer, y),
        ]
        traces.append({"J2": 10 - k, "J3": k + 1, "centreline": mirror(path)})
    return {
        "units": "mm",
        "view": "copper up, right terminal J2",
        "substrate": "PI",
        "finished": 0.07,
        "copper_um": 18,
        "coverlay": "yellow",
        "finish": "gold",
        "stiffener": "PI reverse, thickness includes adhesive",
        "stiffener_thickness": 0.225,
        "stiffener_length": 2.5,
        "contact_width": 0.3,
        "contact_setback": 0.2,
        "coverlay_open": 1.5,
        "contact_end": 1.9,
        "trace_width": 0.09,
        "slot_width": 0.1,
        "ribbon_width": 0.9,
        "outline": mirror(half()),
        "slots": slots,
        "traces": traces,
    }


def write(out):
    d = design()
    (out / "flex.json").write_text(json.dumps(d, indent=2) + "\n")
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="120mm" height="84mm" viewBox="0 0 120 84">',
        '<rect width="120" height="84" fill="white"/>',
        '<g transform="translate(23 74) scale(1 -1)">',
    ]

    def path(points, color, fill="none", width=0.06, closed=True):
        tag = "polygon" if closed else "polyline"
        xy = " ".join(f"{x:.5f},{y:.5f}" for x, y in points)
        lines.append(
            f'<{tag} points="{xy}" stroke="{color}" fill="{fill}" stroke-width="{width}" />'
        )

    path(d["outline"], "#183344", "#f9edb6")
    for s in d["slots"]:
        path(s, "#183344", "white", 0.02)
    for t in d["traces"]:
        path(t["centreline"], "#b45409", width=0.09, closed=False)
        for sign in (-1, 1):
            x = sign * t["centreline"][0][0]
            path([(x, 0.2), (x, 1.9)], "#b45409", width=0.3, closed=False)
    lines.append('</g><g font-family="Helvetica, sans-serif" fill="#173647">')
    for x, y, size, label in [
        (6, 7, 4, "nano   /   Flex 10    ·    fabrication enquiry"),
        (8, 78, 2.6, "J3"),
        (33, 78, 2.6, "J2"),
        (46, 78, 2.3, "10 mm"),
    ]:
        lines.append(f'<text x="{x}" y="{y}" font-size="{size}">{label}</text>')
    lines.append('<path d="M46 74h10" stroke="#173647" stroke-width=".4"/>')
    for i, t in enumerate(
        [
            "01   FLAT PATTERN   /   1:1   /   mm",
            "Copper side up. See flex.json for XY.",
            f"Leg centres {2 * d['outline'][1][0] - 5.5:.3f} apart. Bridge 5.50 wide.",
            "Five 0.90 strips per leg on 1.00 pitch.",
            "Four 0.10 laser slots per leg, 45.25 long.",
            "02   STACK",
            "Single-sided PI, 18 µm Cu, yellow coverlay.",
            "Finished 0.070. No splices, folds or vias.",
            "0.090 traces, pair centres 0.190 apart.",
            "03   BOTH ENDS   /   FH34SRJ-10S",
            "Width 5.50 ±0.05. Gold fingers 0.30 ±0.03.",
            "Pitch 0.50, first centre 0.50 from side.",
            "Setback 0.20. Expose first 1.50 ±0.30.",
            "Reverse PI 2.50 ±0.30 long, 0.225 thick.",
            "Finished 0.295 (accept 0.27 to 0.33).",
            "R0.20 ±0.10 at insertion corners.",
            "Confirm slot kerf and dynamic life before fab.",
        ]
    ):
        lines.append(
            f'<text x="46" y="{14 + i * 3.5}" font-size="2.43" font-weight="{700 if i in (0, 5, 9) else 400}">{t}</text>'
        )
    lines.append("</g></svg>")
    (out / "flex.svg").write_text("\n".join(lines) + "\n")
