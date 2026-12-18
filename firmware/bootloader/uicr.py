# SPDX-License-Identifier: MIT
"""UICR words that the first SWD image writes, and the tool that adds them.

The Adafruit bootloader hex already carries UICR.NRFFW[0] and NRFFW[1]
(bootloader start and MBR parameter page). This adds the reset pin and the
NFC pin setting so that the first boot does not have to write UICR and reset
again, which SystemInit would otherwise do.

UICR.APPROTECT is left erased on purpose. Build code Dxx documents only
0xFF (Disabled) as open, so a fixed 0x5A could close it; build code Fxx needs
0x5A. The bootloader writes 0x5A on Fxx at first boot (bootloader/nano/
pinconfig.c). UICR.REGOUT0 is left erased: VDD and VDDH are tied (normal
voltage mode), so REG0 is bypassed and the value has no effect.

    python firmware/bootloader/uicr.py <in.hex> <out.hex>
"""

import sys

UICR = 0x10001000
REGISTERS = {
    # name: (address, value written by the image or None when left erased)
    "NRFFW[0]": (UICR + 0x014, 0x000F4000),
    "NRFFW[1]": (UICR + 0x018, 0x000FE000),
    "PSELRESET[0]": (UICR + 0x200, 0x00000012),
    "PSELRESET[1]": (UICR + 0x204, 0x00000012),
    "APPROTECT": (UICR + 0x208, None),
    "NFCPINS": (UICR + 0x20C, 0xFFFFFFFE),
    "REGOUT0": (UICR + 0x304, None),
}
# Written here; NRFFW[0] and NRFFW[1] come from the bootloader's own sections.
ADDED = ("PSELRESET[0]", "PSELRESET[1]", "NFCPINS")


def add_uicr(src, dst):
    from intelhex import IntelHex

    image = IntelHex(src)
    present = set(image.addresses())
    for name in ADDED:
        address, value = REGISTERS[name]
        if any(address + i in present for i in range(4)):
            raise SystemExit(f"{name} is already in {src}")
        image.puts(address, value.to_bytes(4, "little"))
    image.write_hex_file(dst, byte_count=16)


if __name__ == "__main__":
    add_uicr(sys.argv[1], sys.argv[2])
