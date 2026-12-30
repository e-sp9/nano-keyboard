# nano v2 の配置と発注前の確認

試作 1 台分は左右をつないだパネル 1 枚です。**発注前に J1 の張り出し、固定脚の長穴、特注 FPC の加工条件について工場から回答をもらってください。** 末尾に英文の下書きを置きました。照会も発注もまだです。

## 発注前の確認表

| 確認する人 | 確認すること | 合格の条件 |
| --- | --- | --- |
| 工場 | レールと基準マークのない 2 種類の基板を一緒に実装できるか | J1 が奥に 0.90 mm 張り出しても Economic の裏面実装 1 件で受け付ける |
| 工場 | J1 の奥の長穴 2 個 | 外形から銅箔まで 0.20 mm を確保したまま、端側の銅箔幅 0.10 mm を許容する。通常の下限は 0.18 mm |
| 工場 | RP2040 の放熱パッドと 0.40 mm ピッチの端子 | 鉛フリー HASL で実装できる。放熱用の貫通ビア 4 本を含め、必要な加工と追加料金が分かっている |
| 工場 | FPC の切れ目、端の厚さ、繰り返し曲げ | 下記の寸法を加工でき、動かす用途での材料と試験条件が分かっている |
| 発注者 | 外形と見積もり | 外形公差 ±0.10 mm を指定し、追加料金を入れても[上限](DESIGN.md)に収まる |
| 発注者 | 実装プレビュー | 裏面 94 点。下表の 1 番端子、J1 の開口、J2 と J3 の向き、ダイオードの帯が合う |
| 組み立てる人 | 試験片と SW5 | 太いピンだけを切り、シェルに 0.04 mm の絶縁フィルムを貼っても押下できる。設計上の残りは 0.01 mm |
| 組み立てる人 | 初回の試作 | [通電と書き込み](BRINGUP.md)、48 キー、開閉、USB の両向き接続を実機で確認してから台数を増やす |

[パネルのガーバーと穴](jlcpcb/nano-panel.zip)、[BOM](jlcpcb/BOM.csv)、[CPL](jlcpcb/CPL.csv)を同じ注文に使います。指定は 2 層、厚さ 0.80 mm、緑のレジスト、鉛フリー HASL です。ペーストは裏面用だけです。J1 の固定脚 4 本にはペースト開口がないので、工場でのはんだ付けの可否と費用も確かめてください。スイッチは別に購入し、手ではんだ付けします。

## 分割と配置

[単板のファイル](../kicad/nano/nano.kicad_pcb)にはケースを開いた位置に左右を並べてあります。合わせ目を x = 0、4 行の中央を y = 0 とし、右と奥を正にしています。[パネル](../kicad/nano/panel.kicad_pcb)は左だけを外へ 0.20 mm 移し、間隔を 2.00 mm に広げました。外形は 203.50 × 67.15 mm です。

合わせ目の y = −25、−4、15 mm に幅 5.20 mm のつなぎがあります。つなぎの両側に直径 0.50 mm のめっきなしの穴を 0.78 mm 間隔で 7 個ずつ並べました。V カットはありません。基板を支えて 3 か所を切り離し、ばりを削ってください。FPC が通る y = 23〜31 mm には切り跡が残りません。

| 場所 | 配置と配線 |
| --- | --- |
| 表 | SW1〜SW24 と SW101〜SW124。SW5 だけ太いピンの穴を省いた専用ランド |
| 裏の右奥 | J1 から F1、C1・C2、U3 の順に給電。USB の 2 本は U4、R5・R6、R3・R4 を通って U1 に入る |
| U1 の周り | U2 と C13 は QSPI 側。Y1 の直下を他の信号線が横切らない。放熱ビアは 4 つのペースト開口の間に配置 |
| 合わせ目 | ステンレス板の下に裏面銅箔、ビア、ランドを置かない。ナットの周囲は両層とも銅箔を避ける |
| 左右の手前 | J2 と J3 の差し込み口はともに奥向き。右の n 番を左の 11 − n 番につなぐ |

信号線の最小幅を 0.15 mm、銅箔間の最小間隔を 0.13 mm とし、ビア 259 本はすべて穴径 0.30 mm、外径 0.50 mm にそろえました。USB の差動インピーダンスと波形は未測定です。

## 裏面の回転

角度は裏面を正面から見た反時計回りです。CPL の座標はガーバーと同じく表から見たパネルの左下が原点で、単位は mm です。J1 は差し込み口から手前へ 4.74 mm 移した点を実装中心に使います。

