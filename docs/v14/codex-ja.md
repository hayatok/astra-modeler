# Codex で顔と髪の設計を詰める ｜ Astra Modeler 0.14.0

[Codex 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.14.0/astra-modeler-codex-0.14.0.zip)を展開し、`astra-modeler/SKILL.md` が `.agents/skills/astra-modeler/SKILL.md` になるようにプロジェクトに置きます。スキルに同梱した本体は Blender 拡張と同じものです。下のコマンドはソースを取得し、リポジトリのルートで実行する場合の例です。配布 ZIP だけで実行する場合は[作例の手順](recipes-ja.md)を使ってください。

## 顔の確認を頼むとき

> 元の表情を維持し、正面と斜め、目を閉じた状態と笑顔を同じカメラで見せてください。視線と笑顔を同時に使ったときも確認してください。原画から受ける印象、奥行き、表情を別々に判定し、同じに見えるものは同順位で構いません。肌や髪の色を変える前に形状を確認し、どの操作で差が出たか残してください。

静止画では目の開き、虹彩の隠れ方、口角の高さを見ます。顔を回してから、閉眼途中の虹彩と口を半分開いたときの唇を確認します。輪郭や距離の数値だけでは、表情を再現できたかは判断できません。

## 髪の依頼例

> Astra Modeler と SVG & 3D Design を使って、この設定画の髪を立体化して。まず顔とカメラを固定し、左右の外形、分け目、眉の見え方、耳の前を通る束、毛先の向きを設計して。原画で見えない後頭部の形は仮説として残して。最初の設計と調整案を別々に保存して、正面・左右斜め・頭頂・襟足を並べて確認して。最後に GLB を開き直して、髪留めや結び目が浮いていないか、表情を変えて目が隠れないかを教えて。

## まず毛束を設計する

`BLENDER` に Blender の実行ファイルを指定します。水彩のミオの作例ではすでに顔を計測しています。髪の指定は設定画ごとに選んだ状態です。

~~~sh
python astra_modeler/agent.py atelier --recipe examples/cuts/Mio.json --guide examples/cuts/Mio-guide.json --drawing examples/styles/Mio.png --fit-hair --plan-hair -o plan
~~~

- `plan/index.html` で原画由来の緑の破線と外側の毛束を見ます。ずれの一覧から該当する束を選べます。
- `handoff.json` の `fringe_taper` に、額へ下ろした主な毛束の断面が急に細くなる位置が出ます。設計図の一覧で `Veil5` などの名前を選んで正面と横から確認します。最後の毛先は除外します。対象外の髪型や極端に短い束では値が出ないことがあります。
- `hair-fit.json` に画像の識別子と計測値、`hair-distance.json` に高さ別のずれと毛束名を記録します。後者は毛束の立体断面から求めた値で、耳や留め具も写るレンダーの画素差とは別の量です。
- `hair.svg` は正面、横、頭頂、背面の確認用です。`strands.svg` は正面と横の曲線の編集用です。`hair.blend` は Blender のカーブを直接動かすときに使います。

## 毛流れを先に決める

1. 根元が分け目のどちら側から出ているかを決めます。顔の中央に下ろす髪、こめかみに逃がす髪、耳の後ろへ送る髪に分けます。斜めの原画があれば耳の前後を見比べます。
2. 透ける前髪では額に下ろす量を減らします。全ての束を根元のすぐ下で極端に細くすると、細い線が一列にぶら下がって見えます。まず `hair.density` と `hair.part` を動かし、顔まわりを `hair.framing` で整えます。
3. 眉に向かう束の長さに差をつけ、外側の束を頬の曲面に沿わせます。一本だけ輪郭からはみ出た線を写す前に、隣の束や横顔とのつながりを確認します。外縁の誤差や断面の減少率は、見直す場所を探す目印として使います。

## 同じカメラで別案を作る

~~~sh
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Mio.png --views face quarter reverse profile high crown nape --require-pass -o first
~~~

`plan/index.html` で気になる束を編集し、変更したレシピを `edited.json` として保存します。形を更新するときは計測済みの幅を使い、`--fit-hair` を外します。

~~~sh
python astra_modeler/agent.py atelier --recipe edited.json --guide plan/guide.json --drawing examples/styles/Mio.png --views face quarter reverse profile high crown nape --against first --glb --motion --require-pass -o next
~~~

SVG で編集するときはこの手順も使えます。`plan/strands.svg` を複製し、対応する2本のパスの節数、高さ、終端の半径を保って編集します。

~~~sh
python astra_modeler/agent.py atelier --recipe plan/recipe.json --hair-svg edited-strands.svg --plan-hair -o combed
~~~

顔の幅は変えず、髪を直したときにどれほど人物の印象が変わるかを比べます。画面を縮小して外形と額の余白を確認してから、拡大して分け目、前髪とまつ毛の重なり、耳へのつながりを見ます。計測で不利でも立体として自然な箇所があれば、理由とともに記録します。

[制作マニュアル](../../astra_modeler/ATELIER-ja.md) ・ [6枚での比較](results-ja.md) ・ [同じ実験の再現方法](experiment-ja.md)
