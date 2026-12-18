# SPDX-License-Identifier: MIT
"""Run the power-fail simulation (pof_sim.c) and write the record.

Runs inside the build container from bootloader/build-inner.sh, once the
bootloader is built:

    python3 pof_sim.py <work dir> <bootloader.hex> <update.uf2> <app already in flash>
        <app to copy> --sim <label>=<pof_sim binary> ... --source <root> <file> ...
        > bootloader-pof.txt

Each --sim is the simulation compiled from one source: the pinned upstream
source, and the source after each patch in turn. --source lists the files the
result depends on (the patches and this simulation); their SHA-256 go into the
record, relative to <root>.

For each source the record holds:

1. Supply drop during a copy. For a ZMK image over another and for the
   bootloader update, copy the file once with the supply in range, printing
   what the next start would find if the power were lost before each step;
   then once per step with the supply falling below the threshold at that
   step, counting the NVMC erases and writes and the MBR COPY_BL that start
   after EVENTS_POFWARN was set, page by page; then power on from the flash
   each run left and recover the way the user would, without SWD.
2. The review's case: the flash before the bootloader update with the bits
   that an erase of the settings page cut short can set, bank_0 0x01 -> 0xA5
   and bl_image_size 0 -> 4.
3. A finished serial transfer of the bootloader, as it is and with one bit of
   the received image changed afterwards.
4. The sweep over settings pages left half erased or half written by each
   erase or write of the page during the ZMK copy, the bootloader update and
   the serial transfer.
"""

import argparse
import hashlib
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from intelhex import IntelHex

FLASH = 0x100000
BL_START, BL_END = 0xF4000, 0xFE000
SETTINGS = 0xFF000
APP_START = 0x26000
JOBS = max(1, min(8, os.cpu_count() or 1))
RANDOM_PAGES = 20000
SEED = 1


def call(args):
    out = subprocess.run(
        [str(a) for a in args], check=False, capture_output=True, text=True
    )
    if out.returncode:
        raise SystemExit(
            f"{args}: exit {out.returncode}\n{out.stdout[-3000:]}{out.stderr}"
        )
    return out.stdout.splitlines()


def fields(line):
    return {k: v for k, v in (f.split("=", 1) for f in line.split()[1:] if "=" in f)}


def copy(sim, flash, uf2, *args):
    lines = call([sim, flash, "copy", uf2, *args])
    if not lines or not lines[-1].startswith("end "):
        raise SystemExit(f"{sim} {flash} copy {uf2} {args}: {lines[-5:]}")
    end = lines[-1].split()
    result = {"how": end[1], **{k: int(v) for k, v in (f.split("=") for f in end[2:])}}
    ops = []
    for line in lines:
        if line.startswith("op "):
            _, at, kind, address, words, warned, hazard = line.split()
            ops.append(
                (
                    int(at),
                    kind,
                    int(address, 16),
                    int(words),
                    warned == "1",
                    hazard == "1",
                )
            )
    states = [
        tuple(int(x) for x in line.split()[1:])
        for line in lines
        if line.startswith("state ")
    ]
    return result, ops, states


def start(sim, flash, zmk, update, expect, *args):
    lines = call(
        [
            sim,
            flash,
            "start",
            "--zmk",
            zmk,
            "--update",
            update,
            "--expect",
            expect,
            *args,
        ]
    )
    if not lines or not lines[-1].startswith("result "):
        raise SystemExit(f"{sim} {flash} start {args}: {lines[-5:]}")
    return lines


def page_name(address, kind):
    if kind == "copy_bl":
        return "COPY_BL"
    if address & ~0xFFF == SETTINGS:
        return "settings 0xFF000"
    return f"0x{address & ~0xFFF:05X}"


