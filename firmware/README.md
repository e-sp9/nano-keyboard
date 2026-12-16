# nano のファームウェア（ZMK）

[端子割り当て](../pcb/pinmap.toml)から作ったボード定義と仮のキーマップで、左（central）と右（peripheral）の ZMK をビルドできることを確かめました。ブートローダーの用意と書き込みの手順は Step 2-C で整えます。

## 構成

| ファイル | 内容 |
| --- | --- |
| [boards/e-sp9/nano](boards/e-sp9/nano) | `nano_left` と `nano_right` のボード定義。左右は同じ基板なので、端子の定義は 1 つです |
| [nano-pins.dtsi](boards/e-sp9/nano/nano-pins.dtsi) | 行と列、電池電圧の測定、行列の対応表。[gen_devicetree.py](gen_devicetree.py) が `pcb/pinmap.toml` から生成します |
| [nano.keymap](boards/e-sp9/nano/nano.keymap) | ビルド確認用の仮のキーマップ。配列は持ち主が決めます |
| [build.sh](build.sh)、[west-build.sh](west-build.sh) | Docker でのビルド手順 |
| [west.lock](west.lock)、[uf2.sha256](uf2.sha256) | 使った全モジュールのコミットと、生成した UF2 の SHA-256 |

左の基板は右と同じもので、Z 軸回りに 180° 回して取り付けます。基板上の行 r、列 c のキーは、左ではキーボードの行 3 − r、列 5 − c の位置です。右は行がそのままで、列に 6 を足します。この対応は `nano-pins.dtsi` の `matrix_transform0` に入れてあり、[テスト](../pcb/test_pinmap_firmware.py)が Step 1 の立体モデルのキー座標と照合します。

## ビルド

リポジトリのルートで実行します。起動済みの Docker が必要です。作業フォルダは `.scratch/zmk/` で、初回は約 2.4 GB を取得します。

```sh
sh firmware/build.sh
```

| 項目 | 値 |
| --- | --- |
| ZMK | `603bc3c75759ae59ead26d7e772f91157833a2e8`（2026 年 12 月 6 日） |
| Zephyr | `10ba6d0cb38bc3d258775d27982f707599320085`（`v4.1.0+zmk-fixes`） |
| コンテナ | `zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5` |
| ボード | `nano_left//zmk`、`nano_right//zmk` |
| コマンド | `west build -p -s app -d <出力先> -b <ボード> -- -DZMK_EXTRA_MODULES=/work/firmware` |

ZMK の `west.yml` は Zephyr をブランチ名で指定しています。そのため `west-build.sh` は、取得した全モジュールのコミットを `west.lock` と比べ、違えばビルドを止める作りです。意図して更新するときは `NANO_ALLOW_UNPINNED=1 sh firmware/build.sh` で実行し、`.scratch/zmk/out/west-revisions.txt` を `west.lock` に写します。

## 結果

回路レビューを受けて設定を 2 つ変え、2026 年 12 月 17 日に 2 回ビルドし直しました。2 回とも同じハッシュです。

| 生成物 | フラッシュ | RAM | SHA-256 |
| --- | ---: | ---: | --- |
| `nano_left.uf2`（central、USB と BLE） | 228,288 B（28.15%） | 52,120 B | `ad9d06df18868bffb86809876cc5f629e7b8eb21bd742f3ac7f650299ffed490` |
| `nano_right.uf2`（peripheral、BLE） | 188,836 B（23.28%） | 36,256 B | `479de306f228a06f776479f3a34f54be1985863a93e601c95de3b15b8182105e` |

変えた設定は次の 2 つで、端子の割り当ては変えていません。

| 設定 | 変更前 | 変更後 | 理由 |
| --- | --- | --- | --- |
| 電池電圧の分圧（`output-ohms`、`full-ohms`） | 2,200,000 と 3,200,000 | 150,000 と 2,350,000 | アナログ入力の電圧を 0.3 V 以下にする |
| 低速クロックの精度 | 100 ppm | 150 ppm | 水晶の誤差の合計が最大 96 ppm で、100 ppm に対する余裕が 4% しかない |

変更前のハッシュは、左が `7013edfa…f17f`、右が `c6f5a59c…e78c` でした。

2 回目の回路レビューのあとに変えたのは、電池まわりの部品とコンデンサ、抵抗の値です。端子割り当て、分圧の比、ボード定義、設定はどれも変えていないので、ビルドし直していません。上のハッシュがそのまま有効です。

ビルド時の警告は、ZMK 本体の設定に由来する `KSCAN` と `BT_CTLR` の非推奨の通知 2 件だけです。ビルド後のデバイスツリーで、行が P0.06、P0.05、P0.26、P0.27、列が P0.12、P0.11、P1.09、P1.08、P0.08、P0.07、電池電圧が AIN2、分圧が 150,000 と 2,350,000、右だけ `col-offset = <6>` になっていることを確認しました。ビルド後の設定では、左右とも低速クロックの精度が 150 ppm、左の `CONFIG_USB_MAX_POWER` が 50（100 mA）です。

## 設定の要点

| 項目 | 設定 |
| --- | --- |
| 電源 | VDD と VDDH を 3.3 V につなぐ Normal Voltage mode。モジュール内蔵のインダクタで REG1 の DC/DC を有効にする |
| 低速クロック | 32.768 kHz の水晶。精度の設定は 150 ppm。根拠は[回路の設計書](../pcb/DESIGN.md)にある |
| USB の申告 | 左手側だけが USB の機器として名乗る。最大電流の申告は 100 mA（`CONFIG_USB_MAX_POWER=50`）。基板が VBUS から取る電流は、定常の充電中の計算で最大 87.1 mA |
| 電池電圧 | ZMK はゲイン 1/6、12 ビットで測る。分圧の比から、1 カウントは電池の 13.8 mV に当たる。ドライバーが端子の電圧を整数の mV に丸めてから比を掛けるので、実際の刻みは 15〜16 mV になる。ゲインと丸めの見直しは Step 2-C で行う |
| フラッシュの配置 | Adafruit nRF52 ブートローダーと SoftDevice S140 を前提に、アプリケーションを 0x26000 から置く |
| リセット端子 | P0.18 をリセットにする設定は、ZMK の既存ボードと同じくブートローダーに任せる。Step 2-C で確かめる |

実機ではまだ動かしていません。キーの読み取り、分割の接続、電池残量の表示は基板の到着後に確かめます。

## 端子を入れ替えたとき

`pcb/pinmap.toml` を直し、次を実行します。3 者の一致が崩れるとテストが失敗します。

```sh
python kicad/gen_schematic.py
python firmware/gen_devicetree.py
python -m pytest -q pcb
sh firmware/build.sh
```

ビルドし直したら、`.scratch/zmk/out/sha256.txt` を `uf2.sha256` に写し、この文書の表を更新します。
