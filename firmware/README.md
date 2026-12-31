# nano v2 のファームウェア（ZMK、有線 USB）

右の基板の RP2040 が 48 キーをすべて読み、USB キーボード 1 台として動きます。書き込みに要るのは USB ケーブルだけです。手順と、実機で確かめる項目と合否は[書き込みと更新の手順](FLASHING.md)にあります。キーマップは US 配列の MacBook と同じ並びで、[キーマップの図](keymap/keymap.html)にまとめました。

実機ではまだ動かしていません。ここに書いた結果は、ソースから 2 回ビルドして同じものができることと、生成されたデバイスツリー、設定、イメージを検査した結果です。無線の v1 のファームウェアは [v1 のコミット](https://github.com/e-sp9/nano-keyboard/tree/545c5ad/firmware)に残しています。

## 構成

| 場所 | 内容 |
| --- | --- |
| [dist/](dist) | 書き込む UF2 が 2 個と SHA-256。入っているソフトウェアのライセンスの原文（[NOTICE.md](dist/NOTICE.md)、[licenses/](dist/licenses)） |
| [boards/e-sp9/nano](boards/e-sp9/nano) | ZMK のボード定義。端子の定義（`nano-pins.dtsi`）は [pinmap.toml](../pcb/pinmap.toml) から生成する |
| [src/watchdog.c](src/watchdog.c) | RP2040 の内蔵ウォッチドッグを動かす |
| [src/behavior_unshifted_tap.c](src/behavior_unshifted_tap.c) | キーマップのビヘイビア。押している Shift を外してキーを 1 回押して離し、Shift を送り直す。JIS モードの `@`、`^`、`:` に使う |
| [keymap/](keymap) | キーマップの生成元。`gen_keymap.py` が `nano.keymap` とキーマップの図を作る。`host_layouts.py` は、US と JIS のホストが各キーで出す文字の表 |
| [keysim/](keysim) | 固定した ZMK のキーマップの C のソースを、ビルド用のコンテナの中で PC 向けにコンパイルし、打ち方の一覧（`scenarios.txt`）を流す。結果は record に残る |
| [tools/](tools) | UF2 の検査と、イメージに入った部品とライセンスの洗い出し |
| [record/](record) | ビルドが生成したデバイスツリーと設定、イメージごとの部品の一覧、keysim の結果。テストはこれを読む |
| [tests/](tests) | 上の全部の検査 |
| [LICENSE](LICENSE) | このフォルダのソースのライセンス（MIT） |

## ビルド

リポジトリのルートで実行します。起動済みの Docker が必要です。作業フォルダは `.scratch/` で、初回は ZMK の約 2.4 GB を取得します。

```sh
sh firmware/build.sh          # ビルドだけ
sh firmware/build.sh record   # ビルドし、dist と record に写す
python -m pytest -q pcb firmware
```

取得が済んでいれば、2 つのイメージと keysim を合わせて約 2 分で終わります。固定したものは次のとおりです。

| 項目 | 値 |
| --- | --- |
| コンテナ | `zmkfirmware/zmk-build-arm@sha256:edb1c953438c6f720ddb79c3762f3972013b7fbbaf4fff3592fc869983e7afc5` |
| ZMK | `603bc3c75759ae59ead26d7e772f91157833a2e8`（2026 年 12 月 6 日）。v1 と同じ |
| Zephyr | `10ba6d0cb38bc3d258775d27982f707599320085`（`v4.1.0+zmk-fixes`） |
| hal_rpi_pico | `7b57b24588797e6e7bf18b6bda168e6b96374264`（Raspberry Pi Pico SDK） |

ほかのモジュールも [west.lock](west.lock) で固定し、1 つでも違えばビルドを止めます。west.lock は v1 から変えていません。イメージごとにビルド用のフォルダを消してから作るので（`west build -p`）、2 回目も 1 回目と同じ手順になります。

## 結果

2026 年 12 月 31 日に続けてビルドし、2 つの UF2 の SHA-256 は毎回一致しました。

| イメージ | 中身 | フラッシュ | RAM | SHA-256 |
| --- | --- | ---: | ---: | --- |
| `nano.uf2` | ふだん使うもの。USB のキーボード | 44,744 B | 14,556 B | `9a0d73b5928b02b396edf29b6a2235ed3f2f8bda14368b5836a30bd1ccce97d4` |
| `nano-logging.uf2` | 同じ動きで、USB のシリアルにログも出す。調べるとき用 | 69,200 B | 27,452 B | `b965d1f49c2a2e7f04316b1b63171d904c23b8181478441ab6cd72ec9e49b0dd` |

どちらも、両端のマクロ枠を MACRO1 `&none`、MACRO2 `&none` とした表から作りました。押しても何も送りません。フラッシュは 2 MB のうち約 2%、RAM は 264 KB のうち約 5% を使います。

[check_images.py](tools/check_images.py) は、マスク ROM が受け取る条件（RP2040 データシート 2.8.4.2 と 2.8.1.3.1）で UF2 を検査します。family ID が 0xE48BFF56 で、番地が 256 バイトずつ隙間なく続き、先頭 252 バイトの CRC-32 が直後の 4 バイトと一致することです。

| イメージ | 先頭 | 終わり（含まない） | ブロック | 2 段目の CRC |
| --- | --- | --- | ---: | --- |
| nano.uf2 | 0x10000000 | 0x1000B000 | 176 | 0xD58F0B07 |
| nano-logging.uf2 | 0x10000000 | 0x10011000 | 272 | 0xD58F0B07 |

ビルドの警告は 2 種類あります。ZMK 本体の設定に由来する `KSCAN` の非推奨の通知と、Zephyr に含まれる RP2040 のデバイスツリーへの書式の指摘です。

## 動きの要点

### USB と電源

| 項目 | 値 | 根拠 |
| --- | --- | --- |
| 名乗り方 | VID 0x1D50、PID 0x615E、製品名 `nano` | ZMK に割り当てられた番号 |
| 申告する最大電流 | 100 mA（`bMaxPower` 0x32）、バスパワー | 基板の最大の見積もりは 74.5 mA（[設計書](../pcb/DESIGN.md)） |
| 無線 | コードも設定も入っていない | `CONFIG_ZMK_BLE=n`。RP2040 に無線の回路はない |
| スリープからの復帰 | キーを押すとホストを起こす | `CONFIG_USB_DEVICE_REMOTE_WAKEUP=y`。ホストが許したときだけ働く |
| フラッシュへの書き込み | 動作中は書かない | 設定の保存の機能を切り、保存用の領域も置いていない |

動作中にフラッシュへ書かないので、いつケーブルを抜いてもファームウェアは壊れません。そのかわり、US と JIS のモードは電源を切ると US に戻ります。

### 外付けの IC を使わない監視

電圧の監視、リセットの延長、停止の検出、チャタリング対策は、どれも RP2040 の内蔵の機能とファームウェアで行います。

| 役目 | 担当 | 設定 |
| --- | --- | --- |
| 電源投入のリセット | RP2040 の内蔵 POR | 変えない |
| 電圧低下のリセット | RP2040 の内蔵 BOR。見るのはコアの 1.1 V | 電源投入のときから有効（データシート 2.12.3）。変えない |
| 停止の検出 | 内蔵ウォッチドッグ | 1 秒ごとに知らせ、4 秒途切れると再起動する |
| チャタリング対策 | ZMK の行列の読み取り | 押すのも離すのも 5 ms（ZMK の既定値） |

ウォッチドッグへの知らせは、行列の読み取りとキーマップを動かすシステムワークキューから送ります。このスレッドが止まれば知らせも止まり、チップが自分で再起動します。RP2040 のウォッチドッグは、ソフトウェアのリセットでは止まりません（データシート 4.7.1）。そのままだと書き込みモードに入った約 4 秒後にチップがリセットされ、UF2 のコピーが途中で切れるおそれがあります。そこで [watchdog.c](src/watchdog.c) は、起動の最初の段階でウォッチドッグを止め、ZMK の準備が終わってから動かし直します。

### 行列の読み取り

列を 1 本ずつ High にし、行を読みます。待ち時間は [pinmap.toml](../pcb/pinmap.toml) の値で、根拠の計算は [circuit.py](../pcb/circuit.py) にあります。

| 設定 | 値 | 計算した必要な時間 |
| --- | ---: | ---: |
| 列を High にしてから読むまで | 3 µs | 0.83 µs |
| 列を Low に戻してから次の列まで | 18 µs | 14.8 µs |
| 12 列の 1 周 | 約 0.25 ms | — |

行のプルダウンは RP2040 の内蔵（50〜80 kΩ）を使うので、Low に戻る時間のほうが長くかかります。

### 書き込みモード

書き込みモードは RP2040 のマスク ROM の機能で、`RPI-RP2` というドライブとして見えます。ROM は書き換えられないので、書き込みに失敗しても USB だけでやり直せます。入り方は次の 3 つです。

| 入り方 | しくみ |
| --- | --- |
| フラッシュが空 | 起動時に 2 段目の CRC が合わず、ROM が約 0.5 秒で USB の書き込みモードに移る（データシート 2.8.1）。届いた基板はこの状態 |
| Adjust 層の書き込みモードのキー | 保持される RAM に目印を書いて再起動し、起動の早い段階で ROM を呼ぶ |
| 基板の BOOT のランド | GND 側とつないだまま USB を挿す。ZMK が動かないときに使う |

### 水晶

水晶の発振を待つ時間は、既定の 1 ms を 64 倍に延ばしました。採用した水晶は、Raspberry Pi の推奨品より起動に必要な利得の見積もりが 1.60 倍大きいためです（[設計書](../pcb/DESIGN.md)）。64 ms の待ちは起動のときに 1 回だけです。

## キーマップ

[keymap/keymap.html](keymap/keymap.html) に、全部の層と操作、JIS 配列のホストで使うときの対応表をまとめました。生成元は [gen_keymap.py](keymap/gen_keymap.py) で、ZMK のキーマップ（[nano.keymap](boards/e-sp9/nano/nano.keymap)）と図を同時に作ります。

| 層 | 入り方 | 中身 |
| --- | --- | --- |
| US_BASE | 既定 | US 配列の MacBook と同じ並び。4 行目は中央から Space、Cmd、Opt の順で、その外側に `` ` `` と Esc、`'` と `-`、両端にマクロ枠 |
| JIS_BASE | Adjust の US⇔JIS | US_BASE に重ねる層。JIS のホストで送るキーが変わる `;`、`'`、`-`、`` ` `` の 4 つと、左の Space だけを置き換える |
| US_LOWER | 左の Space を長押し | 数字と記号。Shift を併用すると、US 配列と同じく `2` で `@`、`-` で `_` が出る |
| JIS_LOWER | JIS モードで左の Space を長押し | US_LOWER と同じ位置、同じ文字。JIS のホストに送るキーだけが違う |
| RAISE | 右の Space を長押し | 移動、F キー、音量と画面の明るさ |
| ADJUST | 左右の Space を両方とも長押し | US⇔JIS、書き込みモード、再起動 |

Cmd、Ctrl、Shift、Opt はどれも独立したキーで、上の層でも同じ位置で働きます。書き込みモードと再起動は、片手でも押せるように Adjust 層の左右の両方に置きました。マイコンは 1 個なので、どちらを押しても nano 全体に働きます。US と JIS のどちらのモードかは RP2040 の RAM だけにあり、再起動したとき（A の位置でも P の位置でも同じ）と、USB ケーブルを抜き差ししたときに US に戻ります。

無線の v1 からの変更は、Adjust 層の 9 キーだけです。接続先の選択 5 個、ペアの消去、出力の切り替え 3 個は、有線では働く相手がないので `&none` にしました。ほかの 5 つの層と、Space の長押し、コンボ、JIS モードの割り当ては 1 キーも変えていません。keysim に同じ打ち方を流した結果も v1 と比べ、違いは 24,067 行のうちこの 9 キーを押す 72 行だけでした。

### Space の長押し

左右の Space は短く押すと Space、長押しするとレイヤーになります。ZMK の hold-tap（`lt_spc`）を使い、設定は ZMK の `app/src/behaviors/behavior_hold_tap.c` の動きに合わせて決めました。

| 設定 | 値 | 理由 |
| --- | --- | --- |
| `flavor` | `balanced` | Space を押したまま別のキーを押して離すと、0.2 秒より前でもその時点でレイヤーに決まる。速打ちで Space を先に離したときは Space のまま。決まるまでに押したキーは、決まったあとに押した順に送る |
| `tapping-term-ms` | 200 | Space だけを押し続けると、押してから 0.2 秒でレイヤーになる。両方の Space を押して Adjust に入るときも、それぞれの Space が押してから 0.2 秒でレイヤーになる。ちょうど 0.2 秒で離したときは、タイマーと離した知らせのどちらが先に処理されるかで、空白にもレイヤーにもなり得る |
| `quick-tap-ms` | 150 | Space を短く押して離し、ほかのキーを打たずに同じ Space をもう一度押したとき、前に押した時刻から 0.15 秒未満（150 ms 未満）なら Space に決まる。0.2 秒を超えて押し続けてもレイヤーにならず、押し続ければ Space がくり返される。150 ms ちょうどからは、ふつうの長押しと同じ判定になる |
| `retro-tap` | 使わない | 同じ Space の前の押下から 150 ms 以上たってから押し、0.2 秒を超えて押し続けた Space は、ほかのキーを押さずに離しても何も入力しない。片方だけでも両方でも、離す順によらない。使うと、両方の Space を長押ししてやめたときに、後から押した方を先に離すと空白が 1 つ入る（押す順と離す順の 4 通りのうち 2 通り） |
| `require-prior-idle-ms` | 使わない | 使うと、文字の直後に押した Space はすぐ Space に決まる。重ね打ちで Lower に入ることは減るが、文字の直後に Lower の数字や記号を打てなくなる |

打鍵の途中で Space が Lower に入ってしまうときは、`gen_keymap.py` の `SPACE_HOLD_TAP` に `require-prior-idle-ms` を加えると、文字の直後の Space はレイヤーに入らなくなります。

ZMK はキーを押した知らせを hold-tap、コンボ、キーマップの順に渡します。Space がまだ決まらないあいだに押したキーは Space が決まってからコンボに届き、コンボもレイヤーが決まったあとの状態で判定します。この順を決めているのは、リンクマップでの位置です。テストは [record](record) の `nano.linked` に記録した番地で、この順を確かめます。

### 英数とかな

D と F を、1 つ目を離す前に、1 つ目を押してから 50 ms 未満のうちに両方押すと英数（HID の LANG2、0x91）、J と K でかな（LANG1、0x90）です。2 つ目が 50 ms ちょうどか、それより遅いときと、2 つ目を押す前に 1 つ目を離したときは、それぞれのキーの文字になります。LalaPad Gen2 と KobitoKey と同じ組み合わせにしました。働くのは US_BASE と JIS_BASE だけです。ZMK の `app/src/combo.c` は、いちばん上の有効な層がコンボの `layers` にあるときだけコンボを判定するので、Lower、Raise、Adjust では D、F、J、K がその層のキーとして働きます。キーの位置番号 15、16、19、20 は、生成のときに Base の D、F、J、K から求めた値です。テストはこの番号を、コンパイルされたデバイスツリーの物理配置と行列の変換に照らし合わせます。速く打つと、pdf の d と f のように 50 ms 未満の間隔で続けて押した 2 文字が英数になることがあります。

macOS と iPadOS は LANG2 と LANG1 を英数とかなのキーとして受け取ります。Android はこれを EISU と KANA のキーとして受け取ります（Linux の `hid-input.c` と Android の `Generic.kl`）。どの機器の日本語入力が切り替わるかは、実機で確かめます。

### マクロ枠

4 行目の左端（MACRO1）と右端（MACRO2）は、自由に割り当てる枠です。初期値はどちらも `&none` で、押しても何も起きません。角のキーは誤って押しやすいので、割り当てが決まるまでは何も送らない値にしました。

割り当ては `gen_keymap.py` の先頭にある `MACROS` の表だけを書き換えて変えます。次は音声入力のアプリに Ctrl+Opt+Space を割り当てたときの例です。

```python
MACROS = {
    "MACRO1": {"binding": "&kp LC(LA(SPACE))", "label": "音声入力", "dts": ""},
    "MACRO2": {"binding": "&none", "label": "", "dts": ""},
}
```

この例は、[test_keymap.py](tests/test_keymap.py) がこの文書から読み取って `MACROS` に当てはめ、キーマップと図を生成して、出荷時の表と同じ検査を行います。ZMK のマクロを使うときは、`binding` にマクロの名前を、`dts` にマクロの定義を書きます。定義の書き方の例は表の上のコメントにあり、テストはこの例も対象です。JIS モードでも枠の割り当ては同じものを送るので、記号を入力するマクロは US 配列のキーで書きます。書き換えたら、次を実行します。

```sh
python firmware/keymap/gen_keymap.py
sh firmware/build.sh record
```

ビルドが終わったら、この文書の「結果」の表の SHA-256 を [dist/SHA256SUMS](dist/SHA256SUMS) に合わせ、表の下の MACRO1 と MACRO2 の値と「押しても何も送りません」の説明を変更後の割り当てに合わせて書き換えます。

記載を更新してから、全体のテストを実行します。

```sh
python -m pytest -q pcb firmware
```

キーマップのテストは、両端が `&none` の出荷時の表をテストの中に別に持ち、これを基準にしています。変わってよいのは、`MACROS` の `binding` が出荷時と違う枠だけです。コンパイルされたキーマップの両端は、`MACROS` に書いた値と比べます。何も送らないことを確かめるのは、`&none` の枠だけです。そのため `MACROS` を書き換えて生成とビルドをやり直しても、[test_keymap.py](tests/test_keymap.py)、[test_keymap_dts.py](tests/test_keymap_dts.py)、[test_keysim.py](tests/test_keysim.py) は失敗しません。出荷するイメージの両端が `&none` であることの裏付けは、[dist/SHA256SUMS](dist/SHA256SUMS)、[record/nano.dts](record/nano.dts)、上の「結果」の表の下の値です。[test_images.py](tests/test_images.py) は、表の下の値が 2 つのイメージ（デバイスツリー）の両端と `MACROS` に一致することと、表の SHA-256 が SHA256SUMS とイメージに一致することを確かめます。

### JIS 配列のホスト（US-on-JIS モード）

ホストの OS の配列を JIS にしている機器では、Adjust 層の US⇔JIS（L の位置）を押してから両方の Space を離すと、JIS モードになります。もう一度同じ操作をすると US に戻ります。JIS モードで使う層は JIS_BASE と JIS_LOWER です。どのキーも US モードと同じ位置、同じ打ち方で、US 配列の刻印どおりの文字が出ます。

| 項目 | 内容 |
| --- | --- |
| 切り替え | `&tog JIS_BASE`。JIS_BASE の左の Space は JIS_LOWER に入り、Adjust は `JIS_LOWER + RAISE` の条件でも有効になる。ZMK はキーを離すとき、押したときの層の割り当てを使うので、切り替えたあとに Space を離しても Lower と Raise は残らない |
| 変わる記号 | US と JIS でキーか Shift の違う 22 の記号（`@` `^` `&` `*` `(` `)` `-` `_` `=` `+` `[` `{` `]` `}` `\` `\|` `;` `:` `'` `"` `` ` `` `~`）。Base の `;`、`'`、`-`、`` ` `` と、Lower の数字と記号のキーで、JIS のホストで同じ文字になるキーを送る |
| Shift の扱い | ZMK の mod-morph で、Shift を押しているかによって送るキーを変える。mod-morph は 15 個で、どれも 1 つのキーだけに置いた（JIS_BASE に 4 個、JIS_LOWER に 11 個）。mod-morph の `mods` と `keep-mods` はどちらも左右の Shift なので、mod-morph は修飾キーを隠さない。Shift の付く記号は、押している Shift のまま JIS のキーを送る。たとえば Shift + `7` は JIS の `6` キーを Shift つきで送る。`'` のように Shift なしで押す記号は、Shift を付けたキー（JIS の `7` キー）を送る |
| Shift を外す 3 つ | `@`、`^`、`:` は、JIS のホストでは Shift なしのキーで出る。Shift + `2`、Shift + `6`、Shift + `;` と、Shift を押したままの Lower の `@` と `^` は、[behavior_unshifted_tap.c](src/behavior_unshifted_tap.c) が Shift を外したキーを 1 回押して離し、押している Shift をすぐ送り直す。Shift を外すのはこの送信のあいだだけで、続けて重ねて打った次のキーには Shift が付く。Shift を押しているときのこの 3 つは、押し続けてもくり返さない |
| 暗黙の Shift | `'`、`` ` ``、`=` のように JIS のホストで Shift 付きのキーになる記号は、キーに Shift を付けて送る。ZMK はこの暗黙の Shift を 1 つしか覚えないので、このキーを押したまま次のキーを押すと、その Shift は外れる。新しく押した瞬間に出る文字は US モードと同じ（keysim で確かめた）。押し続けたときのくり返しは確かめていない |
| 同じキーを使う 2 つの記号 | JIS モードでは、`-` と `=` をどちらも JIS の - キーで送る（`=` は Shift 付き）。ZMK の HID の報告（`hid.c`、`hid_listener.c`）は同じキーを 1 つとしてしか持たないので、重ねて押すと、先に押した方を離した時点で、あとの記号のキーもホストへの報告から消える。新しく押した瞬間の文字は US モードと同じ |
| Cmd、Ctrl、Opt | どの記号でもそのまま送る |
| 電源を入れ直したとき | US に戻る。ZMK は切り替えた層を保存しない。再起動したときも同じ。ケースを閉じても電源は切れないので、ケーブルがつながっているあいだはモードが残る |
| 自動で切り替えない理由 | HID の規格に、ホストの配列をキーボードに伝える仕組みがない |

OS で違うのは `\` だけです。対応表と出典は[キーマップの図](keymap/keymap.html)にあります。

| 記号 | 送るキー | Windows（日本語キーボード） | macOS（JIS） |
| --- | --- | --- | --- |
| `\` | ¥ キー（INT3、0x89） | `\` | `¥`。日本語入力ソースの設定「“¥”キーで入力する文字」を `\` にすると `\` |
| `\|` | ¥ キーと Shift | `\|` | `\|` |
| `_` | ろキー（INT1、0x87）と Shift | `_` | `_`。Shift なしのろキーは、Windows が `\`、macOS が `_` |
| `]`、`}` | NON_US_HASH（0x32）。`}` は Shift も | `]`、`}` | `]`、`}` |

`]` と `}` には、JIS キーボードの ] キー（Enter の左、AT-101 の位置 42）が送る 0x32 を使いました。Windows はこれも 0x31 もスキャンコード 0x2B として扱い（Microsoft の USB HID to PS/2 Scan Code Translation Table）、macOS も両方を同じキー（0x2A）として扱います（Apple の IOHIDFamily の `Cosmo_USB2ADB.c`）。Windows の文字は Microsoft の `kbd106.c` と WDK の `kbd.h`（KBD_TYPE 8）の表、macOS の文字は macOS 27.2.1 で ABC 配列を JIS のキーボードとして引いた値です。USB の HID の番号は USB HID Usage Tables 1.12 によります。[host_layouts.py](keymap/host_layouts.py) にこの表を写し、テストが使います。

ZMK の mod-morph は Shift を隠したまま、そのキーを離すまで待ちます。隠す設定は `hid.c` に 1 つしかないので、c1c7ffa のキーマップでは Shift を押したまま 2 と [ を重ねて打つと [ の Shift まで消え、`{` の代わりに `[` が出ていました。いまは mod-morph で Shift を隠さず、Shift を外すのは behavior_unshifted_tap.c の 1 回の送信のあいだだけです。

ZMK の mod-morph は押されているあいだの割り当てを 1 つだけ覚えます（`behavior_mod_morph.c`）。同じ mod-morph を 2 つのキーから続けて押すと、2 つ目は `Can't press the same mod-morph twice` で断られ、何も入力されません。c5fa79e のキーマップでは JIS_LOWER の `` ` `` と `-`（位置 0 と 30）と、JIS_BASE の 4 行目の `` ` `` と `-`（位置 38 と 46）が同じ mod-morph でした。JIS_LOWER の 4 行目は透過なので、Lower でも 38 と 46 は JIS_BASE のキーとして働きます。そのため JIS モードで Lower の `-` を押したまま 4 行目の `-` を押すと、2 つ目が出ませんでした。いまは [gen_keymap.py](keymap/gen_keymap.py) が層ごと、キーごとに mod-morph を分け、JIS_LOWER の分は `jis_lower_` で始まる名前にしています。[test_keymap_dts.py](tests/test_keymap_dts.py) は、コンパイルされたキーマップのどの層でも 2 つの位置が同じ mod-morph を使わないことを確かめます。

記号のキーを含むショートカットは、JIS モードでは送り方が US モードと変わります。たとえば Cmd+Shift+; は Cmd と : キー、Ctrl+Shift+2 は Ctrl と @ キーになり、Cmd+' は Cmd、Shift、7 キーになります。思いどおりに効かないショートカットは、US モードに戻して試してください。

[test_keymap_dts.py](tests/test_keymap_dts.py) はコンパイルされたデバイスツリーを [zmk_model.py](tests/zmk_model.py) に読ませ、キーを押したときにホストへ送る報告を作ります。zmk_model.py は固定した ZMK の hold-tap、コンボ、キーマップ、条件付きの層、mod-morph、`hid.c`、`hid_listener.c` を、タイマー、取り置いたキーの送り直し、報告を送る箇所まで含めて写したものです。そのうえで、US モードを US 配列のホストで、JIS モードを JIS 配列のホストで使ったときに出る文字が一致することを確かめます。範囲は Base、Lower、Raise、Adjust の 4 つの状態と Shift の有無を組み合わせた 8 通りで、それぞれの状態で押しているキー（Space と左の Shift）を除いた全部の位置です。Base の Shift なしでは 48 キー、Adjust の Shift ありでは 45 キーを試します。macOS の初期設定で違うのは、`\` が `¥` になることだけです。

[keysim](keysim) は固定した ZMK の C のソースを書き換えずに、`nano` のデバイスツリーと Kconfig でビルド用のコンテナの PC 向けにコンパイルし、[scenarios.txt](keysim/scenarios.txt) の 914 の打ち方を流します。コンパイルするのは、上の部分に加え、イベントの受け渡しと [behavior_unshifted_tap.c](src/behavior_unshifted_tap.c) です。ビルドが結果を [record/keysim.txt](record/keysim.txt) に残し、[test_keysim.py](tests/test_keysim.py) が zmk_model.py の結果と 1 行ずつ比べます。比べるのは、押したキー、呼んだビヘイビア、hold-tap の決定、層の切り替え、ホストへの報告と、それぞれの時刻です。test_keysim.py は C の結果から次も確かめます。

| 打ち方 | 確かめること |
| --- | --- |
| Space を 0.5 秒押して離す。左右、US と JIS | 押してから 0.2 秒でレイヤーになり、何も入力しない |
| 両方の Space を 30 ms ずらして押し、ほかのキーを押さずに離す。押す順と離す順の 4 通り、US と JIS | どの順でも何も入力しない。Adjust は 2 つ目を押してから 0.2 秒で有効になる |
| 同じ 8 通りで、離す前に US⇔JIS を押す | モードが入れ替わり、層が残らない |
| 同じ Space を、前に押してから 149 ms と 150 ms でもう一度押す | 149 ms は Space、150 ms は長押しの判定 |
| D と F、J と K を、2 つ目を 49 ms と 50 ms 後に押す | 49 ms は英数とかな、50 ms は 2 つの文字 |
| Shift を押したまま、記号と次のキーを重ねて打つ。左右の Shift、離す順 2 通り、US と JIS | 2 つの文字が US 配列のホストで打ったときと同じ。次のキーには押している側の Shift が付く |
| Ctrl、Opt、Cmd と Shift を押したまま、Lower の 2、6、7 | Ctrl、Opt、Cmd がそのまま付き、記号のあとは Shift も付いている |
| Lower で `-` の 2 つのキー（位置 30 と 46）か `` ` `` の 2 つのキー（0 と 38）を続けて押し、両方を押したままにする。押す順 2 通り、Shift を押さない・先に押す・2 つのキーのあいだで押すの 3 通り、離す順 2 通り、US と JIS の 48 通り | どの順でも、2 つのキーがそれぞれの押下の時刻に新しいキーを送り、US モードを US 配列のホストで打ったときと同じ 2 文字が出る。ZMK のエラーは 0 |
| すべてのキーを 1 回ずつ。上の 8 通りの状態、US と JIS | US と JIS で同じ文字か、同じ報告と動作 |

keysim がエラーのログ（`LOG_ERR`）を出した打ち方は、記録に `error` の行が残り、keysim は失敗で終わります。ビルドもそこで止まります。

keysim と zmk_model.py が扱わない範囲は次のとおりです。

| 範囲 | 扱い |
| --- | --- |
| カーネル | タイマーとワークキューは keysim.c が模したもの。同じ時刻のタイマーと離した知らせは、タイマーを先に処理する |
| 行列の読み取りと USB の送信 | 動かさない。キーの位置を直接入れ、送る報告を記録する |
| 再起動、書き込みモード | ビヘイビアが呼ばれたことを記録するだけ |
| マクロ | マクロ枠に ZMK のマクロを入れたときの `behavior_queue.c` は動かさない。呼ばれたことを記録するだけ |
| くり返し | ホストがキーをくり返す動きは扱わない。暗黙の Shift と、同じキーを使う 2 つの記号（上の表）で、押し続けたときの動きは確かめていない |

## 検査

`python -m pytest -q pcb firmware` が次を確かめます。

| テスト | 内容 |
| --- | --- |
| [test_zmk_config.py](tests/test_zmk_config.py) | 生成されたデバイスツリーと設定。48 キーのそれぞれが、端子割り当てと回路図をたどって正しいスイッチとダイオード 1 組に届くこと。待ち時間、USB だけの構成、動作中に書き込まないこと、申告する電流、2 MB のフラッシュ、水晶の待ち時間、書き込みモードとウォッチドッグの順序 |
| [test_images.py](tests/test_images.py) | イメージの SHA-256、UF2 の番地と CRC。検査の道具が、壊したイメージを見つけること。「結果」の表の下に書いたマクロ枠の値が、イメージと `MACROS` に一致すること |
| [test_keymap.py](tests/test_keymap.py) | 修飾キー、上の層、Adjust 層、JIS 用の層が US 用の層に沿うこと。mod-morph が 1 つのキーにだけあること。マクロ枠が `MACROS` の表だけで変わること（両端が `&none` の出荷時の表を基準にする）。今の表、出荷時の表、この文書の `MACROS` の例、マクロの例の 4 つで、生成と同じ検査が成り立つこと。keymap と図が生成元と同じこと、図と文書のリンク |
| [test_keymap_dts.py](tests/test_keymap_dts.py) | コンパイルされたキーマップ。テストに手で書いた 4 行 12 列の配列（Base の 46 キー、Lower、Raise、Adjust、Space の層とパラメーター）と 22 の記号を打つ位置に一致すること。Space の長押しの設定と層、US⇔JIS が両向きに切り替わって層が残らないこと、コンボの位置と層と Kconfig、リスナーの順、22 の記号と押していない全部のキーが US と JIS のホストで同じ文字になること。mod-morph が修飾キーを隠さず、どの層でも 2 つの位置で同じ mod-morph を使わないこと。両端が `MACROS` の値で、`&none` の枠は何も送らないこと。図の 6 つの層の 48 キーの表示が、US と JIS の両方のモードで、コンパイルされたキーマップの実際の動きと同じこと |
| [test_keysim.py](tests/test_keysim.py) | ZMK の C のソースでの結果（[record/keysim.txt](record/keysim.txt)）が zmk_model.py と 1 行ずつ同じこと。エラーが 0 のこと。Space の長押し、両方の Space、quick-tap とコンボの境目、Shift を押したままの重ね打ち、同じ記号の 2 つのキーを続けて押した結果。c5fa79e のように mod-morph を共有させた模型では、2 つ目の文字が JIS の 24 通りすべてで消えること |
| [test_flashing_doc.py](tests/test_flashing_doc.py) | 手順書のファイル名、USB の番号、電流、時間が、イメージと回路図と初回通電の手順に一致すること |
| [test_licenses.py](tests/test_licenses.py) | [dist/NOTICE.md](dist/NOTICE.md) の表に、イメージに入った部品がすべてあり、各行の原文のファイルがあること |
| [test_pinmap_firmware.py](../pcb/test_pinmap_firmware.py) | 端子割り当て、回路図、デバイスツリーの行と列が 3 つとも同じこと。行列の位置が机の上の位置と一致すること |

## 端子を入れ替えたとき

`pcb/pinmap.toml` を直し、次を実行します。端子割り当て、回路図、デバイスツリーの一致が崩れると、テストが失敗します。

```sh
python kicad/gen_schematic.py
python firmware/gen_devicetree.py
sh firmware/build.sh record
python -m pytest -q pcb firmware
```

ビルドし直したら、この文書の結果の表を [dist/SHA256SUMS](dist/SHA256SUMS) に合わせて更新します。
