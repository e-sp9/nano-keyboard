# SPDX-License-Identifier: MIT
"""Check the built images against the board and against each other.

* UICR words in the first SWD image, with the schematic and pin map that
  decide each value.
* The flash map of MBR, SoftDevice, ZMK, its settings and the bootloader,
  and that no two regions overlap.
* Every UF2: family ID, start address and that each block lands where the
  bootloader accepts it.

    python firmware/tools/check_images.py [image folder]

The folder defaults to firmware/dist with the generated devicetree in
firmware/record; a build folder (.scratch/out) has its own record/.
Exits non-zero on a failed check.
"""

import itertools
import re
import struct
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "firmware" / "dist"
RECORD = ROOT / "firmware" / "record"
PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
sys.path.insert(0, str(ROOT / "firmware" / "bootloader"))
import uicr

BOOTLOADER_HEX = "nano_bootloader-0.9.2_s140_6.1.1.hex"
BOOTLOADER_UF2 = "update-nano_bootloader-0.9.2_nosd.uf2"
APP_UF2 = (
    "nano_left.uf2",
    "nano_right.uf2",
    "settings_reset.uf2",
    "nano_left-logging.uf2",
    "nano_right-logging.uf2",
)

# Adafruit_nRF52_Bootloader 0.9.2 (eefbe6b), nRF52840:
#   linker/nrf52840.ld        FLASH 0xF4000 + 38 KB, BOOTLOADER_CONFIG 2 KB,
#                             MBR_PARAMS_PAGE 0xFE000, BOOTLOADER_SETTINGS 0xFF000
#   Makefile                  DFU_APP_DATA_RESERVED = 10 * 4096
#   src/usb/uf2/uf2cfg.h      UF2 app blocks: MBR_SIZE <= addr < start - reserved
#   src/usb/uf2/uf2cfg.h      families 0xADA52840 (app), 0xD663823C (bootloader)
BL_START = 0xF4000
BL_CONFIG = 0xFE000 - 0x800
MBR_PARAMS = 0xFE000
BL_SETTINGS = 0xFF000
FLASH_END = 0x100000
APP_DATA = BL_START - 10 * 4096
MBR_SIZE = 0x1000
SD_END = 0x26000  # S140 6.1.1: MBR + SoftDevice occupy 0x0-0x26000
FAMILY_APP = 0xADA52840
FAMILY_BOOTLOADER = 0xD663823C
# main.c: APP_ASKS_FOR_SINGLE_TAP_RESET() reads this word of the application.
SINGLE_TAP_MAGIC = (SD_END + 0x200, 0x87EEB07C)
UICR_START, UICR_END = 0x10001000, 0x10001310
RAM = (0x20000000, 0x20040000)


@dataclass(frozen=True)
class Region:
    name: str
    start: int
    end: int

    def holds(self, a, b):
        return self.start <= a and b <= self.end


def partitions(dts):
    text = (RECORD / dts).read_text()
    found = {}
    for label, reg in re.findall(
        r"(\w+_partition): partition@[0-9a-f]+ \{[^}]*?reg = < (0x[0-9a-f]+ 0x[0-9a-f]+) >",
        text,
    ):
        start, size = (int(v, 16) for v in reg.split())
        found[label] = (start, start + size)
    return found


def flash_map(dts="nano_left.dts"):
    p = partitions(dts)
    return [
        Region("MBR", 0, MBR_SIZE),
        Region("SoftDevice S140 6.1.1", MBR_SIZE, SD_END),
        Region("ZMK（code_partition）", *p["code_partition"]),
        Region(
            "空き（予約域の先頭）", p["code_partition"][1], p["storage_partition"][0]
        ),
        Region("ZMK の設定（storage_partition）", *p["storage_partition"]),
        Region("ブートローダー", BL_START, BL_CONFIG),
        Region("ブートローダーの設定値（CF2）", BL_CONFIG, MBR_PARAMS),
        Region("MBR のパラメーター", MBR_PARAMS, BL_SETTINGS),
        Region("ブートローダーの状態", BL_SETTINGS, FLASH_END),
    ]


