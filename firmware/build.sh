#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the ZMK firmware in Docker. Run from the repository root:
#
#   sh firmware/build.sh            # build
#   sh firmware/build.sh record     # build, then copy into the repository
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
case "${1:-}" in
"" | record) ;;
*)
    echo "unknown step: $1" >&2
    exit 1
    ;;
esac

OUT="$WORK/out/firmware"
rm -rf "$OUT"
mkdir -p "$WORK/zmk" "$OUT"
docker run --rm \
    -e NANO_ALLOW_UNPINNED="${NANO_ALLOW_UNPINNED:-0}" \
    -v "$PWD/firmware:/work/firmware:ro" \
    -v "$WORK/zmk:/work/ws" \
    -v "$OUT:/work/out" \
    "$IMAGE" sh /work/firmware/west-build.sh

(cd "$OUT" && shasum -a 256 ./*.uf2 | sed 's|\./||' >SHA256SUMS)
cat "$OUT/SHA256SUMS"

if [ "${1:-}" = record ]; then
    rm -rf firmware/record firmware/dist/licenses
    rm -f firmware/dist/*.uf2
    mkdir -p firmware/dist firmware/record
    cp "$OUT"/*.uf2 "$OUT/SHA256SUMS" firmware/dist/
    cp "$OUT"/record/* firmware/record/
    cp -R "$OUT/licenses" firmware/dist/licenses
    echo "recorded in firmware/dist and firmware/record"
fi
