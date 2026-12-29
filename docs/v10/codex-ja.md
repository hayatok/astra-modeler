# Codex でキャラクターを仕上げる

Astra Modeler 0.10.0 の作例を使って、エージェントと一緒に目元と毛束を直す手順です。自分の設定画から作る場合は、一つ目の依頼文から始められます。

## 手元の準備

1. [一括版](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Complete-ja.zip) を展開します。中の **astra-modeler-codex-0.10.0.zip** をプロジェクトの `.agents/skills/` に展開します。`.agents/skills/astra-modeler/SKILL.md` と同じフォルダーに `scripts` があれば正しい配置です。
2. Python 3 と Blender 4.3 以降を用意します。Blender にパスが通っていない場合は、環境変数 `BLENDER` に実行ファイルの場所を指定します。
3. プロジェクトで Codex を開きます。SVG & 3D Design が使える環境なら両方のスキルを指定します。Astra の生成処理は Codex 用 ZIP にも含まれます。Blender でパネルから直接編集するときは、別途 **astra_modeler-0.10.0.zip** を [Blender にインストール](blender-ja.md) します。

Astra は設計図、生成条件、立体、比較画像をファイルに書き出します。どの画像や部品を見るかを決め、SVG & 3D Design の手順に沿って比較と修正を行うのは Codex です。Astra が外部に画像を送ることはありません。

## 新しい設定画から作る

設定画をプロジェクトに置き、ファイル名を合わせて次のように依頼します。

> Astra Modeler と SVG & 3D Design を使って、sheet.png のキャラクターをアニメ調のリグ付き3Dモデルにして。
>
> まず設定画で確かめられる特徴と、横や背面を想像する必要がある部分を分けて。立ち姿の頭身、肩の傾き、胸郭から骨盤までの奥行き、肘・膝と手足の位置を決めて。
>
> 髪は分け目とつむじ、まとめる位置、頬に沿う束、目をどこまで見せるかを決めてから、主束、補助束、毛先の順に設計して。前後左右の厚みと頭頂のつながりを見て、設計図と判断理由を保存して。
>
> Blender で一度立体にし、設定画と近い角度の全身と顔を比較して。正面で似ていても横や後ろで崩れるところを探して。気になる点を一つ直し、良かった部分が保てたか同じ画角で比べて。数値に加え、目元の表情、肩から指先までの流れ、脚を曲げたときの自然さを見て。
>
> 笑顔、閉じた目、手を振る姿勢、膝を曲げた姿勢を見て、GLB を開き直して確認して。レシピ、毛束の設計図、.blend、GLB、修正前後の画像と、まだ違って見える部分を渡して。

追加の資料が必要なときは、`handoff.json` の `reference_requests` に、確かめたい箇所と別角度の依頼例が入ります。たとえば、髪の結び目は真上と斜め後ろ、袖口の厚みは腕を上げた側面で確認します。追加の絵で元の配色や左右が入れ替わったときは、最初の設定画を基準にします。

## 同じ条件で前髪だけを直す

一括版の **Astra-0.10.0-Review-ja.html** で **ユラ → 前髪の別案** を開きます。「元の案の条件を保存」と「上げた案の条件を保存」で2つの JSON をプロジェクトに置きます。

> Yura-fringe-before.json と Yura-fringe-after.json を比較して。まず設計図を開いて、根元を動かしたか、毛先に何が連動したか確認して。それぞれから立体を作り、正面と左右35°、左右の横顔で比べて。反対側から見た前髪の厚みも残っているか見て。元の案は残しておいて。

![中央の束と連動する毛先を上げる前後](fringe.jpg)

この2案の違いは `locks.Center` です。従属する毛先 `TipCenter` は自動で追従します。全身比較のユラは、この後に身体の輪郭を調整しています。

### コマンドで試す場合

プロジェクト直下で実行する Bash の例です。最初に `AGENT` を一度設定し、出力には毎回空いている名前を使います。設計図と毛束の予測は全身のレンダーより早く確認できます。

