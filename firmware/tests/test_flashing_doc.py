# SPDX-License-Identifier: MIT
"""The flashing procedure agrees with the images, the board and the bring-up."""

import re
import tomllib

from record import IMAGES, ROOT, config

FW = ROOT / "firmware"
DOC = (FW / "FLASHING.md").read_text()
README = (FW / "README.md").read_text()
BRINGUP = (ROOT / "pcb" / "BRINGUP.md").read_text()
DEFCONFIG = (FW / "Kconfig").read_text()


def section(text, heading):
    start = text.index(heading)
    nxt = re.search(r"^#{2,3} ", text[start + len(heading) :], re.MULTILINE)
    return text[start : start + len(heading) + (nxt.start() if nxt else len(text))]


def tables(text):
    """[(header cells, [row cells])] of every table."""
    found, block = [], []
    for line in [*text.splitlines(), ""]:
        if line.startswith("|"):
            block.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif block:
            found.append((block[0], block[2:]))
            block = []
    return found


def test_only_the_shipped_images_are_named():
    named = set(re.findall(r"([\w.-]+\.uf2)", DOC))
    assert named == {f"{image}.uf2" for image in IMAGES}
    for path in re.findall(r"firmware/dist/[\w.-]+", DOC):
        assert (ROOT / path).exists(), path


def test_usb_identities_are_those_of_the_firmware_and_the_boot_rom():
    first = section(DOC, "## 初回の書き込み")
    for image in IMAGES:
        c = config(image)
        assert int(c["CONFIG_USB_DEVICE_VID"], 16) == 0x1D50
        assert int(c["CONFIG_USB_DEVICE_PID"], 16) == 0x615E
        assert int(c["CONFIG_USB_MAX_POWER"]) * 2 == 100
        assert c["CONFIG_USB_DEVICE_PRODUCT"].strip('"') == "nano"
    for text in ("0x1d50", "0x615e", "100 mA"):
        assert text in first
    # RP2040 datasheet, 2.8.4.1 and the boot ROM's device descriptor
    for text in ("RPI-RP2", "INFO_UF2.TXT", "INDEX.HTM", "0x2e8a", "0x0003"):
        assert text in first


def test_no_programmer_is_needed():
    """USB alone: the mask ROM's mode, reached by three ways that the board
    and the keymap have."""
    assert "OpenOCD" not in DOC + BRINGUP and "プローブ" not in DOC + BRINGUP
    parts = tomllib.loads((ROOT / "pcb" / "parts.toml").read_text())
    for part, ref in (("PADS_BOOT", "JP1"), ("PADS_RESET", "JP2")):
        assert parts[part]["assembly"] == "PAD"
        assert ref in DOC and ref in BRINGUP
    keymap = (FW / "boards/e-sp9/nano/nano.keymap").read_text()
    assert keymap.count("&bootloader") == 2 and keymap.count("&sys_reset") == 2


def test_boot_mode_outlasts_the_watchdog():
    """The wait of the test is far longer than the timeout it looks for."""
    timeout = int(config("nano")["CONFIG_NANO_WATCHDOG_TIMEOUT_MS"]) / 1000
    assert f"約 {timeout:.0f} 秒でドライブが消えます" in DOC
    (row,) = [line for line in DOC.splitlines() if "書き込みモードで待つ" in line]
    wait = int(re.search(r"(\d+) 秒置き", row)[1])
    assert wait >= 10 * timeout
    assert f"{timeout:.0f} 秒途切れると再起動" in README
    assert f"default {timeout * 1000:.0f}" in DEFCONFIG


def test_every_check_has_a_pass_criterion():
    checks = 0
    for text in (section_after(DOC, "## 基板が届いた日"), BRINGUP):
        for header, rows in tables(text):
            if "合格" not in header:
                continue
            col = header.index("合格")
            for row in rows:
                assert len(row) == len(header) and row[col], row
                checks += 1
    assert checks > 50


def section_after(text, heading):
    return text[text.index(heading) :]


def test_the_two_procedures_point_at_each_other():
    assert "../pcb/BRINGUP.md" in DOC and "../firmware/FLASHING.md" in BRINGUP
    # power first, then the computer: the steps before the first copy
    steps = [int(n) for n in re.findall(r"^### (\d+)\.", BRINGUP, re.MULTILINE)]
    assert steps == list(range(1, 8))
    order = [
        BRINGUP.index(f"### {n}. {title}")
        for n, title in (
            (1, "電気を入れる前に測る"),
            (2, "充電器で初めて給電する"),
            (3, "電圧を測る"),
            (4, "ファームウェアを書く"),
            (5, "スイッチを付ける前に"),
            (6, "スイッチを付ける"),
        )
    ]
    assert order == sorted(order)
    assert "手順の](../pcb" not in DOC and "1〜3 を済ませて" in DOC
