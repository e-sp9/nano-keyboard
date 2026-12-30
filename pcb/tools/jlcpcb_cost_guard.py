#!/usr/bin/env python3
"""jlcpcb_cost_guard.py — Token-frugal JLCPCB Cost & Billing-Trap Guardrail CLI.

Zero-dependency Python 3 stdlib tool for AI-assisted hardware / KiCad workflows.
Catches "AI safety-review addition spirals" (4+ layers, <0.30mm micro-vias,
Standard PCBA escalation, Extended feeder bloat, LCSC premier-markup parts,
and prototype/batch budget overruns) on every PR before human review.

License: MIT (designed for standalone OSS extraction).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Default JLCPCB heuristic fee schedule & guardrail thresholds (overridable)
# ---------------------------------------------------------------------------
DEFAULT_RATES: dict[str, Any] = {
    "usd_jpy": 158.0,
    "consumption_tax_rate": 0.10,
    "proto_units": 2,
    "prod_units": 20,
    "shipping_proto_usd": 24.0,
    "shipping_prod_usd": 38.0,
    # Bare PCB base estimates (5 pcs minimum order at JLCPCB)
    "pcb_2l_small_5pcs_usd": 4.0,       # <= 100x100 mm, 2-layer
    "pcb_2l_large_per_m2_usd": 42.0,    # > 100x100 mm, 2-layer area rate
    "pcb_4l_small_5pcs_usd": 15.0,      # <= 100x100 mm, 4-layer
    "pcb_4l_large_per_m2_usd": 95.0,    # > 100x100 mm, 4-layer area rate
    "enig_surcharge_per_job_usd": 18.0,
    "special_mask_4l_surcharge_usd": 15.0,
    "micro_via_surcharge_per_job_usd": 40.0,  # < 0.30 mm drill Kelvin/micro-via fee
    # PCBA setup & per-part fees
    "economic_setup_usd": 8.0,
    "economic_stencil_usd": 0.0,        # included in $8 Economic setup
    "standard_setup_usd": 25.0,
    "standard_stencil_usd": 7.5,
    "double_side_standard_extra_usd": 15.0,
    "extended_feeder_fee_usd": 3.0,
    "smd_joint_fee_usd": 0.0017,
    "tht_setup_usd": 3.5,
    "tht_pin_fee_usd": 0.015,
}

DEFAULT_LIMITS: dict[str, Any] = {
    "max_copper_layers": 2,
    "min_via_drill_mm": 0.30,
    "min_via_outer_mm": 0.45,
    "allow_standard_pcba": False,
    "allow_4plus_layers": False,
    "allow_sub_030_via": False,
    "max_extended_feeders_total": 20,
    "max_extended_feeders_per_board": 12,
    "max_separate_pcba_jobs": 2,
    "max_proto_total_jpy": None,
    "max_prod_unit_jpy": None,
    "fail_on_unknown_tier": False,
    "fail_on_missing_price": False,
    # Premier markup & stock warning thresholds
    "markup_min_abs_usd": 2.0,
    "markup_warn_ratio": 1.50,
    "markup_warn_delta_usd": 4.0,
    "markup_fail_ratio": 2.50,
    "unverified_high_price_warn_usd": 8.0,
    "min_stock_warn": 50,
    "waste_overage_warn_usd": 10.0,
}

# Economic PCBA solder-mask + finish compatibility:
# On JLCPCB, ENIG combined with non-green masks (e.g. Black / Matte Black) or
# 4-layer special mask combinations frequently disqualifies Economic PCBA and
# forces Standard PCBA ($25 setup + $7.50 stencil per board job).
ECONOMIC_INCOMPATIBLE_FINISH_COMBOS = {
    ("black", "enig"),
    ("matte_black", "enig"),
    ("matte-black", "enig"),
    ("purple", "enig"),
}


# ---------------------------------------------------------------------------
# Lightweight KiCad S-expression tokenizer & `.kicad_pcb` inspector
# ---------------------------------------------------------------------------
TOKEN_RE = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


def parse_sexpr(text: str) -> list[Any]:
    """Parse KiCad S-expression text into nested Python lists of strings."""
    stack: list[list[Any]] = [[]]
    pos = 0
    n = len(text)
    while pos < n:
        m = TOKEN_RE.match(text, pos)
        if not m:
            break
        pos = m.end()
        lp, rp, qstr, atom = m.groups()
        if lp:
            node: list[Any] = []
            stack[-1].append(node)
            stack.append(node)
        elif rp:
            if len(stack) > 1:
                stack.pop()
        elif qstr is not None:
            stack[-1].append(qstr.replace('\\"', '"').replace("\\\\", "\\"))
        elif atom is not None:
            stack[-1].append(atom)
    return stack[0]


def _head(node: Any) -> str:
    return node[0] if isinstance(node, list) and node and isinstance(node[0], str) else ""


def _find_child(node: list[Any], name: str) -> list[Any] | None:
    for item in node[1:]:
        if _head(item) == name:
            return item
    return None


def _find_children(node: list[Any], name: str) -> list[list[Any]]:
    return [item for item in node[1:] if _head(item) == name]


def _float(val: Any, default: float = 0.0) -> float:
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def inspect_kicad_pcb(path: Path) -> dict[str, Any]:
    """Extract copper layers, board dimensions, via minimums, and SMD sides from `.kicad_pcb`."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    trees = parse_sexpr(raw)
    root = trees[0] if trees and _head(trees[0]) == "kicad_pcb" else []

    # 1. Copper layers
    copper_layers: list[str] = []
    layers_node = _find_child(root, "layers")
    if layers_node:
        for entry in layers_node[1:]:
            if isinstance(entry, list) and len(entry) >= 2:
                lname = str(entry[1])
                if lname.endswith(".Cu"):
                    copper_layers.append(lname)
    if not copper_layers:
        copper_layers = ["F.Cu", "B.Cu"]

    # 2. Board outline bounding box on Edge.Cuts
    xs: list[float] = []
    ys: list[float] = []

    def add_pt(x: float, y: float) -> None:
        xs.append(x)
        ys.append(y)

    def scan_edge_cuts(parent: list[Any], offset_x: float = 0.0, offset_y: float = 0.0) -> None:
        for item in parent[1:]:
            h = _head(item)
            if h not in ("gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly", "fp_line", "fp_rect", "fp_arc", "fp_circle", "fp_poly"):
                continue
            layer_node = _find_child(item, "layer")
            if not layer_node or len(layer_node) < 2 or layer_node[1] != "Edge.Cuts":
                continue
            if h.endswith("_circle"):
                c = _find_child(item, "center")
                e = _find_child(item, "end")
                if c and e and len(c) >= 3 and len(e) >= 3:
                    cx, cy = _float(c[1]) + offset_x, _float(c[2]) + offset_y
                    ex, ey = _float(e[1]) + offset_x, _float(e[2]) + offset_y
                    r = math.hypot(ex - cx, ey - cy)
                    add_pt(cx - r, cy - r)
                    add_pt(cx + r, cy + r)
            else:
                for pt_tag in ("start", "mid", "end"):
                    pt = _find_child(item, pt_tag)
                    if pt and len(pt) >= 3:
                        add_pt(_float(pt[1]) + offset_x, _float(pt[2]) + offset_y)
                pts_node = _find_child(item, "pts")
                if pts_node:
                    for xy in _find_children(pts_node, "xy"):
                        if len(xy) >= 3:
                            add_pt(_float(xy[1]) + offset_x, _float(xy[2]) + offset_y)

    scan_edge_cuts(root)

    # 3. Vias (minimum drill, minimum outer diameter, blind/buried)
    via_count = 0
    min_via_drill: float | None = None
    min_via_drill_at: tuple[float, float] | None = None
    min_via_outer: float | None = None
    min_via_outer_at: tuple[float, float] | None = None
    sub_030_via_count = 0
    blind_buried_via_count = 0

    for v in _find_children(root, "via"):
        via_count += 1
        if "blind" in v[1:] or "micro" in v[1:]:
            blind_buried_via_count += 1
        v_layers = _find_child(v, "layers")
        if v_layers and len(v_layers) >= 3:
            lset = {str(x) for x in v_layers[1:]}
            if not ("F.Cu" in lset and "B.Cu" in lset):
                blind_buried_via_count += 1
        sz_node = _find_child(v, "size")
        dr_node = _find_child(v, "drill")
        at_node = _find_child(v, "at")
        at_xy = (_float(at_node[1]), _float(at_node[2])) if at_node and len(at_node) >= 3 else (0.0, 0.0)
        if dr_node and len(dr_node) >= 2:
            d_val = _float(dr_node[1])
            if d_val > 0:
                if d_val < 0.2999:
                    sub_030_via_count += 1
                if min_via_drill is None or d_val < min_via_drill:
                    min_via_drill = d_val
                    min_via_drill_at = at_xy
        if sz_node and len(sz_node) >= 2:
            s_val = _float(sz_node[1])
            if s_val > 0 and (min_via_outer is None or s_val < min_via_outer):
                min_via_outer = s_val
                min_via_outer_at = at_xy

    # 4. Footprints: SMD placement sides (F.Cu vs B.Cu), SMD pad count, THT count, BGA/0201 detection
    smd_front_count = 0
    smd_back_count = 0
    smd_pad_joints = 0
    tht_footprints = 0
    tht_pins = 0
    fine_pitch_or_bga_refs: list[str] = []

    for fp in _find_children(root, "footprint") + _find_children(root, "module"):
        fp_name = str(fp[1]) if len(fp) >= 2 else ""
        at_node = _find_child(fp, "at")
        fx = _float(at_node[1]) if at_node and len(at_node) >= 3 else 0.0
        fy = _float(at_node[2]) if at_node and len(at_node) >= 3 else 0.0
        scan_edge_cuts(fp, fx, fy)

        attr_node = _find_child(fp, "attr")
        attrs = {str(x) for x in (attr_node[1:] if attr_node else [])}
        if "dnp" in attrs or "board_only" in attrs or "exclude_from_bom" in attrs:
            continue

        layer_node = _find_child(fp, "layer")
        fp_layer = str(layer_node[1]) if layer_node and len(layer_node) >= 2 else "F.Cu"

        # Reference text
        ref = ""
        for prop in _find_children(fp, "property"):
            if len(prop) >= 3 and prop[1] == "Reference":
                ref = str(prop[2])
                break
        if not ref:
            for fpt in _find_children(fp, "fp_text"):
                if len(fpt) >= 3 and fpt[1] == "reference":
                    ref = str(fpt[2])
                    break

        pads = _find_children(fp, "pad")
        smd_pads = [p for p in pads if len(p) >= 3 and p[2] == "smd"]
        thru_pads = [p for p in pads if len(p) >= 3 and p[2] == "thru_hole"]

        if "smd" in attrs or (smd_pads and "through_hole" not in attrs and "exclude_from_pos_files" not in attrs):
            if smd_pads:
                smd_pad_joints += len(smd_pads)
                if fp_layer == "B.Cu":
                    smd_back_count += 1
                else:
                    smd_front_count += 1
                up_fp = fp_name.upper()
                if any(tok in up_fp for tok in ("BGA", "WLCSP", "CSP", "_0201_", "0201Metric")):
                    fine_pitch_or_bga_refs.append(f"{ref or '?'}({fp_name})")
        elif thru_pads and "exclude_from_pos_files" not in attrs:
            tht_footprints += 1
            tht_pins += len(thru_pads)

    width_mm = round(max(xs) - min(xs), 2) if len(xs) >= 2 else 100.0
    height_mm = round(max(ys) - min(ys), 2) if len(ys) >= 2 else 100.0

    return {
        "path": str(path),
        "copper_layers": len(copper_layers),
        "copper_layer_names": copper_layers,
        "width_mm": width_mm,
        "height_mm": height_mm,
        "via_count": via_count,
        "min_via_drill_mm": round(min_via_drill, 4) if min_via_drill is not None else None,
        "min_via_drill_at": min_via_drill_at,
        "min_via_outer_mm": round(min_via_outer, 4) if min_via_outer is not None else None,
        "min_via_outer_at": min_via_outer_at,
        "sub_030_via_count": sub_030_via_count,
        "blind_buried_via_count": blind_buried_via_count,
        "smd_front_footprints": smd_front_count,
        "smd_back_footprints": smd_back_count,
        "double_sided_smd": smd_front_count > 0 and smd_back_count > 0,
        "smd_pad_joints": smd_pad_joints,
        "tht_footprints_in_pcb": tht_footprints,
        "tht_pins_in_pcb": tht_pins,
        "fine_pitch_or_bga_refs": fine_pitch_or_bga_refs,
    }


