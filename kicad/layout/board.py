# SPDX-License-Identifier: MIT
"""Recreate the product from the netlist, Step 1 slices and reviewed track vertices."""

import json
import os
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew as p

base = Path(".scratch/a2")
edge, pos, comps, nets, ant, contacts, thickness, heads = json.loads(
    (base / "data.json").read_text()
)
b = p.BOARD()
b.SetCopperLayerCount(4)
b.GetDesignSettings().SetBoardThickness(p.FromMM(thickness))


def pt(x, y):
    return p.VECTOR2I(round(1e6 * x), round(-1e6 * y))


for u, v in zip(edge, edge[1:]):  # noqa: RUF007 - KiCad bundles Python 3.9
    l = p.PCB_SHAPE(b)
    l.SetShape(p.SHAPE_T_SEGMENT)
    l.SetStart(pt(*u))
    l.SetEnd(pt(*v))
    l.SetLayer(p.Edge_Cuts)
    l.SetWidth(p.FromMM(0.05))
    b.Add(l)
parts = {e.get("ref"): e for e in ET.parse(base / "nano.xml").find("components")}
net = {}
pins = {}
for k, ns in nets.items():
    if k.startswith("unconnected-"):
        k = k.replace("/", "{slash}")
    n = p.NETINFO_ITEM(b, k)
    b.Add(n)
    net[k.split("/")[-1]] = n
    for r, t in ns:
        pins[r, t] = n
for ref, (x, y, rot) in pos.items():
    lib, name = comps[ref]["footprint"].split(":")
    d = (
        Path("kicad/lib")
        if lib == "nano"
        else Path(os.environ["KICAD10_FOOTPRINT_DIR"])
    )
    f = p.FootprintLoad(str((d / (lib + ".pretty")).resolve()), name)
    b.Add(f)
    f.SetReference(ref)
    f.SetFPIDAsString(comps[ref]["footprint"])
    e = parts[ref]
    f.SetPath(p.KIID_PATH(e.find("sheetpath").get("tstamps") + e.findtext("tstamps")))
    for field in e.findall("fields/field"):
        f.SetField(field.get("name"), field.text or "")
        f.GetField(field.get("name")).SetVisible(False)
    f.SetValue(comps[ref]["value"])
    f.SetDNP(comps[ref]["dnp"])
    f.SetExcludedFromBOM(False)
    f.SetExcludedFromPosFiles(False)
    f.SetSheetfile(comps[ref]["Sheetfile"])
    f.SetSheetname(comps[ref]["Sheetname"])
    f.Reference().SetVisible(False)
    f.Value().SetVisible(False)
    f.SetPosition(pt(x, y))
    if not (ref.startswith("H") or ref.startswith("SW") and int(ref[2:]) <= 24):
        f.Flip(f.GetPosition(), p.FLIP_DIRECTION_LEFT_RIGHT)
    f.Rotate(f.GetPosition(), p.EDA_ANGLE(rot, p.DEGREES_T))
    if ref == "U1":
        for graphic in list(f.GraphicalItems()):
            if (
                graphic.GetLayer() == p.B_SilkS
                and graphic.GetBoundingBox().GetRight() > p.FromMM(106)
            ):
                f.Remove(graphic)
    for a in f.Pads():
        k = (ref, a.GetNumber())
        if k in pins:
            a.SetNet(pins[k])
layers = [p.B_Cu, p.In2_Cu, p.F_Cu, p.In1_Cu]


def rect(x, y, X, Y):
    return [(x, y), (X, y), (X, Y), (x, Y)]


def zone(i, points, name="", keep=False, priority=0, gap=0.16):
    z = p.ZONE(b)
    z.SetLayer(layers[i])
    z.SetZoneName(name)
    z.SetIsRuleArea(keep)
    if keep:
        z.SetDoNotAllowFootprints(False)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowPads(name not in ("Chassis", "Screw head"))
        z.SetDoNotAllowZoneFills(True)
    else:
        z.SetNet(net[name])
        z.SetAssignedPriority(priority)
        z.SetMinThickness(p.FromMM(0.12))
        z.SetLocalClearance(p.FromMM(gap))
        z.SetPadConnection(
            p.ZONE_CONNECTION_THERMAL if i == 2 else p.ZONE_CONNECTION_FULL
        )
        z.SetThermalReliefGap(p.FromMM(0.23))
        z.SetThermalReliefSpokeWidth(p.FromMM(0.35))
        z.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS)
    z.Outline().NewOutline()
    for x, y in points:
        z.AppendCorner(pt(x, y), -1)
    b.Add(z)


for i in range(4):
    zone(i, rect(ant[0], ant[1], ant[3], ant[4]), "Antenna", True)
    zone(i, rect(0, -34, 109, 34), "GND", gap=0.4 if i == 0 else 0.16)
for ring in contacts:
    zone(0, ring[:-1], "Chassis", True)
for ring in heads:
    zone(2, ring[:-1], "Screw head", True)
guard = [
    (85.45, -2.93),
    (85.45, -1.94),
    (86, -1.94),
    (86, -0.6),
    (87.4, -0.6),
    (87.4, 0.68),
    (91.53, 0.68),
    (91.53, -4.48),
    (85.95, -4.48),
    (85.95, -2.93),
]
zone(0, guard, "BAT_S", priority=3, gap=0.13)
zone(1, rect(85.98, -4.48, 91.48, 0.64), "BAT_S", priority=3)
zone(0, rect(90.7, -30, 102.4, -19.24), "GND", priority=2, gap=0.12)
# Epson FC-135, p.4: the space between the two lands stays bare.
x, y, _ = pos["Y1"]
zone(0, rect(x - 0.75, y - 0.9, x + 0.75, y + 0.9), "Crystal", True)


