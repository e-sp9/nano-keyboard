# SPDX-License-Identifier: MIT
"""Write the bill of materials from the schematic and snapshot JLCPCB stock.

python pcb/bom.py            # pcb/bom.csv from the netlist and parts.toml
python pcb/bom.py --fetch    # also refresh pcb/jlc_stock.csv (needs network)
"""

import csv
import json
import sys
import time
import tomllib
import urllib.request
from collections import defaultdict
from datetime import UTC, datetime

from netlist import ROOT, load

PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
BOM = ROOT / "pcb" / "bom.csv"
STOCK = ROOT / "pcb" / "jlc_stock.csv"
DETAIL = (
    "https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode="
)
AGENT = "Mozilla/5.0 (compatible; bom-stock-check)"
BOM_FIELDS = [
    "part",
    "value",
    "mpn",
    "manufacturer",
    "lcsc",
    "footprint",
    "assembly",
    "qty",
    "refs",
]
STOCK_FIELDS = [
    "lcsc",
    "role",
    "mpn",
    "brand",
    "package",
    "library",
    "stock",
    "usd_each",
    "process",
    "mode",
    "fetched_utc",
]


def order(ref):
    head = ref.rstrip("0123456789")
    return head, int(ref[len(head) :])


def rows():
    """One row per part id, in parts.toml order."""
    groups = defaultdict(list)
    for ref, comp in load().comps.items():
        groups[comp["Part"]].append(ref)
    out = []
    for part, d in PARTS.items():
        refs = sorted(groups.pop(part, []), key=order)
        if refs:
            out.append(
                {
                    "part": part,
                    "value": d["value"],
                    "mpn": d["mpn"],
                    "manufacturer": d["manufacturer"],
                    "lcsc": d["lcsc"],
                    "footprint": d["footprint"],
                    "assembly": d["assembly"],
                    "qty": len(refs),
                    "refs": " ".join(refs),
                }
            )
    assert not groups, f"parts missing from parts.toml: {sorted(groups)}"
    return out


def codes():
    """JLCPCB numbers to snapshot: (number, role)."""
    seen = {}
    for part, d in PARTS.items():
        if d["lcsc"]:
            seen.setdefault(d["lcsc"], f"採用 {part}")
        for alt in d.get("alt_lcsc", []):
            seen.setdefault(alt, f"代替 {part}")
    return seen


def fetch(code):
    req = urllib.request.Request(DETAIL + code, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=40) as r:
        d = json.loads(r.read())["data"]
    library = d["componentLibraryType"]
    if d.get("preferredComponentFlag"):
        library += " preferred"
    return {
        "mpn": d["componentModelEn"],
        "brand": d["componentBrandEn"],
        "package": d["componentSpecificationEn"],
        "library": library,
        "stock": d["stockCount"],
        "usd_each": d["initialPrice"],
        "process": d["assemblyProcess"],
        "mode": d["assemblyMode"],
        "fetched_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def write(path, fields, data):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def main():
    write(BOM, BOM_FIELDS, rows())
    print(f"{BOM.name}: {sum(r['qty'] for r in rows())} parts in {len(rows())} lines")
    if "--fetch" in sys.argv:
        snapshot = []
        for code, role in codes().items():
            snapshot.append({"lcsc": code, "role": role, **fetch(code)})
            time.sleep(0.4)
        write(STOCK, STOCK_FIELDS, snapshot)
        print(f"{STOCK.name}: {len(snapshot)} parts")


if __name__ == "__main__":
    main()
