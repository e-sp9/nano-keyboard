# SPDX-License-Identifier: MIT
"""The bill of materials, the schematic and the stock snapshot must agree."""

import csv
import re
import tomllib
from collections import Counter
from datetime import datetime

import bom
from netlist import ROOT, load

N = load()
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
ROWS = list(csv.DictReader(bom.BOM.open()))
STOCK = {r["lcsc"]: r for r in csv.DictReader(bom.STOCK.open())}
CLASSES = {"PCBA", "HAND", "DNP", "PAD", "MECH"}
BOARDS = 20  # ten keyboards


def test_bom_file_is_current_and_counts_match_the_schematic():
    assert [{k: str(v) for k, v in r.items()} for r in bom.rows()] == ROWS
    counted = Counter(c["Part"] for c in N.comps.values())
    assert {r["part"]: int(r["qty"]) for r in ROWS} == dict(counted)
    assert sum(int(r["qty"]) for r in ROWS) == len(N.comps) == 100
    listed = [ref for r in ROWS for ref in r["refs"].split()]
    assert sorted(listed) == sorted(N.comps)


def test_every_part_has_a_procurement_class():
    for ref, comp in N.comps.items():
        d = PARTS[comp["Part"]]
        assert comp["Assembly"] == d["assembly"] and d["assembly"] in CLASSES, ref
        assert comp["LCSC"] == d["lcsc"] and comp["MPN"] == d["mpn"], ref
        assert comp["footprint"] == d["footprint"], ref
        assert comp["dnp"] == (d["assembly"] == "DNP"), ref
        if d["assembly"] in ("PCBA", "HAND", "DNP"):
            assert re.fullmatch(r"C\d+", d["lcsc"]), ref
        else:
            assert d["lcsc"] == "", ref
    by_class = Counter(c["Assembly"] for c in N.comps.values())
    assert by_class == {"PCBA": 59, "HAND": 24, "DNP": 2, "PAD": 11, "MECH": 4}


def test_stock_snapshot_covers_every_number_and_names_the_same_part():
    assert set(STOCK) == set(bom.codes())
    for d in PARTS.values():
        if d["lcsc"]:
            row = STOCK[d["lcsc"]]
            assert row["mpn"] == d["mpn"], d["lcsc"]
            assert row["library"].split()[0] in ("base", "expand")
            assert row["process"] == "SMT" and float(row["usd_each"]) > 0
            datetime.strptime(row["fetched_utc"], "%Y-%m-%dT%H:%M:%SZ")
    assert (
        STOCK["C42372112"]["mode"] == "furnaceWeld"
    )  # the key switch, unlike the rest


def test_low_stock_parts_have_a_decided_fallback():
    low = []
    for r in ROWS:
        if r["assembly"] not in ("PCBA", "HAND"):
            continue
        if int(STOCK[r["lcsc"]]["stock"]) < BOARDS * int(r["qty"]):
            low.append(r["part"])
            assert PARTS[r["part"]].get("alt"), r["part"]
    assert low == ["U1", "KEY"]
    assert (
        int(STOCK["C5118826"]["stock"]) == 2 and int(STOCK["C42372112"]["stock"]) == 0
    )
