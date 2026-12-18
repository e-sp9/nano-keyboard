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
FIRMWARE = ("nano_left", "nano_right", "nano_left-logging", "nano_right-logging")
BOARD_H = (ROOT / "firmware" / "bootloader" / "nano" / "board.h").read_text()
N = load()
U = PINMAP["module_ref"]
PADS = {v: int(k) for k, v in PINMAP["pads"].items() if v.startswith("P")}
GPIO_PULL_DOWN = 0x20  # zephyr/dt-bindings/gpio/gpio.h; GPIO_ACTIVE_HIGH is 0


def pin(cell):
    port = {"&gpio0": 0, "&gpio1": 1}[cell[0]]
    return f"P{port}.{cell[1]:02d}"


@pytest.mark.parametrize("image", FIRMWARE)
def test_matrix_pins_and_diodes(image):
    matrix = node(image, r"kscan0: kscan")
    rows, cols = cells(prop(matrix, "row-gpios")), cells(prop(matrix, "col-gpios"))
    assert [pin(r) for r in rows] == PINMAP["matrix"]["row_pins"]
    assert [pin(c_) for c_ in cols] == PINMAP["matrix"]["col_pins"]
    assert all(r[2] == GPIO_PULL_DOWN for r in rows)  # active high, pulled down
    assert all(c_[2] == 0 for c_ in cols)  # active high outputs
    assert (
        prop(matrix, "diode-direction")
        == '"col2row"'
        == f'"{PINMAP["matrix"]["diode_direction"]}"'
    )
    assert prop(matrix, "wakeup-source") is True
    assert re.search(r"zmk,kscan = &kscan0;", dts(image))
    # col2row: the column drives the anode, the cathode (pin 1) faces the row
    for i in range(PINMAP["matrix"]["rows"] * PINMAP["matrix"]["cols"]):
        r, col = divmod(i, PINMAP["matrix"]["cols"])
        assert (N.net(f"SW{i + 1}", 1), N.net(f"D{i + 1}", 1)) == (
            f"COL{col}",
            f"ROW{r}",
        )
    for i, p in enumerate(PINMAP["matrix"]["row_pins"]):
        assert N.net(U, PADS[p]) == f"ROW{i}"
    for i, p in enumerate(PINMAP["matrix"]["col_pins"]):
        assert N.net(U, PADS[p]) == f"COL{i}"


@pytest.mark.parametrize("image", FIRMWARE)
def test_battery_divider_and_adc_gain(image):
    sense = PINMAP["signals"]["VBAT_SENSE"]
    vbatt = node(image, r"vbatt: vbatt")
    assert prop(vbatt, "compatible") == '"e-sp9,nano-battery"'
    assert cells(prop(vbatt, "io-channels")) == [["&adc", sense["ain"]]]
    out, full = (
        cells(prop(vbatt, "output-ohms"))[0][0],
        cells(prop(vbatt, "full-ohms"))[0][0],
    )
    assert (out, full) == (150_000, 2_350_000)
    assert (
        N.comps[sense["bottom_ref"]]["value"] == "150k" and out == sense["bottom_ohms"]
    )
    assert (
        N.comps[sense["top_ref"]]["value"] == "2.2M" and full - out == sense["top_ohms"]
    )
    assert (
        N.net(U, PADS[sense["pin"]]) == "VBAT_SENSE"
        and PINMAP["ain"][sense["pin"]] == sense["ain"]
    )
    assert "zmk,battery = &vbatt;" in dts(image)

    adc = node(image, r"adc: adc@40007000")
    channel = node(image, rf"channel@{sense['ain']:x}")
    assert prop(adc, "status") == '"okay"'
    assert prop(channel, "zephyr,gain") == '"ADC_GAIN_1"'
    assert prop(channel, "zephyr,reference") == '"ADC_REF_INTERNAL"'
    assert cells(prop(channel, "zephyr,acquisition-time")) == [
        [(1 << 14) | 40]
    ]  # 40 us
    assert cells(prop(channel, "zephyr,input-positive")) == [
        [sense["ain"] + 1]
    ]  # NRF_SAADC_AINn
    assert cells(prop(channel, "zephyr,resolution")) == [[12]]
    assert cells(prop(channel, "zephyr,oversampling")) == [[4]]

    # 0.6 V reference, gain 1: the input range holds the divider at 4.23 V,
    # and one count is about 2.3 mV of battery voltage instead of 13.8 mV.
    assert 4.23 * out / full < 0.6
    assert round(0.6 / 4096 * full / out * 1e3, 2) == 2.29
    cfg = config(image)
    assert cfg["CONFIG_NANO_BATTERY"] == "y"
    assert (
        cfg.get("CONFIG_ZMK_BATTERY_VOLTAGE_DIVIDER", "n") == "n"
    )  # not ZMK's 1/6 driver


