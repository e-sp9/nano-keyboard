# SPDX-License-Identifier: MIT
"""Recreate the product from the netlist, CAD contours and reviewed track vertices."""

import json
import os
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import pcbnew as p

base = Path(".scratch/a2")
edge, pos, comps, nets = json.loads((base / "data.json").read_text())
b = p.BOARD()
b.SetCopperLayerCount(2)
b.GetDesignSettings().SetBoardThickness(p.FromMM(0.8))


def pt(x, y):
    return p.VECTOR2I(round(1e6 * x), round(-1e6 * y))


def outline_line(u, v):
    l = p.PCB_SHAPE(b)
    l.SetShape(p.SHAPE_T_SEGMENT)
    l.SetStart(pt(*u))
    l.SetEnd(pt(*v))
    l.SetLayer(p.Edge_Cuts)
    l.SetWidth(p.FromMM(0.05))
    b.Add(l)


panel = "--panel" in sys.argv
if panel:
    b.GetDesignSettings().SetAuxOrigin(pt(-101.85, -32.9))


def shift(x):
    return x - 0.2 if panel and x < 0 else x


tabs = (-25, -4, 15)
for sign, points in zip((1, -1), edge):
    for a, c in zip(points, points[1:] + points[:1]):
        if panel and a[0] == c[0] == 0.9:
            cuts = [-32.9] + [y + d for y in tabs for d in (-3.6, 3.6)] + [33.65]
            for y, Y in zip(cuts[::2], cuts[1::2]):
                outline_line((shift(sign * 0.9), y), (shift(sign * 0.9), Y))
        else:
            outline_line((shift(sign * a[0]), a[1]), (shift(sign * c[0]), c[1]))
if panel:
    for i, y in enumerate(tabs):
        for k in (-1, 1):
            l = p.PCB_SHAPE(b)
            l.SetShape(p.SHAPE_T_ARC)
            Y = y + k * 3.6
            l.SetArcGeometry(pt(-1.1, Y), pt(-0.1, Y - k), pt(0.9, Y))
            l.SetLayer(p.Edge_Cuts)
            l.SetWidth(p.FromMM(0.05))
            b.Add(l)
        f = p.FOOTPRINT(b)
        f.SetReference("MH" + str(i + 1))
        f.SetBoardOnly(True)
        f.SetExcludedFromBOM(True)
        f.SetExcludedFromPosFiles(True)
        f.Reference().SetVisible(False)
        f.Value().SetVisible(False)
        b.Add(f)
        f.SetPosition(pt(-0.1, y))
        for x in (-0.88, 0.68):
            for j in range(-3, 4):
                a = p.PAD(f)
                a.SetAttribute(p.PAD_ATTRIB_NPTH)
                a.SetShape(p.PAD_SHAPE_CIRCLE)
                a.SetSize(pt(0.5, -0.5))
                a.SetDrillSize(pt(0.5, -0.5))
                a.SetLayerSet(p.PAD.UnplatedHoleMask())
                a.SetPosition(pt(x, y + j * 0.78))
                f.Add(a)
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
    f.SetExcludedFromBOM(comps[ref]["Assembly"] != "PCBA")
    f.SetExcludedFromPosFiles(comps[ref]["Assembly"] != "PCBA")
    f.SetSheetfile(comps[ref]["Sheetfile"])
    f.SetSheetname(comps[ref]["Sheetname"])
    f.Reference().SetVisible(False)
    f.Value().SetVisible(False)
    f.SetPosition(pt(shift(x), y))
    if not ref.startswith("SW"):
        f.Flip(f.GetPosition(), p.FLIP_DIRECTION_LEFT_RIGHT)
    f.Rotate(f.GetPosition(), p.EDA_ANGLE(-rot, p.DEGREES_T))
    for a in f.Pads():
        k = (ref, a.GetNumber())
        if k in pins:
            a.SetNet(pins[k])
layers = [p.B_Cu, p.F_Cu]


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
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowZoneFills(True)
    else:
        z.SetNet(net[name])
        z.SetAssignedPriority(priority)
        z.SetMinThickness(p.FromMM(0.12))
        z.SetLocalClearance(p.FromMM(gap))
        z.SetPadConnection(p.ZONE_CONNECTION_FULL)
        z.SetThermalReliefGap(p.FromMM(0.23))
        z.SetThermalReliefSpokeWidth(p.FromMM(0.35))
        z.SetIslandRemovalMode(p.ISLAND_REMOVAL_MODE_ALWAYS)
    z.Outline().NewOutline()
    for x, y in points:
        z.AppendCorner(pt(x, y), -1)
    b.Add(z)


for i in range(2):
    for sign, name in [(1, "GND"), (-1, "L_FRAME")]:
        zone(
            i,
            rect(shift(sign * (2.35 if i == 0 else 1.2)), -33, shift(sign * 102), 34.3),
            name,
        )
        for x in (25.5, 76.5):
            x = shift(sign * x)
            zone(i, rect(x - 2, -32.3, x + 2, -28.3), "Nut", True)


def trace(n, i, w, *pts):
    for u, v in zip(pts, pts[1:]):  # noqa: RUF007 - KiCad bundles Python 3.9
        t = p.PCB_TRACK(b)
        t.SetLayer(layers[i])
        t.SetStart(pt(shift(u[0]), u[1]))
        t.SetEnd(pt(shift(v[0]), v[1]))
        t.SetWidth(p.FromMM(w))
        t.SetNet(net[n])
        b.Add(t)


def via(n, x, y):
    t = p.PCB_VIA(b)
    t.SetPosition(pt(shift(x), y))
    t.SetWidth(p.FromMM(0.50))
    t.SetDrill(p.FromMM(0.3))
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
    obj.SetPosition(pt(shift(x), y))
    b.Add(obj)


for ref, (x, y, rot) in pos.items():
    if ref.startswith(("TP", "JP")):
        legend(x, y - 2, {"JP1": "BOOT", "JP2": "RUN"}.get(ref, ref))
legend(44, -14, "nano  /  v2", size=1.6)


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

p.SaveBoard("kicad/nano/" + ("panel" if panel else "nano") + ".kicad_pcb", b)
