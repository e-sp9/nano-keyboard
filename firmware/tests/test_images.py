# SPDX-License-Identifier: MIT
"""The committed images: hashes, UF2 rules of the boot ROM, macro slots."""

import hashlib
import re
import struct

import check_images as ci
import gen_keymap as g
import pytest
from keynames import compiled
from record import IMAGES, ROOT, dts
from zmk_model import Keymap

FW = ROOT / "firmware"
DIST = FW / "dist"
README = (FW / "README.md").read_text()


def sums(path):
    return {
        name: digest
        for digest, name in (line.split() for line in path.read_text().splitlines())
    }


def test_hashes_match_the_files_and_the_readme():
    recorded = sums(DIST / "SHA256SUMS")
    files = {p.name for p in DIST.iterdir() if p.suffix == ".uf2"}
    assert set(recorded) == files == set(ci.APP_UF2) == {f"{i}.uf2" for i in IMAGES}
    for name, digest in recorded.items():
        assert hashlib.sha256((DIST / name).read_bytes()).hexdigest() == digest, name
        assert digest in README, name
    built = ROOT / ".scratch" / "out" / "firmware" / "SHA256SUMS"
    if built.exists():  # a local build must reproduce the record
        assert sums(built) == recorded


def test_readme_states_the_macro_slots_of_the_images():
    """The corner keys the README states under the hashes are those of the
    images (record/*.dts, built with the images of SHA256SUMS) and of the
    MACROS table. As shipped, both are &none; an owner who changes MACROS
    rebuilds, records and updates this line with the hashes (マクロ枠)."""
    m = re.search(r"マクロ枠を MACRO1 `([^`]+)`、MACRO2 `([^`]+)` とした表から", README)
    stated = {"MACRO1": m[1], "MACRO2": m[2]}
    assert stated == {token: g.MACROS[token]["binding"] for token in stated}
    for image in IMAGES:
        base = Keymap(dts(image)).layers[0]
        for token, pos in (("MACRO1", 36), ("MACRO2", 47)):
            assert (base[pos].behavior, base[pos].params) == compiled(stated[token])
    flashing = (FW / "FLASHING.md").read_text()
    assert "両端のマクロ枠は、出荷時の `&none` では何も出ない" in flashing


def test_images_check_clean_and_the_readme_quotes_the_table():
    errors, text = ci.report(DIST)
    assert errors == []
    for line in text.splitlines():
        assert line in README, line


def rewrite(tmp_path, change):
    data = bytearray((DIST / "nano.uf2").read_bytes())
    data = change(data) or data
    path = tmp_path / "nano.uf2"
    path.write_bytes(bytes(data))
    errors = []
    ci.check_uf2(path, errors)
    return " / ".join(errors)


def flip(offset):
    def change(data):
        data[offset] ^= 0xFF

    return change


def reset_in_ram(data):
    struct.pack_into("<I", data, 512 + 32 + 4, 0x20000001)


def other_family(data):
    struct.pack_into("<I", data, 28, 0xADA52840)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda data: None, ""),
        (flip(32 + 10), "does not match its CRC"),
        (reset_in_ram, "reset handler"),
        (other_family, "without family"),
        (lambda data: data[:1024] + data[1536:], "not contiguous"),
    ],
)
def test_the_checker_catches_a_damaged_image(tmp_path, change, message):
    found = rewrite(tmp_path, change)
    assert (found == "") if message == "" else (message in found), found


def test_boot_rom_crc():
    # RP2040 Datasheet 2.8.1.3.1; the check value of CRC-32/MPEG-2, which has
    # the same parameters
    assert ci.crc32(b"123456789") == 0x0376E6E7
