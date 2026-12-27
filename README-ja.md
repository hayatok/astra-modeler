# Astra Modeler 日本語ガイド

Astra Modeler は、制作者が Blender でキャラクターの形を作り、設定画と比較して仕上げるための拡張です。現在の版は **0.9.0** です。

## 原型を作る前に絵を用意する方へ

制作者は [作画用のページ](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/Astra-0.9.0-Design-ja.html) を保存してブラウザーで開くと、Blender を起動せずに6方向の台紙と日本語の作画指示文を作れます。

## Blender で原型を作る方へ

1. 制作者は [0.9.0 の配布ページ](https://github.com/hayatok/astra-modeler/releases/tag/v0.9.0) から `astra_modeler-0.9.0.zip` を保存します。旧版の作例を使っている方は、更新前に [移行手順](astra_modeler/FIT-ja.md) の第1節で参照先を確認し、旧版の `demo` フォルダー全体を拡張の外にコピーしてください。
2. [最初の操作](astra_modeler/QUICKSTART.md) では、制作者が頭部を作り、目の形を変えた候補を比べます。Astra は制作者が選んだ変更だけを原型に反映します。
3. [角度別の設定画を作る手順](astra_modeler/TURNAROUND-ja.md) では、制作者が作画用の台紙を用意したり、原型を15度ごとに一周撮影したりします。制作者は [日本語の作画指示文の例](docs/v9/design-ja.md) を使って、横や背面のデザインを決められます。原型がある場合、制作者は横を向いたときだけ目を隠す毛束を選び、Astra が作る調整案を確認できます。
4. [設定画を使う手順](astra_modeler/FIT-ja.md) では、制作者が目や前髪の輪郭を指定します。Astra はずれを測り、変更案を作り、採用した形を仕上げ後に再評価します。

制作者は [全機能の手順書と Codex の使い方](README.md) から、目的に合う作業を選べます。[別の角度から見たときの検証結果](docs/v9/results-ja.md) には、形が改善した条件と悪化した例を記載しています。

## 以前の資料を探している方へ

開発者は、以前このページに掲載していた [0.3.1 のキットの説明](https://github.com/hayatok/astra-modeler/blob/v0.8.0/README-ja.md) と [当時の検証記録](docs/v31/verification-ja.md) を、旧版を使う方のために保存しています。0.9.0 の ZIP には当時の作例や検証データが含まれていません。
