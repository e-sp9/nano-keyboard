# SPDX-License-Identifier: MIT
"""The bootloader stops writing flash at the power-fail warning (errata 242),
and no settings page left half done makes it copy an unverified image.

firmware/record/bootloader-pof.txt is what bootloader/sim/pof_sim.py printed
during the bootloader build: the bootloader's own code, compiled for the build
host, starting from simulated flash and copying UF2 files into it, for the
pinned upstream source and for the source after each patch in bootloader/patches.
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
LABELS = ["upstream"] + [p.name.split("-")[0] for p in PATCHES]
LAST = LABELS[-1]  # every patch applied: what the build ships
BEFORE = LABELS[-2]  # without the last patch (head 6cf2c3c)
COPIES = ("nano_left.uf2", ci.BOOTLOADER_UF2)
COLUMNS = (
    "runs",
    "erase",
    "write",
    "settings",
    "copy_bl",
    "hazard",
    "half_steps",
    "half_stops",
    "partial_copy_bl",
    "recovered",
    "unverified",
)
RANDOM_PAGES = 20000


def rows(tag, width):
    for line in TEXT.splitlines():
        fields = [f.strip() for f in line.split("|")]
        if len(fields) == width and (tag is None or fields[0] == tag):
            yield fields


def kv(line):
    return dict(f.split("=", 1) for f in line.split() if "=" in f)


def summary():
    return {
        (f[0], f[1]): dict(zip(COLUMNS, map(int, f[2:])))
        for f in rows(None, 13)
        if f[0] in LABELS
    }


def pages():
    return {
        (f[0], f[1], f[2]): (int(f[3]), int(f[4]))
        for f in rows(None, 5)
        if f[0] in LABELS
    }


def review():
    out = {}
    for f in rows("review", 3):
        out.setdefault(f[1], []).append(f[2])
    return out


def serial():
    out = {}
    for f in rows("serial", 4):
        out.setdefault((f[1], f[2]), []).append(f[3])
    return out


def sweeps():
    """(label, scenario) -> (the run itself, [one line per settings call])"""
    out = {}
    for f in rows("sweep", 4):
        _, calls = out.setdefault((f[1], f[2]), [None, []])
        if re.match(r"sweep \d+ (erase|write) ", f[3]):
            calls.append(f[3])
        else:
            out[f[1], f[2]][0] = f[3]
    return out


def test_readme_copy_table_is_the_record():
    """The README's table of the UF2 copies quotes record/bootloader-pof.txt."""
    readme = (FW / "README.md").read_text()
    names = {"nano_left.uf2": "`nano_left.uf2`（`nano_right.uf2` の上に）"}
    names[ci.BOOTLOADER_UF2] = "ブートローダーの更新用 UF2"
    shown = ("runs", "erase", "write", "settings", "copy_bl", "hazard", "half_steps")
    for (label, copy), counts in summary().items():
        source = "上流" if label == "upstream" else label
        cells = [f"{counts[c]:,}" for c in (*shown, "recovered", "unverified")]
        row = f"| {names[copy]} | {source} | " + " | ".join(cells) + " |"
        assert row in readme, row


def test_record_is_from_these_images_and_sources():
    hashes = dict(re.findall(r"^#   ([0-9a-f]{64})  (\S+)$", TEXT, re.MULTILINE))
    inputs = {name: digest for digest, name in hashes.items()}
    for name in (
        ci.BOOTLOADER_HEX,
        ci.BOOTLOADER_UF2,
        "nano_right.uf2",
        "nano_left.uf2",
    ):
        assert inputs[name] == hashlib.sha256((DIST / name).read_bytes()).hexdigest(), (
            name
        )
    sources = [
        p
        for p in (FW / "bootloader" / "sim").iterdir()
        if p.suffix in (".c", ".h", ".sh", ".py")
    ]
    assert PATCHES and sources
    for path in PATCHES + sources:
        rel = str(path.relative_to(FW))
        assert inputs[rel] == hashlib.sha256(path.read_bytes()).hexdigest(), rel


