# SPDX-License-Identifier: MIT
"""The devicetree and Kconfig that the build generated (firmware/record).

These are the files the compiler used, not the sources that feed them, so a
default from ZMK or Zephyr that overrides the board shows up here.
"""

import re
import tomllib

import circuit as c
import pytest
from netlist import load
from record import IMAGES, RECORD, ROOT, cells, config, dts, linked, node, prop

PINMAP = tomllib.loads((ROOT / "pcb" / "pinmap.toml").read_text())
MATRIX = PINMAP["matrix"]
N = load()
MCU = PINMAP["mcu_ref"]
PADS = {name: int(k) for k, name in PINMAP["pads"].items()}
GPIO_PULL_DOWN = 0x20  # zephyr/dt-bindings/gpio/gpio.h; GPIO_ACTIVE_HIGH is 0


def pin(cell):
    assert cell[0] == "&gpio0", cell
    return f"GPIO{cell[1]}"


@pytest.mark.parametrize("image", IMAGES)
def test_matrix_pins(image):
    matrix = node(image, r"kscan0: kscan")
    rows, cols = cells(prop(matrix, "row-gpios")), cells(prop(matrix, "col-gpios"))
    assert [pin(r) for r in rows] == MATRIX["row_pins"]
    assert [pin(c_) for c_ in cols] == MATRIX["col_pins"]
    assert all(r[2] == GPIO_PULL_DOWN for r in rows)  # active high, pulled down
    assert all(c_[2] == 0 for c_ in cols)  # active high outputs
    assert prop(matrix, "diode-direction") == f'"{MATRIX["diode_direction"]}"'
    assert re.search(r"zmk,kscan = &kscan0;", dts(image))
    # nothing else in the devicetree takes a GPIO
    used = [
        pin(cell)
        for cell in cells(" ".join(re.findall(r"<\s*&gpio0 [^>]*>", dts(image))))
    ]
    assert sorted(used) == sorted(MATRIX["row_pins"] + MATRIX["col_pins"])


@pytest.mark.parametrize("image", IMAGES)
def test_each_key_reads_its_own_switch(image):
    """Keyboard position -> RC -> the two GPIOs -> the nets -> one switch and
    one diode, whose Key field is that position. The left half goes through
    the FPC, so its nets change name at the connectors."""
    m = re.search(r"keymap_transform_0 \{.*?map = (<[^>]*>);", dts(image), re.DOTALL)[1]
    (entries,) = cells(m)
    assert len(entries) == 48
    seen = set()
    for i, rc in enumerate(entries):
        r, col = rc >> 8, rc & 0xFF
        assert (r, col) == divmod(i, 12)
        row_net = N.net(MCU, PADS[MATRIX["row_pins"][r]])
        col_net = N.net(MCU, PADS[MATRIX["col_pins"][col]])
        assert (row_net, col_net) == (MATRIX["row_nets"][r], MATRIX["col_nets"][col])
        if col < 6:  # through R11-R20, J2, the FPC and J3
            row_net, col_net = f"L_{row_net}", f"L_COL{col}"
        found = [
            ref
            for ref, _ in N.on(col_net)
            if ref.startswith("SW") and N.net("D" + ref[2:], 1) == row_net
        ]
        assert len(found) == 1, (i, found)
        (sw,) = found
        assert N.comps[sw]["Key"] == f"R{r}C{col}"
        # column -> switch -> anode (2), cathode (1) -> row: col2row
        assert N.net(sw, 2) == N.net("D" + sw[2:], 2)
        seen.add(sw)
    assert len(seen) == 48


@pytest.mark.parametrize("image", IMAGES)
def test_scan_timing_is_the_circuits(image):
    cfg = config(image)
    before = int(cfg["CONFIG_ZMK_KSCAN_MATRIX_WAIT_BEFORE_INPUTS"])
    between = int(cfg["CONFIG_ZMK_KSCAN_MATRIX_WAIT_BETWEEN_OUTPUTS"])
    assert (before, between) == (MATRIX["before_read_us"], MATRIX["settle_us"])


@pytest.mark.parametrize("image", IMAGES)
def test_usb_only_and_nothing_is_written_to_flash(image):
    cfg = config(image)
    assert cfg["CONFIG_ZMK_USB"] == "y"
    assert cfg["CONFIG_ZMK_BLE"] == cfg["CONFIG_ZMK_SPLIT"] == "n"
    assert "CONFIG_BT" not in cfg or cfg["CONFIG_BT"] == "n"
    # no settings, no storage partition: a cable pulled mid-write cannot happen
    assert cfg.get("CONFIG_SETTINGS", "n") == cfg.get("CONFIG_NVS", "n") == "n"
    assert "storage_partition" not in dts(image)
    symbols, sources = linked(image)
    assert symbols["usb_enable"] is not None
    assert ("zmk", "src/usb_hid.c") in sources
    assert not any("bluetooth" in name for _, name in sources)


