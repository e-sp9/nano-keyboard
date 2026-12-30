# SPDX-License-Identifier: MIT
"""Check that the RP2040's boot ROM accepts and starts the built UF2 files.

RP2040 Datasheet, 2.8.4.2 (UF2 format), 2.8.1.3.1 (second-stage checksum) and
B.1.2 (RP2040-E14, sparse files):

* every block carries family 0xE48BFF56 and 256 bytes for a 256-byte aligned
  address, from the start of the flash and without a hole;
* the first 252 bytes match the CRC-32 in the next four;
* the vector table behind them holds a stack pointer in RAM and a reset
  handler inside the image;
* the image ends inside the flash chip on the board.

    python firmware/tools/check_images.py [image folder]

The folder defaults to firmware/dist. Exits non-zero on a failed check.
"""

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "firmware" / "dist"
APP_UF2 = ("nano.uf2", "nano-logging.uf2")

FAMILY = 0xE48BFF56
FLASH = 0x10000000
FLASH_SIZE = 2 * 1024 * 1024  # W25Q16JV, 16 Mbit (pcb/parts.toml, U2)
PAGE = 256
RAM = (0x20000000, 0x20042000)


def read_uf2(path):
    """[(address, size, number, total, flags, family, data)] of every block."""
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
        payload = data[off + 32 : off + 32 + size]
        blocks.append((addr, size, no, total, flags, family, payload))
    return blocks


def crc32(data):
    """Polynomial 0x04C11DB7, initial value 0xFFFFFFFF, nothing reflected."""
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte << 24
        for _ in range(8):
            crc = ((crc << 1) ^ (0x04C11DB7 if crc >> 31 else 0)) & 0xFFFFFFFF
    return crc


def check_uf2(path, errors):
    blocks = read_uf2(path)
    if any(b[4] & 0x2000 == 0 or b[5] != FAMILY for b in blocks):
        errors.append(f"{path.name}: a block without family 0x{FAMILY:08X}")
    if any(b[4] & 1 for b in blocks):
        errors.append(f"{path.name}: a block marked as not for the main flash")
    if [b[2] for b in blocks] != list(range(len(blocks))) or {b[3] for b in blocks} != {
        len(blocks)
    }:
        errors.append(f"{path.name}: block numbers are not 0..{len(blocks) - 1}")
    if [b[:2] for b in blocks] != [
        (FLASH + PAGE * i, PAGE) for i in range(len(blocks))
    ]:
        errors.append(f"{path.name}: not contiguous 256-byte pages from 0x{FLASH:X}")
    image = b"".join(b[6] for b in blocks)
    end = FLASH + len(image)
    if len(image) > FLASH_SIZE:
        errors.append(f"{path.name}: ends at 0x{end:X}, past the flash")
    (stored,) = struct.unpack_from("<I", image, 252)
    if crc32(image[:252]) != stored:
        errors.append(f"{path.name}: the second stage does not match its CRC")
    sp, reset = struct.unpack_from("<2I", image, PAGE)
    if not RAM[0] < sp <= RAM[1]:
        errors.append(f"{path.name}: stack pointer 0x{sp:X}")
    if not (reset & 1 and FLASH + PAGE < reset < end):
        errors.append(f"{path.name}: reset handler 0x{reset:X}")
    return {"name": path.name, "end": end, "blocks": len(blocks), "crc": stored}


def report(folder=DIST):
    errors = []
    lines = [
        "| イメージ | 先頭 | 終わり（含まない） | ブロック | 2 段目の CRC |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for name in APP_UF2:
        u = check_uf2(Path(folder) / name, errors)
        lines.append(
            f"| {name} | 0x{FLASH:08X} | 0x{u['end']:08X} | {u['blocks']} | 0x{u['crc']:08X} |"
        )
    return errors, "\n".join(lines)


if __name__ == "__main__":
    errors, text = report(sys.argv[1] if len(sys.argv) > 1 else DIST)
    print(text)
    print("\n".join(errors) if errors else "OK")
    sys.exit(1 if errors else 0)
