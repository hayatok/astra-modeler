# Astra Modeler 0.16.0　ナオの仕上げ

`singer.json` はナオ（Jewel）のゲーム用レシピです。`concert.json` は袖口の縁と宝石、5母音のパック、`finish.json` は毛束と衣装の調整、`guide.json` は原画の計測点です。一括版の作例 ZIP には `Jewel.png` も収録しています。ソース版では `examples/styles/Jewel.png` を参照してください。

## まず一体を作る

Blender 4.3 以降と Python 3.11 以降を用意し、`BLENDER` に実行ファイル、`AGENT` に展開した `astra_modeler/agent.py` の絶対パスを設定します。作例のフォルダーで実行します。各出力先は未使用のフォルダー名を指定してください。

~~~sh
python "$AGENT" doctor --recipe singer.json --extension concert.json -o nao
python "$AGENT" atelier --recipe singer.json --extension concert.json --edits finish.json --glb --motion --views portrait --height 680 --samples 4 --require-pass -o nao
~~~

`nao/model.blend` が編集ファイル、`nao/model.glb` が手振り付きのモデル、`nao/model.html` がオフラインの表示用ページです。`nao/recipe.json` は調整済みです。再生成時は `--edits` を外します。

## 仕上げの効果だけを見る

~~~sh
python "$AGENT" atelier --recipe singer.json --extension concert.json --views portrait --height 680 --samples 4 -o plain
python "$AGENT" capture plain/model.blend --poses --render --samples 4 -o plain-arms
python "$AGENT" capture nao/model.blend --poses --render --samples 4 --against plain-arms -o nao-arms
python "$AGENT" capture plain/model.blend --poses current --views face opposite reverse --trace-locks RWing RPoint RRoll0 RWisp0 --render --size 800 800 --samples 4 -o plain-hair
python "$AGENT" capture nao/model.blend --poses current --views face opposite reverse --trace-locks RWing RPoint RRoll0 RWisp0 --render --size 800 800 --samples 4 --against plain-hair -o nao-hair
~~~

`nao-arms/index.html` と `nao-hair/index.html` を開きます。ここで比べるのは0.16.0の標準生成と仕上げ後です。旧版と比べるときは `plain/model.blend` の代わりに0.15.0で保存した同じレシピのファイルを使います。両方を同じ0.16.0の撮影処理に渡してください。

## 作り込んだファイルを保つ

~~~sh
python "$AGENT" adjust plain/model.blend --sections RWing RPoint -o sections
python "$AGENT" adjust plain/model.blend --edits finish.json --preview -o delta
python "$AGENT" adjust plain/model.blend --edits finish.json --extension concert.json --glb -o copy
~~~

`delta/changes.json` で変更量と対象部品を確認します。`copy` は保存済みの塗りと骨を維持します。新規生成の `nao` は仕上げ後の形状で陰影を作るので、仕上げの指示が同じでも画素は一致しない場合があります。

別のキャラクターでは `finish.json` をコピーし、対象の束や部品、間隔を置き換えます。胸元の寄りで表示するには `capture` に `--poses arms_down hand_mouth --views chest --render` を、素体のみ見るにはさらに `--only Body.Skin` を指定してください。
