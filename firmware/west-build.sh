#!/bin/sh
# SPDX-License-Identifier: MIT
# Runs inside the ZMK build container. See firmware/build.sh.
set -eu

ZMK_REV="603bc3c75759ae59ead26d7e772f91157833a2e8"
MODULE=/work/firmware
WS=/work/ws
OUT=/work/out

git config --global --add safe.directory '*'
if [ ! -d "$WS/zmk/.git" ]; then
    git init -q "$WS/zmk"
    git -C "$WS/zmk" remote add origin https://github.com/zmkfirmware/zmk.git
fi
cd "$WS/zmk"
if [ "$(git rev-parse -q --verify HEAD 2>/dev/null || true)" != "$ZMK_REV" ]; then
    git fetch -q --depth 1 origin "$ZMK_REV"
    git checkout -q --detach FETCH_HEAD
fi
[ -d .west ] || west init -l app
west update --fetch-opt=--filter=tree:0
west zephyr-export

mkdir -p "$OUT/record"
projects=$(west list -f "{name}" | grep -v "^manifest$")
# shellcheck disable=SC2086
west list -f "{name} {sha}" $projects >"$OUT/west-revisions.txt"
if ! diff -u "$MODULE/west.lock" "$OUT/west-revisions.txt"; then
    echo "west revisions differ from firmware/west.lock" >&2
    [ "${NANO_ALLOW_UNPINNED:-0}" = 1 ] || exit 1
fi

# name, board, extra west arguments (snippet), extra CMake arguments
build() {
    name=$1 board=$2 west_args=$3 cmake_args=$4
    # shellcheck disable=SC2086
    west build -p -s app -d "$WS/build/$name" -b "$board" $west_args -- \
        -DZMK_EXTRA_MODULES="$MODULE" $cmake_args
    cp "$WS/build/$name/zephyr/zmk.uf2" "$OUT/$name.uf2"
    cp "$WS/build/$name/zephyr/zephyr.dts" "$OUT/record/$name.dts"
    cp "$WS/build/$name/zephyr/.config" "$OUT/record/$name.config"
}

build nano_left nano_left//zmk "" ""
build nano_right nano_right//zmk "" ""
# One image for both halves: the board is the same, and the image only
# erases the settings partition. It does not use USB (settings_reset.conf).
build settings_reset nano_left//zmk "" "-DSHIELD=settings_reset -DEXTRA_CONF_FILE=$MODULE/settings_reset.conf"
# For the bring-up day: the same firmware that also logs over USB. The right
# half's logging image is the one right-half image that enumerates.
build nano_left-logging nano_left//zmk "-S zmk-usb-logging" "-DEXTRA_CONF_FILE=$MODULE/logging.conf"
build nano_right-logging nano_right//zmk "-S zmk-usb-logging" "-DEXTRA_CONF_FILE=$MODULE/logging.conf"

# The key scenarios (keysim/scenarios.txt) through ZMK's own keymap code,
# compiled for this host with nano_left's devicetree and Kconfig: what each
# key sends, event by event. tests/test_keysim.py compares the trace with the
# model in tests/zmk_model.py.
sh "$MODULE/keysim/build-keysim.sh" "$WS/zmk" "$WS/build/nano_left" "$WS/keysim/keysim"
"$WS/keysim/keysim" "$MODULE/keysim/scenarios.txt" >"$OUT/record/keysim.txt"

# Which projects' code each image holds, from the link map and the compiler's
# dependency lists, with their license files (tools/components.py). Nested
# west projects come first. hal_nordic's MDK files are Apache-2.0, which
# hal_nordic does not ship; Zephyr's LICENSE is that text.
CC_PATH=$(sed -n 's/^CMAKE_C_COMPILER:[A-Z]*=//p' "$WS/build/nano_left/CMakeCache.txt")
SDK=$(cd "$(dirname "$CC_PATH")/.." && pwd)
{
    echo "nano $MODULE"
    west list -f "{abspath} {name}" | grep -v ' manifest$' | awk '{ print length($1), $2, $1 }' |
        sort -k1,1nr -k2,2 | cut -d' ' -f2- |
        sed "s|^hal_nordic .*|& - $WS/zmk/zephyr/LICENSE=Apache-2.0.txt|"
    echo "zmk $WS/zmk/app $WS/zmk"
    echo "zephyr $WS/build $WS/zmk/zephyr"
    echo "zephyr-sdk-picolibc $SDK/picolibc $SDK/share/licenses/picolibc"
    echo "zephyr-sdk-gcc $SDK/lib/gcc $SDK/share/licenses/gcc"
} >"$WS/projects.txt"
rm -rf "$OUT/licenses/zmk"
# The listener symbols record the order ZMK hands an event to its listeners:
# a key press to hold-tap, then combos, then the keymap; a key code to
# hold-tap, combos, then hid_listener (tests/test_keymap_dts.py and
# tests/test_keysim.py).
LISTENERS=zmk_event_sub_behavior_hold_tapzmk_keycode_state_changed,zmk_event_sub_behavior_hold_tapzmk_position_state_changed
LISTENERS=$LISTENERS,zmk_event_sub_combozmk_keycode_state_changed,zmk_event_sub_combozmk_position_state_changed
LISTENERS=$LISTENERS,zmk_event_sub_conditional_layerzmk_layer_state_changed
LISTENERS=$LISTENERS,zmk_event_sub_hid_listenerzmk_keycode_state_changed,zmk_event_sub_keymapzmk_position_state_changed
python3 "$MODULE/tools/components.py" zmk "$WS/projects.txt" "$OUT" --symbols "usb_enable,$LISTENERS" \
    nano_left="$WS/build/nano_left" nano_right="$WS/build/nano_right" \
    settings_reset="$WS/build/settings_reset" nano_left-logging="$WS/build/nano_left-logging" \
    nano_right-logging="$WS/build/nano_right-logging"
