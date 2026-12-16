# 一次資料と部品表

[回路の設計書](DESIGN.md)が使った原典と、回路図の全部品の調達区分です。ページ番号は PDF のページです。

## 一次資料

| 資料 | 改訂 | 読んだ箇所 |
| --- | --- | --- |
| [Raytac MDBT50Q-1MV2 承認書](https://www.raytac.com/document/act.php?act=1&index_id=44) | Ver.L、2023 年 5 月 | 外形 p.7、推奨ランド p.9〜10、禁止域 p.11〜13、端子表 p.14〜17、刻印 p.19、推奨回路 p.35〜46、技適 p.50、製品表示 p.62 |
| [Nordic nRF52840 Product Specification](https://docs.nordicsemi.com/bundle/ps_nrf52840/page/keyfeatures_html5.html) | v1.11 | 消費電流 p.76〜80、電源の監視と電源低下の比較器 p.84〜90、比較器の設定 p.97、レギュレーターとリセットのしきい値 p.155〜157、発振器 p.159〜172、GPIO p.371、送信電流 p.651、SAADC p.676、USB p.852、端子表 p.926〜936、参考回路 p.937〜949、動作条件 p.971、絶対最大定格 p.972 |
| [TI BQ21040](https://www.ti.com/lit/ds/symlink/bq21040.pdf) | SLUSCE2D | 端子 p.3、定格 p.3〜4、電気的特性 p.4〜6、起動の流れ p.10〜12、CHG と LED p.13、TS p.14、タイマーと終端 p.15、推奨回路 p.17〜18、発熱 p.23、ランド p.28〜29 |
| [Vishay SiP32431](https://www.vishay.com/docs/66597/sip32431.pdf) | Rev. G | 推奨回路 p.1、定格 p.2、しきい値と漏れ電流と端子 p.3、外形 p.12 |
| [Torex XC6206](https://product.torexsemi.com/system/files/series/xc6206.pdf) | ETR0305_004b | 概要 p.1、端子 p.2、定格 p.3、電気的特性とドロップアウトの定義（注 5）p.4〜5、外形 p.13 |
| [TI DRV5032](https://www.ti.com/lit/ds/symlink/drv5032.pdf) | SLVSDC7H | 端子 p.3、定格 p.4、出力と消費電流と検出周期 p.5、磁気特性 p.6、ランド p.30〜31 |
| [ST USBLC6-2](https://www.st.com/resource/en/datasheet/usblc6-2.pdf) | DS4260 Rev 7 | 端子 p.1、特性 p.2、配線の注意 p.6、ランド p.12〜13 |
| [AOS AO3401A](https://www.aosmd.com/res/datasheets/AO3401A.pdf) | Rev 3.1 | 定格と端子 p.1、しきい値と漏れ電流 p.2 |
| [AOS AO3400A](https://www.aosmd.com/res/datasheets/AO3400A.pdf) | Rev 3.1 | 定格と端子 p.1、しきい値と漏れ電流 p.2 |
| [Littelfuse 466](https://www.littelfuse.com/products/fuses/surface-mount-fuses/thin-film-chip-fuses/466) | 2016 年 10 月 | 溶断時間と I²t p.1、外形 p.3 |
| [Epson FC-135](https://download.epsondevice.com/td/pdf/app/FC-135_en.pdf) | Ver2.0 | 特性 p.2、推奨ランド p.4 |
| [TDK B57861S（S861）](https://www.tdk-electronics.tdk.com/inf/50/db/ntc/NTC_Mini_sensors_S861.pdf) | 2018 年 1 月 | 外形 p.2、品番と公差 p.3、抵抗温度特性 8016 番 p.6 |
| [Samsung の部品ライブラリ](https://weblib.samsungsem.com/mlcc/mlcc-ec-data-sheet.do?partNumber=CL21A225KBQNNN) | 2026 年 12 月 17 日に取得 | CL21A225KBQNNN、CL21B225KAFVPN、CL21A475KAQNNN、CL10A106KP8NNN、CL10A105KB8NNN、CL21A106KAYNNN の直流バイアス特性、温度特性、厚さ |
| [ADI AN-171](https://www.analog.com/en/resources/app-notes/an-171.html) | Internet Archive の 2026 年 6 月 6 日の写し | 充電器がある場合の逆接保護。N チャネルの回路と P チャネルの回路（図 7〜9 の説明） |
| [TI SLVA139](https://www.ti.com/lit/an/slva139/slva139.pdf) | 2003 年 6 月 | P チャネル FET による逆接保護の基本 p.2 |
| [ABLIC S-8261](https://www.ablic.com/en/doc/datasheet/battery_protection/S8261_E.pdf) | Rev.5.5 | 電池の保護 IC の代表例。過放電後の端子間の抵抗 p.8〜9、状態の説明 p.19 |
| [USB 2.0 の仕様書](https://www.usb.org/document-library/usb-20-specification) | Revision 2.0 | 7.2.1 節（100 mA の単位負荷）、7.2.3 節（サスペンド）、7.2.4.1 節（突入電流と 10 µF）、表 7-7 |
| [Kailh CPG1316S01D02](https://www.kailhswitch.com/uploads/15927/files/CPG1316S01D02-data-sheet.pdf) | 2021 年 1 月の図面 | 図面とランド p.1、定格 p.2、はんだ付け条件 p.6 |
| [SHOU HAN TYPE-C 16P CB0.8 073](https://datasheet.lcsc.com/datasheet/pdf/a7b245053bc71f176d30e4c6f44292bc.pdf) | Rev. A | 定格 p.2、図面と推奨ランド p.6 |
| [KENTO KT-0603R](https://datasheet.lcsc.com/datasheet/pdf/011ec3e8cb1e825f6961d29bc4db4c7a.pdf) | 承認図 | 端子の番号と極性の印 p.2、逆耐圧 p.3 |
| [JLCPCB の製造条件](https://jlcpcb.com/capabilities/pcb-capabilities) | 2026 年 12 月 17 日に取得 | 外形の寸法公差 |
| [u-blox NINA-B3](https://content.u-blox.com/sites/default/files/NINA-B3_DataSheet_UBX-17052099.pdf) | R15 | 構成 p.9〜10、端子 p.24、定格 p.28〜29、外形 p.40 |
| [ZMK](https://github.com/zmkfirmware/zmk/tree/603bc3c75759ae59ead26d7e772f91157833a2e8) | コミット `603bc3c` | ボード定義、分割の接続間隔、電池電圧の測定（取り込み 40 µs、ゲイン 1/6、12 ビット、整数の mV への丸め） |
| [総務省の技術基準適合証明等の検索](https://www.tele.soumu.go.jp/giteki/SearchServlet?pageID=js01) | 2026 年 12 月 16 日更新分 | 018-180280 と 204-810006 の型式、日付、電波の型式 |

自動取得できなかった資料は、次の写しで読みました。

| 資料 | 読んだ写し |
| --- | --- |
| Torex XC6206、Littelfuse 466 | LCSC が配布する同じ文書 |
| Raytac の承認書 Ver.L | 回路レビューで取得された写し（全 73 ページ）。端子表の 61 個の名前と、低周波専用の印 21 個が [pinmap.toml](pinmap.toml) と同じことを確かめた。Ver.K との違いは、改訂履歴によると 2 章の図の更新だけ |
| ADI AN-171 | Internet Archive の写しの本文。回路図の画像は取得できていない |
| KENTO KT-0603R の端子番号 | 2 系統の回路レビューがそれぞれ承認図を読んだ結果による |

USB Type-C の Sink は、CC1 と CC2 をそれぞれ 5.1 kΩ で GND に落とします。この基板は 1% の抵抗を使いました。USB の電圧は、Nordic の仕様書が VBUS の動作範囲とする 4.35〜5.5 V を前提にしています。USB-IF の Type-C の仕様書そのものは、ページを照合していません。

## 部品表

数量は基板 1 枚あたりで、1 台に 2 枚使います。機械が読む表は [bom.csv](bom.csv)、在庫の取得結果は [jlc_stock.csv](jlc_stock.csv) です。在庫、分類、単価は 2026 年 12 月 16 日 21 時 31 分（協定世界時）に JLCPCB から取得しました。

| 部品 | 値と型番 | 番号 | 区分 | 数 | JLCPCB の分類 | 在庫 | 単価（USD） |
| --- | --- | --- | --- | ---: | --- | ---: | ---: |
| U1 | MDBT50Q-1MV2 | C5118826 | JLCPCB 実装 | 1 | Extended | 2 | 17.6413 |
| U2 | BQ21040DBVR | C202311 | JLCPCB 実装 | 1 | Extended | 2,201 | 0.3961 |
| U3 | SIP32431DR3-T1GE3 | C141606 | JLCPCB 実装 | 1 | Extended | 11,954 | 0.5767 |
| U4 | XC6206P332MR-G | C5446 | JLCPCB 実装 | 1 | Basic | 709,559 | 0.1292 |
| U5 | DRV5032FADBZR | C140921 | JLCPCB 実装 | 1 | Extended | 148,451 | 0.1701 |
| U6 | USBLC6-2SC6 | C7519 | JLCPCB 実装 | 1 | Extended | 25,121 | 0.1613 |
| Q1、Q2 | AO3401A | C15127 | JLCPCB 実装 | 2 | Basic | 923,445 | 0.0789 |
| Q3 | AO3400A | C20917 | JLCPCB 実装 | 1 | Basic | 1,386,067 | 0.0781 |
| F1 | 0.75 A、0466.750NRHF | C187594 | JLCPCB 実装 | 1 | Extended | 11,421 | 0.0981 |
| Y1 | 32.768 kHz 9 pF、Q13FC13500003 | C99010 | JLCPCB 実装 | 1 | Extended | 40,353 | 0.1983 |
| J1 | TYPE-C 16P CB0.8 073 | C2906289 | JLCPCB 実装 | 1 | Extended | 34,886 | 0.1011 |
| SW1〜SW24 | PG1316S、CPG1316S01D02 | C42372112 | 手はんだか支給 | 24 | Extended | 0 | — |
| SW25 | TS-1187A-B-A-B | C318884 | JLCPCB 実装 | 1 | Basic | 449,099 | 0.0196 |
| SW26 | MSK12C02 | C431540 | JLCPCB 実装 | 1 | Extended | 237,353 | 0.0515 |
| D1〜D24 | 1N4148WT T4 | C68948 | JLCPCB 実装 | 24 | Extended | 514,354 | 0.0150 |
| D25 | 赤、KT-0603R | C2286 | JLCPCB 実装 | 1 | Basic | 9,846,357 | 0.0076 |
| D26 | KT-0603R | C2286 | 未実装 | 1 | Basic | 9,846,357 | 0.0076 |
| R15、R16 | 0 Ω、0402WGF0000TCE | C17168 | JLCPCB 実装 | 2 | Basic | 14,535,170 | 0.0010 |
| R3 | 3.9 Ω、0603WAF390KT5E | C23020 | JLCPCB 実装 | 1 | Extended | 50,152 | 0.0032 |
| R4、R17、R18 | 1 kΩ、0402WGF1001TCE | C11702 | JLCPCB 実装 | 3 | Basic | 22,463,860 | 0.0010 |
| R12 | 0402WGF1001TCE | C11702 | 未実装 | 1 | Basic | 22,463,860 | 0.0010 |
| R1、R2 | 5.1 kΩ、0402WGF5101TCE | C25905 | JLCPCB 実装 | 2 | Basic | 9,520,409 | 0.0008 |
| R5 | 7.5 kΩ、0402WGF7501TCE | C25918 | JLCPCB 実装 | 1 | Extended | 746,073 | 0.0020 |
| R8、R13 | 10 kΩ、0402WGF1002TCE | C25744 | JLCPCB 実装 | 2 | Basic | 32,311,761 | 0.0009 |
| R11 | 150 kΩ、0402WGF1503TCE | C25755 | JLCPCB 実装 | 1 | Extended | 639,789 | 0.0011 |
| R7 | 220 kΩ、0402WGF2203TCE | C25767 | JLCPCB 実装 | 1 | Extended | 375,513 | 0.0011 |
| R9 | 330 kΩ、0402WGF3303TCE | C25778 | JLCPCB 実装 | 1 | Extended | 559,481 | 0.0013 |
| R14 | 1 MΩ、0402WGF1004TCE | C26083 | JLCPCB 実装 | 1 | Basic | 2,931,327 | 0.0010 |
| R10 | 2.2 MΩ、0402WGF2204TCE | C11490 | JLCPCB 実装 | 1 | Extended | 86,748 | 0.0011 |
| C9、C10 | 12 pF、0402CG120J500NT | C1547 | JLCPCB 実装 | 2 | Basic | 1,873,593 | 0.0019 |
| C4 | 100 nF、CL05B104KO5NNNC | C1525 | JLCPCB 実装 | 1 | Basic | 31,628,766 | 0.0021 |
| C5、C6、C7 | 1 µF 50 V、CL10A105KB8NNNC | C15849 | JLCPCB 実装 | 3 | Basic | 13,415,132 | 0.0087 |
| C1、C2 | 2.2 µF 50 V、CL21A225KBQNNNE | C377773 | JLCPCB 実装 | 2 | Basic | 1,096,435 | 0.0274 |
| C3 | 4.7 µF 25 V、CL21A475KAQNNNE | C1779 | JLCPCB 実装 | 1 | Basic | 1,733,395 | 0.0203 |
| C8 | 10 µF 10 V、CL10A106KP8NNNC | C19702 | JLCPCB 実装 | 1 | Basic | 8,882,027 | 0.0099 |
| J2、J3 | 電池パッド（4 個）、SWD パッド（5 個） | — | 銅箔だけ | 2 | — | — | — |
| JP3、JP4 | はんだジャンパー。JP3 は短絡、JP4 は開 | — | 銅箔だけ | 2 | — | — | — |
| TP1〜TP8 | テストパッド | — | 銅箔だけ | 8 | — | — | — |
| H1〜H4 | ねじ穴 | — | 穴 | 4 | — | — | — |

回路図の部品は 107 個です。JLCPCB が実装するのは 65 個で 32 品番、うち Basic が 16、Extended が 16 です。手はんだか支給が 24 個、未実装のランドが 2 個、銅箔だけが 12 個、穴が 4 個あります。JLCPCB が実装する部品の合計は 1 枚あたり 20.28 USD で、そのうちモジュールが 17.64 USD です。R6、RT1、JP1、JP2 は、回路レビューを受けて削除したので欠番になっています。

[テスト](test_bom.py)は、この表の元の `bom.csv` が回路図の部品数と一致すること、全部品に区分があること、取得した型番が部品の定義と同じであることを検査します。

## レビューを受けて加えた品番

1 回目のレビューのあとに加えた品番です。どれも在庫が 37 万個以上あり、基板 20 枚分に対して不足はありません。

| 部品 | 番号 | 分類 | 在庫 |
| --- | --- | --- | ---: |
| Q3 AO3400A | C20917 | Basic | 1,386,067 |
| R15、R16 0 Ω | C17168 | Basic | 14,535,170 |
| R5 7.5 kΩ | C25918 | Extended | 746,073 |
| R11 150 kΩ | C25755 | Extended | 639,789 |
| R7 220 kΩ | C25767 | Extended | 375,513 |
| R9 330 kΩ | C25778 | Extended | 559,481 |
| C3 4.7 µF 25 V | C1779 | Basic | 1,733,395 |

Q2 は Q1 と同じ AO3401A、R13 は R8 と同じ 10 kΩ、R17 と R18 は R4 と同じ 1 kΩ で、品番は増えていません。

2 回目のレビューのあとに替えた品番です。3 つとも、基板 20 枚分に対して不足はありません。

| 部品 | 前の品番 | 新しい品番 | 分類 | 在庫 |
| --- | --- | --- | --- | ---: |
| C1、C2 | CL10A105KB8NNNC（1 µF 50 V 0603、C15849） | CL21A225KBQNNNE（2.2 µF 50 V 0805、C377773） | Basic | 1,096,435 |
| R3 | 0603WAF220KT5E（2.2 Ω、C22939） | 0603WAF390KT5E（3.9 Ω、C23020） | Extended | 50,152 |
| R14 | 0402WGF2204TCE（2.2 MΩ、C11490） | 0402WGF1004TCE（1 MΩ、C26083） | Basic | 2,931,327 |

1 µF の C15849 は C5、C6、C7 に、2.2 MΩ の C11490 は R10 に残ります。2.2 Ω の C22939 は使わなくなりました。R3 は Basic の品から Extended の品に変わっています。比較した候補のうち、4.7 Ω（C23164）は Basic で在庫 538,481 個、3.3 Ω（C22979）は Extended で 97,239 個、X7R の 2.2 µF（C472818）は Extended で 1,173 個でした。選んだ理由は[設計書](DESIGN.md#usb-入力の過電圧と挿入時の過渡)にあります。

基板の NTC（C77131）、4.7 kΩ（C25900）、6.2 kΩ（C25915）、240 kΩ（C64043）は、1 回目のあとから使っていません。品番の数は、最初の 28 から 30、32 と増えました。

## 在庫が少ない部品

基板 20 枚分（10 台分）に足りない部品は 2 つです。回路図の部品を無断で代替品に替えません。

| 部品 | 在庫 | 決めた対応 |
| --- | ---: | --- |
| MDBT50Q-1MV2（C5118826） | 2 | JLCPCB の取り寄せか支給で確保する。NINA-B306-00B（C6127317、在庫 113）は端子配置と厚さが違い、基板の作り直しになるので代替にしない |
| CPG1316S01D02（C42372112） | 0 | 手元で実装する前提で進める。取り寄せと支給の可否は照会文を用意した。CPG1316S01D02-01（C48887637、在庫 0）は押下圧の違う別品で、持ち主が決めるまで使わない |

載せ替えと代替を決めてある部品です。

| 部品 | 載せ替えか代替 | 替えるときの変更 |
| --- | --- | --- |
| Y1 Q13FC13500003（9 pF） | Q13FC13500004（C32346、12.5 pF、Basic、在庫 513,799） | C9 と C10 を 18 pF にする |
| R15、R16 0 Ω | 0402WGF270JTCE（C25100、27 Ω、Extended、在庫 354,687） | USB の比較試験で 1 枚だけ載せ替える。結果で既定を決め直す |

## 手はんだと支給の部品

| 部品 | 数 | 入手 |
| --- | ---: | --- |
| PG1316S | 24 | Step 1 の BOM B の販売店。JLCPCB への照会文は下書きの段階で、まだ送っていない |
| 電池 | 1 | Step 1 の BOM B。最初の試作は 302535（36 × 24.5 × 3 mm）。仕様書で[使える電池の条件](DESIGN.md#使える電池の条件)の全部の行を確かめる。NTC を内蔵した 3 線式は使わない |
| 電池に貼る NTC　TDK B57861S0103F040 | 1 | 電子部品の通信販売（Digi-Key、Mouser、RS など）。10 kΩ ±1%、B25/100 = 3988 K ±1%。リード 2 本が電池から電気的に独立している品。B 定数の公差が 0.3% の B57861S0103F045 でもよい。在庫は確かめていない |
| ポリイミドテープ | 少量 | NTC を電池の側面に貼る |

NTC は B 定数で充電できる温度の範囲が変わります。指定と違う品を使う場合は、[circuit.py](circuit.py) の表を差し替えて計算し直してください。B 定数が 3380〜3435 の品（Murata NXFT15XH103、SEMITEC 103AT-2 など）では、0 °C を下回っても充電が始まり得ます。

## 未確認の項目

- Raytac の承認書 Ver.L の原本。読んだのは写しです。
- コンデンサの直流バイアス特性の下限。Samsung が公開しているのは代表曲線です。
- SC-70-6、XC6206 の SOT-23、AO3401A と AO3400A の推奨ランド図。データシート本体にはなく、各社の別資料にあります。
- USB-IF の Type-C の仕様書のページ。
- 電池に貼る NTC の国内での在庫と価格。
