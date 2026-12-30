# nano v2 有線基板

右奥に USB-C が 1 口ある有線モデルの、左右の基板の回路です。右の基板の RP2040 が 48 キーをすべて読みます。左の基板はスイッチとダイオードだけで、10 芯の FPC で右につながります。

左右の基板を 1 枚のパネルで作り、裏面の 94 点を工場で実装する設計です。スイッチ 48 個は分割後に手で付けます。実機での測定と工場への照会はまだです。試作を頼む前に[発注前の確認表](LAYOUT.md)を読んでください。

## 成果物

| 内容 | 場所 |
| --- | --- |
| 回路図（KiCad 10.0.8） | [kicad/nano/nano.kicad_sch](../kicad/nano/nano.kicad_sch)、[PDF](nano-schematic.pdf) |
| 配置と配線 | [左右の単板](../kicad/nano/nano.kicad_pcb)、[製造パネル](../kicad/nano/panel.kicad_pcb)、[検査と発注の条件](LAYOUT.md) |
| 工場に渡すデータ | [ガーバーと穴](jlcpcb/nano-panel.zip)、[BOM](jlcpcb/BOM.csv)、[CPL](jlcpcb/CPL.csv) |
| 特注 FPC の照会資料 | [等倍図](jlcpcb/flex.svg)、[外形・配線・積層の指定](jlcpcb/flex.json) |
| 確認用の画像 | [回路図](images/schematic.png)、[表裏とパネル](images/board.png)、[外観と断面](images/assembly.png) |
| シンボルとフットプリント | [kicad/lib](../kicad/lib) |
| 端子割り当て（回路図とファームウェアの元） | [pinmap.toml](pinmap.toml) |
| 部品の定義、部品表、在庫と価格 | [parts.toml](parts.toml)、[bom.csv](bom.csv)、[jlc_stock.csv](jlc_stock.csv) |
| 原価の上限と、JLCPCB 用の部品表 | [jlcpcb-budget.json](jlcpcb-budget.json)、[jlcpcb_bom.csv](jlcpcb_bom.csv) |
| 決めたことと根拠 | [回路の設計書](DESIGN.md) |
| 読んだ資料、価格、在庫 | [一次資料と部品表](DATASHEETS.md) |
| テスターだけで進める立ち上げ | [初回通電と確認の手順](BRINGUP.md) |
| ファームウェアと書き込み | [firmware](../firmware/README.md) |
| 出所とライセンス | [LICENSES.md](LICENSES.md) |

左右共通だった無線の v1 の基板は、配線と製造データも含めて [v1 のコミット](https://github.com/e-sp9/nano-keyboard/tree/545c5ad/pcb)に残しています。

## 回路図の構成

1 つのプロジェクトに左右の両方が入っています。左右は 1 枚のパネルで作るので、部品表も 1 つです。

| シート | 内容 |
| --- | --- |
| 1 | シートの一覧 |
| 2 | USB-C、静電気保護、過電流の保護、3.3 V（右） |
| 3 | RP2040、フラッシュ、水晶、BOOT と RESET のランド（右） |
| 4 | 右の 24 キー、FPC コネクタ J2、右の基板の穴 |
| 5 | 左の 24 キー、FPC コネクタ J3、左の基板の穴 |

## 検査の結果

| 検査 | 結果 |
| --- | --- |
| KiCad の ERC | エラー 0、警告 0、除外 0 |
| 単板とパネルの DRC | それぞれ有効違反 0、未配線 0、回路図との不一致 0。機構上の除外は各 12 件 |
| ケースとの干渉 | アルミ版と印刷版の計 24 条件で 0.000 mm³ |
| 原価 | 試作 2 台で 13,200 円、20 台なら 1 台 1,664 円。上限は 22,000 円と 3,500 円 |
| 有料の部品枠 | 7 枠。上限は 8 枠 |
| 左右の番号の対応 | ケースのモデル、フットプリント、回路図から求めた対応が端子割り当てと一致 |
| 最悪値の計算 | 電源、挿した瞬間の電圧、行列の電圧と時間がすべて基準の内側 |
| 部品の高さ | 工場で付ける部品はすべて 1.56 mm 以下（はんだと反りの 0.10 mm を含む） |
| USB-C とスイッチの穴 | ケースのモデルと 0.01 mm 以内で一致 |
| ファームウェア | 固定したソースからビルドし、2 回とも同じ SHA-256 |

## 再現の手順

リポジトリのルートで実行します。KiCad 10.0.8 の `kicad-cli` が必要です。

```sh
python -m pip install -r requirements-test.txt ruff==0.17.7
python kicad/gen_footprints.py
python kicad/gen_schematic.py
python firmware/gen_devicetree.py
python pcb/bom.py
mkdir -p .scratch
kicad-cli sch erc --severity-all --exit-code-violations -o .scratch/erc.rpt kicad/nano/nano.kicad_sch
python kicad/layout/build.py --layout
python pcb/tools/jlcpcb_cost_guard.py --config pcb/jlcpcb-budget.json --baseline pcb/v1-baseline.json
python -m pytest -q
ruff check . && ruff format --check .
```

在庫と価格は `python pcb/bom.py --fetch` で取り直せます。基板を作り直すには KiCad 付属の Python と標準フットプリントが必要です。macOS 以外では `KICAD_PYTHON` と `KICAD10_FOOTPRINT_DIR` で場所を指定します。`--layout` を省くと、保存済みの基板で DRC を実行し、製造データと PDF を再出力します。
