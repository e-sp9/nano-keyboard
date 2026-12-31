# 一次資料と部品表

[回路の設計書](DESIGN.md)が使った原典と、部品の区分、価格、在庫です。端子の番号と定数は、すべて下の資料から取りました。確認日は 2026 年 12 月 31 日です。

## 読んだ資料

ページは紙面に書かれた番号です。RP2040 と Winbond の資料は、PDF のページより 1 小さくなります。

| 資料 | 改訂 | 読んだ箇所 |
| --- | --- | --- |
| [RP2040 Datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf) | Release 14、2026 年 12 月 17 日 | 端子の配置 p.12（図 3）、端子の種類とリセット時の状態 p.588〜590（表 636〜641）、絶対最大定格と静電気 p.590〜591（表 643、644）、入出力の電圧と内蔵プルダウン p.591（表 646）、消費電流 p.599〜600（表 658）、起動の順序 2.8.1、2 段目の検査 2.8.1.3.1、UF2 の条件 2.8.4、内蔵レギュレーター 2.10（表 193）、BOR 2.12.3（表 195）、ウォッチドッグ 4.7、正誤表の RP2040-E1 と E14 |
| [Hardware design with RP2040](https://datasheets.raspberrypi.com/rp2040/hardware-design-with-rp2040.pdf) | Release 2、2026 年 8 月 20 日 | フラッシュと BOOT p.9〜10、水晶 p.11、USB の直列抵抗 p.12 |
| [Winbond W25Q16JV](https://www.winbond.com/resource-files/w25q16jv%20spi%20revh%2004082019%20plus.pdf) | Rev. H、2019 年 4 月 8 日。LCSC が配布する Rev. G とも照合 | 端子 3.2、3.3、絶対最大定格 10.1、動作電圧 10.2、書き込みの電流 10.4、外形 11.4、型番の末尾と QE の初期値 p.71 |
| [TI TLV767](https://www.ti.com/lit/ds/symlink/tlv767.pdf) | SLVSE84D、2021 年 7 月 | 端子（固定出力の DRV）p.3〜4、絶対最大定格 6.1、推奨範囲 6.3、熱抵抗 6.4、電気的特性 6.5、立ち上がり p.1 |
| [ProTek SRV05-4](https://www.lcsc.com/product-detail/C85364.html) | 05150.R16、2016 年 4 月 | 端子と外形 p.1〜2、動作電圧と導通の電圧 |
| [YJX TX322512M4DBDE2T](https://www.lcsc.com/product-detail/C5310728.html) | A、2022 年 12 月 6 日 | 負荷容量、ESR、C0、精度、外形と端子（1 番と 3 番が水晶、2 番と 4 番が GND） |
| [Brightking SMD0805](https://www.lcsc.com/product-detail/C269104.html) | 2017 年 9 月 26 日 | 保持と遮断の電流、最大電圧、抵抗の範囲、外形 |
| [Hirose FH34SRJ](https://www.hirose.com/product/series/FH34SRJ) | 2017 年 5 月 | 外形とランド p.3〜4、差し込む FPC の厚さと端の寸法 p.4 |
| [SHOU HAN TYPE-C 16P CB0.8 073](https://datasheet.lcsc.com/datasheet/pdf/a7b245053bc71f176d30e4c6f44292bc.pdf) | Rev. A | 定格 p.2、図面と推奨ランド p.6 |
| [JCET 1N4148WS](https://www.lcsc.com/product-detail/C2128.html) | LCSC が配布する文書 | 順方向の電圧、漏れ電流、容量、外形 |
| [Samsung の部品ライブラリ](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL21B105KBFNNN) | 2026 年 12 月 31 日に取得 | C1、C2 の候補 5 品と C3、C14、C15 の直流バイアス特性、厚さ |
| [Kailh CPG1316S01D02](https://www.kailhswitch.com/uploads/15927/files/CPG1316S01D02-data-sheet.pdf) | 2021 年 1 月の図面 | 図面とランド p.1、定格 p.2、はんだ付けの条件 p.6 |
| [JLCPCB の基板の条件](https://jlcpcb.com/capabilities/pcb-capabilities) | 2026 年 12 月 31 日に取得 | 線と穴の下限、外形の公差、パネル |
| [JLCPCB の実装の条件](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | 同じ | Economic で選べる厚さ、色、仕上げ、パネル、端子のピッチ |
| [JLCPCB のフレキの条件](https://jlcpcb.com/capabilities/flex-pcb-capabilities) | 同じ | 銅箔と外形の距離、線幅、厚さ、補強板 |
| USB 2.0 の仕様書 | Revision 2.0 | 単位負荷 100 mA、VBUS の容量 1〜10 µF（表 7-7）、サスペンド 7.2.3 |
| USB Type-C の仕様書 | — | VBUS の範囲 4.0〜5.5 V（表 4-2）、Sink の 5.1 kΩ |

比べて採らなかった MCU は、[RP2350 のデータシート](https://datasheets.raspberrypi.com/rp2350/rp2350-datasheet.pdf)、そのハードウェア設計の手引き、ST の STM32F072 のデータシートと AN2606 で調べました。

Hirose のサイトは自動取得を断るので、LCSC が配布する同じカタログを読みました。W25Q16JV の USON の外形図は、最初に LCSC の Rev. G で読み、定格、書き込みの電流、高さの上限、型番の末尾の意味を Winbond の Rev. H で確かめ直しています。

## 部品表

工場で付けるのは 19 品番です。1 台はパネル 1 枚で、左右の合計を数えています。

| 部品 | 型番 | JLCPCB の番号 | 区分 | 1 台の数 | 1 個単価 | 在庫 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| U1 | RP2040（Raspberry Pi） | [C2040](https://www.lcsc.com/product-detail/C2040.html) | Extended | 1 | $1.0864 | 61,352 |
| U2 | W25Q16JVUXIQ（Winbond） | [C2843335](https://www.lcsc.com/product-detail/C2843335.html) | Extended | 1 | $1.4725 | 19,357 |
| U3 | TLV76733DRVR（Texas Instruments） | [C2848334](https://www.lcsc.com/product-detail/C2848334.html) | Extended | 1 | $0.6839 | 46,056 |
| Y1 | TX322512M4DBDE2T（YJX） | [C5310728](https://www.lcsc.com/product-detail/C5310728.html) | Extended | 1 | $0.075 | 3,737 |
| F1 | SMD0805B050TF（Brightking） | [C269104](https://www.lcsc.com/product-detail/C269104.html) | Extended | 1 | $0.0241 | 1,681,351 |
| J1 | TYPE-C 16P CB0.8 073（SHOU HAN） | [C2906289](https://www.lcsc.com/product-detail/C2906289.html) | Extended | 1 | $0.1015 | 30,577 |
| J2、J3 | FH34SRJ-10S-0.5SH(50)（Hirose） | [C324723](https://www.lcsc.com/product-detail/C324723.html) | Extended | 2 | $0.2023 | 43,694 |
| U4 | SRV05-4-P-T7（ProTek Devices） | [C85364](https://www.lcsc.com/product-detail/C85364.html) | Preferred | 1 | $0.2037 | 187,368 |
| D1〜D24、D101〜D124 | 1N4148WS（JCET） | [C2128](https://www.lcsc.com/product-detail/C2128.html) | Basic | 48 | $0.0099 | 3,387,828 |
| R5、R6 | 0603WAF510KT5E（UNI-ROYAL） | [C25197](https://www.lcsc.com/product-detail/C25197.html) | Basic | 2 | $0.003 | 610,297 |
| R3、R4 | 0402WGF220JTCE（UNI-ROYAL） | [C25092](https://www.lcsc.com/product-detail/C25092.html) | Basic | 2 | $0.001 | 6,676,644 |
| R7、R9、R11〜R20 | 0402WGF1001TCE（UNI-ROYAL） | [C11702](https://www.lcsc.com/product-detail/C11702.html) | Basic | 12 | $0.0009 | 16,007,646 |
| R1、R2 | 0402WGF5101TCE（UNI-ROYAL） | [C25905](https://www.lcsc.com/product-detail/C25905.html) | Basic | 2 | $0.0008 | 6,684,542 |
| R8、R10 | 0402WGF1002TCE（UNI-ROYAL） | [C25744](https://www.lcsc.com/product-detail/C25744.html) | Basic | 2 | $0.0009 | 34,272,597 |
| C16、C17 | 0402CG150J500NT（FH） | [C1548](https://www.lcsc.com/product-detail/C1548.html) | Basic | 2 | $0.0016 | 1,471,883 |
| C4〜C13 | CL05B104KO5NNNC（Samsung） | [C1525](https://www.lcsc.com/product-detail/C1525.html) | Basic | 10 | $0.0021 | 38,893,259 |
| C14、C15 | CL05A105KA5NQNC（Samsung） | [C52923](https://www.lcsc.com/product-detail/C52923.html) | Basic | 2 | $0.0039 | 14,832,026 |
| C1、C2 | CL21B105KBFNNNE（Samsung） | [C28323](https://www.lcsc.com/product-detail/C28323.html) | Basic | 2 | $0.0163 | 3,852,543 |
| C3 | CL10A106KP8NNNC（Samsung） | [C19702](https://www.lcsc.com/product-detail/C19702.html) | Basic | 1 | $0.0131 | 7,377,059 |

有料の Extended は 7 枠です。1 枠 $3 で、同じパネルなら台数によらず 1 回だけかかります。区分は、JLCPCB の部品検索が返す Basic、Preferred、Extended の印で決めました。印は変わることがあるので、発注の前に `python pcb/bom.py --fetch` で取り直してください。

### 代理店との価格の比較

JLCPCB の在庫が相場より割高でないかを、DigiKey の 1 個単価と比べました。DigiKey のページは自動取得を断るので、検索サービスに残った 2026 年 12 月の表示です。

| 部品 | JLCPCB の 1 個単価 | DigiKey の 1 個単価 | 比 |
| --- | ---: | ---: | ---: |
| RP2040 | $1.0864 | $0.70 | 1.55 |
| W25Q16JVUXIQ | $1.4725 | $1.85 | 0.80 |
| TLV76733DRVR | $0.6839 | $0.94 | 0.73 |
| SRV05-4 | $0.2037 | $0.43 | 0.47 |
| FH34SRJ-10S-0.5SH(50) | $0.2023 | $0.98（155 円） | 0.21 |

RP2040 だけが相場より高く、差は 1 個 $0.39 です。JLCPCB の外で買って持ち込むと、その手間と送料のほうが高くつきます。残りの品番は 1 個 $0.11 未満なので、比べていません。

### 品番を決めた理由

| 部品 | 選んだ理由 | 替えるときの条件 |
| --- | --- | --- |
| U2 | 2 × 3 mm で高さ 0.60 mm。2 MB は使用量の 46 倍 | 末尾が IQ の品（QE が 1 に固定）。W25Q080 と同じ命令で読めること |
| U3 | 入力の推奨範囲が 16 V まで。セラミックコンデンサでの安定が明記されている | 絶対最大 16 V 以上、高さ 1.45 mm 以下。[挿した瞬間の計算](DESIGN.md#挿した瞬間の電圧)をやり直す |
| U4 | Preferred で枠の費用がかからない。1 個で CC、D+、D−、VBUS を守る | 高さ 1.45 mm 以下 |
| Y1 | 負荷容量 10 pF、±10 ppm。推奨の ABM8-272-T3（C20625731）は JLCPCB の在庫が 0 個 | ESR と C0 から[比を計算](DESIGN.md#水晶)し、1.6 を超えないこと |
| F1 | 高さ 1.25 mm 以下で 0.5 A。Basic と Preferred のヒューズはない | 保持 0.3〜0.75 A、6 V 以上、抵抗 1 Ω 以下 |
| J2、J3 | 高さ 1.0 mm、上下両面の接点。ケースのモデルの箱に入る | 接点が両面にあり、差し込み口の位置が同じこと |
| C1、C2 | 電圧で容量がほとんど減らない。Basic | 替えない |
| R3〜R6 | 27 Ω は Extended。Basic の 2 本を直列にする | 合計 27 Ω ± 1% |
| D1〜D24、D101〜D124 | Basic で 1 個 $0.0099 | 容量 4 pF 以下、高さ 1.45 mm 以下 |

## フットプリントの寸法

自作のフットプリントは、下の図面から取りました。検査は [test_footprints.py](test_footprints.py) にあります。

| フットプリント | 図面 | 図面と違うところ |
| --- | --- | --- |
| USB-C | SHOU HAN p.6 の推奨ランド | 奥の長穴のまわりの銅箔を、基板の端の側だけ 0.25 mm から 0.10 mm に縮めた。長穴の表側は、穴の縁から 0.05 mm より外をレジストで覆った |
| FH34SRJ | Hirose p.4 の推奨ランド | なし |
| PG1316S | Kailh p.1 の推奨ランド | 位置決め穴をケースのモデルと同じ直径 1.24 mm と 1.04 mm にした。SW5 は太いほうの穴がない |

ほかの部品は KiCad 10.0.8 の標準のフットプリントを使います。

## 手はんだと別に買う部品

| 部品 | 1 台の数 | 入手 |
| --- | ---: | --- |
| Kailh PG1316S（CPG1316S01D02） | 48 | JLCPCB の在庫は 0 個。キーボード部品の販売店で買い、手で付ける |
| FPC | 1 | [照会図](jlcpcb/flex.svg)と[製造条件](DESIGN.md#左右をつなぐ-fpc) |
| ポリイミドテープ、厚さ 0.04 mm | 少量 | USB-C のシェルの上に貼る |

## 照合できていないもの

- USB-IF の Type-C の仕様書は、ページを開いて照合していません。範囲と抵抗の値は、ほかの資料の引用と合わせて使っています。
- Hirose のカタログは 2017 年のもので、最新の改訂かどうかは分かりません。
- コンデンサの直流バイアス特性は代表の曲線です。Samsung は下限を公開していません。
- STM32F072 の JLCPCB の価格と在庫は、比較のために 1 回見ただけの値です。
