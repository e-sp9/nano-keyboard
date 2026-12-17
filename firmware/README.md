# nano のファームウェア（ZMK）とブートローダー

基板が届いた日に書き込んで打鍵を試すためのファイル一式です。書き込む手順と、実機で確かめる項目と合否は[書き込みと更新の手順](FLASHING.md)にあります。キーマップは仮で、3 つの案を[案の図](keymap/options.html)にまとめました。片田さんが選ぶまで、既定は案 A です。

どれも実機ではまだ動かしていません。ここに書いた結果は、ソースから 2 回ビルドして同じものができることと、生成されたデバイスツリー、設定、イメージを検査した結果です。

## 構成

| 場所 | 内容 |
| --- | --- |
| [dist/](dist) | 書き込むイメージと SHA-256。ブートローダーの hex 1 個と UF2 6 個 |
| [boards/e-sp9/nano](boards/e-sp9/nano) | `nano_left` と `nano_right` のボード定義。左右は同じ基板なので、端子の定義は 1 つ |
| [src/pof.c](src/pof.c) | 電源低下の警告で無線を止め、キーで起きるようにしてから System OFF に入る |
| [src/battery.c](src/battery.c) | 電池電圧の読み。ゲイン 1 で読み、丸めは最後に 1 回だけ |
| [bootloader/](bootloader) | Adafruit nRF52 Bootloader のボード定義、ビルドの手順、UICR に書く値 |
| [keymap/](keymap) | キーマップの 3 案。`gen_keymap.py` が既定の案の `nano.keymap` と案の図を作る |
| [swd/nano.cfg](swd/nano.cfg) | 初回の書き込みに使う OpenOCD の設定 |
| [tools/](tools) | イメージと読み戻しの検査 |
| [record/](record) | ビルドが生成したデバイスツリーと設定。テストはこれを読む |
| [tests/](tests) | 上の全部の検査 |

## ビルド

リポジトリのルートで実行します。起動済みの Docker が必要です。作業フォルダは `.scratch/` で、初回は ZMK の約 2.4 GB とツールチェーンの約 150 MB を取得します。

```sh
sh firmware/build.sh                  # ブートローダーと ZMK の両方
sh firmware/build.sh zmk record       # ZMK だけ作り、dist と record に写す
python -m pytest -q pcb firmware
```

固定したものは次のとおりです。

| 項目 | 値 |
| --- | --- |
| コンテナ | `zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5`。ZMK とブートローダーの両方をここでビルドする |
| ZMK | `603bc3c75759ae59ead26d7e772f91157833a2e8`（2026 年 12 月 6 日） |
| Zephyr | `10ba6d0cb38bc3d258775d27982f707599320085`（`v4.1.0+zmk-fixes`）。ほかのモジュールも [west.lock](west.lock) で固定し、違えばビルドを止める |
| ブートローダー | Adafruit_nRF52_Bootloader のタグ 0.9.2、`eefbe6bda98b80cb296e2f1bb1c982d58fe4c12d`。サブモジュールはこのコミットが指すもの |
| ブートローダーのコンパイラー | Arm GNU Toolchain 12.3.Rel1。ブートローダーの CI と同じリリース。取得した tar.xz を Arm が公開する SHA-256 で照合する |
| SoftDevice | S140 6.1.1。ブートローダーのリポジトリに含まれるもの |
| intelhex | 2.3.0。wheel を SHA-256 で照合し、ブートローダーの `hexmerge.py` と `uicr.py` が使う |

ZMK のビルドは 5 つのイメージを作ります。イメージごとにビルド用のフォルダを消してから作るので（`west build -p`）、2 回目も 1 回目と同じ手順を通ります。コンテナは毎回新しく起動し、コンパイラーのキャッシュも残りません。ブートローダーは、中の `__DATE__` と `__TIME__` をコミットの時刻に固定しました（`SOURCE_DATE_EPOCH`）。

## 結果

