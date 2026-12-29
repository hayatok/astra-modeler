# Astra Modeler 0.10.0　完成レシピ集

比較画像を撮影したときの髪、顔、服、身体、配色をそのまま収録した小さな作例集です。ZIP を展開して使います。Blender に拡張としてインストールするファイルは **astra_modeler-0.10.0.zip** です。

| ファイル | 試せる造形 |
| --- | --- |
| Nagi.json | 高い結び髪、腰の二枚の帯、プリーツの間隔 |
| Rei.json | 耳にかけた片側のボブ、競技用の制服、肩とふくらはぎの起伏 |
| Yura.json | 長い髪のウェーブと編み込み、ボレロと短いパンツ、三日月の金具 |
| Sora.json | 左右の編み込み、パフスリーブ。新旧の比較に使ったモデル |
| Sora-Finish.json | ソラを見直した案。毛束の経路、目尻、頬、手首、裾、靴の形を調整 |
| Mei.json | 自由設計の左右のお団子。髪型のひな型を使わずに毛束を配置 |
| Kohaku.json | 高く結んだツインテール。73束の自由設計と、胸元に立体化した鳥の紋章 |
| Kohaku-Colour.json | 同じ73束の設計に、SVG で髪の色筋や衿、手袋などを描いた案 |

## Blender での使い方

1. Astra アトリエの「読み込み・保存」から JSON を読み込みます。
2. 「別シーンで毛束を設計」を押し、正面、斜め、横、背面で流れを確認します。細部を直す場合は、束をひとつずつ動かし、目元と毛先への影響を見ます。
3. 「別シーンに生成」で全身を作ります。レンダー表示で陰影を確認します。手振りを試し、横顔や後ろ姿も見ます。編集用の .blend は別名で保存します。

## Codex から再生成する例

Astra Modeler スキルを使い、「Kohaku-Colour.json から毛束の設計図を出し、設定を変えずに全身のモデルを生成して。GLB に手振りを入れ、逆側と後頭部も確認して」と指定します。リポジトリのルートに作例を展開してある場合は、次のコマンドも使えます。

~~~bash
python astra_modeler/agent.py atelier --recipe Kohaku-Colour.json --plan-hair -o kohaku-plan
python astra_modeler/agent.py atelier --recipe kohaku-plan/recipe.json --views front turn portrait reverse nape --glb --motion --require-pass -o kohaku
~~~

着色部分はレンダー表示で確認してください。ソリッド表示では腕や前身頃の質感が省かれます。塗りを変更するときは生成先の paint-map.svg にあるパスを編集し、同じレシピと一緒に --paint-svg で渡します。

完成した形を出すとき、設定画への再調整や SVG の再読み込みは不要です。保存済みの生成条件に体型や図案が含まれます。設定画、手作業のメッシュ編集、計測用のカメラ、ポーズは含まれません。0.9 以前には対応していません。
