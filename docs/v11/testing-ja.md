# 0.11.0 の比較と検査を再現する

公開版のタグをチェックアウトし、リポジトリ直下で実行します。配布時と同じ確認には Python 3.12 を使います。数値の再集計とファイル照合に Blender、外部 API、ネットワークは不要です。

~~~bash
python -S tests/atelier/distribution.py
python scripts/check_release.py
python scripts/release.py work/release
python scripts/release.py work/release --check
~~~

出力フォルダーの親を先に作ります。既存の配布物には上書きしません。リポジトリ直下の SHA256SUMS.txt はソース用、配布版の同名ファイルはダウンロード用です。

## 制作を再現する

同じ [入力](../../examples/portraits) から実行します。原画の左半分は正面、右半分は別角度です。旧版は保存してあるインストーラーの中身を使用します。初期条件の JSON に旧版の完成モデルは含めません。

~~~bash
export BLENDER=/path/to/blender
mkdir -p work/rebuild/old/astra_modeler
python -m zipfile -e dist/astra_modeler-0.10.0.zip work/rebuild/old/astra_modeler
capture() {
  "$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/portrait_capture.py -- "work/rebuild/$1" Sumire Shion Hinata Ruri "${@:2}"
}
capture base --root work/rebuild/old --views front,turn,side
capture fit --views front,turn
capture eyes --trace --views front,turn
capture trace --trace --brows --views front,turn
capture finish --trace --brows --details --game --views front,turn,side,blink,joy
~~~

上記の関数は Bash 用です。Windows では Blender 実行ファイルに同じ引数を直接渡せます。調整結果だけを確認する場合は各行に `--dry` を追加します。撮影は Blender 4.5.10 LTS、Cycles、8サンプルです。CPU やライブラリによってピクセル単位の差があり得ます。

- base は 0.10.0。fit は 0.11.0 でまったく同じ28点を入力し、うち26点だけで推定します。
- eyes は製品の `--trace-face`、trace はさらに `--trace-brows` を指定した条件です。手入力の点も検証用の点も書き換えません。自動点がある場合は追加して推定します。
- finish は各人の -details.json を手で設計して追加した条件です。ルリでの眉頭の反りと主ハイライトの指示は比較を見てから加えたため、同一入力の評価には含めません。
- カメラは両目の目頭と目尻の4点の重心を原点に、あご先までの縦距離を47で割って画像倍率を固定します。どの版も視線補正なしです。別角度は同じ立体を同じ倍率で描画します。35°の斜め原画が厳密に一致することは仮定しません。

## 集計と立体の確認

新たに集計すると results/v11 と dist の該当するファイルを更新します。再計測は作業コピーで行います。画像の読み込みには Pillow、比較室と一覧の作成には ImageMagick、Playwright と Chromium を使います。Khronos の検証器は Node.js の gltf-validator 2.0.0-dev.3.10 です。

~~~bash
python scripts/portrait_report.py work/rebuild
python scripts/portrait_kit.py work/rebuild
python scripts/portrait_gallery.py work/rebuild --verify
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/portrait_refine.py
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/eyelids.py -- work/eyes.json work/rebuild/finish/{Sumire,Shion,Hinata,Ruri}/model.blend
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/portrait_export.py -- work/roundtrip.json work/rebuild/finish/{Sumire,Shion,Hinata,Ruri}
node tests/atelier/portrait_validate.cjs work/rebuild/finish/{Sumire,Shion,Hinata,Ruri}/model.glb
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/portable.py -- dist/Astra-0.11.0-Portraits.zip
python tests/atelier/install.py dist/astra_modeler-0.11.0.zip dist/astra-modeler-codex-0.11.0.zip
~~~

[study.json](../../results/v11/study.json) に投影点、カメラ、入力と画像のハッシュ、各条件の領域ごとの測定値があります。[regions.zip](../../results/v11/regions.zip) の u8 は8ビットのグレー値を矩形ごとに行優先で連結したデータです。座標は左上を含み、右下を含みません。両目と両眉は本人の右、左の順です。検査スクリプトはこの値から閾値100・120・140で再集計し、表と照合します。画素がない領域同士の一致を加点する処理はありません。

### 通常操作を再現する

~~~bash
python astra_modeler/agent.py atelier --recipe examples/portraits/Sumire.json --guide examples/portraits/Sumire-guide.json --drawing examples/portraits/Sumire.png --fit --trace-face --views face quarter --glb --motion --require-pass -o work/draft
python tests/atelier/portrait_editor.py work/draft
python astra_modeler/agent.py atelier work/draft/model.blend --guide work/draft/guide.json --drawing examples/portraits/Sumire.png --views front portrait --height 800 -o work/aligned
python tests/atelier/board.py work/aligned work/board
~~~

この手順は通常のカメラ推定を含みます。固定投影の実験と完全に同じ値にはなりません。配布版の検査は、顔の調整、選択範囲の保護、手動点と検証点の保護、表情、GLB、編集画面、インストール、公開ファイルを対象にしました。OS・GPU・ゲームエンジンの全組み合わせの検査は行っていません。
