#!/bin/sh
# SPDX-License-Identifier: MIT
# Runs inside the ZMK build container. See firmware/build.sh.
set -eu

ZMK_REV="603bc3c75759ae59ead26d7e772f91157833a2e8"
MODULE=/work/firmware
WS=/work/ws
OUT="$WS/out"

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

mkdir -p "$OUT"
projects=$(west list -f "{name}" | grep -v "^manifest$")
# shellcheck disable=SC2086
west list -f "{name} {sha}" $projects > "$OUT/west-revisions.txt"
if ! diff -u "$MODULE/west.lock" "$OUT/west-revisions.txt"; then
    echo "west revisions differ from firmware/west.lock" >&2
    [ "${NANO_ALLOW_UNPINNED:-0}" = 1 ] || exit 1
fi

for side in left right; do
    west build -p -s app -d "$WS/build/$side" -b "nano_$side//zmk" -- \
        -DZMK_EXTRA_MODULES="$MODULE"
    cp "$WS/build/$side/zephyr/zmk.uf2" "$OUT/nano_$side.uf2"
done
(cd "$OUT" && sha256sum nano_left.uf2 nano_right.uf2 | tee sha256.txt)
