## Astra Modeler 0.8.1　自分のキャラクターを作り、設定画と見比べる

Astra Modeler は、制作者が Blender でキャラクターの形を調整するための拡張です。0.8.1 では、Blender の日本語設定に合わせて Astra の操作名も日本語に切り替わります。手順書には、制作者がどのボタンを押すと、Astra が何を表示し、どのファイルを変更するかを順に記載しました。

### 1　旧版の作例を参照している方は、更新前に資料をコピーしてください

**0.8.1 には作例が含まれていません。** Blender は拡張を更新するときに旧版のフォルダーを置き換えます。ご自身の制作フォルダーにある資料だけを参照している方は、そのまま第2節へ進めます。

1. **更新前**に、制作者は作業中の `.blend` を別名で保存します。次に、制作者は旧版の `demo` フォルダー全体を拡張の外にある制作フォルダーへコピーします。
2. **更新後**に、制作者は旧版のファイルを参照していた欄でコピー先を指定します。Astra は保存済みの参照先を自動で変更しません。制作者は [移行手順の第1節](https://github.com/hayatok/astra-modeler/blob/v0.8.1/astra_modeler/FIT-ja.md) で、「計測資料」「資料JSON」「形状ガイド」など、機能ごとの入力欄を確認できます。

### 2　用途に合うファイルを選ぶ

| 目的 | ファイルと使い方 |
|---|---|
| Blender 4.3 以降に拡張を入れる | 制作者は Blender の「ディスクからインストール」で [astra_modeler-0.8.1.zip](https://github.com/hayatok/astra-modeler/releases/download/v0.8.1/astra_modeler-0.8.1.zip) を展開せずに指定します。 |
| 初めて頭部を作り、目の形を比べる | 制作者は [日本語スタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.8.1/Astra-0.8.1-Start-ja.html) を保存し、ブラウザーで開きます。最初の比較には設定画も OpenCV も不要です。 |
| 自分の設定画に合わせる | 制作者は [Reference Fit の手順書](https://github.com/hayatok/astra-modeler/blob/v0.8.1/astra_modeler/FIT-ja.md) で、画像の登録、OpenCV の準備、補正案の判定、仕上げ後の再評価の手順を確認できます。 |
| Codex から使う | 制作者は [astra-modeler-codex-0.8.1.zip](https://github.com/hayatok/astra-modeler/releases/download/v0.8.1/astra-modeler-codex-0.8.1.zip) を展開し、`astra-modeler` フォルダーをプロジェクトの `.agents/skills/` に置きます。 |
| 保存したファイルを照合する | 制作者は [SHA256SUMS.txt](https://github.com/hayatok/astra-modeler/releases/download/v0.8.1/SHA256SUMS.txt) で、両方の ZIP、スタートガイド、`FIT-ja.md` の SHA-256 値を確認できます。 |

GitHub が自動で作る **Source code** は開発用のソース一式です。Blender で使う方は、表の先頭にある `astra_modeler-0.8.1.zip` を選んでください。

### 3　制作中の画面で変わったこと

- **操作名**　制作者が Blender の表示言語を日本語に設定し、インターフェイスの翻訳を有効にすると、Astra は目の形を調整する欄に「目の倍率」「目の開き」と表示します。英語表示を使う方は、スタートガイド第2節の対照表で英語の操作名を確認できます。
- **計測画面**　制作者が「ずれを測る」を押すと、Reference Fit が設定画と原型のずれを部位ごとに示します。Astra が補正案を保留した場合は、比較画面に保留の理由と次に確認する箇所が表示されます。
- **比較画面**　制作者が「案名を確認」を押すと、Studio が A と B の候補 ID と形状検査の結果を示します。投票は任意です。制作者が Blender で「採用案を原型に反映」（Apply checked choice）を押すまで、Studio は原型を変更しません。

Blender 用と Codex 用のどちらの ZIP にも、作例の設定画、レシピ、マスク、検証用モデル、評価データは含まれていません。Astra には、特定の作例を呼び出すボタンや特定の検証を再実行する機能もありません。

### 4　輪郭補正の効果と今回の動作確認

0.8.1 は 0.8.0 の輪郭補正を引き継ぎます。[検証結果の要約](https://github.com/hayatok/astra-modeler/blob/v0.8.1/docs/v81/results-ja.md) では、0.7.0 と 0.8.0 の比較で形が改善した場合と悪化した場合を説明しています。[0.8.1 の動作確認](https://github.com/hayatok/astra-modeler/blob/v0.8.1/docs/v81/testing-ja.md) では、今回の配布ファイルの中身、旧版からの移行、日本語の表示について検査結果を確認できます。
