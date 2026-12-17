# SPDX-License-Identifier: MIT
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for name in ("cad", "pcb", "firmware", "kicad"):
    path = str(ROOT / name)
    if path not in sys.path:
        sys.path.insert(0, path)
