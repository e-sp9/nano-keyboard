# SPDX-License-Identifier: MIT
"""The flashing procedure agrees with the bring-up procedure and the files."""

import hashlib
import re
import shutil
import subprocess
import urllib.request

import pytest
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
        assert numbers(operation + check) <= numbers(mine), (
            order,
            numbers(operation + check),
        )
    assert "GND、SWDCLK、SWDIO の順につなぐ" in FIRST[4][0]
    assert "J3 の VDD" in FIRST[4][1] and "RESET" in FIRST[4][1]
    assert "100 kHz" in FIRST[5][0] and "IDCODE" in FIRST[5][0]
    assert "電源を先に切らない" in FIRST[7][1]
    assert "実物の電池は使わない" in FIRST[1][1]


def test_rules_of_step_14_are_stated():
    rules = section(DOC, "## 決まり")
    for phrase in (
        "電源のない基板に SWD をつながない",
        "3.234〜3.366 V",
        "0.2 V 以内",
        "100 kHz",
        "閉じない",
        "信号の線を外してから電源を切る",
    ):
        assert phrase in rules, phrase
    pins = section(DOC, "## 用意するもの")
    assert re.search(r"\| — \| 3 番 VDD \| 線をつながない", pins)
    assert "J3 の 5 番（RESET）には直列抵抗がない" in pins


def test_openocd_starts_at_100_khz_and_defines_every_proc_the_doc_uses():
    target = CFG.index("source [find target/nrf52.cfg]")
    assert CFG.index("adapter speed 100\n") > target  # nrf52.cfg sets 1000 kHz itself
    assert "transport select swd" in CFG and "adapter driver cmsis-dap" in CFG
    defined = set(re.findall(r"^proc (\w+)", CFG, re.MULTILINE))
    used = set(re.findall(r"\bnano_\w+", DOC)) - {
        "nano_left",
        "nano_right",
        "nano_bootloader",
    }
    assert used <= defined, used - defined
    assert "nrf52_recover" in CFG and "nrf52_recover" in DOC
    assert re.search(r"apreg 1 0xc", CFG)  # CTRL-AP APPROTECTSTATUS
    assert "program $image verify" in CFG


def test_files_and_values_in_the_doc_exist():
    for name in set(re.findall(r"firmware/[\w./-]+\.(?:hex|uf2|cfg|py)", DOC)):
        assert (ROOT / name).exists(), name
    for name in set(re.findall(r"`([\w.-]+\.(?:hex|uf2))`", DOC)) - {
        "debugprobe_on_pico.uf2"
    }:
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
    for item in (
        "設定の復元",
        "素早い開閉",
        "1.57〜1.70 V での開き直し",
        "固まったとき",
    ):
        assert item in step17 and item in mine, item
    for line in mine.splitlines():
        if (
            line.startswith("| ")
            and not line.startswith("| 項目")
            and "---" not in line
        ):
            assert (
                len(line.strip("|").split("|")) == 3 and line.split("|")[3].strip()
            ), line


# The simulator loads OpenOCD 0.12.0's Tcl scripts from a temporary directory.
# They are GPL-2.0-or-later and fetched at the tag with SHA-256 verification.
OPENOCD_URL = "https://raw.githubusercontent.com/openocd-org/openocd/v0.12.0/"
OPENOCD = {
    "src/flash/startup.tcl": "444fcca65350ba05adba34454a88f79b1040303601451d5b3c5e51c484b72c7e",
    "src/helper/startup.tcl": "b2420846c44f2f9f0e42e37e70bee5f9c110ad66f19c54dd77162ef16caf4381",
    "src/target/startup.tcl": "49d6edca2868b4680b945f3d5de26c24c803d8cf1c636db74ca4a46cad137834",
    "tcl/mem_helper.tcl": "01794a37e9a8bdc20e2304ee64e9d70549c0872f5f6c40fa032a165bcbba1fd2",
    "tcl/target/nrf52.cfg": "c8b7c25e121061908541529c55ff5e2fccee0ebc2614f7ab2e30400fb15e37dd",
    "tcl/target/swj-dp.tcl": "aad132008735bbafea3d18a304632c638f0fb99bfc19530c9f577eda2b10410a",
}
OPENOCD_CACHE = ROOT / ".scratch" / "dl" / "openocd-0.12.0"


@pytest.fixture(scope="module")
def openocd(tmp_path_factory):
    if not shutil.which("tclsh"):
        pytest.skip("tclsh is not installed")
    scripts = tmp_path_factory.mktemp("openocd-0.12.0")
    for path, digest in OPENOCD.items():
        local = scripts / path
        cached = OPENOCD_CACHE / local.name
        if (
            path in ("src/flash/startup.tcl", "tcl/target/nrf52.cfg")
            and cached.exists()
        ):
            data = cached.read_bytes()
        else:
            try:
                with urllib.request.urlopen(OPENOCD_URL + path, timeout=30) as response:
                    data = response.read()
            except OSError as error:
                pytest.skip(f"cannot fetch OpenOCD 0.12.0 {path}: {error}")
        assert hashlib.sha256(data).hexdigest() == digest, path
        local.parent.mkdir(parents=True, exist_ok=True)
        local.write_bytes(data)
    return scripts


