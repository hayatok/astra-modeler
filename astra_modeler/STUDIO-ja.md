# Astra Studio で形の違いを比べ、採用する案を決める

Studio は、原型と変更案を同じカメラ、照明、ポーズで描きます。制作者は違いを見比べ、検査に通った案のうち、意図に合ったものを原型に反映できます。比較だけなら原型は変わりません。

この手順書では、Blender の日本語表示に合わせて操作名を示します。英語表示を使う方は、末尾の対応表で項目名を確認できます。

## 1　原型と変更する部位を指定する

制作者は、Astra Character が作った原型の全パーツを表示し、原型を別名で保存します。3D ビューポートのオブジェクトモードで **N → Astra** を開くと、次の2つのパネルがあります。

| パネル | 制作者が行う作業 |
|---|---|
| **Astra Studio** | プロジェクトと出力先を指定し、部品ごとの投影図や設定画との重ね合わせを確認します。 |
| **Astra Studio • Parts** | 目、髪、衣装などの候補をレンダーし、選んだ案を原型に反映します。以下ではこのパネルを使います。 |

制作者は **「名前」** に原型の名前、**「調整部位」** に変更したい部位を指定します。レシピから原型を作る場合、制作者が未使用の名前を入力して **「レシピ」** に自分のファイルを選び、**「別の原型を作る」** を押すと、Studio が独立した原型を組み立てます。

## 2　候補の作り方を選ぶ

| 手元にあるもの | 制作者の操作 | Studio が作る候補 |
|---|---|---|
| 原型のみ | **「指定する案」** を空にし、**「項目ごとに調整する」** をオフにして **「変更案」** と **「強さ」** を選びます。 | **「両方向」** なら、Studio が元の値から2方向に調整した案を用意します。**「原型の検査のみ」** は原型だけを調べます。 |
| 変更したい値 | **「項目ごとに調整する」** をオンにします。髪なら **「毛束名」** に毛束名を入れ、**「現在の値を読み込む」** を押してから値を変えます。 | Studio が制作者の指定値で候補を作ります。部位や毛束、原型が変わったら制作者は現在値を再取得します。 |
| Reference Fit の提案や自作のプラン | **「通過案を Studio に送る」** を使うか、**「指定する案」** にプランの JSON を指定します。 | Studio はファイルに記録された1～6案を優先します。 |

制作者が一度に1部位ずつ比較すると、どの変更が結果に影響したかを追えます。例えば、斜めから見たときに前髪が目を隠す場合、制作者は目の位置を固定したまま、該当する毛先だけを変えた候補を比較できます。

## 3　同じ視点の画像を並べる

1. 制作者が **「撮影方法」** で **「正面と左右の斜め」** を選ぶと、Studio が正面と左右45度の画像を用意します。**「頭部の詳細」** は上下や髪を外した角度、**「上からの比較」** は斜め上からの重なりを調べる設定です。**「部位に合わせる」** では Studio が部位に応じて角度を選びます。
2. 制作者は **「画素数」** と **「サンプル数」** を指定し、**「比較画像を作る」** を押します。CPU での描画には数分かかる場合があります。
3. 制作者が **「比較フォルダーを開く」** で結果フォルダーを開き、`index.html` を開くと、比較画面に原型と候補が並びます。A と B の表示順は、組を切り替えると変わる場合があります。
4. 制作者が **案名を確認** を押すと、Studio が A と B の ID と形状検査の結果を表示します。`base` は原型です。標準の候補では、`plus` と `minus` は変更の方向を示します。候補の ID は順位を表しません。制作者は投票をせずに ID を確認できます。

| **「調整部位」** | 制作者が画像で見る箇所 | プランで変更できる主な項目 |
|---|---|---|
| **「目」** | 白目の余白、瞳の大きさ、眉とまぶた、左右の視線 | `face` の `eyes, iris, pupil, glint, lash, openness, gaze, spacing, brow, tilt, eye_height, look` |
| **「顔」** | 口角から頬までの余白、横顔の鼻と唇 | `face` の `jaw, width, nose, nose_tint, lip, blush, mouth_height, smile` |
| **「髪」** | 生え際、毛束の幅、毛先と瞳の重なり | `hair` の `locks, bangs, sweep, part, width, length, wave, shine` |
| **「体」** | 肩、腰、ふくらはぎ、足幅と、服や靴の追従 | `art` の `shoulders, waist, calves, stance`（0.83～1.17） |
| **「衣装」** | ひだ、袖口、裾と身体の交差 | `skirt` の `pleat, hem, twist, lift, length, depth`、`sleeve` の `puff, radius, gathers, twist` |
| **「装飾」** | 髪飾りとリボンの大きさや取り付け位置 | `hair.star_size` と `outfit.bow_scale` |
| **「仕上げ」** | 輪郭線の幅、肌の影の濃さと境界、髪のつや | `art` の `face_line, hair_line, cloth_line, shade, softness, shine, contact, gradient` |

## 4　指摘の原因を画像で確かめる

