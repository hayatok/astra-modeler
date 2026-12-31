# Astra Modeler 0.15.0

Blender と Codex で、設定画からアニメ調の3Dキャラクターを作るための拡張です。顔・髪・体型・衣装をレシピで調整し、全身リグと表情を備えた Blender ファイルや GLB に書き出せます。処理はローカルで完結します。

[Blender 拡張](dist/astra_modeler-0.15.0.zip) ・ [Codex スキル](dist/astra-modeler-codex-0.15.0.zip) ・ [はじめ方](README-ja.md) ・ [公開 API](astra_modeler/EXTENSIONS-ja.md) ・ [作例](examples/v15) ・ [検証結果](docs/v15/results-ja.md)

![ナオの5母音、袖口の変形、3フレームからの毛束の特定](docs/v15/checks.jpg)

## 0.15.0 でできること

- **プロジェクト固有の衣装と表情を再生成**　衣装メッシュ、取付先、ウェイト、発音用の口形などを JSON で登録し、レシピに版と内容のハッシュを残します。
- **歌唱口の編集**　5母音の追加、パックの版更新、既存のシェイプキーだけの微調整ができます。GLB ビューアの「口元」と「移り変わり」で発音の途中も確認できます。
- **局所修正**　後頭部を回り込むカメラで撮影したフレームから毛束名を特定し、必要な束に絞って編集します。細い飾り束は主束の骨を使えます。
- **維持したい特徴の保護**　視点が確認できた顔の原画に許容差を設け、範囲を超えたフィットの適用を止めます。
- **工程の見通し**　起動前の入力チェック、領域ごとの毛束と骨の配分、技術検査・要確認・目視待ちの区別を追加しました。

## まず作例を動かす

Blender 4.3 以降と Python 3.11 以降を使用します。Blender の実行ファイルが PATH にない場合は環境変数 `BLENDER` を設定します。下はリポジトリのルートで実行する例です。毎回新しい出力先を使います。

~~~sh
python astra_modeler/agent.py doctor --recipe examples/v15/singer.json --extension examples/v15/concert.json --guide examples/v15/guide.json -o draft
python astra_modeler/agent.py atelier --recipe examples/v15/singer.json --extension examples/v15/concert.json --guide examples/v15/guide.json --views front face profile nape --require-pass --glb -o draft
python astra_modeler/agent.py atelier draft/model.blend --expression Vowel.A=0.9 --expression Blink=0.4 --pose wave --views face hand -o wave
~~~

`draft/index.html` で立体と検査結果を確認し、`draft/model.blend` を開いて編集します。`draft/model.html` は出力した GLB の簡易表示用です。手作業の変更がある場合は保存したシーンを基準にしてください。

## 作り込んだ後の修正

下の1行目は新しいパックとレシピを作ります。2行目は保存したモデルの「あ」と「う」のシェイプキーだけを調整し、別のシーンファイルを出力します。それぞれ先ほど作った `draft` から始める例です。

~~~sh
python astra_modeler/agent.py revise --recipe draft/recipe.json --extension draft/extensions/concert.json --pack concert --garment Braid.R radius=1.1 --expression Vowel.A smile=0.46 -o costume2
python astra_modeler/agent.py retune draft/model.blend --extension draft/extensions/concert.json --pack concert --expression Vowel.A mouth=0.93 smile=0.46 --expression Vowel.U mouth_width=0.69 --glb -o voice2
~~~

## 関連資料

- [制作手順と設定項目](astra_modeler/ATELIER-ja.md) ・ [Codex 用ガイド](codex/SKILL.md) ・ [Godot 連携](integrations/godot/README-ja.md)
- [0.15.0 の検証データ](results/v15/checks.json) ・ [ファイルの照合](SHA256SUMS.txt) ・ [ライセンス](astra_modeler/LICENSE)
- 旧版の記録　[0.14.0 の顔の3方式比較](docs/v14/results-ja.md) ・ [6作例と旧版の配布物](https://github.com/hayatok/astra-modeler/releases/tag/v0.14.0)
- [0.13.1 の前髪](docs/v131/results-ja.md) ・ [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