2026 年 12 月 17 日に、ZMK を同じ作業フォルダで 2 回、ブートローダーを空の作業フォルダから 2 回ビルドしました。どちらも 2 回の SHA-256 が一致し、生成されたデバイスツリーと設定も同じでした。

| イメージ | 中身 | フラッシュ | RAM | SHA-256 |
| --- | --- | ---: | ---: | --- |
| `nano_bootloader-0.9.2_s140_6.1.1.hex` | MBR、SoftDevice、ブートローダー、UICR。SWD で 1 回だけ書く | 31,432 B（ブートローダー） | — | `511ef209fb633d947044281da412d9e51762a406061dbce207652f2ee1eab842` |
| `update-nano_bootloader-0.9.2_nosd.uf2` | ブートローダーの更新用 | — | — | `b077f06538b6f8e3cc885be03db371d03cbec5e2df174bf344f19b2b590a722b` |
| `nano_left.uf2` | 左（central、USB と BLE） | 230,712 B | 52,136 B | `f2dfeaf40abcaeeae06c860c83f24b6e47c7c451cabd0015bae1e5eecea89359` |
| `nano_right.uf2` | 右（peripheral、BLE） | 179,100 B | 30,912 B | `ec9f7f9aae91aab8314ca5adfff9bb43f915814f2c810ed8804e46196e54b9d1` |
| `settings_reset.uf2` | 設定とペアリングの消去。左右どちらにも使う | 59,320 B | 13,520 B | `487a88df83ca6e70ff5f60ee9e2c984762dcd34ab7025825ce8d537e7dc5addd` |
| `nano_left-logging.uf2` | 左と同じ動きで、USB にログを出す | 281,968 B | 65,456 B | `d2aca7a9fbbab376006954be0b613086c7c4f91b25c8874ae4fca7c76ef90498` |
| `nano_right-logging.uf2` | 右と同じ動きで、USB にログを出す | 227,132 B | 49,568 B | `12c7ded6f28e62b9f7a398cff4c9085ad7bfd6a95f3e7cdd3291b5af1500c563` |

ビルド時の警告は、ZMK 本体の設定に由来する `KSCAN` と `BT_CTLR` の非推奨の通知 2 件だけです。SoftDevice の再配布の条件は [dist/NOTICE.md](dist/NOTICE.md) にあります。

## 閉じたときの動き

閉じるとホールセンサーが負荷スイッチを切り、モジュールの電源が落ちます。ホールセンサーの出力も手動スイッチ（SW26）も GPIO にはつながっていないので、ファームウェアが閉じたことを知る手段は電源電圧の低下だけです。手動スイッチで切ったときも同じ経路になります。

