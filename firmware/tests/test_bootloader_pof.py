# SPDX-License-Identifier: MIT
"""The bootloader stops writing flash at the power-fail warning (errata 242).

firmware/record/bootloader-pof.txt is what bootloader/sim/pof_sim.py printed
during the bootloader build: the bootloader's own UF2 code, compiled for the
build host, copying a file into simulated flash while the supply falls below
the threshold at each step in turn, for the pinned upstream source and for the
source with bootloader/patches applied.
"""

import hashlib
import re

import check_images as ci
import pytest
from record import ROOT

FW = ROOT / "firmware"
DIST = FW / "dist"
TEXT = (FW / "record" / "bootloader-pof.txt").read_text()
INNER = (FW / "bootloader" / "build-inner.sh").read_text()
PATCHES = sorted((FW / "bootloader" / "patches").glob("*.patch"))
COPIES = ("nano_left.uf2", ci.BOOTLOADER_UF2)
COLUMNS = ("runs", "erase", "write", "settings", "copy_bl", "hazard", "half_steps", "half_stops",
           "partial_copy_bl", "recovered")


def summary():
    rows = {}
    for line in TEXT.splitlines():
        fields = [f.strip() for f in line.split("|")]
        if len(fields) == 12 and fields[0] in ("upstream", "patched"):
            rows[fields[0], fields[1]] = dict(zip(COLUMNS, map(int, fields[2:])))
    return rows


def pages():
    rows = {}
    for line in TEXT.splitlines():
        fields = [f.strip() for f in line.split("|")]
        if len(fields) == 5 and fields[0] in ("upstream", "patched"):
            rows[fields[0], fields[1], fields[2]] = (int(fields[3]), int(fields[4]))
    return rows


def test_record_is_from_these_images_and_sources():
    hashes = dict(re.findall(r"^#   ([0-9a-f]{64})  (\S+)$", TEXT, re.MULTILINE))
    inputs = {name: digest for digest, name in hashes.items()}
    for name in (ci.BOOTLOADER_HEX, ci.BOOTLOADER_UF2, "nano_right.uf2", "nano_left.uf2"):
        assert inputs[name] == hashlib.sha256((DIST / name).read_bytes()).hexdigest(), name
    sources = [p for p in (FW / "bootloader" / "sim").iterdir() if p.suffix in (".c", ".h", ".sh", ".py")]
    assert PATCHES and sources
    for path in PATCHES + sources:
        rel = str(path.relative_to(FW))
        assert inputs[rel] == hashlib.sha256(path.read_bytes()).hexdigest(), rel


def test_build_patches_the_pinned_source_and_simulates_both():
    checkout = INNER.index("git checkout -q -- .")
    upstream = INNER.index('build-sim.sh" "$SRC" "$SIM/pof_sim-upstream"')
    apply = INNER.index("git apply")
    patched = INNER.index('build-sim.sh" "$SRC" "$SIM/pof_sim-patched"')
    make = INNER.index("make BOARD=nano")
    assert checkout < upstream < apply < patched < make < INNER.index("pof_sim.py")
    assert 'for patch in "$MODULE"/bootloader/patches/*.patch' in INNER
    patch = "".join(p.read_text() for p in PATCHES)
    # every place the bootloader erases or writes flash, or asks the MBR to
    for where in ("src/flash_nrf5x.c", "src/usb/msc_uf2.c", "bootloader_dfu/bootloader.c",
                  "bootloader_dfu/dfu_single_bank.c"):
        assert f"+++ b/{where}" in patch or f"/{where}" in patch, where
    for guarded in ("flash_nrf5x_mbr_begin()", "bootloader_app_invalidate()", "flash_nrf5x_page_erase(",
                    "flash_nrf5x_words_write(", "EVENTS_POFWARN"):
        assert guarded in patch, guarded


@pytest.mark.parametrize("copy", COPIES)
def test_patched_bootloader_does_nothing_to_flash_after_the_warning(copy):
    r = summary()["patched", copy]
    assert r["runs"] > 150  # one run per step of the copy
    # no erase, write, settings change or COPY_BL starts once EVENTS_POFWARN is set
    assert r["erase"] == r["write"] == r["settings"] == r["copy_bl"] == 0
    # and none runs while POF is on below the threshold (errata 242)
    assert r["hazard"] == 0
    # wherever the power is lost, the next start does not run a half-written
    # application, and COPY_BL never copies a partial image
    assert r["half_steps"] == r["half_stops"] == r["partial_copy_bl"] == 0
    # copying the same file again, without SWD, completes the update
    assert r["recovered"] == r["runs"]


def test_simulation_finds_the_fault_in_the_upstream_source():
    app, update = summary()["upstream", "nano_left.uf2"], summary()["upstream", ci.BOOTLOADER_UF2]
    assert app["erase"] > 0 and app["write"] > 0 and app["settings"] > 0 and app["hazard"] > 0
    assert app["half_steps"] > 0  # the old settings still mark the changed application valid
    assert update["copy_bl"] > 0
    # the review's case: a warning before the copy, then erase 26000 and write 26000 (1024 words)
    erased, written = pages()["upstream", "nano_left.uf2", "0x26000"]
    assert erased > 0 and written > 0


@pytest.mark.parametrize("copy", COPIES)
def test_every_page_is_counted(copy):
    """Each page the copy changes has a row, and for the patched source it is 0 and 0."""
    blocks = ci.read_uf2(DIST / copy)
    if copy == ci.BOOTLOADER_UF2:
        shift = ci.MBR_PARAMS - ci.APP_DATA  # staged below the application data (ghostfat.c)
        expected = {(a - shift) & ~0xFFF for a, *_ in blocks if ci.BL_START <= a < ci.MBR_PARAMS}
        extra = {"COPY_BL", "settings 0xFF000"}
    else:
        expected = {a & ~0xFFF for a, *_ in blocks}
        extra = {"settings 0xFF000"}
    names = {f"0x{a:05X}" for a in expected} | extra
    patched = {page: counts for (src, c, page), counts in pages().items() if src == "patched" and c == copy}
    assert names <= set(patched)
    assert all(counts == (0, 0) for counts in patched.values())
