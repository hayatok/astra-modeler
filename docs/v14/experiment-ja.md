# 顔の3方式を再検証する ｜ Astra Modeler 0.14.0

比較は Blender 4.5.10 LTS のバックグラウンド実行、CPU、モデル品質 game、887 × 887 px、6サンプル。原画は [examples/styles](../../examples/styles) の6枚。0.13.1 の [拡張](../../dist/astra_modeler-0.13.1.zip) と [レシピ集](../../dist/Astra-0.13.1-Recipes.zip) を出発点とする。顔の設定値49個、パレット、髪の設計、ポーズの入力、照明、カメラを揃えた。画風に応じた処理はあるが、モデル名を見て方法を切り替えたり、個々の原画をモデルに投影したりしていない。

試験は2回行った。初回は配布版そのままを基準にした。初回の結果で口の突き抜けと輪郭線の欠けを確認し、[再試験の手順](retest-ja.md) を追加で記録した。第2回の現行と陰影は同じ `Face.Head` の Joy 補正を含む。形状とキーの一致を機械的に調べ、主観の評価とは別に扱う。立体は口を独自の構造で作る。配布するのは第2回の首位だけ。再試験時点で評価者は初回の成績を知っていた。

## 再集計だけを行う

[比較手順](protocol-ja.md) は候補の試作前に固定した。[集計プログラム](../../scripts/face_judge.py) は同順位を扱い、端数を保持して比較した後に丸める。指標を足して首位を変更する処理はない。

~~~bash
python -S tests/atelier/face_order.py
python -S scripts/face_judge.py tally results/v14/initial
python -S scripts/face_judge.py tally results/v14
~~~

[表示順](../../results/v14/order.json) の各行は左から順に候補 1、2、3 を表す。[目視判定](../../results/v14/ballots.json) の `2>1=3` は2番を上位とし、1番と3番は同順位とした記録。比較図は観点ごとに2カットを上下に並べた。原画の印象を判定する図には設定画の正面・斜めも添えた。再評価するときは元の順位と表示順を開く前に判定を保存する。

- 表示順と比較図の SHA-256 を [deal.json](../../results/v14/deal.json) に記録。表示順を確認する前に、18組すべての順位と理由を保存した。これは照合用の情報であり、第三者による採点を証明するものではない。
- 画像を見た評価者は、両案の開発・試写にも関わった同じ Codex。見た目から案を推測できる。独立した人間の評価、審美性の絶対値、統計的な有意差を主張する実験ではない。
- 設定画の斜めは35°に固定された資料ではない。62°や閉眼、笑顔は原画とのピクセル一致を評価できない。これらでは目や口の収まり、表情の動き、同じ人物として読めるかを見た。

## 各回の90枚のPNGから比較図を作り直す

[現行](../../results/v14/frames-control.zip)・[陰影](../../results/v14/frames-shade.zip)・[立体](../../results/v14/frames-form.zip) は再試験の撮影時のPNG。配布する比較ページのWebPは閲覧用。評価には PNG の共通範囲から作った比較図を使った。以下はリポジトリのルートで、Python 3.12、Pillow 13.0.0、DejaVu Sans を使用する例。出力用の work/review は空いているディレクトリを使う。

~~~bash
python -m zipfile -e results/v14/frames-control.zip work/review/control
python -m zipfile -e results/v14/frames-shade.zip work/review/shade
python -m zipfile -e results/v14/frames-form.zip work/review/form
python scripts/face_judge.py deal work/review work/fresh
python scripts/face_judge.py deal work/review work/reproduction --replay results/v14/order.json
~~~

1回目の deal は新しい無作為順、2回目は公開した順序。cards にある画像だけを見て採点し、最後に sealed 内の対応表を開く。フォントと描画ライブラリが異なると、番号や圧縮方法により比較図のハッシュが変わる。元の PNG のハッシュは各 captures-*.json にある。原画とカメラが異なるカットは同じ大きさの枠で切り出し、方式によって枠を動かしていない。

初回の画像は重複を減らすため、[差分データ](../../results/v14/initial/differences.zip) として保存した。同じカットの再試験の RGBA と初回の RGBA の各バイトの差を、256 を法として記録したもの。以下のコマンドは元の画素を復元し、全90枚の RGBA と当時の判定に使った18枚の比較図のハッシュを確認する。PNG の撮影日時などのメタデータは復元しない。

~~~bash
python scripts/face_history.py restore work/first-review
~~~

