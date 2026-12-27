## Astra Modeler 0.9.0 で、正面と横顔を見比べながら形を整える

制作者は、立体を作る前に6方向の設定画を用意できます。原型がある場合は、Astra が同じ原型を15度ずつ一周撮影します。制作者は、横を向くと目を隠す毛束や、正面からは分かりにくい鼻とあごの奥行きを確認し、元の形と調整案を見比べられます。

**これから原画を描く方へ**　制作者は [作画用のページ](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/Astra-0.9.0-Design-ja.html) を保存してブラウザーで開くと、Blender の導入前でも6方向の台紙を使えます。制作者が正面に残す特徴や横顔の重なりを入力すると、ページが日本語の作画指示文を用意します。

### 1　Blender に拡張を入れる

1. 制作者は作業中の `.blend` を別名で保存します。旧版の `demo` 内のファイルを参照している場合、制作者は更新前にそのフォルダー全体を制作フォルダーへコピーします。更新後に、制作者は [移行手順の第1節](https://github.com/hayatok/astra-modeler/blob/v0.9.0/astra_modeler/FIT-ja.md) に沿って参照先を変更してください。
2. 制作者は [**Blender 用 ZIP**](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/astra_modeler-0.9.0.zip) を保存し、Blender 4.3 以降の「ディスクからインストール」で ZIP をそのまま選びます。初めて使う方は [日本語スタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/Astra-0.9.0-Start-ja.html) を保存し、ブラウザーで開いてください。
3. 制作者はオブジェクトモードでポインターを3Dビューポートに置き、**N → Astra → Astra • 角度別の設定画** を開きます。台紙の作成と原型の撮影には OpenCV は不要です。

### 2　手元の資料に合わせて作業を選ぶ

| 手元の資料 | 制作者の操作 | Astra が示す結果 |
|---|---|---|
| 正面の絵やデザイン案 | 制作者は「原型を作る前に台紙を用意」を選びます。 | Astra は6方向の台紙と作画指示文を保存します。制作者が3方向以上で同じ目印を指定すると、確認画面には図ごとのずれと、基準の図を残す場合の修正位置が表示されます。 |
| 編集中の原型や仕上げシーン | 制作者は「15度ごとに一周（24枚）」を選び、画像を書き出します。 | 制作者は確認画面をドラッグして向きを変え、同じ角度で修正前後の画像を比較できます。 |
| 横を向くと髪が目を隠す原型 | 制作者は動かしてよい毛束を1〜8本選びます。 | OpenCV が虹彩の隠れ方を測り、Astra は条件を満たす場合に毛束の奥行きを調整する案を示します。 |
| 正面と斜め、または正面と横の原画 | 制作者は各図のカメラを合わせ、同じ部位の輪郭を指定します。 | Astra は正面のずれも監視しながら、鼻・唇・あご、目、前髪のいずれかを前後に動かす案を作ります。 |

Astra は作画指示文と台紙を端末内で作ります。画像生成サービスを使う場合、制作者は [日本語の作画指示文の例](https://github.com/hayatok/astra-modeler/blob/v0.9.0/docs/v9/design-ja.md) を参考に、必要な資料を選んでサービスに渡します。生成した下絵では左右の飾りや髪型が変わることがあるため、制作者は下絵と元のデザインを見比べてください。

### 3　調整案を比べてから、原型に反映する

制作者は [角度別の設定画の手順書](https://github.com/hayatok/astra-modeler/blob/v0.9.0/astra_modeler/TURNAROUND-ja.md) と [OpenCV の導入手順](https://github.com/hayatok/astra-modeler/blob/v0.9.0/astra_modeler/FIT-ja.md) に沿って調整案を作ります。Astra は候補を別に保存します。制作者が Studio で候補を選んで「採用案を原型に反映」を押すまで、元の形は変わりません。

開発者は、54体の原型からそれぞれ立体の見本を作り、調整に使わなかった4方向から各原型と見本を比べました。輪郭の平均誤差は、正面だけで調整した場合の 3.27 px から、複数方向で奥行きを調整した場合の 1.52 px に減りました。開発者が各原型で最もずれた方向を調べると、その誤差の平均も 5.81 px から 2.32 px に減りました。髪の原型1体では、正面だけの調整のほうが見本に近くなりました。[検証結果と限界](https://github.com/hayatok/astra-modeler/blob/v0.9.0/docs/v9/results-ja.md) にはカメラの設定がずれた場合や、髪が目を隠す場合の結果も記載しています。

### 4　必要なファイルを保存する

- 制作者は [角度別の設定画の手順書](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/TURNAROUND-ja.md) と [Reference Fit の手順書](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/FIT-ja.md) を端末に保存できます。
- Codex を使う方は [Codex 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/astra-modeler-codex-0.9.0.zip) を展開し、`astra-modeler` をプロジェクトの `.agents/skills/` に置きます。
- 開発者は [動作確認の記録](https://github.com/hayatok/astra-modeler/blob/v0.9.0/docs/v9/testing-ja.md) と [SHA256SUMS.txt](https://github.com/hayatok/astra-modeler/releases/download/v0.9.0/SHA256SUMS.txt) で配布ファイルを照合できます。

どちらの ZIP にも、検証用のモデルや原画、検証記録、特定の作例や試験を再現する機能は含まれません。GitHub の **Source code** は開発用のソース一式です。
