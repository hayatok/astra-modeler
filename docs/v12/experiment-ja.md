# Astra Modeler 0.12.0 の比較を再現する

リポジトリの v0.12.0 で実行します。リリース時の値は [study.json](../../results/v12/study.json) と [frames.zip](../../results/v12/frames.zip) の組です。作り直す場合は別の作業用ディレクトリを使ってください。コマンドは Bash で示します。

## 1. 保存済みの比較結果を確認する

Python 3.12 の標準ライブラリで検査できます。正面の投影、入力の照合値、数値の集計、匿名の採点票と採点した画像の対応、配布 ZIP の中身、GLB の構成などを確認します。

~~~sh
python -S tests/atelier/distribution.py
python -S scripts/check_release.py
~~~

元の画素から縮小色差を計算し直す場合は NumPy と Pillow を入れます。アドオン本体のインストールには必要ありません。検証では Python 3.12、NumPy 2.3.5、Pillow 13.0.0 を使いました。

~~~sh
python -m venv .venv-study
source .venv-study/bin/activate
python -m pip install numpy pillow
python tests/atelier/style.py
python scripts/style_replay.py
~~~

`style_replay.py` は6枚の設定画について、3条件の正面18画像について、12 × 12 と 30 × 30 の顔と頭部を再計算します。計72値です。

## 2. 必要なら画像特徴も再計算する

検証用の [DINOv2 ViT-S/14 の ONNX](https://huggingface.co/Xenova/dinov2-small/resolve/c2bb04a51fab207c420665f1946016107bffc701/onnx/model.onnx) を別途用意します。スクリプトはモデルをダウンロードしません。実験時の SHA-256 は `83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea` です。別の重みは受け付けません。

~~~sh
python -m pip install onnxruntime==1.22.1
export MODEL=/path/to/model.onnx
python scripts/style_replay.py --model "$MODEL"
~~~

30画像の各2領域で、原画に対する60個のコサイン類似度を再計算します。元の絵とレンダーからそれぞれ全体と上下左右を丸めて150 pxずつ除いた正方形を取り、224 × 224 にバイキュービック縮小し、ImageNet の平均と標準偏差で正規化します。最後の隠れ層の先頭トークンを L2 正規化し、内積を取ります。候補別の位置補正、検索、重みの学習は行いません。再計算の許容差はコサインで 0.00003、縮小色差で 0.00011 です。

## 3. Blender で比較に使う立体を作る

配布済み 0.11.0 の拡張 ZIP と、0.12.0 のソースを別プロセスで読み込みます。環境変数 BLENDER に Blender 4.5.10 LTS の実行ファイルを指定します。作成済みの試作フォルダーに重ねて実行しないでください。

~~~sh
export BLENDER=/path/to/blender
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
D=work/reproduce-v12
mkdir -p work
mkdir "$D"
python -m zipfile -e dist/astra_modeler-0.11.0.zip "$D/legacy/astra_modeler"
names=(Cel Wash Jewel Ink Sora Mio)
capture_portraits() {
  "$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/style_capture.py -- "$@" --trace --samples 6
}
capture_portraits "$D/v11" "${names[@]}" --root "$D/legacy" --views front,turn,blink,joy,side
capture_portraits "$D/style-only" "${names[@]}" --lock "$D/v11" --style auto --views front
capture_portraits "$D/v12" "${names[@]}" --style auto --views front,turn,blink,joy,side --game
python scripts/style_report.py "$D" --blind
~~~

各版を空のシーンから作ります。共通のカメラは左右の目頭と目尻の4点の平均を基準に、あごまでの垂直距離を47で割ったスケールで固定します。正面は yaw、pitch、roll が0、斜めは yaw が35度です。887 × 887、Cycles 6サンプルです。入力は[設定画と初期レシピ](../../examples/styles)で、[画像生成時の依頼文](../../examples/styles/prompts.json)を保存しています。計測点と配色、毛束の設計は手作業です。髪や服の形状を画像から全自動で推定する実験は含みません。

`--lock` は旧版で保存した顔の計測点と投影を読み、全49項目が一致した場合のみ進めます。通常の制作では旧版のレシピのコピーと計測済みガイドを使い、再度のフィットを省くことでも画風の効果を分けて見られます。

## 4. 数値を開く前に見比べる

`$D/blind` の各フォルダーには原画、匿名の A と B の正面・斜め、評価票を置きます。表示名の順序は正面ファイルの SHA-256 順です。両方を同じ大きさで確認し、人物の印象、表情と視線、画風、仕上がりの魅力を各1～5で別々に評価してください。理由と残った違いを記録してから集計します。評価者によって判断は異なります。

~~~sh
python scripts/style_report.py "$D" --metrics "$MODEL"
~~~

再計算した結果は新しい `$D/evidence` に出ます。GPU や CPU、Blender の版、実行順、再描画で画素の揺れが生じます。PNG のメタデータやシーン保存時の情報でもハッシュは変わります。開発時の自己評価は[観察記録](../../results/v12/observer.json)です。修正前の画像で採点したため、**採点した当時の A/B は [followup.json](../../results/v12/followup.json) の observed** で対応を確認します。最終版の A/B は study.json にあります。順序が異なる例があります。

- [frames.zip](../../results/v12/frames.zip) に各条件の正面と新旧版の斜めを収録しました。
- [iterations.zip](../../results/v12/iterations.zip) には、最終画像とハッシュが異なる採点時の候補と、手動調整したミオの正面・斜めがあります。残りは frames.zip と共通です。
- [design.zip](../../results/v12/design.zip) にはゲーム調のナオの途中3案が入っています。条件は [design.json](../../results/v12/design.json) にあります。
- 斜めの原画はフィット、画風選択、領域別の計測に使いません。斜めから見た印象の判断と開発中の見直しには利用しました。髪や陰影に反応する特徴類似度と主観の評価は別々に扱います。

## 5. 画風だけの作例とミオの追加案

~~~sh
for art in cel wash jewel ink; do
  capture_portraits "$D/looks/$art" Cel --lock "$D/v11" --style "$art" --views front
done
capture_portraits "$D/refine" Mio --style auto --retouch examples/styles/Mio-retouch.json --views front,turn
~~~

4つの画風を手動で選んだ場合はパレットの設定値を維持します。白黒漫画の出力ではその色を無彩色に変換します。ミオの追加案は[手動の変更箇所](../../examples/styles/Mio-retouch.json)を反映した比較用で、自動版の集計から外しています。

## 6. 出力物とインストールの検査

~~~sh
python tests/atelier/install.py dist/astra_modeler-0.12.0.zip dist/astra-modeler-codex-0.12.0.zip
python tests/atelier/recipes.py dist/Astra-0.12.0-Recipes.zip "$D/recipes.json"
"$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/portable.py -- dist/Astra-0.12.0-Portraits.zip
models=("$D"/v12/{Cel,Wash,Jewel,Ink,Sora,Mio})
"$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/eyelids.py -- "$D/eyelids.json" "${models[@]/%//model.blend}"
"$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/portrait_export.py -- "$D/roundtrip.json" "${models[@]}"
~~~

Khronos の glTF Validator は Node.js の gltf-validator 2.0.0-dev.3.10 で実行しました。PNG と WebGL の確認は Playwright の Chromium、比較画像の JPEG 化は ImageMagick を使いました。

~~~sh
node tests/atelier/portrait_validate.cjs "${models[@]/%//model.glb}" > "$D/gltf.json"
python scripts/style_gallery.py "$D" --verify --check-only
~~~

[検証の結論に戻る](results-ja.md)
