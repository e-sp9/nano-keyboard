# SPDX-License-Identifier: MIT
"""The committed images: hashes, UICR words, flash map and UF2 placement."""

import hashlib
import itertools
import re
import tomllib

import check_images as ci
import gen_keymap as g
import pytest
import uicr
from keynames import compiled
from netlist import load
from record import ROOT, dts
from zmk_model import Keymap

FW = ROOT / "firmware"
DIST = FW / "dist"
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
BOARD_H = (FW / "bootloader" / "nano" / "board.h").read_text()
INNER = (FW / "bootloader" / "build-inner.sh").read_text()
README = (FW / "README.md").read_text()
N = load()
U = PINMAP["module_ref"]
PADS = {v: int(k) for k, v in PINMAP["pads"].items()}


def sums(path):
    return {
        name: digest
        for digest, name in (line.split() for line in path.read_text().splitlines())
    }


def test_hashes_match_the_files_and_the_readme():
    recorded = sums(DIST / "SHA256SUMS")
    files = {p.name for p in DIST.iterdir() if p.suffix in (".hex", ".uf2")}
    assert set(recorded) == files == {ci.BOOTLOADER_HEX, ci.BOOTLOADER_UF2, *ci.APP_UF2}
    for name, digest in recorded.items():
        assert hashlib.sha256((DIST / name).read_bytes()).hexdigest() == digest, name
        assert digest in README, name
    built = ROOT / ".scratch" / "out" / "SHA256SUMS"
    if built.exists():  # a local build must reproduce the record
        assert sums(built) == recorded


def test_readme_states_the_macro_slots_of_the_images():
    """The corner keys the README states under the hashes are those of the
    left images (record/*.dts, built with the images of SHA256SUMS) and of the
    MACROS table. As shipped, both are &none; an owner who changes MACROS
    rebuilds, records and updates this line with the hashes (マクロ枠)."""
    m = re.search(r"マクロ枠を MACRO1 `([^`]+)`、MACRO2 `([^`]+)` とした表から", README)
    stated = {"MACRO1": m[1], "MACRO2": m[2]}
    assert stated == {token: g.MACROS[token]["binding"] for token in stated}
    for image in ("nano_left", "nano_left-logging", "settings_reset"):
        base = Keymap(dts(image)).layers[0]
        for token, pos in (("MACRO1", 36), ("MACRO2", 47)):
            assert (base[pos].behavior, base[pos].params) == compiled(stated[token])
    flashing = (FW / "FLASHING.md").read_text()
    assert "両端のマクロ枠は、出荷時の `&none` では何も出ない" in flashing


def test_bootloader_source_and_toolchain_are_pinned():
    assert re.search(
        r"^BL_REV=eefbe6bda98b80cb296e2f1bb1c982d58fe4c12d # tag 0\.9\.2$",
        INNER,
        re.MULTILINE,
    )
    assert "eefbe6bda98b80cb296e2f1bb1c982d58fe4c12d" in README
    for digest in re.findall(r"SHA256=([0-9a-f]{64})", INNER):
        assert len(digest) == 64
    assert "sha256sum -c" in INNER and "SOURCE_DATE_EPOCH" in INNER
    assert "12.3.rel1" in INNER


def test_images_check_clean():
    errors, *_ = ci.check_all(DIST)
    assert errors == []


def test_uicr_words_follow_the_schematic():
    _, words = ci.uicr_words(DIST / ci.BOOTLOADER_HEX)
    # nRESET on P0.18: pad 40 is the RESET net, which SW25 pulls to GND
    reset = PINMAP["fixed"]["RESET"]
    assert reset == "P0.18" and words["PSELRESET[0]"] == words["PSELRESET[1]"] == 18
    assert N.net(U, PADS[reset]) == "/mcu/RESET"
    assert {N.net("SW25", 1), N.net("SW25", 2)} == {"/mcu/RESET", "GND"}
    # NFC pins as GPIO; P0.09 and P0.10 are reserved and left unconnected
    assert words["NFCPINS"] == 0xFFFFFFFE
    for name in ("P0.09", "P0.10"):
        assert name in PINMAP["swap"]["reserved"]
        assert (U, str(PADS[name])) not in N.pins or N.net(U, PADS[name]).startswith(
            "unconnected"
        )
    # VDD and VDDH on the same 3.3 V net, DCCH open: normal voltage mode, so
    # REG0 is bypassed and REGOUT0 is not written
    assert words["REGOUT0"] is None
    assert N.net(U, PADS["VDD"]) == N.net(U, PADS["VDDH"]) == "VDD"
    assert (U, str(PADS["DCCH"])) not in N.pins or N.net(U, PADS["DCCH"]).startswith(
        "unconnected"
    )
    # APPROTECT stays erased in the image; the bootloader writes 0x5A on Fxx
    assert words["APPROTECT"] is None
    assert words["NRFFW[0]"] == ci.BL_START and words["NRFFW[1]"] == ci.MBR_PARAMS
    assert set(uicr.ADDED) == {"PSELRESET[0]", "PSELRESET[1]", "NFCPINS"}


