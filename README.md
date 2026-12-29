# Astra Modeler 0.10.0

Blender でアニメ調のキャラクターを作る拡張と、同じ生成処理を Codex から使うためのスキルです。**Astra アトリエ** では髪を立体化する前に束の流れを決め、リグ付きの全身を作ってから、同じカメラで修正前後を比べられます。

[Blender 用 ZIP](dist/astra_modeler-0.10.0.zip)　[Codex 用 ZIP](dist/astra-modeler-codex-0.10.0.zip)　[完成レシピ8点](dist/Astra-0.10.0-Recipes.zip)　[日本語マニュアル](astra_modeler/ATELIER-ja.md)　[比較ギャラリー](dist/Astra-0.10.0-Review-ja.html)　[検証結果](docs/v10/results-ja.md)

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Complete-ja.zip)　[**v0.10.0 の変更点一覧**](https://github.com/hayatok/astra-modeler/releases/tag/v0.10.0)　[コハクの作例一式](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Kohaku.zip)

**新規制作向けの非互換版です。** 以前の作品には[当時の配布物](https://github.com/hayatok/astra-modeler/releases)を使ってください。

![新旧のモデルを同じ設定画とともに確認する](docs/v10/characters.jpg)

新旧比較は0.9.0 と0.10.0 の初期候補で実施しました。ベルトや着色を直した後の追加例は [検証結果](docs/v10/results-ja.md) に分けてあります。比較ギャラリーを保存して開くと、ナギ、レイ、ユラ、ソラの設定画と両バージョンのレンダーを同じ角度で切り替えられます。[色と輪郭線を外した比較](docs/v10/clay.jpg) では、肩から腕と膝からふくらはぎのつながりを確認できます。5人目のメイは毛束を一から組み立てた例です。「好みで比べる」では、版名を伏せて顔・身体・髪を各4回見比べられます。回答は送信されません。「0.10の条件を保存」で、比較に使った造形を Blender で再生成できます。

[レイの顔の仕上げ](docs/v10/looks.jpg) は、顔の目印が同じでも配色と光でどう印象が変わるかを試した例です。ギャラリーの **レイ → 顔の仕上げ** から、目元や髪を調整した案のレシピと影の SVG も保存できます。

## 髪型を設計してから立体にする

![ユラの髪と衣装。輪郭の一致率とデザイン上の判断](docs/v10/design.jpg)

ユラでは設定画の分け目とつむじを見て、頭頂の編み込みと後ろ髪のうねりを [正面と側面の SVG](examples/atelier/yura-locks.svg) で設計しました。全身の輪郭の平均値は初期案が上でしたが、髪の流れと短い上着、三日月の金具を再現できる右の案を選びました。[前髪だけを変えた比較](docs/v10/fringe.jpg) も確認できます。

### 毛束を少しずつ増やす

[Blender の画面で見る手順　コハクの前髪を1束だけ直す](docs/v10/blender-ja.md)

![コハクの設定画と、13束、44束、73束の立体を比較](docs/v10/kohaku.jpg)

新しい設定画を使い、左右の高い位置で束ねた髪をゼロから設計しました。[コハクの制作過程](dist/Astra-0.10.0-Kohaku-ja.html) を保存してブラウザで開くと、同じ身体・顔・衣装で束を増やす過程と、前髪を動かしたときの目元を確認できます。最終案の生成条件も保存できます。

### 形を決めてから髪と衣装に色を置く

![同じ73束のコハクで、髪の色筋、胸元、手袋、背面を比較](docs/v10/paint.jpg)

[コハクの ZIP](dist/Astra-0.10.0-Kohaku.zip) を展開して `index.html` を開くと、立体化の過程と、着色前後を確認できます。完成したモデルは `model.blend`、ゲーム用は `model.glb`、毛束だけを動かすファイルは `hair.blend` です。`model.html` で全身を回転させ、手振りや視線を試せます。三面図の衣装を元に、Codex が色分けの [SVG](examples/atelier/challenge/flight.svg) を設計しました。画面を回して側面や背面も確認してください。

## Blender で始める

1. 作業中のファイルの控えを保存します。新しいプロジェクトにインストールします。
2. Blender 4.3 以降の「編集 → プリファレンス → エクステンションを入手」で右上のメニューから「ディスクからインストール」を選び、Blender 用 ZIP を展開せずに指定します。
3. 3D ビューポートのオブジェクトモードで N キーを押し、Astra → **Astra アトリエ** を開きます。「読み込み・保存」で出力先を決め、髪の設定から「別シーンで毛束を設計」を選びます。
4. 主束、補助束、毛先の順に流れを確認し、カーブを編集してから「別シーンに生成」を押します。確認ポーズ、まばたき、横顔も確認します。

初回は設定画がなくても作れます。具体例から始めるには [完成レシピ集](dist/Astra-0.10.0-Recipes.zip) を別のフォルダーに展開し、「読み込み・保存」から好きな人物の JSON を読み込んでください。[各作例の特徴](docs/v10/recipes-ja.md) も参照できます。[スタートガイド](docs/v10/start.html) は保存してブラウザで読めます。0.10 はアトリエ専用です。0.9 以前の生成条件やシーンの移行には対応していません。

## Codex で始める

[設定画から始める依頼文と、同じカメラで前髪や目元を直す手順](docs/v10/codex-ja.md)

Codex 用 ZIP の中身をプロジェクトの `.agents/skills/` に展開し、`.agents/skills/astra-modeler/SKILL.md` があることを確認します。Python 3 と Blender を使います。Blender の実行ファイルが PATH 上にないときは環境変数 BLENDER に指定します。

> Astra Modeler と SVG & 3D Design を使って、この設定画からリグ付きの全身を作って。最初に髪型を設計し、主束と補助束を4方向で確認して。顔と体の印象を優先して直し、食い込みがないか手を振る姿勢でも確認して。最後に .blend と GLB を開き直して。

Codex が設計図・確認用画像・`handoff.json` を読み、必要な修正を選びます。Blender から外部サービスを自動起動する仕組みはありません。作業はローカルで完結でき、アトリエに API キーや OpenCV は不要です。

### ソースから試す

下はリポジトリのルートで実行する例です。出力先には新しいフォルダー名を指定します。例の設定画とレシピはリポジトリの [examples/atelier](examples/atelier) にあり、配布用の2つの ZIP には含めていません。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/atelier/nagi.json --guide examples/atelier/nagi-guide.json --fit --plan-hair -o plan
python astra_modeler/agent.py atelier --recipe plan/recipe.json --guide plan/guide.json --drawing examples/atelier/Nagi.png --fit-outline --glb --motion --require-pass -o first
python astra_modeler/agent.py atelier first/model.blend --pose wave --expression Joy=0.86 --views turn portrait hand -o wave
~~~

- 最初に plan/index.html を開きます。分け目、つむじ、結び目を見て、束を増やしたり太さや流れを調整したりします。変更した場合は保存した hair-recipe.json を2行目の入力に使います。
- 前髪で目が隠れる場合は、根元を保った別案を比較できます。**strands.svg** で毛束を描き直す方法と、三日月を立体にして胸・髪・ブーツに留める例は [SVG の使い方](astra_modeler/ATELIER-ja.md#毛束を-svg-の曲線で指定する) にあります。
- 髪の色筋、襟、縫い目などは、全身の生成後にできる paint-map.svg を元に描けます。部品名と範囲は surfaces.json にあります。[着色の手順](astra_modeler/ATELIER-ja.md#毛束や衣服を-svg-で塗る) を参照してください。
- 大きな顔のカットがある場合は、全身とは別に目・眉・あごを測れます。設定画との照合にだけ使う目線と、保存したキャラクターの目線を分けられます。
- first/model.html を保存してブラウザで開くと、GLB を回転し、目線やまばたき、手振りを確認できます。髪を選択するとその束の設計を開けます。
- first/index.html から確認画像を開き、部位の照会や変更を指定できます。条件、修正の手順、ポーズ検査と出力の範囲は [アトリエの手引き](astra_modeler/ATELIER-ja.md) を参照してください。
- 作業の元になるのは編集用 .blend です。GLB は頂点色と、額・関節・服の部分的な描き込みを使います。色と前髪の影は固定です。視点に依存する輪郭線と光、物理シミュレーションは含みません。実際に使うエンジンで骨数と描画負荷を確認してください。

## ゲームエンジンでの見え方

![5人の異なる髪の流れ、肩と脚の形、手の表情](docs/v10/movement.jpg)

上は Blender でポーズを付けた例です。書き出した GLB を使って [Godot での表示](docs/v10/godot.jpg) も検証しました。Godot 4.7.2 で頂点色が反映されない場合や、輪郭を重ねたい場合は [任意の表示用スクリプト](dist/astra_modeler_godot-0.10.0.zip) と [導入手順](integrations/godot/README-ja.md) を使えます。Blender と Codex には不要です。

## 資料と開発

- [変更点](docs/v10/release-ja.md) ・ [検証結果と限界](docs/v10/results-ja.md) ・ [テストの再現方法](docs/v10/testing-ja.md) ・ [開発用コマンド](scripts/atelier_examples.py)
- [0.9.0 時点のソース一式](https://github.com/hayatok/astra-modeler/tree/v0.9.0)
- 過去の検証　[0.9](docs/v9/results-ja.md) ・ [0.8.1](docs/v81/results-ja.md) ・ [0.8](docs/v8/results-ja.md) ・ [0.7](docs/v7/testing-ja.md) ・ [0.6](docs/v6)
- [ファイル照合用 SHA-256](SHA256SUMS.txt) ・ [CI](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) ・ [ソースコードのライセンス](astra_modeler/LICENSE)
