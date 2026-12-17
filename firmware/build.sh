#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the left (central) and right (peripheral) ZMK firmware in Docker.
# Run from the repository root: sh firmware/build.sh
set -eu

IMAGE="zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5"
WORK="${NANO_ZMK_WORK:-.scratch/zmk}"

mkdir -p "$WORK"
docker run --rm \
    -e NANO_ALLOW_UNPINNED="${NANO_ALLOW_UNPINNED:-0}" \
    -v "$PWD/firmware:/work/firmware:ro" \
    -v "$PWD/$WORK:/work/ws" \
    "$IMAGE" sh /work/firmware/west-build.sh