def test_build_simulates_the_pinned_source_and_each_patch():
    checkout = INNER.index("git checkout -q -- .")
    upstream = INNER.index('build-sim.sh" "$SRC" "$SIM/pof_sim-upstream"')
    apply = INNER.index("git apply")
    each = INNER.index('build-sim.sh" "$SRC" "$SIM/pof_sim-$n"')
    make = INNER.index("make BOARD=nano")
    assert checkout < upstream < apply < each < make < INNER.index("pof_sim.py")
    assert 'for patch in "$MODULE"/bootloader/patches/*.patch' in INNER
    assert {label for label, _ in summary()} == set(LABELS)
    patch = "".join(p.read_text() for p in PATCHES)
    # every place the bootloader erases or writes flash, or asks the MBR to
    for where in (
        "src/flash_nrf5x.c",
        "src/usb/msc_uf2.c",
        "bootloader_dfu/bootloader.c",
        "bootloader_dfu/dfu_single_bank.c",
    ):
        assert f"+++ b/{where}" in patch or f"/{where}" in patch, where
    for guarded in (
        "flash_nrf5x_mbr_begin()",
        "bootloader_app_invalidate()",
        "flash_nrf5x_page_erase(",
        "flash_nrf5x_words_write(",
        "EVENTS_POFWARN",
        "settings_load(",
        "swap_ok(",
    ):
        assert guarded in patch, guarded


@pytest.mark.parametrize("copy", COPIES)
def test_patched_bootloader_does_nothing_to_flash_after_the_warning(copy):
    r = summary()[LAST, copy]
    assert r["runs"] > 150  # one run per step of the copy
    # no erase, write, settings change or COPY_BL starts once EVENTS_POFWARN is set
    assert r["erase"] == r["write"] == r["settings"] == r["copy_bl"] == 0
    # and none runs while POF is on below the threshold (errata 242)
    assert r["hazard"] == 0
    # wherever the power is lost, the next start does not run a half-written
    # application, and COPY_BL never copies a partial image
    assert r["half_steps"] == r["half_stops"] == r["partial_copy_bl"] == 0
    # starting again and copying files, without SWD, completes the update, and
    # no copy on the way takes an image that was not verified
    assert r["recovered"] == r["runs"]
    assert r["unverified"] == 0


def test_simulation_finds_the_fault_in_the_upstream_source():
    app, update = (
        summary()["upstream", "nano_left.uf2"],
        summary()["upstream", ci.BOOTLOADER_UF2],
    )
    assert (
        app["erase"] > 0
        and app["write"] > 0
        and app["settings"] > 0
        and app["hazard"] > 0
    )
    assert (
        app["half_steps"] > 0
    )  # the old settings still mark the changed application valid
    assert update["copy_bl"] > 0
    # the review's case: a warning before the copy, then erase 26000 and write 26000 (1024 words)
    erased, written = pages()["upstream", "nano_left.uf2", "0x26000"]
    assert erased > 0 and written > 0


@pytest.mark.parametrize("copy", COPIES)
def test_every_page_is_counted(copy):
    """Each page the copy changes has a row, and for the patched source it is 0 and 0."""
    blocks = ci.read_uf2(DIST / copy)
    if copy == ci.BOOTLOADER_UF2:
        shift = (
            ci.MBR_PARAMS - ci.APP_DATA
        )  # staged below the application data (ghostfat.c)
        expected = {
            (a - shift) & ~0xFFF for a, *_ in blocks if ci.BL_START <= a < ci.MBR_PARAMS
        }
        extra = {"COPY_BL", "settings 0xFF000"}
    else:
        expected = {a & ~0xFFF for a, *_ in blocks}
        extra = {"settings 0xFF000"}
    names = {f"0x{a:05X}" for a in expected} | extra
    patched = {
        page: counts
        for (src, c, page), counts in pages().items()
        if src == LAST and c == copy
    }
    assert names <= set(patched)
    assert all(counts == (0, 0) for counts in patched.values())