## アドオンで再生成する

[candidates.zip](../../results/v14/candidates.zip) は試験用に変更したモジュールのソース一式。0.13.1 の配布コードを複製し、方式に応じたファイルだけを差し替えて3つの独立したランタイムを作る。これは比較用で、拡張本体には採用した方式だけを収録した。初めのコマンドで3条件の識別値を出力する。以下は Linux の例。BLENDER に実行ファイルのパスを設定する。

~~~bash
python scripts/face_kit.py replay work/first-runtimes --initial
python scripts/face_kit.py replay work/runtimes
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
for method in control shade form
do
  "$BLENDER" -b -t 4 --factory-startup --disable-autoexec --python-exit-code 1 \
    -P scripts/face_capture.py -- "work/study/$method" --game --root "work/runtimes/$method"
  "$BLENDER" -b -t 1 --factory-startup --disable-autoexec --python-exit-code 1 \
    -P tests/atelier/face_sections.py -- "work/sections-$method.json" work/study/"$method"/*/model.blend --rigorous
done
python scripts/face_judge.py deal work/study work/review-new
~~~

初回を再現する場合は上のループの work/runtimes と work/study をそれぞれ work/first-runtimes と work/first-study に変える。

カメラ、顔と髪のレシピは配布物から読み込む。正面は計測時の投影、通常の斜めは +35° と +62°。閉眼は −18° で Blink 1 と Look.L 1、笑顔は −26° で Joy 0.85 と Look.R 0.56 を使用。撮影後は表情を初期値に戻す。Blender の圧縮ファイルには実行時の情報が含まれる。別の実行でファイル自体の完全一致を要求しない。実験時には全パーツの頂点座標、面と接続、表情キー、オブジェクト変換、法線、UV、色を別々にハッシュ化し、変更された部品名を記録した。ファイルの扱いは信頼できるローカル生成物に限定する。

## 補助検査

~~~bash
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/face_clearance.py -- work/prior.json --root work/first-runtimes/control --baseline
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/face_clearance.py -- work/current.json --root work/runtimes/control
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/face_combo.py -- work/combos.json --root work/runtimes/form
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/eyelids.py -- work/eyelids.json work/study/form/*/model.blend
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/face_clay.py -- work/study work/clay
~~~

- [笑顔の途中の検査](../../tests/atelier/face_clearance.py) は現行方式を補正前後で検査する。頭部の座標系で Joy 0.05 から 1 まで20段階、game と studio の前面の口内グリッドを調べる。露出の可能性がある頂点の数を数えるもので、隣の部材による遮蔽まで考慮した実際の表示とは異なる。
- [口の検査](../../tests/atelier/face_sections.py) はリグを8状態に変え、実際の開口部内側を43列、各31点で正面から調べた。口角・輪郭と開きが1 mm未満の細い列は除外。肌が内壁、唇、歯、舌などすべてより手前に出た点を数えた。全角度・全フレームでの衝突検査ではない。開口中心と上縁の奥行き差には顔自体の傾きも入る。
- [まぶたの検査](../../tests/atelier/eyelids.py) は保存したリグを再読込し、表情4種、視線3種、閉じ具合4段階で白目・虹彩・反射光・まぶたを調べる。閉眼では正面と左右37°から白目等が見えないことを確認。現行と陰影は同一形状なので同じ検査結果を使用。立体案は別途、2段階のメッシュ密度で笑顔を検査した。
- [単色比較](sections.jpg) は保存したモデルの評価後の頂点と面から作る。髪、輪郭の外殻、テクスチャ、カスタム法線は取り除き、同じ拡散反射材と斜光で表示。現行と陰影は形状が同じなので共通で1列とした。採点には使用していない。
- [画像特徴量](../../results/v14/features.json) は [従来と同じモデル](../v12/experiment-ja.md) で [style_features.py](../../scripts/style_features.py) を使用。別途用意した指定の ONNX ファイル、onnxruntime、NumPy、Pillow が必要。画面全体と、上下左右を各16.9%除いた内側を224 pxに縮小。正面と35°で原画とレンダーの DINOv2 特徴量のコサイン類似度を測る。この値には髪や背景も影響する。口内の貫通やまばたきの良否は表さない。

~~~bash
python scripts/style_features.py /path/to/dino.onnx work/study/control work/study/shade work/study/form > work/features.json
~~~

[総合結果](results-ja.md) ・ [試験データ](../../results/v14) ・ [使い方](../../README-ja.md)
