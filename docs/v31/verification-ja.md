# Astra Modeler 0.3.1　比較と再現の手引き

作例「星の配達人」は、ImageGen で作った成人キャラクター Lyra の設定画を使っています。[比較レポート](../../dist/Astra-0.3.1-Report-ja.html) には実演と、画角を変えずに 6 条件を比べる機能が入っています。ブラウザでローカルの HTML ファイルを開いてください。外部通信は不要です。

## 投稿の手法と実装

[ち～ぽんさんの投稿](https://x.com/gamemangaanime/status/2135703201211146331) の動画を取得し、全長 55.5 秒を時間順に確認しました。1080 × 1440 px、60 fps、3330 フレームです。動画の同一性を確認する数値は [source.json](../../results/v31/evidence/source.json) にあります。投稿の映像と音声はキットに収録していません。

| 時間 | 映像と字幕で確認した工程 | Astra での対応 |
|---|---|---|
| 0〜8 秒 | Three.js を使う方針、服を着た複数方向の図、装飾の有無と体格の確認 | 5 種類の追加図をエージェントへ依頼。依頼の ID で回答を照合 |
| 8〜17 秒 | 高さごとに正面の幅と側面の奥行きを対応させ、体、衣装、装飾を積み上げる | 図の高さを揃え、断面の列を作成。任意の新規 loft または既存形状の修正案。背面も検査 |
| 17〜24 秒 | 顔の RGB 法線、方向を示す矢印、顔の凹凸を表示 | 画面座標の向きを確認し、基準面への拘束を加えた数値積分。原画の横顔で大まかな奥行きを補正 |
| 24〜30 秒 | 段階的な陰影、髪の光沢、輪郭 | Blender ノードと輪郭用の外殻。原形を保持した別シーン |
| 30〜38 秒 | 119 本と記されたボーン、髪、衣装、表情 | Lyra 用に 146 本、表情用のシェイプキーと 6 コントロール |
| 38〜55.5 秒 | 走る、跳ぶ、回るなどの動作 | 独自の 4 秒の挨拶で、動きの途中の交差とループの継ぎ目を検査 |

投稿文は顔の法線と全身の法線三面図の両方に言及しています。映像で細部の凹凸を作る過程がはっきり示されているのは顔です。積分法、棄却のしきい値、原画への補正や検査は Astra 側で決めました。投稿者の非公開コード、制作時間、サービスの消費量を再現したという主張はしていません。

## どこに効果があったか

同じ 0.3.0 初稿を固定し、原画の疎な輪郭指定と、生成した顔・スカートの補助図を切り替えました。原画合わせで使った行を局所誤差の集計から除外しています。すべての条件で実メッシュから読み取っています。正面と側面の全身 IoU は投影したシルエットと原画の共通部分を、和集合で割った値の平均です。

| 条件名 | 使った情報 | 全身 IoU | 横顔 RMS | スカート RMS |
|---|---|---:|---:|---:|
| start | 初稿 | 81.750% | 3.762 px | 8.396 px |
| maps | 補助図のみ | 82.774% | 3.949 px | 5.413 px |
| edges | 原画の輪郭のみ | 83.319% | 2.731 px | 0.927 px |
| both | 原画の輪郭と補助図 | 83.404% | 2.550 px | 0.758 px |

- 原画への拘束が大きく効きました。原画の輪郭を使う条件で、補助図を加えた分は全身 IoU で +0.085 ポイント、横顔の誤差で −6.6%、スカートの誤差で −18.2% です。初稿と比較した全体の差と、補助図が増やした分は区別してください。
- 原画の輪郭を使わない場合、生成図に対する顔の平均法線角度は 18.52° から 16.91° へ減りました。原画の横顔は逆に 0.19 px ほど悪化しました。生成法線を唯一の正解にするのは危険です。
- 全身像を使うと袖などがつながります。カラー図は 234 行中 207 行、法線図は 202 行中 183 行が有効でしたが、エッジの急な変化を検出して両方とも止めました。単独図でポーチとレースを避けると 310 行すべてを採用できました。最終形のひだは 14 本を指定し、12 本を測定、2 本を反転で補完しました。
- 別実験の tailored と final は、すでに原画へ調整した形に追加した結果です。顔が回転しているため横顔アンカーは使わず、スカートには原画、ひだ、裏地の調整も使いました。全身 IoU は 91.397% → 91.464%、正面は 92.462% → 92.430%、目・口周辺の境界 F1 は 86.223% → 86.184% です。
- 本試験は同じ絵を見ながら合わせた 1 例です。切り出し、縮尺、対応行、ひだの本数などは人が指定でき、今回は Codex が設定しています。計測に使わなかった行にも隣り合う行の情報が含まれます。別キャラクターに対する効果、独立した制作者間の差、アドオン全体の有無、審美的な優劣を推定する設計ではありません。

### 別角度の試験

補助図の生成品質と積分の働きを分けるため、形状が既知の顔を 3 つ作りました。理想的な正面法線を量子化して入力し、修正前、修正案、正解のメッシュに共通して当たるレイで奥行きの RMS を集計しました。各形状の 35°、65°、85° の 9 条件すべてで誤差が減り、改善率の中央値は 35.54%、範囲は 11.77〜49.44% でした。基準顔と正解の顔は同じ形状生成方式です。外周や見えない側の形については別の検査が必要です。各方向の値と輪郭の取り違え数は [known/summary.json](../../results/v31/evidence/known/summary.json) にあります。

### 動きの確認

仕上げ用のシーンにはポーズ用の 146 本の骨と 323 個のキャラクターメッシュがあります。全 550,769 頂点でウェイトの合計が 1、最大 4 本の影響、レスト状態の最大座標差が 0.00000334 単位以内でした。アクションの 94 本のボーンが動きます。

調整途中の第 43 フレームでは髪と袖など 11 組が交差しました。髪やポーズの調整と裏地の内側の処理を加え、96 フレームとループ確認用の 97 フレーム目を調べました。対象とした各 13,789 組で三角形の交差検出は 0 組です。試作は 21 時点を調べたもので、試作と最終形で部品の構成と検査の組数にわずかな違いがあります。全組み合わせ、自己交差、演出用の線、フレーム間の連続衝突までは保証していません。

## 手元での検証

キットのルートから実行します。すべての Blender テストはテスト専用の新しいプロセスで動かしてください。編集中のシーンや設定をリセットするテストがあります。通常利用はアドオン ZIP のみで始められます。基本の操作は [SURFACE-ja.md](../../astra_modeler/SURFACE-ja.md) にあります。

### 保存済みの数値と画像を調べる

標準の Python 3.11 以降で、全 6 条件のモデル・レンダー・カメラ設定のハッシュを検証し、行別データから局所誤差を再計算できます。1 行目は展開状態の照合専用で、末尾に --blender blender を付けると作例を開き直します。2〜3 行目は必要に応じて実行すると、数値と HTML を再作成します。

~~~sh
python docs/v31/check_kit.py
python docs/v31/study.py
python docs/v31/report.py
~~~

[summary.json](../../results/v31/summary.json) に集計が、[verification.json](../../results/v31/verification.json) に配布版のテスト記録があります。[replay.json](../../results/v31/evidence/replay.json) は再現確認した案と測定値の照合用です。results/v31/evidence/conditions/ の各フォルダには比較した model.blend と、同条件で撮った fixed が入っています。汎用 CLI の --require-pass は検査付きの案に使ってください。

### 生成図の受け取りを再現する

下記は同梱の画像を使います。API キーや外部への送信は不要です。4 回の依頼、保留での登録、構造参考としての受け入れを再生します。途中の turnaround-accepted には全身図と顔の図があり、まだ単体のスカートがありません。

~~~sh
python tests/v31/incoming.py replay
python astra_modeler/agent.py surface --project replay/turnaround-accepted/project.json --guide examples/v31/scan-normal_sheet.json -o blocked
python astra_modeler/agent.py surface --project replay/library/project.json --guide examples/v31/anchored.json -o from_maps
~~~

blocked/requests.json にスカート単体の依頼、from_maps に形状案が作られます。自分で別の絵を生成する場合は新しい参照として受け取り、再度位置合わせします。

### 既存のモデルを使う比較

~~~sh
python astra_modeler/agent.py surface results/v31/evidence/conditions/start/model.blend --project examples/v31/project.json --guide examples/v31/anchored.json -o edit
python astra_modeler/agent.py variants results/v31/evidence/conditions/start/model.blend --project edit/project.json --recipe edit/variants.json -o trial
python astra_modeler/agent.py choose results/v31/evidence/conditions/start/model.blend --source trial --id surface --require-pass --save Combined.blend -o accepted
~~~

既存の顔・衣装を変更する場合の例です。maps は surface.json、both は anchored.json、final は tailored の model.blend に courier.json を指定します。edges はテスト専用の対照条件です。下のコマンドで原画だけの補正案が得られます。後から各条件のメッシュを測るときは profiles.py を使います。

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/anchors_only.py -- control
python astra_modeler/agent.py build --recipe control/recipe.json --project control/project.json --require-pass --save Edges.blend -o checked
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/profiles.py -- measured.json start=results/v31/evidence/conditions/start/model.blend maps=results/v31/evidence/conditions/maps/model.blend edges=results/v31/evidence/conditions/edges/model.blend both=results/v31/evidence/conditions/both/model.blend
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/known.py -- synthetic
~~~

正面 400 × 1024 px、側面 400 × 1024 px、顔 792 × 1024 px を、同じ Blender 5.2.6 LTS の Cycles、12 サンプル、シード 124 で作成しました。再レンダーには tests/v3/cameras.py を使います。過去実験と同じ比較プログラム tests/v3/compare.py には Linux、Python 3.11 以降、NumPy、SciPy、Pillow が必要です。レンダー環境の違いで端の数値は変わることがあります。

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v3/cameras.py -- Combined.blend comparison/both/fixed
python tests/v3/compare.py results/v31/evidence/conditions/start/fixed comparison/both/fixed rescore.json
~~~

### 動画を確認する

[Lyra-Film.blend](../../results/v31/models/Lyra-Film.blend) のステージを開きます。Space で再生、F12 で最終レンダーを確認してください。オリジナルの編集用シーンも同梱しています。保存済みの状態は 43 フレーム目、静止画設定は 900 × 1350 px です。

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/check_stage.py -- results/v31/models/Lyra-Film.blend check-rig
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/motion.py -- results/v31/models/Lyra-Film.blend motion.json 1
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/film.py -- render results/v31/models/Lyra-Film.blend frames
ffmpeg -framerate 24 -start_number 1 -i frames/lyra-%04d.png -frames:v 96 -c:v libx264 -crf 15 -preset slow -vf "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p" -color_primaries bt709 -color_trc iec61966-2-1 -colorspace bt709 -movflags +faststart -an -n Lyra.mp4
~~~

動画は 720 × 1080 px、12 サンプルです。背景とカメラの軌道はアドオンで作成したステージに tests/v31/film.py の setup で追加しました。再レンダー時には別の空フォルダを指定してください。すでにある PNG を上書きしない設定です。FFmpeg と ffprobe があれば次の操作で全フレームをデコードし、PNG との画質の差も確認できます。

~~~sh
python tests/v31/check_media.py Lyra.mp4 playback.json --frames frames
~~~

動画と元の PNG の比較はエンコードの確認に使います。造形の評価に使った原画との比較は、前節の固定カメラによる別の検査です。

### 機能テスト

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v31/suite.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v3/suite.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/v2/suite.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/integration.py
python tests/v31/cli.py dist/astra_modeler-0.3.1.zip dist/astra-modeler-codex-0.3.1.zip
~~~

バージョンごとの試験には Blender 4.3.2 の実行ファイル、4.5.18 LTS と 5.2.6 LTS の bpy を使いました。パネルの操作とアップグレードは Blender 4.3.2 の隔離した環境で検査しています。旧版からの移行試験は過去の配布 ZIP を使います。
