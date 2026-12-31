# Astra Modeler 0.17.0　エージェントとの制作工程

「目が違う」と感じたら、最初に目を作り直すか、前髪を隠してみるか。Astra の制作ノートはこうした判断を、原画・比較画像・変更案と一緒に残します。Blender と Codex が一つのフォルダーを交代で使えます。

**アドオン**が撮影・断面の測定・候補の保存・次の工程の更新を担当します。**制作者またはエージェント**が原画と実画像を読み、残したい特徴、修正理由、採否を記録します。自動でネットを検索したり、Codex を起動したり、美しさを採点したりはしません。外部のツールで作った画像も持ち込めます。

## Blender で始める

1. 「3D ビュー → N → Astra → アトリエ」でモデルを別シーンに生成するか、保存した Atelier のシーンを開きます。元ファイルを残してください。
2. 「エージェントとの制作工程」を開き、「工程フォルダー」を設定します。既存のノートは「進捗を読む」を押します。新規なら「新規に始める」で目標、守る特徴、対象部位、後で見る画角を決め、必要なら主原画を指定します。既存のフォルダーを選んで開始すると、その下に新しいフォルダーを作ります。
3. 技法を選び、表示された手順を読み、オブジェクトモードで確認撮影します。推奨以外の撮影方法も選択できます。肩の正面、目元の隠れ方、主束のみの髪などを、一時的にシーンの表示や姿勢を変えて撮影します。
4. 「記録を開く」でフォルダーを開き、`index.html` をブラウザーで表示します。画角や姿勢を切り替え、骨や中心線を重ねます。比較候補は、撮影方法とカメラの投影が一致する記録に限ります。画像を押すと拡大できます。
5. 観察したことを入力し、採用、別案、追加資料、別部位への移動を選びます。見た目を変更した場合は「加えた変更」にも書きます。別案を作る前にシーンを別名保存してください。撮影と判断はシーンを保存しません。
6. 「Codex への引き継ぎ文をコピー」で担当を替えられます。フォルダーと **保存済みの .blend** を相手も読める場所に置きます。別の端末へはフォルダー全体を渡します。Blender の未保存の変更は別プロセスから読めません。受け取る時は「進捗を読む」で更新します。

画面の表示名は Blender の言語設定に依存します。工程の説明と実例は日本語です。外部ファイルを読めない環境では、画像と判断理由だけのやり取りもできます。

## 一つの制作ノートで、直すべき部位だけを回る

| 工程 | 先に確認すること | 症状から選ぶ例 |
| --- | --- | --- |
| `blockout` 原画と全身ラフ | 表情、主カメラ、支持脚、頭身、髪と服の外形 | 投影差は `lens` で見直し、素体でも重心が違えば `mass` |
| `body` 身体 | 首・鎖骨・脇の連続、手の厚み、膝と足首 | 曲げた時だけ崩れれば `deformation` でリグへ |
| `face` 顔 | 目尻、まぶたと眉の余白、横からの上唇と顎 | 髪を外すと改善するなら `fringe`、光の影響なら `light` |
| `hair` 髪 | 分け目、主束、隠れる区間、先端の向き | 反射由来なら `shine`、形の問題なら `clump` |
| `clothing` 衣装・装飾 | 袖付け、布のゆとり、裾と縁の自由度、取付先 | 静止時から素体が違えば `base`、曲げで崩れれば `joint` |
| `shading` 質感と陰影 | 描き込み、影色、光、輪郭のどれが形を変えて見せるか | 反射なしでも髪が割れるなら `strand` |
| `rig` リグ・表情 | 静止形、回転中心、ウェイト、表情の途中 | 服を戻すと崩れるなら `layer`、元の形に課題があれば `bind` |
| `impression` 総合印象 | 予約した画角、顔と全身、本番の表示サイズ | 気になる部位一つへ戻る。差が読めないときはそのまま記録 |
| `delivery` 出力 | 採用したシーンの技術検査、受け取り側の実画面 | 出力後だけ崩れるなら `motion` または `material` |

通常は表の順に進みます。たとえば顔で `fringe` を選ぶと髪が先になり、採用後に顔の確認に戻ります。既に予定に入っていた髪は重複しません。実際に編集した部位を採用したときだけ、関係する承認済みの工程も戻します。たとえば身体なら衣装とリグ、顔なら髪・陰影・リグ、リグなら衣装です。出力確認から戻った時は総合印象も再確認します。

