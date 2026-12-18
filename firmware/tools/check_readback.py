# SPDX-License-Identifier: MIT
"""Compare a flash read-back with the bootloader image.

nano_readback in firmware/swd/nano.cfg writes <prefix>-low.bin (0x0-0x26000),
<prefix>-high.bin (0xF4000-0x100000) and <prefix>-uicr.bin (0x10001000,
0x310 bytes). Every byte the image defines must read back the same. The
bootloader may have written UICR.APPROTECT (0x5A on build code Fxx) after
the first reset; that word is reported, not compared.

    python firmware/tools/check_readback.py <prefix> [image.hex]
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / "firmware" / "dist" / "nano_bootloader-0.9.2_s140_6.1.1.hex"
PARTS = {"low": 0x00000000, "high": 0x000F4000, "uicr": 0x10001000}
APPROTECT = 0x10001208


def compare(prefix, image=IMAGE):
    from intelhex import IntelHex

    hexfile = IntelHex(str(image))
    memory = {}
    for part, base in PARTS.items():
        data = Path(f"{prefix}-{part}.bin").read_bytes()
        memory.update({base + i: b for i, b in enumerate(data)})
    mismatches, missing = [], []
    for address in hexfile.addresses():
        if address not in memory:
            missing.append(address)
        elif memory[address] != hexfile[address]:
            mismatches.append((address, hexfile[address], memory[address]))
    approtect = int.from_bytes(
        bytes(memory.get(APPROTECT + i, 0xFF) for i in range(4)), "little"
    )
    return len(hexfile.addresses()), mismatches, missing, approtect


def main():
    prefix = sys.argv[1]
    image = Path(sys.argv[2]) if len(sys.argv) > 2 else IMAGE
    count, mismatches, missing, approtect = compare(prefix, image)
    print(f"{count} bytes in {image.name}")
    for address, want, got in mismatches[:20]:
        print(f"  0x{address:08X}: image 0x{want:02X}, read 0x{got:02X}")
    if missing:
        print(f"  {len(missing)} bytes were not read back, first at 0x{missing[0]:08X}")
    note = {
        0xFFFFFFFF: "erased (build code Dxx, or Fxx before its first reset)",
        0x0000005A: "HwDisabled, written by the bootloader on build code Fxx",
    }
    print(f"UICR.APPROTECT 0x{approtect:08X}: {note.get(approtect, 'unexpected')}")
    ok = not mismatches and not missing and approtect in note
    print("match" if ok else "MISMATCH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