def test_review_case_waits_instead_of_copying():
    """bank_0 0x01 -> 0xA5 and bl_image_size 0 -> 4, as an erase cut short can leave them."""
    cases = review()
    assert set(cases) == set(LABELS)
    for label in LABELS[:-1]:
        # without the last patch, start-up asks the MBR to copy one word from the
        # start of ZMK over the bootloader, which erases its first page
        assert "copy_bl 0x26000 1 verified=0" in cases[label], label
        assert kv(cases[label][-1])["first"] == "bricked", label
    lines = cases[LAST]
    assert not any("verified=0" in line or line.startswith("copy_sd") for line in lines)
    result = kv(lines[-1])
    assert result["first"] == "nanoboot"  # no copy at start-up
    assert result["unverified_copy_bl"] == "0" and result["copy_sd"] == "0"
    # the bootloader update, then ZMK, puts everything back without SWD
    assert (
        result["goal"] == "1"
        and result["bootloader"] == "new"
        and result["app"] == "zmk"
    )


def test_serial_transfer_swaps_only_the_image_it_checked():
    cases = serial()
    for label in LABELS:
        intact = cases[label, "intact"]
        assert any(
            re.fullmatch(r"copy_bl 0x26000 \d+ verified=1", line) for line in intact
        ), label
        assert (
            kv(intact[-1])["goal"] == "1"
            and kv(intact[-1])["unverified_copy_bl"] == "0"
        ), label
    # one bit of the received image changed after the transfer
    for label in LABELS[:-1]:
        assert kv(cases[label, "changed"][-1])["first"] == "bricked", label
    changed = cases[LAST, "changed"]
    assert not any(line.startswith("copy_bl 0x26000") for line in changed)
    result = kv(changed[-1])
    assert (
        result["first"] == "nanoboot"
        and result["unverified_copy_bl"] == "0"
        and result["goal"] == "1"
    )


CALLS = {"ZMK": 4, "update": 2, "serial": 6}  # erases and writes of the settings page


@pytest.mark.parametrize("scenario", CALLS)
def test_no_half_done_settings_page_leads_to_an_unverified_copy(scenario):
    first, calls = sweeps()[LAST, scenario]
    assert kv(first)["settings_calls"] == str(CALLS[scenario]) == str(len(calls))
    assert kv(first)["unverified_copy_bl"] == "0"
    for line in calls:
        r = {k: int(v) for k, v in kv(line).items()}
        # every combination of the changed bits of bank_0, then the random pages
        assert (
            r["exhaustive"] >= 256 and r["pages"] == r["exhaustive"] + RANDOM_PAGES
        ), line
        assert r["unverified_copy_bl"] == r["copy_sd"] == 0, line
        assert (
            r["fault"]
            == r["hang"]
            == r["bricked"]
            == r["reset-loop"]
            == r["half_app"]
            == 0
        ), line
        assert r["app"] + r["nanoboot"] == r["pages"], line
        assert r["recovered"] == r["pages"], line
    # the calls that rewrite a record marking ZMK valid can leave bank_0 0xA5:
    # all 2^15 values of bank_0, twice (with bl_image_size 4 as in the review)
    if scenario != "serial":
        assert any(
            kv(line)["exhaustive"] == "65536" and int(kv(line)["swap_values"]) > 0
            for line in calls
        )


def test_sweep_finds_the_copies_without_the_last_patch():
    """The same sweep on the source without the last patch counts the copies the
    review found, so the sweep can see them."""
    for scenario in ("ZMK", "update"):
        _, calls = sweeps()[BEFORE, scenario]
        assert sum(int(kv(line)["unverified_copy_bl"]) for line in calls) > 0, scenario
        assert sum(int(kv(line)["bricked"]) for line in calls) > 0, scenario
