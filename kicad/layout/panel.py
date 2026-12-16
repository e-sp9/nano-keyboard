# SPDX-License-Identifier: MIT
"""Generate a one-up panel from the checked KiCad board. No ordering API."""

import json
import shutil
import uuid
from pathlib import Path

import pcbnew as p


def stable(obj, tag):
    obj.SetUuid(p.KIID(str(uuid.uuid5(uuid.NAMESPACE_URL, "nano/panel/" + tag))))


root = Path("kicad/nano")
out = Path(".scratch/a2")
b = p.LoadBoard(str(root / "nano.kicad_pcb"))
fps = {f.GetReference(): f for f in b.GetFootprints()}


def pt(x, y):
    return p.VECTOR2I(round(x * 1e6), round(-y * 1e6))


def xy(point):
    return point.x / 1e6, -point.y / 1e6


def mm(n):
    return p.FromMM(n)


def line(a, c):
    item = p.PCB_SHAPE(b)
    stable(item, f"edge/{a}/{c}")
    item.SetShape(p.SHAPE_T_SEGMENT)
    item.SetStart(pt(*a))
    item.SetEnd(pt(*c))
    item.SetLayer(p.Edge_Cuts)
    item.SetWidth(mm(0.05))
    b.Add(item)


def path(points):
    for a, c in zip(points, points[1:]):  # noqa: RUF007 - KiCad bundles Python 3.9
        line(a, c)


def fixture(ref):
    f = p.FOOTPRINT(b)
    stable(f, ref)
    f.SetReference(ref)
    f.Reference().SetVisible(False)
    f.Value().SetVisible(False)
    f.SetAttributes(
        p.FP_BOARD_ONLY | p.FP_EXCLUDE_FROM_BOM | p.FP_EXCLUDE_FROM_POS_FILES
    )
    for i, field in enumerate(f.GetFields()):
        stable(field, f"{ref}/field/{i}")
    b.Add(f)
    return f


def circle(fp, x, y, d, layer=None):
    a = p.PAD(fp)
    stable(a, f"tool/{x}/{y}/{layer}")
    a.SetPosition(pt(x, y))
    a.SetShape(p.PAD_SHAPE_CIRCLE)
    a.SetSize(pt(d, -d))
    if layer is None:
        a.SetAttribute(p.PAD_ATTRIB_NPTH)
        a.SetLayerSet(p.PAD.UnplatedHoleMask())
        a.SetDrillSize(pt(d, -d))
    else:
        layers = p.LSET()
        for l in [layer, p.F_Mask if layer == p.F_Cu else p.B_Mask]:
            layers.AddLayer(l)
        a.SetLayerSet(layers)
        a.SetAttribute(p.PAD_ATTRIB_SMD)
        a.SetDrillSize(pt(0, 0))
        a.SetLocalSolderMaskMargin(mm(0.5))
    fp.Add(a)


def label(x, y, text, back=False):
    obj = p.PCB_TEXT(b)
    stable(obj, text)
    obj.SetLayer(p.B_SilkS if back else p.F_SilkS)
    obj.SetMirrored(back)
    obj.SetText(text)
    obj.SetPosition(pt(x, y))
    obj.SetTextSize(pt(0.85, -1))
    obj.SetTextThickness(mm(0.15))
    b.Add(obj)


def copy_pad(fp, a, delta):
    pad = a.ClonePad()
    pad.SetParent(fp)
    stable(pad, f"{fp.GetReference()}/{xy(a.GetPosition())}")
    pad.SetNetCode(0)
    pad.Move(delta)
    fp.Add(pad)
    return pad


