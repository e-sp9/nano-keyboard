# Step 2-A1　左右共通基板の回路

[Step 1 の構成](../docs/hardware-architecture.md)を KiCad の回路図に起こし、未定だった定数、端子割り当て、部品の調達区分を決めました。左右の ZMK ファームウェアが、この端子割り当てでビルドできることも確かめています。

回路は 2 系統の独立したレビューを受け、どちらも「配置と配線の前に修正が必要」という判定でした。この内容は、その指摘を反映したものです。電池の温度監視、充電電流、USB から取る電流、挿入時の過渡、逆接の遮断、通電手順を直しました。指摘ごとの対応は[レビューへの対応](REVIEW_R2.md)にあります。

**配置、配線、製造データはまだありません。** 直した回路をもう一度レビューに通してから、同じブランチで配置と配線（A2）に進みます。実機での測定も未実施で、順序と合格値を[手順](BRINGUP.md)にまとめた段階です。

![回路図の PDF は 4 ページ。図はモジュールの端子と割り当てたネット](pin_diagram.png)

## 成果物

| 内容 | 場所 |
| --- | --- |
| 回路図（KiCad 10.0.8） | [kicad/nano/nano.kicad_sch](../kicad/nano/nano.kicad_sch)、[PDF](nano-schematic.pdf) |
| シンボルとフットプリントの下書き | [kicad/lib](../kicad/lib) |
| 端子割り当て（回路図とファームウェアの元） | [pinmap.toml](pinmap.toml) |
| 部品の定義、部品表、在庫の取得結果 | [parts.toml](parts.toml)、[bom.csv](bom.csv)、[jlc_stock.csv](jlc_stock.csv) |
| 決定と根拠 | [回路の設計書](DESIGN.md) |
| 回路レビューの指摘と対応 | [レビューへの対応](REVIEW_R2.md) |
| 原典のページ番号と部品表 | [一次資料と部品表](DATASHEETS.md) |
| 配置と配線の条件 | [A2 への引き継ぎ](HANDOVER_A2.md) |
| 測る順序と合格値 | [初回通電と測定の手順](BRINGUP.md) |
| ZMK のボード定義とビルドの記録 | [firmware](../firmware/README.md) |
| 出所とライセンス | [LICENSES.md](LICENSES.md) |

## 検証の結果

| 検査 | 結果 |
| --- | --- |
| KiCad 10.0.8 の ERC | エラー 0、警告 0、除外 0。KiCad が既定で無効にしている 4 項目のほかに、止めた検査はない |
| 回路図 | 4 シート、部品 107 個、ネット 71 本と未接続の端子 37 本 |
| ネットリストの接続規則 | 27 項目が合格。充電電流を切り替える部品がないこと、基板に NTC がないこと、逆接の検出が GND 基準であることを含む |
| 最悪条件の検算 | 56 項目が合格。電池温度は −10〜60 °C を公差込みで調べる。直す前の回路で同じ検査が失敗することも確かめる |
| 端子割り当て、回路図、デバイスツリーの一致 | 7 項目が合格。左右 48 キーが 4 行 × 12 列に 1 個ずつ入る |
| ZMK のビルド | 左右とも成功。2 回のビルドで同じ SHA-256 |
| 部品表 | 107 個すべてに区分。JLCPCB 実装 65、手はんだか支給 24、未実装 2、銅箔だけ 12、穴 4 |
| 裏面の空きと高さ | 置き場のない部品 73.4 mm² に対し、外端側の空きは 1,254 mm²。足した部品の高さは最大 1.40 mm |
| Step 1 の既存テスト | 53 項目が引き続き合格 |

テストは合わせて 154 項目です。数値の内訳は[設計書](DESIGN.md)に、ビルドのハッシュは[ファームウェアの記録](../firmware/README.md)にあります。

## 検証の再現手順

リポジトリのルートで実行します。KiCad 10.0.8 の `kicad-cli` が必要です。

```sh
python -m pip install -r requirements-test.txt pillow==13.0.0 ruff
python kicad/gen_schematic.py
python kicad/gen_footprints.py
python firmware/gen_devicetree.py
mkdir -p .scratch
kicad-cli sch erc --severity-all --exit-code-violations -o .scratch/erc.rpt kicad/nano/nano.kicad_sch
python -m pytest -q cad pcb
ruff check . && ruff format --check .
```

[回路図の生成](../kicad/gen_schematic.py)と[デバイスツリーの生成](../firmware/gen_devicetree.py)は `pinmap.toml` と `parts.toml` を読みます。テストは `kicad-cli` でネットリストを書き出して検査し、生成物がリポジトリの内容と同じであることも確かめます。

PDF、端子の図、部品表を作り直すときは次を実行します。`--fetch` を付けると JLCPCB から在庫を取得し直します。

```sh
kicad-cli sch export pdf --output pcb/nano-schematic.pdf kicad/nano/nano.kicad_sch
python kicad/pin_diagram.py
python pcb/bom.py --fetch
```

ファームウェアは Docker でビルドします。手順とハッシュは [firmware/README.md](../firmware/README.md) にあります。

```sh
sh firmware/build.sh
```

## A2 に進む前に

再レビューで見てほしい点は[設計書](DESIGN.md#再レビューで見てほしい箇所)に 8 つ挙げました。持ち主の判断と手配が要るのは次の 5 つです。

| 判断か手配 | おすすめ |
| --- | --- |
| 電池に貼る NTC を買う | TDK B57861S0103F040 を、左右と予備で 4 個。B 定数の違う品は充電できる温度の範囲が変わるので使わない |
| 最初の試作の電池の仕様を確かめる | 302535（表記 240 mAh）の仕様書で、充電温度 0〜45 °C、80 mA 以上の充電、保護回路つきを確かめる。満たさない電池はつながない |
| サスペンド時の電流の制限に対応しないこと | この試作では受け入れる。PC がスリープしても約 72 mA で充電を続ける |
| 状態表示 LED を載せるか | ランドだけ残し、最初の試作では載せない。必要になれば手で付けられる |
| MDBT50Q-1MV2 の確保（在庫 2 個） | JLCPCB の取り寄せか支給を、基板の発注より先に手配する |
