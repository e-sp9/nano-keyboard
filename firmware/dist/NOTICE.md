# 書き込むイメージのライセンス

`nano.uf2` と `nano-logging.uf2` には、下の表のソフトウェアが入っています。入っている部品は 2 つのイメージで同じです。何が入っているかはビルドの記録から決めました。リンクマップに残ったオブジェクトと、そのソースとコンパイラーが読んだヘッダーを数えています（[components.py](../tools/components.py)）。イメージごとの一覧は [record/](../record) の `.components` と `.linked` にあります。

ライセンスの原文は固定したソースからそのまま写し、[licenses/](licenses) に置きました。あるファイルの著作権の表示か SPDX の識別子が、ソースの最上位のライセンスのファイルに含まれないときは、そのファイルの冒頭のコメントを `HEADERS.txt` に写しています。Apache-2.0 の部品は、ソースの最上位に NOTICE のファイルがあるかも確かめました。

| 部品 | 固定したもの | ライセンス | 原文 | NOTICE |
| --- | --- | --- | --- | --- |
| [ZMK](https://github.com/zmkfirmware/zmk) | `603bc3c` | MIT | [LICENSE](licenses/zmk/LICENSE)、[HEADERS.txt](licenses/zmk/HEADERS.txt) | — |
| [Zephyr](https://github.com/zephyrproject-rtos/zephyr) と、ビルドが生成したファイル | `10ba6d0` | Apache-2.0。一部のファイルは BSD-3-Clause | [LICENSE](licenses/zephyr/LICENSE)、[HEADERS.txt](licenses/zephyr/HEADERS.txt) | なし |
| hal_rpi_pico（Raspberry Pi Pico SDK。2 段目のブートローダーを含む） | `7b57b24` | BSD-3-Clause | [LICENSE.TXT](licenses/hal_rpi_pico/LICENSE.TXT)、[HEADERS.txt](licenses/hal_rpi_pico/HEADERS.txt) | — |
| CMSIS（Zephyr のモジュール。ヘッダーだけ） | `d1b8b20` | Apache-2.0 | [LICENSE.txt](licenses/cmsis/LICENSE.txt) | なし |
| picolibc（Zephyr SDK に含まれるもの） | Zephyr SDK 0.16.9 | BSD-3-Clause ほか、COPYING.picolibc の各ライセンス | [COPYING.GPL2](licenses/zephyr-sdk-picolibc/COPYING.GPL2)、[COPYING.NEWLIB](licenses/zephyr-sdk-picolibc/COPYING.NEWLIB)、[COPYING.picolibc](licenses/zephyr-sdk-picolibc/COPYING.picolibc)、[HEADERS.txt](licenses/zephyr-sdk-picolibc/HEADERS.txt) | — |
| libgcc（Zephyr SDK に含まれるもの） | Zephyr SDK 0.16.9（GCC 12.2.0） | GPL-3.0 と GCC Runtime Library Exception | [COPYING](licenses/zephyr-sdk-gcc/COPYING)、[COPYING.LIB](licenses/zephyr-sdk-gcc/COPYING.LIB)、[COPYING.RUNTIME](licenses/zephyr-sdk-gcc/COPYING.RUNTIME)、[COPYING3](licenses/zephyr-sdk-gcc/COPYING3)、[COPYING3.LIB](licenses/zephyr-sdk-gcc/COPYING3.LIB)、[HEADERS.txt](licenses/zephyr-sdk-gcc/HEADERS.txt) | — |
| このリポジトリの [firmware/](..) | このコミット | MIT | [LICENSE](licenses/nano/LICENSE) | — |

Zephyr のモジュールは [west.lock](../west.lock) で固定しています。表にないモジュールは、取得はしてもイメージにコードが入っていません。初回の書き込みに使う USB のブートローダーは RP2040 のマスク ROM にあり、このリポジトリからは配っていません。
