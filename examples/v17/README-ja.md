# Astra Modeler 0.17.0 の作例

**ミオ** は前髪の量と目元の隙間、**ナオ（Jewel）** は腕を上げる途中の肩と袖の比較です。両方ともオリジナルの Atelier キャラクターです。画像は自分で見て、その結果に沿った判断だけを記録してください。

配布用の作例 ZIP を展開したら `atelier` フォルダーで実行します。リポジトリではこのフォルダーにあるファイルに加えて `examples/cuts/Mio.json`、`examples/styles/Mio.png` と `Jewel.png`、`examples/v16` の4つの JSON を作業場所にコピーします。環境変数 `AGENT` は展開したスキルの `scripts/astra_modeler/agent.py` またはリポジトリの `astra_modeler/agent.py` の絶対パスです。

## ミオ　前髪の四案を比べる

`face-plan.json` は顔、髪、総合印象の順で見たい場合の例です。ここでは髪の実験だけを取り出し、先に髪を見ます。番号は新規作成から以下の通りに進めた時のものです。配布した実験記録とは異なります。

~~~sh
python "$AGENT" atelier --recipe Mio.json --views face profile --height 510 --samples 4 -o mio-original
python "$AGENT" atelier --recipe mio-density.json --views face profile --height 510 --samples 4 -o mio-b
python "$AGENT" workflow start bangs --focus hair face --goal "前髪のまとまりを原画に近づける" --keep "目の光と眉の傾き" --reference Mio.png
python "$AGENT" workflow inspect bangs mio-original/model.blend --step hair --method necking --lock Veil6 --views face quarter
python "$AGENT" workflow inspect bangs mio-original/model.blend --step hair --repeat 1 --edits mio-fringe.json
python "$AGENT" workflow inspect bangs mio-b/model.blend --step hair --repeat 1
python "$AGENT" workflow inspect bangs mio-b/model.blend --step hair --repeat 3 --edits mio-rhythm.json
~~~

`bangs/index.html` で R04 を選び、比較対象を R01 にします。「完成表示だけ」「中央を拡大」を切り替え、原画と斜めの見え方を確認します。

| 撮影 | 条件 |
| --- | --- |
| R01 | 既存のミオ |
| R02 | R01 の5つの束に対して、根元側の幅を保ちながら先端側の幅と厚みを変える |
| R03 | `density` と `feather` を変えて生成し直す |
| R04 | R03 の中央と両側で幅・向き・先端の高さを調整。付随する細い毛にも追従させる |

R04 に決めた場合の例です。R01 に戻す場合は `--select 1` にして、次の撮影で `mio-original/model.blend` を指定します。生成し直した別案を採る場合は `--change` で変更点を記録します。

~~~sh
python "$AGENT" workflow record bangs --step hair --choice accept --select 4 --change "密度と補助毛を変更し、中央と両側の高さを調整" --actor Codex --note "中央に主束が残り、眉の上に隙間が見える"
python "$AGENT" workflow inspect bangs bangs/000004/model.blend --step face --method occlusion
python "$AGENT" workflow status bangs
~~~

## ナオ　上腕と肩の追従を比べる

`finish.json` は0.16.0の髪と衣装の調整です。これを適用したモデルから始めると、今回の肩だけの違いを比較できます。既に適用したレシピには二重に追加しません。

~~~sh
python "$AGENT" atelier --recipe singer.json --extension concert.json --edits finish.json --views portrait --height 680 --samples 4 -o nao
python "$AGENT" workflow start shoulder --focus rig clothing --goal "水平にした腕の付け根を見る" --keep "下ろした時の肩の丸み" --card pleats.json
python "$AGENT" workflow inspect shoulder nao/model.blend --step rig --method shoulder-weights --height 336 --samples 2
python "$AGENT" workflow inspect shoulder nao/model.blend --step rig --repeat 1 --edits nao-shoulder.json
~~~

`shoulder/index.html` で「水平」「腕を上げる」「腕を下ろす」を切り替え、素体と服を見比べます。「関節と骨」で骨と輪郭の位置関係を確認できます。変更量と自己交差の検査結果は `shoulder/000002/changes.json` にあります。

R02 を採る場合の例です。衣装工程の `--method contrast` で髪に隠れた肌と布の重なりを確認します。`pleats.json` は別部位への技法の追加例で、衣装工程にだけ現れます。

~~~sh
python "$AGENT" workflow record shoulder --step rig --choice accept --select 2 --actor Codex --note "水平時に肩の谷が浅くなり、腕を下ろした時の外形を維持した"
python "$AGENT" workflow inspect shoulder shoulder/000002/model.blend --step clothing --method contrast
python "$AGENT" workflow status shoulder --html nao-review.html
~~~

より広く確認する場合は `--views shoulder_L shoulder_R`、別の撮影には `--method sleeve-rest` や `--method lifted-pleats` を使えます。最終的に採用した .blend はファイル名を確認し、別の作業場所にコピーしてから次の制作に使います。