def drops(sim, work, label, start_flash, uf2, zmk, update):
    """One copy, every drop step, and the way back from where each run stopped."""
    bootloader_update = uf2 == update
    result, ops, states = copy(sim, start_flash, uf2, "--states")
    ok = result["how"] == ("copy_bl" if bootloader_update else "complete")
    # power lost before a step: the next start would run an application whose
    # code has changed but is not the complete new image
    half = sum(
        1
        for _, valid, changed, complete in states
        if valid and changed and not complete
    )
    pages_seen = {page_name(a, k) for _, k, a, _, _, _ in ops}

    def one(drop):
        left = work / f"{label}-{uf2.stem}-{drop}.bin"
        r, o, _ = copy(sim, start_flash, uf2, "--drop", drop, "--out", left)
        back = fields(
            start(
                sim,
                left,
                zmk,
                update,
                "new" if bootloader_update else "old",
                "--recover",
            )[-1]
        )
        left.unlink()
        return r, o, back

    with ThreadPoolExecutor(JOBS) as pool:
        runs = list(pool.map(one, range(result["steps"])))

    pages = defaultdict(
        lambda: [0, 0]
    )  # page -> [runs erasing it after the warning, runs writing it]
    counts = defaultdict(int)
    for r, o, back in runs:
        late = [op for op in o if op[4]]
        counts["runs"] += 1
        counts["erase"] += sum(
            1 for op in late if op[1] == "erase" and op[2] != SETTINGS
        )
        counts["write"] += sum(
            1 for op in late if op[1] == "write" and op[2] & ~0xFFF != SETTINGS
        )
        counts["settings"] += sum(
            1 for op in late if op[2] & ~0xFFF == SETTINGS and op[1] != "copy_bl"
        )
        counts["copy_bl"] += sum(1 for op in late if op[1] == "copy_bl")
        counts["hazard"] += sum(1 for op in o if op[5])
        counts["partial_copy_bl"] += r["how"] == "copy_bl" and not r["staged_complete"]
        # stopped with a valid flag on a changed application
        counts["stopped_half"] += (
            r["how"] != "copy_bl"
            and r["app_valid"]
            and r["old_changed"]
            and not r["new_complete"]
        )
        counts["recovered"] += back["goal"] == "1"
        counts["unverified"] += int(back["unverified_copy_bl"])
        for erased in {
            page_name(op[2], op[1]) for op in late if op[1] in ("erase", "copy_bl")
        }:
            pages[erased][0] += 1
        for written in {page_name(op[2], op[1]) for op in late if op[1] == "write"}:
            pages[written][1] += 1
        pages_seen |= {page_name(op[2], op[1]) for op in o}
    return ok, result, half, counts, {p: pages[p] for p in sorted(pages_seen)}


