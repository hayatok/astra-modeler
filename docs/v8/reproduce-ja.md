# 検証をやり直す

> **0.8.0 の記録です。** 元の条件で追試する場合、検証者は下記のコマンドを 0.8.0 のソースツリーで実行します。 [旧版のファイル配置](https://github.com/hayatok/astra-modeler/tree/v0.8.0) を参照できます。0.8.1 から、開発用の入力資料はリポジトリの [examples/inputs](../../examples/inputs) に保管しています。現在の配布 ZIP に作例は含まれません。[現行版の手順](../../astra_modeler/QUICKSTART.md) と [検証結果の要約](../v81/results-ja.md) は別ページにまとめています。

[仮説と判定条件](protocol-ja.md) ・ [補助評価](secondary-ja.md) ・ [入力誤差の追加試験](stress-ja.md)

実験用コードは `tests/shape` にあります。Blender 拡張や Codex スキルの ZIP に実験のデータ、採用ロジック、外部の学習済みモデルは入りません。

## 保存された結果を確認する

このリポジトリのルートで実行します。Python 3.12 の標準ライブラリだけで再集計できます。`-O` は付けません。

~~~bash
python tests/shape/replay.py
python tests/shape/decisions.py
python tests/shape/ablation.py
python tests/shape/sensitivity.py
python scripts/check_shape.py
~~~

- `replay.py` は `results/v8/projections.json.gz` 内の検証用マスクから、主試験と追加試験の全領域の輪郭距離を再計算します。目は 424 × 216、前髪は 424 × 396。マスクは非空行の番号と、その行の画素を左端から下位ビットに格納した16進文字列です。各条件のマスク番号は例ごとに共有します。
- 最初の計算は SciPy の収縮処理と KD 木を使います。再計算は行のビット演算で上下左右のいずれかが背景の画素を列挙し、近い行からユークリッド距離を調べます。画像外の隣接点は背景として扱いません。画面の端が測定対象の形と誤認されるのを避けるためです。
- `sensitivity.py` は距離の上限を変えた場合の平均と、マスクの IoU、不一致画素数を再計算します。
- `decisions.py` は [全候補の測定記録](../../results/v8/proposals.json.gz) から候補ごとの許容差、可視率、位置ずれの検査と採否を再計算します。入力の一致は保存された画素ファイルのハッシュで確認します。
- `ablation.py` は追加対照のマスクと変更した関数のハッシュを照合します。
- `check_shape.py` は上の再計算に加え、対応のある検定、区間推定、悪化数、個別の結果、照明対照、匿名比較の集計、同梱例の候補の再判定、オフラインページ、配布 ZIP を照合します。見本から形を作る過程や第三者モデルの推論を再実行するには、下の手順が必要です。

### 比較に使ったファイル

[方式と検証条件の照合表](../../results/v8/method.json) に比較元の公式 ZIP、乱数種、評価方法、補正処理の SHA-256 を残しています。試作用の例と本試験には別の乱数種を使いました。採用条件と主評価のコードは集計前に手元で固定しました。第三者への事前登録は行っていません。

実測時の呼び出しスクリプトは、1回用と旧版の最大3回用で `--rounds` に渡す値だけが異なります。公開用には1本にまとめました。1回用と3回用で、部位別に旧版と新版の引数がそれぞれ一致することを確認しています。実測時のスクリプトのハッシュは上記ファイルの `runner`、公開したファイルのハッシュはリポジトリの `SHA256SUMS.txt` にあります。

## モデル生成から再現する

Linux の実行例です。`blender` はバージョン 4.3.2 を使用しました。Python 3.12 の仮想環境は Blender の外部に作ります。出力は毎回空の場所を選びます。

~~~bash
python -m venv work/cv
P="$PWD/work/cv/bin/python"
"$P" -m pip install --only-binary=:all: numpy==1.26.4 opencv-python-headless==4.11.0.86
python -m venv work/audit
A="$PWD/work/audit/bin/python"
"$A" -m pip install --only-binary=:all: numpy==2.3.5 scipy==1.17.0
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
T=tests/shape
D=work/reproduce
V7=dist/astra_modeler-0.7.0.zip
V8=dist/astra_modeler-0.8.0.zip
mkdir -p "$D/out"
run_blender() {
  local script=$1
  shift
  blender -b --factory-startup --disable-autoexec --offline-mode -t 2 --python-exit-code 1 -P "$script" -- "$@"
}
run_blender "$T/project.py" "$D/test" test
"$P" "$T/run.py" "$D/test" "$V7" baseline
"$P" "$T/run.py" "$D/test" "$V7" baseline --label extended --rounds 3
"$P" "$T/run.py" "$D/test" "$V8" shape
run_blender "$T/project.py" "$D/test" test --reserved baseline shape extended
"$A" "$T/score.py" "$D/test" shape "$D/out/paired.json"
"$A" "$T/analysis.py" "$D/out/paired.json" "$D/out/secondary.json" --extended "$D/test"
~~~

最初の試験は形状推定を固定したソースで実行しました。再現時には同じ推定コードを収録した配布 ZIP を使えます。試験時に1と3の固定値で実行したラウンド数は、公開スクリプトの `--rounds` で指定します。既定は1です。比較対象の0.7.0は公開 ZIP と同一のファイルです。アドオンの通常利用では、制作者が候補を選びます。

`project.py` は同じ決定的なシードで見本・原型を生成します。`input` に入るのは原型のレシピ、カメラ、正面と必要に応じてもう1方向の画像・領域だけです。`run.py` はこの入力で各 CLI を起動します。`--reserved` で別の3方向から初めて検証用の画像を投影します。設定画に近いかを再現可能な形で調べる課題です。同じ生成器の表現範囲に収まる見本を使うため、自作の絵や別のトポロジーへの性能を過大に見積もる可能性があります。

試験中は複数の計算が並行しています。保存した `seconds` はそのときの経過時間で、同一負荷で測った速度比には使えません。CPU、バージョン、浮動小数点処理の違いで輪郭の画素や候補選択、描画結果が変わる場合があります。

### 追加試験

~~~bash
run_blender "$T/stress.py" "$D/stress" generate
"$P" "$T/stress.py" "$D/stress" roughen
"$P" "$T/run.py" "$D/stress" "$V7" baseline
"$P" "$T/run.py" "$D/stress" "$V8" shape
run_blender "$T/stress.py" "$D/stress" held
"$A" "$T/stress.py" "$D/stress" audit --output "$D/out/stress.json"
"$A" "$T/replay.py" --pack "$D/test" "$D/stress" --folder "$D/out"
"$A" "$T/audit_tests.py"
~~~

最初から目標どおりの例は正解モデルそのものを出発点にします。`roughen` は最初の18例だけの入力を変更し、最後の6例は正確なままにします。正解と照合する3カメラは全例で共通です。

### 距離の使い方だけを変えた追加対照

[追加対照の設計](ablation-ja.md)に従い、作業用のコピーを作ります。`--prepare` は元の配布物を変更しません。生成した `kit` を Blender にインストールする必要はありません。

~~~bash
"$A" "$T/ablation.py" --prepare "$V8" "$D/test" "$D/contrast"
"$P" "$T/run.py" "$D/contrast" "$D/contrast/kit" shape --label blur
run_blender "$T/project.py" "$D/contrast" test --reserved blur
"$A" "$T/ablation.py" --measure "$D/contrast" "$D/test" --folder "$D/out"
"$A" "$T/ablation.py" --folder "$D/out"
"$A" "$T/decisions.py" --pack "$D/test" "$D/stress" "$D/contrast" --folder "$D/out"
~~~

`decisions.py` の入力は上記3つの試験の出力です。記録を作り直す際、案ごとのレシピも照合します。配布データからこの照合を再現するときは、原型と変更量からレシピを組み直し、その識別子を検査します。画像の再生成やモデル自体の検査には Blender が必要です。

### 視点を使わず3D形状を比較する

主評価の結果を見てから設けた追加の確認です。主評価で採用・保留した案をそのまま使います。カメラから隠れている部分も含むため、投影輪郭と異なる結果になることがあります。

~~~bash
run_blender "$T/surface.py" "$D/test" test "$D/out/surface-paired.json"
run_blender "$T/surface.py" "$D/stress" stress "$D/out/surface-stress.json"
~~~

正解、原型、旧版の選択結果、輪郭補正での選択結果をそれぞれ再構築します。目は左右の虹彩と白目の表面、前髪は対象の毛束ごとに、モディファイア適用後のワールド座標で比較します。位置を合わせ直す処理は行いません。

各三角形の3点（重心座標が 2/3、1/6、1/6 とその順列）から、相手の同じ部品の最も近い三角形上の点までのユークリッド距離を求め、面積で重み付けします。向きを入れ替えて2方向の平均を取り、各部品の平均を1課題の値とします。これは表面積分の近似で、単位はモデル単位です。`distances` の順序は目は右の虹彩、右の白目、左の虹彩、左の白目、髪は `guide.json` の `locks` 順です。差が 0.00001 モデル単位以下のときは同等とします。10万分の1は計算誤差の影響を避けるための幅で、知覚差の閾値ではありません。

この距離は近接する表面どうしを対応付けるので、面に沿ったずれや点ごとの対応を十分に表さない場合があります。全身のトポロジー、表情を変えたときの形、リグや材質の品質を評価するものでもありません。検査の開始時に、面積比1対2の二つの平面のうち広い方だけを0.6離したとき、双方向とも平均0.4になることを確かめます。

### イラストの例

目は `examples/fit/lyra-eye-contours.json` を使います。旧版向けに同じ輪郭の白黒 PNG を別に書き出します。`compare` で原型、カメラ、測定領域、有効範囲、投影マスク、初期値が一致することを確認します。

~~~bash
"$P" -m zipfile -e "$V7" "$D/old"
"$P" "$T/reference.py" masks "$D/eyes"
fit_example() {
  local kit=$1 guide=$2 folder=$3
  shift 3
  "$P" -I "$kit/agent.py" fit --project "$kit/demo/character/project.json" \
    --recipe "$kit/demo/character/courier.json" --guide "$guide" \
    --backend opencv --suggest --stability --rounds 1 -o "$D/$folder" "$@"
}
fit_example "$D/old" "$D/eyes/guide.json" old-eyes
fit_example astra_modeler examples/fit/lyra-eye-contours.json new-eyes --shape
fit_example "$D/old" "$D/old/demo/fit/hair.json" old-hair --flow
fit_example astra_modeler astra_modeler/demo/fit/hair.json new-hair --shape
for part in eyes hair; do
  "$P" "$T/reference.py" compare "$D/old-$part" "$D/new-$part" "$D/out/$part-comparison.json"
  run_blender "$T/illustration.py" render "$D/old-$part" "$D/new-$part" "$D/draw-$part"
done
"$P" "$T/illustration.py" review "$D/examples.html" \
  --case 'Lyra · 目' "$D/old-eyes" "$D/new-eyes" "$D/draw-eyes" \
  --case 'Lyra · 前髪' "$D/old-hair" "$D/new-hair" "$D/draw-hair"
export ASTRA_TEST_CV_PYTHON="$P"
run_blender tests/fit/finished.py --shape "$D/finished"
~~~

比較ページの書き出しには WebP 対応の ImageMagick `convert` を使います。最後のコマンドでは実際に Blender オペレーターを呼び、仕上げ、基準指定、原型へ戻る操作、提案、Studio での反映、再仕上げ、輪郭線の有無の比較まで実行します。

## レンダーと匿名比較

~~~bash
run_blender "$T/render.py" "$D/test" "$D/pictures" test
"$A" "$T/gallery.py" "$D/out/paired.json" "$D/pictures" "$D/review.html"
"$A" "$T/gallery.py" "$D/out/paired.json" "$D/pictures" "$D/all.html" --full
"$A" -m pip install playwright
"$A" "$T/plates.py" "$D/pictures" "$D/sight.png"
"$A" "$T/ballots.py" "$D/key.json" --prepare
"$A" "$T/ballots.py" "$D/key.json" --root "$D/pictures" --out "$D/cards"
~~~

Chromium が PATH にある環境を使います。正解・原型・0.7・輪郭補正・光源だけ変更の5条件を各3視点で比較します。全720枠のうち、同一レシピと同一条件の画像は再利用します。画像の SHA-256 とレシピの署名を確認したうえで再実行できます。

`cards` の01〜24を見て、各例で `{"pick":"A","note":"観察した点"}` の形式の回答を作ります。`pick` は `A`、`B`、`=` のいずれかです。24件を順に配列へ格納して `votes.json` に保存し、初めて左右の割り付けと照合します。

~~~bash
"$A" "$T/ballots.py" "$D/key.json" --votes "$D/votes.json" --out "$D/out/blind.json"
~~~

左右の割り付けは毎回変わります。観察は検定用の追加標本には含めません。`results/v8/blind.json` にある観察はAIによるもので、人間が回答した件数は0件です。比較ページでの操作はどこにも送信されません。

### 2視点の入力への追加観察

事前に選んだ奇数番号はすべて正面だけの入力で、目のうち6例は間隔と高さだけの調整です。この偏りを確認した後、入力が正面と斜めの偶数番号も、別のランダムな順序と左右の割り付けで全件観察します。採用条件や当初の集計は変えません。観察するAIは主評価の集計、例ごとの一部の測定値と最初の24件の対応をすでに見ています。後から追加した同じ観察者の記述であることを踏まえて解釈してください。

~~~bash
"$A" "$T/other_views.py" "$D/key2.json"
"$A" "$T/ballots.py" "$D/key2.json" --root "$D/pictures" --out "$D/cards2"
# 絵だけを観察し、同じ形式の votes2.json に選択と理由を書きます。
"$A" "$T/ballots.py" "$D/key2.json" --votes "$D/votes2.json" --out "$D/out/blind-extra.json"
~~~

## 外部評価モデルを使った補助実験

モデルは各配布元の利用条件に従って別途取得してください。使用した版とファイルのハッシュは [評価環境](../../results/v8/models.json) に記録しています。重みを拡張や配布物には含めません。`work/models` 直下に3つの配布元ごとのサブディレクトリを用意します。推論は CPU で実行します。ネットワークアクセスや配布元の Python コードに依存しません。

~~~bash
python -m venv work/learn
L="$PWD/work/learn/bin/python"
"$L" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cpu
"$L" -m pip install transformers==4.57.6 safetensors==0.8.0 pillow==13.0.0 \
  numpy==2.5.5 tokenizers==0.22.2 sentencepiece==0.2.3 protobuf==7.37.1
"$L" -I "$T/pixels.py" "$D/pictures" "$D/out/pixels.json"
HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false "$L" -I "$T/perception.py" \
  "$D/pictures" work/models "$D/out/ratings.json" --threads 3 --batch 8
"$A" "$T/analysis.py" "$D/out/paired.json" "$D/out/visual.json" --perception "$D/out/ratings.json"
~~~

`analysis.py` は `ratings.json` と同じ場所にある `pixels.json` を使います。PNG ファイルの書き出し時刻や描画時間が違っても、同じ RGB なら照明対照の「変更あり」には数えません。照明を除いた新旧3方向のうち、1枚以上で画素値が異なる課題を数えます。`pixels.py` では、推論に使った画像と同じファイルかを SHA-256 で確認してから、復号後の640×640の RGB も個別に照合します。

解釈と利用条件については[補助評価の設計](secondary-ja.md)を参照してください。

### 角度によって判定が入れ替わるかを確認する

追加で、照明をそろえたままカメラを変えると新旧の順位が逆になるか、また版名を伏せた画像比較での選択と一致するかを調べました。事前の採否基準とは別の記述的な集計です。`blind.json` と `blind-extra.json` が同じ出力場所にある場合に実行できます。

~~~bash
"$A" "$T/agreement.py" "$D/out"
~~~

`agreement.json` の `views` は、補正に使わなかった3台のカメラでの採点結果です。`1` が輪郭補正、`-1` が旧版、`0` が計算上の同等を表します。`average_choice` は3方向のスコア差の平均で選んだ方です。画素と特徴の距離は小さい方、テキストとの対応と画像採点は大きい方を選びます。同等の幅は前者が 10⁻⁸、後者が 10⁻⁴ です。計算上のわずかな差を除くための幅で、人が差を感じる程度を指定した値ではありません。
