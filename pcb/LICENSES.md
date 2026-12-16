# 出所とライセンス

Step 2 で足したファイルの出所と、適用するライセンスです。リポジトリ全体の方針は [README](../README.md#ライセンス) と同じで、コードは MIT、設計データと文書は CC BY-NC-SA 4.0 です。

## このリポジトリで作ったもの

| 対象 | ライセンス | 出所 |
| --- | --- | --- |
| `kicad/*.py`、`kicad/layout/*.py`、`pcb/*.py`、`firmware/*.py`、`firmware/*.sh` | [MIT](../cad/LICENSE) | このリポジトリで作成 |
| `firmware/boards/` と `firmware/zephyr/` | MIT | このリポジトリで作成。構成は ZMK（MIT）の既存ボードにならった |
| `kicad/nano/` の回路図、プロジェクト、基板と配線規則、`kicad/layout/traces.json`、`pcb/jlcpcb/` | [CC BY-NC-SA 4.0](../LICENSE) | 回路図と基板から製造データを生成 |
| `kicad/lib/nano.kicad_sym` のシンボル 31 個 | CC BY-NC-SA 4.0 | `kicad/gen_schematic.py` で生成。ほかのライブラリからの複写はない |
| `kicad/lib/nano.pretty/` の自作フットプリント 5 個 | CC BY-NC-SA 4.0 | `kicad/gen_footprints.py` で生成。寸法はメーカーの図面と Step 1 のモデルから取った |
| `pcb/` の文書、`pinmap.toml`、`parts.toml`、`bom.csv`、図 | CC BY-NC-SA 4.0 | このリポジトリで作成 |
| `pcb/jlc_stock.csv` | CC BY-NC-SA 4.0 | JLCPCB の部品情報から在庫、分類、単価を書き写した事実の記録 |
| `pcb/circuit.py` の数表（コンデンサの直流バイアス特性、NTC の抵抗温度特性） | MIT | Samsung の部品ライブラリと TDK のデータシートから、計算に使う数値だけを書き写した事実の記録 |

## KiCad のライブラリと参照した資料

| 対象 | ライセンス | 使い方 |
| --- | --- | --- |
| KiCad 10.0.8 の標準フットプリントと立体モデル | [CC BY-SA 4.0 と設計への利用を認める例外](https://www.kicad.org/libraries/license/) | 基板にフットプリントを埋め込んだ。立体モデルは完成イメージに使用 |
| `SW_SPDT_Shouhan_MSK12C02_Edge.kicad_mod` | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) と上記の例外 | [KiCad ライブラリの作者と貢献者](https://gitlab.com/kicad/libraries/kicad-footprints/-/tree/master/Button_Switch_SMD.pretty)による SW_SPDT_Shouhan_MSK12C02。外側のシェル用ランド 2 個を 0.05 mm 短くし、位置決め穴 2 個を φ1.10 mm に広げ、名前を変えた |
| ZMK（コミット `603bc3c`）と Zephyr | MIT、Apache-2.0 | ビルド時に取得する。リポジトリに入れていない |
| ZMK のビルド用コンテナ | 各ソフトウェアのライセンス | ビルド時に取得する |

2026 年 12 月 17 日に KiCad の例外の文面を確認しました。基板とその製造データは設計に利用した成果物です。ライブラリとして配布する SW26 の派生ファイルは、元のライセンスを引き継ぎます。

## 使わなかったもの

| 対象 | 理由 |
| --- | --- |
| mikefive の PG1316S フットプリント | リポジトリにライセンスの表示がない。寸法は Kailh の図面から取り直した |
| KiCad の標準シンボル | CC BY-SA 4.0 の写しを CC BY-NC-SA 4.0 のライブラリに入れられないため、シンボルは自作した |
| メーカー配布の 3D モデル | この段階では使っていない |

メーカーのデータシートと図面は、リンクとページ番号で参照しています。PDF や図はリポジトリに入れていません。
