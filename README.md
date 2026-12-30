# Astra Modeler 0.13.1

Blender と Codex でアニメ調のキャラクターを作るための拡張です。**0.13.1 では、薄い前髪が根元のすぐ下で急に細くなる問題を修正しました。** 分け目から額へ下ろす髪と耳へ流す髪を分け、毛先の長さ、頬に沿うカーブ、毛束の厚みを整えます。

[一括ダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Complete-ja.zip) ・ [Blender 拡張](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/astra_modeler-0.13.1.zip) ・ [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/astra-modeler-codex-0.13.1.zip) ・ [変更点](docs/v131/release-ja.md) ・ [使い方](README-ja.md)

![水彩のミオ。左から ImageGen の設定画、0.13.0、0.13.1。上段は前髪の等倍切り出し](docs/v131/refinement.jpg)

## 水彩のミオで変わったところ

旧版では、太い根元から細い筋が同じ高さで並んでいました。修正版では額へ下りる毛量を根元から減らし、中央の束は眉へ、両脇はこめかみへ緩く流します。髪の外形を測るときも、上下が滑らかにつながる場所では一つの測点の突起に合わせすぎないようにしました。

同じ顔、同じ髪の設定、同じカメラで、ミオの正面の外縁のずれは **9.79 px から 7.59 px** になりました。前髪11束のうち、毛先を除く短い区間で幅が65%以上減る束は **9束から0束** になりました。この値は急に細くなる位置を探すための目安です。[測定方法と全6枚の結果](docs/v131/results-ja.md)で、改善しなかった指標も確認できます。

[比較画面を保存](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Review-ja.html)してブラウザーで開くと、設定画と旧版・修正版を拡大し、境目を動かして見比べられます。初期案に切り替えると毛量を調整する前の例も見られます。通信や API キーは不要です。

[正面](docs/v131/front.jpg) ・ [斜め35度](docs/v131/turn.jpg) ・ [頭部全体](docs/v131/wide.jpg) ・ [背面](docs/v131/back.jpg) ・ [俯瞰・頭頂・横顔](docs/v131/angles.jpg)

## Blender で試す

1. Blender 4.3 以降の「プリファレンス → エクステンションを入手 → ディスクからインストール」で `astra_modeler-0.13.1.zip` を指定します。一括版は外側の ZIP だけを先に展開します。
2. [設定画とレシピ集](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Recipes.zip)を展開します。3D ビューで N キーを押し、Astra → Astra アトリエで `Mio/seed.json` を読み込みます。
3. 「髪」で `Mio/Mio.png` と `Mio/guide.json` を選び、「原画の髪に合わせる」を実行します。毛束の設計図で、外縁のずれと前髪の細くなり方を確認し、該当する束を選べます。完成設定から始める場合は `Mio/recipe.json` を読み込みます。

[編集用の Blender ファイル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Portraits.zip)には、6例それぞれの毛束と全身のファイルが入っています。Blender 4.5 LTS 以降を推奨します。[GLB 集](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Game.zip)にはリグ、表情7種と手を振る動作が入っています。[水彩のミオの3Dビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Mio-ja.html)はブラウザーだけで動かせます。

## Codex で試す

リポジトリのルートで実行します。`BLENDER` に Blender の実行ファイルを設定するか、`blender` コマンドを使える状態にしてください。

~~~sh
python astra_modeler/agent.py atelier --recipe examples/cuts/Mio.json --guide examples/cuts/Mio-guide.json --drawing examples/styles/Mio.png --fit-hair --plan-hair -o plan
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Mio.png --views face quarter reverse profile high crown nape --glb --motion --require-pass -o check
~~~

1行目で `plan/index.html` と `plan/hair.blend` を作成します。編集した場合は2行目のレシピを保存後の JSON に置き換えます。自分のイラストでは先に顔とカメラを合わせ、分け目と髪型を選びます。正面の背景が複雑なときは計測を外し、幅や毛束を指定できます。

## 資料

- [Codex への依頼例](docs/v131/codex-ja.md) ・ [レシピ集の使い方](docs/v131/recipes-ja.md) ・ [顔、髪、身体、衣装の制作マニュアル](astra_modeler/ATELIER-ja.md)
- [ゲーム用の注意点](docs/v131/game-ja.md) ・ [Godot 連携](integrations/godot/README-ja.md) ・ [設定画](examples/styles) ・ [髪の入力](examples/cuts)
- [検証データ](results/v131) ・ [実験の再現方法](docs/v131/experiment-ja.md) ・ [ファイルの照合値](SHA256SUMS.txt)
- [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)
- [リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.13.1) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
