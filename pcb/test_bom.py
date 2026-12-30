# SPDX-License-Identifier: MIT
"""Bill of materials, stock snapshot, agreed budget and the cost guard."""

import csv
import hashlib
import json
import re
import subprocess
import sys
import tomllib
from collections import Counter
from datetime import datetime

import bom
import landpattern as lp
import pytest
from netlist import ROOT, load

N = load()
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
ROWS = list(csv.DictReader(bom.BOM.open()))
JLC = list(csv.DictReader(bom.JLC_BOM.open()))
STOCK = bom.stock()
CONFIG = ROOT / "pcb" / "jlcpcb-budget.json"
BUDGET = json.loads(CONFIG.read_text())
GUARD = ROOT / "pcb" / "tools" / "jlcpcb_cost_guard.py"
CLASSES = {"PCBA", "HAND", "PAD", "MECH"}
KEYBOARDS = 20
INCLUDED = {"Basic", "Preferred"}  # no feeder charge


def text(rows):
    return [{k: str(v) for k, v in r.items()} for r in rows]


def test_files_are_current_and_counts_match_the_schematic():
    assert text(bom.rows()) == ROWS
    assert text(bom.jlc_rows()) == JLC
    counted = Counter(c["Part"] for c in N.comps.values())
    assert {r["part"]: int(r["qty"]) for r in ROWS} == dict(counted)
    assert sum(int(r["qty"]) for r in ROWS) == len(N.comps) == 164
    listed = [ref for r in ROWS for ref in r["refs"].split()]
    assert sorted(listed) == sorted(N.comps)


def test_every_part_has_a_procurement_class():
    for ref, comp in N.comps.items():
        d = PARTS[comp["Part"]]
        assert comp["Assembly"] == d["assembly"] and d["assembly"] in CLASSES, ref
        assert comp["LCSC"] == d["lcsc"] and comp["MPN"] == d["mpn"], ref
        assert comp["footprint"] == d["footprint"] and not comp["dnp"], ref
        if d["assembly"] in ("PCBA", "HAND"):
            assert re.fullmatch(r"C\d+", d["lcsc"]), ref
        else:
            assert d["lcsc"] == "", ref
    # the factory gets exactly the PCBA parts
    sent = {ref for r in JLC for ref in r["Designator"].split(",")}
    assert sent == {r for r, c in N.comps.items() if c["Assembly"] == "PCBA"}


def test_stock_snapshot_names_the_same_parts():
    assert set(STOCK) == set(bom.codes())
    for d in PARTS.values():
        if d["lcsc"]:
            row = STOCK[d["lcsc"]]
            assert row["mpn"] == d["mpn"], d["lcsc"]
            assert row["tier"] in INCLUDED | {"Extended"}
            datetime.strptime(row["fetched_utc"], "%Y-%m-%dT%H:%M:%SZ")


def test_factory_parts_are_in_stock_and_need_no_special_process():
    for r in JLC:
        row = STOCK[r["LCSC Part #"]]
        need = KEYBOARDS * int(r["Quantity"]) + int(r["Overage"])
        assert int(row["stock"]) > 10 * need, r["Comment"]
        assert row["process"] == "SMT" and row["xray"] == "no", r["Comment"]


def test_passives_and_diodes_cost_no_feeder():
    """Only the seven parts below need a paid feeder."""
    paid = {r["Designator"] for r in JLC if r["Tier"] not in INCLUDED}
    assert paid == {"U1", "U2", "U3", "Y1", "F1", "J1", "J2,J3"}
    assert len(paid) <= BUDGET["limits"]["max_extended_feeders_total"] == 8


def test_agreed_budget():
    """The limits the owner approved. Changing one needs their approval."""
    assert BUDGET["limits"] == {
        "max_copper_layers": 2,
        "min_via_drill_mm": 0.3,
        "min_via_outer_mm": 0.45,
        "allow_standard_pcba": False,
        "allow_4plus_layers": False,
        "allow_sub_030_via": False,
        "max_extended_feeders_total": 8,
        "max_extended_feeders_per_board": 8,
        "max_separate_pcba_jobs": 1,
        "max_proto_total_jpy": 22000,
        "max_prod_unit_jpy": 3500,
        "fail_on_unknown_tier": True,
        "fail_on_missing_price": True,
    }
    assert BUDGET["approved_exceptions"] == {}
    assert (BUDGET["rates"]["proto_units"], BUDGET["rates"]["prod_units"]) == (2, 20)
    (panel,) = BUDGET["boards"]
    assert (panel["qty_per_unit"], panel["pcba_tier"]) == (1, "economic")
    assert not panel["double_sided_smd"]
    # Economic PCBA takes 0.8 mm boards only in green with HASL
    assert (panel["solder_mask"], panel["surface_finish"]) == ("green", "hasl")
    assert max(panel["width_mm"], panel["height_mm"]) <= 250


def test_joint_count_in_the_budget():
    try:
        joints = sum(
            sum(p.soldered for p in lp.pads(c["footprint"]))
            for c in N.comps.values()
            if c["Assembly"] == "PCBA"
        )
    except FileNotFoundError:
        pytest.skip("KiCad footprint library not installed")
    assert BUDGET["boards"][0]["smd_pad_joints"] == joints


def test_cost_guard_passes_with_margin(tmp_path):
    out = tmp_path / "cost.json"
    run = subprocess.run(
        [sys.executable, "-I", GUARD, "--config", CONFIG, "--json-out", out],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads(out.read_text())
    assert report["status"] == "PASS"
    assert report["errors"] == report["warnings"] == []
    got, limits = report["summary"], BUDGET["limits"]
    assert got["proto_total_jpy"] < 0.7 * limits["max_proto_total_jpy"]
    assert got["prod_unit_jpy"] < 0.6 * limits["max_prod_unit_jpy"]
    assert got["extended_feeders_total"] == 7
    # DESIGN.md quotes these three numbers
    design = (ROOT / "pcb" / "DESIGN.md").read_text()
    for number in (got["proto_total_jpy"], got["prod_unit_jpy"]):
        assert f"{number:,} 円" in design


def test_cost_guard_is_the_shared_one():
    """The guard is a verbatim copy; its own tests still pass."""
    run = subprocess.run(
        [sys.executable, "-I", GUARD, "--self-test"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    digest = hashlib.sha256(GUARD.read_bytes()).hexdigest()
    assert digest in (ROOT / "pcb" / "LICENSES.md").read_text()
