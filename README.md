# Astra Modeler 0.16.0

Blender と Codex で、設定画からアニメ調の3Dキャラクターを作るための拡張です。顔・髪・体型・衣装をレシピで調整し、全身リグと表情を備えた Blender ファイルや GLB に書き出せます。処理はローカルで完結します。

[Blender 拡張](dist/astra_modeler-0.16.0.zip) ・ [Codex スキル](dist/astra-modeler-codex-0.16.0.zip) ・ [はじめ方](README-ja.md) ・ [公開 API](astra_modeler/EXTENSIONS-ja.md) ・ [作例](examples/v16) ・ [検証結果](docs/v16/results-ja.md)

![ナオの正面、耳の後ろ、挙腕時の肩を同じ構図で比較](docs/v16/checks.jpg)

## 0.16.0 の変更

- **生成時の肩と衣装**　肩の動きを鎖骨、補助骨、上腕に分けます。袖ぐり、背中、パフスリーブの内側と腰の型紙を見直しました。
- **毛束と衣装の仕上げ**　根元を残して耳・頬・襟の近くを整え、装飾も一緒に移せます。衣装は素体、上着、縁取りの順で間隔とウェイトを調整します。新規生成と保存済みのシーンで同じ指示を使えます。
- **同じカメラで比較**　腕の4姿勢や指定した毛束の軌跡を撮影します。素体、袖、縁取りを分けて、どの段階で崩れたかを見ます。
- **作業の整理**　匿名の顔比較は `--ballot`、衣装の正負モーフ分割は `--split-morphs` 指定時のみです。作成済みのシーンは実メッシュから断面を取得できます。

[機能の棚卸しと実測](docs/v16/results-ja.md) ・ [Astra の制作事例](docs/v16/astra-research-ja.md) ・ [Opus 5.6 の制作事例](docs/v16/opus-research-ja.md)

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
- [0.16.0 の検証データ](results/v16/checks.json) ・ [ファイルの照合](SHA256SUMS.txt) ・ [ライセンス](astra_modeler/LICENSE)
- 旧版の記録　[0.15.0 の衣装と表情](docs/v15/results-ja.md) ・ [0.14.0 の顔の3方式比較](docs/v14/results-ja.md) ・ [6作例と旧版の配布物](https://github.com/hayatok/astra-modeler/releases/tag/v0.14.0)
- [0.13.1 の前髪](docs/v131/results-ja.md) ・ [0.13.0 の髪](docs/v13/results-ja.md) ・ [0.12.0 の画風](docs/v12/results-ja.md) ・ [0.11.0 の顔](docs/v11/results-ja.md) ・ [0.10.0 の全身](docs/v10/results-ja.md) ・ [過去の配布版](https://github.com/hayatok/astra-modeler/releases)

新規制作向けです。旧版のシーンや毛束の編集データを使い続ける場合は、その版の配布物も保管してください。
