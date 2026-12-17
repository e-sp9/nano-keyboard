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
# erases the settings partition.
build settings_reset nano_left//zmk "" "-DSHIELD=settings_reset"
# For the bring-up day: the same firmware that also logs over USB.
build nano_left-logging nano_left//zmk "-S zmk-usb-logging" "-DEXTRA_CONF_FILE=$MODULE/logging.conf"
build nano_right-logging nano_right//zmk "-S zmk-usb-logging" "-DEXTRA_CONF_FILE=$MODULE/logging.conf"
