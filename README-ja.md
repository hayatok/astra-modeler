# 最初の一体を作る ｜ Astra Modeler 0.12.0

[一括版](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Complete-ja.zip)を展開し、Astra-0.12.0-Start-ja.html を開きます。画像だけを見たい場合は[比較画面](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Review-ja.html)だけで試せます。

## 作例から試す

1. Blender 4.3 以降で「プリファレンス → エクステンションを入手 → ディスクからインストール」から `astra_modeler-0.12.0.zip` を入れます。拡張本体の ZIP は展開しません。
2. Recipes.zip を別フォルダーに展開し、N パネルの Astra → Astra アトリエ → 読み込み・保存で Jewel/recipe.json を指定します。保存先には書き込みできるフォルダーを選びます。
3. 「スタイル」を開き、画風を変えて別シーンに生成します。標準仕上げに戻すには強さを 0 にします。目の光はマテリアルプレビューや F12 のレンダーで確認してください。
4. 角度を変え、眉が髪の奥に隠れていないか、まつ毛が瞳を隠していないか確かめます。横顔では鼻先と下唇の位置を見ます。

## 自分の原画を使う

[ローカル計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Guide-ja.html)を保存してブラウザーで開きます。正面に近い顔を囲み、あご、鼻、左右の目頭・目尻と上下まぶたを指定します。左右は本人から見た方向です。眉と口の点も入れると表情を合わせやすくなります。

計測点の JSON と原画のファイルを設定します。「顔の原画から画風を提案」で下書きを更新し、肌、瞳、髪の基調色はパレットで合わせます。前髪は毛束ごとに設計します。自動提案は顔の描き方の出発点です。髪型や衣装の再現には別の作業が必要です。

比較では同じ原画とカメラを使い、初稿と次の案を別のフォルダーに残します。impression.html で版名と数値を見る前に、遠目で視線と口元に注目してください。数値と目で見た印象が食い違ったときは理由を記録し、一箇所ずつ再調整します。

[レシピの使い方](docs/v12/recipes-ja.md) ・ [Codex の使い方](docs/v12/codex-ja.md) ・ [ゲームモデルの注意点](docs/v12/portraits-ja.md) ・ [比較結果](docs/v12/results-ja.md) ・ [制作マニュアル](astra_modeler/ATELIER-ja.md)
