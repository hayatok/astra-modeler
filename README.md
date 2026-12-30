# Astra Modeler 0.12.0

Blender でアニメ調のリグ付きキャラクターを作る拡張です。Codex からも同じ機能を使えます。**0.12.0 では、顔の寸法を保ったまま画風を選び、顔全体の印象を見比べられます。**

[一括ダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Complete-ja.zip) ・ [Blender 用](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra_modeler-0.12.0.zip) ・ [Codex 用](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra-modeler-codex-0.12.0.zip) ・ [変更点](docs/v12/release-ja.md) ・ [制作マニュアル](astra_modeler/ATELIER-ja.md)

![同じ顔、髪型、配色、光源で描き分けたセル画、水彩、ゲーム調、白黒漫画](docs/v12/looks.jpg)

## まず見比べる

[比較画面をダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Review-ja.html)してブラウザーで開きます。正面、斜め、横顔、まばたき、笑顔を切り替えられます。「版名を隠す」を押すと、人物の印象、表情と視線、画風、仕上がりの魅力を項目別に選べます。通信や API キーは不要です。

![左から ImageGen の原画、0.11.0、0.12.0 の Blender レンダー](docs/v12/front.jpg)

ImageGen で用意した6枚の設定画から両版で新規制作しました。各行で初期レシピ、手動の計測点、配色、照明、カメラを揃えています。顔を縮小したときの色差は平均 **5.53 → 4.19**。頭部の特徴類似度は正面6例、斜め5例で向上しました。水彩のナオを斜めから見た場合は旧版が高く、ミオの眉と前髪にも課題があります。数値だけで魅力を判定せず、画像も確認してください。

[斜めの比較](docs/v12/turn.jpg) ・ [表情と横顔](docs/v12/expressions.jpg) ・ [評価後の修正](docs/v12/finish.jpg) ・ [全結果と限界](docs/v12/results-ja.md) ・ [動かせるゲーム調のナオ](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Jewel-ja.html)

## Blender で試す

1. Blender 4.3 以降で「プリファレンス → エクステンションを入手 → ディスクからインストール」を選び、`astra_modeler-0.12.0.zip` を指定します。一括版は外側の ZIP だけを先に展開します。
2. [レシピ集](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Recipes.zip)を展開し、3D ビューポートの N → Astra → Astra アトリエから好きな作例の `recipe.json` を読み込みます。
3. 「スタイル」でセル画、水彩、ペン画・モノクロ、宝石光・ゲーム調を選び、別シーンに生成します。原画と顔の計測点があれば「顔の原画から画風を提案」を使えます。

[全身モデル集](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Portraits.zip)は Blender 4.5.10 LTS で作成しました。編集用 .blend と、7つの表情・動作キーを持つ GLB が入っています。GLB は静的な陰影で、Blender のカメラに追従する輪郭や光沢とは見え方が異なります。

## Codex で試す

Blender を PATH か環境変数 BLENDER に設定し、リポジトリのルートで実行します。最初のコマンドは顔の計測と画風の提案だけを行います。

~~~sh
python astra_modeler/agent.py atelier --study-face --fit --trace-face --style auto --recipe examples/styles/Jewel.json --guide examples/styles/Jewel-guide.json --drawing examples/styles/Jewel.png -o study
python astra_modeler/agent.py atelier --recipe study/recipe.json --guide study/guide.json --drawing examples/styles/Jewel.png --views face quarter --style standard -o first
python astra_modeler/agent.py atelier --recipe study/recipe.json --guide study/guide.json --drawing examples/styles/Jewel.png --views face quarter profile --against first --glb --motion --require-pass -o next
~~~

`next/impression.html` で、同じ顔の標準仕上げと提案された画風を比較できます。上の3行は同じ 0.12.0 の中で画風の差を見る手順です。旧版も含めた実験の手順は[比較の再現方法](docs/v12/experiment-ja.md)にあります。

## 資料

- [最初の一体を作る](README-ja.md) ・ [Codex への依頼例](docs/v12/codex-ja.md) ・ [髪、身体、衣装の設計](astra_modeler/ATELIER-ja.md) ・ [Godot 用連携](integrations/godot/README-ja.md)
- [設定画と入力](examples/styles) ・ [検証データ](results/v12) ・ [リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.12.0)
- [0.11.0 の顔の検証](docs/v11/results-ja.md) ・ [0.10.0 の全身と髪の検証](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)
- [ファイル照合用 SHA-256](SHA256SUMS.txt) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)

新規制作向けです。旧版のモデルや制作途中のシーンを使う場合はその版の配布物を保管してください。