def test_bootloader_board_definition_follows_the_pin_map():
    def define(name):
        return re.search(rf"^#define {name}\s+(.+?)$", BOARD_H, re.MULTILINE)[1]

    def pinnum(text):
        port, pin = re.fullmatch(r"_PINNUM\((\d), (\d+)\)", text).groups()
        return f"P{port}.{int(pin):02d}"

    assert pinnum(define("LED_PRIMARY_PIN")) == PINMAP["signals"]["STAT_LED"]["pin"]
    # R12 and D26 go from STAT_LED to GND: the LED is on when the pin is high
    assert N.net("R12", 1) == "/mcu/STAT_LED" and N.net("D26", 1) == "GND"
    assert define("LED_STATE_ON") == "1"
    assert (
        pinnum(define("BUTTON_1"))
        == pinnum(define("BUTTON_2"))
        == PINMAP["fixed"]["RESET"]
    )
    assert define("BUTTON_PULL") == "NRF_GPIO_PIN_PULLUP"
    assert (define("ENABLE_DCDC_0"), define("ENABLE_DCDC_1")) == ("0", "1")
    assert "UICR_REGOUT0_VALUE" not in BOARD_H
    assert (define("USB_DESC_VID"), define("USB_DESC_UF2_PID")) == ("0x1209", "0x0001")
    assert define("UF2_VOLUME_LABEL") == '"NANOBOOT"'
    pins = PINMAP["matrix"]["row_pins"] + PINMAP["matrix"]["col_pins"]
    assert not {pinnum(m) for m in re.findall(r"_PINNUM\(\d, \d+\)", BOARD_H)} & set(
        pins
    )


@pytest.mark.parametrize("name", ci.APP_UF2)
def test_application_uf2(name):
    errors = []
    info = ci.check_app_uf2(
        DIST / name, errors, "nano_right.dts" if "right" in name else "nano_left.dts"
    )
    assert errors == []
    assert info["start"] == 0x26000 and info["end"] <= ci.APP_DATA


def test_flash_map_has_no_overlap():
    errors = []
    regions = ci.check_flash_map(errors)
    assert errors == []
    names = [r.name for r in regions]
    assert names[0] == "MBR" and names[-1] == "ブートローダーの状態"
    assert all(a.end == b.start for a, b in itertools.pairwise(regions))


def test_readback_check_accepts_a_faithful_copy_and_catches_a_flipped_byte(tmp_path):
    import check_readback as cr
    from intelhex import IntelHex

    image = IntelHex(str(DIST / ci.BOOTLOADER_HEX))
    sizes = {"low": 0x26000, "high": 0xC000, "uicr": 0x310}

    def dump(patch):
        for part, base in cr.PARTS.items():
            data = bytearray(image.tobinstr(start=base, size=sizes[part]))
            for address, value in patch.items():
                if base <= address < base + sizes[part]:
                    data[address - base] = value
            (tmp_path / f"rb-{part}.bin").write_bytes(bytes(data))
        return cr.compare(tmp_path / "rb", DIST / ci.BOOTLOADER_HEX)

    count, mismatches, missing, approtect = dump({})
    assert count > 180_000 and mismatches == missing == [] and approtect == 0xFFFFFFFF
    # the bootloader's own write on build code Fxx is not a mismatch
    _, mismatches, _, approtect = dump(
        {0x10001208: 0x5A, 0x10001209: 0, 0x1000120A: 0, 0x1000120B: 0}
    )
    assert mismatches == [] and approtect == 0x5A
    _, mismatches, _, _ = dump({0xF4100: image[0xF4100] ^ 0xFF})
    assert [m[0] for m in mismatches] == [0xF4100]
