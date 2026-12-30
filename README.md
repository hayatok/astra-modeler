# Astra Modeler 0.14.0

Blender と Codex で、設定画をもとにアニメ調のキャラクターを作るための拡張です。顔、毛束、連続した身体、衣装を調整し、表情と全身のリグが入った Blender ファイルや GLB を出力できます。

[一括ダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Complete-ja.zip) ・ [Blender 拡張](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra_modeler-0.14.0.zip) ・ [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra-modeler-codex-0.14.0.zip) ・ [日本語の使い方](README-ja.md)

## 顔の3方式を比較

0.14.0 は**立体案**を採用しました。まぶたと頬が笑顔に連動し、歯と舌は独立した形状になりました。再試験では原画の印象と表情で立体案が首位でした。横を向いたときの自然さとミオ単体の総合では陰影案が上回っています。

[比較画面を保存](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Review-ja.html)し、手元のブラウザーで開きます。初回は 0.13.1 と陰影・立体の試作を比較し、再試験では口の突き抜けや輪郭の欠けを直してから3案を比較しました。4人の設定画6枚に対して、1回につき18体、90カットです。方式名を表示すると、原画の印象、立体感、表情それぞれの順位と理由が読めます。

[比較結果](docs/v14/results-ja.md) ・ [正面](docs/v14/front.jpg) ・ [斜め35°](docs/v14/turn.jpg) ・ [斜め62°](docs/v14/profile.jpg) ・ [閉眼](docs/v14/blink.jpg) ・ [笑顔](docs/v14/joy.jpg) ・ [単色で見た造形](docs/v14/sections.jpg)

![再試験。左から設定画、開口補正を入れた現行方式、陰影案、立体案](docs/v14/front.jpg)

## Blender で試す

1. Blender 4.3 以降の「プリファレンス → エクステンションを入手 → ディスクからインストール」で `astra_modeler-0.14.0.zip` を選びます。
2. [設定画とレシピ集](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Recipes.zip)を展開します。3D ビューで N キーを押し、Astra アトリエの「読み込み・保存」で `Mio/recipe.json` を開き、出力先を指定して生成します。
3. F12 で顔を見ます。リグの Joy を 0.5、0.85、1 と動かし、口の中を確認します。Joy を 0 に戻し、Blink と Look.L を 1 にしてまぶたを確認します。

[編集用の Blender ファイル](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Portraits.zip)には、6例それぞれの毛束と全身のファイルが入っています。Blender 4.5 LTS 以降を推奨します。[GLB 集](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Game.zip)にはリグ、表情7種と手を振る動作が入っています。[水彩のミオの3Dビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Mio-ja.html)はブラウザーだけで動かせます。

## Codex で試す

リポジトリのルートで実行します。`BLENDER` に Blender の実行ファイルを設定するか、`blender` コマンドを使える状態にしてください。

~~~sh
python astra_modeler/agent.py atelier --recipe examples/cuts/Mio.json --guide examples/cuts/Mio-guide.json --drawing examples/styles/Mio.png --fit-hair --plan-hair -o plan
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Mio.png --views face quarter reverse profile high crown nape --glb --motion --require-pass -o check
~~~

1行目で `plan/index.html` と `plan/hair.blend` を作成します。編集した場合は2行目のレシピを保存後の JSON に置き換えます。自分のイラストでは先に顔とカメラを合わせ、分け目と髪型を選びます。正面の背景が複雑なときは計測を外し、幅や毛束を指定できます。

## 資料

- [Codex への依頼例](docs/v14/codex-ja.md) ・ [レシピ集の使い方](docs/v14/recipes-ja.md) ・ [顔、髪、身体、衣装の制作マニュアル](astra_modeler/ATELIER-ja.md)
- [ゲーム用の注意点](docs/v14/game-ja.md) ・ [Godot 連携](integrations/godot/README-ja.md) ・ [設定画](examples/styles) ・ [髪の入力](examples/cuts)
- [検証データ](results/v14) ・ [実験の再現方法](docs/v14/experiment-ja.md) ・ [ファイルの照合値](SHA256SUMS.txt)
- [0.13.1 の前髪](docs/v131/results-ja.md) ・ [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)
- [リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.14.0) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
