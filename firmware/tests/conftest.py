# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for name in (
    "pcb",
    "firmware",
    "firmware/keymap",
    "firmware/keysim",
    "firmware/tools",
    "firmware/bootloader",
):
    path = str(ROOT / name)
    if path not in sys.path:
        sys.path.insert(0, path)
