#!/bin/sh
# SPDX-License-Identifier: MIT
# Compile the power-fail simulation (pof_sim.c) against a bootloader source
# tree with the build host's gcc. Runs inside the build container from
# bootloader/build-inner.sh; the tree must already hold src/boards/nano.
#
#   sh build-sim.sh <bootloader source> <output binary>
set -eu

SRC=$1
OUT=$2
HERE=$(cd "$(dirname "$0")" && pwd)
OBJ="$OUT.obj"
rm -rf "$OBJ"
mkdir -p "$OBJ"

SDK=$SRC/lib/sdk/components
SDK11=$SRC/lib/sdk11/components
SD=$SRC/lib/softdevice/s140_nrf52_6.1.1/s140_nrf52_6.1.1_API/include
INC="-I$HERE -I$SRC/src -I$SRC/src/boards -I$SRC/src/boards/nano -I$SRC/src/cmsis/include
 -I$SRC/src/usb -I$SRC/lib/tinyusb/src -I$SRC/lib/nrfx -I$SRC/lib/nrfx/mdk -I$SRC/lib/nrfx/hal
 -I$SRC/lib/nrfx/drivers/include -I$SRC/lib/nrfx/drivers/src
 -I$SDK11/libraries/bootloader_dfu/hci_transport -I$SDK11/libraries/bootloader_dfu
 -I$SDK11/drivers_nrf/pstorage -I$SDK11/ble/common -I$SDK11/ble/ble_services/ble_dfu
 -I$SDK11/ble/ble_services/ble_dis -I$SDK/libraries/timer -I$SDK/libraries/scheduler
 -I$SDK/libraries/crc16 -I$SDK/libraries/util -I$SDK/libraries/hci/config -I$SDK/libraries/uart
 -I$SDK/libraries/hci -I$SDK/drivers_nrf/delay -I$SD -I$SD/nrf52"
# The bootloader Makefile's definitions for nano (nRF52840, S140); the SVC
# wrappers of the SoftDevice headers become plain declarations.
DEFS="-DNRF52840_XXAA -DS140 -DSOFTDEVICE_PRESENT -DSVCALL_AS_NORMAL_FUNCTION
 -DDFU_APP_DATA_RESERVED=10*4096 -D__HEAP_SIZE=0 -DCONFIG_GPIO_AS_PINRESET
 -DCONFIG_NFCT_PINS_AS_GPIOS -DUF2_VERSION_BASE=\"sim\" -DUF2_VERSION=\"sim\"
 -DBLEDIS_FW_VERSION=\"sim\" -DMK_BOOTLOADER_VERSION=0"
# nrf.h leaves out the device headers when __unix is defined (a PC build).
CFLAGS="-std=gnu11 -O1 -g -U__unix -fshort-enums -fno-strict-aliasing -ffunction-sections
 -fdata-sections -w"

# The bootloader's own sources, as the bootloader builds them
# shellcheck disable=SC2086
for f in src/flash_nrf5x.c src/usb/msc_uf2.c src/usb/uf2/ghostfat.c src/dfu_init.c \
    lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c \
    lib/sdk/components/libraries/crc16/crc16.c; do
    gcc $CFLAGS $DEFS $INC -include "$HERE/sim.h" -c "$SRC/$f" -o "$OBJ/$(basename "$f" .c).o"
done
# bootloader.c and main.c, wrapped (sim_bootloader.c, sim_main.c)
# shellcheck disable=SC2086
for f in sim_bootloader sim_main; do
    gcc $CFLAGS $DEFS $INC -I"$SRC/src" -include "$HERE/sim.h" -c "$HERE/$f.c" -o "$OBJ/$f.o"
done
# shellcheck disable=SC2086
gcc $CFLAGS $DEFS $INC -c "$HERE/pof_sim.c" -o "$OBJ/pof_sim.o"
# shellcheck disable=SC2086
gcc $CFLAGS -c "$HERE/sim_stubs.c" -o "$OBJ/sim_stubs.o"
# bootloaderConfig (the CF2 block) sits at 0xFD800 in the bootloader's image.
gcc -no-pie -Wl,--gc-sections -Wl,--defsym=bootloaderConfig=0xFD800 "$OBJ"/*.o -o "$OUT"
