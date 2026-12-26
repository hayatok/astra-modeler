# Astra Studio でイラストから顔と全身を仕上げる

Blender 4.3 以降を使う。ここでは AGENT に astra_modeler/agent.py のパスを設定したとする。比較用には元のキャラクター、すべての部品を表示した編集シーン、または1人分の完全なレシピが必要。外部モデルや手作業で書き換えたメッシュを、元のレシピから勝手に再生成しない。

## 最初の比較

Blender の 3D ビューで N → Astra → Astra Studio • Parts を開く。編集用の名前と部位を指定して Render comparison を実行。CPU では数分かかることがある。Show review folder から index.html を開く。必ず正面と両斜めを切り替え、次に全景を見る。案名を確認して Chosen ID に入れ、Apply checked choice で適用する。新しいパーツを追加する案は Best recipe に対象の recipe.json を指定し、未使用の名前で Build separate copy を使う。仕上げのステージは独立したコピーなので、編集後に作り直す。

空のシーンで **Best recipe** を空欄にして **Build Lyra Studio sample** を押すと、調整済みのライラを指定した未使用の名前で組み立てる。Astra Surface → Make stage で仕上げシーンを作る。既存の Astra Studio パネルは投影図と比較画像の閲覧用。

スライダーを使う場合は **Adjust individual controls** をオンにし、部位と毛束名を選んで **Load current values** を押す。提案を実際に描く前に数値を調整する。部位、毛束名、元のメッシュの状態が変わったら値を再取得する。Custom plan にファイルを指定した場合はそちらを優先する。

同じ手順を CLI で実行する。出力先は毎回新しいフォルダを指定する。

~~~bash
python "$AGENT" studio --recipe examples/studio/lyra.json --part hair --views front left right full bare_r high_r low_r profile --size 384 --samples 6 -o fringe
python "$AGENT" studio Lyra.blend --name Lyra --part eyes --direction plus -o eyes
python "$AGENT" studio --recipe examples/studio/lyra.json --part hair --plan examples/studio/fringe.json -o retouch
python "$AGENT" build --recipe fringe/plus/recipe.json --project fringe/plus/project.json --require-pass --save Selected.blend -o built
python "$AGENT" finish Selected.blend --name Lyra --rig --shots portrait turn --save Stage.blend -o finished
~~~

選択前に各候補の inspection.json と画像を確認する。base は元の形、plus と minus は指定した調整方向で、優劣を表さない。--direction base で初稿のみ検査できる。--strength は 0.05〜1.5、--size は 128〜1536、--samples は 1〜128。--plan では1〜6案の絶対値を指定する。形状検査はテンプレートごとの検査で、すべての干渉を保証するものではない。形状検査に失敗する案や、画像を見ても変更点が分からない案を自動採用しない。

## エージェントへの作業指示

1. **原画の優先順位を決める。** 正面の顔アップから、目の上下端・目頭と目尻・瞳・眉・口角・あご先を記録する。全身の正面・側面・背面から頭身、厚み、着衣の重なり、配色、装飾の左右を決める。資料ごとに投影と縮尺を記録。顔の線が小さい全身図からまつ毛を推測しない。事前に選んだ検証用の角度は最終確認までフィットに使わない。
2. **顔を単独で承認する。** 頭を先に組み、正面の基準画像を保存する。左右45度、上方20度、下方15度、左右80度でも見る。髪なしのビューで頬からあごへの曲率、横顔の鼻先と唇、口角から頬までの余白、眼球と皮膚のつながりを見る。極端に広い画角や向き依存の変形で形の破綻を隠さない。
3. **資料不足を具体化する。** 毛束に隠れている形が分からないなら、元の画像を添えて、同じ角度・表情の髪あり／なしの対を依頼。衣装は袖と上着の接続、装飾は表と固定具が読める資料を個別に依頼する。返答は補助資料として保留し、左右、対応点、色、姿勢を確認。矛盾があれば生成し直すか、原画と矛盾しない箇所だけを使う。
4. **一度に一部位を直す。** 例として「右45度で奥の瞳が中央の毛束で隠れる。毛先だけを画像右上へ動かす。根元と左右の目尻、正面の分け目は維持する」。原因が髪なら、先に眼球の位置を動かさない。頬や頭幅を変えたら生え際と横髪も点検。変更点を絞り、同一カメラ・光・ポーズ・サンプル数で描き直す。
5. **先入観を避けてレビューする。** まず修正意図と原画を伏せ、どの案が自然で魅力的かを選ぶ。次に原画との同一性を別に検査。顔の拡大と全身の読みやすさを両方守る。別のレビュアーに渡す場合は案名や期待する答えを伝えない。同等、判断不能、退行は区別し、元の形を残す。
6. **成果物を開き直す。** .blend を保存後、新しい Blender プロセスで同じ画角を再現する。ステージ上で瞬き・笑顔・視線移動、腕や髪が動くフレームも見る。正面の基準、改善した部位、未使用の角度のどれが悪化したかを記録し、必要ならその工程に戻る。

