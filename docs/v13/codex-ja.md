# Codex で髪の設計を詰める ｜ Astra Modeler 0.13.0

[Codex 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra-modeler-codex-0.13.0.zip)を展開し、`astra-modeler/SKILL.md` が `.agents/skills/astra-modeler/SKILL.md` になるようにプロジェクトに置きます。スキルに同梱した本体は Blender 拡張と同じものです。下のコマンドはソースを取得し、リポジトリのルートで実行する場合の例です。配布 ZIP だけで実行する場合は[作例の手順](recipes-ja.md)を使ってください。

## 依頼例

> Astra Modeler と SVG & 3D Design を使って、この設定画の髪を立体化して。まず顔とカメラを固定し、左右の外形、分け目、眉の見え方、耳の前を通る束、毛先の向きを設計して。原画で見えない後頭部の形は仮説として残して。最初の設計と調整案を別々に保存して、正面・左右斜め・頭頂・襟足を並べて確認して。最後に GLB を開き直して、髪留めや結び目が浮いていないか、表情を変えて目が隠れないかを教えて。

## まず毛束を設計する

`BLENDER` に Blender の実行ファイルを指定します。ナオの作例ではすでに顔を計測しています。髪の指定は設定画ごとに選んだ状態です。

~~~sh
python astra_modeler/agent.py atelier --recipe examples/cuts/Cel.json --guide examples/cuts/Cel-guide.json --drawing examples/styles/Cel.png --fit-hair --plan-hair -o plan
~~~

- `plan/index.html` で原画由来の緑の破線と外側の毛束を見ます。ずれの一覧から該当する束を選べます。
- `hair-fit.json` に画像の識別子と計測値、`hair-distance.json` に高さ別のずれと毛束名を記録します。後者は毛束の立体断面から求めた値で、耳や留め具も写るレンダーの画素差とは別の量です。
- `hair.svg` は正面、横、頭頂、背面の確認用です。`strands.svg` は正面と横の曲線の編集用です。`hair.blend` は Blender のカーブを直接動かすときに使います。

## 同じカメラで別案を作る

~~~sh
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Cel.png --views face quarter reverse profile high crown nape --require-pass -o first
~~~

`plan/index.html` で気になる束を編集し、変更したレシピを `edited.json` として保存します。形を更新するときは計測済みの幅を使い、`--fit-hair` を外します。

~~~sh
python astra_modeler/agent.py atelier --recipe edited.json --guide plan/guide.json --drawing examples/styles/Cel.png --views face quarter reverse profile high crown nape --against first --glb --motion --require-pass -o next
~~~

SVG で編集するときはこの手順も使えます。`plan/strands.svg` を複製し、対応する2本のパスの節数、高さ、終端の半径を保って編集します。

~~~sh
python astra_modeler/agent.py atelier --recipe plan/recipe.json --hair-svg edited-strands.svg --plan-hair -o combed
~~~

顔の幅は変えず、髪を直したときにどれほど人物の印象が変わるかを比べます。画面を縮小して外形と額の余白を確認してから、拡大して分け目、前髪とまつ毛の重なり、耳へのつながりを見ます。計測で不利でも立体として自然な箇所があれば、理由とともに記録します。

[制作マニュアル](../../astra_modeler/ATELIER-ja.md) ・ [6枚での比較](results-ja.md) ・ [同じ実験の再現方法](experiment-ja.md)
