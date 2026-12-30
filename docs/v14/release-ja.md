# Astra Modeler 0.14.0　目元と口元の立体化

**0.14.0 は立体構造を強化した方式を採用しました。** 一番の理由は、ソラやレイの口角が上がるとき、下まぶたも一緒に持ち上がって目元まで笑って見えることです。正面と斜め35°で原画の印象を比べても首位でした。横を向いたときの自然さと、ミオの再現では陰影案の方が良いと判断しました。

## 変更点

- 頭部に眼窩を作り、白目とまぶたの曲面、まつ毛の付け根を調整しました。笑顔では頬と下まぶたが持ち上がります。
- 頭部のくぼみと唇の厚みを表情に合わせ、歯・舌・口の奥を別々の形状にしました。笑顔の途中で口内に肌が見える問題に対処しました。
- 6体の編集用 Blender ファイル、ゲーム用 GLB、ミオの3Dビューアーを採用版で更新しました。髪、身体、衣装はそのままです。
- オフライン比較画面に初回と再試験の計180カットと判定理由を収録しました。方式名を伏せて見比べられます。

## 選定結果

| 方式 | 再試験の総合 | 原画の印象 45% | 角度を変えたとき 30% | 表情 25% | 初回の総合 |
|---|---:|---:|---:|---:|---:|
| 現行 | 28.2 | 18.8 | 41.7 | 29.2 | 48.8 |
| 陰影 | 58.9 | 50.0 | 91.7 | 35.4 | 64.4 |
| 立体 | 62.9 | 81.2 | 16.7 | 85.4 | 36.9 |

初回は配布済みの 0.13.1 が基準です。口内の突き抜け、輪郭の欠け、閉じたまぶたの境界などを直して、3案を同じ条件で再比較しました。再試験の現行には開口補正だけが入っています。再試験で首位の立体案をそのまま採用しました。

4人の設定画6枚を使い、ナオの3画風を平均しました。ソラかレイを除くと首位は陰影案に変わる僅差です。開発を担当した Codex が、表示順を入れ替えて方式名を伏せた画像を目視で順位付けしました。評価者は1名で、見た目から方式を推測できます。点数は候補同士の勝敗をもとにした相対値で、改善率や美しさの絶対評価を示しません。

[詳しい結果](https://github.com/hayatok/astra-modeler/blob/v0.14.0/docs/v14/results-ja.md) ・ [再現手順](https://github.com/hayatok/astra-modeler/blob/v0.14.0/docs/v14/experiment-ja.md)

[正面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/front.jpg) ・ [斜め35°](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/turn.jpg) ・ [斜め62°](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/profile.jpg) ・ [閉眼](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/blink.jpg) ・ [笑顔](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/joy.jpg) ・ [色を外した顔の構造](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/sections.jpg) ・ [初回からの修正箇所](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.14.0/docs/v14/repairs.jpg)

横向きで奥の目と口角が輪郭にかかることがあります。口内は簡略形状です。GLB の三角形数は1体あたり約3,200〜4,400増えました。Blender 4.5.10 LTS で配布モデル6体の書き出しと読み戻しを確認しています。

## ダウンロード

初めて使う場合は [一括版](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Complete-ja.zip) を展開し、同梱の Start-ja.html を開いてください。拡張単体を使うときは下の Blender 用 ZIP をそのままインストールします。

- [Blender 拡張](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra_modeler-0.14.0.zip) ・ [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra-modeler-codex-0.14.0.zip) ・ [Godot 連携](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra_modeler_godot-0.14.0.zip)
- [比較画面](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Review-ja.html) ・ [ミオの3Dビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Mio-ja.html) ・ [計測ツール](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Guide-ja.html)
- [設定画とレシピ](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Recipes.zip) ・ [編集用の全身モデルと毛束](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Portraits.zip) ・ [ゲーム用の GLB](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Game.zip)
- [一括版の目次](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/Astra-0.14.0-Start-ja.html) ・ [制作マニュアル](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/ATELIER-ja.md) ・ [比較結果の詳細](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/results-ja.md) ・ [SHA-256](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/SHA256SUMS.txt)

拡張は Blender 4.3 以降、配布済みの .blend は Blender 4.5 LTS 以降を推奨します。比較に使用したのは Blender 4.5.10 LTS です。新規生成向けです。既存のモデルを自動で置き換える処理はありません。
