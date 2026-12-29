# 0.10.0 の検証を再現する

目的に応じて、保存済みの記録の再計算と、実際の再生成を選べます。以下はリポジトリのルートで実行する Bash の例です。新しい出力先と、信頼できるソース・ファイルを使います。Python の最適化でアサーションを外さないでください。

5人の集計（接地試験のレイだけは留め具を直して再検査）は [初期候補の ZIP](../../examples/atelier/challenge/frozen) によるものです。正式版から全工程を再実行すると、ベルトや着色の修正で差が出ます。[追加確認](../../results/v10/supplement.json) はナギ、レイ、ユラが対象です。撮影時の ZIP は [capture-inputs.zip](../../results/v10/capture-inputs.zip) に保存し、配布版との差が手引きの1文字のみであることを照合します。以下の再生成手順は現行の配布版を使います。

## 保存済みの結果を調べる

Python 3.12 の標準ライブラリで実行できます。配布 ZIP をソースと照合し、前後の画像から保存した領域マスクを読み直します。全身の比較、ソラの見直し、コハクの制作記録は別々に検査します。

~~~bash
python scripts/package.py --check
python -S tests/atelier/distribution.py
python scripts/check_release.py
mkdir -p work
python scripts/release.py work/preview
python scripts/release.py work/preview --check
~~~

[study.json](../../results/v10/study.json) に設定画、身体、カメラ、各方向の重なりと輪郭、顔の目印、姿勢、GLB の記録があります。[masks.zip](../../results/v10/masks.zip) の画像は、濃い青灰が共通、朱色が設定画のみ、青緑がモデルのみ、背景がどちらにも属さない部分です。[extra-masks.zip](../../results/v10/extra-masks.zip) は比較後に作り直したソラと追加制作のコハク用です。展開範囲や色を変えると再計算が失敗します。

[recipes.json](../../results/v10/recipes.json) はインストールした拡張で8件を操作した記録です。[validation.json](../../results/v10/validation.json) が試験条件と集計、[geometry.json.gz](../../results/v10/geometry.json.gz) が形状・ポーズ試験の元データです。結果の照合では Blender を再実行しません。

## インストールと操作

~~~bash
python scripts/test_platform.py --blender /path/to/blender
~~~

毎回新しい Blender ユーザーディレクトリを使います。4.3.2、4.5.10 LTS、5.0.1、5.2.0 LTS を個別に実行できます。拡張の検証とインストール、保存したシーンの再読み込み、Codex 用 ZIP の生成、アトリエの操作、輪郭・顔・SVG、GLB の書き戻しを確認します。完成レシピ8点は以下の追加検査で毎回 Blender を起動し直し、配布した拡張の「読み込み → 毛束の設計 → 別シーンに生成 → 検査 → 書き出し」の順で作り直せます。CI の `--download` は対象環境の固定版を取得してハッシュを照合する場合に使います。`--examples` を追加すると、インストールの検査に続けてコハクの .blend を単独で読み込み、8点のレシピをインストール済み拡張で再生成します。次のコマンドではレシピの検査だけを再現できます。

~~~bash
mkdir -p work
BLENDER=/path/to/blender-4.5.10 python tests/atelier/recipes.py dist/Astra-0.10.0-Recipes.zip work/recipes.json
~~~

## 同じ設定画で新旧を比較する

収録値では Linux の Blender 4.3.2 を使いました。v0.9.0 は保管している配布 ZIP を SHA-256 で照合して使います。先に拡張をインストールする必要はありません。描画は CPU で時間がかかるので、一人から試せます。

~~~bash
export BLENDER=/path/to/blender-4.3.2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
mkdir -p work/results
python scripts/atelier_examples.py work/first --characters Nagi --height 640 --quick --no-review
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/drawings.py
python scripts/atelier_examples.py work/study --baseline --characters Nagi Rei Yura Sora Mei
python scripts/atelier_report.py work/study work/results/study.json
~~~

最初の短い例は作業確認用です。全比較には短縮オプションを使いません。入力は [examples/atelier](../../examples/atelier) の PNG、人物名の小文字の JSON、末尾が -v09、-guide、-portrait の各 JSON です。ユラには moon.svg、yura-locks.svg と、作り直す前の yura-start.json も使います。

ユラの前髪は、輪郭合わせ前の体型を固定し、hair-start/recipe.json と、設計段階の別案 hair-start/fringe-option.json を使って5方向ずつ撮影します。fringe-before と fringe-after で同じ5方向を照合し、変更した1束と自動的に動く毛先、設計時と生成後の虹彩の隠れ方を study.json の fringe_trial で確認できます。

