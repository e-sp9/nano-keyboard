# SPDX-License-Identifier: MIT
"""Run the power-fail simulation (pof_sim.c) over every step of a UF2 copy.

Runs inside the build container from bootloader/build-inner.sh, once the
bootloader is built:

    python3 pof_sim.py <work dir> <bootloader.hex> <update.uf2> <app already in flash>
        <app to copy> --sim <label>=<pof_sim binary> ... --source <root> <file> ...
        > bootloader-pof.txt

--source lists the files the result depends on (the patches and this
simulation); their SHA-256 go into the record, relative to <root>.

For each binary (the upstream source and the patched one) and each of two
copies (a ZMK image over another ZMK image, and the bootloader update), it

1. copies the file once with the supply in range, printing what the next start
   would find if the power were lost before each step;
2. copies it again once per step, with the supply falling below the threshold
   at that step, and counts the NVMC erases and writes and the MBR COPY_BL that
   start after EVENTS_POFWARN was set, page by page;
3. starts from the flash each run of 2 left and copies the file once more with
   the supply in range: the way back after charging, without SWD.
"""

import argparse
import hashlib
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from intelhex import IntelHex

FLASH = 0x100000
BL_START, BL_END = 0xF4000, 0xFE000
SETTINGS = 0xFF000


def run(sim, flash, uf2, *args):
    out = subprocess.run([sim, str(flash), str(uf2), *map(str, args)], capture_output=True, text=True)
    lines = out.stdout.splitlines()
    if out.returncode or not lines or not lines[-1].startswith("end "):
        raise SystemExit(f"{sim} {flash} {uf2} {args}: exit {out.returncode}\n{out.stdout[-2000:]}{out.stderr}")
    end = lines[-1].split()
    result = {"how": end[1], **{k: int(v) for k, v in (f.split("=") for f in end[2:])}}
    ops = []
    for line in lines:
        if line.startswith("op "):
            _, at, kind, address, words, warned, hazard = line.split()
            ops.append((int(at), kind, int(address, 16), int(words), warned == "1", hazard == "1"))
    states = [tuple(int(x) for x in line.split()[1:]) for line in lines if line.startswith("state ")]
    return result, ops, states


def page_name(address, kind):
    if kind == "copy_bl":
        return "COPY_BL"
    if address & ~0xFFF == SETTINGS:
        return "settings 0xFF000"
    return f"0x{address & ~0xFFF:05X}"


def scenario(sim, work, start, uf2, bootloader_update):
    """One copy, every drop step, and the copy again from where each run stopped."""
    result, ops, states = run(sim, start, uf2, "--states")
    ok = result["how"] == ("copy_bl" if bootloader_update else "complete")
    # power lost before a step: the next start would run an application whose
    # code has changed but is not the complete new image
    half = sum(1 for _, valid, changed, complete in states if valid and changed and not complete)
    pages = defaultdict(lambda: [0, 0])  # page -> [runs erasing it after the warning, runs writing it]
    pages_seen = {page_name(a, k) for _, k, a, _, _, _ in ops}
    counts = defaultdict(int)
    recovered = 0
    left = work / "left.bin"
    for drop in range(result["steps"]):
        r, o, _ = run(sim, start, uf2, "--drop", drop, "--out", left)
        late = [op for op in o if op[4]]
        counts["runs"] += 1
        counts["erase"] += sum(1 for op in late if op[1] == "erase" and op[2] != SETTINGS)
        counts["write"] += sum(1 for op in late if op[1] == "write" and op[2] & ~0xFFF != SETTINGS)
        counts["settings"] += sum(1 for op in late if op[2] & ~0xFFF == SETTINGS and op[1] != "copy_bl")
        counts["copy_bl"] += sum(1 for op in late if op[1] == "copy_bl")
        counts["hazard"] += sum(1 for op in o if op[5])
        counts["partial_copy_bl"] += r["how"] == "copy_bl" and not r["staged_complete"]
        # stopped with a valid flag on a changed application
        counts["stopped_half"] += r["how"] != "copy_bl" and r["app_valid"] and r["old_changed"] and not r["new_complete"]
        for erased in {page_name(op[2], op[1]) for op in late if op[1] in ("erase", "copy_bl")}:
            pages[erased][0] += 1
        for written in {page_name(op[2], op[1]) for op in late if op[1] == "write"}:
            pages[written][1] += 1
        pages_seen |= {page_name(op[2], op[1]) for op in o}
        # copy again with the supply in range. The bootloader update is done when
        # the region holds the new bootloader (a run whose COPY_BL went through
        # before the drop needs no second COPY_BL)
        again, _, _ = run(sim, left, uf2)
        recovered += again["bootloader_new"] and (again["how"] != "copy_bl" or again["staged_complete"]) if bootloader_update else (
            again["how"] == "complete" and again["app_valid"] and again["new_complete"])
    left.unlink(missing_ok=True)
    return ok, result, half, counts, recovered, {p: pages[p] for p in sorted(pages_seen)}


