# 出所とライセンス

v2 の基板とファームウェアで使ったものの出所と、適用するライセンスです。リポジトリ全体の方針は [README](../README.md#ライセンス) と同じで、コードは MIT、設計データと文書は CC BY-NC-SA 4.0 です。

## このリポジトリで作ったもの

| 対象 | ライセンス | 出所 |
| --- | --- | --- |
| `kicad/*.py`、`kicad/layout/*.py`、`pcb/*.py`、`firmware/` のコード | [MIT](../cad/LICENSE) | このリポジトリで作成 |
| `firmware/boards/` と `firmware/zephyr/` | MIT | このリポジトリで作成。構成は ZMK（MIT）の既存ボードにならった |
| `kicad/nano/` の回路図とプロジェクト | [CC BY-NC-SA 4.0](../LICENSE) | `kicad/gen_schematic.py` で生成 |
| `kicad/nano/` の基板、`kicad/layout/traces.json`、`pcb/jlcpcb/`、`pcb/images/` | CC BY-NC-SA 4.0 | このリポジトリの回路図、配線、ケースから作成 |
| `kicad/lib/nano.kicad_sym` のシンボル | CC BY-NC-SA 4.0 | 同じ。ほかのライブラリからの複写はない |
| `kicad/lib/nano.pretty/` のフットプリント 8 個 | CC BY-NC-SA 4.0 | `kicad/gen_footprints.py` で生成。寸法はメーカーの図面とケースのモデルから取った |
| `pcb/` の文書、`pinmap.toml`、`parts.toml`、`bom.csv`、`jlcpcb-budget.json`、回路図の PDF | CC BY-NC-SA 4.0 | このリポジトリで作成 |
| `pcb/jlc_stock.csv`、`pcb/jlcpcb_bom.csv` | CC BY-NC-SA 4.0 | JLCPCB の部品情報から在庫、分類、単価を書き写した事実の記録 |
| `pcb/circuit.py` の数表（コンデンサの直流バイアス特性） | MIT | Samsung の部品ライブラリから、計算に使う数値だけを書き写した事実の記録 |

## 外から持ってきたもの

| 対象 | ライセンス | 使い方 |
| --- | --- | --- |
| `pcb/tools/jlcpcb_cost_guard.py` | MIT（ファイルの冒頭に記載） | 変更せずに複写した。SHA-256 は `4cbaeb752100f179baf70d455144843f89022c3901adb57494aeb27520df5ea4`。テストが一致を確かめる |
| KiCad 10.0.8 の標準フットプリント | [CC BY-SA 4.0 と設計への利用を認める例外](https://www.kicad.org/libraries/license/) | 回路図から名前で参照し、基板ファイルに配置した。標準ライブラリ自体は同梱していない |
| EasyEDA の部品データ | 端子位置の数値だけを記録 | LCSC の 19 品番について、部品の原点と 1 番端子または A5 の位置を回転の検査に使用 |
| ZMK（コミット `603bc3c`）、Zephyr、Pico SDK | MIT、Apache-2.0、BSD-3-Clause | ビルドのときに取得する。イメージに入ったものの原文は [firmware/dist/NOTICE.md](../firmware/dist/NOTICE.md) にまとめた |
| ZMK のビルド用コンテナ | 各ソフトウェアのライセンス | ビルドのときに取得する |

## 使わなかったもの

| 対象 | 理由 |
| --- | --- |
| mikefive の PG1316S フットプリント | リポジトリにライセンスの表示がない。寸法は Kailh の図面から取り直した |
| KiCad の標準シンボル | CC BY-SA 4.0 の写しを CC BY-NC-SA 4.0 のライブラリに入れられないため、シンボルは自作した |
| KiCad の、放熱ビアを含む RP2040 のフットプリント | ビアの穴が 0.2 mm で、決めた下限の 0.30 mm より小さい |

メーカーのデータシートと図面は、リンクとページ番号で参照しています。PDF や図はリポジトリに入れていません。