def simulate(openocd, scenario):
    out = subprocess.run(
        [
            "tclsh",
            str(FW / "tests" / "openocd_sim.tcl"),
            str(openocd),
            str(FW / "swd" / "nano.cfg"),
            scenario,
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    events = [line[3:] for line in out if line.startswith("EV ")]
    return events, next(line for line in out if line.startswith("RESULT "))


def test_first_flash_starts_the_chip_only_after_verify_and_readback(openocd):
    events, result = simulate(openocd, "ok")
    assert result == "RESULT ok"
    at = events.index
    dumps = [i for i, e in enumerate(events) if e.startswith("dump_image ")]
    assert (
        at("CTRL-AP ERASEALL")
        < at("reset init sysresetreq")
        < at("flash write_image erase image.hex")
    )
    assert (
        at("flash write_image erase image.hex")
        < at("verify_image image.hex")
        < dumps[0]
    )
    assert len(dumps) == 3 and dumps[-1] < at("reset run sysresetreq")
    # the only reset after the image is written is the last step; nrf52_recover
    # resets through CTRL-AP before the write, while UICR is still erased
    after_write = events[at("flash write_image erase image.hex") :]
    assert [e for e in after_write if e.startswith(("reset", "CTRL-AP"))] == [
        "reset run sysresetreq"
    ]
    assert events[-1] == "reset run sysresetreq"
    assert at("CTRL-AP RESET 1") < at("flash write_image erase image.hex")
    assert at("mww 0x40000400 0xFFFFFFFF") < at(
        "reset run sysresetreq"
    )  # RESETREAS cleared first


@pytest.mark.parametrize(
    "scenario, message",
    [
        ("write-fails", "** Programming Failed **"),
        ("verify-fails", "** Verify Failed **"),
    ],
)
def test_first_flash_never_starts_the_chip_after_a_failure(openocd, scenario, message):
    events, result = simulate(openocd, scenario)
    assert result == f"RESULT error {message}"
    assert not any(e.startswith(("reset run", "dump_image", "mww")) for e in events), (
        events
    )


def test_doc_starts_the_chip_from_swd_before_sw25():
    first = section(DOC, "## 初回の書き込み")
    # the command passes the image and the readback prefix that the proc takes
    proc = re.search(r"^proc nano_first_flash \{(\w+) (\w+)\}", CFG, re.MULTILINE)
    assert proc, "nano_first_flash takes an image and a readback prefix"
    call = re.search(r'-c "nano_first_flash (\S+) (\S+)"', first)
    assert call and call.group(1).endswith(".hex")
    check = re.search(r"check_readback\.py (\S+)", first)
    assert check and check.group(1) == call.group(2)
    assert first.index("mkdir -p .scratch/readback") < first.index("nano_first_flash")
    # row 6: verify, then the reset from SWD, then the comparison of the readback
    row = FIRST[6][0]
    assert row.index("照合") < row.index("`reset run`") < row.index("コマンド 3")
    assert "Started." in FIRST[6][1]
    # after writing: wait for the first boot, then press SW25 once, then read RESETREAS
    after = table(section(DOC, "### 書いたあとの確認"))
    assert "待つ" in after[1][0] and "SW25" not in after[1][0]
    assert after[2][0] == "SW25 を 1 回押す"
    assert "RESETPIN" in after[3][1]
    assert "4.3.3" in first and "PSELRESET が未接続に戻り" in first
    # power cycling with the probe attached is ruled out before any of it
    rules = section(DOC, "## 決まり")
    assert "電源を入れ直すときも、先に OpenOCD を終了し、SWD の線を外す" in rules
    retry = section(DOC, "### 書いたあとの確認")
    assert retry.index("OpenOCD を終了し") < retry.index("模擬電源を入れ直します")


def settings_record(words7):
    """The page the bootloader writes after patch 0002: the seven words of the
    settings, the CRC-32 of a pending swap's image, and the complement of all eight."""
    words = list(words7) + [0]
    return words + [w ^ 0xFFFFFFFF for w in words]


def nano_settings(openocd, words):
    out = subprocess.run(
        [
            "tclsh",
            str(FW / "tests" / "openocd_sim.tcl"),
            str(openocd),
            str(FW / "swd" / "nano.cfg"),
            "settings",
            *(f"0x{w:08X}" for w in words),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [line[5:] for line in out if line.startswith("ECHO SETTINGS")]


def test_nano_settings_tells_a_sealed_record_from_a_half_erased_one(openocd):
    patch = (FW / "bootloader" / "patches").glob("0002-*.patch")
    text = next(patch).read_text()
    assert "uint32_t              check[sizeof(bootloader_settings_t) / 4 + 1];" in text
    zmk_valid = settings_record([0x00000001, 0x000000FF, 0, 0, 0, 0, 0])
    assert (
        nano_settings(openocd, zmk_valid)[-1]
        == "SETTINGS bank_0 0x0001 bank_1 0x00FF sealed"
    )
    # the review's page: an erase cut short turned bank_0 0x01 into 0xA5 and
    # bl_image_size 0 into 4; the complements did not follow
    review = list(zmk_valid)
    review[0] |= 0xA4
    review[4] |= 0x04
    assert (
        nano_settings(openocd, review)[-1]
        == "SETTINGS bank_0 0x00A5 bank_1 0x00FF not sealed"
    )
    assert nano_settings(openocd, [0xFFFFFFFF] * 16)[-1].endswith(
        "not sealed"
    )  # erased page
    doc = section(DOC, "### ブートローダーとリセット")
    assert "nano_settings" in doc and "`bank_0 0x0001`" in doc and "`sealed`" in doc