# Absolute coordinates on the panel use the lower left of the two rails.
edges = [e for e in b.GetDrawings() if e.GetLayer() == p.Edge_Cuts]
left, low, right, high = [
    f(q)
    for f, q in [
        (min, [xy(e.GetStart())[0] for e in edges]),
        (min, [xy(e.GetStart())[1] for e in edges]),
        (max, [xy(e.GetStart())[0] for e in edges]),
        (max, [xy(e.GetStart())[1] for e in edges]),
    ]
]
origin = (left, low - 11)
b.GetDesignSettings().SetAuxOrigin(pt(*origin))
frame = fixture("TOOLS")
for sign, depth in [(1, 23), (-1, 9)]:
    y = sign * high
    edge = next(e for e in edges if xy(e.GetStart())[1] == xy(e.GetEnd())[1] == y)
    b.Remove(edge)
    rail = y + sign * 2
    end = rail + sign * depth
    x0 = left
    x1 = max(xy(edge.GetStart())[0], xy(edge.GetEnd())[0])
    path([(left, rail), (left, end), (right, end), (right, rail), (x1, rail)])
    # Tabs only along long edges. The fracture line is 0.30 inward.
    tabs = [8.5, 42.5, 75.8, 94.7] if sign > 0 else [8.5, 42.5, 59.5, 75.8]
    for x in tabs:
        l, r = x - 2.8, x + 2.8
        path([(x0, y), (l, y), (l, rail), (x0, rail)])
        line((r, rail), (r, y))
        for j in range(-3, 4):
            circle(frame, x + 0.8 * j, y - sign * 0.30, 0.55)
        x0 = r
    line((x0, y), (x1, y))
    line((x0, rail), (x1, rail))
    for x, s in [(left, 1), (right, -1)]:
        circle(frame, x + 10 * s, end - sign * 4.5, 2)
        for layer in (p.F_Cu, p.B_Cu):
            circle(frame, x + s * 4.5, end - sign * 4.5, 1, layer)
for x, hole in [(22, False), (42, True)]:
    coupon = fixture("PG" + str(int(hole)))
    original = fps["SW1"]
    for a in original.Pads():
        pad = copy_pad(coupon, a, pt(x, 45) - original.GetPosition())
        if hole and a.GetNumber():
            pad.SetAttribute(p.PAD_ATTRIB_PTH)
            pad.SetLayerSet(p.PAD.PTHMask())
            pad.SetDrillSize(pt(0.8, -0.8))
    label(x, 54, "PTH 0.8" if hole else "SMD")
# Duplicate the real recessed connector at the outside of the test strip.
usb = fixture("USBTEST")
offset = pt(0, 45)
pairs = {}
for a in fps["J1"].Pads():
    pad = copy_pad(usb, a, offset)
    ls = pad.GetLayerSet()
    ls.RemoveLayer(p.B_Paste)
    pad.SetLayerSet(ls)
    for group in ["A1 B12", "A4 B9", "B4 A9", "B1 A12"]:
        if a.GetNumber() in group.split():
            if group not in pairs:
                pairs[group] = p.NETINFO_ITEM(b, "TEST_" + group.split()[0])
                b.Add(pairs[group])
            pad.SetNet(pairs[group])
for e in list(b.GetDrawings()):
    if e.GetLayer() != p.Edge_Cuts:
        continue
    (x, y), (u, v) = xy(e.GetStart()), xy(e.GetEnd())
    if x == u == right and min(y, v) > high:
        b.Remove(e)
        line((right, min(y, v)), (right, 45 - 4.62))
        line((right, 45 + 4.62), (right, max(y, v)))
    elif min(x, u) > 100 and max(abs(y), abs(v)) < 5:
        line((x, y + 45), (u, v + 45))
label(91, 45, "USB FIT", True)

# Copy REV_DET, its pad neighbours, the guard and its return vias.
delta = pt(-20, 47)
coupon = fixture("INS")


def witness(name):
    v = p.NETINFO_ITEM(b, "TEST_" + name)
    b.Add(v)
    return v


nets = {name: witness(name) for name in ("BAT_S", "REV_DET", "GND")}


def netname(item):
    return item.GetNetname().split("/")[-1]


