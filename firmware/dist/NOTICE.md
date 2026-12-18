# 書き込むイメージのライセンス

このフォルダの hex と UF2 には、下の表のソフトウェアが入っています。どれが入っているかは、ビルドの記録から決めました。リンクマップで残ったオブジェクト、そのソースとコンパイラーが読んだヘッダー、リンクのあとに合わせた hex の 3 つです（[components.py](../tools/components.py)）。イメージごとの一覧は [record/](../record) の `.components` と `.linked` にあります。

ライセンスの原文は固定したソースからそのまま写して [licenses/](licenses) に置きました。ソースの最上位のライセンスのファイルが、あるファイルの著作権の表示か SPDX の識別子を含まないときは、そのファイルの冒頭のコメントをそのまま `HEADERS.txt` に写しています。Apache-2.0 の部品は、ソースの最上位に NOTICE のファイルがあるかも確かめました。

| 略号 | イメージ |
| --- | --- |
| H | `nano_bootloader-0.9.2_s140_6.1.1.hex`。SWD で書く |
| U | `update-nano_bootloader-0.9.2_nosd.uf2`。ブートローダーの更新用。MBR のブロックも入っている |
| L | `nano_left.uf2` |
| R | `nano_right.uf2` |
| S | `settings_reset.uf2` |
| LL | `nano_left-logging.uf2` |
| RL | `nano_right-logging.uf2` |

## ブートローダー