| 部品 | 基板上の向き | CPL の角度 | CPL の中心 (X, Y) | 裏から見た目印 |
| --- | ---: | ---: | --- | --- |
| U1 | 0° | 0° | 178.95, 40.90 | 1 番が左上 |
| U2 | 0° | 270° | 183.40, 48.65 | 1 番が左上 |
| U3 | 180° | 180° | 166.85, 55.90 | 1 番が右下 |
| U4 | 0° | 180° | 178.35, 56.60 | 1 番が左上 |
| J1 | 180° | 180° | 178.35, 63.31 | 口は奥。A5 は中心より右 |
| J2 | 180° | 180° | 110.85, 5.10 | 1 番が左。ケースの x = 11.25 |
| J3 | 180° | 180° | 92.65, 5.10 | 1 番が左。ケースの x = −6.75 |

[回転の検査](test_layout.py)は LCSC 番号ごとに EasyEDA の部品データから控えた 1 番端子（J1 は A5）の座標を使います。CPL の角度と中心から端子の位置を求め、裏面の反転を戻して全 94 点を KiCad のランドと照合します。U2 と U4 はライブラリの 0° が違うので角度を補正しました。工場側のプレビューは未確認です。

## 検査の範囲

[生成プログラム](../kicad/layout/build.py)は[配置](../kicad/layout/plan.py)と[配線の頂点](../kicad/layout/traces.json)から基板を再生成します。配線の 3 要素の行はネット名とビアの x、y、それ以外はネット名、層（裏 0、表 1）、幅、折れ点の順です。回路図と同名の作業用コピーで両方の基板に DRC をかけ、未配線と回路図との差も検査します。

各基板で除外したのは、スイッチの実装領域に入る H1〜H4、H101〜H104 の穴 8 個と、SW5 の下にある J1 の固定脚 4 個です。ナットと位置決め柱は基板に収まり、J1 の上には絶縁フィルムを挟みます。個々の除外をプロジェクトに記録し、ほかの違反があれば生成を止めます。

[干渉検査](../kicad/layout/fit.py)では単板の外形と機構穴を読み、ケースの `board()` と形が違う部分の体積を左右別々に測りました。差は右が 0.00000053 mm³、左が 0.00000048 mm³ です。スイッチとコネクタにはケースの立体を使い、ほかの裏面部品はランドと部品を包む直方体に高さ 0.10 mm の余裕を加えました。FPC の可動範囲には 0.50 mm の余裕を取り、検査には幅 0.90 mm、厚さ 0.10 mm の帯と厚さ 0.295 mm の差し込み部を使っています。

アルミ版と印刷版を 0°、30°、60°、90°、135°、180° で検査しました。キーを離した状態と 1.80 mm 押し込んだ状態の計 24 条件で、スレッドとばねを含む干渉体積はどれも 0.000 mm³（判定は 0.001 mm³ 未満）です。加工のばらつき、はんだの盛り上がり、FPC の寿命は実物で確かめる必要があります。

[表裏の配線](images/board.png)・[ケースとの断面](images/assembly.png)・[回路図と FPC](images/schematic.png)

## JLCPCB への照会と発注備考の下書き

**Subject**  DFM review for a two-design mouse-bite panel and a separate dynamic flex

Hello JLCPCB team,

Could you confirm the following three items and quote any additional charges before we order?

1. We plan to order a 203.50 × 67.15 mm panel with two different keyboard halves joined by three 5.20 mm mouse-bite tabs. The gap is 2.00 mm. There are no rails, fiducials or V-cuts. Can you assemble 94 parts on the bottom only as one Economic PCBA job? J1 (C2906289) is a mid-mount USB-C receptacle whose mouth projects 0.90 mm beyond the rear edge. Please confirm handling clearance and whether the four 0.30 mm thermal vias in U1's exposed pad require any extra process.
2. At the two rearmost plated slots of J1, the edge-facing annular ring is 0.10 mm wide, below the usual 0.18 mm. Copper remains 0.20 mm from the board edge. Can you accept this local exception and preserve the top mask openings 0.05 mm beyond the slots? Please also confirm whether you can solder all four shell tabs without paste apertures and quote any extra cost. Please do not move the slots, enlarge the lands or change the outline without approval.
3. Please quote the separate U-shaped, single-sided 10-conductor dynamic flex in flex.svg and flex.json. Each leg splits into five 0.90 mm ribbons on 1.00 mm centres, with four 0.10 × 45.25 mm internal laser slots per leg. Can you hold a 0.310 mm copper setback from each slit with 18 µm copper, 0.090 mm traces and 0.100 mm spaces? We need 0.070 mm finished flex and reverse PI stiffeners adding 0.225 mm including adhesive, for a nominal 0.295 mm at both ends. Can you guarantee 0.27–0.33 mm after bonding? Please advise on slot end radii, dimensional tolerances, copper suitable for repeated sideways flexing, bend testing and any additional production files required.

**Order notes**

Two copper layers, 0.80 mm FR-4, green mask, lead-free HASL, precision outline ±0.10 mm. Keep the halves joined. Use the bottom paste layer and the supplied BOM and CPL only. Leave all 48 top switches unpopulated. Keep both FPC sockets facing the same direction. Please hold production for our approval if any change to the panel, mask or assembly tier is needed.

Thank you.
