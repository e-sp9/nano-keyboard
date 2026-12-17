#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the Adafruit nRF52 Bootloader for the nano board. Runs inside the
# build container; see firmware/build.sh. Every run starts from a clean build
# directory, and a new work folder starts from a fresh clone.
set -eu

BL_REPO=https://github.com/adafruit/Adafruit_nRF52_Bootloader.git
BL_REV=eefbe6bda98b80cb296e2f1bb1c982d58fe4c12d # tag 0.9.2
BL_VERSION=0.9.2
# Arm GNU Toolchain 12.3.Rel1, the release the bootloader's CI uses.
TC_BASE=https://developer.arm.com/-/media/Files/downloads/gnu/12.3.rel1/binrel
case "$(uname -m)" in
aarch64 | arm64)
    TC_FILE=arm-gnu-toolchain-12.3.rel1-aarch64-arm-none-eabi.tar.xz
    TC_SHA256=14c0487d5753f6071d24e568881f7c7e67f80dd83165dec5164b3731394af431
    ;;
x86_64)
    TC_FILE=arm-gnu-toolchain-12.3.rel1-x86_64-arm-none-eabi.tar.xz
    TC_SHA256=12a2815644318ebcceaf84beabb665d0924b6e79e21048452c5331a56332b309
    ;;
*)
    echo "unsupported host $(uname -m)" >&2
    exit 1
    ;;
esac
# Used by the bootloader's hexmerge.py and by uicr.py; a pure-Python wheel
# imports straight from the file.
INTELHEX_URL=https://files.pythonhosted.org/packages/97/78/79461288da2b13ed0a13deb65c4ad1428acb674b95278fa9abf1cefe62a2/intelhex-2.3.0-py2.py3-none-any.whl
INTELHEX_SHA256=87cc5225657524ec6361354be928adfd56bcf2a3dcc646c40f8f094c39c07db4

MODULE=/work/firmware
WS=/work/ws
OUT=/work/out
SRC="$WS/src"
TC="$WS/toolchain"

git config --global --add safe.directory '*'
mkdir -p "$WS/dl" "$OUT"

# The image has neither curl nor pip: download with Python and check SHA-256.
fetch() {
    [ -f "$2" ] || python3 -c 'import sys, urllib.request; urllib.request.urlretrieve(sys.argv[1], sys.argv[2])' "$1" "$2.part"
    [ -f "$2" ] || mv "$2.part" "$2"
    echo "$3  $2" | sha256sum -c -
}

INTELHEX="$WS/dl/$(basename "$INTELHEX_URL")"
fetch "$INTELHEX_URL" "$INTELHEX" "$INTELHEX_SHA256"
export PYTHONPATH="$INTELHEX"

if [ ! -x "$TC/bin/arm-none-eabi-gcc" ]; then
    fetch "$TC_BASE/$TC_FILE" "$WS/dl/$TC_FILE" "$TC_SHA256"
    rm -rf "$TC" "$TC.tmp" && mkdir -p "$TC.tmp"
    # The image has no xz; Python reads .tar.xz with the standard library.
    python3 -c 'import sys, tarfile; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter="tar")' \
        "$WS/dl/$TC_FILE" "$TC.tmp"
    mv "$TC.tmp"/* "$TC"
    rmdir "$TC.tmp"
fi

if [ ! -d "$SRC/.git" ]; then
    git init -q "$SRC"
    git -C "$SRC" remote add origin "$BL_REPO"
fi
cd "$SRC"
if [ "$(git rev-parse -q --verify HEAD 2>/dev/null || true)" != "$BL_REV" ]; then
    git fetch -q --depth 1 origin "$BL_REV"
    git checkout -q --detach FETCH_HEAD
fi
git submodule update -q --init --depth 1 lib/nrfx lib/tinyusb lib/uf2
git submodule status

rm -rf src/boards/nano _build _bin
cp -R "$MODULE/bootloader/nano" src/boards/nano
dirty=$(git status --porcelain --ignore-submodules=none | grep -v '^?? src/boards/nano/$' || true)
if [ -n "$dirty" ]; then
    echo "bootloader source differs from $BL_REV:" >&2
    echo "$dirty" >&2
    exit 1
fi

# __DATE__ and __TIME__ go into INFO_UF2.TXT; pin them to the commit time.
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct)
export SOURCE_DATE_EPOCH
SUBMODULES=$(git submodule status | awk '{print $2 " (" substr($1, 1, 7) ")"}' | paste -s -d" " -)

NAME="nano_bootloader-$BL_VERSION"
BUILD=_build/build-nano
make BOARD=nano CROSS_COMPILE="$TC/bin/arm-none-eabi-" \
    GIT_VERSION="$BL_VERSION" GIT_SUBMODULE_VERSIONS="$SUBMODULES" \
    "$BUILD/$NAME.out" "$BUILD/${NAME}_nosd.hex" \
    "$BUILD/update-${NAME}_nosd.uf2" "$BUILD/${NAME}_s140_6.1.1.hex"

python3 "$MODULE/bootloader/uicr.py" "$BUILD/${NAME}_s140_6.1.1.hex" \
    "$OUT/${NAME}_s140_6.1.1.hex"
cp "$BUILD/update-${NAME}_nosd.uf2" "$OUT/"
"$TC/bin/arm-none-eabi-gcc" --version | head -1 >"$OUT/bootloader-toolchain.txt"
(cd "$OUT" && sha256sum "${NAME}_s140_6.1.1.hex" "update-${NAME}_nosd.uf2")