各出力の next.md はモデル固有の指摘。review-template.json をコピーし、角度、部位、座標、症状、重大さ、確認した画像、仮説、修正、保護対象、採否を記す。見えている事実と推測を分ける。絶対的な美しさの閾値を置かない。

## 参考図の対と整合検査

~~~bash
python "$AGENT" reference blueprint --project astra_modeler/demo/character/project.json --kind face_pair --part face --ids face --pair-view 45,0 -o question
python "$AGENT" reference check --project astra_modeler/demo/character/project.json --pairs examples/studio/pairs.json -o matching
~~~

依頼書だけを作成する。生成、登録、パネル分割、承認の流れは MANUAL-ja.md を参照。生成された対を1枚丸ごと採寸に使わず、個別の crop と view を明示する。比較は未承認でも行える。検査で承認状態は変わらない。

pairs.json の a と b は登録パネルの ID。points の各行はそれぞれの切り出し左上を原点とする [ax,ay,bx,by]。anchors の2点で平行移動、面内回転、倍率を合わせて、残りの点の誤差を基準点間距離で割る。鏡像反転は許さない。少なくとも1点は基準線から離す。視点、傾き、許容誤差（既定 0.065）を確認し、違う向きの図の誤差を形の違いと混同しない。サンプルは実際の全身図と拡大図の対応点の目視記録。

## 調整項目

| --part | patch の対象 | 確認すること |
|---|---|---|
| eyes | face の eyes, iris, pupil, glint, lash, openness, gaze, spacing, brow, tilt, eye_height, look | 白目の余白、ハイライト、左右と視線 |
| face | face の jaw, width, nose, nose_tint, lip, blush, mouth_height, smile | 頬と唇のつながり、口角 |
| hair | hair の locks, bangs, sweep, part, width, length, wave, shine | 生え際、束の太さ、毛先のリズム |
| body | art の shoulders, waist, calves, stance | 肩、腰、ふくらはぎ、足幅。0.83〜1.17。服と靴も追従 |
| costume | skirt の pleat, hem, twist, lift, length, depth、sleeve の puff, radius, gathers, twist | ひだ、袖口、裾と身体の交差 |
| detail | hair.star_size と outfit.bow_scale | 星とリボンの大きさと固定位置 |
| finish | art の face_line, hair_line, cloth_line, shade, softness, shine, contact, gradient | 輪郭線、肌の影の濃さと境界、髪の艶 |

顔の視点は頭の向きを基準にする。front、left (-45°)、right (+45°)、three_l、three_r、high_l、high_r、low_l、low_r、profile_l、profile、eyes、bare、bare_l、bare_r。全景 full、turn、back、side、rear_l と torso、hem は体軸基準。画面の左右とキャラクター自身の L/R は区別する。

斜め上でだけ髪に隠れる場合は、パネルで **Shots → High angles** を選ぶ。上35°は upper_l、upper、upper_r、上45°は steep_l、steep、steep_r。左右は横方向に45°、中央は正面。inspection.json にも指定した仰角の虹彩の遮蔽が加わる。1回の studio は24視点まで。

~~~bash
python "$AGENT" studio --recipe astra_modeler/demo/studio/lyra.json --plan examples/studio/elevated.json --part hair --views front left right full upper_l upper_r steep_l steep_r --size 352 --samples 4 -o elevated
~~~

この例では中央の3束を対象にする。横から見える目を上方からも見せたい場合、毛先を額寄りにしすぎると肌に埋まり、高くしすぎると正面の分け目や表情が変わる。毛束の長さ、太さ、奥行きの違う lift と short を見比べ、原画と照らして残す案を決める。

hair.locks のキーは Hair. を除いた名前。tip と bend は頭部ローカルの3次元移動、width は全体倍率、taper は先端側の倍率、roll は先端までの回転角、fork は枝先の移動ベクトル。edges は既存の制御点の順に [左端X,右端X,Z] を並べる。中心と半幅を再計算し、奥行きは保持する。左右対称の毛束は反転前の座標で指定。枝の追加は別の .blend に組み立てる。