# ---------------------------------------------------------------------------
# BOM CSV & Catalog parsing
# ---------------------------------------------------------------------------
DESIGNATOR_SPLIT_RE = re.compile(r"[,;\s]+")


def _norm_header(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")


def _pick_col(row: dict[str, str], candidates: tuple[str, ...]) -> str:
    for c in candidates:
        if c in row and row[c].strip():
            return row[c].strip()
    return ""


def _parse_money(val: Any) -> float | None:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    s = re.sub(r"[^0-9.\-]", "", s)
    try:
        return float(s) if s else None
    except ValueError:
        return None


def _parse_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, int):
        return val
    s = re.sub(r"[^0-9\-]", "", str(val).strip())
    try:
        return int(s) if s else None
    except ValueError:
        return None


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "y", "dnp", "standard")


def parse_bom_csv(path: Path, catalog: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Parse a JLCPCB or master KiCad BOM CSV and enrich with `parts_catalog`."""
    items: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for raw_row in reader:
            row = {_norm_header(k or ""): (v or "").strip() for k, v in raw_row.items()}
            if not any(row.values()):
                continue
            dnp_str = _pick_col(row, ("dnp", "do_not_populate", "exclude_from_bom"))
            if dnp_str and dnp_str.lower() in ("1", "true", "yes", "dnp"):
                continue

            comment = _pick_col(row, ("comment", "value", "part", "mpn", "description"))
            designators_raw = _pick_col(row, ("designator", "designators", "reference", "references", "ref", "refs"))
            footprint = _pick_col(row, ("footprint", "package"))
            lcsc = _pick_col(row, ("lcsc", "lcsc_part", "lcsc_part_number", "jlcpcb_part", "jlcpcb_part_#", "jlc_part")).upper()
            qty_col = _parse_int(_pick_col(row, ("qty", "quantity", "count")))

            des_list = [d for d in DESIGNATOR_SPLIT_RE.split(designators_raw) if d]
            qty = qty_col if (qty_col is not None and qty_col > 0) else max(1, len(des_list))
            if qty == 0:
                continue

            cat = catalog.get(lcsc, {}) if lcsc else {}
            if not cat and comment in catalog:
                cat = catalog[comment]

            tier_raw = (
                _pick_col(row, ("tier", "library_type", "part_type", "jlc_tier", "feeder_type"))
                or str(cat.get("tier", ""))
            ).strip().lower()
            if tier_raw in ("basic", "b"):
                tier = "basic"
            elif tier_raw in ("preferred", "preferred_extended", "pref"):
                tier = "preferred"
            elif tier_raw in ("extended", "ext", "e"):
                tier = "extended"
            elif tier_raw in ("manual", "self_sourced", "hand_solder", "off_pcba"):
                tier = "manual"
            else:
                tier = "unknown"

            pcba_type_raw = (
                _pick_col(row, ("pcba_type", "assembly_tier", "process"))
                or str(cat.get("pcba_type", ""))
            ).strip().lower()
            standard_only = (
                pcba_type_raw == "standard"
                or bool(cat.get("standard_pcba_only", False))
                or _parse_bool(_pick_col(row, ("standard_pcba_only", "standard_only")))
            )
            mount_raw = (
                _pick_col(row, ("mount", "mount_type", "technology"))
                or str(cat.get("mount", "smd"))
            ).strip().lower()
            is_tht_pcba = mount_raw in ("tht", "through_hole", "thru_hole") and tier != "manual"

            unit_usd = _parse_money(_pick_col(row, ("lcsc_unit_usd", "unit_price_usd", "unit_price", "price_usd", "price")))
            if unit_usd is None:
                unit_usd = _parse_money(cat.get("lcsc_unit_usd", cat.get("unit_usd")))

            unit_jpy = _parse_money(_pick_col(row, ("unit_price_jpy", "unit_jpy", "price_jpy")))
            if unit_jpy is None:
                unit_jpy = _parse_money(cat.get("unit_jpy"))

            ref_market_usd = _parse_money(
                _pick_col(row, ("ref_market_usd", "market_price_usd", "digikey_usd", "mouser_usd", "ref_price_usd"))
            )
            if ref_market_usd is None:
                ref_market_usd = _parse_money(cat.get("ref_market_usd"))

            stock = _parse_int(_pick_col(row, ("stock", "lcsc_stock")))
            if stock is None:
                stock = _parse_int(cat.get("stock"))

            moq = _parse_int(_pick_col(row, ("moq", "min_order_qty"))) or _parse_int(cat.get("min_order_qty")) or 1
            overage = _parse_int(_pick_col(row, ("overage", "overage_qty", "attrition")))
            if overage is None:
                overage = _parse_int(cat.get("overage_qty"))
            if overage is None:
                # JLCPCB typical minimum attrition for semiconductors / passives
                overage = 1 if (unit_usd or 0.0) >= 1.0 else 5

            items.append(
                {
                    "comment": comment,
                    "designators": des_list,
                    "footprint": footprint,
                    "lcsc": lcsc,
                    "qty_per_board": qty,
                    "tier": tier,
                    "standard_pcba_only": standard_only,
                    "is_tht_pcba": is_tht_pcba,
                    "unit_usd": unit_usd,
                    "unit_jpy": unit_jpy,
                    "ref_market_usd": ref_market_usd,
                    "stock": stock,
                    "min_order_qty": max(1, moq),
                    "overage_qty": max(0, overage) if tier != "manual" else 0,
                }
            )
    return items


# ---------------------------------------------------------------------------
# Cost & Trap Evaluation Engine
# ---------------------------------------------------------------------------
def evaluate_project(config: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    rates = {**DEFAULT_RATES, **(config.get("rates") or {})}
    limits = {**DEFAULT_LIMITS, **(config.get("limits") or {})}
    approvals = config.get("approved_exceptions") or {}
    catalog: dict[str, dict[str, Any]] = {}
    for k, v in (config.get("parts_catalog") or {}).items():
        catalog[str(k).strip().upper() if str(k).strip().upper().startswith("C") else str(k).strip()] = v

    if config.get("catalog_file"):
        cpath = (base_dir / config["catalog_file"]).resolve()
        loaded = json.loads(cpath.read_text(encoding="utf-8"))
        for k, v in loaded.items():
            key = str(k).strip().upper() if str(k).strip().upper().startswith("C") else str(k).strip()
            catalog[key] = {**v, **catalog.get(key, {})}

    usd_jpy = float(rates["usd_jpy"])
    tax_rate = float(rates["consumption_tax_rate"])
    proto_units = int(rates["proto_units"])
    prod_units = int(rates["prod_units"])

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    boards_cfg = config.get("boards") or []
    board_reports: list[dict[str, Any]] = []

    total_extended_feeders = 0
    unique_part_keys: set[str] = set()
    pcba_job_count = 0

    proto_fab_assembly_usd = 0.0
    prod_fab_assembly_usd = 0.0
    proto_parts_usd = 0.0
    prod_parts_usd = 0.0

    for idx, bcfg in enumerate(boards_cfg):
        bname = str(bcfg.get("name") or f"board_{idx + 1}")
        qty_per_unit = int(bcfg.get("qty_per_unit", 1))
        pcba_enabled = bool(bcfg.get("pcba", True))
        panelized_with = bcfg.get("panelized_with")  # if sharing a panel/job with another board, setup isn't duplicated
        solder_mask = str(bcfg.get("solder_mask", "green")).strip().lower()
        surface_finish = str(bcfg.get("surface_finish", "hasl")).strip().lower()
        requested_pcba_tier = str(bcfg.get("pcba_tier", "economic")).strip().lower()

        pcb_info: dict[str, Any] = {
            "copper_layers": int(bcfg.get("copper_layers", 2)),
            "width_mm": float(bcfg.get("width_mm", 100.0)),
            "height_mm": float(bcfg.get("height_mm", 100.0)),
            "min_via_drill_mm": bcfg.get("min_via_drill_mm"),
            "min_via_outer_mm": bcfg.get("min_via_outer_mm"),
            "sub_030_via_count": 0,
            "blind_buried_via_count": 0,
            "double_sided_smd": bool(bcfg.get("double_sided_smd", False)),
            "smd_pad_joints": int(bcfg.get("smd_pad_joints", 0)),
            "fine_pitch_or_bga_refs": [],
        }
        if bcfg.get("pcb"):
            pcb_path = (base_dir / bcfg["pcb"]).resolve()
            parsed_pcb = inspect_kicad_pcb(pcb_path)
            pcb_info.update(parsed_pcb)
            # Explicit overrides in config only when needed
            if "copper_layers" in bcfg:
                pcb_info["copper_layers"] = int(bcfg["copper_layers"])

        bom_items: list[dict[str, Any]] = []
        if bcfg.get("bom"):
            bom_path = (base_dir / bcfg["bom"]).resolve()
            bom_items.extend(parse_bom_csv(bom_path, catalog))

        # Group duplicate LCSC / comment lines within the same board BOM so feeder count is accurate
        grouped: dict[str, dict[str, Any]] = {}
        for it in bom_items:
            key = it["lcsc"] or f"{it['comment']}::{it['footprint']}"
            unique_part_keys.add(key)
            if key not in grouped:
                grouped[key] = dict(it)
            else:
                grouped[key]["qty_per_board"] += it["qty_per_board"]
                grouped[key]["designators"] = grouped[key]["designators"] + it["designators"]
        board_parts = list(grouped.values())

        # --- Check Trap A1: 4+ layers ---
        layers = int(pcb_info["copper_layers"])
        max_layers = int(limits["max_copper_layers"])
        board_allow_4l = bool(limits["allow_4plus_layers"] or approvals.get("allow_4plus_layers"))
        if layers > max_layers and not board_allow_4l:
            errors.append(
                {
                    "code": "MANUFACTURING_TIER_LAYERS",
                    "board": bname,
                    "message": (
                        f"[{bname}] 銅箔層数が {layers} 層です（上限 {max_layers} 層）。"
                        "4層以上は基板費増＋特殊マスク時の Standard PCBA 強制を招くため、片田さんの事前承認（approved_exceptions.allow_4plus_layers）なしでは禁止です。"
                    ),
                }
            )

        # --- Check Trap A2: < 0.30 mm micro-via or blind/buried via ---
        min_drill_lim = float(limits["min_via_drill_mm"])
        min_outer_lim = float(limits["min_via_outer_mm"])
        allow_micro_via = bool(limits["allow_sub_030_via"] or approvals.get("allow_sub_030_via"))
        min_drill = pcb_info.get("min_via_drill_mm")
        min_outer = pcb_info.get("min_via_outer_mm")
        if not allow_micro_via:
            if min_drill is not None and min_drill < min_drill_lim - 1e-6:
                at = pcb_info.get("min_via_drill_at")
                loc = f" (例: x={at[0]:.2f}, y={at[1]:.2f})" if at else ""
                errors.append(
                    {
                        "code": "MANUFACTURING_TIER_MICRO_VIA",
                        "board": bname,
                        "message": (
                            f"[{bname}] 最小ビアドリル径が {min_drill:.2f} mm{loc}（0.30mm未満 計 {pcb_info.get('sub_030_via_count', 1)} 個）で上限基準（>= {min_drill_lim:.2f} mm）を逸脱しています。"
                            "JLCPCB の精密小径穴追加料金（1基板あたり数千〜1万円超）が発生するため事前承認なしでは禁止です。"
                        ),
                    }
                )
            if min_outer is not None and min_outer < min_outer_lim - 1e-6:
                errors.append(
                    {
                        "code": "MANUFACTURING_TIER_VIA_ANNULAR",
                        "board": bname,
                        "message": f"[{bname}] 最小ビア外径が {min_outer:.2f} mm で基準（>= {min_outer_lim:.2f} mm）未満です。",
                    }
                )
            if pcb_info.get("blind_buried_via_count", 0) > 0:
                errors.append(
                    {
                        "code": "MANUFACTURING_TIER_BLIND_VIA",
                        "board": bname,
                        "message": f"[{bname}] ブラインド／ベリードビアが {pcb_info['blind_buried_via_count']} 個検出されました（超高額オプションのため禁止）。",
                    }
                )

        # --- Check Trap A3: Standard PCBA escalation ---
        standard_reasons: list[str] = []
        if requested_pcba_tier == "standard":
            standard_reasons.append("pcba_tier=standard 指定")
        if pcb_info.get("double_sided_smd"):
            standard_reasons.append(
                f"両面 SMD 実装（表 {pcb_info.get('smd_front_footprints')} 点 / 裏 {pcb_info.get('smd_back_footprints')} 点）"
            )
        if (solder_mask, surface_finish) in ECONOMIC_INCOMPATIBLE_FINISH_COMBOS:
            standard_reasons.append(f"Economic PCBA 非対応の色・表面処理組合せ（{solder_mask} + {surface_finish}）")
        if pcb_info.get("fine_pitch_or_bga_refs"):
            standard_reasons.append(f"微細パッケージ/BGA（{', '.join(pcb_info['fine_pitch_or_bga_refs'][:4])}）")
        std_parts = [p["lcsc"] or p["comment"] for p in board_parts if p["standard_pcba_only"]]
        if std_parts:
            standard_reasons.append(f"Standard PCBA 専用部品（{', '.join(std_parts[:5])}）")
        tht_parts = [p["lcsc"] or p["comment"] for p in board_parts if p["is_tht_pcba"]]
        if tht_parts:
            standard_reasons.append(f"PCBA 手はんだ/挿入部品を含む（{', '.join(tht_parts[:5])}）")

        effective_pcba_tier = "standard" if (pcba_enabled and standard_reasons) else "economic"
        allow_std = bool(limits["allow_standard_pcba"] or approvals.get("allow_standard_pcba"))
        if pcba_enabled and effective_pcba_tier == "standard" and not allow_std:
            errors.append(
                {
                    "code": "STANDARD_PCBA_FORCED",
                    "board": bname,
                    "message": (
                        f"[{bname}] Standard PCBA への強制昇格トラップを検知しました（理由: {' / '.join(standard_reasons)}）。"
                        "段取り費 $25＋ステンシル $7.50 等が基板ごとに加算されるため、Economic PCBA 内に収めるか片田さんの事前承認を得てください。"
                    ),
                }
            )

        # --- Check Trap B1/B2/B3: Extended feeders, Premier markup, Low stock ---
        board_ext_parts = [p for p in board_parts if p["tier"] == "extended"]
        board_unknown_parts = [p for p in board_parts if p["tier"] == "unknown"]
        ext_count = len(board_ext_parts) if (pcba_enabled and not panelized_with) else 0
        total_extended_feeders += ext_count

        max_ext_board = int(limits["max_extended_feeders_per_board"])
        if pcba_enabled and len(board_ext_parts) > max_ext_board:
            errors.append(
                {
                    "code": "EXTENDED_FEEDER_BOARD_CAP",
                    "board": bname,
                    "message": (
                        f"[{bname}] 有料 Extended 部品が {len(board_ext_parts)} 品番あります（1基板上限 {max_ext_board} 品番、フィーダー費 +${len(board_ext_parts) * rates['extended_feeder_fee_usd']:.0f}）。"
                        "JLCPCB Basic / Preferred 部品への置き換えを検討してください。"
                    ),
                }
            )

        if pcba_enabled and board_unknown_parts:
            names = ", ".join((p["lcsc"] or p["comment"]) for p in board_unknown_parts[:6])
            msg = f"[{bname}] Basic/Extended 区分が未記録の部品が {len(board_unknown_parts)} 品番あります（{names}）。"
            if limits["fail_on_unknown_tier"]:
                errors.append({"code": "UNKNOWN_FEEDER_TIER", "board": bname, "message": msg})
            else:
                warnings.append({"code": "UNKNOWN_FEEDER_TIER", "board": bname, "message": msg})

        proto_board_qty = max(2 if pcba_enabled else 5, proto_units * qty_per_unit)
        proto_pcb_fab_qty = max(5, math.ceil(proto_board_qty / 5) * 5)
        prod_board_qty = max(5, prod_units * qty_per_unit)

        board_proto_parts_usd = 0.0
        board_prod_parts_usd = 0.0

        for p in board_parts:
            label = f"{p['lcsc']} ({p['comment']})" if p["lcsc"] else p["comment"]
            u_usd = p["unit_usd"]
            if u_usd is None and p["unit_jpy"] is not None:
                u_usd = p["unit_jpy"] / usd_jpy
            if u_usd is None:
                msg = f"[{bname}] 部品単価が未記録です: {label}（原価推計から漏れるのを防ぐため単価を記録してください）。"
                if limits["fail_on_missing_price"]:
                    errors.append({"code": "MISSING_PART_PRICE", "board": bname, "message": msg})
                else:
                    warnings.append({"code": "MISSING_PART_PRICE", "board": bname, "message": msg})
                u_usd = 0.05  # minimal passive fallback when unpriced

            ref_usd = p["ref_market_usd"]
            if ref_usd and ref_usd > 0 and u_usd >= float(limits["markup_min_abs_usd"]):
                ratio = u_usd / ref_usd
                delta = u_usd - ref_usd
                if ratio >= float(limits["markup_fail_ratio"]):
                    errors.append(
                        {
                            "code": "PREMIER_MARKUP_SEVERE",
                            "board": bname,
                            "message": (
                                f"[{bname}] LCSC 異常割高トラップ: {label} の LCSC 単価 ${u_usd:.2f} が正規代理店相場 ${ref_usd:.2f} の {ratio:.2f} 倍（+${delta:.2f}/個）です。"
                                "別品番への変更または自己調達・手はんだ分離を検討してください。"
                            ),
                        }
                    )
                elif ratio >= float(limits["markup_warn_ratio"]) or delta >= float(limits["markup_warn_delta_usd"]):
                    warnings.append(
                        {
                            "code": "PREMIER_MARKUP_WARN",
                            "board": bname,
                            "message": (
                                f"[{bname}] LCSC 割高部品警告: {label} の LCSC 単価 ${u_usd:.2f} が正規代理店相場 ${ref_usd:.2f} の {ratio:.2f} 倍（+${delta:.2f}/個）です。"
                            ),
                        }
                    )
            elif ref_usd is None and u_usd >= float(limits["unverified_high_price_warn_usd"]):
                warnings.append(
                    {
                        "code": "HIGH_PRICE_NO_MARKET_REF",
                        "board": bname,
                        "message": (
                            f"[{bname}] 高額部品 {label}（単価 ${u_usd:.2f}）に正規代理店相場（ref_market_usd）が未記録です。LCSC プレミア割高がないか確認してください。"
                        ),
                    }
                )

            needed_proto = max(p["min_order_qty"], proto_board_qty * p["qty_per_board"] + p["overage_qty"])
            needed_prod = max(p["min_order_qty"], prod_board_qty * p["qty_per_board"] + p["overage_qty"])

            overage_waste_usd = (needed_proto - proto_board_qty * p["qty_per_board"]) * u_usd
            if overage_waste_usd >= float(limits["waste_overage_warn_usd"]):
                warnings.append(
                    {
                        "code": "HIGH_OVERAGE_WASTE",
                        "board": bname,
                        "message": (
                            f"[{bname}] 試作時の余剰購入ロス警告: {label} は MOQ/予備枠により試作必要数に対し +${overage_waste_usd:.2f} の余剰部品費が発生します。"
                        ),
                    }
                )

            if p["stock"] is not None:
                min_stock_req = max(int(limits["min_stock_warn"]), needed_prod * 2)
                if p["stock"] < needed_proto:
                    errors.append(
                        {
                            "code": "OUT_OF_STOCK",
                            "board": bname,
                            "message": f"[{bname}] 在庫不足: {label} の在庫 {p['stock']} 個が試作必要数 {needed_proto} 個を下回っています。",
                        }
                    )
                elif p["stock"] < min_stock_req:
                    warnings.append(
                        {
                            "code": "LOW_STOCK_PART",
                            "board": bname,
                            "message": f"[{bname}] 在庫僅少警告: {label} の在庫が {p['stock']} 個（目安 {min_stock_req} 個未満）です。",
                        }
                    )

            board_proto_parts_usd += needed_proto * u_usd
            board_prod_parts_usd += needed_prod * u_usd

        # --- Bare PCB + PCBA fee calculation for this board ---
        area_m2 = (float(pcb_info["width_mm"]) * float(pcb_info["height_mm"])) / 1_000_000.0
        is_small = float(pcb_info["width_mm"]) <= 100.0 and float(pcb_info["height_mm"]) <= 100.0

        def calc_pcb_fab_usd(qty: int) -> float:
            if layers <= 2:
                base = float(rates["pcb_2l_small_5pcs_usd"]) if (is_small and qty <= 5) else max(
                    float(rates["pcb_2l_small_5pcs_usd"]) * (qty / 5.0) * 0.75,
                    area_m2 * qty * float(rates["pcb_2l_large_per_m2_usd"]),
                )
            else:
                base = float(rates["pcb_4l_small_5pcs_usd"]) if (is_small and qty <= 5) else max(
                    float(rates["pcb_4l_small_5pcs_usd"]) * (qty / 5.0) * 0.8,
                    area_m2 * qty * float(rates["pcb_4l_large_per_m2_usd"]),
                )
            if surface_finish == "enig":
                base += float(rates["enig_surcharge_per_job_usd"])
            if layers >= 4 and solder_mask not in ("green",):
                base += float(rates["special_mask_4l_surcharge_usd"])
            if min_drill is not None and min_drill < 0.2999:
                base += float(rates["micro_via_surcharge_per_job_usd"])
            return base

        def calc_pcba_fee_usd(assembled_qty: int) -> float:
            if not pcba_enabled:
                return 0.0
            fee = 0.0
            if not panelized_with:
                if effective_pcba_tier == "standard":
                    fee += float(rates["standard_setup_usd"]) + float(rates["standard_stencil_usd"])
                    if pcb_info.get("double_sided_smd"):
                        fee += float(rates["double_side_standard_extra_usd"])
                else:
                    fee += float(rates["economic_setup_usd"]) + float(rates["economic_stencil_usd"])
                fee += len(board_ext_parts) * float(rates["extended_feeder_fee_usd"])
            joints = int(pcb_info.get("smd_pad_joints") or sum(p["qty_per_board"] * 2 for p in board_parts if p["tier"] != "manual"))
            fee += assembled_qty * joints * float(rates["smd_joint_fee_usd"])
            if tht_parts:
                tht_pin_cnt = sum(p["qty_per_board"] * 2 for p in board_parts if p["is_tht_pcba"])
                fee += float(rates["tht_setup_usd"]) + assembled_qty * tht_pin_cnt * float(rates["tht_pin_fee_usd"])
            return fee

        if pcba_enabled and not panelized_with:
            pcba_job_count += 1

        b_proto_fab = (0.0 if panelized_with else calc_pcb_fab_usd(proto_pcb_fab_qty)) + calc_pcba_fee_usd(proto_board_qty)
        b_prod_fab = (0.0 if panelized_with else calc_pcb_fab_usd(prod_board_qty)) + calc_pcba_fee_usd(prod_board_qty)

        proto_fab_assembly_usd += b_proto_fab
        prod_fab_assembly_usd += b_prod_fab
        proto_parts_usd += board_proto_parts_usd
        prod_parts_usd += board_prod_parts_usd

        board_reports.append(
            {
                "name": bname,
                "qty_per_unit": qty_per_unit,
                "pcba": pcba_enabled,
                "panelized_with": panelized_with,
                "copper_layers": layers,
                "dimensions_mm": [pcb_info["width_mm"], pcb_info["height_mm"]],
                "min_via_drill_mm": min_drill,
                "min_via_outer_mm": min_outer,
                "double_sided_smd": pcb_info.get("double_sided_smd", False),
                "effective_pcba_tier": effective_pcba_tier if pcba_enabled else "none",
                "standard_reasons": standard_reasons,
                "unique_parts": len(board_parts),
                "extended_feeders": len(board_ext_parts),
                "proto_fab_assembly_usd": round(b_proto_fab, 2),
                "proto_parts_usd": round(board_proto_parts_usd, 2),
                "prod_fab_assembly_usd": round(b_prod_fab, 2),
                "prod_parts_usd": round(board_prod_parts_usd, 2),
            }
        )

    # Off-PCBA / manual self-sourced BOM (switches, sockets, battery contacts, enclosures, etc. if provided)
    manual_proto_usd = 0.0
    manual_prod_usd = 0.0
    if config.get("manual_bom"):
        m_items = parse_bom_csv((base_dir / config["manual_bom"]).resolve(), catalog)
        for m in m_items:
            unique_part_keys.add(m["lcsc"] or f"manual::{m['comment']}")
            u = m["unit_usd"] if m["unit_usd"] is not None else ((m["unit_jpy"] or 0.0) / usd_jpy)
            manual_proto_usd += max(m["min_order_qty"], proto_units * m["qty_per_board"]) * u
            manual_prod_usd += max(m["min_order_qty"], prod_units * m["qty_per_board"]) * u

    proto_parts_usd += manual_proto_usd
    prod_parts_usd += manual_prod_usd

    # Project-level checks: total extended feeders & separate PCBA jobs
    max_ext_total = int(limits["max_extended_feeders_total"])
    if total_extended_feeders > max_ext_total:
        errors.append(
            {
                "code": "EXTENDED_FEEDER_TOTAL_CAP",
                "board": "PROJECT",
                "message": (
                    f"[全体] 有料 Extended フィーダー総数が {total_extended_feeders} 枠（上限 {max_ext_total} 枠、フィーダー固定費だけで +${total_extended_feeders * rates['extended_feeder_fee_usd']:.0f} ≒ {round(total_extended_feeders * rates['extended_feeder_fee_usd'] * usd_jpy):,}円）を超過しています。"
                ),
            }
        )

    max_jobs = int(limits["max_separate_pcba_jobs"])
    allow_multi_jobs = bool(approvals.get("allow_separate_pcba_jobs"))
    if pcba_job_count > max_jobs and not allow_multi_jobs:
        warnings.append(
            {
                "code": "SEPARATE_PCBA_JOBS_MULTIPLIER",
                "board": "PROJECT",
                "message": (
                    f"[全体] 個別 PCBA ジョブが {pcba_job_count} 基板に分かれています（目安上限 {max_jobs}）。"
                    "基板ごとに段取り費と Extended フィーダー費が重複課金されるため、小基板は面付け（パネル化）または手はんだ分離を検討してください。"
                ),
            }
        )

    shipping_proto_usd = float(rates["shipping_proto_usd"]) if boards_cfg else 0.0
    shipping_prod_usd = float(rates["shipping_prod_usd"]) if boards_cfg else 0.0

    proto_subtotal_usd = proto_fab_assembly_usd + proto_parts_usd + shipping_proto_usd
    proto_total_jpy = round(proto_subtotal_usd * usd_jpy * (1.0 + tax_rate))
    proto_unit_jpy = round(proto_total_jpy / max(1, proto_units))

    prod_subtotal_usd = prod_fab_assembly_usd + prod_parts_usd + shipping_prod_usd
    prod_total_jpy = round(prod_subtotal_usd * usd_jpy * (1.0 + tax_rate))
    prod_unit_jpy = round(prod_total_jpy / max(1, prod_units))

    if limits.get("max_proto_total_jpy") is not None:
        cap_proto = int(limits["max_proto_total_jpy"])
        if proto_total_jpy > cap_proto:
            errors.append(
                {
                    "code": "PROTO_BUDGET_EXCEEDED",
                    "board": "PROJECT",
                    "message": (
                        f"[全体] 試作 {proto_units} 台の推計支払総額 {proto_total_jpy:,} 円が目標上限 {cap_proto:,} 円を +{proto_total_jpy - cap_proto:,} 円超過しています。"
                    ),
                }
            )

    if limits.get("max_prod_unit_jpy") is not None:
        cap_unit = int(limits["max_prod_unit_jpy"])
        if prod_unit_jpy > cap_unit:
            errors.append(
                {
                    "code": "PROD_UNIT_BUDGET_EXCEEDED",
                    "board": "PROJECT",
                    "message": (
                        f"[全体] {prod_units} 台頒布時の 1 台あたり推計原価 {prod_unit_jpy:,} 円が目標上限 {cap_unit:,} 円を +{prod_unit_jpy - cap_unit:,} 円超過しています。"
                    ),
                }
            )

    max_layers_seen = max((b["copper_layers"] for b in board_reports), default=2)
    drills_seen = [b["min_via_drill_mm"] for b in board_reports if b["min_via_drill_mm"] is not None]
    min_drill_seen = min(drills_seen) if drills_seen else None
    tiers_seen = sorted({b["effective_pcba_tier"] for b in board_reports if b["pcba"]})

    return {
        "ok": len(errors) == 0,
        "status": "PASS" if not errors else "FAIL",
        "project": config.get("project", "hardware-pcb"),
        "rates": {
            "usd_jpy": usd_jpy,
            "consumption_tax_rate": tax_rate,
            "proto_units": proto_units,
            "prod_units": prod_units,
        },
        "limits": {
            "max_proto_total_jpy": limits.get("max_proto_total_jpy"),
            "max_prod_unit_jpy": limits.get("max_prod_unit_jpy"),
            "max_extended_feeders_total": max_ext_total,
            "max_copper_layers": int(limits["max_copper_layers"]),
            "min_via_drill_mm": float(limits["min_via_drill_mm"]),
        },
        "summary": {
            "unique_parts_total": len(unique_part_keys),
            "extended_feeders_total": total_extended_feeders,
            "pcba_jobs": pcba_job_count,
            "max_copper_layers": max_layers_seen,
            "min_via_drill_mm": min_drill_seen,
            "pcba_tiers": tiers_seen,
            "proto_units": proto_units,
            "proto_fab_assembly_usd": round(proto_fab_assembly_usd, 2),
            "proto_parts_usd": round(proto_parts_usd, 2),
            "proto_shipping_usd": round(shipping_proto_usd, 2),
            "proto_total_usd_ex_tax": round(proto_subtotal_usd, 2),
            "proto_total_jpy": proto_total_jpy,
            "proto_unit_jpy": proto_unit_jpy,
            "prod_units": prod_units,
            "prod_total_usd_ex_tax": round(prod_subtotal_usd, 2),
            "prod_total_jpy": prod_total_jpy,
            "prod_unit_jpy": prod_unit_jpy,
            "error_count": len(errors),
            "warning_count": len(warnings),
        },
        "boards": board_reports,
        "errors": errors,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# PR Markdown & Token-Frugal Summary Formatters
# ---------------------------------------------------------------------------
def _fmt_delta_jpy(cur: int, prev: int | None) -> str:
    if prev is None:
        return "（基準なし）"
    diff = cur - prev
    if diff == 0:
        return "±0 円"
    sign = "+" if diff > 0 else ""
    return f"{sign}{diff:,} 円"


def _fmt_delta_int(cur: int, prev: int | None, unit: str = "") -> str:
    if prev is None:
        return "—"
    diff = cur - prev
    if diff == 0:
        return f"±0{unit}"
    sign = "+" if diff > 0 else ""
    return f"{sign}{diff}{unit}"


def render_markdown(report: dict[str, Any], baseline: dict[str, Any] | None = None) -> str:
    s = report["summary"]
    lim = report["limits"]
    bs = baseline.get("summary") if baseline else None

    proto_n = s["proto_units"]
    prod_n = s["prod_units"]
    via_str = f"{s['min_via_drill_mm']:.2f} mm" if s["min_via_drill_mm"] is not None else "ビアなし"
    tier_str = " / ".join(s["pcba_tiers"]) if s["pcba_tiers"] else "PCBAなし"

    prev_proto = bs["proto_total_jpy"] if bs else None
    prev_prod_u = bs["prod_unit_jpy"] if bs else None
    prev_parts = bs["unique_parts_total"] if bs else None
    prev_ext = bs["extended_feeders_total"] if bs else None
    if bs:
        prev_via = f"{bs['min_via_drill_mm']:.2f}" if bs.get("min_via_drill_mm") is not None else "-"
        prev_tiers = "/".join(bs.get("pcba_tiers") or []) or "none"
        prev_spec_str = f"{bs['max_copper_layers']}層 / {prev_via}mm / {prev_tiers}"
    else:
        prev_spec_str = "—"

    proto_cap_txt = f"（上限 {lim['max_proto_total_jpy']:,} 円）" if lim.get("max_proto_total_jpy") else ""
    prod_cap_txt = f"（上限 {lim['max_prod_unit_jpy']:,} 円）" if lim.get("max_prod_unit_jpy") else ""

    lines = [
        f"### JLCPCB 原価・課金トラップ自動検査（判定: **{report['status']}**）",
        "",
        "| 指標 | 変更前 | 変更後 | 差分 | 上限・基準 |",
        "|---|---:|---:|---:|---|",
        (
            f"| **試作 {proto_n} 台 推計支払総額**（固定費・送料・税込） | "
            f"{f'{prev_proto:,} 円' if prev_proto is not None else '—'} | "
            f"**{s['proto_total_jpy']:,} 円**（${s['proto_total_usd_ex_tax']:.2f} 税抜） | "
            f"**{_fmt_delta_jpy(s['proto_total_jpy'], prev_proto)}** | "
            f"{proto_cap_txt or '目標バジェット内'} |"
        ),
        (
            f"| **{prod_n} 台頒布時 1 台あたり原価**（送料・税込） | "
            f"{f'{prev_prod_u:,} 円' if prev_prod_u is not None else '—'} | "
            f"**{s['prod_unit_jpy']:,} 円/台** | "
            f"**{_fmt_delta_jpy(s['prod_unit_jpy'], prev_prod_u)}** | "
            f"{prod_cap_txt or '目標単価内'} |"
        ),
        (
            f"| 総品番数 / 有料 Extended フィーダー枠 | "
            f"{f'{prev_parts} 品番 / {prev_ext} 枠' if prev_parts is not None else '—'} | "
            f"{s['unique_parts_total']} 品番 / **{s['extended_feeders_total']} 枠** | "
            f"{_fmt_delta_int(s['unique_parts_total'], prev_parts, '品番')} / {_fmt_delta_int(s['extended_feeders_total'], prev_ext, '枠')} | "
            f"Extended <= {lim['max_extended_feeders_total']} 枠 |"
        ),
        (
            f"| 最大銅箔層数 / 最小ビアドリル / PCBA 区分 | "
            f"{prev_spec_str} | "
            f"{s['max_copper_layers']} 層 / {via_str} / **{tier_str}** | — | "
            f"<= {lim['max_copper_layers']} 層・>= {lim['min_via_drill_mm']:.2f} mm・Economic |"
        ),
    ]

    if report["errors"]:
        lines.append("")
        lines.append("#### 検出された課金トラップ・上限超過（FAIL — 解消または事前承認が必要）")
        for e in report["errors"]:
            lines.append(f"- **[{e['code']}]** {e['message']}")

    if report["warnings"]:
        lines.append("")
        lines.append("#### 割高部品・在庫・構成の注意（WARN）")
        for w in report["warnings"]:
            lines.append(f"- [{w['code']}] {w['message']}")

    lines.append("")
    lines.append(
        f"<sub>換算前提: 1 USD = {report['rates']['usd_jpy']:.1f} JPY、消費税 {int(report['rates']['consumption_tax_rate'] * 100)}%、"
        f"PCBA ジョブ数 {s['pcba_jobs']}（試作部品費 ${s['proto_parts_usd']:.2f}＋製造実装固定費 ${s['proto_fab_assembly_usd']:.2f}＋送料 ${s['proto_shipping_usd']:.2f}）</sub>"
    )
    return "\n".join(lines)


def render_compact_summary(report: dict[str, Any], baseline: dict[str, Any] | None = None) -> str:
    s = report["summary"]
    bs = baseline.get("summary") if baseline else None
    delta_proto = _fmt_delta_jpy(s["proto_total_jpy"], bs["proto_total_jpy"] if bs else None)
    delta_unit = _fmt_delta_jpy(s["prod_unit_jpy"], bs["prod_unit_jpy"] if bs else None)
    out = [
        (
            f"[jlcpcb-cost-guard] {report['status']} | project={report['project']} | "
            f"試作{s['proto_units']}台={s['proto_total_jpy']:,}円 ({delta_proto}) | "
            f"{s['prod_units']}台頒布単価={s['prod_unit_jpy']:,}円/台 ({delta_unit}) | "
            f"品番={s['unique_parts_total']} Extended={s['extended_feeders_total']}枠 "
            f"層={s['max_copper_layers']}L min_via={s['min_via_drill_mm']}mm PCBA={'/'.join(s['pcba_tiers']) or 'none'} | "
            f"errors={s['error_count']} warnings={s['warning_count']}"
        )
    ]
    for e in report["errors"]:
        out.append(f"  FAIL [{e['code']}] {e['message']}")
    for w in report["warnings"][:10]:
        out.append(f"  WARN [{w['code']}] {w['message']}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Built-in Self-Test Suite (Positive, Negative, and Real Bloat Scenarios)
# ---------------------------------------------------------------------------
class CostGuardSelfTests(unittest.TestCase):
    def setUp(self) -> None:
        self.td = Path(tempfile.mkdtemp(prefix="jlcpcb-guard-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.td, ignore_errors=True)

    def _write(self, rel: str, content: str) -> Path:
        p = self.td / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return p

    def test_01_slim_2layer_economic_passes_within_budget(self) -> None:
        self._write(
            "main.kicad_pcb",
            """(kicad_pcb (version 20240108)
              (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
              (gr_rect (start 0 0) (end 95 72) (layer "Edge.Cuts"))
              (via (at 20 15) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu"))
              (footprint "Resistor_SMD:R_0402" (layer "F.Cu") (at 10 10) (attr smd)
                (property "Reference" "R1")
                (pad "1" smd rect (at -0.5 0) (size 0.5 0.5) (layers "F.Cu"))
                (pad "2" smd rect (at 0.5 0) (size 0.5 0.5) (layers "F.Cu")))
            )""",
        )
        self._write(
            "bom.csv",
            "Comment,Designator,Footprint,LCSC\n"
            "5.1k,R1 R2,R_0402,C25905\n"
            "100nF,C1 C2 C3,C_0402,C1525\n"
            "nRF52840-Mod,U1,MDBT50Q,C5118825\n"
            "USBLC6-2SC6,D1,SOT-23-6,C7519\n",
        )
        cfg = {
            "project": "slim-split-kb",
            "limits": {
                "max_proto_total_jpy": 65000,
                "max_prod_unit_jpy": 12000,
                "max_extended_feeders_total": 12,
            },
            "parts_catalog": {
                "C25905": {"tier": "basic", "lcsc_unit_usd": 0.002, "stock": 500000},
                "C1525": {"tier": "basic", "lcsc_unit_usd": 0.003, "stock": 800000},
                "C5118825": {"tier": "extended", "lcsc_unit_usd": 7.20, "ref_market_usd": 6.80, "stock": 420},
                "C7519": {"tier": "preferred", "lcsc_unit_usd": 0.14, "stock": 15000},
            },
            "boards": [
                {
                    "name": "reversible_main",
                    "qty_per_unit": 2,
                    "pcb": "main.kicad_pcb",
                    "bom": "bom.csv",
                    "solder_mask": "black",
                    "surface_finish": "hasl",
                }
            ],
        }
        rep = evaluate_project(cfg, self.td)
        self.assertTrue(rep["ok"], rep["errors"])
        self.assertEqual(rep["summary"]["extended_feeders_total"], 1)
        self.assertEqual(rep["summary"]["max_copper_layers"], 2)
        self.assertAlmostEqual(rep["summary"]["min_via_drill_mm"], 0.30)
        self.assertEqual(rep["summary"]["pcba_tiers"], ["economic"])
        self.assertLess(rep["summary"]["proto_total_jpy"], 65000)

    def test_02_bloated_4layer_microvia_standard_pcba_and_markup_fails_all_traps(self) -> None:
        # Reproduces the exact "AI safety-review addition spiral":
        # 4-layer + 0.25mm Kelvin micro-via + Black+ENIG + double-sided SMD + 62 Extended feeders + $18.50 vs $9.80 premier markup
        self._write(
            "bloated.kicad_pcb",
            """(kicad_pcb (version 20240108)
              (layers (0 "F.Cu" signal) (1 "In1.Cu" signal) (2 "In2.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
              (gr_rect (start 0 0) (end 115 98) (layer "Edge.Cuts"))
              (via (at 42.5 31.2) (size 0.40) (drill 0.25) (layers "F.Cu" "B.Cu"))
              (footprint "Package_DFN:DFN-6" (layer "F.Cu") (at 10 10) (attr smd)
                (property "Reference" "U1")
                (pad "1" smd rect (at 0 0) (size 0.4 0.4) (layers "F.Cu")))
              (footprint "Capacitor_SMD:C_0402" (layer "B.Cu") (at 12 10) (attr smd)
                (property "Reference" "C99")
                (pad "1" smd rect (at 0 0) (size 0.5 0.5) (layers "B.Cu")))
            )""",
        )
        bom_lines = ["Comment,Designator,Footprint,LCSC,Tier,Unit Price USD,Ref Market USD,Stock"]
        bom_lines.append("PremierModule,U1,MOD,C990001,Extended,18.50,9.80,15")
        for i in range(1, 22):
            bom_lines.append(f"OverkillSupervisor{i},U{i+1},SOT-23-5,C8800{i:02d},Extended,0.85,0.70,500")
        self._write("bloated_bom.csv", "\n".join(bom_lines) + "\n")

        cfg = {
            "project": "bloated-kb",
            "limits": {
                "max_proto_total_jpy": 75000,
                "max_prod_unit_jpy": 15000,
                "max_extended_feeders_total": 18,
                "max_extended_feeders_per_board": 12,
            },
            "boards": [
                {
                    "name": f"sub_board_{b}",
                    "qty_per_unit": 1,
                    "pcb": "bloated.kicad_pcb",
                    "bom": "bloated_bom.csv",
                    "solder_mask": "black",
                    "surface_finish": "enig",
                }
                for b in range(1, 4)
            ],
        }
        rep = evaluate_project(cfg, self.td)
        self.assertFalse(rep["ok"])
        codes = {e["code"] for e in rep["errors"]}
        wcodes = {w["code"] for w in rep["warnings"]}
        self.assertIn("MANUFACTURING_TIER_LAYERS", codes)
        self.assertIn("MANUFACTURING_TIER_MICRO_VIA", codes)
        self.assertIn("STANDARD_PCBA_FORCED", codes)
        self.assertIn("EXTENDED_FEEDER_BOARD_CAP", codes)
        self.assertIn("EXTENDED_FEEDER_TOTAL_CAP", codes)
        self.assertIn("PROTO_BUDGET_EXCEEDED", codes)
        self.assertIn("PREMIER_MARKUP_WARN", wcodes)
        self.assertIn("LOW_STOCK_PART", wcodes)
        self.assertGreater(rep["summary"]["proto_total_jpy"], 140000)

    def test_03_approved_exceptions_and_markdown_delta_table(self) -> None:
        self._write(
            "b.kicad_pcb",
            """(kicad_pcb (layers (0 "F.Cu" signal) (1 "In1.Cu" signal) (2 "In2.Cu" signal) (31 "B.Cu" signal))
              (gr_rect (start 0 0) (end 60 40) (layer "Edge.Cuts"))
              (via (at 5 5) (size 0.45) (drill 0.25) (layers "F.Cu" "B.Cu")))""",
        )
        self._write("b.csv", "Comment,Designator,Footprint,LCSC,Tier,Unit Price USD\n10k,R1,0402,C25804,Basic,0.002\n")
        base_cfg = {
            "project": "delta-demo",
            "boards": [{"name": "core", "pcb": "b.kicad_pcb", "bom": "b.csv", "pcba_tier": "standard"}],
        }
        before = evaluate_project(base_cfg, self.td)
        self.assertFalse(before["ok"])

        approved_cfg = {
            **base_cfg,
            "approved_exceptions": {
                "allow_4plus_layers": "Owner approved 2026-12-25",
                "allow_sub_030_via": "Owner approved 2026-12-25",
                "allow_standard_pcba": "Owner approved 2026-12-25",
            },
        }
        after = evaluate_project(approved_cfg, self.td)
        self.assertTrue(after["ok"], after["errors"])
        md = render_markdown(after, before)
        self.assertIn("試作 2 台 推計支払総額", md)
        self.assertIn("20 台頒布時 1 台あたり原価", md)
        self.assertIn("PASS", md)


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------
def build_single_board_config(args: argparse.Namespace) -> tuple[dict[str, Any], Path]:
    pcb_p = Path(args.pcb).resolve() if args.pcb else None
    bom_p = Path(args.bom).resolve() if args.bom else None
    base_dir = (pcb_p.parent if pcb_p else (bom_p.parent if bom_p else Path.cwd()))
    limits: dict[str, Any] = {}
    if args.max_proto_jpy is not None:
        limits["max_proto_total_jpy"] = args.max_proto_jpy
    if args.max_prod_unit_jpy is not None:
        limits["max_prod_unit_jpy"] = args.max_prod_unit_jpy
    if args.max_extended is not None:
        limits["max_extended_feeders_total"] = args.max_extended
        limits["max_extended_feeders_per_board"] = args.max_extended
    if args.max_layers is not None:
        limits["max_copper_layers"] = args.max_layers
    if args.min_via_drill is not None:
        limits["min_via_drill_mm"] = args.min_via_drill

    approvals: dict[str, Any] = {}
    if args.allow_4plus_layers:
        approvals["allow_4plus_layers"] = "CLI flag"
    if args.allow_sub_030_via:
        approvals["allow_sub_030_via"] = "CLI flag"
    if args.allow_standard_pcba:
        approvals["allow_standard_pcba"] = "CLI flag"

    board: dict[str, Any] = {
        "name": args.board_name or (pcb_p.stem if pcb_p else (bom_p.stem if bom_p else "main")),
        "qty_per_unit": args.qty_per_unit,
        "solder_mask": args.solder_mask,
        "surface_finish": args.surface_finish,
    }
    if pcb_p:
        board["pcb"] = str(pcb_p)
    if bom_p:
        board["bom"] = str(bom_p)

    cfg: dict[str, Any] = {
        "project": args.project,
        "rates": {
            "proto_units": args.proto_units,
            "prod_units": args.prod_units,
            "usd_jpy": args.usd_jpy,
        },
        "limits": limits,
        "approved_exceptions": approvals,
        "boards": [board],
    }
    if args.catalog:
        cfg["catalog_file"] = str(Path(args.catalog).resolve())
    return cfg, base_dir


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="JLCPCB Cost & Billing-Trap Guardrail CLI (zero-dependency KiCad PCB + BOM checker)"
    )
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit test suite and exit")
    ap.add_argument("--config", help="Path to project budget/boards JSON file (recommended for multi-board repos)")
    ap.add_argument("--pcb", help="Single-board mode: path to .kicad_pcb file")
    ap.add_argument("--bom", help="Single-board mode: path to JLCPCB/KiCad BOM CSV file")
    ap.add_argument("--catalog", help="Optional parts catalog JSON (LCSC tier, unit_usd, ref_market_usd, stock)")
    ap.add_argument("--baseline", help="Optional previous JSON report path to compute PR cost delta")
    ap.add_argument("--project", default="hardware-pcb", help="Project name for single-board mode")
    ap.add_argument("--board-name", default="", help="Board label for single-board mode")
    ap.add_argument("--qty-per-unit", type=int, default=1, help="Boards needed per 1 finished product unit")
    ap.add_argument("--solder-mask", default="green", help="Solder mask color (green, black, matte_black, white...)")
    ap.add_argument("--surface-finish", default="hasl", help="Surface finish (hasl, enig)")
    ap.add_argument("--proto-units", type=int, default=2, help="Prototype product units to estimate (default: 2)")
    ap.add_argument("--prod-units", type=int, default=20, help="Production/distribution batch units (default: 20)")
    ap.add_argument("--usd-jpy", type=float, default=158.0, help="USD/JPY exchange rate (default: 158.0)")
    ap.add_argument("--max-proto-jpy", type=int, default=None, help="Fail if prototype out-of-pocket JPY exceeds cap")
    ap.add_argument("--max-prod-unit-jpy", type=int, default=None, help="Fail if prod per-unit JPY exceeds cap")
    ap.add_argument("--max-extended", type=int, default=None, help="Fail if paid Extended feeder count exceeds cap")
    ap.add_argument("--max-layers", type=int, default=None, help="Max allowed copper layers without approval (default: 2)")
    ap.add_argument("--min-via-drill", type=float, default=None, help="Min allowed via drill mm without approval (default: 0.30)")
    ap.add_argument("--allow-4plus-layers", action="store_true", help="Owner pre-approved 4+ copper layers")
    ap.add_argument("--allow-sub-030-via", action="store_true", help="Owner pre-approved <0.30mm micro-vias")
    ap.add_argument("--allow-standard-pcba", action="store_true", help="Owner pre-approved Standard PCBA tier")
    ap.add_argument(
        "--format",
        choices=("summary", "markdown", "json"),
        default="summary",
        help="Stdout output format (summary is token-frugal for AI workers; markdown for PR body)",
    )
    ap.add_argument("--markdown-out", help="Write PR cost & delta Markdown table to file")
    ap.add_argument("--json-out", help="Write machine-readable JSON report to file (for --baseline comparisons)")

    args = ap.parse_args(argv)

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(CostGuardSelfTests)
        res = unittest.TextTestRunner(stream=sys.stderr, verbosity=2).run(suite)
        out = {"ok": res.wasSuccessful(), "tests_run": res.testsRun, "failures": len(res.failures) + len(res.errors)}
        print(json.dumps(out))
        return 0 if res.wasSuccessful() else 1

    if args.config:
        cfg_path = Path(args.config).resolve()
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        base_dir = cfg_path.parent
    elif args.pcb or args.bom:
        cfg, base_dir = build_single_board_config(args)
    else:
        ap.error("Specify --config <budget.json>, or --pcb / --bom (or --self-test).")
        return 64

    baseline = None
    if args.baseline:
        bp = Path(args.baseline).resolve()
        if bp.is_file():
            baseline = json.loads(bp.read_text(encoding="utf-8"))

    report = evaluate_project(cfg, base_dir)
    md = render_markdown(report, baseline)

    if args.json_out:
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.markdown_out:
        mp = Path(args.markdown_out)
        mp.parent.mkdir(parents=True, exist_ok=True)
        mp.write_text(md + "\n", encoding="utf-8")

    if args.format == "json":
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif args.format == "markdown":
        print(md)
    else:
        print(render_compact_summary(report, baseline))

    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
