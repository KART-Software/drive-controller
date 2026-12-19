# main-pcb (新 Drive Controller 基板)

Teensy 4.1 を載せる Drive Controller の基板。回路図も基板もスクリプトで白紙から作る。
仕様と決めたことは `docs/spec.md`、部品の出どころは `docs/parts.md`。

![部品面の 3D](docs/images/3d.jpg)

## 配線

106 × 88 mm、2 層。赤が部品面、青が裏面の線で、黒い丸はビア。GND のベタ (両面) は描いていない。部品の色はブロックごと。

![配線の図](docs/images/wiring.svg)

KiCad で見るときは `kicad/drive_controller.kicad_pro` を開き、基板エディターで `kicad/drive_controller.kicad_pcb` を開く。
配線の考え方は `docs/spec.md` §5.14、コネクタのピンの並びは §5.13。

## 3D

部品はすべて部品面に載る。裏面は線とベタだけ。

![裏面の 3D](docs/images/3d-bottom.jpg)

KiCad の基板エディターで「表示」→「3D ビューアー」(Alt+3) を開くと、回しながら見られる。
Teensy、G2 (モータードライバ)、ADC モジュール、XA コネクタなどは KiCad の標準ライブラリに 3D の形が無いので、3D ビューアーには出ない。
上の図では、箱を組み合わせたおおよその形で補ってある (`tools/figures.py`)。

基板を変えたら、図も作り直す:

```bash
python3 tools/figures.py            # build_pcb.py のあとに。docs/images/ の 3 枚を作る
```

## 使っているもの

| もの | 使う所 | 備考 |
|---|---|---|
| KiCad 10 (`kicad-cli`) | ERC・DRC、ネットリストの書き出し、回路図の PDF、記号ライブラリの形式の更新 | 10.0.9 (ライブラリも 10.0.9) で確かめている。CI と同じ版にする |
| KiCad 10 (Python の `pcbnew`) | 基板の組み立て (`tools/pcb.py`、`route.py`、`routes.py`、`build_pcb.py`) | KiCad に付いてくる。下の注意を参照 |
| KiCad 10 の標準ライブラリ (記号・フットプリント) | 抵抗・コンデンサなど、`lib/` に無い部品 | 既定は Linux の `/usr/share/kicad/symbols`・`footprints`。ほかの場所なら環境変数 `KICAD10_SYMBOL_DIR`・`KICAD10_FOOTPRINT_DIR` で指す |
| KiCad 10 の標準の 3D モデル | 3D の図 (`tools/figures.py`) | 入れていないと、抵抗や IC が図に出ない。Linux では別のパッケージ (`kicad-packages3d`) |
| Python 3 | すべてのスクリプト | 標準ライブラリだけ (`pathlib`、`json`、`re`、`subprocess`、`heapq` など)。pip で入れるものはない |

経路探索 (A*) や回路図・基板ファイルの読み書きは、すべて `tools/` の自前のコード。
pip のパッケージを使わないので、`pyproject.toml` や `requirements.txt` は置いていない。
図は SVG (基板) と PDF (回路図) で出すので、人が見るのはブラウザや PDF ビューアで足りる。

AI (Claude など) が図を見るときだけ、`tools/to_png.py` で PNG にする。生成と確認には要らない。
この変換に使う道具は何でもよく、今は SVG をヘッドレスの Google Chrome、PDF を `pdftoppm` (poppler-utils) で変換している。
手元に無ければ、別の道具 (rsvg-convert、Inkscape など) に替えてよい。

### `pcbnew` の注意

- `pcbnew` は KiCad 本体 (C++) を Python から呼ぶためのもので、KiCad と切り離せない。PyPI には無く、KiCad を入れて付いてくるものを使う。
  - Linux: KiCad のパッケージが OS の Python に入れる。`/usr/bin/python3` で動かす (Ubuntu 24.04 では 3.12)。
  - Windows・macOS: KiCad に付いてくる Python で動かす。
- uv や venv の Python からは見えない。使うなら `--system-site-packages` 付きで、KiCad と同じ版の Python で作る
  (例: `uv venv --system-site-packages --python /usr/bin/python3`)。
- PyPI の `kicad-python` (`kipy`) は、動いている KiCad にプロセス間通信でつなぐ新しい API。KiCad を開かずに基板ファイルを作るこの作りには使っていない。
- KiCad は `pcbnew` を新しい API へ置き換える方針。KiCad の版を上げるときは、`pcbnew` がまだ使えるかを確かめる。

## 動かし方

このフォルダ (`hardware/main-pcb/`) で:

