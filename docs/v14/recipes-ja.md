# 設定画6枚から顔と髪を作る ｜ Astra Modeler 0.14.0

設定画は4人分の6枚です。Cel、Wash、Jewel はナオをセル画、水彩、ゲーム調で描き分けたものです。Ink はレイのショート、Sora はソラのポニーテール、Mio はミオの長めのボブです。左右2面のうち左の正面を計測に使い、右の斜め顔を見ながら立体を確認します。

## Blender で試す

1. 本体 ZIP をインストールします。N キーで右サイドバーを開き、Astra の読み込み機能で好きなフォルダーの `recipe.json` を開きます。生成すると完成時の条件で全身モデルが作られます。
2. 計測から試す場合は同じフォルダーの `seed.json` を先に読みます。これは顔、画風、髪型、手で選んだ調整値を含む下書きです。髪のパネルで PNG と `guide.json` を選び「原画の髪に合わせる」を実行します。
3. 毛束の設計図で顔の外形、分け目、額と眉の空間を見ます。横顔と頭頂で根元と結び目を確認してから生成します。下書きを編集する場合は別名で保存します。

## 同じ条件で再生成する

この版では6組のレシピと計測点を 0.13.1 のまま固定しています。比較画面に一番近いモデルを作る場合は、フィットをかけ直さず、展開した Mio フォルダーを agent.py と同じ場所に置いて実行します。出力先は新しいフォルダーを選びます。

~~~bash
python agent.py atelier --recipe Mio/recipe.json --guide Mio/guide.json --drawing Mio/Mio.png --views face quarter reverse profile --glb --motion --require-pass -o mio
~~~

通常の確認用カメラと実験のカメラは異なります。実験の正面は Portraits の model.blend を F12 でレンダーします。他の角度を含む再現手順は GitHub の docs/v14/experiment-ja.md にあります。

## 髪の計測からコマンドで試す

Codex スキルの `scripts/astra_modeler` にこの ZIP の中のフォルダーを置き、同じ場所で実行する例です。環境変数 `BLENDER` に Blender 実行ファイルの絶対パスを設定するか、blender コマンドを利用できる状態にしてください。

~~~bash
python agent.py atelier --recipe Mio/seed.json --guide Mio/guide.json --drawing Mio/Mio.png --fit-hair --plan-hair -o plan
python agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing Mio/Mio.png --views face quarter reverse profile crown nape --glb --motion --require-pass -o check
~~~

1 行目だけで曲線とオフラインの設計エディターを作れます。2 行目で編集結果を使う場合は `plan/recipe.json` の代わりに保存した JSON を指定してください。確認済みの幅を再計測したくない場合は `--fit-hair` を外します。出力には毎回新しいフォルダーを指定します。

## ミオで毛量を比べる

同じミオの `initial.json` と `recipe.json` を開いて比べられます。前者は `density` が 0.72、後者は 0.18 で、前髪の長さ、頬の毛、遊び毛も異なります。毛量だけを比べるには `recipe.json` を複製し、`hair.density` 一つだけを 0.72 に変えます。

毛束の設計図で「前髪が途中で急に細くなる箇所を確認」を開くと、毛束名から該当する束を選択できます。点を直したら設計図を再生成します。Codex からは `handoff.json` の `fringe_taper` を参照できます。

## ファイルの読み方

| ファイル | 内容 |
| --- | --- |
| 各 PNG | 0.12.0 で使った ImageGen 設定画。左が正面です。 |
| guide.json | 顔の計測点と実験で固定した正面カメラ。 |
| seed.json | 手で選んだ髪型・調整値を含み、輪郭の計測値を含まない下書き。 |
| initial.json | 0.13.0 の初期案を再計測した設定。ミオは毛量が多めです。 |
| recipe.json | initial.json に adjustments.json の after_fit を適用した最終設定。 |
| measurement.json | 正面輪郭、計測時の背景色、入力ハッシュ、額の提案。 |
| distance.json | どの高さでどの毛束が輪郭を作るか。正が原画よりも外側です。 |
| hair.json | 毛束名、制御点、曲面の向き、親子関係、設計の識別子。読み込み用には recipe.json を使います。 |

この毛束の比較では顔と衣装の入力を固定しています。顔の方式による差は別途、比較画面で確認できます。背景と髪の色が近い場合や耳、飾りが大きい場合は計測した幅を見直してください。測れない角度や背面は設計者の判断が必要です。