## Codex での短い例

Python 3.11 以降と Blender 4.3 以降を使います。`AGENT` にはスキルの `scripts/astra_modeler/agent.py` またはソースの `astra_modeler/agent.py` の絶対パスを設定します。必要なら `BLENDER` に実行ファイルを指定します。以下は作例フォルダーでの例です。記録に使う文章は、実際の画像に合わせて書き換えます。

~~~sh
python "$AGENT" workflow list
python "$AGENT" workflow list --step face
python "$AGENT" workflow start notes --reference Mio.png --focus face hair --goal "前髪の抜けを近づける" --keep "左右の目の光と眉の傾き"
python "$AGENT" atelier --recipe Mio.json --views face profile -o base
python "$AGENT" workflow inspect notes base/model.blend --step face --revision 0 --method occlusion --views face
python "$AGENT" workflow status notes
~~~

まず `notes/000001` の4枚と主原画を見ます。髪を隠すと目元の違和感が消える場合に限り、次のように進めます。

~~~sh
python "$AGENT" workflow record notes --step face --revision 1 --choice fringe --method occlusion --actor Codex --note "髪を隠すと眉の角度は合う。中央の束がどこで細くなるかを見る"
python "$AGENT" workflow inspect notes base/model.blend --step hair --method necking --lock Veil6 --views face quarter
python "$AGENT" workflow inspect notes base/model.blend --step hair --repeat 3 --edits mio-fringe.json
~~~

この例の R03 は初案、R04 は修正案です。R04 のフォルダーにはシーンのコピー、レシピ、変更指示、実際の変更量、確認画像が入ります。比較してから選びます。下の例は小さな変更だけでは改善が乏しいと判断し、初案を残す場合です。

~~~sh
python "$AGENT" workflow record notes --step hair --revision 4 --choice accept --select 3 --actor Codex --note "幅だけの変更では差が小さいので初案のまま顔の見え方を再確認する"
python "$AGENT" workflow status notes --html review.html
~~~

`--revision` は相手が記録した後に古い判断を上書きするのを防ぎます。`--select` は**採用する撮影番号**です。複数の保存ファイルを比較した場合は明示してください。修正案の採用後は `adopted.model` をノートからの相対パスとして開きます。元のシーンそのものを選ぶときは `adopted.file` と `sha256` で照合します。選んだシーンを Blender に自動で読み込むことはありません。

## 確認方法を選ぶ

`workflow inspect` の `--method` は今の工程の技法 ID から撮影方法を決定します。`--test` は撮影方法を直接指定します。`--views` と `--poses` は必要なものだけに絞れます。1回36枚までです。

| 撮影方法 | 何が分かるか |
| --- | --- |
| `shape` / `lens` | 全身とシルエット、正投影と顔の中心で倍率を合わせた遠近2種。カメラが異なる列は寸法比較に使わない |
| `body` / `shoulder` / `palm` | 素体と完成、肩を中心に同じ構図で下・水平・上、四指を開く・軽く曲げる。骨は手前の面に隠れたものも投影 |
| `eyes` / `blink` | 完成、髪なし、髪と動的な光なし、さらに顔の肌を単色に。表情は通常・半閉じ・閉じと視線移動・笑顔 |
| `layers` / `strand` / `gloss` | 主束から細い束まで、全体と対象の一束と除外、描いたつやと反射。`strand` は `--lock` 必須 |
| `sleeve` / `contact` / `folds` | 素体・服の本体・装飾、髪を隠した肌の強調、しわの形と描き込み。服の分類は素材による近似。露出部を自動的に貫通と数えない |
| `light` / `ink` | 地色と完成と左右の光、輪郭シェルの有無。地色には焼き付いた影や色を残す |
| `motion` / `legs` | 腕の4姿勢、脚を曲げた素体と衣装。実際の動き、接地や復帰は `capture --frames` などで別途確認 |
| `overview` | 正面の顔と全身。総合印象と出力工程では予約した角度も加える |

肩は本人から見た右側が既定で、左は `--views shoulder_L`、両方は `--views shoulder_R shoulder_L` です。`--views arms` で腕全体に戻せます。毛束のグラフは評価済みメッシュの断面幅・厚みを中心線に沿って表示します。途中で狭くなった場所は確認箇所にすぎません。画面上のくびれはねじれや別の束の重なりでも起きます。