[回路の設計書](../pcb/DESIGN.md#電源の遮断とリセット)のとおり、VDD が 1.57〜1.70 V にあるあいだは動作もリセットも保証されません。そこで電源低下の比較器（POF）を 2.2 V に設定しました。公差 ±5% を含めて 2.09〜2.31 V で警告が出ます。

| 起きること | 内容 |
| --- | --- |
| 警告が出る | 割り込みの中で、無線と ADC を止め、行列を起動の入力にして System OFF に入る。そのあと命令は走らず、フラッシュへの書き込みも消去も始まらない |
| 書き込みの途中だった | Zephyr のフラッシュドライバーは、警告の出たあとは書き込みと消去を断る（errata 242 の対策）。NVS は途中で電源が切れても壊れない作り |
| 下がり続ける | System OFF の電流は数 µA で、VDD はゆっくり下がり、やがてブラウンアウトのリセットになる。次に開くと電源投入として起動する |
| その前に開き直した | System OFF のまま待つ。キーを 1 つ押すか USB を挿すと起動する。押したキーは入力されない |
| 閉じながらキーを押していた | 押されていた行は起動の入力から外す。ほかの行のキーで起動する |

警告の閾値は、電池 3.0 V のときの VDD の目標 2.64 V より低く、1.70 V までに 0.39 V 以上残る値です。左手側は平均 0.54 mA で動くので、2.09 V から 1.70 V まで下がるのに約 17 ms かかります。この比較器は、高速クロックが止まっているあいだは働きません（Product Specification v1.11、5.3.1.6）。閉じたあとの VDD は、おもに通信で電流を流すあいだに下がり、そのあいだ高速クロックは動いています。眠っているあいだに下がるのは数 µA の分だけです。そこで下回った場合は、次に起きた時点で警告が出ます。左手側は 7.5 ms ごと、右手側は長くて 232.5 ms ごとに起きます。実機での確かめ方は[手順書](FLASHING.md#電源低下の検出)に書きました。

ブートローダーも、起動時に同じ 2.2 V で比較器を有効にします。VDD がしきい値より低いあいだ、フラッシュに書きません。errata 242 により CPU が止まる場合がありますが、閉じて待つか SW25 を押せば戻ります。

ログを出すイメージは、10 秒ごとにリセットの要因と、前回が電源低下の警告で終わったかを出します。目印は GPREGRET2 で、System OFF を越えて残り、電源投入とブラウンアウトで消えます。

## 電池電圧の読み

ZMK の既定のドライバーは、ゲイン 1/6 で読み、端子の電圧を整数の mV に丸めてから分圧の比 15.67 を掛けます。そのため読みは 15〜16 mV 刻みでした。

| 項目 | 前 | いま |
| --- | --- | --- |
| ドライバー | ZMK の `zmk,battery-voltage-divider` | [src/battery.c](src/battery.c)（`e-sp9,nano-battery`） |
| ゲインと入力範囲 | 1/6、3.6 V | 1、0.6 V。分圧の出力は 4.23 V で 0.27 V |
| 1 カウントあたりの電池の電圧 | 13.8 mV | 2.29 mV |
| 丸め | 端子の電圧を mV に丸めてから比を掛ける | 比を掛けたあとに 1 回だけ四捨五入 |
| 残量の換算 | 3.45 V で 0%、4.20 V で 100%。切り捨て | 同じ直線で、四捨五入 |
| 校正 | 最初の 1 回 | 読むたびにオフセットを校正（1 分に 1 回） |

チャンネルの設定はデバイスツリーにあり、[gen_devicetree.py](gen_devicetree.py) が端子割り当てから生成します。読みの確かさは刻みより粗く、ADC のゲイン誤差がゲイン 1 で −3〜+4%（Product Specification v1.11、6.23.8.1）、分圧の抵抗は 1% です。実機で、テスターの値との差を記録します。

## USB と右手側

左手側だけが USB のキーボードとして名乗り、最大電流は 100 mA と申告します（`CONFIG_USB_MAX_POWER=50`）。右手側は USB で充電するだけで、機器として名乗りません。

**前の段階のビルドでは、右手側も USB の機器として名乗っていました。** ZMK は nRF52840 のボードで USB のスタックを既定で有効にし、起動時に `usb_enable()` を呼びます。前のテストは、右手側の設定に USB の申告がないことだけを見て、名乗らないと判定していました。いまは右手側の設定で USB のスタックを切り、生成された設定で切れていることをテストが確かめます。回路と電流の計算は変わりません。

## フラッシュの配置

| 領域 | 開始 | 終わり（含まない） | 大きさ |
| --- | --- | --- | ---: |
| MBR | 0x00000 | 0x01000 | 4 KB |
| SoftDevice S140 6.1.1 | 0x01000 | 0x26000 | 148 KB |
| ZMK（code_partition） | 0x26000 | 0xEA000 | 784 KB |
| 空き（ブートローダーの予約域の先頭） | 0xEA000 | 0xEC000 | 8 KB |
| ZMK の設定（storage_partition） | 0xEC000 | 0xF4000 | 32 KB |
| ブートローダー | 0xF4000 | 0xFD800 | 38 KB |
| ブートローダーの設定値（CF2） | 0xFD800 | 0xFE000 | 2 KB |
| MBR のパラメーター | 0xFE000 | 0xFF000 | 4 KB |
| ブートローダーの状態 | 0xFF000 | 0x100000 | 4 KB |

ブートローダーは、UF2 のアプリケーションを 0x1000 以上 0xEA000 未満にしか書きません。0xEA000〜0xF4000 はアプリケーションのデータの予約域で、更新しても残ります。ZMK の設定はこの中にあります。前の定義では ZMK の領域が 0xEC000 まであったので、0xEA000 で終わるように縮めました。イメージが UF2 で書けない大きさになれば、リンクで止まります。

[check_images.py](tools/check_images.py) が、この表の領域に重なりと隙間がないこと、各 UF2 の family ID が 0xADA52840 で 0x26000 から始まり 0xEA000 より手前で終わることを確かめます。ブートローダーの更新用の UF2 は family ID 0xD663823C で、MBR、ブートローダー、UICR の範囲だけを書きます。

## UICR

初回に SWD で書く hex に入る値と、それを決めた回路です。

| レジスター | hex の値 | 意味 | 根拠 |
| --- | --- | --- | --- |
| NRFFW[0] | 0x000F4000 | ブートローダーの開始 | ブートローダーのリンカー設定 |
| NRFFW[1] | 0x000FE000 | MBR のパラメーターのページ | 同じ |
| PSELRESET[0]、[1] | 0x00000012 | P0.18 をリセットにする | P0.18 は RESET のネットで、SW25 が GND へ引く。[端子割り当て](../pcb/pinmap.toml)の `fixed.RESET` |
| NFCPINS | 0xFFFFFFFE | P0.09 と P0.10 を GPIO にする | どちらも未接続で、端子割り当ての `reserved`。NFC は使わない |
| APPROTECT | 書かない（0xFFFFFFFF） | 下の表 | チップのビルドコードで必要な値が違う |
| REGOUT0 | 書かない（0xFFFFFFFF） | 効かない | VDD と VDDH を同じ 3.3 V につなぐ通常電圧の構成で、REG0 は使わない。DCCH は未接続 |

PSELRESET と NFCPINS は、hex に入れなくても最初の起動でブートローダーが同じ値を書き、リセットし直します。hex に入れておけば、その書き込みが要りません。

## デバッグポート（APPROTECT）

| チップ | 既定 | この試作での扱い |
| --- | --- | --- |
| nRF52840 のビルドコード Fxx（Revision 3） | 閉じている。全消去で開き、ピンのリセット、電源投入、System OFF からの起動でまた閉じる | ブートローダーが最初の起動で UICR.APPROTECT に 0x5A を書く。ブートローダーと ZMK が起動のたびに APPROTECT.DISABLE を書くので、開いたままになる |
| ビルドコード Dxx 以前 | 開いている。UICR.APPROTECT が 0x00 のとき閉じる | 何もしない。消去状態のまま開いている |

モジュールの承認書（Ver.L）には、Revision 2 のチップを使うとしか書かれていません。いま出荷される品がどちらかは、届いた基板の FICR を読んで記録します。Dxx の資料が開いていると書く値は 0xFF だけなので、hex には APPROTECT を入れていません。ブートローダー 0.9.2 の nrfx は 2019 年のもので APPROTECT を扱わないため、[pinconfig.c](bootloader/nano/pinconfig.c) の `board_init2()` に、新しい nrfx の SystemInit と同じ判定で足しました。ZMK は Zephyr の `CONFIG_NRF_APPROTECT_USE_UICR` で同じことをします。

デバッグポートを開けておくと、手元に基板とプローブがある人は、ペアリングの鍵を含むフラッシュを読めます。基板は筐体の中にあり、試作のあいだは書き込みと調べやすさを優先しました。閉じたときの戻し方は[手順書](FLASHING.md#デバッグポートが閉じたとき)にあります。

## ブートローダーの設定

| 項目 | 値 | 理由 |
| --- | --- | --- |
| LED | P0.15、High で点灯 | 状態表示 LED のランド。部品は載せていないので、何も光らない。載せれば書き込みモードで点滅する |
| ボタン | 2 つとも P0.18 | 書き込みモード用のボタンはない。リセット端子を指定し、未使用の GPIO に触れないようにした |
| 書き込みモードに入る方法 | SW25 を 0.5 秒以内に 2 回、Adjust 層の書き込みモードのキー、アプリケーションがないとき | ブートローダーの `main.c` の動き |
| DC/DC | REG1 だけ有効 | モジュールが REG1 のインダクタを内蔵する。REG0 は使わない |
| USB の VID と PID | 0x1209、0x0001 | pid.codes の試験用。私的な試験にだけ使ってよく、配る機器には使えない。基板を配るときは pid.codes で PID を取る |
| ドライブ名 | NANOBOOT | `INFO_UF2.TXT` の Board-ID は `nRF52840-nano-e-sp9` |
| 電源低下 | 起動時に比較器を 2.2 V で有効 | 上の「閉じたときの動き」 |

ZMK 自身は、ZMK に割り当てられた VID 0x1D50、PID 0x615E で名乗ります。

## キーマップ（仮）

[keymap/options.html](keymap/options.html) に 3 案を並べました。どの案も Cmd、Ctrl、Shift、Opt を独立したキーにし、英数とかなを置いています。上の層（数字と記号、移動と F キー、接続先）は 3 案で共通です。

| 案 | 考え方 | 引き換え |
| --- | --- | --- |
| A（既定） | MacBook と同じ側に修飾キー。Space の両隣に英数とかな | ' は Lower にある。- は右下の角 |
| B | Planck 型。英数とかなを Lower と Raise に重ね、短く押すと切り替え | 押す長さで動きが変わる |
| C | 左右の Shift を親指に置き、Backspace も右の親指 | 一般のキーボードとの差が大きい |

Adjust 層（Lower と Raise を同時に押す）に、接続先の 5 つ（Mac、iPad、Z Fold、スマホ、予備）、今の接続先のペアリングの消去、USB と BT の切り替え、書き込みモード、再起動があります。書き込みモードと再起動は、押した側の半分に働くので、左右の両方に置きました。

選んだ案を既定にするときは、次を実行してビルドし直します。

```sh
python firmware/keymap/gen_keymap.py B
sh firmware/build.sh zmk record
```

ホストの物理キーボードの配列は、Mac、iPad、Android とも英語（US）にする前提です。英数とかなは HID の LANG2 と LANG1 を送ります。Android はこれを EISU と KANA のキーとして受け取ります（Linux の `hid-input.c` と Android の `Generic.kl`）。どの機器の日本語入力が切り替わるかは、実機で確かめます。

## 検査

`python -m pytest -q pcb firmware` が次を確かめます。

| テスト | 内容 |
| --- | --- |
| [test_zmk_config.py](tests/test_zmk_config.py) | 生成されたデバイスツリーと設定。行と列の端子と端子割り当てと回路図、ダイオードの向き、分圧の定数と ADC の設定、POF のしきい値、USB の申告（左だけ 100 mA）、水晶の 150 ppm、ホールセンサーが GPIO につながっていないこと |
| [test_images.py](tests/test_images.py) | イメージの SHA-256、UICR の値と回路図の対応、フラッシュの配置、UF2 の family ID と範囲、読み戻しの照合の道具 |
| [test_keymap.py](tests/test_keymap.py) | 3 案の修飾キーと英数・かな、上の層、既定の keymap と図が生成元と同じこと |
| [test_flashing_doc.py](tests/test_flashing_doc.py) | 手順書の操作と数値が、初回通電の手順 14 と食い違わないこと |

## 端子を入れ替えたとき

`pcb/pinmap.toml` を直し、次を実行します。端子割り当て、回路図、デバイスツリーの一致が崩れると、テストが失敗します。

```sh
python kicad/gen_schematic.py
python firmware/gen_devicetree.py
sh firmware/build.sh bootloader zmk record
python -m pytest -q pcb firmware
```

ビルドし直したら、この文書の結果の表を [dist/SHA256SUMS](dist/SHA256SUMS) に合わせて更新します。ブートローダーのボード定義（[board.h](bootloader/nano/board.h)）の端子もテストが照合します。