```bash
python3 tools/gen_lib.py            # lib/ (この基板専用の記号とフットプリント) を作る
python3 tools/build_sch.py          # kicad/ の回路図を作り、ERC と照合 2 種をかける (終了コード 0 なら全部通っている)
python3 tools/build_sch.py --pdf    # さらに out/sch/ に回路図の PDF
python3 tools/build_pcb.py          # kicad/ の基板を作る: 配置 → 配線 → ベタ → 保存 → DRC → 図 (out/pcb/board.svg)
python3 tools/build_pcb.py --block motor    # そのブロックだけの基板を out/pcb/blocks/ に作って DRC
python3 tools/build_pcb.py --box 80,50,106,70   # その範囲 (x0,y0,x1,y1) の拡大図 out/pcb/zoom.svg も出す
python3 tools/fab.py               # build_pcb.py のあとに。out/fab/ に発注ファイル (ガーバーの zip、JLC 向けの BOM と実装位置)

python3 tools/to_png.py out/pcb/board.svg   # AI が図を見るときだけ: PNG にする (PDF も可)
```

基板は回路図のネットリストから作るので、回路図を変えたら `build_sch.py` → `build_pcb.py` の順に動かす。
どちらも、問題が 1 つでもあれば終了コードが 1 になる (`build_sch.py` は ERC と照合、`build_pcb.py` は DRC・回路図との食い違い・未接続・置けなかった線や部品)。

develop への PR では、GitHub Actions (`.github/workflows/main-pcb.yml`) が KiCad 10.0.9 の公式イメージの中で同じ手順で作り直し、
`lib/`・`kicad/` がコミットと違えば失敗にする。発注ファイル (`tools/fab.py` の出力) と ERC・DRC の結果は artifact `main-pcb-fab` (30 日) に出る。
生成物を変えたら、手元で作り直してからコミットする。

ERC に「The current configuration does not include the symbol library」が並ぶときは、KiCad の標準ライブラリの表がまだ無い。
KiCad を一度起動して回路図エディターを開き、標準のライブラリの表を作ってから動かし直す。

## 構成

```
floorplan.py      位置の決まっている部品と、各ブロックの原点
blocks/*.py       ブロックごとの配置と配線 (ブロックの中の相対座標)
trunks.py         ブロックのあいだの配線
art/              部品面のシルクに入れるロゴの画像 (tools/logo.py が読む。置き場所は floorplan.py の TITLE)
tools/            生成と確認のスクリプト (使い方は各ファイルの先頭)
lib/              生成物: 記号 (dc.kicad_sym) とフットプリント (dc.pretty)
kicad/            生成物: KiCad のプロジェクト、回路図、基板。ライブラリ表は ../lib を指す
docs/             spec.md (仕様と決定の記録)、parts.md (部品)、images/ (この README の図。tools/figures.py が作る)
out/              生成物: DRC / ERC の結果と図 (git に入れない)
```

## ライセンスの確認 (2026-12-14)

- **KiCad の標準ライブラリ** (回路図と基板のファイルに写し込まれる記号・フットプリント、3D データへの参照):
  CC-BY-SA 4.0 だが、ライブラリを使った設計と、そこから作ったファイルには条項 3 (表示・同じライセンス) を適用しない例外が付いている。
  ライブラリそのものを集めて配るのでなければ、表示もライセンスの指定も要らない。3D データはファイルを入れず、`${KICAD10_3DMODEL_DIR}` を指すだけ。
- **`lib/` の記号とフットプリント**: すべて `tools/symbols.py`・`footprints.py` からこのフォルダで作ったもの。寸法はメーカーの資料・
  販売ページの登録ランド・実物の載っている基板 (出どころは `docs/parts.md`)。ほかのライブラリのデータは写していない。
- **自作 ADS8688A モジュール** ([ORyomei/ads8688a-module](https://github.com/ORyomei/ads8688a-module)): CERN-OHL-P-2.0 (制限の少ないもの)。外形とランドの寸法だけを使う。
- **道具**: KiCad (GPL) の `pcbnew` を import して使うが、KiCad 本体はこのリポジトリに入れない。生成した回路図・基板のファイルには
  KiCad のライセンスはかからない。Python の標準ライブラリのほかに、ほかの人のコードは入れていない。
- **`art/kart_logo.png`**: チーム (KART) のロゴ。ユーザーから受け取ったもの (2026-12-20)。

配置と配線の正は `floorplan.py`・`blocks/`・`trunks.py` の表。`kicad/` の回路図と基板を KiCad で手で直したら表に戻し、
白紙から作り直して同じ結果になるかを確かめる。
