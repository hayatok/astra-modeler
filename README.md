# Astra Modeler 0.11.0

Blender でアニメ調のリグ付きキャラクターを制作する拡張です。Codex からも同じ生成処理を呼び出せます。**0.11.0 は原画の表情に近づけるための更新です。** 目尻の傾きや眉と目の間隔、唇とあごの形を別々に調整できます。

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Complete-ja.zip)　[Blender 用](dist/astra_modeler-0.11.0.zip)　[Codex 用](dist/astra-modeler-codex-0.11.0.zip)　[変更点](docs/v11/release-ja.md)　[日本語マニュアル](astra_modeler/ATELIER-ja.md)

![原画、0.10.0、新たに手仕上げまで行った0.11.0を正面で比較](docs/v11/front.jpg)

左から原画、0.10.0、0.11.0 の仕上げ例です。過去の完成モデルを引き継がず、4人とも同じ初期設定から新しく作りました。右列には細部の計測点や配色の手作業が含まれます。

**同じ入力での比較**では、正面で共通26点のずれが平均 10.99 → 2.31 px になりました。目元の暗い画素が重なる割合は 45.7% → 55.8%、原画の目の線を追加で測ると 60.2% でした。目の開きと眉の位置が特に変わりました。ヒナタの瞳孔の位置は旧版のほうが近く、口元にも課題が残ります。

[同じ入力での画像](docs/v11/default.jpg) ・ [目元](docs/v11/eyes.jpg) ・ [別角度](docs/v11/turn.jpg) ・ [検証方法と全結果](docs/v11/results-ja.md) ・ [オフライン比較室](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Review-ja.html)

## まず試す

1. Blender 4.3 以降で「プリファレンス → エクステンションを入手 → ディスクからインストール」を選び、`astra_modeler-0.11.0.zip` を指定します。一括版は外側の ZIP だけを先に展開します。
2. 3D ビューポートで N → Astra → Astra アトリエを開きます。初めてなら [レシピ集](dist/Astra-0.11.0-Recipes.zip) を別フォルダーに展開し、各人物の `recipe.json` を読み込んでください。原画と調整履歴も同梱しています。
3. 顔の5つの部位から気になる箇所を選び、髪の設計と合わせて確認します。別シーンに生成し、正面、斜め、横顔、まばたきで表情を確かめます。

[編集できる4体の .blend と GLB](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Portraits.zip) ・ [ルリの WebGL ビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Ruri-ja.html) ・ [作例の開き方](docs/v11/portraits-ja.md)

## Codex で使う

[Codex 用 ZIP](dist/astra-modeler-codex-0.11.0.zip) をプロジェクトの `.agents/skills/` に展開し、`.agents/skills/astra-modeler/SKILL.md` があることを確認します。ローカルの Blender 実行ファイルは PATH または環境変数 BLENDER に指定します。

> Astra Modeler と SVG & 3D Design でこの設定画から全身を作って。原画の目元、眉、口角の関係を言葉にして、顔だけで一度合わせて。目元の自動点は原画と重ねて確認し、髪型を主束から設計して。正面と斜めで印象を確認してから、まばたきと横顔も見せて。

[Codex に渡す指示例](docs/v11/codex-ja.md) ・ [レシピの使い方](docs/v11/recipes-ja.md)

### ソースから顔を合わせる

リポジトリのルートで実行します。最初のコマンドは全身を生成しないため、複数の顔を試すのに向いています。画像の測定と造形はローカルで動作し、API キーは不要です。

~~~bash
python astra_modeler/agent.py atelier --study-face --fit --trace-face --recipe examples/portraits/Sumire.json --guide examples/portraits/Sumire-guide.json --drawing examples/portraits/Sumire.png -o study
python astra_modeler/agent.py atelier --recipe study/recipe.json --guide study/guide.json --drawing examples/portraits/Sumire.png --views face quarter profile --glb --motion --require-pass -o model
~~~

`study/face-guide.html` で元の PNG を開くと、自動点を確認・修正できます。顔を調整し直す場合は、例として `--face-parts eyebrows lips` を指定すると眉と口元だけが動きます。最終確認は `model/index.html` で行います。完成レシピの再生成には `--fit` は不要です。

## 髪、身体、衣装の設計

毛束を主束、補助束、毛先の順に設計し、正面と横の SVG または Blender のカーブで編集できます。目元を覆いすぎないか、つむじから流れがつながるかを立体化前に確認します。身体は正面と横の計測点や輪郭に合わせ、手指、衣装、装飾を追加できます。確認画面ではメッシュ上の修正位置を指定し、同じカメラで変更前後を見比べられます。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/atelier/nagi.json --guide examples/atelier/nagi-guide.json --fit --plan-hair -o plan
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/atelier/Nagi.png --fit-outline --glb --motion --require-pass -o first
python astra_modeler/agent.py atelier first/model.blend --pose wave --expression Joy=0.86 --views turn portrait hand -o wave
~~~

GLB には骨、表情7種、任意の Wave 動作が含まれます。マテリアルや輪郭線には Blender との違いがあります。エンジンで使う場合は [Godot 用連携](integrations/godot/README-ja.md) を参照してください。

## 資料と開発

- [最初の一体を作る](README-ja.md) ・ [制作マニュアル](astra_modeler/ATELIER-ja.md) ・ [0.11.0 の再現手順](docs/v11/testing-ja.md)
- [原画と入力](examples/portraits) ・ [検証データ](results/v11) ・ [GitHub リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.11.0)
- [0.10.0 の髪・全身・動作の検証](docs/v10/results-ja.md) ・ [0.10.0 のソース](https://github.com/hayatok/astra-modeler/tree/v0.10.0) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)
- [ファイル照合用 SHA-256](SHA256SUMS.txt) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)

新規制作向けです。旧版のモデルや制作途中のファイルを続ける場合は、その版の配布物を保管してください。
