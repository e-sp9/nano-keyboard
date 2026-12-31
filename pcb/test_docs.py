# SPDX-License-Identifier: MIT
"""The documents: links that lead somewhere, and numbers that are still true."""

import csv
import json
import re
import tomllib

import circuit as c
import pytest
from netlist import ROOT, load

N = load()
PARTS = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
DOCS = [
    p
    for p in ROOT.rglob("*.md")
    if not {".scratch", ".venv", "node_modules"} & set(p.relative_to(ROOT).parts)
]


def text(name):
    return (ROOT / name).read_text()


def anchors(path):
    """GitHub's anchors: lower case, spaces to hyphens, punctuation dropped."""
    body = re.sub(r"^```.*?^```", "", path.read_text(), flags=re.MULTILINE | re.DOTALL)
    found = set()
    for title in re.findall(r"^#{1,6} (.+)$", body, re.MULTILINE):
        title = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", title)
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        found.add(slug)
    return found


@pytest.mark.parametrize("path", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_exist(path):
    body = re.sub(r"^```.*?^```", "", path.read_text(), flags=re.MULTILINE | re.DOTALL)
    for target in re.findall(r"\]\(([^)\s]+)\)", body):
        if re.match(r"[a-z]+:", target):
            continue
        name, _, anchor = target.partition("#")
        file = (path.parent / name).resolve() if name else path
        assert file.exists(), target
        if anchor and file.suffix == ".md":
            assert anchor in anchors(file), target


def rows(name):
    """Cells of every table row of a document."""
    for line in text(name).splitlines():
        if line.startswith("|") and not re.fullmatch(r"[|\s:-]+", line):
            yield [cell.strip() for cell in line.strip().strip("|").split("|")]


def test_design_quotes_the_calculations():
    design = text("pcb/DESIGN.md")
    s, m = c.supply(), c.matrix()
    low, high = c.vbus_capacitance()
    for quoted in (
        f"**{c.hot_plug_peak(c.X7R_1U_50V):.1f} V**",
        f"{c.hot_plug_peak(c.X5R_1U_50V):.1f} V",
        f"{low * 1e6:.2f}〜{high * 1e6:.2f} µF",
        f"{s['load'] * 1e3:.1f} mA",
        f"| {s['ldo_in_min']:.2f} V |",
        f"| {s['headroom']:.2f} V |",
        f"{s['out'][0]:.3f}〜{s['out'][1]:.3f} V",
        f"| {s['rise']:.0f} K |",
        f"{s['cout'] * 1e6:.2f} µF",
        f"| {m['high']:.2f} V |",
        f"| {m['idle']:.2f} V |",
        f"| {m['coupled']:.2f} V |",
        f"| {m['rise'] * 1e6:.2f} µs |",
        f"| {m['fall'] * 1e6:.1f} µs |",
        f"| {m['scan'] * 1e3:.2f} ms |",
        f"| {c.strand():.3f} mm |",
        f"| {c.strand_edge(0.80):.3f} mm |",
        f"{c.strand_edge(0.90):.3f} mm",
    ):
        assert quoted in design, quoted
    a, b = (c.crystal(*c.CRYSTALS[k]) for k in ("TX322512M4DBDE2T", "ABM8-272-T3"))
    assert f"| {a / b:.2f} |" in design
    # the same load in the two other documents that quote it
    load_ma = f"{s['load'] * 1e3:.1f} mA"
    assert load_ma in text("firmware/README.md") and load_ma in text("pcb/BRINGUP.md")


def test_design_states_the_agreed_limits():
    limits = json.loads(text("pcb/jlcpcb-budget.json"))["limits"]
    design = text("pcb/DESIGN.md")
    assert f"| {limits['max_proto_total_jpy']:,} 円 |" in design
    assert f"| {limits['max_prod_unit_jpy']:,} 円 |" in design
    assert f"| {limits['max_extended_feeders_total']} 枠 |" in design


def test_design_lists_the_ribbon_pairs():
    """The table in DESIGN.md is the netlist, core by core."""
    table = {
        int(r[0]): r[1:]
        for r in rows("pcb/DESIGN.md")
        if len(r) == 5 and r[0].isdigit()
    }
    assert sorted(table) == list(range(10))
    for net, right, left, series in table.values():
        fpc = N.net("J2", int(right))
        assert {N.net(series, 1), N.net(series, 2)} == {fpc, net}
        name = net if net.startswith("ROW") else net[1:]
        assert N.net("J3", int(left)) == f"L_{name}"


def test_pin_table_is_the_pin_map():
    m = tomllib.loads(text("pcb/pinmap.toml"))["matrix"]
    table = {r[0]: r[1] for r in rows("pcb/DESIGN.md") if len(r) == 3}
    for name, nets, pins in (
        ("ROW0〜ROW3", m["row_nets"], m["row_pins"]),
        ("LCOL0〜LCOL5", m["col_nets"][:6], m["col_pins"][:6]),
        ("RCOL0〜RCOL5", m["col_nets"][6:], m["col_pins"][6:]),
    ):
        assert nets[0] == name.split("〜")[0] and nets[-1] == name.split("〜")[1]
        assert table[name] == "GPIO" + "、".join(p.removeprefix("GPIO") for p in pins)


def test_parts_table_is_the_recorded_stock():
    with (ROOT / "pcb" / "jlc_stock.csv").open() as f:
        stock = {r["lcsc"]: r for r in csv.DictReader(f)}
    with (ROOT / "pcb" / "bom.csv").open() as f:
        bom = {r["lcsc"]: r for r in csv.DictReader(f) if r["assembly"] == "PCBA"}
    seen = {}
    for r in rows("pcb/DATASHEETS.md"):
        if len(r) == 7 and (m := re.match(r"\[(C\d+)\]", r[2])):
            seen[m[1]] = r
    assert set(seen) == set(bom)
    for code, (refs, part, _, tier, qty, price, count) in seen.items():
        s = stock[code]
        assert part.startswith(bom[code]["mpn"] + "（")
        assert (tier, qty) == (s["tier"], bom[code]["qty"]), code
        assert price == "$" + s["usd_tiers"].split()[0].split(":")[1], code
        assert count == f"{int(s['stock']):,}", code
        listed = []
        for item in refs.split("、"):
            first, _, last = item.partition("〜")
            prefix = first.rstrip("0123456789")
            a = int(first[len(prefix) :])
            b = int(last[len(prefix) :]) if last else a
            listed += [f"{prefix}{i}" for i in range(a, b + 1)]
        assert listed == bom[code]["refs"].split(), code


def test_market_prices_are_the_ones_in_the_part_list():
    table = {r[0]: r[1:] for r in rows("pcb/DATASHEETS.md") if len(r) == 4}
    for d in PARTS.values():
        if "market_usd" in d:
            jlc, market, ratio = table[d["mpn"].removesuffix("-P-T7")]
            assert market.startswith(f"${d['market_usd']:.2f}")
            assert float(ratio) == pytest.approx(
                float(jlc[1:]) / d["market_usd"], abs=0.006
            )


def test_bringup_measures_what_is_on_the_board():
    """Every test land of the schematic with the net the procedure names."""
    lands = {r[0]: r[1] for r in rows("pcb/BRINGUP.md") if len(r) == 3}
    # a net inside one sheet carries the name of the sheet
    on_board = {
        ref: N.net(ref, 1).rsplit("/", 1)[-1]
        for ref in N.comps
        if ref.startswith(("TP", "JP"))
    }
    assert {k: v for k, v in lands.items() if k in on_board} == on_board
    assert N.net("JP1", 2) == N.net("JP2", 2) == "GND"


def test_bringup_limits():
    guide = text("pcb/BRINGUP.md")
    low, high = c.supply()["out"]
    assert f"{low:.3f}〜{high:.3f} V" in guide
    assert f"{c.BOOTSEL_LOAD * 1e3:.1f} mA" in guide and c.BOOTSEL_LOAD < 0.05
    # stop at the unit load; the pass limit leaves room above the estimate
    assert "電流が 0.10 A 以上" in guide and c.USB_UNIT_LOAD == 0.10
    assert "0.08 A 以下なら合格" in guide and c.supply()["load"] < 0.08
    assert f"{high / c.R_SERIES * 1e3 + 0.05:.1f} mA 以下" in guide  # rounded up
    # R1 and R2, 5.1 kohm 1%, with the clamp in parallel
    assert "5.0〜5.2 kΩ" in guide and {N.comps[r]["value"] for r in ("R1", "R2")} == {
        "5.1k"
    }
    assert "オシロスコープもデバッガーも使いません" in guide
