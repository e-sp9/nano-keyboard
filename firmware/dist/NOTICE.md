# 書き込むイメージのライセンス

このフォルダのイメージは、次のソフトウェアから作りました。

| ソフトウェア | 含まれるイメージ | ライセンス |
| --- | --- | --- |
| [ZMK](https://github.com/zmkfirmware/zmk) と、このリポジトリの [firmware/](..) | UF2 の 5 つ | MIT |
| [Zephyr](https://github.com/zephyrproject-rtos/zephyr) と、[west.lock](../west.lock) のモジュール | 同じ | Apache-2.0 ほか、各モジュールのライセンス |
| [Adafruit nRF52 Bootloader](https://github.com/adafruit/Adafruit_nRF52_Bootloader) 0.9.2 | ブートローダーの hex と更新用の UF2 | MIT |
| Nordic Semiconductor の SoftDevice S140 6.1.1 と MBR 2.4.1 | ブートローダーの hex | 下の Nordic の 5 条項のライセンス |

SoftDevice と MBR は、ブートローダーのリポジトリが配布する hex をそのまま含みます。Nordic のライセンスは、Nordic の IC に組み込む場合を除き、バイナリを再配布するときに次の文を添えることを求めるものです。Nordic の IC 以外で使うことと、逆アセンブルなどの解析も禁じています。下は SoftDevice の文で、MBR の文は著作権の年が 2007 - 2019 である点だけが違います。

```text
Copyright (c) 2007 - 2018, Nordic Semiconductor ASA
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form, except as embedded into a Nordic
   Semiconductor ASA integrated circuit in a product or a software update for
   such product, must reproduce the above copyright notice, this list of
   conditions and the following disclaimer in the documentation and/or other
   materials provided with the distribution.

3. Neither the name of Nordic Semiconductor ASA nor the names of its
   contributors may be used to endorse or promote products derived from this
   software without specific prior written permission.

4. This software, with or without modification, must only be used with a
   Nordic Semiconductor ASA integrated circuit.

5. Any software provided in binary form under this license must not be reverse
   engineered, decompiled, modified and/or disassembled.

THIS SOFTWARE IS PROVIDED BY NORDIC SEMICONDUCTOR ASA "AS IS" AND ANY EXPRESS
OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES
OF MERCHANTABILITY, NONINFRINGEMENT, AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL NORDIC SEMICONDUCTOR ASA OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE
GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION)
HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT
OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```
