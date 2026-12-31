# Astra Modeler 0.18.0

Blender と Codex で、設定画からアニメ調の3Dキャラクターを作るための拡張です。顔・髪・体型・衣装をレシピで調整し、全身リグと表情を備えた Blender ファイルや GLB に書き出せます。処理はローカルで完結します。

[Blender 拡張](dist/astra_modeler-0.18.0.zip) ・ [Codex スキル](dist/astra-modeler-codex-0.18.0.zip) ・ [はじめ方](README-ja.md) ・ [公開 API](astra_modeler/EXTENSIONS-ja.md) ・ [作例](examples/v18) ・ [比較結果](docs/v18/results-ja.md)

## 航海士セナを作る

[セナのレシピ](examples/v18/sena.json) と配布スキルで、既存シーンを使わずに生成したモデルです。後ろ髪の弧を調整し、腰の帯をプリーツの外側に沿わせています。[再現手順と測定条件](examples/v18/README-ja.md)

| 斜め顔 | 全身 |
| --- | --- |
| ![セナの瞳と羅針盤の髪飾り](examples/v18/sena-quarter.png) | ![セナの全身と衣装](examples/v18/sena-turn.png) |

## 0.18.0　気になる箇所から実物の部品へ

ミオの鼻が三角に見える原因は水彩の塗りに、頭頂の段差は短い束の重なりにありました。拡大画像の一点から部品を照会し、形・塗り・光を切り分け、同じカメラで修正案を比較できます。

| 変更前 | 水彩の鼻と頭頂の束を更新 |
| --- | --- |
| ![ミオの正面・変更前](results/v18/face-a.png) | ![ミオの正面・変更後](results/v18/face-b.png) |
| ![ミオの斜め・変更前](results/v18/quarter-a.png) | ![ミオの斜め・変更後](results/v18/quarter-b.png) |

- **一面を動かす**　頬の張りや下顎、腿、膝、ふくらはぎを個別に調整。毛束の両端を固定して途中だけ曲げられます。
- **原因を絞る**　問題の画素から部品を特定し、毛束の構成、服の一部、左右の造形灯、視線と閉眼を個別に確認します。
- **見比べる**　修正案を同じカメラで重ねて表示。小さな画面では案名を隠して第一印象を比べられます。
- **エージェントに渡す**　9工程に29種類の撮影、出典と条件つきの42件の技法があります。症状に合うものだけを使います。

[工程ガイド](astra_modeler/WORKFLOW-ja.md) ・ [試せる作例](examples/v18/README-ja.md) ・ [今回の調査](docs/v18/research-ja.md) ・ [結果と限界](docs/v18/results-ja.md)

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
- [0.18.0 の比較データ](results/v18/checks.json) ・ [ファイルの照合](SHA256SUMS.txt) ・ [ライセンス](astra_modeler/LICENSE)
- 旧版の記録　[0.16.0 の仕上げ](docs/v16/results-ja.md) ・ [0.15.0 の衣装と表情](docs/v15/results-ja.md) ・ [0.14.0 の顔の3方式比較](docs/v14/results-ja.md) ・ [6作例と旧版の配布物](https://github.com/hayatok/astra-modeler/releases/tag/v0.14.0)
- [0.13.1 の前髪](docs/v131/results-ja.md) ・ [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
