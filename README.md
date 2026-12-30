# Astra Modeler 0.13.0

Blender と Codex でアニメ調のキャラクターを作るための拡張です。**0.13.0 では、原画で顔がどう見えているかを手がかりに、髪の形を設計します。** 左右の外形と額の開きを測り、つむじ、こめかみ、耳、襟足を通る毛束を組み立てます。各束は Blender の曲線や SVG で調整できます。

[一括ダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Complete-ja.zip) ・ [Blender 拡張](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra_modeler-0.13.0.zip) ・ [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra-modeler-codex-0.13.0.zip) ・ [変更点](docs/v13/release-ja.md) ・ [使い方](README-ja.md)

![ナオとミオ。左から ImageGen の設定画、0.12.0、0.13.0 の Blender レンダー](docs/v13/highlights.jpg)

## 髪で変わる顔の印象

ナオでは額の中央に空間を作り、横髪を耳の後ろへ流しました。ミオでは前髪の隙間から眉が見えるようにして、頬から離れる細い束を加えました。顔の形、画風、配色、身体、衣装、カメラ、照明は各行で共通です。

[比較画面を保存](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Review-ja.html)してブラウザーで開くと、前回と同じ6枚の設定画で、旧版、自動調整直後、最終案の違いを見られます。原画と重ねて境目を動かしたり、角度を切り替えて分け目や結び目を確認したりできます。通信や API キーは不要です。

正面の画像で左右の外縁が原画から離れた距離は、887 px 四方の6枚平均で **60.1 px → 11.6 px → 8.9 px** でした。4人分の6枚すべてを開発で使い、最終案には設定画別の手動調整を加えています。数値は外形の近さを表します。顔の印象や後頭部の丸みは画像でも確認してください。

[正面](docs/v13/front.jpg) ・ [斜め35度](docs/v13/turn.jpg) ・ [頭部全体](docs/v13/wide.jpg) ・ [背面](docs/v13/back.jpg) ・ [頭頂と横顔](docs/v13/angles.jpg) ・ [試作からの修正](docs/v13/refinement.jpg) ・ [結果と限界](docs/v13/results-ja.md)

## Blender で試す

1. Blender 4.3 以降の「プリファレンス → エクステンションを入手 → ディスクからインストール」で `astra_modeler-0.13.0.zip` を指定します。一括版は外側の ZIP だけを先に展開します。
2. [設定画とレシピ集](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Recipes.zip)を展開します。3D ビューで N キーを押し、Astra → Astra アトリエで `Cel/seed.json` を読み込みます。
3. 「髪」で `Cel/Cel.png` と `Cel/guide.json` を選び、「原画の髪に合わせる」を実行します。毛束の設計図で、緑の破線とのずれの一覧から、該当する束を選べます。完成設定から始める場合は `Cel/recipe.json` を読み込みます。

[編集用の Blender ファイル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Portraits.zip)には、6例それぞれの毛束と全身のファイルが入っています。Blender 4.5 LTS 以降を推奨します。[GLB 集](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Game.zip)にはリグ、表情7種と手を振る動作が入っています。[ゲーム調のナオの3Dビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Jewel-ja.html)はブラウザーだけで動かせます。

## Codex で試す

リポジトリのルートで実行します。`BLENDER` に Blender の実行ファイルを設定するか、`blender` コマンドを使える状態にしてください。

~~~sh
python astra_modeler/agent.py atelier --recipe examples/cuts/Cel.json --guide examples/cuts/Cel-guide.json --drawing examples/styles/Cel.png --fit-hair --plan-hair -o plan
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Cel.png --views face quarter reverse profile high crown nape --glb --motion --require-pass -o check
~~~

1行目で `plan/index.html` と `plan/hair.blend` を作成します。編集した場合は2行目のレシピを保存後の JSON に置き換えます。自分のイラストでは先に顔とカメラを合わせ、分け目と髪型を選びます。正面の背景が複雑なときは計測を外し、幅や毛束を指定できます。

## 資料

- [Codex への依頼例](docs/v13/codex-ja.md) ・ [レシピ集の使い方](docs/v13/recipes-ja.md) ・ [顔、髪、身体、衣装の制作マニュアル](astra_modeler/ATELIER-ja.md)
- [ゲーム用の注意点](docs/v13/game-ja.md) ・ [Godot 連携](integrations/godot/README-ja.md) ・ [設定画](examples/styles) ・ [髪の入力](examples/cuts)
- [検証データ](results/v13) ・ [実験の再現方法](docs/v13/experiment-ja.md) ・ [ファイルの照合値](SHA256SUMS.txt)
- [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)
- [リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.13.0) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
