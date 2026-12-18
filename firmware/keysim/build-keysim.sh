#!/bin/sh
# SPDX-License-Identifier: MIT
# Compile keysim (keysim.c) with the build host's gcc against the pinned ZMK
# sources and the devicetree and Kconfig of one ZMK build. Runs inside the
# build container from west-build.sh.
#
#   sh build-keysim.sh <zmk checkout> <west build folder> <output binary>
set -eu

ZMK=$1
BUILD=$2
OUT=$3
HERE=$(cd "$(dirname "$0")" && pwd)
MODULE=$(cd "$HERE/.." && pwd)
OBJ="$OUT.obj"
rm -rf "$OBJ"
mkdir -p "$OBJ"

GEN="$BUILD/zephyr/include/generated"
INC="-I$HERE/stub -I$ZMK/app/include -I$ZMK/zephyr/include -I$GEN"
CFLAGS="-std=gnu11 -O1 -g -Wall -Wno-unused-function -Wno-unused-variable -fno-strict-aliasing
 -include $GEN/zephyr/autoconf.h"

# ZMK's sources, unchanged. The order is the firmware's link order for the
# event listeners: hold-tap, combos, conditional layers, hid_listener, keymap
# (record/nano_left.linked).
SOURCES="app/src/behaviors/behavior_hold_tap.c app/src/combo.c app/src/conditional_layer.c
 app/src/hid_listener.c app/src/keymap.c app/src/event_manager.c
 app/src/events/position_state_changed.c app/src/events/keycode_state_changed.c
 app/src/events/layer_state_changed.c app/src/hid.c app/src/behaviors/behavior_key_press.c
 app/src/behaviors/behavior_mod_morph.c app/src/behaviors/behavior_momentary_layer.c
 app/src/behaviors/behavior_toggle_layer.c app/src/behaviors/behavior_transparent.c
 app/src/behaviors/behavior_none.c"
OBJS=""
for f in $SOURCES; do
    o="$OBJ/$(basename "$f" .c).o"
    # shellcheck disable=SC2086
    gcc $CFLAGS $INC -c "$ZMK/$f" -o "$o"
    OBJS="$OBJS $o"
done
for f in "$MODULE/src/behavior_unshifted_tap.c" "$HERE/keysim.c"; do
    o="$OBJ/$(basename "$f" .c).o"
    # shellcheck disable=SC2086
    gcc $CFLAGS $INC -c "$f" -o "$o"
    OBJS="$OBJS $o"
done
# shellcheck disable=SC2086
gcc $OBJS -Wl,-T,"$HERE/keysim.ld" -o "$OUT"
