# 原画から六つの作例を再現する ｜ Astra Modeler 0.12.0

Recipes.zip を展開すると、ナオのセル画（Cel）、水彩（Wash）、ゲーム調（Jewel）、レイの白黒漫画（Ink）、ソラ（Sora）、ミオ（Mio）のフォルダーがあります。原画は今回 ImageGen で新規に用意した成人キャラクターの設定画です。左半分を制作に使い、右半分の斜め顔を見比べるために残しました。

## 完成したレシピから作る

Blender の N パネルで「Astra → Astra アトリエ → 読み込み・保存」を開き、各フォルダーの **recipe.json** を読み込みます。スタイルと毛束を確認してから、別のシーンに生成してください。編集済みのシーンを開くなら Portraits.zip にある model.blend を使います。

Codex で使う場合は、この ZIP をリポジトリ直下に展開したときの例を示します。Skill 版ではスクリプトの場所を展開先の scripts/astra_modeler/agent.py に変更します。環境変数 BLENDER には Blender の実行ファイルを指定できます。出力先は毎回別の名前にします。

~~~sh
python astra_modeler/agent.py atelier --recipe Jewel/recipe.json --guide Jewel/guide.json --drawing Jewel/Jewel.png --views face quarter reverse profile --require-pass --glb --motion -o jewel
python astra_modeler/agent.py atelier jewel/model.blend --expression Blink=1 --expression Look.L=1 --views face profile -o blink
~~~

完成版の guide.json には正面のカメラと計測点が入っています。顔の寸法も決まっているので再度のフィットは不要です。生成先の index.html と impression.html を開きます。顔のほか、全身と髪の裏側も確認できます。

## 顔の寸法を保って画風だけ変える

~~~sh
python astra_modeler/agent.py atelier --recipe Cel/recipe.json --guide Cel/guide.json --drawing Cel/Cel.png --style standard --views face quarter -o standard
python astra_modeler/agent.py atelier --recipe Cel/recipe.json --guide Cel/guide.json --drawing Cel/Cel.png --style auto --views face quarter --against standard -o styled
~~~

styled/impression.html では、候補の順序を伏せた状態で人物の印象、表情と視線、画風、仕上がりの魅力を比較できます。最初は縮小して視線がどこに集まるかを見ます。次に顔を拡大し、斜めでも同じ印象が続くか確認してください。回答を保存した場合は、次のコマンドの answer.json に保存先を指定します。

~~~sh
python astra_modeler/agent.py opinion styled answer.json
~~~

## 初めから合わせる

名前と同じ JSON は配色や髪型を指定した初期条件、末尾が -guide.json のファイルは左側の顔に人手で置いた計測点です。次の例ではカメラも再推定するので、正面カメラを固定した比較実験とは値が少し変わります。

~~~sh
python astra_modeler/agent.py atelier --study-face --recipe Wash/Wash.json --guide Wash/Wash-guide.json --drawing Wash/Wash.png --fit --trace-face --style auto -o wash-study
~~~

trace.json で追加された点を、fit.json で計測誤差を、style.json で画風を選んだ根拠を確認できます。瞳の中心2点は検証用に残してあります。任意で preset を cel、wash、ink、jewel に変え、strength を 0～1 で調整できます。

Mio/artist.json は眉、鼻筋、唇などを見直した手動の別案です。自動版の集計には含めていません。同じカメラのまま Mio/recipe.json と入れ替えて比べてください。