Studio は各案のフォルダーの `inspection.json` に形状検査の結果を記録します。比較フォルダーの `next.md` には、部位に応じた確認事項が載っています。制作者は次の順で画像を確認できます。

1. **顔と全体の印象**　制作者は正面と左右の斜めを比較し、次に全身で顔や衣装がどう見えるかを確かめます。好みと設定画への近さは別の項目に記録します。
2. **設定画との対応**　制作者は顔の拡大図で目頭、目尻、瞳、眉、口角、あごを確認します。全身図では頭身、厚み、衣装の重なり、装飾の左右を確認します。細部が見えない箇所は判断を保留します。
3. **目が隠れる原因**　`visibility` は、顔だけのときに見える虹彩のうち、前髪を加えた後も見える割合と、隠した毛束の名前を示します。分母が24画素未満なら、制作者は値を参考にとどめます。髪を外した同じ角度の画像が原因の切り分けに役立ちます。
4. **頬や口元の形**　`contours` は頭部を水平に切り、画面上の輪郭の向きが大きく変わる位置と、口角から輪郭までの距離を示します。`uv` と距離の基準は画像の一辺です。鼻や意図的に片目を隠した髪にも反応するので、制作者は画像で必要な修正を判断します。
5. **ほかの角度への影響**　制作者は調整に使わなかった視点で、元の形を残したい箇所が崩れていないかを確認します。`review-template.json` のコピーに、部位、角度、位置、症状、原因の仮説、保護する形、採否と根拠を記録できます。

同じ角度の資料が足りないときは、制作者が [追加資料の依頼手順](MANUAL-ja.md) に従って必要な図を指定します。例えば、前髪に隠れた顔は、角度と表情をそろえて髪の有無だけを変えた2枚で確認できます。

## 5　変更を反映して別名で保存する

制作者は採用する候補の ID を **「採用ID」** に入れ、**「採用案を原型に反映」** を押します。Studio は検査済みの候補と原型の対応を照合してから原型を更新します。比較後に制作者がメッシュや設定を変えた場合は、現在の原型から候補を作り直します。

部品の追加などで構成が変わる場合、制作者は候補の `recipe.json` と未使用の名前を指定して **「別の原型を作る」** を使います。以前作った仕上げシーンは独立したコピーです。制作者は変更後の原型から [Astra Surface で仕上げシーンを作成](SURFACE-ja.md) し、新しい名前で `.blend` を保存します。

## 6　保存したファイルを開き直して確認する

制作者は新しい Blender プロセスで `.blend` を開き、比較時と同じ画角で原型と仕上げを見ます。リグがある場合、制作者は瞬き、笑顔、視線移動を試し、腕や髪を動かしたときの重なりを確認します。Reference Fit を使った場合は、制作者が [仕上げの再評価](FIT-ja.md) で設定画との誤差も比較できます。

### コマンドを使う場合

制作者は `agent.py` のあるフォルダーで、1人分の `recipe.json` または原型を保存した `.blend` を入力に使います。以下の各コマンドは、制作者が目的に合わせて選べる個別の例です。

~~~bash
python agent.py studio --recipe recipe.json --part hair --direction both --views front left right full bare_r high_r low_r profile --size 384 --samples 6 -o fringe
python agent.py studio original.blend --name Character --part eyes --direction plus -o eyes
python agent.py studio --recipe recipe.json --part hair --plan plan.json -o retouch
~~~

`--strength` は0.05～1.5、`--size` は128～1536、`--samples` は1～128です。制作者は1回に最大24視点を指定できます。

- 顔の向きを基準にする視点には `front`、`left`、`right`、`three_l`、`three_r`、`high_l`、`high_r`、`low_l`、`low_r`、`profile_l`、`profile`、`eyes`、`bare`、`bare_l`、`bare_r` があります。
- 上方35度の視点は `upper_l`、`upper`、`upper_r`、上方45度の視点は `steep_l`、`steep`、`steep_r` です。左右の視点では、カメラが横方向にも45度移動します。
- `full`、`turn`、`back`、`side`、`rear_l`、`torso`、`hem` は体軸を基準にします。部品名の L と R はキャラクター自身の左右を表します。

制作者が最初の例の `plus` を確認して採用した場合、以下のコマンドが候補から新しいモデルと仕上げシーンを作り、保存した結果を比較します。ここではリグを作れる全身の `Character` を想定しています。

~~~bash
python agent.py build --recipe fringe/plus/recipe.json --project fringe/plus/project.json --require-pass --save Selected.blend -o built
python agent.py finish Selected.blend --name Character --rig --shots portrait turn --save Stage.blend -o finished
python agent.py verify Stage.blend --name Character --study fringe --id plus --expressions Blink Bright Worried Serious Look.L Look.R --require-pass -o verified
python agent.py verify Stage.blend --name Character --views front full --audit face turn details blink --size 320 --samples 4 -o audit
~~~

`--study` と `--id` は、Astra が比較元のレシピ、画像サイズ、サンプル数、視点を復元するための指定です。比較元がなければ、制作者は両方を省略します。複数の仕上げシーンがある場合、制作者は `--stage` にシーン名を指定します。動作付きのシーンでは `--frames` で範囲内の最大12フレームを選べます。