def check_flash_map(errors, dts="nano_left.dts"):
    regions = flash_map(dts)
    p = partitions(dts)
    for a, b in itertools.pairwise(regions):
        if a.end != b.start or a.start >= a.end:
            errors.append(f"{a.name} and {b.name} overlap or leave a hole")
    if regions[0].start != 0 or regions[-1].end != FLASH_END:
        errors.append("the map does not cover 0x0-0x100000")
    if p["sd_partition"] != (0, SD_END) or p["code_partition"][0] != SD_END:
        errors.append(f"{dts}: the application does not start at 0x{SD_END:X}")
    if p["code_partition"][1] > APP_DATA:
        errors.append(f"{dts}: code partition passes the UF2 limit 0x{APP_DATA:X}")
    if not (
        APP_DATA <= p["storage_partition"][0] and p["storage_partition"][1] <= BL_START
    ):
        errors.append(
            f"{dts}: settings are outside the bootloader's reserved data area"
        )
    if p["boot_partition"] != (BL_START, FLASH_END):
        errors.append(f"{dts}: boot_partition does not match the bootloader")
    return regions


def read_uf2(path):
    data = path.read_bytes()
    if len(data) % 512:
        raise ValueError(f"{path.name}: size is not a multiple of 512")
    blocks = []
    for off in range(0, len(data), 512):
        m0, m1, flags, addr, size, no, total, family = struct.unpack_from(
            "<8I", data, off
        )
        (m_end,) = struct.unpack_from("<I", data, off + 508)
        if (m0, m1, m_end) != (0x0A324655, 0x9E5D5157, 0x0AB16F30):
            raise ValueError(f"{path.name}: bad magic in block {off // 512}")
        if not flags & 0x2000:
            raise ValueError(f"{path.name}: block {no} has no family ID")
        blocks.append((addr, size, no, total, family, data[off + 32 : off + 32 + size]))
    return blocks


def check_app_uf2(path, errors, dts="nano_left.dts"):
    blocks = read_uf2(path)
    code = partitions(dts)["code_partition"]
    families = {b[4] for b in blocks}
    start = min(b[0] for b in blocks)
    end = max(b[0] + b[1] for b in blocks)
    if families != {FAMILY_APP}:
        errors.append(f"{path.name}: family {sorted(map(hex, families))}")
    if start != code[0]:
        errors.append(f"{path.name}: starts at 0x{start:X}, not 0x{code[0]:X}")
    if end > min(code[1], APP_DATA):
        errors.append(f"{path.name}: ends at 0x{end:X}, past 0x{APP_DATA:X}")
    if [b[2] for b in blocks] != list(range(len(blocks))) or {b[3] for b in blocks} != {
        len(blocks)
    }:
        errors.append(f"{path.name}: block numbers are not 0..{len(blocks) - 1}")
    first = next(b for b in blocks if b[0] == start)[5]
    sp, reset = struct.unpack_from("<2I", first, 0)
    if not (RAM[0] < sp <= RAM[1] and start < (reset & ~1) < end):
        errors.append(f"{path.name}: vector table SP 0x{sp:X} reset 0x{reset:X}")
    addr, magic = SINGLE_TAP_MAGIC
    for b in blocks:
        if b[0] <= addr < b[0] + b[1]:
            (word,) = struct.unpack_from("<I", b[5], addr - b[0])
            if word == magic:
                errors.append(
                    f"{path.name}: word at 0x{addr:X} asks the bootloader for single-tap DFU"
                )
    return {
        "name": path.name,
        "family": FAMILY_APP,
        "start": start,
        "end": end,
        "blocks": len(blocks),
    }


def check_bootloader_uf2(path, errors):
    blocks = read_uf2(path)
    families = {b[4] for b in blocks}
    allowed = (
        Region("MBR", 0, MBR_SIZE),
        Region("bootloader", BL_START, MBR_PARAMS),
        Region("UICR", UICR_START, UICR_END),
    )
    if families != {FAMILY_BOOTLOADER}:
        errors.append(f"{path.name}: family {sorted(map(hex, families))}")
    for addr, size, *_ in blocks:
        if not any(r.holds(addr, addr + size) for r in allowed):
            errors.append(
                f"{path.name}: block at 0x{addr:X} is outside MBR, bootloader and UICR"
            )
    return {
        "name": path.name,
        "family": FAMILY_BOOTLOADER,
        "start": min(b[0] for b in blocks),
        "end": max(b[0] + b[1] for b in blocks),
        "blocks": len(blocks),
    }


