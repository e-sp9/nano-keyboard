# SPDX-License-Identifier: MIT
"""Record which source projects went into each image, and copy their licenses.

Runs inside the build container after the link (bootloader/build-inner.sh,
west-build.sh). The answer comes from the build, not from a list kept by hand:

1. The link map: every input section that the linker kept in a loaded output
   section with a non-zero size names the object it came from.
2. The object's source and the headers it included: compile_commands.json and
   `ninja -t deps` for ZMK; for the bootloader, `gcc -M` with the Makefile's
   own flags (bootloader/deps.mk).
3. Each file belongs to the first listed project whose directory holds it.
4. The license files (LICENSE*, COPYING*, NOTICE*) in the directory of each
   file and in each parent up to the project root are copied unchanged.
5. A file whose own notice those files do not carry keeps its leading comment,
   unchanged, in HEADERS.txt: one with an SPDX identifier that the license
   files do not grant, or, unless it is Apache-2.0, a copyright line that is
   not in them (binary forms of MIT and BSD code must reproduce the notice;
   Apache-2.0 asks for the license and the NOTICE file, section 4).

    python3 components.py <kind> <projects> <out> [--symbols name,...]
        <image>=<inputs> ... [--merged <image>=<project>:<hex> ...]

kind zmk:        <inputs> is the build directory (zephyr/zmk.map inside)
kind bootloader: <inputs> is <link map>:<deps file>

<projects> has one "name root [license root|- [extra license file[=name] ...]]"
per line; the first root that holds a path wins, so list nested projects
first. An extra license file is copied as <name>, for a project whose files
name a license that the project itself does not ship.
--merged names a hex file merged into the image after the link (SoftDevice,
MBR); its project's license files come from the extra files. <out> receives
record/<image>.components, record/<image>.linked and
licenses/<kind>/<project>/..., the union over the images of one run.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
from collections import defaultdict
from functools import cache
from pathlib import Path

NOT_LOADED = (
    ".debug",
    ".comment",
    ".ARM.attributes",
    ".note",
    ".stab",
    ".gnu.build.attributes",
)
LICENSE_FILE = re.compile(r"^(LICEN[CS]E|COPYING|NOTICE)\d*([._-].*)?$", re.IGNORECASE)
# What a license file grants, recognised by its text.
GRANTS = {
    "Apache-2.0": ("Apache License", "Version 2.0"),
    "MIT": ("Permission is hereby granted, free of charge",),
    "BSD-3-Clause": (
        "Redistribution and use in source and binary forms",
        "Neither the name",
    ),
    "GPL-2.0-or-later": ("GNU GENERAL PUBLIC LICENSE", "Version 2"),
}
SPDX = re.compile(
    r"SPDX-License-Identifier:\s*([^\s*/]+(?:\s+(?:OR|AND|WITH)\s+[^\s*/]+)*)"
)
# A copyright line names a year, (c) or the sign; "copyright notice" in a license text does not.
COPYRIGHT = re.compile(
    r"^[\s*/#;-]*(Copyright\b[^\n]*?(?:\(c\)|©|\d{4})[^\n]*?)[\s*/]*$",
    re.MULTILINE | re.IGNORECASE,
)


def kept(map_path):
    """Objects that contribute bytes to a loaded section, and the symbols the map defines."""
    lines = Path(map_path).read_text(errors="replace").splitlines()
    start = next(
        i
        for i, line in enumerate(lines)
        if line.startswith("Linker script and memory map")
    )
    objects = defaultdict(int)
    symbols = {}
    pending = None
    for line in lines[start + 1 :]:
        m = re.match(r"^ (\S+)\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S.*)$", line)
        if m:
            name, size, obj = m.group(1), int(m.group(3), 16), m.group(4)
        elif pending and (
            m := re.match(r"^\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(\S.*)$", line)
        ):
            name, size, obj = pending, int(m.group(2), 16), m.group(3)
        else:
            if s := re.match(r"^\s+0x([0-9a-f]+)\s+([A-Za-z_]\w*)$", line):
                symbols.setdefault(s.group(2), int(s.group(1), 16))
            m = re.match(r"^ (\.\S+|COMMON)$", line)
            pending = m.group(1) if m else None
            continue
        pending = None
        if (
            size
            and not name.startswith(NOT_LOADED)
            and not obj.startswith("linker stubs")
        ):
            objects[obj] += size
    return dict(objects), symbols


def zmk_inputs(build, objects):
    """object (as the map names it) -> [source, headers...]"""
    build = Path(build)
    commands = json.loads((build / "compile_commands.json").read_text())
    by_output = {
        os.path.normpath(c["output"]): c["file"] for c in commands if "output" in c
    }
    deps = defaultdict(list)
    target = None
    out = subprocess.run(
        ["ninja", "-C", str(build), "-t", "deps"],
        capture_output=True,
        text=True,
        check=True,
    )
    for line in out.stdout.splitlines():
        if line and not line.startswith(" ") and ": #deps" in line:
            target = line.split(":")[0]
        elif line.startswith("    ") and target:
            deps[os.path.normpath(target)].append(line.strip())
    inputs = {}
    for obj in objects:
        m = re.fullmatch(r"(.*)\((.*)\)", obj)
        if m and not m.group(1).startswith("/"):
            archive, member = Path(m.group(1)), m.group(2)
            # CMake target names are unique; their objects sit in CMakeFiles/<target>.dir/
            mark = f"/CMakeFiles/{re.sub(r'^lib|[.]a$', '', archive.name)}.dir/"
            outputs = [
                o
                for o in by_output
                if mark in "/" + o and o.rsplit("/", 1)[-1] == member
            ]
        elif m:  # a prebuilt archive from the toolchain: the archive is the input
            inputs[obj] = [m.group(1)]
            continue
        elif os.path.isabs(obj) and os.path.normpath(obj) not in by_output:
            inputs[obj] = [obj]  # a prebuilt object from the toolchain (crtbegin.o)
            continue
        else:
            outputs = (
                [os.path.normpath(obj)] if os.path.normpath(obj) in by_output else []
            )
        if not outputs:
            raise SystemExit(f"no compile command for {obj}")
        files = []
        for o in outputs:
            files += [
                os.path.join(build, by_output[o])
                if not os.path.isabs(by_output[o])
                else by_output[o]
            ]
            files += [
                d if os.path.isabs(d) else os.path.join(build, d)
                for d in deps.get(o, [])
            ]
        inputs[obj] = files
    return inputs


def bootloader_inputs(deps_file, objects):
    """deps.mk writes gcc -M output: '_build/build-nano/x.o: src.c header.h ...'."""
    text = Path(deps_file).read_text().replace("\\\n", " ")
    rules = {}
    for line in text.splitlines():
        if ":" in line:
            target, rest = line.split(":", 1)
            rules[target.strip()] = rest.split()
    inputs = {}
    for obj in objects:
        m = re.fullmatch(r"(.*)\((.*)\)", obj)
        if m:
            inputs[obj] = [m.group(1)]
        elif obj in rules:
            inputs[obj] = rules[obj]
        elif os.path.isabs(obj):  # a prebuilt object from the toolchain (crtbegin.o)
            inputs[obj] = [obj]
        else:
            raise SystemExit(f"no dependency rule for {obj}")
    return inputs


def load_projects(path):
    projects = []
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            name, root, *rest = line.split()
            license_root = rest[0] if rest and rest[0] != "-" else root
            projects.append(
                (name, root.rstrip("/"), license_root.rstrip("/"), rest[1:])
            )
    return projects


def extra_license(spec):
    """'<file>' or '<file>=<name in licenses/>' -> (source, name)"""
    path, _, name = spec.partition("=")
    return path, name or Path(path).name


def owner(path, projects):
    for project in projects:
        if path == project[1] or path.startswith(project[1] + "/"):
            return project
    raise SystemExit(f"{path} is in no listed project")


def prebuilt(path):
    """A library or object file from the toolchain, linked as it is."""
    return path.endswith((".a", ".o"))


@cache
def licenses_in(directory):
    d = Path(directory)
    return (
        tuple(
            sorted(p for p in d.iterdir() if p.is_file() and LICENSE_FILE.match(p.name))
        )
        if d.is_dir()
        else ()
    )


def license_files(path, root):
    """License files next to path and in each parent up to root. A file outside
    root (generated files, toolchain libraries) takes the files in root."""
    if not path.startswith(root + "/"):
        return list(licenses_in(root))
    found = []
    here = Path(path).parent
    while True:
        found += licenses_in(str(here))
        if str(here) == root or len(str(here)) <= len(root):
            break
        here = here.parent
    return found


@cache
def spdx_tags(path):
    return frozenset(
        m.strip() for m in SPDX.findall(Path(path).read_text(errors="replace")[:4096])
    )


@cache
def resolved(path):
    return os.path.normpath(path) if prebuilt(path) else str(Path(path).resolve())


def leading_comment(path):
    """Every comment block before the first line of code, unchanged."""
    text = Path(path).read_text(errors="replace")
    block = re.compile(r"\s*(/\*.*?\*/|(?:[ \t]*//[^\n]*\n)+)", re.DOTALL)
    blocks, pos = [], 0
    while m := block.match(text, pos):
        blocks.append(m.group(1).rstrip())
        pos = m.end()
    return "\n\n".join(blocks) + "\n" if blocks else ""


def squash(text):
    return " ".join(text.split()).lower()


def new_project():
    return {
        "sources": {},
        "headers": set(),
        "bytes": 0,
        "spdx": set(),
        "licenses": set(),
        "files": set(),
        "tagged": {},
    }


def collect(objects, inputs, projects, per_project):
    for obj, files in inputs.items():
        for i, f in enumerate(files):
            f = resolved(f)
            name, _, license_root, extra = owner(f, projects)
            p = per_project[name]
            if i:
                p["headers"].add(f)
            else:
                p["sources"][f] = p["sources"].get(f, 0) + objects[obj]
                p["bytes"] += objects[obj]
            if f in p["files"]:
                continue
            p["files"].add(f)
            if not prebuilt(f):
                tags = set(spdx_tags(f))
                p["spdx"].update(tags)
                p["tagged"][f] = tags
            for lic in license_files(f, license_root):
                p["licenses"].add((str(lic), str(lic.relative_to(license_root))))
            for lic in extra:
                p["licenses"].add(extra_license(lic))


def write_licenses(union, projects, dest):
    """Copy the license files of every project, and the headers of files they do not cover."""
    names = {}
    for pname, p in sorted(union.items()):
        lics = sorted(rel for _, rel in p["licenses"])
        granted, texts = set(), ""
        for src, rel in sorted(p["licenses"]):
            (dest / pname / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest / pname / rel)
            text = Path(src).read_text(errors="replace")
            texts += squash(text) + "\n"
            granted |= {
                spdx for spdx, marks in GRANTS.items() if all(m in text for m in marks)
            }

        def covered(f, lics=lics, p=p, granted=granted, texts=texts):
            if not lics:
                return False
            chosen = []
            for tag in p["tagged"].get(f, set()):
                options = [o for o in re.split(r"\s+OR\s+", tag) if o in granted]
                if not options:
                    return False
                chosen.append("Apache-2.0" if "Apache-2.0" in options else options[0])
            if chosen and all(c == "Apache-2.0" for c in chosen):
                return True
            return all(
                squash(c) in texts for c in COPYRIGHT.findall(leading_comment(f))
            )

        headers = defaultdict(list)
        for f in sorted(p["files"]):
            if not prebuilt(f) and not covered(f) and (comment := leading_comment(f)):
                headers[comment].append(str(Path(f).relative_to(owner(f, projects)[1])))
        if headers:
            chunks = [
                "Files: " + " ".join(files) + "\n\n" + comment
                for comment, files in sorted(headers.items(), key=lambda kv: kv[1][0])
            ]
            (dest / pname).mkdir(parents=True, exist_ok=True)
            (dest / pname / "HEADERS.txt").write_text("\n\n".join(chunks))
            lics.append("HEADERS.txt")
        names[pname] = lics
    return names


def hex_bytes(path):
    """Data bytes in an Intel HEX file."""
    count = 0
    for line in Path(path).read_text().splitlines():
        if line.startswith(":") and line[7:9] == "00":
            count += int(line[1:3], 16)
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=("zmk", "bootloader"))
    parser.add_argument("projects", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("images", nargs="+")
    parser.add_argument("--symbols", default="")
    parser.add_argument("--merged", action="append", default=[])
    args = parser.parse_args()
    projects = load_projects(args.projects)
    by_name = {p[0]: p for p in projects}
    watched = [s for s in args.symbols.split(",") if s]
    union, images = defaultdict(new_project), {}
    for spec in args.images:
        name, _, where = spec.partition("=")
        if args.kind == "zmk":
            objects, symbols = kept(Path(where) / "zephyr" / "zmk.map")
            inputs = zmk_inputs(where, objects)
        else:
            map_path, deps_file = where.split(":")
            objects, symbols = kept(map_path)
            inputs = bootloader_inputs(deps_file, objects)
        image = defaultdict(new_project)
        collect(objects, inputs, projects, image)
        images[name] = (image, {s: symbols.get(s) for s in watched})
    for spec in args.merged:
        name, _, rest = spec.partition("=")
        pname, _, hex_path = rest.partition(":")
        p = images[name][0][pname]
        p["bytes"] += hex_bytes(hex_path)
        p["sources"][os.path.normpath(hex_path)] = hex_bytes(hex_path)
        for lic in by_name[pname][3]:
            p["licenses"].add(extra_license(lic))
    for image, _ in images.values():
        for pname, p in image.items():
            u = union[pname]
            for key in ("headers", "spdx", "licenses", "files"):
                u[key] |= p[key]
            u["sources"].update(p["sources"])
            u["tagged"].update(p["tagged"])

    names = write_licenses(union, projects, args.out / "licenses" / args.kind)
    (args.out / "record").mkdir(parents=True, exist_ok=True)
    for name, (image, symbols) in images.items():
        lines = [
            f"# {name}: projects whose code or data is in the image, from the link map and the",
            "# compiler's dependency lists (merged hex files: the bytes of the hex).",
            "# bytes = loaded bytes of the objects whose source is in the project.",
            f"# License files are in licenses/{args.kind}/<project>/. notice = the project root has a NOTICE file.",
            "# project | bytes | sources | headers | SPDX identifiers in those files | license files | notice",
        ]
        for pname, p in sorted(image.items()):
            root = Path(by_name[pname][2])
            notice = (
                "yes"
                if root.is_dir()
                and any(
                    LICENSE_FILE.match(f.name) and f.name.upper().startswith("NOTICE")
                    for f in root.iterdir()
                )
                else "no"
            )
            lines.append(
                " | ".join(
                    [
                        pname,
                        str(p["bytes"]),
                        str(len(p["sources"])),
                        str(len(p["headers"])),
                        " ".join(sorted(p["spdx"])) or "-",
                        " ".join(names[pname]),
                        notice,
                    ]
                )
            )
        (args.out / "record" / f"{name}.components").write_text("\n".join(lines) + "\n")
        linked = [
            f"# {name}: source files whose objects the linker kept, with their loaded bytes, and",
            "# the symbols looked up in the link map (absent = not defined in the image).",
            "# symbol | name | address",
            "# project | file | bytes",
        ]
        for sym, address in symbols.items():
            linked.append(
                f"symbol | {sym} | "
                + ("absent" if address is None else f"0x{address:08X}")
            )
        for pname, p in sorted(image.items()):
            for f, size in sorted(p["sources"].items()):
                root = owner(f, projects)[1]
                rel = (
                    os.path.relpath(f, root)
                    if f.startswith(root + "/")
                    else os.path.basename(f)
                )
                linked.append(f"{pname} | {rel} | {size}")
        (args.out / "record" / f"{name}.linked").write_text("\n".join(linked) + "\n")
        print((args.out / "record" / f"{name}.components").read_text())


if __name__ == "__main__":
    main()
