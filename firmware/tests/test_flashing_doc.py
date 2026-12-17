# SPDX-License-Identifier: MIT
"""The flashing procedure agrees with the bring-up procedure and the files."""

import re

import uicr
from record import ROOT, config

FW = ROOT / "firmware"
DOC = (FW / "FLASHING.md").read_text()
BRINGUP = (ROOT / "pcb" / "BRINGUP.md").read_text()
CFG = (FW / "swd" / "nano.cfg").read_text()


def section(text, heading):
    start = text.index(heading)
    nxt = re.search(r"^#{2,3} ", text[start + len(heading) :], re.MULTILINE)
    return text[start : start + len(heading) + (nxt.start() if nxt else len(text))]


def table(text):
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0].isdigit():
            rows[int(cells[0])] = cells[1:]
    return rows


STEP14 = table(section(BRINGUP, "### 14. SWD をつなぐ"))
FIRST = table(section(DOC, "## 初回の書き込み"))


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?(?:〜\d+(?:\.\d+)?)? ?(?:V|kHz)", text))


def test_first_flash_follows_bringup_step_14_row_by_row():
    assert sorted(STEP14) == sorted(FIRST) == list(range(1, 8))
    for order, (operation, check) in STEP14.items():
        mine = " ".join(FIRST[order])
        # every voltage and frequency of the bring-up row appears in the same row
        assert numbers(operation + check) <= numbers(mine), (order, numbers(operation + check))
    assert "GND、SWDCLK、SWDIO の順につなぐ" in FIRST[4][0]
    assert "J3 の VDD" in FIRST[4][1] and "RESET" in FIRST[4][1]
    assert "100 kHz" in FIRST[5][0] and "IDCODE" in FIRST[5][0]
    assert "電源を先に切らない" in FIRST[7][1]
    assert "実物の電池は使わない" in FIRST[1][1]


def test_rules_of_step_14_are_stated():
    rules = section(DOC, "## 決まり")
    for phrase in ("電源のない基板に SWD をつながない", "3.234〜3.366 V", "0.2 V 以内",
                   "100 kHz", "閉じない", "信号の線を外してから電源を切る"):
        assert phrase in rules, phrase
    pins = section(DOC, "## 用意するもの")
    assert re.search(r"\| — \| 3 番 VDD \| 線をつながない", pins)
    assert "J3 の 5 番（RESET）には直列抵抗がない" in pins


def test_openocd_starts_at_100_khz_and_defines_every_proc_the_doc_uses():
    target = CFG.index("source [find target/nrf52.cfg]")
    assert CFG.index("adapter speed 100\n") > target  # nrf52.cfg sets 1000 kHz itself
    assert "transport select swd" in CFG and "adapter driver cmsis-dap" in CFG
    defined = set(re.findall(r"^proc (\w+)", CFG, re.MULTILINE))
    used = set(re.findall(r"\bnano_\w+", DOC)) - {"nano_left", "nano_right", "nano_bootloader"}
    assert used <= defined, used - defined
    assert "nrf52_recover" in CFG and "nrf52_recover" in DOC
    assert re.search(r"apreg 1 0xc", CFG)  # CTRL-AP APPROTECTSTATUS
    assert "program $image verify" in CFG


def test_files_and_values_in_the_doc_exist():
    for name in set(re.findall(r"firmware/[\w./-]+\.(?:hex|uf2|cfg|py)", DOC)):
        assert (ROOT / name).exists(), name
    for name in set(re.findall(r"`([\w.-]+\.(?:hex|uf2))`", DOC)) - {"debugprobe_on_pico.uf2"}:
        assert (FW / "dist" / name).exists(), name
    for name in ("NRFFW[0]", "PSELRESET[0]", "NFCPINS"):
        assert f"0x{uicr.REGISTERS[name][1]:08X}" in DOC, name
    assert "0x0000005A" in DOC and "0x10000134" in DOC


def test_power_fail_window_matches_the_threshold():
    mv = int(config("nano_left")["CONFIG_NANO_POF_THRESHOLD_MV"])
    low, high = mv * 0.95 / 1000, mv * 1.05 / 1000
    assert f"{low:.2f}〜{high:.2f} V" in section(DOC, "### 電源低下の検出")


def test_step_17_items_have_firmware_pass_criteria():
    step17 = section(BRINGUP, "### 17. ファームウェアを書き込んでから測ること")
    mine = section(DOC, "### 閉じたとき")
    for item in ("設定の復元", "素早い開閉", "1.57〜1.70 V での開き直し", "固まったとき"):
        assert item in step17 and item in mine, item
    for line in mine.splitlines():
        if line.startswith("| ") and not line.startswith("| 項目") and "---" not in line:
            assert len(line.strip("|").split("|")) == 3 and line.split("|")[3].strip(), line
