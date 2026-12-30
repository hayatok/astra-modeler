# 顔の印象を、画風に合わせて作り分ける

Astra Modeler 0.12.0 では、顔の寸法や髪型を保ちながら、瞳の反射、輪郭線、肌の陰影、髪の光を変えられます。正面、斜め、表情を見比べて、何を残し、何を直すか決めるための評価画面も追加しました。

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Complete-ja.zip)　[Blender 用](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra_modeler-0.12.0.zip)　[Codex 用](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra-modeler-codex-0.12.0.zip)　[比較画面](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Review-ja.html)

![同じ顔の寸法と配色で描き分けた4つの画風](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.12.0/docs/v12/looks.jpg)

## 変更点

- 「スタイル」にセル画、水彩、ペン画・モノクロ、宝石光・ゲーム調を追加。標準仕上げとの混ぜ方、輪郭の太さ、影の境界、鼻筋、唇、瞳と髪の光、筆触を調整できます。
- 目や唇の立体、まつ毛、顔と毛束の彩色、Blender の陰影を連動させました。セル画の笑顔は上の歯と舌の間に暗い部分を残し、白黒漫画は鼻筋と唇に斜線を入れます。
- 顔の計測点と原画から画風を提案します。Codex では `--style auto`、手動選択は `--style cel|wash|ink|jewel|standard` です。画風を選んだ根拠は `style.json` に記録します。
- `impression.html` で、人物の印象、表情と視線、画風、仕上がりの魅力を個別に評価できます。`--against` で表示条件の合う前案を指定し、A/B の版名と計測値を伏せて観察します。人や画像を確認できるエージェントが記入した評価は `opinion` で照合できます。
- 顔を同じ位置で縮小し、色のまとまりと目・眉・鼻・唇などの濃淡を比較します。差の大きい箇所には調整項目を表示します。
- 虹彩の内側を複数行でたどり、細いまつ毛を境界として拾う誤りを減らしました。極端な横目で副反射の位置が崩れるケースも修正しました。

## 0.11.0 と比較

ImageGen で新しい設定画を6枚作り、同じ初期レシピ、手動の計測点、配色、カメラ、照明で両版を動かしました。3枚は同じ主人公ナオの別画風です。左から原画、0.11.0、0.12.0 です。

![正面6例](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.12.0/docs/v12/front.jpg)

| 条件 | 正面の頭部 ↑ | 正面の中央部 ↑ | 縮小した顔の色差 ↓ | 瞳中心の誤差 ↓ |
| --- | ---: | ---: | ---: | ---: |
| 0.11.0 | 0.7897 | 0.8124 | 5.53 | 3.90 px |
| 旧版の顔寸法に画風だけ適用 | 0.8301 | 0.8440 | 4.16 | 3.90 px |
| 0.12.0 | 0.8292 | 0.8426 | 4.19 | 2.70 px |

正面の頭部の特徴類似度は6例で上がり、斜めは5例で上がりました。斜めのナオの水彩では旧版のほうが高い結果です。顔を 12 × 12 に縮小した色差は平均24.2%減りました。画風だけの条件が正面の類似度では僅かに上でしたが、検証用の瞳のずれと細かい色差も考慮して、複数行での虹彩計測を採用しました。

頭部と中央部の値は DINOv2 の特徴類似度です。魅力は別に観察しました。実装担当の Codex が版名と計測値を伏せて修正前の候補を比較したところ、画風は6例で新版が優勢、仕上がりの魅力は3例で新版が優勢、3例で同点でした。独立した人間の評価は実施していません。

[斜めの比較](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.12.0/docs/v12/turn.jpg) ・ [まばたき、笑顔、横顔](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.12.0/docs/v12/expressions.jpg) ・ [評価後の修正](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.12.0/docs/v12/finish.jpg) ・ [測定方法と例外](https://github.com/hayatok/astra-modeler/blob/v0.12.0/docs/v12/results-ja.md) ・ [検証レポートを保存](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/results-ja.md)

## 使い始める

Blender 4.3 以降で「プリファレンス → エクステンションを入手 → ディスクからインストール」から `astra_modeler-0.12.0.zip` を指定します。一括版は外側の ZIP だけ展開し、Start-ja.html を開きます。3D ビューポートの N → Astra → Astra アトリエでレシピを読み込んでください。

| ファイル | 内容 |
| --- | --- |
| [スタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Start-ja.html) | 一括版を展開したフォルダーで使う案内 |
| [ゲーム調のナオを動かす](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Jewel-ja.html) | GLB 入りのオフラインビューアー |
| [編集用モデル集](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Portraits.zip) | Blender 4.5 LTS の .blend と GLB が各6体 |
| [レシピ集](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Recipes.zip) | 原画、計測点、制作条件、画風と顔の調整記録 |
| [原画の計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/Astra-0.12.0-Guide-ja.html) | 自分の原画に計測点を置くローカルツール |
| [制作マニュアル](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/ATELIER-ja.md) | 顔、画風、髪、身体、衣装、出力 |
| [Godot 用連携](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra_modeler_godot-0.12.0.zip) | ゲーム側の動作確認用 |
| [SHA-256 一覧](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/SHA256SUMS.txt) | ダウンロードファイルの照合用 |

6体とも編集用シーンの再読み込みと GLB の再取り込みを確認し、視線・表情・まばたきの計288条件を検査しました。GLB の陰影は固定され、Blender の視点依存の輪郭や光沢とは見え方が異なります。画風の自動提案は正面に近い顔と計測点が対象で、配色と髪型の設計は別途必要です。アドオンと評価画面には外部 API や追加モデルの導入は不要です。
