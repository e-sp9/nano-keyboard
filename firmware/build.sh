#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the bootloader and the ZMK firmware in Docker. Run from the
# repository root:
#
#   sh firmware/build.sh                 # ZMK, then the bootloader
#   sh firmware/build.sh zmk             # one step only
#   sh firmware/build.sh zmk bootloader record
#
# The bootloader step simulates a UF2 copy of the ZMK images (bootloader/sim);
# build ZMK first when its images change.
#
# Images, the generated devicetree and Kconfig, and SHA256SUMS go to
# $NANO_WORK/out (default .scratch/out). "record" copies them into
# firmware/dist and firmware/record, which the tests compare.
set -eu

IMAGE="zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5"
WORK="${NANO_WORK:-.scratch}"
case "$WORK" in
/*) ;;
*) WORK="$PWD/$WORK" ;;
esac
STEPS="${*:-zmk bootloader}"

run() {
    mkdir -p "$WORK/$1" "$WORK/out"
    docker run --rm \
        -e NANO_ALLOW_UNPINNED="${NANO_ALLOW_UNPINNED:-0}" \
        -v "$PWD/firmware:/work/firmware:ro" \
        -v "$WORK/$1:/work/ws" \
        -v "$WORK/out:/work/out" \
        "$IMAGE" sh "/work/firmware/$2"
}

for step in $STEPS; do
    case "$step" in
    bootloader) run bootloader bootloader/build-inner.sh ;;
    zmk) run zmk west-build.sh ;;
    record) ;;
    *)
        echo "unknown step: $step" >&2
        exit 1
        ;;
    esac
done

(cd "$WORK/out" && shasum -a 256 $(ls ./*.hex ./*.uf2 2>/dev/null | sed 's|^\./||' | sort) >SHA256SUMS)
cat "$WORK/out/SHA256SUMS"

case " $STEPS " in
*" record "*)
    mkdir -p firmware/dist firmware/record
    rm -f firmware/dist/*.hex firmware/dist/*.uf2
    cp "$WORK"/out/*.hex "$WORK"/out/*.uf2 "$WORK/out/SHA256SUMS" firmware/dist/
    cp "$WORK"/out/record/* firmware/record/
    # The license files of each kind of image this work folder has built.
    for kind in "$WORK"/out/licenses/*; do
        rm -rf "firmware/dist/licenses/$(basename "$kind")"
        mkdir -p firmware/dist/licenses
        cp -R "$kind" firmware/dist/licenses/
    done
    echo "recorded in firmware/dist and firmware/record"
    ;;
esac
