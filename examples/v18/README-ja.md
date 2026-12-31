# セナとミオで試す Astra Modeler 0.18.0

作例 ZIP を展開した `atelier` を作業場所にします。Codex スキルの `scripts/astra_modeler/agent.py` の絶対パスを環境変数 `AGENT` に設定します。Blender が見つからないときは 環境変数 `BLENDER` に実行ファイルの絶対パスを設定します。リポジトリで使う場合は `examples/v18` に移動し、原画 `Mio.png` は `../styles/Mio.png` と読み替えてください。

## 新規制作　航海士セナ

既存シーンがなくても始められます。`sena.json` に青緑のロングヘア、琥珀色の瞳、羅針盤の髪飾り、衣装と毛束の調整値を含めました。次の例は配布用スキルだけで新規生成する手順です。`doctor` は出力フォルダーを作りません。

~~~sh
python "$AGENT" doctor --recipe sena.json -o sena
python "$AGENT" atelier --recipe sena.json --views face quarter profile front turn back --height 1024 --samples 9 --require-pass -o sena
~~~

`sena/index.html` を開き、両目、髪飾り、肩にかかる髪、背中の帯を確認します。リグ付きのモデルは `sena/model.blend` です。`sena/audit.json` の `errors` と `review` は別々に確認してください。`--require-pass` は技術エラーで停止します。要確認を残さず書き出したいときは `--require-clean` が使えます。

髪型の設計だけを見る場合は次の例を使います。設計段階の毛束に、後段の仕上げを足す前の形が表示されます。

~~~sh
python "$AGENT" atelier --recipe sena.json --plan-hair -o sena-hair
~~~

腰の帯を外した状態で布の重なりを確かめるには、既存のモデルを次のように撮影します。

~~~sh
python "$AGENT" workflow start waist --focus clothing --goal "帯の下にあるプリーツの位置を確認する" --keep "結び目と金具の位置"
python "$AGENT" workflow inspect waist sena/model.blend --step clothing --method isolate-garment --piece Sash.Silk --views back --poses present --height 512 --samples 3
~~~

`waist/index.html` の「完成」で、上着や髪も含めた見え方に戻します。`Sash.Silk` は腰の帯だけを指します。縁取りや垂れたリボンは別部品です。編集指示は既に適用されているので、同じ調整を重ねる必要はありません。

同梱の `sena-quarter.png` は斜め顔、`sena-turn.png` は全身です。帯を修正した前後は `sena-waist-before.png` と `sena-waist-after.png` で見比べられます。`sena-checks.json` は確認記録です。生成時は `sena.json` だけを指定します。

## ミオのシーン

~~~sh
python "$AGENT" atelier --recipe mio-wash.json --views face quarter --height 864 --samples 5 -o mio
~~~

水彩調のミオを `mio/model.blend` に生成します。レシピ内に前髪の仕上げが入っています。`mio-fringe.json` などの旧作例を重ねる必要はありません。以下は独立した例です。全部を順番に実行する必要はありません。毎回、新しいノート名を使います。

## 斜め顔から前髪を指す

~~~sh
python "$AGENT" workflow start notes --reference Mio.png --focus shading --goal "分け目の段差を調べる" --keep "目元の抜け"
python "$AGENT" workflow inspect notes mio/model.blend --step shading --test overview --views face quarter --height 864 --samples 5
python "$AGENT" workflow locate notes mio/model.blend --image 000001/current-quarter-full.png --at 430 219 --at 416 215
~~~

`notes/index.html` で開いた画像の一点を指定します。例の座標は同じ構図のときだけ有効です。開発時には最初の点の周囲に2束、次の点の周囲に1束がありました。撮影後に保存し直したファイルや原画には使えません。

## 気になる箇所だけ変えて比較する

**斜めから見た頬の張り**。目と口を動かす前に、髪のない造形と完成色を比べます。

~~~sh
python "$AGENT" workflow start cheeks --focus face --goal "頬の前側を少し丸める" --keep "顎の幅と目の間隔"
python "$AGENT" workflow inspect cheeks mio/model.blend --step face --method cheek --height 384 --samples 3
python "$AGENT" workflow inspect cheeks mio/model.blend --step face --repeat 1 --edits cheek.json
~~~

**膝から下の横顔**。まず素体で、ふくらはぎの後ろだけ変えます。密着した服の追従は明示したときだけです。

~~~sh
python "$AGENT" workflow start legs --focus body --goal "膝裏とふくらはぎの差を出す" --keep "正面の脚幅"
python "$AGENT" workflow inspect legs mio/model.blend --step body --method leg-planes --height 352 --samples 2
python "$AGENT" workflow inspect legs mio/model.blend --step body --repeat 1 --edits calf.json
~~~

**前髪の浮き**。`Veil6` の根元と先端を固定し、中ほどだけを前に出します。正面は中心線を維持します。横と主束の表示で違いが見えたら、分け目と補助束にも戻ってください。

~~~sh
python "$AGENT" workflow start arc --focus hair --goal "額に張り付いた前髪を浮かせる" --keep "正面の前髪の先と目の間隔"
python "$AGENT" workflow inspect arc mio/model.blend --step hair --method root-path --lock Veil6 --views face profile --height 360 --samples 2
python "$AGENT" workflow inspect arc mio/model.blend --step hair --repeat 1 --edits bend.json
~~~

二度目の撮影後は各ノートの `index.html` を開き、同じ画角で重ねて比較します。候補の `000002/model.blend` は元ファイルとは別です。採用時は `WORKFLOW-ja.md` の `record` 手順に従ってください。`results-ja.md` の局所編集は保存済みのミオを使った独立実験なので、今回新規生成したシーンとピクセル単位では一致しません。

## 衣装の縁だけを確認する

~~~sh
python "$AGENT" workflow start seam --focus clothing --goal "縁取りの浮きを調べる" --keep "襟の高さ"
python "$AGENT" workflow inspect seam mio/model.blend --step clothing --method isolate-garment --piece Uniform.Binding --views chest --poses arms_down mid_lift
~~~

別の衣装なら最初は `--piece` を省略し、部品一覧にある名前を使います。これは表示の切り替えで、既存のオブジェクトは分割しません。

## その他の同梱例

`singer.json` と `concert.json` は衣装・表情パックの例です。`face-plan.json` は工程順、`pleats.json` は技法の追加例です。衣装パック、制作ノート、調整案、生成用のレシピはそれぞれ別の入力です。