def main(argv):
    parser = argparse.ArgumentParser()
    for name in ("work", "hex", "update", "old_app", "new_app"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--sim", action="append", required=True)
    parser.add_argument("--source", nargs="+", required=True)
    args = parser.parse_args(argv[1:])
    work, hex_path, update, old_app, new_app = args.work, args.hex, args.update, args.old_app, args.new_app
    sims = [spec.split("=", 1) for spec in args.sim]
    root, *sources = map(Path, args.source)
    work.mkdir(parents=True, exist_ok=True)

    image = IntelHex(str(hex_path))
    base = bytearray(image.tobinstr(start=0, size=FLASH))  # erased flash is 0xFF
    base_file = work / "base.bin"
    base_file.write_bytes(bytes(base))

    print("# Power-fail warning during a UF2 copy, simulated (firmware/bootloader/sim, README.md).")
    print("# The bootloader's ghostfat.c, msc_uf2.c, flash_nrf5x.c and bootloader.c, compiled for the build")
    print("# host, copy a UF2 file into simulated flash. One run per step at which the supply falls below")
    print("# the threshold; the counts are over all runs. Inputs (SHA-256):")
    for path in (hex_path, update, old_app, new_app):
        print(f"#   {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    print("# Sources (SHA-256):")
    for path in sorted(sources):
        print(f"#   {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root)}")
    header = ("source | copy | runs | erases after the warning | writes after the warning | settings erased or "
              "written after the warning | COPY_BL after the warning | NVMC or MBR calls with POF on below "
              "the threshold | steps where a power loss leaves a valid flag on a half-written application | "
              "runs that stop with a valid flag on a half-written application | COPY_BL with a partial image | "
              "runs recovered by copying the file again")
    print("# " + header)
    tables = []
    for label, sim in sims:
        # the application already in flash, put there by the same code
        prepared = work / f"{label}-prepared.bin"
        r, _, _ = run(sim, base_file, old_app, "--out", prepared)
        if not (r["how"] == "complete" and r["app_valid"] and r["new_complete"]):
            raise SystemExit(f"{label}: preparing {old_app.name} failed: {r}")
        # an older bootloader in flash, so that the update has something to change
        older = bytearray(prepared.read_bytes())
        older[BL_START + 0x100] ^= 0xFF
        older_file = work / f"{label}-older-bootloader.bin"
        older_file.write_bytes(bytes(older))
        for start, uf2, is_bl in ((prepared, new_app, False), (older_file, update, True)):
            ok, clean, half, c, recovered, pages = scenario(sim, work, start, uf2, is_bl)
            if not ok:
                raise SystemExit(f"{label} {uf2.name}: a copy without a power drop ended with {clean}")
            print(" | ".join(str(x) for x in (
                label, uf2.name, c["runs"], c["erase"], c["write"], c["settings"], c["copy_bl"], c["hazard"],
                half, c["stopped_half"], c["partial_copy_bl"], recovered)))
            tables.append((label, uf2.name, pages))
    print("#")
    print("# Per page: in how many runs the page was erased (COPY_BL: requested) and written after the warning.")
    print("# source | copy | page | runs erasing | runs writing")
    for label, name, pages in tables:
        for page, (erased, written) in pages.items():
            print(f"{label} | {name} | {page} | {erased} | {written}")


if __name__ == "__main__":
    main(sys.argv)