@pytest.mark.parametrize("image", IMAGES)
def test_usb_descriptor_covers_the_load(image):
    """bMaxPower in the image itself: ZMK's device descriptor (VID 0x1D50, PID
    0x615E), then the configuration descriptor."""
    from check_images import DIST, read_uf2

    cfg = config(image)
    assert cfg["CONFIG_USB_SELF_POWERED"] == "n"
    assert cfg["CONFIG_USB_DEVICE_REMOTE_WAKEUP"] == "y"
    flat = b"".join(b[-1] for b in read_uf2(DIST / f"{image}.uf2"))
    device = re.compile(rb"\x12\x01.....[\x08\x10\x20\x40]\x50\x1d\x5e\x61", re.DOTALL)
    found = [flat[m.end() + 6 : m.end() + 15] for m in device.finditer(flat)]
    assert len(found) == 1
    (descriptor,) = found
    assert descriptor[:2] == b"\x09\x02"
    assert descriptor[7] == 0xA0  # bus powered, remote wakeup
    assert descriptor[8] * 2e-3 == 0.1 == c.USB_UNIT_LOAD
    assert c.supply()["load"] < descriptor[8] * 2e-3


@pytest.mark.parametrize("image", IMAGES)
def test_boot_flash_and_crystal(image):
    cfg, tree = config(image), dts(image)
    assert cfg["CONFIG_SOC_RP2040"] == "y"
    # the second stage for the W25Q080 family, which U2 (W25Q16JV) belongs to
    assert N.comps["U2"]["MPN"].startswith("W25Q16JV")
    assert cfg["CONFIG_RP2_FLASH_W25Q080"] == "y"
    assert cfg["CONFIG_FLASH_LOAD_OFFSET"] == "0x100"
    assert int(cfg["CONFIG_FLASH_LOAD_SIZE"], 16) == 2 * 1024 * 1024 - 0x100
    assert cfg["CONFIG_BUILD_OUTPUT_UF2_FAMILY_ID"] == "0xe48bff56"
    xosc = node(image, r"xosc: xosc")
    assert cells(prop(xosc, "clock-frequency")) == [[12_000_000]]
    assert N.comps["Y1"]["value"].startswith("12")
    assert cells(prop(xosc, "startup-delay-multiplier")) == [[64]]
    assert re.search(r"zephyr,boot-mode = &boot_mode;", tree)


@pytest.mark.parametrize("image", IMAGES)
def test_software_reset_paths(image):
    """&bootloader reaches the mask ROM's USB boot, and the watchdog that
    guards the scan is stopped before that."""
    cfg = config(image)
    _, sources = linked(image)
    assert cfg["CONFIG_RETENTION_BOOT_MODE"] == "y"
    assert ("zephyr", "soc/raspberrypi/rpi_pico/common/rom_bootloader.c") in sources
    assert ("zmk", "src/behaviors/behavior_reset.c") in sources
    assert cfg["CONFIG_NANO_WATCHDOG"] == cfg["CONFIG_WDT_RPI_PICO"] == "y"
    assert cfg["CONFIG_WDT_DISABLE_AT_BOOT"] == "y"  # src/watchdog.c starts it
    assert 1000 <= int(cfg["CONFIG_NANO_WATCHDOG_TIMEOUT_MS"]) <= 8000
    assert ("nano", "src/watchdog.c") in sources
    code = (ROOT / "firmware" / "src" / "watchdog.c").read_text()
    # PRE_KERNEL_1 runs before the PRE_KERNEL_2 of rom_bootloader.c
    assert "SYS_INIT(stop, PRE_KERNEL_1, 0);" in code
    assert "SYS_INIT(start, APPLICATION," in code


def test_logging_image():
    assert config("nano-logging")["CONFIG_ZMK_USB_LOGGING"] == "y"
    assert config("nano").get("CONFIG_ZMK_USB_LOGGING", "n") == "n"


def test_record_matches_a_local_build():
    built = ROOT / ".scratch" / "out" / "firmware" / "record"
    if not built.exists():
        pytest.skip("no local build")
    assert {p.name for p in built.iterdir()} == {p.name for p in RECORD.iterdir()}
    for path in sorted(RECORD.iterdir()):
        assert (built / path.name).read_text() == path.read_text(), path.name