| 部品 | 固定したもの | イメージ | ライセンス | 原文 | NOTICE |
| --- | --- | --- | --- | --- | --- |
| [Adafruit nRF52 Bootloader](https://github.com/adafruit/Adafruit_nRF52_Bootloader) | 0.9.2（`eefbe6b`）に [patches](../bootloader/patches) を当てたもの | H U | MIT | [LICENSE](licenses/bootloader/adafruit-bootloader/LICENSE)、[src/usb/uf2/LICENSE](licenses/bootloader/adafruit-bootloader/src/usb/uf2/LICENSE)、[HEADERS.txt](licenses/bootloader/adafruit-bootloader/HEADERS.txt) | — |
| [TinyUSB](https://github.com/hathach/tinyusb) | `9775e76`（ブートローダーのサブモジュール） | H U | MIT | [LICENSE](licenses/bootloader/tinyusb/LICENSE)、[HEADERS.txt](licenses/bootloader/tinyusb/HEADERS.txt) | — |
| [nrfx](https://github.com/NordicSemiconductor/nrfx) と Nordic MDK | 2.0.0（`7a4c9d9`、ブートローダーのサブモジュール） | H U | BSD-3-Clause。MDK の起動と初期化のファイルは Arm の Apache-2.0 | [LICENSE](licenses/bootloader/nrfx/LICENSE)、[LICENSE-2.0.txt](licenses/bootloader/nrfx/LICENSE-2.0.txt)、[HEADERS.txt](licenses/bootloader/nrfx/HEADERS.txt) | なし |
| nRF5 SDK の一部（ブートローダーの `lib/sdk`） | `eefbe6b` に含まれるもの | H U | Nordic の 5 条項のライセンス（各ファイルの冒頭） | [HEADERS.txt](licenses/bootloader/nordic-sdk/HEADERS.txt) | — |
| nRF5 SDK 11 の一部（ブートローダーの `lib/sdk11`） | `eefbe6b` に含まれるもの | H U | 各ファイルの冒頭の Nordic の表示。「NORDIC SEMICONDUCTOR STANDARD SOFTWARE LICENSE AGREEMENT」を指すが、その本文は固定したソースにない | [HEADERS.txt](licenses/bootloader/nordic-sdk11/HEADERS.txt) | — |
| CMSIS のヘッダー（ブートローダーの `src/cmsis`） | V4.30、`eefbe6b` に含まれるもの | H U | BSD-3-Clause（各ファイルの冒頭） | [HEADERS.txt](licenses/bootloader/cmsis/HEADERS.txt) | — |
| SoftDevice S140 と、その hex に入った MBR | 6.1.1、`eefbe6b` に含まれる hex とヘッダー | H U | Nordic の 5 条項のライセンス | [s140_nrf52_6.1.1_license-agreement.txt](licenses/bootloader/softdevice-s140/s140_nrf52_6.1.1_license-agreement.txt)、[HEADERS.txt](licenses/bootloader/softdevice-s140/HEADERS.txt) | — |
| MBR | 2.4.1、`eefbe6b` に含まれる hex | U | Nordic の 5 条項のライセンス | [mbr_nrf52_2.4.1_licence-agreement.txt](licenses/bootloader/mbr/mbr_nrf52_2.4.1_licence-agreement.txt) | — |
| Arm GNU Toolchain のライブラリー（newlib-nano の libc、libgcc、起動のオブジェクト） | 12.3.Rel1 | H U | newlib の各ライセンス、GPL-3.0 と GCC Runtime Library Exception ほか | [license.txt](licenses/bootloader/arm-gnu-toolchain/license.txt)、[HEADERS.txt](licenses/bootloader/arm-gnu-toolchain/HEADERS.txt) | — |
| このリポジトリのボード定義（[bootloader/nano](../bootloader/nano)） | このコミット | H U | MIT | [LICENSE](licenses/bootloader/nano/LICENSE) | — |

SoftDevice と MBR は、ブートローダーのリポジトリが配布する hex をそのまま含みます。H には SoftDevice の hex（0x0〜0x26000、先頭の 0x1000 は MBR）が、U には MBR の hex（0x0〜0xB00）が入ります。U の MBR のブロックは、ブートローダーが受け取っても書きません。Nordic のライセンスは、Nordic の IC に組み込む場合を除き、バイナリを再配布するときにライセンスの文を添えることを求めます。Nordic の IC 以外で使うことと、逆アセンブルなどの解析も禁じています。

## ZMK

| 部品 | 固定したもの | イメージ | ライセンス | 原文 | NOTICE |
| --- | --- | --- | --- | --- | --- |
| [ZMK](https://github.com/zmkfirmware/zmk) | `603bc3c` | L R S LL RL | MIT | [LICENSE](licenses/zmk/zmk/LICENSE)、[HEADERS.txt](licenses/zmk/zmk/HEADERS.txt) | — |
| [Zephyr](https://github.com/zephyrproject-rtos/zephyr) と、ビルドが生成したファイル | `10ba6d0` | L R S LL RL | Apache-2.0。一部のファイルは BSD-3-Clause か CC0-1.0 | [LICENSE](licenses/zmk/zephyr/LICENSE)、[HEADERS.txt](licenses/zmk/zephyr/HEADERS.txt) | なし |
| hal_nordic（nrfx と MDK） | `37ca068` | L R S LL RL | BSD-3-Clause。MDK の一部のファイルは Apache-2.0。hal_nordic はその原文を含まないので、Zephyr の LICENSE（同じ Apache License 2.0）を写した | [Apache-2.0.txt](licenses/zmk/hal_nordic/Apache-2.0.txt)、[HEADERS.txt](licenses/zmk/hal_nordic/HEADERS.txt) | なし |
| Mbed TLS | `4952e13` | L R LL RL | Apache-2.0 OR GPL-2.0-or-later。Apache-2.0 を選ぶ | [LICENSE](licenses/zmk/mbedtls/LICENSE) | なし |
| CMSIS（Zephyr のモジュール。ヘッダーだけ） | `d1b8b20` | L R S LL RL | Apache-2.0 | [LICENSE.txt](licenses/zmk/cmsis/LICENSE.txt) | なし |
| picolibc（Zephyr SDK に含まれるもの） | Zephyr SDK 0.16.9 | L R S LL RL | BSD-3-Clause ほか、COPYING.picolibc の各ライセンス | [COPYING.GPL2](licenses/zmk/zephyr-sdk-picolibc/COPYING.GPL2)、[COPYING.NEWLIB](licenses/zmk/zephyr-sdk-picolibc/COPYING.NEWLIB)、[COPYING.picolibc](licenses/zmk/zephyr-sdk-picolibc/COPYING.picolibc)、[HEADERS.txt](licenses/zmk/zephyr-sdk-picolibc/HEADERS.txt) | — |
| libgcc（Zephyr SDK に含まれるもの） | Zephyr SDK 0.16.9（GCC 12.2.0） | L R S LL RL | GPL-3.0 と GCC Runtime Library Exception | [COPYING](licenses/zmk/zephyr-sdk-gcc/COPYING)、[COPYING.LIB](licenses/zmk/zephyr-sdk-gcc/COPYING.LIB)、[COPYING.RUNTIME](licenses/zmk/zephyr-sdk-gcc/COPYING.RUNTIME)、[COPYING3](licenses/zmk/zephyr-sdk-gcc/COPYING3)、[COPYING3.LIB](licenses/zmk/zephyr-sdk-gcc/COPYING3.LIB)、[HEADERS.txt](licenses/zmk/zephyr-sdk-gcc/HEADERS.txt) | — |
| このリポジトリの [firmware/](..) | このコミット | L R S LL RL | MIT | [LICENSE](licenses/zmk/nano/LICENSE) | — |

Zephyr のモジュールは [west.lock](../west.lock) で固定しています。表にないモジュールは、取得はしてもイメージにコードが入っていません。