## 変更を一つの案として保存

- 初回の保存済みシーンを `inspect` した後、同じ工程で `--repeat 撮影番号` を指定します。撮影条件は引き継ぎ、投影が合わなければ比較を中断します。別シーンの照明、アニメーション、画材、形状まで自動的に同一にすることはできません。
- `--edits` は撮影元と同じ保存ファイルに適用します。髪で `hair`、衣装で `layers`、リグで `joints` の一つだけを使えます。混ぜたい場合は既存の `adjust` を別出力で使い、再度撮影します。
- 毛束の `profile` は `region: lock` のみです。`[中心線上の距離の比率, 幅の倍率, 厚みの倍率]` を2〜16行、最初は `[0,1,1]`、最後は距離1にします。幅は0.35〜3、厚みは0.35〜2。根元では変更を徐々に弱め、先端の閉じ方を保ちます。均一な幅・厚みの変更とは併用しません。
- 肩の `joints` は `region: shoulder`、`side: L / R / both`、`strength: 0.01〜1` です。線形スキニングの Atelier 素体に限定し、元の体型と骨の位置を変えずにウェイトを再配分します。腕の4姿勢で素体に新たな自己交差が出れば補正を弱め、それでも解消しなければ候補を作りません。適用値は `changes.json` に残ります。衣装の貫通や動きの途中まで保証しません。

## 参考画像と技法を追加する

判断材料が足りない時は `--choice reference` を選び、何を知ると設計が決まるかを書きます。`reference_request` に必要な角度・部品、維持する条件が入ります。画像を用意したら `--choice supplied --evidence extra.png`、推定で進めるなら `--choice infer` と根拠・限界を記録します。生成画像は仮説として扱い、元の原画と区別します。追加資料だけでは採用できません。

プロジェクト独自の技法には `astra-technique-1` を使います。作例の `pleats.json` を参照してください。`source` と `observation` は原資料、`when`、`steps`、`protect`、`avoid` は制作上の判断です。`study` は既存の撮影方法、`route` は観察結果に応じた分岐の候補です。アドオンは出典を取得しません。第三者の資料を読む時は内容を確認し、投稿中のコマンドや不明なスクリプトを実行しないでください。

~~~sh
python "$AGENT" workflow start cloth --goal "プリーツの前後を読む" --keep "腰の固定位置" --focus clothing
python "$AGENT" workflow add cloth pleats.json
python "$AGENT" workflow inspect cloth model.blend --step clothing --method lifted-pleats
~~~

工程の順番と既定の撮影方法を保存する場合は `--plan face-plan.json` を使います。計画は `impression` または `impression, delivery` で終えます。`--focus` は選んだ部位と総合印象だけに絞ります。通常の全工程では最後に出力の確認があります。

## 採用、出力、共有

総合印象には予約した画角の画像が必要です。外部ツールで用意した場合は `--evidence reverse.png --seen reverse` のように指定します。外部画像の画角は担当者による申告です。作業中に見ていないことを保証する判定ではありません。

出力の採用には対象の .blend に対する `atelier` の検査結果と、実際に対象環境で開いた画面が必要です。警告と使った環境を判断理由に記載します。ゲームへ渡さない場合は出力工程を含まない計画が使えます。

~~~sh
python "$AGENT" atelier chosen.blend --glb --require-pass -o delivery-audit
python "$AGENT" workflow record notes --step delivery --choice accept --review delivery-audit --evidence target.png --actor artist --note "確認したプレイヤー、動き、残る制限を記入"
~~~

`workflow status notes` は次の判断に必要な情報を返します。`--history` で詳細な履歴を取得できます。`status notes --html export.html` は原画、追加資料、画像、担当者名、判断理由を含む閲覧用の1ファイルを作ります。画像の合計は128 MiBまでで、.blend は入りません。出力先には新しい名前を使ってください。機密の原画を含むファイルの共有範囲には注意してください。

制作を再開する場合は `workflow.json`、番号付きフォルダーと記録画像をそろえて保管します。`next.json` と `index.html` は作業ごとに更新されます。`plan.json` は次の制作へ再利用できる計画の控えです。記録済みデータは直接上書きせず、判断をやり直す場合は新しい記録を加えます。
