# Astra Modeler 0.17.0　Blender と Codex で判断を引き継ぐ

顔、髪、身体、衣装、陰影、リグの担当を切り替えても、何を残し、どこを直すかを同じフォルダーから再開できます。

## 主な変更

- 全身ラフから出力まで9工程。部位を絞って始め、観察結果から問題のある工程へ戻れます。
- 18種類の比較撮影と31件の技法。出典、適用条件、順序、傷めたくない特徴を同じ場所から確認できます。プロジェクト独自の技法も JSON で追加できます。
- 元の .blend を残して別案を撮影し、採用した案を指定できます。画像・根拠・追加資料をオフラインの制作ノートに保存します。
- 毛束の長さに沿った幅・厚みの調整、肩の部分的なウェイト補正、関節と毛束の投影を追加しました。

ミオの前髪は4案を比較し、ナオの肩は腕を下ろす・水平・上げる姿勢で選定しました。2例での局所的な改善です。自動採点、X の自動取得、ゲーム側の動作保証は含みません。

## ファイル

まとめて試す場合は **Astra-0.17.0-Complete-ja.zip** を展開して **Astra-0.17.0-Start-ja.html** を開きます。Blender にインストールするファイルは中にある拡張 ZIP です。

- `astra_modeler-0.17.0.zip`　Blender 4.3 以降の拡張
- `astra-modeler-codex-0.17.0.zip`　Codex 用スキルと同じ実装
- `astra_modeler_godot-0.17.0.zip`　任意の Godot 連携
- `Astra-0.17.0-Example.zip`　ミオとナオの作例、原画、計画と技法
- `Astra-0.17.0-Guide-ja.html`　原画のガイド編集
- `WORKFLOW-ja.md`、`ATELIER-ja.md`、`EXTENSIONS-ja.md`　制作工程、操作手引き、拡張方法
- `head-ja.md`、`body-ja.md`、`clothing-ja.md`、`shading-ja.md`　分野別の調査と出典
- `results-ja.md`、`checks.json`　比較結果と制約、数値記録
- `SHA256SUMS.txt`　配布ファイルの照合用