### 比較後の試作を別に保存する

~~~bash
python scripts/atelier_sora.py work/study/Sora
python scripts/atelier_challenge.py work/extra
python scripts/atelier_colour.py work/extra work/colour
python scripts/atelier_extras.py work/study work/extra work/colour work/results
~~~

ソラの手直しは [sora/design.py](../../examples/atelier/sora/design.py) で、比較モデルの編み込みの中心軸を変え、細い毛先と表情の調整を加えます。コハクの制作手順は [事前に決めた条件](../../examples/atelier/challenge/protocol.md) と [challenge/design.py](../../examples/atelier/challenge/design.py) を参照してください。制作記録の再実行には challenge/frozen に保管した初期候補を使い、そのレシピを正式版で読み直して着色の有無だけを変えます。初期候補は実験の再現専用です。インストールには dist の配布物を使います。追加の試作は新旧比較の平均値を変更しません。完成時の JSON を使うときは `work/results/Astra-0.10.0-Recipes.zip` を展開します。

`work/colour/colour.json` は撮影時の記録です。着色前後と .blend を開き直したときの GLB は `python scripts/atelier_colour.py work/extra work/colour --check` でも照合できます。検証結果のフォルダーとコハクの作例 ZIP の colour.json には `streams` を追加しています。UV の境界で頂点が増えても比較できるように、三角形の各頂点に対応する属性をインデックス順に読み出します。形状とスキンのほか、疎な形式の表情変位を展開し、骨とモーションのハッシュも記録します。

## 造形と動きの再検査

Blender 4.5.10 LTS の例です。6人目のコハクと比較後のソラは次の5人の集計に含めていません。配布物の作成環境や Blender の実装でファイルのバイト列やピクセルは変わることがあります。再生成したファイル同士を対応させてください。

~~~bash
LTS=/path/to/blender-4.5.10
mkdir -p work/evidence
models=(work/study/{Nagi,Rei,Yura,Sora,Mei}/model)
files=("${models[@]/%//model.blend}")
run_atelier_test() {
    local test_name="$1"
    shift
    "$LTS" -b -t 3 --factory-startup --disable-autoexec --python-exit-code 1 -P "tests/atelier/$test_name.py" -- "$@"
}
run_atelier_test roundtrip "${models[@]}" >work/evidence/roundtrip.log
run_atelier_test eyelids work/evidence/eyes.json "${files[@]}"
run_atelier_test present work/evidence/feet.json "${models[@]}"
run_atelier_test framing work/evidence/framing.json "${files[@]}"
run_atelier_test bends work/bends "${files[@]}"
cp work/bends/bends.json work/evidence/
run_atelier_test sweep work/evidence/sweep.json "${models[@]}"
run_atelier_test stress work/evidence/body.json
run_atelier_test matrix work/evidence/matrix.json
run_atelier_test sight work/evidence/matrix.json work/evidence/forecast.json
run_atelier_test fringes work/evidence/fringes.json
~~~

- roundtrip は .blend 内の形状と読み戻した GLB の各頂点位置を、0、1.05、1.29、2.46 秒で照合します。UV の境界を複製した頂点があります。
- bends は同じ姿勢で補助骨への重みを上下の骨に半分ずつ移した対照を作ります。sweep は書き出した手振りを100 Hzで再生し、身体の自己交差、UV の境界、肘と膝の断面を調べます。
- stress は身体の端に近い設定、matrix は髪と衣装を含む組み合わせ、sight は設計段階での判定と生成後の判定の一致、fringes は目が隠れやすい前髪の別案を検査します。
- `work/evidence` にプラットフォーム検査のログを `platform-4.3.2.log` などの名前で1版につき1ファイル残します。スクリプトの標準出力をリダイレクトして作れます。

## ゲーム用ファイルとオフライン画面

ここからは開発用の追加ツールを使います。表示を伴う検査には OpenGL と Vulkan、ブラウザには WebGL 2 が必要です。今回の環境では Linux、Mesa、仮想ディスプレイで実行しました。通常の生成ではこれらの検査用パッケージをインストールする必要はありません。

- Node.js 24、sharp 0.35.5、gltf-validator 2.0.0-dev.3.10 を使いました。ポスターには Noto Sans CJK JP を使います。
- Godot 4.7.2 を環境変数 GODOT か godot4 コマンドで指定します。Forward+ と Compatibility の両方で画像を出し、エディターでの再読み込みも検査します。
- Python 用 Playwright 1.62.0 と Chromium を使いました。別のインストール先を使う場合は CHROMIUM で指定します。