| `--audit` の値 | Astra が描画して確認する内容 |
|---|---|
| `face` | 上方35度と45度の計12方向、髪を外した3方向、下方25度の3方向を描画し、虹彩の可視率と主な遮蔽物を記録します。 |
| `turn` | 顔の倍率を固定し、左右90度の間を15度刻みで、さらに左右135度と背面から計16方向を描きます。 |
| `details` | 目、唇、髪飾り、襟、リボン、ベルト、手、靴など、存在する部品を手前の物体も含めて拡大します。 |
| `blink` | 静止リグの閉眼率を25%、50%、75%、100%に変え、画像とシェイプキーの値を確認します。 |

Astra は `index.html`、`inspect.md`、`verification.json` を出力します。`stage` が `reopened` なら保存した仕上げを、`from_reopened_meshes` なら再度開いた編集メッシュで作った一時シーンを使用しています。

`--require-pass` を指定した場合、形状検査の不合格、部品やリグの不一致、指定した動作の異常などがあると、Astra はエラーを返します。`--study` の画像比較では、8ビット RGB の平均絶対差が1.5を超える場合、または差が12を超えたチャンネルを持つ画素が1.5%を超える場合に、Astra は再確認を求めます。描画環境の違いでも差が出るため、制作者は比較画像を確認します。

## 付録 A　特定の箇所を直すときの指定

- **毛束**　制作者は `hair.locks` のキーに `Hair.` を除いた名前を指定します。`tip` と `bend` は頭部ローカル座標での移動、`width` は全体の幅倍率、`taper` は先端側の倍率、`roll` は回転角、`fork` は枝先の移動量です。`edges` に制御点順の `[左端X,右端X,Z]` を指定すると、Astra は奥行きを保って中心と半幅を計算します。左右対称の毛束は反転前の座標を使います。
- **画像上の移動指示**　制作者は `redlines` に `match`、`view`、正方形の `size`、`start`、`end`、`radius`、必要なら `protect` を指定します。座標は左上からの画素数です。移動は半径の半分以内、両端と保護点は画像内に収めます。裏面も変形し得るので、制作者は背面と衣装との接触を確認します。
- **手動の演出**　`art.far_eye` と `art.chin` は0～1で、既定は0です。Astra は静止した頭部と正投影カメラを前提に、カメラ方向に応じるシェイプキーを仕上げシーンに追加します。形状検査は演出前の素体を使います。`art.contact` は前髪の近くの影、`art.gradient` は彩色の濃淡を0～1で調整します。影は静止状態の近似なので、制作者は髪を動かした後のずれを確認します。
- **2枚の参考図**　制作者は `reference blueprint` で `--kind face_pair --part face --ids face --pair-view 45,0` のように資料を依頼できます。登録後に `reference check --project project.json --pairs pairs.json -o matching` を実行すると、Astra は承認状態を変えずに図を比較します。`a` と `b` は登録パネルの ID、`points` は各切り抜きの左上からの `[ax,ay,bx,by]` です。Astra は `anchors` の2点で位置、面内回転、倍率を合わせ、残りの点の誤差を基準点間距離で割ります。制作者は少なくとも1点を基準線から離します。鏡像反転はできません。許容誤差の既定は0.065です。

顔と全身の資料を使い分け、保存後に再確認する流れは、[hajimetwi3 氏の制作例](https://x.com/hajimetwi3/status/2135384584892416125) を参考にしています。ここで扱う保存形式は Blender の `.blend` です。GLB や VRM は書き出し後のファイルで別に確認が必要です。

## 付録 B　Blender の日本語表示と英語表示の対応

以下の表では、この手順書に登場する項目を本文と同じ順番で掲載しています。左の列は日本語表示での名前、右の列は英語表示での名前です。

| 日本語表示 | 英語表示 |
|---|---|
| 名前 | Name |
| 調整部位 | Focus |
| レシピ | Recipe JSON |
| 別の原型を作る | Build separate copy |
| 指定する案 | Custom plan |
| 項目ごとに調整する | Adjust individual controls |
| 変更案 | Proposals |
| 強さ | Strength |
| 両方向 | Both |
| 原型の検査のみ | Check only |
| 毛束名 | Lock name |
| 現在の値を読み込む | Load current values |
| 通過案を Studio に送る | Send plan to Studio |
| 撮影方法 | Shots |
| 正面と左右の斜め | Quick |
| 頭部の詳細 | Head audit |
| 上からの比較 | High angles |
| 部位に合わせる | Per part |
| 画素数 | Pixels |
| サンプル数 | Samples |
| 比較画像を作る | Render comparison |
| 比較フォルダーを開く | Show review folder |
| 目 | Eyes |
| 顔 | Face |
| 髪 | Hair |
| 体 | Body |
| 衣装 | Costume |
| 装飾 | Detail |
| 仕上げ | Finish |
| 採用ID | Chosen ID |
| 採用案を原型に反映 | Apply checked choice |
