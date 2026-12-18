# SPDX-License-Identifier: MIT
"""Read the devicetree and Kconfig that the build wrote to firmware/record."""

import re
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "firmware" / "record"
IMAGES = (
    "nano_left",
    "nano_right",
    "settings_reset",
    "nano_left-logging",
    "nano_right-logging",
)


@cache
def config(image):
    values = {}
    for line in (RECORD / f"{image}.config").read_text().splitlines():
        if m := re.fullmatch(r"(CONFIG_\w+)=(.*)", line):
            values[m.group(1)] = m.group(2).strip('"')
        elif m := re.fullmatch(r"# (CONFIG_\w+) is not set", line):
            values[m.group(1)] = "n"
    return values


@cache
def dts(image):
    return (RECORD / f"{image}.dts").read_text()


@cache
def linked(image):
    """record/<image>.linked (tools/components.py): symbols and source files the link map keeps."""
    symbols, sources = {}, {}
    for line in (RECORD / f"{image}.linked").read_text().splitlines():
        if line.startswith("#"):
            continue
        kind, name, value = (f.strip() for f in line.split("|"))
        if kind == "symbol":
            symbols[name] = None if value == "absent" else int(value, 16)
        else:
            sources[(kind, name)] = int(value)
    return symbols, sources


def node(image, header):
    """Body of the first node whose opening line matches the regex header."""
    text = dts(image)
    m = re.search(rf"^\s*{header}\s*\{{\n", text, re.MULTILINE)
    assert m, header
    depth = 1
    for i in range(m.end(), len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[m.end() : i]
    raise AssertionError(f"unbalanced node {header}")


def prop(body, name):
    """Value of a property at the top level of a node body."""
    flat = re.sub(
        r"\n\t*[\w@,-]+(: [\w@,-]+)? \{.*?\n\t*\};", "", body, flags=re.DOTALL
    )
    m = re.search(rf"^\s*{re.escape(name)}( = (.*?))?;$", flat, re.MULTILINE)
    assert m, name
    return m.group(2) if m.group(1) else True


def cells(value):
    """'< &gpio0 0x6 0x20 >, < ... >' -> [['&gpio0', 6, 32], ...]"""
    out = []
    for group in re.findall(r"<([^>]*)>", value):
        out.append([t if t.startswith("&") else int(t, 0) for t in group.split()])
    return out