~~~bash
npm install --prefix work --no-save sharp@0.35.5 gltf-validator@2.0.0-dev.3.10
export NODE_PATH="$PWD/work/node_modules"
node tests/atelier/validate.cjs "${models[@]/%//model.glb}"
node tests/atelier/validate.cjs work/colour/{plain,model,reopen}/model.glb
python tests/atelier/godot.py work/study work/godot --editor --paint
cp work/godot/godot.json work/evidence/
python tests/atelier/godot.py work/colour work/k-engine --editor --paint --challenge
mkdir -p work/k-tests
cp work/k-engine/godot.json work/k-tests/
run_atelier_test roundtrip work/colour/model >work/k-tests/roundtrip.log
run_atelier_test eyelids work/k-tests/eyes.json work/colour/model/model.blend
run_atelier_test present work/k-tests/feet.json work/colour/model
run_atelier_test framing work/k-tests/framing.json work/colour/model/model.blend
run_atelier_test sweep work/k-tests/sweep.json work/colour/model
python scripts/atelier_evidence.py work/k-tests work/colour work/results --kohaku
~~~

**色のない比較**では、全身の出力を保存した状態から別セッションで読み直します。色と輪郭線を外して Workbench で撮影します。撮影による変更はモデルに保存しません。

~~~bash
mkdir -p work/sculpture
for who in Nagi Rei
do
    "$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/clay.py -- "work/study/$who" "work/sculpture/$who" 1400
    cp "work/sculpture/$who/proof.json" "work/results/clay-$who.json"
done
node scripts/atelier_posters.cjs work/sculpture work/results clay
node scripts/atelier_posters.cjs work/study work/results
node scripts/atelier_posters.cjs work/bends work/results bends
node scripts/atelier_posters.cjs work/godot work/results engine
node scripts/atelier_posters.cjs work/study/Yura work/results design
node scripts/atelier_posters.cjs work/study/Sora work/results sora
node scripts/atelier_posters.cjs work/extra work/results kohaku
node scripts/atelier_posters.cjs work/colour work/results paint
node scripts/atelier_posters.cjs work/colour work/results playback work/k-engine
~~~

### 配色と顔の仕上げを切り分ける

顔の調整後のレイを基準に、配色と光を変えた案、さらに目元と毛束も見直した案を撮影します。全身を含む4方向の確認画像のほかに、設定画に合わせた3方向と顔の拡大図が得られます。各案に使うカメラは同じです。見直し案のガイドでは視線に限って手動で変更しています。影の6パスは look.json に保存済みです。

~~~bash
mkdir -p work/looks
base=work/study/Rei/portrait-after
for variant in colour look
do
    frame=frame
    if [ "$variant" = look ]
    then
        frame=look-frame
    fi
    python astra_modeler/agent.py atelier --recipe "examples/atelier/rei/$variant.json" \
        --guide "examples/atelier/rei/$frame.json" --drawing examples/atelier/Rei.png \
        --against "$base" --height 800 --samples 8 --views front portrait quarter profile \
        --require-pass -o "work/looks/$variant"
done
node scripts/atelier_posters.cjs "$base" work/results looks work/looks
cp work/looks/looks.json work/results/
~~~

この検査は各案のレシピとカメラを照合し、基準と配色案では顔の目印の一致も確認して、圧縮前の各 PNG の透明度と RGB を比べます。ギャラリーにはこの段階で用意した work/looks を渡します。同一環境でレシピを使って2案を再生成したところ、計16枚の8,809,120画素は RGBA の値が一致しました。Blender の PNG には撮影日時や描画時間も入るため、ファイルのハッシュは一致しません。保存されたレシピに含まれるのは制作条件です。照合時の視線とカメラは別途ガイドに保存しています。

[Codex の手順](codex-ja.md) の鼻の影の比較は、同ページの最後のコマンド2行と [soft.svg](../../examples/atelier/rei/soft.svg) を使います。出力先をそれぞれ rei-a、rei-b としてから、次のコマンドで両方の GLB と図を確認できます。

~~~bash
PYTHONPATH=scripts python - <<'PY'
from pathlib import Path
from atelier_colour import channels

a, b = (channels((Path(folder) / "model.glb").read_bytes()) for folder in ("rei-a", "rei-b"))
assert {key for key in a if a[key] != b[key]} == {"file", "image"}
PY
node scripts/atelier_posters.cjs rei-a work/results shadow rei-b
~~~

### 作例の確認画面を組み立てる