@pytest.mark.parametrize("image", IMAGES)
def test_power_fail_comparator(image):
    cfg = config(image)
    threshold = int(cfg["CONFIG_NANO_POF_THRESHOLD_MV"])
    assert (
        cfg["CONFIG_NANO_POF"]
        == cfg["CONFIG_POWEROFF"]
        == cfg["CONFIG_NRFX_POWER"]
        == "y"
    )
    assert 2100 <= threshold <= 2300 and threshold % 100 == 0
    # the -5 % tolerance still warns above the 1.70 V operating limit
    assert threshold * 0.95 > 1700
    # the bootloader enables the same threshold (POFCON.THRESHOLD V22 = 2.2 V)
    code = re.search(
        r"#define NANO_POF_THRESHOLD POWER_POFCON_THRESHOLD_V(\d\d)", BOARD_H
    )[1]
    assert int(code) * 100 == threshold


# Which images name themselves a USB device (README.md, USB と右手側). The right
# half only charges from USB; its logging image is the exception, for the log.
# settings_reset is copied to both halves and needs no USB.
USB_DEVICE = {
    "nano_left": True,
    "nano_left-logging": True,
    "nano_right": False,
    "nano_right-logging": True,
    "settings_reset": False,
}


def usb_descriptors(image):
    """Device descriptors with ZMK's VID and PID in the UF2, each with the 9
    bytes that follow it (the configuration descriptor in Zephyr's layout)."""
    data = (ROOT / "firmware" / "dist" / f"{image}.uf2").read_bytes()
    blocks = [data[o : o + 512] for o in range(0, len(data), 512)]
    start = min(int.from_bytes(b[12:16], "little") for b in blocks)
    flat = bytearray()
    for b in blocks:
        address, size = (
            int.from_bytes(b[12:16], "little"),
            int.from_bytes(b[16:20], "little"),
        )
        flat[address - start : address - start + size] = b[32 : 32 + size]
    # bLength 18, type 1, bcdUSB, class, subclass, protocol, bMaxPacketSize0, VID 0x1D50, PID 0x615E
    device = re.compile(rb"\x12\x01.....[\x08\x10\x20\x40]\x50\x1d\x5e\x61", re.DOTALL)
    return [
        bytes(flat[m.end() + 6 : m.end() + 15]) for m in device.finditer(bytes(flat))
    ]


def test_usb_device_list_covers_every_image():
    assert set(USB_DEVICE) == set(IMAGES)
    assert [i for i, on in USB_DEVICE.items() if on and "right" in i] == [
        "nano_right-logging"
    ]


@pytest.mark.parametrize("image", IMAGES)
def test_usb_device_per_image(image):
    enumerates = USB_DEVICE[image]
    cfg = config(image)
    symbols, sources = linked(image)
    # generated Kconfig: the device stack, and ZMK's HID keyboard on the left
    assert (cfg.get("CONFIG_USB_DEVICE_STACK", "n") == "y") == enumerates
    assert (cfg.get("CONFIG_ZMK_USB", "n") == "y") == (enumerates and "left" in image)
    # link map: ZMK's app/src/usb.c calls usb_enable() at boot;
    # without the stack neither is in the image
    assert (symbols["usb_enable"] is not None) == enumerates
    assert (("zmk", "src/usb.c") in sources) == enumerates
    # the image itself: ZMK's device descriptor, then bMaxPower 0x32 (100 mA)
    descriptors = usb_descriptors(image)
    if enumerates:
        assert int(cfg["CONFIG_USB_MAX_POWER"]) == 50  # units of 2 mA
        assert len(descriptors) == 1
        config_descriptor = descriptors[0]
        assert config_descriptor[:2] == b"\x09\x02" and config_descriptor[8] == 0x32
        assert sum(c.usb_input().values()) < 100e-3
    else:
        assert "CONFIG_USB_MAX_POWER" not in cfg and descriptors == []


