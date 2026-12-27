[**Blender 拡張 ZIP**](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/astra_modeler-0.8.0.zip)　・　[Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/astra-modeler-codex-0.8.0.zip)　・　[画面付きスタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Start-ja.html)

## 設定画の目と前髪に合わせて、立体を調整する

目尻の傾きが違う。毛先の位置は合っても、前髪の途中が太い。そんなとき、**Fit contours in 3D** で複数の調整項目を一度に試せるようになりました。Blender で形を少しずつ変えたときの輪郭を OpenCV で測り、設定画に近づく変更量を求めます。

![同梱のライラ。左から設定画、v0.7で維持した原型、輪郭補正した目](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.8.0/docs/v8/comparison.png)

- **目を合わせる**　左右の虹彩と白目を含む開口部を多角形でなぞると、目の間隔、高さ、大きさ、傾き、開き、虹彩の大きさを提案します。調整する項目は限定できます。視線は初期設定で保ちます。
- **前髪を合わせる**　3D ビューで選択した毛束の太さ、途中の曲がり、毛先の横位置と高さを調整します。
- **採用前に確かめる**　形を作り直し、部位ごとの誤差、11方向での虹彩の隠れ方、リグ構成などを検査します。**Check ±1 px** を併用すると、参照の位置を1画素動かしたときに判定が変わる案も保留になります。Astra Studio へ送る案は自分で選べます。

[イラストとのずれを見る](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Examples-ja.html)　・　[版名を隠して選ぶ](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Review-ja.html)　・　[目](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Shape-ja.html)　・　[前髪](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Hair-ja.html)　・　[仕上げ後](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Finish-ja.html)

## 効果と制限

入力に使わなかった3方向で見本と比べました。同じ造形エンジンを使った復元課題で、各24例に保留も含めています。

| 部位 | v0.7.0 の平均誤差 | 輪郭補正の平均誤差 | 改善・同等・悪化 |
| --- | ---: | ---: | ---: |
| 目 | 2.11 px | **1.17 px** | 20・2・2 |
| 前髪 | 33.87 px | **19.22 px** | 21・3・0 |

前髪の平均は、片方だけで毛束が完全に隠れたときの扱いに影響されます。中央値は4.17 → 0.27 px でした。同梱のライラで、仕上げ後に線を含めた正面の前髪を再測定した値は8.66 → 7.02 px。斜め上から見ると奥の虹彩が隠れる角度が残ります。

見本のレンダーと並べ、版名を隠して開発用のAIが比較した48件では、新版が近い31件、判別できない15件、旧版が近い2件でした。旧版を選んだ2件は、全体の誤差が減ってもまぶたにかかる毛先や、髪飾りの下から出る毛先の長さが気になった例です。[差が見える例と判断が分かれた例](https://github.com/hayatok/astra-modeler/blob/v0.8.0/docs/v8/sight.png)

人の好みや可愛さの向上は未検証です。学習済みの美的評価モデルは比較実験のみに使いました。自動採用には使いません。輪郭補正では試しに形を作って測る分、従来の提案より処理に時間がかかります。

[改善例と悪化例を確認する](https://github.com/hayatok/astra-modeler/blob/v0.8.0/docs/v8/results-ja.md)　・　[仕組みと制限](https://github.com/hayatok/astra-modeler/blob/v0.8.0/docs/v8/method-ja.md)　・　[追試する](https://github.com/hayatok/astra-modeler/blob/v0.8.0/docs/v8/reproduce-ja.md)

## 導入と更新

1. Blender 4.3 以降の **Preferences → Get Extensions → Install from Disk** で `astra_modeler-0.8.0.zip` を選びます。0.6、0.7 と同じ拡張 ID です。更新の前に制作中のファイルと以前の ZIP を控えてください。Codex から使う場合は別のスキル ZIP を使います。
2. 3D ビューの **N → Astra → Astra • Reference Fit** を開きます。**Built-in → Examples → Try Lyra • Temporary demo** で動作を確認できます。基本の計測は追加のインストール不要です。
3. 輪郭補正には外部の Python、NumPy、OpenCV が必要です。[日本語の手順](https://github.com/hayatok/astra-modeler/blob/v0.8.0/astra_modeler/FIT-ja.md) に沿って設定し、**Test OpenCV worker** で確認します。計算はローカルで動作します。
4. ライラの原型に [目のガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/lyra-eye-contours.json) または **Examples → Lyra Hair** を使います。**Measure** でカメラと範囲を確認し、**Fit contours in 3D** と **Check ±1 px** をオンにして **Suggest** を実行します。レポートで見え方を確認し、採用する場合は **Send plan to Studio** に進みます。

HTML はダウンロード後にブラウザで開いてください。ブラウザでの比較にネット接続は不要です。[操作手順の Markdown ファイル](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/FIT-ja.md) も保存できます。

Linux x86_64 の Blender 4.3.2、4.5.10 LTS、5.0.1、5.2.0 LTS で配布用 ZIP の新規導入、更新、非同期の提案を確認しました。[実行した項目](https://github.com/hayatok/astra-modeler/blob/v0.8.0/results/v8/validation.json) ・ [継続テストの結果](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [配布物の SHA-256](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/SHA256SUMS.txt)
