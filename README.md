# Astra Modeler 0.17.0

Blender と Codex で、設定画からアニメ調の3Dキャラクターを作るための拡張です。顔・髪・体型・衣装をレシピで調整し、全身リグと表情を備えた Blender ファイルや GLB に書き出せます。処理はローカルで完結します。

[Blender 拡張](dist/astra_modeler-0.17.0.zip) ・ [Codex スキル](dist/astra-modeler-codex-0.17.0.zip) ・ [はじめ方](README-ja.md) ・ [公開 API](astra_modeler/EXTENSIONS-ja.md) ・ [作例](examples/v17) ・ [検証結果](docs/v17/results-ja.md)

## 0.17.0　Blender と Codex のあいだで判断を引き継ぐ

顔に違和感があれば、まず同じ構図で前髪と影を外します。隠れていた目は原画に近いと分かったら、髪の工程へ移り、直した後に顔を再確認します。各工程で作る画像、残す特徴、採用した案を一つのフォルダーで共有します。

| 初案 | 採用案 |
| --- | --- |
| ![ミオの前髪の初案](results/v17/mio-base.png) | ![ミオの前髪の採用案](results/v17/mio-choice.png) |
| ![ナオの肩の初案](results/v17/nao-base.png) | ![ナオの肩の採用案](results/v17/nao-choice.png) |

- **9工程で判断を記録**　全身ラフ、身体、顔、髪、衣装、陰影、リグ、総合印象、出力。対象部位だけの工程も選べます。Blender の「エージェントとの制作工程」と Codex の `workflow` で共通の進捗を使います。
- **同条件で比較**　18種類の確認撮影、骨や毛束の投影、断面のグラフ。編集案は別ファイルに保存し、元案を選び直せます。技術検査の合格と見た目の採用は別々です。
- **実物を仕上げる**　途中で細くなりすぎる束の断面と、挙腕でへこむ肩のウェイトを部分的に調整できます。採用前に原画や他の姿勢を確認してください。
- **制作例を取り込む**　出典と適用条件を明示した31件の技法を収録しました。自分の技法は JSON で案件ごとに追加できます。

[制作工程とコマンド](astra_modeler/WORKFLOW-ja.md) ・ [ミオとナオの再現手順](examples/v17/README-ja.md) ・ [結果と限界](docs/v17/results-ja.md)

調査ノート　[顔と髪](docs/v17/head-ja.md) ・ [身体と変形](docs/v17/body-ja.md) ・ [衣装と装飾](docs/v17/clothing-ja.md) ・ [画風と印象](docs/v17/shading-ja.md)

~~~sh
python astra_modeler/agent.py workflow list --step face
python astra_modeler/agent.py workflow start notes --focus face hair --reference examples/styles/Mio.png --goal "前髪と眉上の隙間" --keep "両目の光と眉の傾き"
python astra_modeler/agent.py atelier --recipe examples/cuts/Mio.json --views face profile -o mio
python astra_modeler/agent.py workflow inspect notes mio/model.blend --step face --method occlusion
~~~

`notes/index.html` で画像を確認し、`notes/next.json` の判断候補から選びます。必要に応じて追加資料を依頼します。

## まず作例を動かす

Blender 4.3 以降と Python 3.11 以降を使用します。Blender の実行ファイルが PATH にない場合は環境変数 `BLENDER` を設定します。下はリポジトリのルートで実行する例です。毎回新しい出力先を使います。

~~~sh
python astra_modeler/agent.py doctor --recipe examples/v16/singer.json --extension examples/v16/concert.json --guide examples/v16/guide.json -o draft
python astra_modeler/agent.py atelier --recipe examples/v16/singer.json --extension examples/v16/concert.json --guide examples/v16/guide.json --views front face profile nape --require-pass --glb -o draft
python astra_modeler/agent.py atelier draft/model.blend --expression Vowel.A=0.9 --expression Blink=0.4 --pose wave --views face hand -o wave
~~~

`draft/index.html` で立体と検査結果を確認し、`draft/model.blend` を開いて編集します。`draft/model.html` は出力した GLB の簡易表示用です。手作業の変更がある場合は保存したシーンを基準にしてください。

## 作例を仕上げて比較する

~~~sh
python astra_modeler/agent.py adjust draft/model.blend --sections RWing RPoint -o rings
python astra_modeler/agent.py adjust draft/model.blend --edits examples/v16/finish.json --preview -o changes
python astra_modeler/agent.py adjust draft/model.blend --edits examples/v16/finish.json --extension examples/v16/concert.json --glb -o finished
python astra_modeler/agent.py capture draft/model.blend --poses --render -o before
python astra_modeler/agent.py capture finished/model.blend --poses --against before --render -o after
~~~

`after/index.html` で同じ4姿勢を見比べます。新規生成時に塗りや陰影も合わせたい場合は、[作例の手順](examples/v16/README-ja.md)で最初から `--edits` を指定します。

## 衣装パックや母音を更新する

下の1行目は新しいパックとレシピを作ります。2行目は保存したモデルの「あ」と「う」のシェイプキーだけを調整し、別のシーンファイルを出力します。それぞれ先ほど作った `draft` から始める例です。

~~~sh
python astra_modeler/agent.py revise --recipe draft/recipe.json --extension draft/extensions/concert.json --pack concert --garment Braid.R radius=1.1 --expression Vowel.A smile=0.46 -o costume2
python astra_modeler/agent.py retune draft/model.blend --extension draft/extensions/concert.json --pack concert --expression Vowel.A mouth=0.93 smile=0.46 --expression Vowel.U mouth_width=0.69 --glb -o voice2
~~~

## 関連資料

- [制作手順と設定項目](astra_modeler/ATELIER-ja.md) ・ [Codex 用ガイド](codex/SKILL.md) ・ [Godot 連携](integrations/godot/README-ja.md)
- [0.17.0 の検証データ](results/v17/checks.json) ・ [ファイルの照合](SHA256SUMS.txt) ・ [ライセンス](astra_modeler/LICENSE)
- 旧版の記録　[0.16.0 の仕上げ](docs/v16/results-ja.md) ・ [0.15.0 の衣装と表情](docs/v15/results-ja.md) ・ [0.14.0 の顔の3方式比較](docs/v14/results-ja.md) ・ [6作例と旧版の配布物](https://github.com/hayatok/astra-modeler/releases/tag/v0.14.0)
- [0.13.1 の前髪](docs/v131/results-ja.md) ・ [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
