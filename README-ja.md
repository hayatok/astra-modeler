# Astra Modeler 0.10.0 日本語ガイド

[最初に読む](README.md)　[Blender 用 ZIP](dist/astra_modeler-0.10.0.zip)　[Codex 用 ZIP](dist/astra-modeler-codex-0.10.0.zip)

[v0.10.0 の変更点一覧](docs/v10/release-ja.md)　[GitHub Release](https://github.com/hayatok/astra-modeler/releases/tag/v0.10.0)

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Complete-ja.zip) を展開し、`Astra-0.10.0-Start-ja.html` を開くと、同じ場所から手順と各配布ファイルを確認できます。Blender に読み込むのは中の `astra_modeler-0.10.0.zip` です。

## 作例を先に確認したい

![コハクの設定画、Blender の全身、Godot での手振りと表情](docs/v10/playback.jpg)

[コハクの作例](dist/Astra-0.10.0-Kohaku.zip) を展開して index.html を開きます。上部では主束と毛先の違いを、下部では同じ立体に SVG を使って手袋や襟を描いた例を見られます。Blender で直接編集する場合は model.blend を開きます。

[コハクの前髪を1束だけ直す](docs/v10/blender-ja.md) では、Blender 日本語版の画面で制御点の編集からポーズ確認までを説明しています。

## 新規キャラクターを作りたい

[Codex でキャラクターを仕上げる](docs/v10/codex-ja.md) に、SVG & 3D Design と組み合わせる依頼文と前髪・目元を調整する具体例があります。

[アトリエの手引き](astra_modeler/ATELIER-ja.md) には設定画なしの作り方と、全身の設定画を計測して合わせる例があります。まず毛束を頭の周囲にどう配置するかを決めます。設定図を保存したら形を生成し、立ち姿と動かした姿を比べます。

[比較ギャラリー](dist/Astra-0.10.0-Review-ja.html) を保存して開くと、同じ設定画から作った新旧のモデルを比較できます。[検証結果](docs/v10/results-ja.md) には腕や脚を曲げたときの断面の比較もあります。作例は [examples/atelier](examples/atelier) にあります。

[完成レシピ集](dist/Astra-0.10.0-Recipes.zip) に6人分の生成条件と、ソラの造形とコハクの配色を見直した案を含む8個の JSON を収録しました。別のフォルダーに展開し、アドオンから JSON を読み込みます。髪を一から設計する過程は [コハクの制作過程](dist/Astra-0.10.0-Kohaku-ja.html) で確認できます。

## 顔の雰囲気を調整したい

[レイの仕上げ例](docs/v10/looks.jpg) の中央の2枚は、顔の24か所が同じ位置にあります。白目の明るさや髪に入る影でどう印象が変わるか見てみてください。比較ギャラリーで **レイ → 顔の仕上げ** を選ぶと、正面寄りの別角度や横顔を切り替えて比べられます。右に表示した案のレシピと視線を含むガイドを保存できます。

## 品質を選ぶ

[同じ設計で顔・指先・膝を比べた画像](docs/v10/density.jpg) の上段が game、下段が studio です。最初は game で髪型、表情、立ち姿を調整し、接写時に必要な部分を studio と比べてください。コハクはどちらも73束ですが、GLB は約6.63 MiB と13.29 MiB です。

## モデルを確認する

GLB を書き出したフォルダーにある model.html をブラウザで開きます。マウスや指で回転し、まばたきや視線、手振りを確認できます。髪を選ぶと設計図で該当する束を編集できます。生成できる形や検査の範囲は [手引き](astra_modeler/ATELIER-ja.md) で確認できます。

Godot 4.7.2 を使う場合は、[頂点色と輪郭の表示方法](integrations/godot/README-ja.md) も参照してください。

0.10 は新規プロジェクト向けのアトリエ専用版です。0.9 以前のレシピやシーンの移行には対応していません。
