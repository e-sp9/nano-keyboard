# SPDX-License-Identifier: MIT
"""dist/NOTICE.md names every project the images hold, with its license texts.

What an image holds comes from the build: record/<image>.components, which
tools/components.py wrote from the link map and the compiler's dependency
lists. The license texts it copied are in dist/licenses/<project>/.
"""

import re

from record import IMAGES, ROOT

FW = ROOT / "firmware"
DIST = FW / "dist"
LICENSES = DIST / "licenses"
NOTICE = (DIST / "NOTICE.md").read_text()


def record(image):
    """record/<image>.components -> {project: (license files, notice)}"""
    rows = {}
    for line in (FW / "record" / f"{image}.components").read_text().splitlines():
        if not line.startswith("#"):
            project, _, _, _, _, files, notice = (f.strip() for f in line.split("|"))
            rows[project] = (set(files.split()), notice)
    return rows


def notice_rows():
    """Rows of the NOTICE.md table: project -> (license, files, notice)."""
    rows = {}
    for line in NOTICE.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        links = re.findall(r"\]\(licenses/([^/)]+)/([^)]+)\)", line)
        if len(cells) != 5 or not links:
            continue
        (project,) = {p for p, _ in links}
        rows[project] = (cells[2], {f for _, f in links}, cells[4])
    return rows


def test_every_project_in_the_images_has_a_row_with_its_texts():
    records = [record(image) for image in IMAGES]
    rows = notice_rows()
    # one table serves both images, since they hold the same projects
    assert all(set(r) == set(rows) for r in records)
    for image in IMAGES:
        assert f"`{image}.uf2`" in NOTICE
    for project, (license, files, notice) in rows.items():
        # the row links exactly the files the build copied, and they are there
        assert files == set().union(*(r[project][0] for r in records)), project
        for f in files:
            assert (LICENSES / project / f).is_file(), f
        # Apache-2.0 (section 4): the license, and the NOTICE file if the project has one
        has_notice = {r[project][1] for r in records}
        if "Apache-2.0" in license:
            assert notice == ("あり" if has_notice == {"yes"} else "なし"), project
        else:
            assert notice == "—", project


def test_no_license_file_is_left_out_of_the_table():
    linked = {(p, f) for p, (_, files, _) in notice_rows().items() for f in files}
    present = {
        (rel.parts[0], "/".join(rel.parts[1:]))
        for rel in (p.relative_to(LICENSES) for p in LICENSES.rglob("*") if p.is_file())
    }
    assert present == linked


def test_license_texts_are_the_originals():
    zmk = (LICENSES / "zmk" / "LICENSE").read_text()
    assert "The ZMK Contributors" in zmk and "Permission is hereby granted" in zmk
    pico = (LICENSES / "hal_rpi_pico" / "LICENSE.TXT").read_text()
    assert "Raspberry Pi (Trading) Ltd." in pico and "Redistribution and use" in pico
    nano = (FW / "LICENSE").read_text()
    assert nano == (LICENSES / "nano" / "LICENSE").read_text()
    assert "Copyright (c) 2026 e-sp9" in nano