for ref in ["Q2", "Q3", "R14"]:
    for a in fps[ref].Pads():
        pad = copy_pad(coupon, a, delta)
        pad.SetNumber(ref + "." + a.GetNumber())
        ls = pad.GetLayerSet()
        ls.RemoveLayer(p.B_Paste)
        pad.SetLayerSet(ls)
        if netname(a) in nets:
            pad.SetNet(nets[netname(a)])
for item in list(b.GetTracks()):
    name = netname(item)
    if name != "REV_DET" and not (name == "BAT_S" and isinstance(item, p.PCB_VIA)):
        continue
    clone = item.Duplicate()
    stable(clone, f"track/{xy(item.GetStart())}/{xy(item.GetEnd())}")
    clone.Move(delta)
    clone.SetNet(nets[name])
    b.Add(clone)
for z in list(b.Zones()):
    if netname(z) != "BAT_S":
        continue
    dup = p.Cast_to_ZONE(z.Duplicate(False))
    stable(dup, "guard/" + str(z.GetLayer()))
    dup.Move(delta)
    dup.SetNet(nets["BAT_S"])
    b.Add(dup)
for l in (p.In1_Cu, p.B_Cu):
    z = p.ZONE(b)
    stable(z, "plane/" + str(l))
    z.SetLayer(l)
    z.SetPadConnection(p.ZONE_CONNECTION_FULL)
    z.SetNet(nets["GND"])
    z.SetLocalClearance(mm(0.4))
    z.SetMinThickness(mm(0.12))
    z.Outline().NewOutline()
    for x, y in [(62, 40), (75, 40), (75, 50), (62, 50)]:
        z.AppendCorner(pt(x, y), -1)
    b.Add(z)
v = p.PCB_VIA(b)
stable(v, "gnd")
v.SetPosition(pt(63, 42))
v.SetWidth(mm(0.45))
v.SetDrill(mm(0.2))
v.SetNet(nets["GND"])
b.Add(v)
label(68.5, 52, "TEST   REV / GUARD / GND", True)
label(52, low - 6.5, "nano   2A2     /     REMOVE RAILS BEFORE FIT")
# The switch and radio are hand-checked against the actual pad positions.
inventory = {}
for ref, fp in fps.items():
    x, y = xy(fp.GetPosition())
    inventory[ref] = {
        "x": x,
        "y": y,
        "angle": fp.GetOrientationDegrees(),
        "bottom": fp.IsFlipped(),
        "dnp": fp.IsDNP(),
        "value": fp.GetValue(),
        "mpn": fp.GetFieldText("MPN"),
        "lcsc": fp.GetFieldText("LCSC"),
        "assembly": fp.GetFieldText("Assembly"),
        "footprint": fp.GetFPIDAsString(),
        "pads": [[a.GetNumber(), *xy(a.GetPosition())] for a in fp.Pads()],
    }
(out / "placement.json").write_text(json.dumps([origin, inventory]))
(out / "fp-lib-table").write_text(
    (root / "fp-lib-table")
    .read_text()
    .replace("${KIPRJMOD}/../lib", "${KIPRJMOD}/../../kicad/lib")
)
for ext in ["kicad_pro", "kicad_dru"]:
    shutil.copyfile(root / ("nano." + ext), out / ("panel." + ext))
p.SaveBoard(str(out / "panel.kicad_pcb"), b)
# Stencil and legend plots only. Keep the library graphics on the editable
# PCB. The 0.18 DRC silk margin allows two 0.12 strokes to grow by 0.015
# on each side, preserving the 0.15 factory minimum gap.
for fp in fps.values():
    if fp.IsDNP():
        for pad in fp.Pads():
            layers = pad.GetLayerSet()
            layers.RemoveLayer(p.B_Paste)
            pad.SetLayerSet(layers)
    for item in fp.GraphicalItems():
        if item.GetLayer() in (p.F_SilkS, p.B_SilkS) and item.GetWidth() == mm(0.12):
            item.SetWidth(mm(0.15))
(out / "stencil").mkdir(exist_ok=True)
p.SaveBoard(str(out / "stencil" / "panel.kicad_pcb"), b)
