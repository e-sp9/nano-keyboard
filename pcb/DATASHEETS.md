# 一次資料と部品表

[回路の設計書](DESIGN.md)が使った原典と、回路図の全部品の調達区分です。ページ番号は PDF のページです。

## 一次資料

| 資料 | 版 | 読んだ箇所 |
| --- | --- | --- |
| [Raytac MDBT50Q-1MV2 承認書](https://www.raytac.com/download/index.php?index_id=43) | Ver.K、2022 年 7 月 | 外形 p.7、推奨ランド p.9〜12、禁止域 p.13〜14、端子表 p.16〜19、刻印 p.21、推奨回路 p.37〜48、技適 p.52、製品表示 p.64 |
| [Nordic nRF52840 Product Specification](https://docs.nordicsemi.com/bundle/ps_nrf52840/page/keyfeatures_html5.html) | v1.11 | 消費電流 p.76〜80、電源 p.82〜87、レギュレーター p.155〜157、発振器 p.159〜172、GPIO p.371、送信電流 p.651、SAADC p.676、USB p.852、端子表 p.926〜936、参考回路 p.937〜949、動作条件 p.971、絶対最大定格 p.972 |
| [TI BQ21040](https://www.ti.com/lit/ds/symlink/bq21040.pdf) | SLUSCE2D | 端子 p.3、定格 p.3〜4、電気的特性 p.4〜6、TS p.14、タイマーと終端 p.15、推奨回路 p.17〜18、ランド p.28〜29 |
| [Vishay SiP32431](https://www.vishay.com/docs/66597/sip32431.pdf) | Rev. G | 推奨回路 p.1、定格 p.2、しきい値と端子 p.3、外形 p.12 |
| [Torex XC6206](https://product.torexsemi.com/system/files/series/xc6206.pdf) | ETR0305_004b | 概要 p.1、端子 p.2、定格 p.3、電気的特性 p.4〜5、外形 p.13 |
| [TI DRV5032](https://www.ti.com/lit/ds/symlink/drv5032.pdf) | SLVSDC7H | 端子 p.3、定格 p.4、出力と消費電流 p.5、磁気特性 p.6、ランド p.30〜31 |
| [ST USBLC6-2](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | DS4260 Rev 7 | 端子 p.1、特性 p.2、配線の注意 p.6、ランド p.12〜13 |
| [AOS AO3401A](https://www.aosmd.com/res/datasheets/AO3401A.pdf) | Rev 3.1 | 定格と端子 p.1、しきい値 p.2 |
| [Littelfuse 466](https://www.littelfuse.com/products/fuses/surface-mount-fuses/thin-film-chip-fuses/466) | 2016 年 10 月 | 溶断時間と I²t p.1、外形 p.3 |
| [Epson FC-135](https://download.epsondevice.com/td/pdf/app/FC-135_en.pdf) | Ver2.0 | 特性 p.2、推奨ランド p.4 |
| [Kailh CPG1316S01D02](https://www.kailhswitch.com/uploads/15927/files/CPG1316S01D02-data-sheet.pdf) | 2021 年 1 月の図面 | 図面とランド p.1、定格 p.2、はんだ付け条件 p.6 |
| [SHOU HAN TYPE-C 16P CB0.8 073](https://datasheet.lcsc.com/datasheet/pdf/a7b245053bc71f176d30e4c6f44292bc.pdf) | Rev. A | 定格 p.2、図面と推奨ランド p.6 |
| [u-blox NINA-B3](https://content.u-blox.com/sites/default/files/NINA-B3_DataSheet_UBX-17052099.pdf) | R15 | 構成 p.9〜10、端子 p.24、定格 p.28〜29、外形 p.40 |
| [TI SLVA139](https://www.ti.com/lit/an/slva139/slva139.pdf) | 2003 年 6 月 | P チャネル FET による逆接保護 p.2 |
| [ZMK](https://github.com/zmkfirmware/zmk/tree/603bc3c75759ae59ead26d7e772f91157833a2e8) | コミット `603bc3c` | ボード定義、分割の接続間隔、電池電圧の測定（取り込み 40 µs、ゲイン 1/6） |
| [総務省の技術基準適合証明等の検索](https://www.tele.soumu.go.jp/giteki/SearchServlet?pageID=js01) | 2026 年 12 月 16 日更新分 | 018-180280 と 204-810006 の型式、日付、電波の型式 |

Torex と Littelfuse のサイトは自動取得を拒むため、LCSC が配布する同じ文書の写しを読みました。Raytac のサイトにも接続できず、Ver.K は販売店が配布する写しです。Raytac のサイトには Ver.K より新しい承認書があるので、発注前に差分を確かめます。

USB Type-C の Sink は、CC1 と CC2 をそれぞれ 5.1 kΩ で GND に落とします。この基板は 1% の抵抗を使いました。USB の電圧は、Nordic の仕様書が VBUS の動作範囲とする 4.35〜5.5 V を前提にしています。USB-IF の仕様書そのものはページを照合していません。

## 部品表

数量は基板 1 枚あたりで、1 台に 2 枚使います。機械が読む表は [bom.csv](bom.csv)、在庫の取得結果は [jlc_stock.csv](jlc_stock.csv) です。在庫、分類、単価は 2026 年 12 月 16 日 18 時 22 分（協定世界時）に JLCPCB から取得しました。

| 部品 | 値と型番 | 番号 | 区分 | 数 | JLCPCB の分類 | 在庫 | 単価（USD） |
| --- | --- | --- | --- | ---: | --- | ---: | ---: |
| U1 | MDBT50Q-1MV2 | C5118826 | JLCPCB 実装 | 1 | Extended | 2 | 17.6413 |
| U2 | BQ21040DBVR | C202311 | JLCPCB 実装 | 1 | Extended | 2,201 | 0.3961 |
| U3 | SIP32431DR3-T1GE3 | C141606 | JLCPCB 実装 | 1 | Extended | 11,954 | 0.5767 |
| U4 | XC6206P332MR-G | C5446 | JLCPCB 実装 | 1 | Basic | 709,576 | 0.1292 |
| U5 | DRV5032FADBZR | C140921 | JLCPCB 実装 | 1 | Extended | 148,451 | 0.1701 |
| U6 | USBLC6-2SC6 | C7519 | JLCPCB 実装 | 1 | Extended | 25,630 | 0.1612 |
| Q1 | AO3401A | C15127 | JLCPCB 実装 | 1 | Basic | 923,906 | 0.0789 |
| F1 | 0.75 A、0466.750NRHF | C187594 | JLCPCB 実装 | 1 | Extended | 11,421 | 0.0981 |
| Y1 | 32.768 kHz 9 pF、Q13FC13500003 | C99010 | JLCPCB 実装 | 1 | Extended | 40,353 | 0.1983 |
| J1 | TYPE-C 16P CB0.8 073 | C2906289 | JLCPCB 実装 | 1 | Extended | 34,886 | 0.1011 |
| SW1〜SW24 | PG1316S、CPG1316S01D02 | C42372112 | 手はんだか支給 | 24 | Extended | 0 | — |
| SW25 | TS-1187A-B-A-B | C318884 | JLCPCB 実装 | 1 | Basic | 449,625 | 0.0196 |
| SW26 | MSK12C02 | C431540 | JLCPCB 実装 | 1 | Extended | 237,446 | 0.0515 |
| D1〜D24 | 1N4148WT T4 | C68948 | JLCPCB 実装 | 24 | Extended | 514,354 | 0.0150 |
| D25 | 赤、KT-0603R | C2286 | JLCPCB 実装 | 1 | Basic | 9,847,483 | 0.0076 |
| D26 | KT-0603R | C2286 | 未実装 | 1 | Basic | 9,847,483 | 0.0076 |
| RT1 | 10 kΩ NTC、NCP15XH103F03RC | C77131 | JLCPCB 実装 | 1 | Extended | 299,770 | 0.0165 |
| R3 | 2.2 Ω、0603WAF220KT5E | C22939 | JLCPCB 実装 | 1 | Basic | 221,701 | 0.0029 |
| R4 | 1 kΩ、0402WGF1001TCE | C11702 | JLCPCB 実装 | 1 | Basic | 22,465,574 | 0.0010 |
| R12 | 0402WGF1001TCE | C11702 | 未実装 | 1 | Basic | 22,465,574 | 0.0010 |
| R6 | 4.7 kΩ、0402WGF4701TCE | C25900 | JLCPCB 実装 | 1 | Basic | 16,035,586 | 0.0012 |
| R1、R2 | 5.1 kΩ、0402WGF5101TCE | C25905 | JLCPCB 実装 | 2 | Basic | 9,527,491 | 0.0008 |
| R5 | 6.2 kΩ、0402WGF6201TCE | C25915 | JLCPCB 実装 | 1 | Extended | 218,065 | 0.0030 |
| R8 | 10 kΩ、0402WGF1002TCE | C25744 | JLCPCB 実装 | 1 | Basic | 32,318,793 | 0.0009 |
| R7 | 240 kΩ、0402WGF2403TCE | C64043 | JLCPCB 実装 | 1 | Extended | 195,456 | 0.0012 |
| R10 | 1 MΩ、0402WGF1004TCE | C26083 | JLCPCB 実装 | 1 | Basic | 2,932,742 | 0.0010 |
| R9、R11 | 2.2 MΩ、0402WGF2204TCE | C11490 | JLCPCB 実装 | 2 | Extended | 86,788 | 0.0011 |
| C9、C10 | 12 pF、0402CG120J500NT | C1547 | JLCPCB 実装 | 2 | Basic | 1,874,398 | 0.0019 |
| C4 | 100 nF、CL05B104KO5NNNC | C1525 | JLCPCB 実装 | 1 | Basic | 31,640,012 | 0.0021 |
| C1、C2、C5、C6、C7 | 1 µF 50 V、CL10A105KB8NNNC | C15849 | JLCPCB 実装 | 5 | Basic | 13,418,166 | 0.0087 |
| C3、C8 | 10 µF 10 V、CL10A106KP8NNNC | C19702 | JLCPCB 実装 | 2 | Basic | 8,883,917 | 0.0099 |
| J2、J3 | 電池パッド、SWD パッド | — | 銅箔だけ | 2 | — | — | — |
| JP1〜JP3 | はんだジャンパー | — | 銅箔だけ | 3 | — | — | — |
| TP1〜TP6 | テストパッド | — | 銅箔だけ | 6 | — | — | — |
| H1〜H4 | ねじ穴 | — | 穴 | 4 | — | — | — |

回路図の部品は 100 個です。JLCPCB が実装するのは 59 個で 28 品番、うち Basic が 14、Extended が 14 です。手はんだか支給が 24 個、未実装のランドが 2 個、銅箔だけが 11 個、穴が 4 個あります。JLCPCB が実装する部品の合計は 1 枚あたり 20.09 USD で、そのうちモジュールが 17.64 USD です。

[テスト](test_bom.py)は、この表の元の `bom.csv` が回路図の部品数と一致すること、全部品に区分があること、取得した型番が部品の定義と同じであることを検査します。

## 在庫が少ない部品

基板 20 枚分（10 台分）に足りない部品は 2 つです。回路図の部品を無断で代替品に替えません。

| 部品 | 在庫 | 決めた対応 |
| --- | ---: | --- |
| MDBT50Q-1MV2（C5118826） | 2 | JLCPCB の取り寄せか支給で確保する。NINA-B306-00B（C6127317、在庫 113）は端子配置と厚さが違い、基板の作り直しになるので代替にしない |
| CPG1316S01D02（C42372112） | 0 | 手元で実装する前提で進める。取り寄せと支給の可否は照会文を用意した。CPG1316S01D02-01（C48887637、在庫 0）は押下圧の違う別品で、持ち主が決めるまで使わない |

水晶と TS の抵抗には、在庫が切れたときの代替を決めてあります。

| 部品 | 代替 | 替えるときの変更 |
| --- | --- | --- |
| Y1 Q13FC13500003（9 pF） | Q13FC13500004（C32346、12.5 pF、Basic、在庫 514,068） | C9 と C10 を 18 pF にする |
| R7 240 kΩ | 0402WGF2373TCE（C27001、237 kΩ、在庫 16,836） | なし。TI の指定値そのもの |

## 手はんだと支給の部品

| 部品 | 数 | 入手 |
| --- | ---: | --- |
| PG1316S | 24 | Step 1 の BOM B の販売店。JLCPCB への照会文は下書きの段階で、まだ送っていない |
| 電池、NTC のリード | — | J2 のパッドに手ではんだ付けする |

## 未確認の項目

- Raytac の承認書の最新版と Ver.K の差。
- Samsung CL10A106KP8NNNC の 5.5 V での実効容量。計算の前提は 2.5 µF 以上です。
- SC-70-6、XC6206 の SOT-23、AO3401A の推奨ランド図。データシート本体にはなく、各社の別資料にあります。
- USB-IF の Type-C 仕様書のページ。
