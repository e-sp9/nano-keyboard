# SPDX-License-Identifier: MIT
"""Write the bill of materials from the schematic and snapshot JLCPCB stock.

python pcb/bom.py            # pcb/bom.csv and pcb/jlcpcb_bom.csv
python pcb/bom.py --fetch    # also refresh pcb/jlc_stock.csv (needs network)

pcb/jlcpcb_bom.csv holds only the parts JLCPCB mounts. The cost guard reads it.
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
JLC_BOM = ROOT / "pcb" / "jlcpcb_bom.csv"
STOCK = ROOT / "pcb" / "jlc_stock.csv"
DETAIL = (
    "https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode="
)
SEARCH = (
    "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood"
    "/selectSmtComponentList"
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
    "part",
    "mpn",
    "brand",
    "package",
    "tier",
    "stock",
    "usd_tiers",
    "min_order",
    "loss",
    "xray",
    "process",
    "mode",
    "fetched_utc",
]
JLC_FIELDS = [
    "Comment",
    "Designator",
    "Footprint",
    "LCSC Part #",
    "Quantity",
    "Tier",
    "Unit Price USD",
    "Ref Market USD",
    "Stock",
    "MOQ",
    "Overage",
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
    """JLCPCB numbers to snapshot: (number, part id)."""
    seen = {}
    for part, d in PARTS.items():
        if d["lcsc"]:
            seen.setdefault(d["lcsc"], part)
    return seen


def stock():
    with STOCK.open() as f:
        return {r["lcsc"]: r for r in csv.DictReader(f)}


def usd(row, quantity=1):
    """Unit price at a quantity, from the tiers of a stock row."""
    tiers = [t.split(":") for t in row["usd_tiers"].split()]
    fits = [float(p) for start, p in tiers if int(start) <= quantity]
    return fits[-1] if fits else float(tiers[0][1])


def jlc_rows():
    """What JLCPCB mounts on one panel, priced at the dearest tier."""
    found = stock()
    out = []
    for r in rows():
        if r["assembly"] != "PCBA":
            continue
        s = found[r["lcsc"]]
        out.append(
            {
                "Comment": r["mpn"],
                "Designator": ",".join(r["refs"].split()),
                "Footprint": r["footprint"].split(":")[1],
                "LCSC Part #": r["lcsc"],
                "Quantity": r["qty"],
                "Tier": s["tier"],
                "Unit Price USD": usd(s),
                "Ref Market USD": PARTS[r["part"]].get("market_usd", ""),
                "Stock": s["stock"],
                "MOQ": s["min_order"],
                "Overage": max(int(s["loss"]), 1 if usd(s) >= 1 else 5),
            }
        )
    return out


def ask(url, body=None):
    headers = {"User-Agent": AGENT, "Content-Type": "application/json"}
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read())["data"]


def tier(code):
    """The feeder class. Only the search result says whether it is Preferred."""
    body = {"keyword": code, "currentPage": 1, "pageSize": 10}
    found = ask(SEARCH, body)["componentPageInfo"]["list"]
    (part,) = [p for p in found if p["componentCode"] == code]
    if part["componentLibraryType"] == "base":
        return "Basic"
    return "Preferred" if part["preferredComponentFlag"] else "Extended"


def fetch(code):
    d = ask(DETAIL + code)
    return {
        "mpn": d["componentModelEn"],
        "brand": d["componentBrandEn"],
        "package": d["componentSpecificationEn"],
        "tier": tier(code),
        "stock": d["stockCount"],
        "usd_tiers": " ".join(
            f"{p['startNumber']}:{p['productPrice']}"
            for p in sorted(d["prices"], key=lambda p: p["startNumber"])
        ),
        "min_order": d["minPurchaseNum"],
        "loss": d["lossNumber"],
        "xray": "yes" if d["xrayFlag"] else "no",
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
        for code, part in codes().items():
            snapshot.append({"lcsc": code, "part": part, **fetch(code)})
            time.sleep(0.4)
        write(STOCK, STOCK_FIELDS, snapshot)
        print(f"{STOCK.name}: {len(snapshot)} parts")
    write(JLC_BOM, JLC_FIELDS, jlc_rows())
    print(f"{JLC_BOM.name}: {len(jlc_rows())} lines")


if __name__ == "__main__":
    main()
