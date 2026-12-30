# 最初の一体を作る ｜ Astra Modeler 0.13.1

[一括版](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Complete-ja.zip)を展開し、`Astra-0.13.1-Start-ja.html` を開きます。[比較画面](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Review-ja.html)だけでも、設定画と新旧のモデルを見比べられます。画像を押すと拡大し、「原画と重ねる」を選ぶと境目を動かせます。

## 配布作例を開く

1. Blender 4.3 以降で「プリファレンス → エクステンションを入手 → ディスクからインストール」を選び、`astra_modeler-0.13.1.zip` を指定します。本体の ZIP は展開しません。
2. `Astra-0.13.1-Recipes.zip` を展開し、3D ビューで N キーを押します。Astra → Astra アトリエ → 読み込み・保存 で `Mio/recipe.json` を読み込み、書き込み可能な出力先を選んで生成します。F12 で眉に向かって途切れずに細くなる前髪を見てください。
3. 計測から試すときは `Mio/seed.json` を読み込みます。「髪」から `Mio/Mio.png` と `Mio/guide.json` を指定し「原画の髪に合わせる」を押します。計測後の幅と手で決めた密度を含む下書きができます。
4. 「毛束の設計図を出力」から `index.html` を開きます。緑の破線が計測した幅です。ずれの一覧を押すと、その高さで外側にある毛束を選べます。前髪の一覧では、急に細くなっている場所を名前からたどれます。65%は見直しの目安で、数値に合わせて形を自動で変えることはありません。形を変えたら JSON を保存して読み込み直し、別シーンに生成します。

[編集用ファイル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Portraits.zip)の `hair.blend` は Blender の曲線で毛束を調整するためのファイルです。`model.blend` には髪と全身のリグが入っています。ファイルを開く場合は Blender 4.5 LTS 以降を使ってください。

## 自分の設定画を使う

[計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Guide-ja.html)を保存して開き、上の両隅に無地の背景がある正面の顔を囲みます。あご、鼻、左右の目頭・目尻と上下まぶたを指定します。左右は本人から見た方向です。目と眉、口を決め、計測点の JSON を保存します。

最初に顔の位置と大きさを合わせます。「顔の原画から画風を提案」で下書きを作り、パレットで肌、瞳、髪の色を選びます。「髪」で「輪郭から設計」を選び、髪型、分け目、前髪、耳を見せる側を指定してから計測します。計測できるのは正面の外形と、条件が合うときの額の開きや生え際です。耳や髪留めがはみ出している場所は、レンダーで確認してください。

正面では眉の見え方と頬の余白、斜めではこめかみから耳への流れ、横では後頭部の膨らみを見ます。頭頂と背面では毛束の根元と結び目を確認します。原画に描かれていない箇所は別案として残し、修正前後を同じカメラで比べてください。

[レシピの読み方](docs/v131/recipes-ja.md) ・ [Codex への依頼例](docs/v131/codex-ja.md) ・ [全身モデル](docs/v131/portraits-ja.md) ・ [ゲームへの書き出し](docs/v131/game-ja.md) ・ [比較結果](docs/v131/results-ja.md) ・ [制作マニュアル](astra_modeler/ATELIER-ja.md)