**作例の確認画面**はリポジトリの dist を上書きせずに組み立てられます。以下の5人分の編集用 ZIP は開発用の任意出力です。GitHub Release の編集用 ZIP はコハク1人分です。

~~~bash
review=work/results/Astra-0.10.0-Review-ja.html
demo=work/results/Astra-0.10.0-Kohaku-ja.html
node scripts/atelier_gallery.cjs work/study "$review" work/results/study.json work/bends work/godot work/looks
node scripts/atelier_kohaku.cjs work/extra work/colour "$demo"
python scripts/atelier_kit.py plans work/study work/curves
python scripts/atelier_kit.py build work/study work/curves work/results/study.json "$review" work/Kit.zip
python scripts/atelier_kit.py verify work/Kit.zip
python scripts/atelier_kit.py kohaku work/extra work/colour "$demo" work/Kohaku.zip
python scripts/atelier_kit.py verify-kohaku work/Kohaku.zip
run_atelier_test portable work/Kohaku.zip work/Kit.zip
python -m zipfile -e work/Kohaku.zip work/demo
python tests/atelier/kohaku.py "$demo" work/extra work/ui work/colour
python tests/atelier/kohaku.py work/demo/index.html work/extra work/bundled-ui work/colour
python tests/atelier/hair_board.py work/colour/plan work/edit
python tests/atelier/board.py work/study/Nagi/model work/marks-ui
python tests/atelier/gallery.py "$review" work/gallery work/study
python tests/atelier/player.py work/demo work/playback
~~~

portable は ZIP 内の各 .blend を1つずつ空の場所へ移し、拡張も隣のファイルもない状態で開きます。表情やカーブを変更し、画像がファイル内に保存されていることを確認します。確認画面のテストでは表示サイズを変え、毛束や表情を操作し、ブラウザから保存した生成条件と GLB を元のデータと照合します。好みの比較では機械的に決めた順でボタンを押し、左右を正しく集計できるかを試します。得票の記録としては使えません。

### 画像での局所修正を再生成する

前の節で保存したナギの pins.json を使います。全身の脚をドラッグして左右に反映し、顔のアップでは部位の照会だけを行います。ピンは撮影時のモデルとカメラに結び付いています。保存した pins.json と対応する .blend を組み合わせます。

~~~bash
python astra_modeler/agent.py atelier work/study/Nagi/model/model.blend --pins work/marks-ui/pins.json --no-render --require-pass -o work/picked
python astra_modeler/agent.py atelier --recipe work/picked/proposal.json --views front portrait knees --against work/study/Nagi/model --height 1800 --samples 8 --glb --motion --require-pass -o work/revised
~~~

work/picked/selection.json の部位名と work/revised/revision.json のカメラ別の差を確認します。元のファイルは保持されます。

### コハクで品質だけを変える

正式版で生成した着色後のコハクを使います。設定を変えたコピーを新しい出力先に生成し、比較に使った画像が元の出力と一致すること、髪の設計が同じことをポスター作成時に検査します。

~~~bash
mkdir -p work/studio
python - <<'PY'
import json
from pathlib import Path
recipe = json.loads(Path("work/colour/model/recipe.json").read_text(encoding="utf-8"))
assert recipe["quality"] == "game"
recipe["quality"] = "studio"
Path("work/studio.json").write_text(json.dumps(recipe), encoding="utf-8")
PY
python astra_modeler/agent.py atelier --recipe work/studio.json --height 1800 --samples 8 --views portrait hand knees turn --glb --motion --against work/colour/model --require-pass -o work/studio/model
node tests/atelier/validate.cjs work/studio/model/model.glb
run_atelier_test roundtrip work/studio/model
node scripts/atelier_posters.cjs work/studio/model work/results density work/colour/model
~~~

## 記録をまとめる

~~~bash
python scripts/atelier_evidence.py work/evidence work/study work/results
~~~

配布ファイルの一括版は `scripts/release.py` が配布用11ファイルをそのまま格納し、展開後の照合用に内側の `SHA256SUMS.txt` を添えます。GitHub Release の外側の `SHA256SUMS.txt` は一括版 ZIP 自体を含む12ファイルが対象です。両者の一覧は異なります。検証結果の Markdown のみ、単独でダウンロードしても図と出典を開けるようリンクをリリースタグに固定しています。

この処理は試験記録の照合に加え、リポジトリの配布ファイルの SHA-256 を記録します。作業中の試験用 ZIP は配布物として扱いません。別のパッケージで生成した試験を組み合わせたり、同じ出力ディレクトリを再利用したりすると、整合性チェックに失敗することがあります。
