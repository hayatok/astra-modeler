**[Blender 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/astra_modeler-0.7.0.zip)**　・　[Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/astra-modeler-codex-0.7.0.zip)　・　[日本語ガイド](https://github.com/hayatok/astra-modeler/blob/v0.7.0/astra_modeler/FIT-ja.md)

## 設定画を見ながら、直す毛束を選べます

Reference Fit は設定画とモデルを同じ視点で比較し、形状のずれを部位ごとに表示します。3D ビューで毛束をクリックし、M で設定画と差分を切り替えます。補正案の比較と反映には Astra Studio を使います。採用する形は制作者が選びます。

![Lyra の前髪を選択し、設定画と投影の差を色で確認する画面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.7.0/docs/v7/viewport.png)

- **マスクを確認する**　対象範囲や除外領域を指定し、抽出したマスクをブラシで編集できます。追加・削除した画素と修正前後の面積を確認できます。
- **ずれを推定する**　任意の OpenCV 連携で、HSV・GrabCut による抽出、突出や不足の検出、毛先の双方向追跡が使えます。複数の毛束をまとめて動かす案がすべて保留になった場合、最大 2 本を個別に再検査します。
- **作業を続ける**　計測や提案を別プロセスで実行します。途中で中止できます。入力が変わった結果は別に保存し、古い計測からの誤反映を防ぎます。
- **仕上げを検査する**　輪郭線あり・なしと以前の仕上げを比較します。設定画に使わなかった最大 6 方向から、虹彩をどの部品が隠すかも確認できます。

## 導入と更新

[画面付きのスタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/Astra-0.7.0-Start-ja.html)をダウンロードすると、手順と画面をオフラインで参照できます。

Blender 4.3 以降で拡張 ZIP を展開せず、プリファレンスの「ディスクからインストール」で選びます。0.6 と同じ拡張 ID を使用します。旧版と併用する場合はユーザー環境を分け、制作中のファイルはコピーを保存してください。

**N → Astra → Astra • Reference Fit → Examples → Try Lyra** で同梱例を試せます。標準機能は追加設定不要です。OpenCV を使う場合だけ、NumPy と OpenCV を導入した外部 Python をアドオンの設定で指定します。自動インストールや画像の外部送信は行いません。

## 結果の読み方

同梱の Lyra では、生成ボーンの構成が変わる全量案と半量案を保留し、4 分の 1 の案を採用しました。仕上げ後の前髪の輪郭平均誤差は 8.66 → 8.06 px、境界 F1 は 19.42 → 19.54% になりました。単一の作例の値です。数値で好みや動作時の品質は判定できません。

[輪郭追跡の比較](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/Astra-0.7.0-Flow-ja.html) と [仕上げ検査](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/Astra-0.7.0-Finish-ja.html) は HTML を保存してブラウザーで開いてください。添付の `SHA256SUMS.txt` で配布ファイルを照合できます。

[動作環境と試験手順](https://github.com/hayatok/astra-modeler/blob/v0.7.0/docs/v7/testing-ja.md)　・　[仕様と制約](https://github.com/hayatok/astra-modeler/blob/v0.7.0/docs/v7/spec-ja.md)　・　[0.6.0 の ZIP](https://github.com/hayatok/astra-modeler/raw/v0.7.0/dist/astra_modeler-0.6.0.zip)