def main(argv):
    parser = argparse.ArgumentParser()
    for name in ("work", "hex", "update", "old_app", "new_app"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--sim", action="append", required=True)
    parser.add_argument("--source", nargs="+", required=True)
    args = parser.parse_args(argv[1:])
    work, hex_path, update, old_app, new_app = (
        args.work,
        args.hex,
        args.update,
        args.old_app,
        args.new_app,
    )
    sims = [spec.split("=", 1) for spec in args.sim]
    root, *sources = map(Path, args.source)
    work.mkdir(parents=True, exist_ok=True)

    image = IntelHex(str(hex_path))
    base = bytearray(image.tobinstr(start=0, size=FLASH))  # erased flash is 0xFF
    base_file = work / "base.bin"
    base_file.write_bytes(bytes(base))

    print(
        "# Power-fail simulation of the bootloader (firmware/bootloader/sim, README.md). The bootloader's"
    )
    print(
        "# main.c, bootloader.c, dfu_single_bank.c, dfu_init.c, msc_uf2.c, ghostfat.c and flash_nrf5x.c,"
    )
    print(
        "# compiled for the build host, start from simulated flash and copy UF2 files into it. Each start runs"
    )
    print(
        "# from the initial values of every variable. Sources: upstream is the pinned source; each patch"
    )
    print(
        f"# label is the source with the patches up to it. Seed {SEED}. Inputs (SHA-256):"
    )
    for path in (hex_path, update, old_app, new_app):
        print(f"#   {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}")
    print("# Sources (SHA-256):")
    for path in sorted(sources):
        print(
            f"#   {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root)}"
        )

    prepared, older = {}, {}
    for label, sim in sims:
        # the application already in flash, put there by the same code
        prepared[label] = work / f"{label}-prepared.bin"
        r, _, _ = copy(sim, base_file, old_app, "--out", prepared[label])
        if not (r["how"] == "complete" and r["app_valid"] and r["new_complete"]):
            raise SystemExit(f"{label}: preparing {old_app.name} failed: {r}")
        # an older bootloader in flash, so that the update has something to change
        flash = bytearray(prepared[label].read_bytes())
        flash[BL_START + 0x100] ^= 0xFF
        older[label] = work / f"{label}-older-bootloader.bin"
        older[label].write_bytes(bytes(flash))

    print("#")
    print(
        "# 1. Supply drop during a copy: one run per step at which the supply falls below the threshold;"
    )
    print(
        "# the counts are over all runs. Recovered: after the run, power on and copy files the way the user"
    )
    print(
        "# would (the bootloader update while the bootloader is not the new one, then ZMK; at most three"
    )
    print("# copies, no SWD) until ZMK starts under the expected bootloader.")
    header = (
        "source | copy | runs | erases after the warning | writes after the warning | settings erased or "
        "written after the warning | COPY_BL after the warning | NVMC or MBR calls with POF on below "
        "the threshold | steps where a power loss leaves a valid flag on a half-written application | "
        "runs that stop with a valid flag on a half-written application | COPY_BL with a partial image | "
        "runs recovered | COPY_BL of an unverified image while recovering"
    )
    print("# " + header)
    tables = []
    for label, sim in sims:
        for start_flash, uf2 in ((prepared[label], new_app), (older[label], update)):
            ok, clean, half, c, pages = drops(
                sim,
                work,
                label,
                start_flash,
                uf2,
                new_app if uf2 == new_app else old_app,
                update,
            )
            if not ok:
                raise SystemExit(
                    f"{label} {uf2.name}: a copy without a power drop ended with {clean}"
                )
            print(
                " | ".join(
                    str(x)
                    for x in (
                        label,
                        uf2.name,
                        c["runs"],
                        c["erase"],
                        c["write"],
                        c["settings"],
                        c["copy_bl"],
                        c["hazard"],
                        half,
                        c["stopped_half"],
                        c["partial_copy_bl"],
                        c["recovered"],
                        c["unverified"],
                    )
                )
            )
            tables.append((label, uf2.name, pages))
    print("#")
    print(
        "# Per page: in how many runs the page was erased (COPY_BL: requested) and written after the warning."
    )
    print("# source | copy | page | runs erasing | runs writing")
    for label, name, pages in tables:
        for page, (erased, written) in pages.items():
            print(f"{label} | {name} | {page} | {erased} | {written}")

    print("#")
    print(
        "# 2. The review's case: before the bootloader update, the settings page as an erase cut short can"
    )
    print(
        "# leave it, 0xFF000 0x01 -> 0xA5 (bank_0: a SoftDevice swap pending) and 0xFF010 0x00 -> 0x04"
    )
    print(
        "# (bl_image_size 4). Power on, then recover. 'copy_bl' lines are the MBR copies requested; verified"
    )
    print("# means the copy puts the bootloader of the update in place.")
    for label, sim in sims:
        lines = start(
            sim,
            older[label],
            old_app,
            update,
            "new",
            "--or",
            "0xFF000=0xA4",
            "--or",
            "0xFF010=0x04",
            "--recover",
        )
        for line in lines:
            if line.startswith(("copy_bl", "copy_sd", "result")):
                print(f"review | {label} | {line}")

    print("#")
    print(
        "# 3. A finished serial transfer of the bootloader of the update (dfu_single_bank.c), then power on and"
    )
    print(
        "# recover; once as it is, and once with bit 0 of the byte at 0x26200 (inside the received image)"
    )
    print("# flipped after the transfer.")
    for label, sim in sims:
        for case, extra in (("intact", []), ("changed", ["--xor", "0x26200=0x01"])):
            lines = start(
                sim,
                older[label],
                old_app,
                update,
                "new",
                "--serial",
                *extra,
                "--recover",
            )
            for line in lines:
                if line.startswith(("copy_bl", "copy_sd", "result")):
                    print(f"serial | {label} | {case} | {line}")

    print("#")
    print(
        "# 4. Settings pages left half done. For each erase or write of the settings page during the copy (or"
    )
    print(
        "# the serial transfer and the start after it), every bit the call changes takes its old or its new"
    )
    print(
        "# value: all combinations of the changed bits of bank_0, with the other words as before the call and"
    )
    print(
        f"# (when the call changes it) bl_image_size 4 as in the review; then {RANDOM_PAGES} pages at random, half"
    )
    print(
        "# of them with bank_0 0xA5 or bank_1 0xAA where the call can leave them. Power on from each, then"
    )
    print(
        "# recover. Counts by what the first start did; unverified_copy_bl over the whole run."
    )
    for label, sim in sims:
        for name, flash, what, zmk, expect in (
            ("ZMK", prepared[label], new_app, new_app, "old"),
            ("update", older[label], update, old_app, "new"),
            ("serial", older[label], "serial", old_app, "new"),
        ):
            lines = call(
                [
                    sim,
                    flash,
                    "sweep",
                    what,
                    "--zmk",
                    zmk,
                    "--update",
                    update,
                    "--expect",
                    expect,
                    "--random",
                    RANDOM_PAGES,
                    "--seed",
                    SEED,
                    "--jobs",
                    JOBS,
                ]
            )
            for line in lines:
                print(f"sweep | {label} | {name} | {line}")


if __name__ == "__main__":
    main(sys.argv)
