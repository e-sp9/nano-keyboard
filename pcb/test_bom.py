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
    assert sum(int(r["qty"]) for r in ROWS) == len(N.comps) == 107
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
    assert by_class == {"PCBA": 65, "HAND": 24, "DNP": 2, "PAD": 12, "MECH": 4}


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


def test_parts_changed_by_the_reviews_are_listed():
    by_part = {r["part"]: r for r in ROWS}
    gone = {"RT", "R_4K7", "R_6K2", "R_240K", "R_100K", "R_2R2", "Q1"}
    assert not gone & (set(by_part) | set(PARTS))
    expected = {
        "Q_P": "Q1 Q2",
        "Q_N": "Q3",
        "R_0R": "R15 R16",
        "R_1K": "R4 R17 R18",
        "R_7K5": "R5",
        "R_10K": "R8 R13",
        "R_150K": "R11",
        "R_220K": "R7",
        "R_330K": "R9",
        "R_3R9": "R3",
        "R_1M": "R14",
        "R_2M2": "R10",
        "C_1U": "C5 C6 C7",
        "C_2U2": "C1 C2",
        "C_4U7": "C3",
        "C_10U": "C8",
        "JP_BRIDGED": "JP3",
        "JP_OPEN": "JP4",
        "TP": "TP1 TP2 TP3 TP4 TP5 TP6 TP7 TP8",
    }
    assert {k: by_part[k]["refs"] for k in expected} == expected
    # every new JLCPCB number is in the stock snapshot with enough parts
    for part in (
        "Q_N",
        "R_0R",
        "R_7K5",
        "R_150K",
        "R_220K",
        "R_330K",
        "C_4U7",
        "R_3R9",
        "R_1M",
        "C_2U2",
    ):
        row = STOCK[PARTS[part]["lcsc"]]
        assert int(row["stock"]) > 1000 * BOARDS, part
    # the three numbers of the last revision: two basic parts and one extended
    library = {
        p: STOCK[PARTS[p]["lcsc"]]["library"] for p in ("C_2U2", "R_1M", "R_3R9")
    }
    assert library == {"C_2U2": "base", "R_1M": "base", "R_3R9": "expand"}
    assert STOCK["C377773"]["mpn"] == "CL21A225KBQNNNE"
    assert "C472818" not in STOCK  # the X7R candidate was compared, not adopted
    assert STOCK["C25100"]["mpn"] == "0402WGF270JTCE"  # the 27 ohm alternative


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
