# SPDX-License-Identifier: MIT
"""Read back KiCad geometry, using Step 1 coordinates, in mm."""

import json
import sys

import pcbnew as p


def xy(a):
    return [a.x / 1e6, -a.y / 1e6]


def poly(o):
    return [xy(o.CPoint(j)) for j in range(o.PointCount())]


def polygons(shape):
    return [poly(shape.COutline(j)) for j in range(shape.OutlineCount())]


b = p.LoadBoard(sys.argv[1])
layers = [p.F_Cu, p.In1_Cu, p.In2_Cu, p.B_Cu]


def net(v):
    return v.GetNetname().split("/")[-1]


def layer(v):
    return layers.index(v.GetLayer())


fps = {}
pads = []
bridges = {}
for f in b.GetFootprints():
    ref = f.GetReference()
    fps[ref] = [*xy(f.GetPosition()), f.GetOrientationDegrees(), layer(f)]
    for item in f.GraphicalItems():
        if item.GetLayer() == p.B_Cu:
            box = item.GetBoundingBox()
            bridges[ref] = [box.GetWidth() / 1e6, box.GetHeight() / 1e6]
    for a in f.Pads():
        l = p.B_Cu if f.IsFlipped() else p.F_Cu
        w, h = p.ToMM(a.GetSize())
        if round(a.GetOrientationDegrees()) % 180:
            w, h = h, w
        pads.append(
            {
                "r": ref,
                "k": a.GetNumber(),
                "n": net(a),
                "xy": xy(a.GetPosition()),
                "size": [w, h],
                "drill": p.ToMM(a.GetDrillSize()),
                "layers": [
                    i
                    for i, j in enumerate(layers)
                    if a.IsOnLayer(j) and a.GetAttribute() != p.PAD_ATTRIB_NPTH
                ],
                "mask": a.IsOnLayer(p.B_Mask if f.IsFlipped() else p.F_Mask),
                "paste": a.IsOnLayer(p.B_Paste if f.IsFlipped() else p.F_Paste),
                "shape": polygons(a.GetEffectivePolygon(l)),
            }
        )
tracks = []
vias = []
for t in b.GetTracks():
    if isinstance(t, p.PCB_VIA):
        vias.append(
            [
                net(t),
                xy(t.GetPosition()),
                t.GetWidth(p.F_Cu) / 1e6,
                t.GetDrillValue() / 1e6,
                t.IsTented(p.F_Cu),
                t.IsTented(p.B_Cu),
            ]
        )
    else:
        tracks.append(
            [net(t), layer(t), t.GetWidth() / 1e6, xy(t.GetStart()), xy(t.GetEnd())]
        )
zones = []
keep = []
for z in b.Zones():
    if z.GetIsRuleArea():
        keep.append([z.GetZoneName(), layer(z), polygons(z.Outline())])
    else:
        zones.append([net(z), layer(z), polygons(z.GetFilledPolysList(z.GetLayer()))])
silk = [
    v.GetText()
    for v in b.GetDrawings()
    if isinstance(v, p.PCB_TEXT) and v.GetLayer() == p.B_SilkS
]
edges = [
    [xy(v.GetStart()), xy(v.GetEnd())]
    for v in b.GetDrawings()
    if v.GetLayer() == p.Edge_Cuts
]
print(
    json.dumps(
        {
            "fps": fps,
            "bridges": bridges,
            "pads": pads,
            "tracks": tracks,
            "vias": vias,
            "zones": zones,
            "keep": keep,
            "silk": silk,
            "edges": edges,
            "thickness": b.GetDesignSettings().GetBoardThickness() / 1e6,
        }
    )
)
