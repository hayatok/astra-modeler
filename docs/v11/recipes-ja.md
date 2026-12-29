# 4人の顔を原画と照合する ｜ Astra Modeler 0.11.0

Recipes.zip を展開してください。Sumire（スミレ）、Shion（シオン）、Hinata（ヒナタ）、Ruri（ルリ）に分かれます。4枚とも今回 ImageGen で用意したオリジナルの成人キャラクターです。左半分が計測用、右半分が見比べるための別角度です。

## まず完成した顔を見る

Blender でアドオンを有効にし、N パネルの Astra → Astra アトリエ → 読み込み・保存から各フォルダーの **recipe.json** を読み込みます。髪の設計を確認してから別シーンで生成します。生成済みの .blend は Portraits.zip に入っています。

Codex と使う場合、以下はリポジトリのルートに展開済みの Ruri フォルダーを置いた例です。Blender の実行ファイルを BLENDER に指定できます。Skill 版は先頭のスクリプトを展開先の scripts/astra_modeler/agent.py に読み替えます。

~~~bash
python astra_modeler/agent.py atelier --recipe Ruri/recipe.json --guide Ruri/guide.json --drawing Ruri/Ruri.png --views face quarter reverse profile --require-pass --glb --motion -o ruri
~~~

出力の index.html を開き、正面を原画に重ねます。比較用 guide.json はカメラと詳細点を保存済みです。**完成版には再度 --fit を掛けません。** 表情を試す際は保存した立体を開きます。

~~~bash
python astra_modeler/agent.py atelier ruri/model.blend --expression Blink=1 --expression Look.R=0.8 --views face profile -o blink
~~~

## 新しく合わせる

各人の名前が付いた JSON は初期条件、-guide.json は共通の28点です。調整に使う26点に加え、瞳孔中心2点を検証に残しました。-details.json は手で加えた造形の指示と補足点です。直接の入力は recipe.json または初期条件です。

~~~bash
python astra_modeler/agent.py atelier --study-face --fit --recipe Ruri/Ruri.json --guide Ruri/Ruri-guide.json --drawing Ruri/Ruri.png --trace-face -o first
python astra_modeler/agent.py atelier --study-face --fit --recipe first/recipe.json --guide first/guide.json --face-parts eyebrows -o brows
~~~

first/face-guide.html で元の PNG を開き、細部の点を選んで修正します。保存した JSON を2行目の --guide に指定すれば、眉だけを再調整できます。Ruri の眉頭の反りは完成版で手動指定しています。シオンのように細く鋭い目は、虹彩の内縁や光を自分で補うと安定します。

通常の CLI は測定点からカメラを推定します。公開比較の厳密な再現には同じ投影に固定する [再現手順](https://github.com/hayatok/astra-modeler/blob/v0.11.0/docs/v11/testing-ja.md) を使います。guide.json、fit.json、trace.json は仕上げ時の記録です。原画や計測値はモデル表面の画像として使いません。
