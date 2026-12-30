# 髪の比較を再現する ｜ Astra Modeler 0.13.1

対象は同じ4人を描いた[設定画6枚](../../examples/styles)です。ナオの3画風は同一人物として扱います。すべてを開発時に見ています。旧版の比較相手は 0.13.0 の配布レシピで、今回の原画に合わせて完成させたモデルです。評価と選定の考え方は[比較結果](results-ja.md)にまとめています。

## 手元の PNG で数値を確かめる

タグ `v0.13.1` のソースのルートに移動します。以下は Bash での例です。最初の2行は Python 3.12 の標準ライブラリだけで実行できます。

~~~sh
python -S tests/atelier/distribution.py
python -S scripts/check_release.py
~~~

[frames.zip](../../results/v131/frames.zip) には正面と斜めのレンダーが3条件、合計36枚あります。次の例は新しい仮想環境で各画像のハッシュを確認し、原画と18枚の正面画像から外形を再計測します。Blender は不要です。

~~~sh
python -m venv .venv-hair
source .venv-hair/bin/activate
python -m pip install numpy pillow
python scripts/hair_replay.py
~~~

頭部の特徴量も再計算する場合だけ、[DINOv2-S/14 の ONNX 版](https://huggingface.co/Xenova/dinov2-small/blob/c2bb04a51fab207c420665f1946016107bffc701/onnx/model.onnx)をローカルに用意します。重みの SHA-256 は `83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea` です。アドオンと配布モデルには含まれません。実行時の自動ダウンロードや API 呼び出しはありません。

~~~sh
python -m pip install onnxruntime==1.22.1
MODEL=/path/to/model.onnx
python scripts/hair_replay.py --model "$MODEL"
~~~

全画面と、四辺からそれぞれ幅の16.9%を除いた中央部分を 224 px 四方に縮めます。各ウィンドウで同じ方向の原画とレンダーの先頭トークンを正規化し、内積を計算します。対象には髪、顔、背景、襟なども含まれます。機種による丸めの差を考慮して絶対誤差 0.00002 までを照合時に許容します。

## Blender で両版を一から生成する

Blender 4.5.10 LTS の実行ファイルを指定します。比較用の 0.13.0 は本体の ZIP から隔離したフォルダーに読み込みます。計測点と元の設定は[旧版のレシピ集](../../dist/Astra-0.13.0-Recipes.zip)から取得します。Blender に現在インストールされている版には依存しません。作業先には毎回新しいディレクトリを使ってください。

~~~sh
export BLENDER=/path/to/blender
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
D=work/hair-test
mkdir -p "$D/ext13/astra_modeler"
python -m zipfile -e dist/astra_modeler-0.13.0.zip "$D/ext13/astra_modeler"
capture_astra_hair() {
  "$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/hair_capture.py -- "$@"
}
capture_astra_hair "$D/baseline" --mode before --root "$D/ext13" --views front,turn,side,back,wide,far,high,crown --audit
capture_astra_hair "$D/initial" --mode initial --views front,turn --audit
capture_astra_hair "$D/v131" --mode design --views front,turn,side,back,wide,far,high,crown --game
python scripts/hair_report.py "$D/baseline" "$D/initial" "$D/v131" > "$D/outline.json"
~~~

| フォルダー | 髪に適用する指定 |
| --- | --- |
| baseline | 0.13.0 本体に、同版の配布用最終レシピをそのまま入力します。 |
| initial | 0.13.0 の initial.json から外縁だけを除き、0.13.1 で再計測します。個別の髪型調整を加える前の対照です。 |
| v131 | 同じ測定の前後に[前回の髪の調整](../../examples/cuts/adjustments.json)を適用し、0.13.0 最終レシピと全項目の一致を検証します。 |

`front` は各レシピのカメラを固定します。`turn` は横35度、`wide` と `far` は頭部全体が入る共通倍率です。`back` は背面、`high` は斜め上、`crown` は上方78度、`side` は真横です。各設定画は正面と斜めだけなので、残りの方向は立体の確認に使います。各画像は Cycles で 887 × 887、6サンプルです。比較ページは閲覧用の JPEG を使います。PNG は Blender の出力をそのまま保存します。

公開値の baseline には 0.13.0 のリリース時に保存した8方向すべての撮影結果を使用しました。6枚 × 8方向について[前回の記録](../../results/v13/study.json)にあるカメラと SHA-256 を照合しています。前回の撮影記録に含まれる `baseline` は、その生成に使った当時の入力アーカイブのハッシュです。今回の再現用コマンドは最終レシピを直接使用します。旧版と修正版の最終例はいずれも個別の毛束の制御点を上書きしていません。

原画の外形と比較する範囲は上から8〜67%です。正面の上左右44 px 四方の背景の中央値から RGB のいずれかが24を超えて離れ、横5画素のうち3画素以上が同様に離れた点を前景とします。各行の左右端を求め、71行目から593行目まで両側の距離の絶対値を平均します。各画像の誤差を等しい重みで平均しています。画像の再位置合わせや切り抜き直しは行いません。耳、飾り、背景との差が小さい毛先などが誤差に影響します。原画の計測に近い性質の指標です。

追加の特徴計算は次の通りです。作り直した画像は描画環境によって細かい差が生じます。公開値との厳密な照合には冒頭の保存 PNG を使ってください。

~~~sh
python scripts/style_features.py "$MODEL" "$D/baseline" "$D/initial" "$D/v131" > "$D/features.json"
~~~

## 機能ごとの検査

最初のコマンドは両版のミオの前髪を、配布済みの `hair.json` の制御点から同じ断面生成関数で調べます。対象は両版に共通の11束です。区間の選び方は[比較結果](results-ja.md)に記載しました。出力を [taper.json](../../results/v131/taper.json) と比較してください。

ほかの検査では配布レシピから設定を復元し、輪郭の幅の指定を外した条件と比較します。`hair_widths.py` は同じ測点で生成後の毛束断面を調べます。この検査は頭部座標のまま行うため、レンダーのピクセル数とは単位が異なります。`contour_geometry.py` の対象は個々の毛束の内部で、束同士が重なって髪の量感を作る箇所は含みません。`--turns` の検査では、頭幅と毛量を5組、分け目を5通り、つむじを各2通り、髪型をショートとボブの2通りに変えます。100組それぞれで左右4束ずつを2段階の解像度で検査します。

~~~sh
check_astra_blend() {
  "$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P "$1" -- "${@:2}"
}
check_astra_blend scripts/hair_taper.py dist/Astra-0.13.0-Recipes.zip dist/Astra-0.13.1-Recipes.zip "$D/taper.json"
check_astra_blend scripts/hair_widths.py dist/Astra-0.13.1-Recipes.zip "$D/widths.json"
check_astra_blend tests/atelier/contour_geometry.py "$D/v131" "$D/sections.json"
check_astra_blend tests/atelier/contour_geometry.py --turns "$D/temples.json"
check_astra_blend tests/atelier/portrait_export.py "$D/roundtrip.json" "$D"/v131/*
check_astra_blend tests/atelier/portable.py dist/Astra-0.13.1-Portraits.zip
python tests/atelier/install.py dist/astra_modeler-0.13.1.zip dist/astra-modeler-codex-0.13.1.zip
python tests/atelier/recipes.py dist/Astra-0.13.1-Recipes.zip "$D/recipes.json"
~~~

GLB の構造検査には Node.js と Khronos の `gltf-validator` を使用しました。スクリプトが参照できる場所にインストールしてから実行します。

~~~sh
npm install --prefix "$D" gltf-validator@2.0.0-dev.3.10
NODE_PATH="$PWD/$D/node_modules" node tests/atelier/portrait_validate.cjs "$D"/v131/*/model.glb > "$D/gltf.json"
~~~

## 比較画面と毛束の選択を確認する

次の例は手元の Chromium と Playwright を使います。全6枚・8方向の表示、原画との重ね合わせ、スマートフォン相当の幅、計測結果から対応する毛束を選べるかをオフラインで確かめます。下の `CHROMIUM` には実行ファイルのパスを指定します。

~~~sh
npm install --prefix "$D" playwright@1.62.1
python astra_modeler/agent.py atelier --recipe examples/cuts/Mio.json --guide examples/cuts/Mio-guide.json --drawing examples/styles/Mio.png --fit-hair --plan-hair -o "$D/preview"
CHROMIUM=/path/to/chromium NODE_PATH="$PWD/$D/node_modules" node tests/atelier/hair_gallery.cjs dist/Astra-0.13.1-Review-ja.html "$D/preview/index.html"
~~~

[比較データ](../../results/v13) ・ [撮影スクリプト](../../scripts/hair_capture.py) ・ [比較画像の作成](../../scripts/hair_gallery.py) ・ [毛束の設計法](../../astra_modeler/atelier/coiffure.py)
