#!/bin/sh
# SPDX-License-Identifier: MIT
# Build the Adafruit nRF52 Bootloader for the nano board. Runs inside the
# build container; see firmware/build.sh. Every run starts from a clean build
# directory, and a new work folder starts from a fresh clone. The pinned
# source gets the patches in bootloader/patches, and the power-fail
# simulation in bootloader/sim runs on the source before and after them.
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
# nrfx 2.0.0 links Apache-2.0 files from Arm (the MDK's startup and system
# files) but ships only its BSD license; the distributed images carry this text.
APACHE_URL=https://www.apache.org/licenses/LICENSE-2.0.txt
APACHE_SHA256=cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30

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
APACHE="$WS/dl/LICENSE-2.0.txt"
fetch "$APACHE_URL" "$APACHE" "$APACHE_SHA256"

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

# Undo the patches of an earlier run in this work folder; nothing else may
# differ from the pinned commit.
rm -rf src/boards/nano _build _bin
git checkout -q -- .
dirty=$(git status --porcelain --ignore-submodules=none || true)
if [ -n "$dirty" ]; then
    echo "bootloader source differs from $BL_REV:" >&2
    echo "$dirty" >&2
    exit 1
fi
cp -R "$MODULE/bootloader/nano" src/boards/nano

# The simulation is compiled from the pinned source and again after each
# patch, so that the record shows what each patch changes.
SIM="$WS/sim"
rm -rf "$SIM"
mkdir -p "$SIM"
sh "$MODULE/bootloader/sim/build-sim.sh" "$SRC" "$SIM/pof_sim-upstream"
SIMS="--sim upstream=$SIM/pof_sim-upstream"
for patch in "$MODULE"/bootloader/patches/*.patch; do
    git apply --whitespace=nowarn "$patch"
    n=$(basename "$patch" | cut -d- -f1)
    sh "$MODULE/bootloader/sim/build-sim.sh" "$SRC" "$SIM/pof_sim-$n"
    SIMS="$SIMS --sim $n=$SIM/pof_sim-$n"
done
git status --porcelain --ignore-submodules=none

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

# Copy a ZMK image over another and update the bootloader, with the supply
# falling below the power-fail threshold at each step in turn; start from
# settings pages that an erase or a write left half done. The ZMK images are
# the ones this work folder has just built, or else the recorded ones.
ZMK_UF2="$OUT"
[ -f "$OUT/nano_left.uf2" ] && [ -f "$OUT/nano_right.uf2" ] || ZMK_UF2="$MODULE/dist"
mkdir -p "$OUT/record"
# shellcheck disable=SC2086
python3 "$MODULE/bootloader/sim/pof_sim.py" "$SIM/work" "$OUT/${NAME}_s140_6.1.1.hex" \
    "$OUT/update-${NAME}_nosd.uf2" "$ZMK_UF2/nano_right.uf2" "$ZMK_UF2/nano_left.uf2" $SIMS \
    --source "$MODULE" "$MODULE"/bootloader/patches/*.patch "$MODULE"/bootloader/sim/*.[chs]* "$MODULE"/bootloader/sim/*.py \
    >"$OUT/record/bootloader-pof.txt"
sed -n '/^# source/,/^#$/p' "$OUT/record/bootloader-pof.txt"
# Which projects' code the two images hold, from the link map and the
# headers each object includes, with their license files
# (tools/components.py). The SoftDevice hex (with its MBR) goes into the SWD
# image after the link, and the MBR hex into the update UF2.
make -f Makefile -f "$MODULE/bootloader/deps.mk" BOARD=nano CROSS_COMPILE="$TC/bin/arm-none-eabi-" \
    GIT_VERSION="$BL_VERSION" GIT_SUBMODULE_VERSIONS="$SUBMODULES" NANO_DEPS="$BUILD/deps.txt" nano-deps
SD=$SRC/lib/softdevice/s140_nrf52_6.1.1
MBR=$SRC/lib/softdevice/mbr/hex
cat >"$WS/projects.txt" <<PROJECTS
tinyusb $SRC/lib/tinyusb
nrfx $SRC/lib/nrfx - $APACHE
uf2 $SRC/lib/uf2
nordic-sdk $SRC/lib/sdk
nordic-sdk11 $SRC/lib/sdk11
softdevice-s140 $SD - $SD/s140_nrf52_6.1.1_license-agreement.txt
mbr $MBR - $MBR/mbr_nrf52_2.4.1_licence-agreement.txt
cmsis $SRC/src/cmsis
nano $SRC/src/boards/nano $MODULE
adafruit-bootloader $SRC
arm-gnu-toolchain $TC
PROJECTS
rm -rf "$OUT/licenses/bootloader"
LINK="$BUILD/$NAME.out.map:$BUILD/deps.txt"
python3 "$MODULE/tools/components.py" bootloader "$WS/projects.txt" "$OUT" \
    "${NAME}_s140_6.1.1=$LINK" "update-${NAME}_nosd=$LINK" \
    --merged "${NAME}_s140_6.1.1=softdevice-s140:$SD/s140_nrf52_6.1.1_softdevice.hex" \
    --merged "update-${NAME}_nosd=mbr:$MBR/mbr_nrf52_2.4.1_mbr.hex"

"$TC/bin/arm-none-eabi-gcc" --version | head -1 >"$OUT/bootloader-toolchain.txt"
(cd "$OUT" && sha256sum "${NAME}_s140_6.1.1.hex" "update-${NAME}_nosd.uf2")