redlines は比較画像左上を原点とするピクセル単位。match に限定したパーツ名、view と正方形の size、start、end、radius、必要なら protect を指定する。変位は半径の半分以内、両端と保護点は画像の範囲内。投影した全頂点を対象にするので、同じパーツの裏面も確認する。髪の垂れや衣装との接触調整は後工程で変わりうる。

手動の演出に限り、元レシピの art.far_eye と art.chin を 0〜1 で指定すると、仕上げシーンにカメラ向き連動のシェイプキーを作る。既定は両方 0。静止した頭部と正投影カメラを前提とする。頭を動かしたアニメの補正には使わない。検査は補正前の素体を使用する。比較実験では無効のままにする。

art.contact（0〜1）は前髪から肌への近距離の影をステージ生成時に頂点属性へ記録する。形状と元の肌色は保つ。静止状態の近似なので髪が大きく動く場合は影のずれを点検する。art.gradient（0〜1）は彩色の濃淡を調整する。bare 系の検査では前髪とその影を外す。

## 保存したファイルを点検する

~~~bash
python "$AGENT" verify Stage.blend --name Lyra --study fringe --id plus --expressions Blink Bright Worried Serious Look.L Look.R --require-pass -o verified
python "$AGENT" verify Stage.blend --name Lyra --views front full --audit face turn details blink --size 320 --samples 4 -o audit
python "$AGENT" verify Greeting.blend --views front full --frames 1 12 43 60 96 --require-pass -o movement
~~~

1行目は fringe の plus から作ったステージに使う。比較フォルダがない場合は --study と --id を省略する。--study を付けると指定案のレシピ、画像サイズ、サンプル数、比較する視点が基準になる。複数のステージがある場合は --stage にシーン名を指定する。静止リグで表情を確認する。動作付きのステージでは --frames に範囲内のフレーム番号を12個まで指定する。

- **face** は上35°・45°の12方向、髪なしの3方向、下25°の3方向。頬のへこみ、目と口角、前髪の重なりを見る。左右の虹彩の可視率と、半分以上が隠れる際の主な遮蔽物を記録する。これは補正前の素体での投影。髪なしの対を使って原因を確認する。
- **turn** は顔を固定倍率で回り込む16方向。左右90°の間を15°ごとに、さらに左右135°と背面を撮る。
- **details** は両目、唇、髪飾り、襟、リボン、ベルト、両手、靴のうち存在する部品を拡大する。実際の部品の位置を使い、ほかの物体が隠している部分はそのまま見せる。
- **blink** は静止リグで閉眼率を25%、50%、75%、100%と変え、シェイプキーの値も検査する。個別のグループだけでも使える。追加の画像は API に送られない。

結果は index.html、inspect.md と verification.json。stage が reopened ならステージを再読込し、from_reopened_meshes なら保存した編集メッシュから検査用の一時ステージを作っている。--require-pass は、形状検査の不合格、部品やリグの食い違い、指定した動作確認の異常などでエラーを返す。--study では RGB 各8ビットの平均絶対差が 1.5 を超えるか、いずれかのチャンネルが12を超えて違う画素が 1.5% を超えると再確認とする。バージョンやレンダー環境によっても差が生じる。追加視点の画像は人かエージェントが確認し、意図した重なりと破綻を区別する。透視カメラや任意の外部メッシュをこの方法で保証することはできない。

[好みの記録と反復調整、API の任意利用](DECISIONS-ja.md) も参照。

## 指摘の読み方

visibility は各方向から顔をレイキャストし、もともと見えている虹彩のうち、髪を置いた後も見える割合と遮った毛束の名前を返す。分母が24画素未満の場合は参考値にとどめる。contours は頭部メッシュを水平に切り、投影輪郭の局所的な向きの変化と口角から輪郭までの距離を記録する。座標 uv と距離は画像辺長で正規化してある。鼻や意図的な片目隠れも反応する。自動修正の根拠にせず、該当箇所を見比べる。

## 着想

[hajimetwi3 氏の投稿と作例動画](https://x.com/hajimetwi3/status/2135384584892416125) にある、顔アップと全身図の使い分け、顔単体の検証、多角度での見直し、完成ファイルでの再確認を、Astra のレシピと検査に合わせた。投稿者は単一の試作例と説明している。投稿の文章・画像・動画を配布物には含めていない。ここで確認するのは Blender の .blend。GLB / VRM の書き出し保証は範囲外。
