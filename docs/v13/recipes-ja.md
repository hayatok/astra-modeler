# 設定画から髪を組み立てる ｜ Astra Modeler 0.13.0

設定画は4人分の6枚です。Cel、Wash、Jewel はナオをセル画、水彩、ゲーム調で描き分けたものです。Ink はレイのショート、Sora はソラのポニーテール、Mio はミオの長めのボブです。左右2面のうち左の正面を計測に使い、右の斜め顔を見ながら立体を確認します。

## Blender で試す

1. 本体 ZIP をインストールします。N キーで右サイドバーを開き、Astra の読み込み機能で好きなフォルダーの `recipe.json` を開きます。生成すると完成時の条件で全身モデルが作られます。
2. 計測から試す場合は同じフォルダーの `seed.json` を先に読みます。これは顔、画風、髪型、手で選んだ調整値を含む下書きです。髪のパネルで PNG と `guide.json` を選び「原画の髪に合わせる」を実行します。
3. 毛束の設計図で顔の外形、分け目、額と眉の空間を見ます。横顔と頭頂で根元と結び目を確認してから生成します。下書きを編集する場合は別名で保存します。

## コマンドで試す

Codex スキルの `scripts/astra_modeler` にこの ZIP の中のフォルダーを置き、同じ場所で実行する例です。環境変数 `BLENDER` に Blender 実行ファイルの絶対パスを設定するか、blender コマンドを利用できる状態にしてください。

~~~bash
python agent.py atelier --recipe Cel/seed.json --guide Cel/guide.json --drawing Cel/Cel.png --fit-hair --plan-hair -o plan
python agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing Cel/Cel.png --views face quarter reverse profile crown nape --glb --motion --require-pass -o check
~~~

1 行目だけで曲線とオフラインの設計エディターを作れます。2 行目で編集結果を使う場合は `plan/recipe.json` の代わりに保存した JSON を指定してください。確認済みの幅を再計測したくない場合は `--fit-hair` を外します。出力には毎回新しいフォルダーを指定します。

## ファイルの読み方

| ファイル | 内容 |
| --- | --- |
| 各 PNG | 0.12.0 で使った ImageGen 設定画。左が正面です。 |
| guide.json | 顔の計測点と実験で固定した正面カメラ。 |
| seed.json | 手で選んだ髪型・調整値を含み、輪郭の計測値を含まない下書き。 |
| initial.json | 旧版の髪型指定を引き継ぎ、個別パスを外して新しい輪郭計測を適用した段階。 |
| recipe.json | initial.json に adjustments.json の after_fit を適用した最終設定。 |
| measurement.json | 正面輪郭、計測時の背景色、入力ハッシュ、額の提案。 |
| distance.json | どの高さでどの毛束が輪郭を作るか。正が原画よりも外側です。 |
| hair.json | 毛束名、制御点、曲面の向き、親子関係、設計の識別子。読み込み用には recipe.json を使います。 |

この比較の範囲は髪です。衣装や顔の設定は旧版のままです。背景と髪の色が近い場合や耳、飾りが大きい場合は計測した幅を見直してください。測れない角度や背面は設計者の判断が必要です。