def uicr_words(path):
    from intelhex import IntelHex

    image = IntelHex(str(path))
    present = set(image.addresses())
    words = {}
    for name, (address, _) in uicr.REGISTERS.items():
        have = [address + i in present for i in range(4)]
        if any(have) and not all(have):
            raise ValueError(f"{name}: partly written")
        words[name] = (
            int.from_bytes(bytes(image[address + i] for i in range(4)), "little")
            if all(have)
            else None
        )
    return image, words


def check_bootloader_hex(path, errors, regions):
    image, words = uicr_words(path)
    for name, (_, expected) in uicr.REGISTERS.items():
        if words[name] != expected:
            errors.append(f"UICR {name}: image has {words[name]}, expected {expected}")
    reset = PINMAP["fixed"]["RESET"]
    port, pin = (int(v) for v in reset[1:].split("."))
    for name in ("PSELRESET[0]", "PSELRESET[1]"):
        word = words[name] or 0xFFFFFFFF
        if (word >> 31, (word >> 5) & 1, word & 0x1F) != (0, port, pin):
            errors.append(
                f"UICR {name} 0x{word:08X} does not connect nRESET to {reset}"
            )
    if (words["NFCPINS"] or 0xFFFFFFFF) & 1:
        errors.append("UICR NFCPINS keeps the NFC function on P0.09 and P0.10")
    flash = [
        r
        for r in regions
        if r.name
        in (
            "MBR",
            "SoftDevice S140 6.1.1",
            "ブートローダー",
            "ブートローダーの設定値（CF2）",
        )
    ]
    for start, end in image.segments():
        if UICR_START <= start and end <= UICR_END:
            continue
        if not any(r.holds(start, end) for r in flash):
            errors.append(
                f"{path.name}: segment 0x{start:X}-0x{end:X} outside MBR, SD and bootloader"
            )
    return words, image.segments()


def check_all(folder=DIST):
    global RECORD
    folder = Path(folder)
    # A build folder (.scratch/out) carries its own record/ next to the images.
    RECORD = folder / "record" if (folder / "record").is_dir() else RECORD
    errors = []
    regions = check_flash_map(errors, "nano_left.dts")
    check_flash_map(errors, "nano_right.dts")
    words, segments = check_bootloader_hex(folder / BOOTLOADER_HEX, errors, regions)
    uf2 = [check_bootloader_uf2(folder / BOOTLOADER_UF2, errors)]
    for name in APP_UF2:
        dts = "nano_right.dts" if "right" in name else "nano_left.dts"
        uf2.append(check_app_uf2(folder / name, errors, dts))
    return errors, regions, words, segments, uf2


def report(folder=DIST):
    errors, regions, words, segments, uf2 = check_all(folder)
    lines = [
        "| 領域 | 開始 | 終わり（含まない） | 大きさ |",
        "| --- | --- | --- | ---: |",
    ]
    for r in regions:
        lines.append(
            f"| {r.name} | 0x{r.start:05X} | 0x{r.end:05X} | {(r.end - r.start) // 1024} KB |"
        )
    lines += [
        "",
        "| 書き込みイメージ | family ID | 開始 | 終わり | ブロック |",
        "| --- | --- | --- | --- | ---: |",
    ]
    for u in uf2:
        lines.append(
            f"| {u['name']} | 0x{u['family']:08X} | 0x{u['start']:05X} | 0x{u['end']:05X} | {u['blocks']} |"
        )
    lines += ["", "| UICR | アドレス | hex の値 |", "| --- | --- | --- |"]
    for name, (address, _) in uicr.REGISTERS.items():
        value = (
            "書かない（0xFFFFFFFF のまま）"
            if words[name] is None
            else f"0x{words[name]:08X}"
        )
        lines.append(f"| {name} | 0x{address:08X} | {value} |")
    lines += ["", "hex の区間: " + ", ".join(f"0x{a:X}-0x{b:X}" for a, b in segments)]
    lines += ["", "検査: " + ("すべて合格" if not errors else "不合格")]
    lines += [f"- {e}" for e in errors]
    return errors, "\n".join(lines)


if __name__ == "__main__":
    errors, text = report(sys.argv[1] if len(sys.argv) > 1 else DIST)
    print(text)
    sys.exit(1 if errors else 0)
