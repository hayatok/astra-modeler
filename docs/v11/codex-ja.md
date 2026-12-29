# Codex で顔を詰める　｜　Astra Modeler 0.11.0

## 準備

[Codex 版](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra-modeler-codex-0.11.0.zip) をプロジェクトの `.agents/skills/` に展開します。`.agents/skills/astra-modeler/SKILL.md` と `scripts/astra_modeler/agent.py` を含みます。Blender 4.3 以降の実行ファイルを PATH か環境変数 BLENDER に設定します。アドオンを手動で有効化しなくてもバックグラウンドで生成できます。

## 設定画と一緒に渡す依頼文

> Astra Modeler と SVG & 3D Design を使って、このオリジナルキャラクターを立体化して。まず、見た瞬間に本人らしさが出る特徴を3つ挙げて。目尻が上がるか、眉頭の位置、目と眉の距離、口の開き方を言葉にして、瞳の中心を検証用に残して。顔の試作の段階で同じ角度に重ねて、自動で追加した点も確認して。調整の前後を同じ大きさで見せて。
>
> 髪は分け目から主束を設計し、目尻と眉がどこまで隠れるかを確認してから立体化して。立ち姿と横顔、斜めの表情、まばたきと横目の組み合わせを確認して。気になる部位だけを変えて、良くなったところと残った違いを画像で説明して。最後に編集できる .blend とレシピ、GLB を渡して。

## 顔だけで試行する

以下はソースからの例です。出力先は毎回新しい名前にします。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/portraits/Shion.json --guide examples/portraits/Shion-guide.json --drawing examples/portraits/Shion.png --fit --trace-face --study-face -o face-a
~~~

- `face-a/face-guide.html` を開いて元の画像を指定します。上まぶたの線が前髪に飛んでいないか、目の光が白目に移っていないかを見ます。自動点を直したら新しい JSON を保存します。
- `face-a/fit.json` の `portrait.proposal.intervals` で原画との差を見ます。調整用の点と検証用の点の誤差は別に読みます。その関係が表情に響いている場合にだけ動かします。
- 必要な部分だけ再調整します。例の corrected.json は修正後のガイドです。固定したカメラはそのまま引き継ぎます。修正点がなければこの手順を飛ばします。

~~~bash
python astra_modeler/agent.py atelier --recipe face-a/recipe.json --guide corrected.json --fit --study-face --face-parts eyelids irises -o face-b
~~~

## 仕上げる

目の開きは上下まぶたの内側、まつげの重さはまつげ自体の太さ、視線は顔の向きと分けて調整します。困り顔で眉の傾きだけを強くすると驚いたように見える場合は `brow_hook` で眉頭に小さな反りを作ります。上唇は `lip_bow`、色は `lip_tint` の影響を見ます。

~~~bash
python astra_modeler/agent.py atelier --recipe face-b/recipe.json --plan-hair -o design
python astra_modeler/agent.py atelier --recipe design/recipe.json --guide face-b/guide.json --drawing examples/portraits/Shion.png --views front face quarter reverse profile back --glb --motion --require-pass -o final
python astra_modeler/agent.py atelier final/model.blend --expression Blink=1 --expression Look.L=1 --views face reverse -o check-blink
~~~

顔の投影誤差が下がっても、眉の重さやまつげの角度で印象は変わります。原画、正面の実際のレンダー、左右の斜めを並べて評価します。別の角度の参考画像を新しく生成した場合は、原画とは別資料として記録し、測定値に混ぜないでください。

[日本語マニュアル](../../astra_modeler/ATELIER-ja.md) ・ [比較実験](results-ja.md) ・ [作例](recipes-ja.md)
