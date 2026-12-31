# Astra Modeler 0.17.0 を使い始める

[制作工程ガイド](astra_modeler/WORKFLOW-ja.md) ・ [ミオとナオの比較を再現する](examples/v17/README-ja.md)

## エージェントに渡す

生成済みのシーンがある場合は、3D ビューの N パネルから「Astra → Astra アトリエ → エージェントとの制作工程」を開きます。「新規に始める」で目標と守る特徴を入力し、最初は気になる部位だけを選んでください。役立ちそうな技法を選ぶと、手順と撮影方法が表示されます。

「現在のシーンで確認撮影」を押し、工程フォルダーの `index.html` で各画像を見比べます。別名保存した .blend と制作ノートを Codex が読める場所に置き、「Codex への引き継ぎ文をコピー」を使います。作業が返ってきたら「進捗を読む」で更新します。

## Blender で再生成する

1. [Blender 拡張](dist/astra_modeler-0.17.0.zip) を保存します。Blender 4.3 以降の「プリファレンス → エクステンションを入手 → ディスクからインストール」で、この ZIP を選択します。一括版を使うときは、先に外側の ZIP を展開します。
2. [作例のフォルダー](examples/v16) を用意します。一括版では `Astra-0.17.0-Example.zip` の中の `atelier` フォルダーです。
3. 3D ビューで N キーを押し、Astra アトリエの「読み込み・保存」で `singer.json` を読み込みます。「衣装・表情パック」から `concert.json` を明示的に登録します。登録元に信頼できる資料を使ってください。
4. 「別シーンに生成」を選び、「表情」で `Vowel.A` を動かします。次の母音に進む前に前の母音をゼロへ戻してください。腕を曲げて袖口の縁と宝石を確認します。
5. 「ポーズと接続を検査」でエラーと要確認を分けて読み、顔と全身を原画と見比べます。保存した Blender シーンは後から単体でも動かせます。再生成に備え、レシピと登録した JSON を一緒に保管してください。

## 作例の仕上げを適用する

「毛束と衣装の仕上げ」を展開し、調整方法の「JSON 読み込み」を選びます。作例の `finish.json` を指定して「変更量を確認」を押し、対象を確認して「調整を適用」を押します。「腕の4姿勢を同じ画角で撮影」で確認し、別名で保存します。調整が含まれるレシピから再生成した場合は、適用済みです。

毛束を直接選ぶと、耳や頬の周りの厚みを調整できます。衣装は上着や袖を先に選び、最後に下地を選びます。操作ごとの指定は[制作手順](astra_modeler/ATELIER-ja.md)にまとめました。

## 自分のキャラクターに使う

「衣装・表情パック」で「5母音を追加」を押します。「口形を編集」で表情の値を読み込んで調整し、「下書きの表情に反映」してから「別シーンに生成」を使います。既存の表情を調整する場合は「このシーンの口形だけ更新」で、手直しした髪や衣装をそのまま使えます。「レシピとパックを保存」を押し、編集後のシーンも別名で保存します。

## Codex から使う

[スキル ZIP](dist/astra-modeler-codex-0.17.0.zip) を展開し、プロジェクトの `.agents/skills/astra-modeler/SKILL.md` と `.agents/skills/astra-modeler/scripts` が並ぶように配置します。Python 3.11 以降と Blender のパスを確認します。作例のフォルダーを作業場所にし、`AGENT` に展開した `scripts/astra_modeler/agent.py` の絶対パスを設定すると以下を実行できます。

~~~sh
python "$AGENT" doctor --recipe singer.json --extension concert.json --guide guide.json -o draft
python "$AGENT" atelier --recipe singer.json --extension concert.json --guide guide.json --edits finish.json --views face turn profile front --glb --require-pass -o draft
~~~

Codex には次のように依頼できます。

> 添付した主原画と側面図を使って、前髪の分け目と目尻を維持しながら、袖口の装飾だけを調整してください。元のシーンは残してください。手を振ったときの留め具、瞬きと視線、書き出した GLB を確認して、修正前後で気になった点を報告してください。

[入力・調整・出力の手引き](astra_modeler/ATELIER-ja.md) ・ [衣装と表情を追加する](astra_modeler/EXTENSIONS-ja.md) ・ [実測結果と限界](docs/v17/results-ja.md)
