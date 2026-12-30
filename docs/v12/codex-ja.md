# Codex で顔の印象と画風を合わせる ｜ 0.12.0

[Codex 用 Skill](https://github.com/hayatok/astra-modeler/releases/download/v0.12.0/astra-modeler-codex-0.12.0.zip) の astra-modeler フォルダーを、利用する Codex のスキル検索先に展開します。Blender 4.3 以降の実行ファイルを PATH か環境変数 BLENDER に設定してください。以下はソースからの例です。Skill 版では実行するスクリプトのパスを展開先の scripts/astra_modeler/agent.py に置き換えます。

## 設定画に添える依頼例

> Astra Modeler と SVG & 3D Design を使って、このキャラクターを立体化して。最初に、縮小した原画で視線が集まる所、まぶたの重さ、口角の上がり方を言葉にして。顔は正面から計測し、瞳の中心と斜めの絵は検証用に残してね。髪は分け目、主な毛束、細い毛束を設計し、眉とこめかみの見え方を確認してから作って。
>
> 同じ顔とカメラで標準仕上げと画風を合わせた案を作って。両案とも正面と斜めを確認し、人物の印象、表情と視線、画風、仕上がりの魅力を別々に評価して。点数が上がっても本人らしさが弱まった箇所は理由を書いて。最終案の .blend、レシピ、比較画像、ゲーム用 GLB を渡して。

## 1. 形を先に決める

~~~sh
python astra_modeler/agent.py atelier --recipe examples/styles/Cel.json --guide examples/styles/Cel-guide.json --drawing examples/styles/Cel.png --fit --trace-face --style auto --study-face -o plan
~~~

`face-guide.html` で自動点を確認し、原画のまつ毛と虹彩が区別されているかを見ます。`fit.json` に顔の寸法の提案、`style.json` に画風の候補と根拠、`recipe.json` に適用値があります。手で直す場合は完成したレシピをコピーし、別の場所に保存します。画風選択に配色や髪型の設計は含まれません。

## 2. 画風を比較する

~~~sh
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Cel.png --style standard --views face quarter reverse profile -o base
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/styles/Cel.png --views face quarter reverse profile --against base --require-pass --glb --motion -o proposal
~~~

2案目で `--style` を省くとレシピの提案を保持します。強すぎるときは `--style-strength 0.7` のように指定します。原画、切り抜き、カメラ、光源、表情、解像度を揃えてください。保存済みのシーンの形や色を変更するときは Blender 内で編集するか、レシピから新しい案を作ります。

## 3. 先入観を減らして見る

- 自分で見るときは `proposal/impression.html` を開きます。縮小、全体、顔の中心の順で確認し、4項目の点数と理由を保存します。
- 画像を見られるエージェントに依頼するときは `proposal/blind/` だけを渡します。`request.json` と画像を確認させ、`ballot.json` のコピーに各項目1～5の整数と具体的な理由を記入させます。同点も有効です。画像を見られない場合は未採点にします。
- 保存した回答を次のコマンドで読みます。仮のファイル名 answer.json は実際の保存先に合わせてください。

~~~sh
python astra_modeler/agent.py opinion proposal answer.json
~~~

原画や候補の画像が変わっていれば回答の読み込みを拒否します。結果の `change` は新案から旧案を引いた値です。4項目の序列を総合点にまとめず、意見が分かれたときは理由に戻ります。画風が近くても表情が違う場合は、眉頭や上まぶたと口元を先に確認します。

原画との色差や部位の濃淡は `impression.json` で確認できます。眉の範囲には前髪も入るため、大きい差が出ても眉だけを直すとは限りません。自動採点サービスへの送信はありません。リリースの比較画面で保存する簡易投票は、制作中の4項目採点とは別形式です。

## 4. 動きと書き出し

~~~sh
python astra_modeler/agent.py atelier proposal/model.blend --expression Blink=1 --expression Look.L=1 --views face quarter profile -o blink
python astra_modeler/agent.py atelier proposal/model.blend --pose wave --expression Joy=0.85 --views turn face hand -o smile
~~~

横目で閉じたまぶたから白目や光が飛び出していないか、口を開けても頬・輪郭・舌がつながるか確認してください。GLB を別のシーンに取り込んで表情とスキンも点検します。ゲーム側での陰影については[モデル集の注意点](portraits-ja.md)を参照してください。