@pytest.mark.parametrize("image", IMAGES)
def test_crystal_accuracy(image):
    cfg = config(image)
    assert cfg["CONFIG_CLOCK_CONTROL_NRF_K32SRC_XTAL"] == "y"
    assert (
        cfg[f"CONFIG_CLOCK_CONTROL_NRF_K32SRC_{c.K32_PPM}PPM"] == "y"
        and c.K32_PPM == 150
    )


@pytest.mark.parametrize("image", FIRMWARE)
def test_hall_sensor_has_no_gpio(image):
    """Closing the case cuts the power; the firmware sees it only as the POF warning."""
    for net in ("/power/HALL_OUT", "/power/EN_HALL", "/power/EN"):
        assert not any(ref == U for ref, _ in N.on(net)), net
    assert {ref for ref, _ in N.on("/power/HALL_OUT")} == {"U5", "R8"}
    matrix = set(PINMAP["matrix"]["row_pins"] + PINMAP["matrix"]["col_pins"])
    used = {
        pin(cell)
        for cell in cells(" ".join(re.findall(r"<\s*&gpio[01] [^>]*>", dts(image))))
    }
    assert used == matrix
    assert config(image)["CONFIG_NANO_POF"] == "y"


@pytest.mark.parametrize("image", IMAGES)
def test_regulator_flash_and_debug_port(image):
    cfg = config(image)
    assert (
        prop(node(image, r"reg1: regulator@40000578"), "regulator-initial-mode")
        == "< 0x1 >"
    )
    assert cfg["CONFIG_FLASH_LOAD_OFFSET"] == "0x26000"
    assert (
        int(cfg["CONFIG_FLASH_LOAD_OFFSET"], 16)
        + int(cfg["CONFIG_FLASH_LOAD_SIZE"], 16)
        == 0xEA000
    )
    assert cfg["CONFIG_BUILD_OUTPUT_UF2_FAMILY_ID"] == "0xada52840"
    assert (
        "209, 0xada52840,"
        in (ROOT / "firmware/bootloader/nano/pinconfig.c").read_text()
    )
    # SystemInit copies UICR.APPROTECT into APPROTECT.DISABLE (build code Fxx)
    assert cfg["CONFIG_NRF_APPROTECT_USE_UICR"] == "y"
    assert cfg.get("CONFIG_NRF_APPROTECT_LOCK", "n") == "n"
    # GPREGRET2 carries the power-fail mark and nothing in Zephyr retains it
    assert "retention" not in node(image, r"gpregret2: gpregret2@40000520")


def test_settings_reset_image():
    cfg = config("settings_reset")
    assert cfg["CONFIG_ZMK_SETTINGS_RESET_ON_START"] == "y"
    assert cfg["CONFIG_ZMK_BLE"] == "n"
    # erases the settings without USB, so the same image suits either half
    assert (
        cfg.get("CONFIG_ZMK_USB", "n") == cfg.get("CONFIG_USB_DEVICE_STACK", "n") == "n"
    )
    _, sources = linked("settings_reset")
    assert ("zmk", "src/settings/reset_settings_on_start.c") in sources


@pytest.mark.parametrize("image", ("nano_left-logging", "nano_right-logging"))
def test_logging_images(image):
    cfg = config(image)
    assert cfg["CONFIG_ZMK_USB_LOGGING"] == cfg["CONFIG_USB_DEVICE_STACK"] == "y"


def test_record_matches_a_local_build():
    built = ROOT / ".scratch" / "out" / "record"
    if not built.exists():
        pytest.skip("no local build")
    for path in sorted(RECORD.iterdir()):
        assert (built / path.name).read_text() == path.read_text(), path.name