~~~bash
AGENT=.agents/skills/astra-modeler/scripts/astra_modeler/agent.py
python "$AGENT" atelier --recipe Yura-fringe-before.json --plan-hair -o hair-plan
python "$AGENT" atelier --recipe Yura-fringe-before.json --height 1300 --samples 8 --views face reverse quarter opposite profile --require-pass -o hair-a
python "$AGENT" atelier --recipe Yura-fringe-after.json --height 1300 --samples 8 --views face reverse quarter opposite profile --against hair-a --require-pass -o hair-b
~~~

`hair-plan/index.html` で主束を見ます。新たに提案を出すときは `handoff.json` の `eye_clearance` を確認し、案が出たら `fringe-option.json` を試せます。`hair-b/index.html` では元の案と見比べられます。片目を隠すデザインなら、目にかかる量も演出の一部です。

## 顔の形と印象を分けて直す

![レイの配色と光、髪と表情の比較](looks.jpg)

同じ比較画面の **レイ → 顔の仕上げ** で「配色と光」を開き、「重ねる」で境界を左右に動かします。ここは2案とも顔の形が同じです。次に「目元と髪」を開き、眉や前髪まで調整した案と比べます。

「仕上げの条件を保存」「ガイド」「影の SVG」から、右の案の生成条件、照合用のカメラと視線、編集用の SVG が手に入ります。SVG はレシピに反映済みです。照合時に見ていた元絵が必要な場合は [Rei.png](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.10.0/examples/atelier/Rei.png) もプロジェクトに保存します。

> Rei-look.json から全身を作り、Rei-look-guide.json のカメラで Rei.png と目元を比較して。鼻の影だけを柔らかくした別案を作りたい。Rei-shadows.svg の bridge だけを編集して新しい SVG として保存し、同じ条件で立体に反映して。顔の輪郭、目、髪、身体が変わっていないか、正面寄りと横顔で確認して。

~~~bash
python "$AGENT" atelier --recipe Rei-look.json --guide Rei-look-guide.json --drawing Rei.png --height 800 --samples 8 --views front portrait quarter profile --glb --motion --require-pass -o rei-a
python "$AGENT" atelier --recipe Rei-look.json --guide Rei-look-guide.json --drawing Rei.png --paint-svg soft.svg --height 800 --samples 8 --views front portrait quarter profile --glb --motion --against rei-a --require-pass -o rei-b
~~~

2行目の [soft.svg](../../examples/atelier/rei/soft.svg) は変更後のパスを含む SVG 全体です。`--paint-svg` はレシピの着色パスを置き換えます。ほかの影を保つため、元の SVG をコピーして対象のパスだけを編集します。

![同じ顔に鼻の影を2種類載せて比較](shadow.jpg)

この例では鼻の影の幅を狭くし、色を暖かくして不透明度を0.28から0.15へ変えました。拡大図の元画像は592×548画素で、色が変わった513画素は鼻付近の26×36画素の範囲に収まりました。立体の裏側と輪郭が変わっていないかも確認します。GLB では埋め込み画像だけが変わり、位置・法線・UV・頂点色・骨と重み・表情の変位・モーションは一致しました。

## 引き継ぐファイル

| やりたいこと | 開くファイル |
| --- | --- |
| 造形を Blender で編集 | `model.blend`。手作業の編集は別名で保存 |
| 髪の経路を見直す | `hair.html`、`hair.svg`、正面と側面の曲線を持つ `strands.svg` |
| 部位の位置や色を指定 | `index.html`、`surfaces.json`、`paint-map.svg` |
| 同じ設定から別案を作る | `recipe.json`。照合には設定画と `guide.json` も保存 |
| 動きを確認 | `model.html` と `model.glb`。ゲーム側の表示も確認 |
| 次に直すところを伝える | `handoff.json`、`audit.json`、前後の画像と採用理由 |

[Blender の画面での手順](blender-ja.md)　[設定項目と検査の範囲](../../astra_modeler/ATELIER-ja.md)　[実測した結果](results-ja.md)