def trace(n, i, w, *pts):
    for u, v in zip(pts, pts[1:]):  # noqa: RUF007 - KiCad bundles Python 3.9
        t = p.PCB_TRACK(b)
        t.SetLayer(layers[i])
        t.SetStart(pt(*u))
        t.SetEnd(pt(*v))
        t.SetWidth(p.FromMM(w))
        t.SetNet(net[n])
        b.Add(t)


def via(n, x, y):
    t = p.PCB_VIA(b)
    t.SetPosition(pt(x, y))
    t.SetWidth(p.FromMM(0.45))
    t.SetDrill(p.FromMM(0.2))
    t.SetLayerPair(p.F_Cu, p.B_Cu)
    t.SetNet(net[n])
    b.Add(t)


for item in json.loads(Path("kicad/layout/traces.json").read_text()):
    if len(item) == 3:
        via(*item)
    else:
        trace(*item)


def legend(x, y, label, angle=0, size=1):
    obj = p.PCB_TEXT(b)
    obj.SetText(label)
    obj.SetLayer(p.B_SilkS)
    obj.SetMirrored(True)
    obj.SetTextSize(pt(size * 0.8, -size))
    obj.SetTextThickness(p.FromMM(0.15))
    obj.SetTextAngleDegrees(angle)
    obj.SetPosition(pt(x, y))
    b.Add(obj)


for row in [
    (46, 13, "nano   2A2", 0, 2),
    (52, 7.6, "USB OFF   /   CHECK BAT+ AND JP4 BAT >= +3.0V"),
    (52, 3.94, "VERIFY POLARITY BEFORE BRIDGING JP4"),
    (58, 1.55, "LAY WIRES TO CELL  >>   SOLDER <=1.3mm"),
    (74, 1.6, "BAT+"),
    (74, -0.3, "TS"),
    (74, -2.15, "NTC-"),
    (82, -1.5, "BAT-"),
    (76.1, -4.84, "1 SWDIO"),
    (76.1, -7.38, "SWDCLK"),
    (70, -9.92, "VDD MEASURE ONLY"),
    (76.1, -12.46, "GND"),
    (70, -15, "RESET NO 3V3 DRIVE"),
    (93.1, 3.25, "BAT"),
    (88.85, 4.95, "JP4", 90),
    (92.5, 21.1, "JP3 CUT"),
    (92.5, 22.9, "TO METER"),
    (95, 8.3, "1   7"),
    (90, 10.1, "2"),
    (94.3, 15.1, "3"),
    (100.2, 15.4, "4"),
    (84.1, 12.6, "5"),
    (86.55, -12.7, "6"),
    (83.55, -12.7, "8"),
    (48, -4.18, "TP1 VBUS     TP2 VBAT     TP3 VSW     TP4 EN"),
    (48, -8, "TP5 ISET     TP6 VBUS_NRF     TP7 GND     TP8 GND"),
    (94, 26, "AUTO"),
    (94, 24.25, "OFF"),
    (7, 0, "nano    /    REV 2A2", 90, 1.6),
]:
    legend(*row)


def stable(obj, key):
    obj.SetUuid(p.KIID(str(uuid.uuid5(uuid.NAMESPACE_URL, "nano/board/" + key))))


for fp in b.GetFootprints():
    ref = fp.GetReference()
    stable(fp, ref)
    for tag, items in [
        ("pad", fp.Pads()),
        ("field", fp.GetFields()),
        ("shape", fp.GraphicalItems()),
        ("rule", fp.Zones()),
    ]:
        for idx, item in enumerate(items):
            stable(item, f"{ref}/{tag}/{idx}")
for tag, items in [
    ("route", b.GetTracks()),
    ("draw", b.GetDrawings()),
    ("zone", b.Zones()),
]:
    for idx, item in enumerate(items):
        stable(item, f"{tag}/{idx}")
p.SaveBoard("kicad/nano/nano.kicad_pcb", b)
# JLC04101H-3313. The factory tables round the finished thickness to 1.00.
boardfile = Path("kicad/nano/nano.kicad_pcb")
stack = """(stackup
(layer "F.SilkS" (type "Top Silk Screen"))
(layer "F.Paste" (type "Top Solder Paste"))
(layer "F.Mask" (type "Top Solder Mask") (color "Black") (thickness 0.01524))
(layer "F.Cu" (type "copper") (thickness 0.035))
(layer "dielectric 1" (type "prepreg") (thickness 0.0994) (material "3313 RC57%"))
(layer "In1.Cu" (type "copper") (thickness 0.0152))
(layer "dielectric 2" (type "core") (thickness 0.7000) (material "NP-155F"))
(layer "In2.Cu" (type "copper") (thickness 0.0152))
(layer "dielectric 3" (type "prepreg") (thickness 0.0994) (material "3313 RC57%"))
(layer "B.Cu" (type "copper") (thickness 0.035))
(layer "B.Mask" (type "Bottom Solder Mask") (color "Black") (thickness 0.01524))
(layer "B.Paste" (type "Bottom Solder Paste"))
(layer "B.SilkS" (type "Bottom Silk Screen"))
(copper_finish "ENIG") (dielectric_constraints yes))"""
boardfile.write_text(
    boardfile.read_text().replace("(setup\n", "(setup\n" + stack + "\n", 1)
)
