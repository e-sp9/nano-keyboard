# SPDX-License-Identifier: MIT
"""The recorded firmware build: pinned sources, container and image hashes."""

import re

from netlist import ROOT

FW = ROOT / "firmware"
BUILD = (FW / "build.sh").read_text()
INNER = (FW / "west-build.sh").read_text()
README = (FW / "README.md").read_text()


def test_sources_and_container_are_pinned():
    commit = re.search(r'ZMK_REV="([0-9a-f]{40})"', INNER).group(1)
    image = re.search(r"zmk-build-arm@sha256:([0-9a-f]{64})", BUILD).group(1)
    assert commit in README and image in README
    lock = dict(line.split() for line in (FW / "west.lock").read_text().splitlines())
    assert len(lock) == 55 and all(
        re.fullmatch(r"[0-9a-f]{40}", v) for v in lock.values()
    )
    assert lock["zephyr"] in README
    assert 'diff -u "$MODULE/west.lock"' in INNER  # the build stops when a module moved


def test_image_hashes_are_recorded():
    recorded = (FW / "dist" / "SHA256SUMS").read_text()
    rows = dict(reversed(line.split()) for line in recorded.splitlines())
    assert {"nano_left.uf2", "nano_right.uf2", "settings_reset.uf2"} <= set(rows)
    assert all(re.fullmatch(r"[0-9a-f]{64}", v) and v in README for v in rows.values())
    assert rows["nano_left.uf2"] != rows["nano_right.uf2"]
    built = ROOT / ".scratch" / "out" / "SHA256SUMS"
    if built.exists():  # a local build must reproduce the record
        assert built.read_text() == recorded
