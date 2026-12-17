# SPDX-License-Identifier: MIT
"""Export the schematic netlist with kicad-cli and read it into plain dicts."""

import json
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCH = ROOT / "kicad" / "nano" / "nano.kicad_sch"
MAC = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"


def kicad_cli():
    path = shutil.which("kicad-cli") or (MAC if Path(MAC).exists() else None)
    if not path:
        raise RuntimeError("kicad-cli (KiCad 10.0.8) is required")
    return path


@dataclass(frozen=True)
class Netlist:
    comps: dict  # ref -> {"value", "footprint", "dnp", fields...}
    nets: dict  # net name -> frozenset of (ref, pin)
    pins: dict  # (ref, pin) -> net name

    def net(self, ref, pin):
        return self.pins[(ref, str(pin))]

    def on(self, name):
        return self.nets[name]

    def refs(self, prefix):
        return sorted(
            (r for r in self.comps if r.rstrip("0123456789") == prefix),
            key=lambda r: int(r[len(prefix) :]),
        )


@cache
def load():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "nano.xml"
        subprocess.run(
            [
                kicad_cli(),
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                out,
                SCH,
            ],
            check=True,
            capture_output=True,
        )
        root = ET.parse(out).getroot()
    comps = {}
    for c in root.find("components"):
        d = {p.get("name"): p.get("value") or "" for p in c.findall("property")}
        d["dnp"] = c.find("property[@name='dnp']") is not None
        d["value"] = c.findtext("value")
        d["footprint"] = c.findtext("footprint")
        comps[c.get("ref")] = d
    nets, pins = {}, {}
    for n in root.find("nets"):
        nodes = frozenset((x.get("ref"), x.get("pin")) for x in n.findall("node"))
        nets[n.get("name")] = nodes
        for node in nodes:
            pins[node] = n.get("name")
    return Netlist(comps, nets, pins)


def erc():
    """Run ERC at every severity and return (violations, exclusions, report)."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "erc.json"
        subprocess.run(
            [
                kicad_cli(),
                "sch",
                "erc",
                "--severity-all",
                "--format",
                "json",
                "-o",
                out,
                SCH,
            ],
            check=True,
            capture_output=True,
        )
        report = json.loads(out.read_text())
    found = [v for s in report["sheets"] for v in s["violations"]]
    excluded = [v for v in found if v.get("excluded")]
    return found, excluded, report
