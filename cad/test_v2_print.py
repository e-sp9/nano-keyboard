"""Validate the archived plates even on a machine without Bambu Studio."""

import json
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import bambu
import numpy as np
import pytest
import step2_print
import v2_architecture as v
import v2_print as p
from nano import box
from step2_paths import floating

PLATES = p.layouts()


@pytest.mark.parametrize("name", PLATES)
def test_release(name):
    path = bambu.PROJECT / (name + ".3mf")
    items = PLATES[name]
    step2_print.check_archive(path, items)
    with ZipFile(path) as archive:
        assert not archive.comment
        for member in archive.infolist():
            assert member.date_time == (1980, 1, 1, 0, 0, 0)
            assert not member.comment and not member.extra
            data = member.filename + "\n" + archive.read(member).decode()
            assert "/users/" not in data.lower()
            account = Path.home().name.lower()
            if len(account) >= 5:
                assert account not in data.lower()
        root = ET.fromstring(archive.read(bambu.MODEL))
        assert {node.get("name") for node in root.findall("{*}metadata")} <= {
            "Application",
            "BambuStudio:3mfVersion",
        }
        config = ET.fromstring(archive.read(bambu.CONFIG))
        assert sorted(
            el.get("value") for el in config.findall(".//metadata[@key='source_file']")
        ) == sorted(key + ".stl" for key in items)
        settings = json.loads(archive.read(bambu.SETTINGS))
        assert settings["layer_height"] == str(p.LAYER)
        assert settings["wall_generator"] == "arachne"
        assert settings["printer_settings_id"] == bambu.PRESETS["machine"]
    bounds = []
    for part, x, y in items.values():
        low, high = np.array(step2_print.t.on_bed(part, x, y).bounding_box()).reshape(
            2, 3
        )
        assert min(low[:2]) >= 5 and max(high[:2]) <= 175
        bounds.append((low[:2], high[:2]))
    for (a, b), (c, d) in combinations(bounds, 2):
        assert np.maximum(a - d, c - b).max() >= 3


def test_paper_pattern():
    svg = ET.fromstring(p.paper_template())
    assert svg.get("viewBox") == "0 0 50 70" and svg.get("width") == "50mm"
    rings = svg.find("{*}path").get("d").split("Z")[:-1]
    assert len(rings) == 9
    paths = [
        np.fromstring(s.strip()[1:].replace(",", " "), sep=" ").reshape(-1, 2)
        for s in rings
    ]
    widths = sorted(np.ptp(path[:, 1]) for path in paths)
    assert widths == pytest.approx([45.25] * 8 + [52.75])
    assert np.ptp(np.vstack(paths)[:, 0]) == pytest.approx(
        v.Flex(p.S, 180).length, abs=0.0001
    )


def test_usb_coupon():
    plate = PLATES["v2_01_coupons"]
    seat = plate["USB_board"][0]
    bay = plate["USB_bay"][0]
    for travel in (0, 1.8):
        parts = v.half(p.S, "R", travel)
        assert (parts["pcb"] ^ p.USB_CUT).volume() == pytest.approx(seat.volume())
        pieces = {
            "bay": bay,
            "seat": seat,
            **{key: parts[key] for key in ("key04", "USB", "tape", "label")},
        }
        assert not list(v.collisions(pieces))
        assert parts["key04"].min_gap(parts["USB"], 1) == pytest.approx(0.05)
        for x in [68, 85]:
            assert (
                seat.translate((0, 0, -0.05)) ^ bay ^ box(x - 2, 15, 0, x + 2, 19, 4)
            ).volume() > 0


@pytest.mark.parametrize("angle", v.ANGLES)
def test_hinge_coupon(angle):
    items = PLATES["v2_01_coupons"]
    parts = {**v.shafts(p.S), **v.Flex(p.S, angle).parts()}
    for side in "RL":
        body = items[f"hinge_{side}"][0]
        jig = items[f"gauge_{side}"][0].rotate((180, 0, 0))
        magnets = {
            k: b for k, b in v.fasteners(p.S, side).items() if k.startswith("open")
        }
        if side == "L":
            magnets = {k: v.mirrored(b) for k, b in magnets.items()}
        for key, part in {"jig": jig, "body": body, **magnets}.items():
            parts[side + key] = part if side == "R" else v.turn(part, p.S, angle)
    assert not list(v.collisions(parts))
    for end in (0, 180):
        x = v.Flex(p.S, end).stem_end
        window = box(x - 0.25, 30.4, 0, x + 0.25, 31.9, 5)
        assert (window ^ p.gauge()).is_empty()


@pytest.mark.skipif(
    not (bambu.APP.is_file() and bambu.SYSTEM.is_dir()),
    reason="A1 mini CLI and presets required",
)
@pytest.mark.parametrize("name", PLATES)
def test_regenerate_and_slice(name):
    p.WORK.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=p.WORK) as tmp:
        folder = Path(tmp)
        items = PLATES[name]
        path = bambu.PROJECT / (name + ".3mf")
        rebuilt = folder / path.name
        step2_print.build(folder, name, items, rebuilt, {"layer_height": str(p.LAYER)})
        assert rebuilt.read_bytes() == path.read_bytes()
        layers, walls = p.inspect(folder, path, items)
        # A missing wall in a single layer must fail even if infill survives.
        empty = np.empty((0, 5))
        key = "tray_R" if "tray_R" in items else "hinge_R"
        part, u, w = items[key]
        x, y = part.bounding_box()[:2]
        with pytest.raises(AssertionError, match="broken lug"):
            p.check_lug(layers, walls | {7.8: empty}, "R", u - x, w - y, 1)
        key = "tray_R" if "tray_R" in items else "USB_bay"
        part, u, w = items[key]
        x, y = part.bounding_box()[:2]
        with pytest.raises(AssertionError, match="USB roof"):
            p.check_usb(
                walls | {3.81: empty}, u - x + v.USB_X, w - y + (v.YI + p.S.d) / 2
            )
        island = np.array([[1, 1, 2, 1, 0.4]])
        assert list(
            floating({0.2: layers[0.2], 0.39: np.vstack((layers[0.39], island))})
        ) == [(0.39, [1, 1, 2, 1])]
