# SPDX-License-Identifier: MIT
"""dist/NOTICE.md names every project the images hold, with its license texts.

What an image holds comes from the build: record/<image>.components, which
tools/components.py wrote from the link map and the compiler's dependency
lists. The license texts it copied are in dist/licenses/<kind>/<project>/.
"""

import re

import check_images as ci
import pytest
from record import IMAGES, ROOT

FW = ROOT / "firmware"
DIST = FW / "dist"
LICENSES = DIST / "licenses"
NOTICE = (DIST / "NOTICE.md").read_text()
BOOTLOADER = {"H": ci.BOOTLOADER_HEX, "U": ci.BOOTLOADER_UF2}
ZMK = {
    "L": "nano_left.uf2",
    "R": "nano_right.uf2",
    "S": "settings_reset.uf2",
    "LL": "nano_left-logging.uf2",
    "RL": "nano_right-logging.uf2",
}
KINDS = {"bootloader": BOOTLOADER, "zmk": ZMK}


def record(image_file):
    """record/<image>.components -> {project: (license files, notice)}"""
    name = image_file.rsplit(".", 1)[0]
    rows = {}
    for line in (FW / "record" / f"{name}.components").read_text().splitlines():
        if not line.startswith("#"):
            project, _, _, _, _, files, notice = (f.strip() for f in line.split("|"))
            rows[project] = (set(files.split()), notice)
    return rows


def notice_rows(kind):
    """Rows of the NOTICE.md table for one kind: project -> (images, license, files, notice)."""
    rows = {}
    for line in NOTICE.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        links = re.findall(rf"\]\(licenses/{kind}/([^/)]+)/([^)]+)\)", line)
        if len(cells) != 6 or not links:
            continue
        projects = {p for p, _ in links}
        assert len(projects) == 1, line
        rows[projects.pop()] = (
            set(cells[2].split()),
            cells[3],
            {f for _, f in links},
            cells[5],
        )
    return rows


def test_labels_name_every_image():
    assert set(BOOTLOADER.values()) | set(ZMK.values()) == {
        ci.BOOTLOADER_HEX,
        ci.BOOTLOADER_UF2,
        *ci.APP_UF2,
    }
    assert {f"{i}.uf2" for i in IMAGES} == set(ZMK.values())
    for label, image in {**BOOTLOADER, **ZMK}.items():
        assert f"| {label} | `{image}`" in NOTICE, label


@pytest.mark.parametrize("kind", KINDS)
def test_every_project_in_the_images_has_a_row_with_its_texts(kind):
    images = KINDS[kind]
    records = {label: record(image) for label, image in images.items()}
    rows = notice_rows(kind)
    projects = set().union(*records.values())
    assert set(rows) == projects
    for project, (labels, license, files, notice) in rows.items():
        # the images that hold the project, as the records say
        assert labels == {label for label, r in records.items() if project in r}, (
            project
        )
        # the row links exactly the files the build copied, and they are there
        copied = set().union(*(records[label][project][0] for label in labels))
        assert files == copied, project
        for f in files:
            assert (LICENSES / kind / project / f).is_file(), f
        # Apache-2.0 (section 4): the license, and the NOTICE file if the project has one
        has_notice = {records[label][project][1] for label in labels}
        if "Apache-2.0" in license:
            assert notice == ("あり" if has_notice == {"yes"} else "なし"), project
            if notice == "あり":
                assert any(f.upper().startswith("NOTICE") for f in files), project
        else:
            assert notice == "—", project


def test_no_license_file_is_left_out_of_the_table():
    linked = {
        (kind, p, f)
        for kind in KINDS
        for p, (_, _, files, _) in notice_rows(kind).items()
        for f in files
    }
    present = {
        (
            path.relative_to(LICENSES).parts[0],
            path.relative_to(LICENSES).parts[1],
            "/".join(path.relative_to(LICENSES).parts[2:]),
        )
        for path in LICENSES.rglob("*")
        if path.is_file()
    }
    assert present == linked


def test_update_uf2_carries_the_mbr_and_the_table_says_so():
    blocks = ci.read_uf2(DIST / ci.BOOTLOADER_UF2)
    assert any(
        a + size <= ci.MBR_SIZE for a, size, *_ in blocks
    )  # blocks for 0x0-0x1000
    labels, _, files, _ = notice_rows("bootloader")["mbr"]
    assert "U" in labels and any("licence-agreement" in f for f in files)
    # the SWD image takes the MBR inside the SoftDevice hex
    labels, _, files, _ = notice_rows("bootloader")["softdevice-s140"]
    assert "H" in labels and any("license-agreement" in f for f in files)


def test_license_texts_are_the_originals():
    """Spot checks against the texts the review quoted."""
    adafruit = (LICENSES / "bootloader" / "adafruit-bootloader" / "LICENSE").read_text()
    assert "Copyright (c) 2016 Adafruit Industries" in adafruit
    assert (
        "The above copyright notice and this permission notice shall be included"
        in adafruit
    )
    zmk = (LICENSES / "zmk" / "zmk" / "LICENSE").read_text()
    assert "The ZMK Contributors" in zmk and "Permission is hereby granted" in zmk
    tinyusb = (LICENSES / "bootloader" / "tinyusb" / "LICENSE").read_text()
    assert "Permission is hereby granted" in tinyusb
    for name in (
        "softdevice-s140/s140_nrf52_6.1.1_license-agreement.txt",
        "mbr/mbr_nrf52_2.4.1_licence-agreement.txt",
    ):
        text = (LICENSES / "bootloader" / name).read_text()
        assert "Nordic Semiconductor ASA integrated circuit" in text, name
    nano = (FW / "LICENSE").read_text()
    assert nano == (LICENSES / "zmk" / "nano" / "LICENSE").read_text()
    assert nano == (LICENSES / "bootloader" / "nano" / "LICENSE").read_text()
    assert "Copyright (c) 2026 e-sp9" in nano
