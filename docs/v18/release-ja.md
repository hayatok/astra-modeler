# Astra Modeler 0.18.0　画面から修正箇所を見つける

気になった場所を制作ノートの画像で選び、Codex が保存元のシーンで部品名と境界を確認できます。前髪の形、頬の光、服の縁など、疑わしい箇所を一つずつ切り分け、同じカメラで案を見比べます。

- 9工程に11件の手順を追加。合計42件の技法と29種類の撮影を症状で選べます。追加資料を求めるときも、直前の観察に沿った画角や部品を提案します。
- 顔は頬前・頬横・顎の角、脚は腿・膝・ふくらはぎの6か所を局所調整。髪は根元と毛先を残して中ほどを曲げ、指定した画角で中心線を保てます。
- 水彩調の鼻の塗りと直線的な前髪の頭頂からのつながりを調整。衣装は既存部品ごとに表示を分離。リグでは複数姿勢の比較中も同じ画角を使います。
- ノートで2案を重ねて比較、案名を伏せた縮小表示、出力先の画面との見比べに対応。視覚的な採否は制作者とエージェントが記録します。

## 新規制作の作例　航海士セナ

配布スキルと `sena.json` でゼロから生成できます。羅針盤の髪飾りと、襟に当たる毛束を調整した値を収録しました。帯の形状は生成時にプリーツの外周に合わせます。Blender 5.2.0 で6方向を撮影し、5つの確認姿勢で技術エラーと要確認項目がともに0件になりました。ゲーム向けの軽量化・実機確認は含みません。

[斜め顔を見る](https://github.com/hayatok/astra-modeler/blob/v0.18.0/examples/v18/sena-quarter.png) ・ [全身を見る](https://github.com/hayatok/astra-modeler/blob/v0.18.0/examples/v18/sena-turn.png) ・ [制作手順](https://github.com/hayatok/astra-modeler/blob/v0.18.0/examples/v18/README-ja.md)

## 入手後の使い方

まず `Astra-0.18.0-Complete-ja.zip` を展開し、`Astra-0.18.0-Start-ja.html` を開きます。ミオの比較5組をそのまま閲覧できます。

| ファイル | 目的 |
| --- | --- |
| `astra_modeler-0.18.0.zip` | Blender 4.3 以降のディスクからインストール |
| `astra-modeler-codex-0.18.0.zip` | Codex スキルと同じ処理系 |
| `astra_modeler_godot-0.18.0.zip` | 任意の Godot 用連携 |
| `Astra-0.18.0-Example.zip` | セナのレシピと作例画像、ミオの原画と調整案、衣装・表情パック |
| `Astra-0.18.0-Guide-ja.html` | 部位別の図解 |
| `WORKFLOW-ja.md`、`ATELIER-ja.md`、`EXTENSIONS-ja.md` | 制作ノート、モデリング、パックの使い方 |
| `head-ja.md`、`body-ja.md`、`clothing-ja.md`、`shading-ja.md` | 0.17 で調べた部位ごとの制作資料 |
| `research-ja.md` | 追加調査の出典と採否 |
| `results-ja.md`、`checks.json` | セナとミオの実測と限界。セナの数値データは作例 ZIP 内 |
| `SHA256SUMS.txt` | 同じ階層の配布物を照合する一覧 |

`workflow locate` は保存済みの Atelier シーンと同じファイルから新たに CLI 撮影した画像が対象です。外部の原画や古い画像の逆引きはできません。出力先の見え方は、その環境の画面を用意して確認してください。
