# Astra アトリエで顔、髪、全身を設計する

Astra Modeler 0.18.0 のキャラクター制作ツールです。Blender 4.3 以降で動きます。最初に髪の流れを決めてから、顔、連続した身体、服、手指を作ります。下の例では立ち姿を確認し、表情とポーズを変え、最後にゲーム用の GLB を開き直します。設定画は任意です。ネット接続や API キーは要りません。

## 0.18.0　気になる面を一つずつ調整する

「顔・身体・毛束・衣装の仕上げ」で「顔と脚の面を調整」を選びます。部位、本人から見た左右、張り出し量を指定し、変更範囲を確認してからコピーに適用します。数値はリグの基準姿勢での mm です。頬は前と横、膝も前と横を分けました。細部の編集後は衣装と表情を含めて確認します。

制作ノートで保存済みの撮影を開くと、拡大画像の一点を Codex に渡せます。画角の調整、局所編集、再撮影と参考資料の絞り込みは [制作工程ガイド](WORKFLOW-ja.md) にまとめました。水彩の鼻筋とストレートの前髪に接する頭頂の改良は、新規生成およびレシピからの再構築で反映されます。

## 0.17.0　エージェントと同じ制作ノートを使う

部位別の手順、Blender のパネル、撮影の選び方と記録例は [エージェントとの制作工程](WORKFLOW-ja.md) にあります。まず原画で守る特徴を決めます。アドオンが工程に合う比較画像を撮り、担当者が画像を見て判断を残します。進捗は `next.json`、比較は `index.html` から読めます。

- 顔を髪なしや照明なしで見た後、必要な時だけ髪や陰影へ戻ります。
- 髪は毛束の途中で幅と厚みを変えられます。肩は元の形状を保ち、鎖骨・補助骨・上腕のウェイトを部分的に調整できます。
- 衣装と可動域は素体、衣装本体、装飾の順に重ね、関節の位置と見比べます。
- 総合印象に残した角度の確認、実際の出力先の画面、技術検査は別の記録です。撮影だけで採用にはなりません。

## 0.16.0　作ったモデルの毛束と衣装を仕上げる

新規生成では肩に左右の補助骨を入れ、背面のゆとり、袖ぐり、パフスリーブ内側の膨らみ、裏地、パイピングとベルトを型紙の段階で整えます。「輪郭から設計」する髪は、こめかみ、後頭部、頭頂付近の隣接する束の色を空間的になじませます。仕上げの JSON は任意です。

すでに作ったモデルは元の .blend を保管し、オブジェクトモードで開きます。「顔・身体・毛束・衣装の仕上げ」を展開します。

1. **毛束**　ビューで対象を選びます。耳・頬・襟・毛先・束全体のどこを直すか決め、「根元の固定率」、厚み、幅、長さ、後方への移動量を指定します。「正面の輪郭を固定」で、設計時の正面に対して奥行きだけを変更できます。「断面を保存」は選択した束、選択がなければ全束の実測値を保存します。
2. **衣装**　動かしたい部品を選び、下地を最後に選んでアクティブにします。例えば左右の袖を選び、次に素体を選びます。「腕の4姿勢を考慮」を有効にすると、下ろす、水平、頭上、口元の4姿勢を考慮して一つの基準形状を調整します。上着に付く縁取りは上着を下地にして続けます。下地の変更量も一緒に伝えるには、一つの JSON に下地側から順番に並べます。
3. **確認と保存**　「変更量を確認」で `changes.json` を読みます。移動する頂点数、ウェイトを調整する数、部品、最大移動量を確認して「調整を適用」を押します。操作は取り消せます。元ファイルを残して別名で保存してください。手作業の彫りや塗り、ボーン編集はレシピだけでは再現できません。

### 既存の .blend を指定する場合

~~~sh
python agent.py adjust base/model.blend --sections RWing RPoint -o rings
python agent.py adjust base/model.blend --edits finish.json --preview -o preview
python agent.py adjust base/model.blend --edits finish.json --glb -o revised
python agent.py atelier revised/model.blend --views face opposite reverse turn --require-pass -o review
~~~

`--sections` だけなら全束を、`--posed` 併用時は保存したフレームで変形後の断面を `sections.json` に保存します。調整は常に基準形状に適用します。プレビューは計算のみです。適用後は `model.blend` とレシピ、適用した指示、変更量を保存します。使用したパックを `--extension` で渡すと再生成時に必要な JSON も保存します。

新規生成の場合は `python agent.py atelier --recipe design.json --edits finish.json --views face profile front -o made` で調整後の形に合わせて接触の陰影や塗りを生成します。保存済みシーンに対する `adjust` では既存の塗りを維持します。出力レシピの `adjustments` にはすでに処理が含まれるため、再生成時に同じ `--edits` を重ねないでください。

### 調整ファイルの例

~~~json
{
  "format": "astra-adjust-1",
  "id": "collar-fit-01",
  "hair": [
    {"region":"ear", "locks":["RWing","LWing"], "root":0.22, "thickness":0.85, "back_mm":4, "hold_view":"face", "exclude":["Hair.Slide.Pin"]},
    {"region":"collar", "length":0.92, "thickness":0.88}
  ],
  "layers": [
    {"source":"Body.Skin", "pieces":["Uniform.Top"], "region":"shoulder", "gap_mm":1.2, "weights":0.45, "poses":["arms_down","arms_level","arms_up","hand_mouth"]},
    {"source":"Uniform.Top", "pieces":["Uniform.Binding","Uniform.Side*"], "region":"shoulder", "weights":0.8}
  ]
}
~~~

- レシピにつき16回まで、各回に毛束と衣装の指示を各32行まで指定できます。`id` は英数字で始まる英数字・ハイフン・下線の1〜63文字で、大文字小文字を区別せず重複を拒否します。例の部品名はナオのものです。手元のモデルの `surfaces.json` や `sections.json` で置き換えます。
- **毛束**　`region` は `ear`、`cheek`、`collar`、`tips`、`lock`。最後の指定には `locks` が必要です。`side` は人物自身の `L`、`R`、`both`。領域は設計時の座標で滑らかに絞ります。`root` は実測した長さのうち根元から固定する割合で、既定は0.2です。`width`、`thickness` と `length` は倍率で、長さは対象区間の接線方向に変え、その先の位置にも反映します。`out_mm`、`back_mm`、`down_mm` の正値は外・後・下向きです。`smooth` は0〜1で根元と先端を残し途中の折れを和らげます。
- **保護する視点**　`hold_view` に `face` などの標準カメラ名、または `{"origin_m":[0,-3,1.55]}` のようにリグ基準の透視カメラ位置をメートルで指定します。その視線方向の変位だけを使うので、幅などの指示が弱くなることがあります。輪郭点が同じ場所に投影されても、前後の重なりや目の見え方は変わります。別方向と本番の画角でも確認します。
- **子部品**　枝の付け根や描き込み線は既定で親に追従します。頭皮から生える主束の根元を固定したまま、途中から分岐する子束の取り付け位置は親と一緒に動きます。固定ピンなど束に属さない髪の部品は対象外です。`exclude` で束名や正確な部品名を除外できます。`children:false` で自動追従を止めます。編み込み本体は一体です。毛先に付ける装飾は[公開 API の説明](EXTENSIONS-ja.md)を参照してください。
- **衣装**　`region` は `shoulder`、`underarm`、`waist`、`piece`。`pieces`、`exclude`、`keep` は `*` と `?` を使用できます。`gap_mm` は下地の面の法線に沿う間隔です。`gap_mode` の既定 `minimum` は不足分だけ、`target` は離れすぎた箇所も寄せます。`poses` 指定時は `minimum` が必要です。`strength` と `weights` は独立した0〜1の割合です。`gap_mm` を省き `weights` を指定すればウェイトを調整し、同じ処理中に動かした下地の変位も引き継ぎます。既定の探索距離 `reach_mm` は28、1行あたりの移動上限 `max_step_mm` は3です。
- **ウェイト**　下地の近傍三角形から補間します。肩・脇の袖と身頃で参照先を分け、ロックしたグループと `keep` で指定した骨の影響を保持します。既定の `keep` は `["Pleat.*","Sash.*"]`。変えた頂点は最大4本に正規化します。表裏の対応が確認できる身頃、袖、ベルトは両面を一緒に動かします。折れや自己交差を避けるため移動量を下げる場合があります。目標間隔は全姿勢での無干渉を保証しません。布シミュレーションは行いません。

### 同じ画角で比較する

~~~sh
python agent.py capture base/model.blend --poses --render -o arm-a
python agent.py capture revised/model.blend --poses --render --against arm-a -o arm-b
python agent.py capture revised/model.blend --poses arms_up arms_level --views chest --only Body.Skin --render -o skin
python agent.py capture revised/model.blend --poses current --views face opposite reverse --trace-locks RWing RPoint --render -o hair-turn
~~~

`--poses` の引数を省くと腕の4姿勢です。`current` は保存した状態を使います。`--camera` に既存カメラ名を指定する場合は `--views` を外します。`--against` は対応するポーズとカメラの投影、画像サイズを照合します。自動で作る `arms` カメラは比較元の位置と倍率も再利用します。`--only` は名前のある Atelier 部品を絞ります。先に素体、次に袖、最後に縁取りを表示すると原因を分けやすくなります。`--trace-locks` は最大12束まで、隠れている中心線も表示します。`index.html` の拡大は同じ画像の切り抜きです。

`fitting.json` の `review.arm_influences` は、髪や顔、腰、上着の中心などに腕の影響が混じった場合の手掛かりです。意図した連動もあるため自動修正しません。撮影は検査と目視承認を兼ねません。実際の動きで気になる場合は固定姿勢の代わりに `capture --frames` で前後のコマも確認します。

保存済みの .blend を `atelier` でレビューするときは、設計用の編集画面や再編集用 SVG の生成を省きます。元の設計を編集する場合はレシピで `--plan-hair` を使ってください。手直し後の中心線や厚みを知りたいときは `adjust --sections` を使います。

## まず一体を仕上げる

主原画と補助資料を決めて、顔・横顔・全身を確認します。次に「直す部位」と「維持する部位」を決め、必要な変更だけを別のフォルダーで試します。判断を変える具体的な不具合が残らなければ、表情、変形、書き出した GLB の再読込を確認して終了します。既に振り付けがある場合はその動作で検査します。サンプルの手振りが必要なときだけ `--motion` を付けます。

- 衣装と表情を [公開 API と JSON パック](EXTENSIONS-ja.md) で追加できます。「読み込み・保存」の「衣装・表情パック」から、信頼する JSON を明示的に登録してください。生成後にシーンを開き直すだけなら再登録は不要です。
- 「5母音を追加」と「袖口の縁」はパックの自作にも使えます。`revise` はレシピと拡張の版を一緒に更新し、`retune` は仕上げ済みのシーンの口形を局所調整します。手順は [衣装と表情の編集](EXTENSIONS-ja.md) にあります。書き出し後は GLB ビューアの「口元」で2表情を混ぜて確認します。
- CLI の `doctor` は Python 3.11 以降の標準ライブラリで入力、版、出力先を点検します。成功時は標準出力、入力エラー時は標準エラーに JSON を返します。
- `status` は技術検査・要確認・目視待ちを分けます。`--require-pass` は技術エラーで停止し、`--require-clean` は要確認も含めて停止します。画像を見た結果は別に記録してください。
- 毛束の編集画面で、領域ごとの本数と残り枠を確認できます。追加束の「追従先」で主束を選ぶと骨を共有します。既存の回転映像の部品は、撮影元のシーンを使って `capture` と `pick` で逆引きできます。
- 顔の計測後、`face-guide.html` の「計測点の保護」で視点を確認し、残したい点に許容差を設定します。元の計測点からの距離で判定します。カメラを決められない場合、保護を指定せず画像で確認してください。

## 顔を見比べる

0.14.0 は立体案を採用しました。新規生成時に眼窩とまぶたの厚みを作り、Joy で頬と下まぶたも動きます。歯と舌は口の奥の面から分けた簡略形状です。口の中を全方向から観察できる構造や、歯を個別に動かせる仕組みはありません。

横に振ったときに遠い方の目や唇が輪郭から出て見える場合があります。アップでは顔を実際に使う角度まで回して確認してください。

正面と斜め35°では、眉・まぶた・瞳・口角から受ける表情を原画と比べます。斜め62°では、遠い方の目、鼻の輪郭、口元から顎までのつながりを見ます。髪や照明も一緒に変えると、どこが効いたのか判断しにくくなります。

リグのカスタムプロパティを操作し、前の表情をゼロに戻してから次へ進みます。Blink 1 と Look.L 1 で閉じたまぶたの境目を確認します。Joy は 0.5、0.85、1 と順番に動かし、舌に肌の色が出ないかを確認します。Joy 0.85 と Look.R 0.56 では下まぶたと目の光も見ます。比較画面の「初回」は 0.13.1 と試作、「再試験」は修正後の3方式です。

## 原画から髪を設計する

最初に顔と頭の大きさを決めます。「髪」の「毛束の作り方」で「輪郭から設計」を選び、髪型、前髪、分け目、耳の出し方、長さ、髪色を選びます。「顔の原画から髪を設計」に設定画と、正面の顔の計測点を含む JSON を指定し、「原画の髪に合わせる」を押します。既存のシーンはそのまま残り、下書きと計測結果が新しいフォルダーに保存されます。

~~~bash
python astra_modeler/agent.py atelier --recipe seed.json --guide guide.json --drawing sheet.png --plan-hair --fit-hair -o hair
python astra_modeler/agent.py atelier --recipe hair/recipe.json --guide hair/guide.json --drawing sheet.png --views face quarter reverse profile high crown nape back --require-pass --glb -o model
~~~

- `--fit-hair` は、顔の計測で定めたカメラを使います。傾きは各軸 3° 以内、正面の上両隅に背景が写る画像を選びます。顔も同時に調整する場合は 1 行目に `--fit --trace-face` を追加します。
- `hair-fit.json` に計測できた範囲と入力画像のハッシュが残ります。髪の外形を左右別に読み、分けた前髪では肌と髪を区別できたときに額の開きと生え際も提案します。色や髪型の指定、後頭部や隠れた部分の設計は制作者が決めます。
- 設計図の緑の破線は測った輪郭です。「緑の破線と毛束のずれを確認」で差が大きい毛束に移れます。`hair-distance.json` の `delta` は正が外側、負が内側です。毛束の断面だけを比較するため、耳や留め具が境界を作る場所はレンダーを見て判断します。編集後は設計図を再出力してください。
- 測った幅は `recipe.json` に保存されます。調整後は `--fit-hair` を外して再生成します。「下書きから輪郭を外す」で幅の指定を解除できます。生え際や額の設定は残ります。
- 背景の模様や大きな飾りがある場合は、手動で `hair_outline` を指定できます。各行は頭部座標で［下方向の位置、画面左の半径、画面右の半径］。顔の中央を横 0、目の高さ付近を行 118 として、行間を 1 以上あけて昇順に 3〜48 行、左右の値を 10〜220 にします。曲線は頭蓋の大きさを下限に緩やかに追従します。

~~~json
{"hair":{"construction":"contour","style":"bob","fringe":"split","tuck":"both","opening":12,"hairline":85,"framing":0.2},"hair_outline":[[70,39,41],[90,52,49],[110,57,56],[135,61,60],[150,55,54]]}
~~~

| 設定 | 効果 |
| --- | --- |
| `opening` 6〜25 | 分けた前髪の額の半幅。広げると内側に落ちる束が減ります。 |
| `hairline` 72〜100 | 生え際の位置。大きいほど額を覆います。 |
| `density` 0.08〜1 | 流し前髪と下ろした前髪の毛量。下ろした前髪は薄くすると額に隙間ができ、厚くすると毛先まで隣の束と重なります。 |
| `framing` 0〜1.35 | 頬の前に垂れる毛束の長さ。小さくすると短いもみあげを残します。 |
| `drape` 0.76〜1.22 | 後ろに流れる束の奥行き。横と斜め後ろから調整します。 |
| `feather` 0〜1 | 外に逃げる毛、透ける細い毛、毛先の分かれ方。 |

### 額から耳、襟へ流す

1. つむじと分け目を置き、どの髪を額へ下ろすか、どの髪を耳へ逃がすかを決めます。`straight` は中央と左右で根元の位置、頭皮から離れる角度、毛先の高さが変わります。`split` は左右の生え際から弧を描きます。実際の毛包や風を物理計算する機能はありません。
2. 薄い前髪は `density` を下げ、眉の上に隙間を作ります。水彩のミオの作例は 0.18 です。毛先だけを細くすると途中に段差が出ます。厚い前髪なら 0.72 付近から、重なる幅と毛先の段差を見ます。
3. 耳を出す側を `tuck` で選びます。斜めと横から、こめかみの髪が耳の上を通るか、頬の前に垂れる髪と分かれているかを確認します。襟にかかる長さなら首も動かします。
4. 設計画面の「前髪が途中で急に細くなる箇所を確認」から毛束を選べます。Codex には `handoff.json` の `fringe_taper.locks` と `review` で同じ情報を渡します。高さ 71〜95 を始点に 0.25 刻みで、8 単位下までの断面の最大幅の減少率を比較します。先端 10 単位は除外します。65% 以上は目視確認の目安です。上向きに折り返す束、長さが足りない束、アクセント、編み込みは除外し、対象がなければ `fringe_taper` は `null` です。数値は設計時点のため、編集後に設計図を出し直してください。
5. 原画のピンや飛び毛による外形の飛び出しは、前後の高さも見て弱めます。計測値自体はレシピと緑の破線に残ります。毛束に手で設定したパスが優先されます。旧版の生成済みメッシュには変更が反映されないため、レシピから再生成します。

新規のボブ、ショート、ロング、ポニーテールは `contour` を使います。編み込みと自由設計、および作り方の指定がない個別編集済みの束は `pattern` で読みます。以前の束を別の作り方に重ねると二重になることがあります。別の下書きで `locks` と `lock_style` を空にし、毛束の名前を新しい設計図で確認してください。

`Crest` は頭頂、`Arc` は側頭部とのつなぎ、`Fall` は後ろ髪です。`Frame` を動かすと、直接編集していない細い枝も追従します。編集後は正面、左右の斜め、真上、背面を確認し、前屈時の肩や襟との交差、虹彩の隠れ、髪留めの接地を確認します。

## 画風と顔の印象を合わせる

「スタイル」で標準、セル画、水彩、ペン画・モノクロ、宝石光・ゲーム調から選びます。顔の原画と計測点の JSON を指定すれば「顔の原画から画風を提案」で下書きを更新できます。今のモデルに上書きはしません。別のシーンに作成し、照明と顔の向きを合わせて確かめてください。

原画の配色はレシピの palette に指定します。自動提案は顔の範囲にある線、色の幅、頬の均一さ、髪の明暗から候補を選び、鼻筋と唇の濃さを調整します。正面に近い顔が対象です。両目の目頭・目尻または上下まぶた、鼻、あごを記入してください。両目からあごが 30 px 未満のとき、斜め顔や一部だけの切り抜きでは手動指定を使います。目の縁や前髪の位置は顔の計測画面で確認します。チェック用に残した点は提案に使いません。

~~~json
{"style":{"preset":"wash","strength":0.9,"outline_weight":0.7,"edge_softness":1.2,"eye_lustre":1.1,"bridge_ink":0.6,"lip_colour":0.9,"hair_gloss":1,"texture":1}}
~~~

| 指定 | 変わるところ |
| --- | --- |
| preset | standard で従来の仕上げ、cel で平らな影と一つの光、wash で淡い輪郭と絵の具の濃淡、ink で無彩色とハッチング、jewel で瞳の星形の光と色の付いた縁光 |
| strength | 0 で標準、1 で選んだ画風。0～1 の間で調整できます |
| outline_weight / edge_softness | 輪郭の太さ 0.25～1.75 と法線シェーダーの明暗境界 0.25～2 |
| eye_lustre / hair_gloss | 瞳の副反射や明るい層 0～1.6 と髪の光沢 0～1.5。主反射の大きさは face.glint_size |
| bridge_ink / lip_colour | 鼻筋の描き込み 0～1.5 と唇の濃さ 0～1.6 |
| texture | 筆触や斜線の強さ 0～1.5。finish.accents が 0 の場合、UV の描き込みは省かれます |

画風の引数を省略するとレシピを優先します。自動提案だけを先に試すときは次のように実行します。出力先は毎回新しい名前にします。

~~~sh
python agent.py atelier --recipe seed.json --guide marks.json --drawing art.png --fit --trace-face --style auto --study-face -o study
python agent.py atelier --recipe study/recipe.json --guide study/guide.json --drawing art.png --views face quarter --style standard -o first
python agent.py atelier --recipe study/recipe.json --guide study/guide.json --drawing art.png --views face quarter --against first --ballot --glb -o next
~~~

最初のコマンドが保存した style.json に採用理由と適用値があります。2 回目と 3 回目は同じ計測点で画風を比べます。スタイルの一部を調整する場合は生成条件のコピーを編集し、改めて自動提案をかけずに作成します。保存済みの .blend に対しては画風を指定できません。

### 印象を記録する

顔の計測点と原画を指定し、レンダリングに `--ballot` を付けた場合に限り、impression.html、impression.json、blind フォルダーを作ります。遠目、全体、顔の中心の順に確認します。同じ原画・切り抜き・カメラの前案を --against で渡せば版を隠した A/B 比較になります。別角度は指定したビューから選ばれます。視線とポーズやサンプル数は自分でも合わせてください。比較が成立しなければ revision.json の skipped を確認します。

複数の候補で採用判断が変わり、作者や版を知らない独立した評価者がいるときに限り、以下の投票を使います。各項目を 1～5 で採点して根拠を記入すると、回答を JSON に保存できます。エージェントで採点するときは blind フォルダーだけを見せ、request.json の指示に沿って ballot.json のコピーを埋めます。評価できない項目がある場合は提出を見送ります。次のコマンドで画像の対応を確かめ、版ごとの結果を読みます。

~~~sh
python agent.py opinion next opinion.json
~~~

impression.json は原画に固定した範囲での縮小色差と線や明暗の偏りを記録します。値の差は生成結果から原画を引いた値です。例えば口元の存在感が強すぎたら唇の濃さを下げます。眉の範囲には前髪も入ります。印象や魅力の判断は目視に残し、数値だけで採用を決めないでください。回答や原画を外部サービスへ送る機能はありません。

## 1　Blender で最初の一体を作る

「編集 → プリファレンス → エクステンションを入手」の右上のメニューから「ディスクからインストール」を選び、Blender 用 ZIP をそのまま指定します。3D ビューポートで N を押し、Astra → **Astra アトリエ** を開きます。オブジェクトモードで操作します。未保存のファイルで // から始まる相対パスを使うと出力が一時保存になるので、先に作業ファイルを別名保存するか、絶対パスを指定してください。読み込み・保存の **出力フォルダー** を確認します。

1. **体型** で頭の大きさ、肩幅、胴・脚の比率と立ち方を決めます。**顔** で目尻、虹彩、頬、口などを調整します。**衣装** で形を選んでから配色を決めます。
2. **髪** で長さとまとめ方を選びます。**毛束の設計図を出力** を押し、**最新の出力先を開く** から index.html を開きます。設計画面の詳しい使い方は次節です。Blender 内で編集するなら **別シーンで毛束を設計** を選びます。
3. **別シーンに生成** を押します。ガイドを編集した場合はそのシーンから生成します。元のシーンは残ります。カメラと **確認ポーズ** を選び、**ポーズを適用** します。表情ではまばたきや笑顔を試せます。色はレンダー表示で確認します。
4. **ポーズと接続を検査** を押し、出力先の検査記録を読みます。**画像で確認・局所修正** → **確認画像と編集画面を出力** で画像にピンを打てます。設定を再編集する場合は **現在の生成条件を読み込む** を使います。編集内容は次の生成に使う下書きです。
5. **ゲーム用 GLB を出力** でモデルを書き出します。編集用の .blend は Blender の「名前を付けて保存」で残します。条件を保存する場合は **レシピを新規保存** を使います。レシピには生成後の手作業による頂点やマテリアルの編集は入りません。

**画像で確認・局所修正** の二つの入力欄は空のまま使えます。三面図との輪郭比較には、直立姿勢で **設定画（任意）** と対応する **計測点 JSON** を指定します。案を比べたい場合は **前回の出力先（任意）** に前案の handoff.json があるフォルダーを指定します。撮影条件が一致した画像だけに比較用のつまみが付きます。モデルをポーズさせて確認するときは設定画の欄を空に戻します。確認画像は手動で加えた変更も反映しますが、レシピから再生成すると手修正が失われるので元の .blend も残してください。

0.10 はアトリエ専用です。0.9 以前の生成条件やシーンの移行は扱いません。

## 2　線を拾う前に髪型を決める

正面で髪の外形と目を見せる範囲を決め、横で額から前髪までの距離と後頭部の量を確認します。頭頂でつむじと分け目、後ろで襟足から結び目への流れを追います。絵で隠れた側の設計は仮説として別角度から確認してください。

| 段階 | 決めること | 確認の目安 |
|---|---|---|
| 主束 | 前髪の大きな面、後頭部、まとめた髪、左右の量 | 小さなシルエットでも髪型が分かる |
| 補助束 | 大きな面の重なり、こめかみ、耳、頬、首に沿う束 | 根元の流れをたどれて、横から隙間や不自然な段差が見えない |
| 毛先 | 束の分岐、細い跳ね、色の移り、空いた形 | 全ての束が同じ太さ・長さにならず、目と表情を読める |

**長い髪の流れ**　flow の waves を上げると、主束が肩の上で広がり、長さと厚みの異なる束が手前と奥に分かれます。束ごとに外したい流れは SVG で指定できます。生成後に nape を撮影すると、設計図の最も長い毛束に合わせた背面が見えます。角度を変えるときは手前の束が奥の束を途中で断ち切っていないかを確認します。

**目が隠れる量を先に確認する**　設計画面の輪郭・眉・まぶた・虹彩は顔の設定に連動します。正面と左右 35° から見た虹彩の隠れを予測し、大きく重なる束があれば、根元を残して毛先を持ち上げた別案を探します。**少し持ち上げた案を見る** が出たら、**元の流れに戻す** と切り替えて比べます。候補は fringe-option.json にも保存します。手を加えたら改めて設計図を出力します。予測には髪飾り・表情・視線の動きは含みません。

**立体から設計へ戻る**　生成後の hair.html では、検出した箇所に「立体で確認した箇所」が付きます。項目を押すと、検査で見つかった束を直接選べます。途中で他の束とつながっていても、根元の断面が表に出ることがあります。元の根元の多角形を保つ束で中心と内周を12方向から調べ、手前に顔・髪・髪飾りがない点が同じ方向で2つ以上あれば報告します。根元を主束に埋め、次の制御点も整えてから再生成してください。髪による虹彩の隠れは正面と左右35°で調べます。意図した片目隠しを残すかは制作者が決めます。判定は撮影した現物に対するもので、図をドラッグしただけでは更新されません。

**ブラウザで編集**　設計用の index.html または生成後の hair.html を開き、段階と領域を選んで束を選択します。制御点をドラッグし、別の投影から奥行きも直します。変更を戻すには「元に戻す」、結果を持ち出すには「生成条件を保存」を使います。保存された hair-recipe.json を **レシピを読み込む** で読みます。hair.svg は立体化前の投影で、最終表面の輪郭や前後の隠れ方には差が出ます。メッシュ生成後の画像でも確認してください。

**毛束を追加する**　ブラウザの「毛束を作る・左右に写す」を開き、こめかみ・分け目・つむじ・襟足から生やす位置と左右を選びます。「1 束追加」で元の束を残したまま加えます。既存の束を起点にする場合は、細い束を分ける「束を複製」、または「反対側に写して追加」を使います。先端の向きや半幅を左右で少し変えてみてください。追加束には主束・補助束・毛先の役割、領域、ねじり、色、描き込み、可動の骨数を指定できます。ねじりや色はモデルを再生成して確認します。組み込み髪型の必須の束は削除できません。

**Blender で編集**　ガイドシーンで主束だけを表示し、対象を選択して Tab で編集します。G で点を動かし、Alt + S で根元や途中の半径を変えます。太さも連動します。先端の半径は 0 を維持します。カーブの本数、制御点数、自動ハンドルを保ち、モディファイアは付けません。Tab で戻って別案を生成します。束の本数自体を変える場合はブラウザまたはレシピの locks を使います。

### 毛束を SVG の曲線で指定する

4 方向の確認には hair.svg を使います。編集用は正面と側面を並べた **strands.svg** です。両方を Codex と SVG & 3D Design に渡せます。例として「後ろ髪の大束を 2 本に分けて隙間を作り、横から見た奥行きを保って」と頼むと、どの投影を直すべきかが伝わります。

1. 既存束を直す場合は strands.svg を複製し、data-plan、グループの位置と倍率、パスの ID を保って、節点を動かします。正面は左右と下方向、側面は奥行きと下方向です。正面だけ直せば、元の奥行きを引き継げます。
2. 新しい束は front-Orbit と profile-Orbit のように、同じ名前の開いたパスを対にします。節と区間の数、対応する点の高さを揃えます。正面の data-sections に各節の半幅と厚みを空白区切りで並べます。例えば 3 節なら `data-sections="4,2 6,3 0,0"` です。曲線は data-samples で 1 区間あたりの分割数を 1〜16 に調整できます。
3. 編み込みは独立した束の正面パスに `data-weave="6"` を付けます。1 本の軸の周囲に三つの束を通し、同じ骨で動かします。アトリエのガイド、ブラウザの追加束、レシピでも指定できます。
4. Blender の **毛束パス SVG** に指定して **SVG の毛束を読み込む** を押すか、次の例を使います。新しい束の根元を既存の髪に埋め、上・斜め後ろ・反対側からも確認してください。

~~~bash
python agent.py atelier --recipe plan/recipe.json --hair-svg edited-strands.svg --plan-hair -o combed
python agent.py atelier --recipe combed/recipe.json --views face quarter reverse profile opposite crown nape -o combed-check
~~~

### 衣装・髪・靴に同じ意匠を載せる

装飾の原画は、正の大きさの viewBox に 1〜8 個の閉じた path を描いた SVG とします。塗りは各パスに `fill="#F0AC54"` のように指定します。穴がある複合パスや自己交差を避け、変換を座標に適用してから保存します。共通で使える命令は M L H V Q T C S とその小文字で、装飾は最後に Z で閉じます。外部参照、スタイルシート、スクリプトは使えません。

Blender の **装飾のSVG** で配置先と倍率を選び、**装飾のSVGを設計に取り込む** で下書きに保存します。CLI は --emblem-svg と --mount に続けて胸 chest、髪 hair.L・hair.R、ブーツ boot.L・boot.R から選びます。L と R はキャラクター自身の左・右です。--emblem-size は 0.45〜1.24 倍。生成時に表面の向きと位置を調べ、厚みと面取りを付けて台座をピンで固定します。既存の飾りと置き換わる場合があります。

リポジトリから実行する例です。ユラの 14 本の軸と三日月を使います。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/atelier/yura.json --guide examples/atelier/yura-guide.json --fit --hair-svg examples/atelier/yura-locks.svg --emblem-svg examples/atelier/moon.svg --mount chest hair.L boot.L boot.R --plan-hair -o yura-plan
python astra_modeler/agent.py atelier --recipe yura-plan/recipe.json --guide yura-plan/guide.json --drawing examples/atelier/Yura.png --fit-outline --glb -o yura-model
~~~

前髪を上げた案を選ぶ場合は 2 行目の入力を yura-plan/fringe-option.json に置き換えます。形状はすでに JSON に含まれます。同じ SVG や --fit を繰り返し適用しません。形状の再編集には出力先の strands.svg と emblem.svg を使えます。

### 毛束や衣服を SVG で塗る

形が決まった段階で、髪の色筋、襟の切り替え、縫い目、手袋などを描きます。画像から色を投影する処理はありません。体型補正前の座標に色を置くため、身長や姿勢が変わっても同じ部位を追います。

1. 最初の全身を生成し、確認フォルダーの `surfaces.json` と `paint-map.svg` を開きます。前者は部品名、範囲、塗れる領域の一覧、後者は立体の面から起こした下絵です。下絵の `data-guide` は読み込み時に無視します。描き込むパスからはこの属性を外してください。
2. 原点は頭側の中央で、横が X、下が行番号です。左右の数値は正面から見た画面の向きです。用紙の `viewBox="-250 0 500 1000"` を保ち、直下に 1〜96 本の閉じた path を描きます。各パスの塗りは # と6桁の16進色で指定します。重ねる順はファイル順で、`fill-opacity` で濃度を変えられます。
3. Blender の **配色 → 着色のSVG → 着色のSVGを設計に取り込む** を使うか、レシピと `--paint-svg` で新しい案を生成します。保存したレシピには着色の情報も入ります。再度指定すると着色の一式を置き換えます。手で加工した .blend に後から適用する操作はありません。
4. `paint.json` で生成時に塗った頂点と、UV を割り当てた領域に重なる画素数を確認します。服の下に隠れた面も含むため、実際の色はレンダーとポーズで確かめます。ソリッド表示ではテクスチャの模様を省きます。書き出した GLB も開き直します。

~~~svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="-250 0 500 1000">
  <path id="glove" data-chart="hand" fill="#314672" d="M114 416H174V471H114Z"/>
  <path id="seam" data-chart="bodice" data-mirror="x" fill="#885D46" fill-opacity=".5" d="M18 223Q33 275 22 338L20 338Q31 275 18 223Z"/>
  <path id="accent" data-pieces="Boot.?.Upper" fill="#175A60" d="M-150 640H150V999H-150Z"/>
</svg>
~~~

上の例を colour.svg として保存し、リポジトリのルートから実行できます。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/atelier/nagi.json --paint-svg colour.svg --views front back turn hand chest boot --glb -o painted
~~~

- **広い色分け**　`data-pieces` に空白区切りの部品名を指定します。? は1文字に一致します。`data-side` は front、back、both のいずれかです。前後の境界は設計時の Y が 0 の位置です。既定の tint は明暗を残して頂点色を変えます。小さな模様は頂点の間でぼけます。
- **細い線**　`data-chart` は bodice（前身頃）、back（後ろ身頃）、forehead（額）、arm（肩と腕）、hand（手）、leg（腿と膝）、shorts と seat（フィットしたパンツの前後）から選びます。各 window は左、上、右、下の順です。背面は正面と同じ座標系で、背面図で見ると左右が反転します。下絵は前面を示します。arm、hand、leg は左右と一部の裏表が同じ色になります。finish.accents を 0 より大きくしてください。
- **対称と塗り方**　右半分を描いて `data-mirror="x"` を付けると対称になります。左右が共有の手足には不要です。`data-effect="multiply"` は乗算で、細い線の既定です。flat はその層の色を置き換えます。元の素材色と陰影も最終色に影響します。各パスは最大36区間です。複雑な線は分け、変換やスタイルは使わず座標と色を明記してください。

## 3　Codex から作る

Codex 用 ZIP は作業先の `.agents/skills/` などに展開し、`astra-modeler/SKILL.md` が見える状態にします。Blender 用の ZIP は展開せずに Blender にインストールします。CLI のみ使う場合はスキル内の scripts/astra_modeler があれば実行できます。Python 3 と Blender を用意し、必要なら環境変数 BLENDER に実行ファイルを指定します。以下は agent.py のあるフォルダーでの表記です。実作業のファイルは配布フォルダーの外に置き、絶対パスを使うと安全です。出力先は毎回未作成のフォルダーを指定します。

例を design.json として保存します。省略した項目は既定値で補われます。

~~~json
{
  "format": "astra-atelier-1",
  "name": "Aoi",
  "quality": "game",
  "body": {"height": 1.68, "shoulders": 1.05, "legs": 1.03, "upper_offset": 2},
  "face": {"eyes": 1.03, "smile": 0.7, "mouth": 0.34},
  "hair": {"style": "braids", "fringe": "split", "part": 0.28, "whorl": -0.18, "plaits": 7},
  "outfit": {"style": "pleated", "sleeve": "puff", "trim": "uniform", "sash": "none"},
  "palette": {"hair": "242F53", "sheen": "88A9D2", "iris": "A86936"}
}
~~~

~~~bash
python agent.py atelier --recipe design.json --plan-hair -o plan
python agent.py atelier --recipe plan/recipe.json --height 900 --samples 6 --views front turn side back portrait crown nape -o draft
~~~

一行目で plan/index.html、hair.svg、hair.json、hair.blend と recipe.json ができます。ここでは生成メッシュはありません。設計を確認してから二行目を実行します。ブラウザで変更した場合は plan/recipe.json を hair-recipe.json に置き換えます。hair.blend を編集し別名保存した場合は、以下で再度設計図を書き出してから生成できます。

~~~bash
python agent.py atelier edited-hair.blend --plan-hair -o adjusted
python agent.py atelier --recipe adjusted/recipe.json --glb --require-pass -o character
~~~

新規生成では出力先に model.blend、recipe.json、audit.json、handoff.json ができ、通常は画像と確認画面も付きます。既存の .blend を入力した場合は、アクティブシーンの実物を検査し、ファイルに上書きしません。出力したポーズや表情は確認用です。既存の .blend を使う場合は信頼できるファイルに限ってください。

SVG & 3D Design を利用できる Codex には、例えば次のように依頼します。

> Astra Modeler と SVG & 3D Design を使って、まず設定画から前髪の分け目と主束、横髪、後頭部の流れを設計し、hair.svg を確認して。全身の立ち姿と設定画を同じ縮尺で比べ、顔・肩・腰・膝・手の形を優先して直して。修正は別案にし、斜めと背面、曲げた姿勢でも確認して。最後に保存した .blend と GLB を開き直して。

連携は Codex が画像、設計情報、検査結果とファイルを受け取って行います。Blender が他のスキルを直接起動する機能はありません。足りない視点があれば、どの部位の形を決めるために必要かを作業者と共有します。handoff.json の reference_requests には、足りない角度や衣装・装飾の接続を調べるための依頼文の候補があります。まず指定されたモデル画像と手元の資料を見ます。判断に必要な場合だけ追加の設定画を用意します。補った資料で元の設定画に対する精度を測らないでください。

## 4　仕上がりを設定画に合わせる

全身の正面と、できれば左を向いた横姿、背面がある絵を使います。平行投影に近く、単色または透明の背景が向いています。記号、影、別キャラクターが混ざると輪郭に誤差が出ます。大きな遠近差がある場合は数値に頼らず見た目を比較します。

**設定画の計測画面を出力** を押すか、生成結果の guide-editor.html を開きます。画像を選び、正面を囲み、中央軸、頭頂、接地線を指定します。頭頂はアホ毛や結び目を除いた頭の上です。点は絵が示す身体の位置に置きます。隠れた関節の位置は推定値です。計測点は必要なものだけ選び、横向きも同様に指定して保存します。背面は比較専用です。Blender では **計測点 JSON** を指定し **計測点に合わせる** を押してから生成します。

以下は手作業で書く場合の形式例です。crop は元絵の左上を原点にした x、y、幅、高さです。origin は切り抜き内の中心 x、頭頂 y、接地 y です。marks の座標も切り抜き内です。縦横の単位はピクセルです。

~~~json
{
  "format": "astra-measure-1",
  "views": {
    "front": {"crop": [0, 0, 440, 1040], "origin": [220, 42, 988],
              "marks": {"eye": [240, 118], "shoulder": [287, 211], "knee": [262, 631]}},
    "side": {"crop": [440, 0, 440, 1040], "origin": [218, 42, 988],
             "marks": {"nape": [239, 172], "waist": [213, 325], "knee": [211, 636]}},
    "back": {"crop": [880, 0, 440, 1040], "origin": [220, 42, 988]}
  },
  "adjust": ["head", "shoulders", "legs", "knees", "knee_offset"],
  "threshold": 28
}
~~~

~~~bash
python agent.py atelier --plan-hair --recipe design.json --guide marks.json --fit -o fitted
python agent.py atelier --recipe fitted/recipe.json --guide fitted/guide.json --drawing sheet.png --height 900 --samples 6 --views front side back portrait -o first
~~~

--guide だけなら提案まで、--fit を付けると新規生成に反映します。既に反映済みのレシピを再度合わせる必要はありません。fit.json の誤差は指定した身体の目印と設計上の位置の差を、身長 1,000 として表した値です。実際の輪郭は --drawing を付けて別に測ります。index.html で実際の画像と差分を見て、comparison.json では重なり率（IoU、共通部分の面積を和集合の面積で割った値）と高さ別の差を確認します。髪や装飾も輪郭に含まれます。顔の魅力、衣装の仕立て、質感はこの数値では判断できません。

### 表情と顔のカメラを分ける

設定画に大きな顔のカットがあれば、guide-editor.html で顔のアップの範囲を囲み、あご、鼻、左右の目を含む 6 点以上を記録します。座標は切り抜きの左上が原点です。顔のカットだけでも使えます。手前の目と奥の目の幅が大きく違う透視図では、正投影による照合に誤差が出ます。

- **瞳の中心は検証に残す** を選んだ場合、瞳の中心を調整には使いません。目・眉・口角などがどれだけ動いたか、検証用の点まで近づいたかは fit.json の portrait で確認します。
- **このカットだけ左右の視線を合わせる** を使う場合は虹彩の外縁も指定します。顔を向けた角度、画面上の傾き、位置、倍率を先に合わせ、目元や口元がどれだけ違うかを調べます。視線は照合用の画像でだけ動きます。
- 初回の --fit で保存される guide.json はカメラと視線を固定します。同じ条件で比較するにはそのファイルを次回も指定します。角度の違う顔をそのまま重ねると、形を直してもずれて見えます。
- 近い表情のカットを使い、目尻、眉、あごの位置を closeup-aligned.png で見ます。横顔とまばたきも確認します。画像から横顔の奥行きを一意には決められません。

リポジトリには各人の全身用 -guide.json と顔用 -portrait.json があります。両方を計測画面で記録すると、ひとつのファイルに views と portrait が入ります。顔だけの場合、--fit-outline は使いません。

~~~bash
python astra_modeler/agent.py atelier --recipe examples/atelier/rei.json --guide examples/atelier/rei-portrait.json --fit --plan-hair -o rei-face
python astra_modeler/agent.py atelier --recipe rei-face/recipe.json --guide rei-face/guide.json --drawing examples/atelier/Rei.png --views face quarter profile -o rei-check
~~~

### 目元、眉、口元を別々に合わせる

顔の印象を観察し、残したい特徴を先に言葉にします。例として「眉頭は高く、目尻は下がる。口は閉じて口角が低い」と記録します。髪の設計画で目の端や眉が隠れていないかも見ます。

1. 計測画面で **顔** を選びます。あごと鼻先、両目の目頭・目尻を置きます。左右は本人から見た向きで、正面の画面左が R です。正面は角度を 0° にします。片目の横幅が 32～768 px 程度あると線を読み取りやすくなります。
2. 目頭と目尻の中間で、白目に接する上まぶた・下まぶたを置きます。外側の太いまつ毛まで含めると、目の開きが大きくなります。虹彩外縁は瞳と同じ高さの耳側です。瞳は検証用に残せます。
3. 眉頭・中央・眉尻、両口角、唇の合わせ目、頬、あご線を追加します。閉じた口の上唇と下唇は同じ点です。開いている場合は中央で開口部の上端と下端を指定します。
4. **読み込み・保存** で JSON と設定画を指定し、**原画の目元を読み取って合わせる** を押します。自動読み取りは正面付近の目だけを調べ、既存の点を残します。**眉の太さも推定** は眉が明瞭な場合だけ選びます。斜めの顔、前髪で隠れた眉や細い目は **細部の点** で直接指定できます。
5. 出力の `face-guide.html` で同じ原画を開きます。前回の設計点と手動点、紫の検証点、黄土色の自動点を見比べます。右目・左目・口元を拡大し、点のボタンを選んでクリックするか矢印キーで微調整します。直した点は手動点に変わり、**自動点だけ消す** でも残ります。計測画面に画像は埋め込まれません。
6. 直した JSON を再指定します。元のレシピに対して計測をやり直すか、気になる箇所だけ **合わせる範囲** を変更します。自動点を取り消した場合は通常の **計測点に合わせる** を使うと、同じ線を拾い直さずに済みます。以降は同じカメラのままレンダーして判断します。

**細部の点**　上・下の「内」「外」は目頭から目尻へ 25% と 75% の内縁です。上まつげの一番上は目幅の中間、はねは一番長い束の先端です。光は主ハイライトの中心と画面右端、眉上は眉中央の真上、下唇側は中央から口角へ 60% の開口部下端です。あご先周辺は輪郭上に置きます。計測線が見えない箇所は空けます。

**出力の読み方**　`fit.json` の `portrait.proposal.intervals` は目尻の上がり、眉と目の間隔、口角などを原画の画素単位で示します。差は設計値から原画の値を引いた符号付きです。検証点を含む項目は `uses_holdout`、自動点を含む項目は `uses_sample` で分かります。読み取った点と見送った理由は `trace.json`、各点の座標は `guide.json` にあります。これらは設計上の位置です。最終的な表情はレンダーで見ます。

~~~bash
python agent.py atelier --study-face --recipe design.json --guide marks.json --drawing sheet.png --fit --trace-face -o study
python agent.py atelier --study-face --recipe study/recipe.json --guide corrected.json --fit --face-parts eyebrows lips -o revise
python agent.py atelier --recipe revise/recipe.json --guide revise/guide.json --drawing sheet.png --views face quarter reverse profile --glb --require-pass -o character
~~~

`--study-face` は全身生成とレンダーを省き、体型を固定して顔の提案を保存します。`--trace-face` は任意です。眉も試す場合のみ `--trace-brows` を足します。`--face-parts` はその回だけ効き、指定できる範囲は次のとおりです。ガイドの `portrait.adjust` があれば、その範囲内に絞ります。検証点と輪郭点を除いて 6 点以上が必要です。視線も合わせるなら irises を含めます。

| 範囲 | 印象に効く調整 |
|---|---|
| eyelids | 上下まぶたの配分 lid_balance、丸み lid_curve と lower_curve、頂点の寄り lid_peak と lower_peak、まつげの長さ wing と跳ね上げ wing_lift |
| irises | 目に対する虹彩の寄り iris_inset と高さ iris_level、縦横比 iris_aspect と pupil_aspect、光の位置 glint_x・glint_y と大きさ glint_size |
| eyebrows | 高さ・傾きに加えて長さ brow_span、外側へのずれ brow_offset、太さ brow_weight、眉頭だけの反り brow_hook |
| contour | あごの長さ chin_length と丸み chin_round、鼻先の上下 nose_level と鼻筋 nose_bridge、頬の立体感 face_plane と陰影の柔らかさ softness |
| lips | 口角 smile と開き mouth、開口部の丸み mouth_shape、唇の山 lip_bow、色の強さ lip_tint、頬の blush とそばかす freckles |

鼻の奥行き、眉頭の反り、瞳孔の比率や化粧などは作画意図を見て手で指定します。上下の位置と輪郭に加え、35° と真横で鼻筋・唇・あご先のつながりを見ます。顔の左右は一組の設計を共有します。極端な片眉や片目の表情は生成後のメッシュやシェイプキーで調整してください。

### 正面・横の輪郭で体型を微調整する

設定画から輪郭を切り出した後、縮尺を変えず周囲に余白を加えます。隣の人物は取り込まず、元の範囲からはみ出したモデルも面積に含めます。comparison.json の origin は切り出し枠内、canvas_origin は余白を含む座標です。model_outside_crop_px は余白側に出た面積です。reference_at_edge が true の画像は元の絵が見切れていないか、cropped が true の画像はモデルが外枠に接していないかを確認してから比較します。

直立した三面図で、計測点を合わせた後にさらに整える場合は、上の2行目の新規生成時に `--fit-outline` を指定します。Blender では設定画と計測点を開いて **正面・横の輪郭で微調整** を押します。正面だけでも使えますが、奥行きの調整は側面があるときに限ります。頭部、顔、毛束の設計は固定し、計測点から大きく離れない範囲で首から下の投影を近づけます。背面は調整に使いません。結果は outline.json に記録されます。最終的な一致度はレンダーから作る comparison.json の各方向で確認します。

姿勢違い、腕の重なり、大きな衣装、背景色に近い部分は誤差を生じます。自動調整は選択式です。数値が改善しても表情や自然さが改善したとは限りません。

### 顔の計測点に許容差を付ける

`--study-face` が書き出した計測ファイルを、同じ原画の同じトリミングで開き、カメラの位置・倍率・視線を確認します。`portrait` の中に、次のように `protect` を追加します。下は追加する項目だけです。

~~~json
{"protect":{"confirmed":true,"tolerances_px":{"outer.R":1.2,"outer.L":1.0}}}
~~~

- `camera` が固定されていて、`gaze` が数値または未指定のガイドだけが対象です。右目尻は本人の右です。自動で推定した点は原画を確認して手動で置き直してください。保護した点を移動するには保護を解除します。
- 許容差は原画の指定点と設計上の投影点の直線距離です。前稿との差分ではありません。設定した上限を1点でも超えると、一括フィットでは顔と体型をまとめて元に戻し、輪郭調整とピンによる提案はそれぞれの適用前に止めます。`fit.json` の `portrait.protection`、`outline.json`、`selection.json` を確認します。
- 自分で編集済みのレシピには前の形を推測して戻す機能がありません。`--guide` を付けた生成で `portrait.outside` が出るときは、前のレシピとの差を確認してください。`--require-clean` も使うと出力の確定を止められます。保護の判定に使った検証点は独立した評価から外してください。
- 造形後の手作業やポーズ・表情による変形は計測の対象外です。別の角度からもモデルを確認します。

## 5　画像上のピンで局所修正する

1. first/index.html で画像を選びます。クリックは部位の照会、短いドラッグは移動案です。半径はその画像で指定します。左右対称を有効にすると中心軸の反対側にも反映します。視線に沿う奥行きの修正は別角度から行います。髪内部の構成を変えるときは毛束の設計に戻ります。
2. pins.json を保存します。Blender では同じモデルと撮影時の姿勢に戻して **修正ピン** に指定し、**ピンを生成条件に反映** を使います。CLI では一行目で selection.json を確認します。移動案がある場合にだけ proposal.json ができます。
3. 二行目のように別案を生成します。--against で比較元のフォルダーを指定します。revision.json と画面のつまみで、脚と顔など変更したい場所と保持したい場所の両方を確認します。撮影範囲・解像度の一致、または同一画像・同一計測枠が必要です。照明、姿勢、サンプル数もそろえてください。

~~~bash
python agent.py atelier first/model.blend --pins pins.json --no-render -o edit
python agent.py atelier --recipe edit/proposal.json --guide first/guide.json --drawing sheet.png --height 900 --samples 6 --views front side back portrait --against first --glb --require-pass -o second
python agent.py atelier second/model.blend --pose wave --expression Joy=0.85 --views turn hand portrait -o wave
python agent.py atelier second/model.blend --pose bend --expression Blink=1 --views other side knees quarter low -o bend
~~~

修正は立ち姿で行います。撮影後に形やカメラを変えたときは再撮影します。sculpt は最大 32 層で、1 回の移動は半径の 27.5% までです。影響範囲の身体、服、表情形状、骨を生成時に一緒に移動します。既存ファイルを直接修正する機能ではありません。過去の手作業を残すには、元ファイルのコピーを編集対象としてください。

### 自分のカメラと回転中のフレーム

~~~sh
python agent.py capture turn.blend --camera Orbit --frames 1 9 17 --render -o frames
python agent.py pick turn.blend --pins pins.json -o found
python agent.py atelier turn.blend --pins pins.json --no-render -o checked
~~~

1. 撮影元のシーンを指定し、画素を拾いたいフレームを選びます。カメラを省略すると各フレームのシーンカメラを使います。`--size 1280 720` で撮影サイズを指定できます。シフトと非正方画素を含む透視・平行投影に対応します。パノラマ、ステレオ、部分レンダーは対象外です。
2. `frames/index.html` を開き、必要なら拡大してクリックします。複数フレームを合わせて32点まで選べます。「ピンを保存」で `pins.json` を取得します。左上を [0,0] として画素の中心を通る線を使います。手元に同一条件の画像があるときは `--render` を省略して `frames.json` だけ取得できます。
3. 素早く調べるときは `pick` を使います。監査も必要なら3行目を使います。`selection.json` の `piece` が部品名、`lock` が毛束名、`design_point` が作図位置です。`nearby` は周囲3×3画素の内訳で、`boundary` が真なら隣の部品も確認します。
4. 標準の輪郭用シェルを一時的に除き、Astra の名前付きメッシュを調べます。映像だけからの推定や他のオブジェクトによる遮蔽判定は行いません。被写界深度、後処理、リサイズの影響がある画像には再撮影が必要です。撮影後にカメラや形状が変わると再指定を求めます。

プログラムでは `api.capture_frame(bpy.context, camera="Orbit", frame=9)` の戻り値を `capture` に入れ、`{"format":"astra-pins-2","pins":[{"capture":記録,"at":[324,248]}]}` の形で `api.pick` に渡します。フレーム上の選択は調査専用です。移動量を指定する従来のピンは、基本姿勢の標準カメラで使います。

## 6　よく使う生成条件

| 項目 | 値と用途 |
|---|---|
| quality | game または studio。studio は細分割などで重くなります。 |
| body | height は m。head、torso、legs、shoulders、hips、arms、calves は相対量です。knees は左右の膝の位置、stance は足幅、spread は腕の開きです。slope_offset は首から肩先にかけての傾きで、正の値は肩先を下げます。upper_offset、hip_offset、knee_offset は横から見た前後位置で、正の値は後ろです。 |
| face | 幅と輪郭は width、jaw、cheeks、chin、nose。目元は eyes、spacing、opening、tilt、eye_level、lid_curve、iris、pupil_size、brow、brow_level、brow_arch、lash。頬の色は blush。口元は smile、mouth、mouth_width、mouth_level。上下位置は正で下がります。 |
| hair.style | tail、bob、crop、flow、braids または free。前髪は fringe を sweep、straight、split から選びます。flow では waves が後ろ髪のうねりの強さです。 |
| hair | part は分け目、whorl はつむじの左右位置（各 −1〜1）。lift、rhythm、feather、clearance はそれぞれ根元の立ち上がり、束の強弱、枝分かれ、目の周辺の空き（各 0〜1）。tuck は耳にかける側を none、left、right、both で指定します。左右は本人基準です。手動指定の束はその設計を優先します。 |
| outfit | style は pleated、shorts、tailored、training、sport。sleeve は bare、glove、puff、bolero。tailored はポケット付きのショートパンツで、hem で丈を調整します。bolero の襟は lapel、ブーツの長さは boot で調整します。pleated は trim を piping、uniform、minimal から選べます。wrinkles は胴の布のしわの強さです。training は袖や襟を簡略化します。 |
| finish | stroke は輪郭、occlusion は接触の陰影、shadow は影の濃さ。accents は筆で入れる細部の強さ、fringe_shadow はそのうち前髪の影の強さです。 |
| palette | skin、nail、iris、hair など色ごとの RGB 6 桁。未指定は補完されます。 |
| --views | 全身 front、turn、other、side、back。顔 face、portrait、quarter、reverse、profile、opposite、high、low。髪 crown、nape。部分 chest、knees、boot、hand。 |
| --expression | Rest、Joy、Resolve、Concern は合計 1 以下。Look.L と Look.R も合計 1 以下。Blink は独立して 0〜1。 |

正確な範囲は atelier/settings.py の LIMITS（既定値、最小、最大）と CHOICES で確認できます。設定は JSON のみです。

### 追加の束を設計する

既定髪型に名前の付いた束を追加できます。既存名を使うとその束の制御点を置き換えます。free を使う場合は全体の束を自分で組みます。自動の前髪や後ろ髪は追加されません。頭に沿うベースの面は残ります。以下はボブに 1 束を足す例です。

~~~json
{
  "name": "Aoi",
  "hair": {"style": "bob"},
  "locks": {
    "SideCurl": [[29, -25, 50, 3, 2], [43, -30, 84, 6, 3], [46, -29, 122, 4, 2], [41, -33, 153, 2, 1], [49, -37, 163, 0, 0]]
  },
  "lock_style": {
    "SideCurl": {"rank": "secondary", "zone": "temple", "facing": [0.5, -1, 0], "turn": 12, "tone": 1.04, "detail": 2, "segments": 2}
  }
}
~~~

各点は [左右、奥行き、下方向、半幅、厚み]。正面から見て右が正、奥へ正、頭頂の基準が 42、床が 988 の設計座標です。1 束に 3〜36 点、先端だけ幅と厚みをゼロにします。束名は半角英数字 1〜16 文字、locks は最大 160 束です。rank は primary、secondary、accent。zone は fringe、temple、crown、back、tail、custom。facing は束の表を向ける方向、turn は回転角、tone は明るさ、detail は線や反射の細かさです。独立した束には segments を 0〜4 で指定して変形用の骨を追加できます。weave は 0 で編み込みなし、1〜16 で編み目の数を指定します。既定の結び髪、共有の編み込みや親に従う枝には専用の規則があります。

### 主束と飾り束で骨を共有する

個別に指定した束と上書きは合わせて160本、`segments` の合計は80本までです。`doctor` の `hair_budget.remaining` が残り枠です。幅を誤った場合などには、`error.lock`、1始まりの `point`、0始まりの `index`、`field`、`actual_type`、`budget` を使って直します。自動生成される主束と骨は、設計後に `hair.json` の `budget.regions` で加算します。複数の束が共有する組みひもと結び髪の骨は最初の取付領域で1回だけ数えます。

追加束を主束の途中から先端へ沿わせる場合、`lock_style` の該当する束に `"follow":"Fall7","follow_range":[0.35,1]` を追加します。追従先は同じ設計の `budget.masters` から選びます。`follow_range` を省略すると全長に追従します。独立した追加束にのみ指定でき、専用の骨や追従の連鎖とは併用できません。形は作図したまま、骨の回転を共有します。SVG の正面パスでも `data-follow="Fall7" data-follow-range="0.35 1"` を指定できます。

## 7　書き出した後の確認

audit.json の errors は構造上の問題、review は再確認の候補です。--require-pass は構造上の問題で処理を止めます。検査した姿勢と部品の組み合わせに限るため、すべての動きや布の接触を保証しません。瞳が髪に隠れる割合は視点別に見ます。隠すことが意図されたデザインはそのまま残せます。

GLB にはスキニング、標準7系統と登録した表情、頂点色が入り、--motion または **手振りの動作を含める** で短い Wave が付きます。--shading cel は陰影を含む固定色、pigment は地色です。Blender の視点依存の縁取りやシェーダーは同じ見た目になりません。対象エンジンで頂点色と KHR_materials_unlit が使えることを確認します。ゲームへの採用前に実際の三角形数、ボーン数、画面上の大きさを確認し、必要ならメッシュ削減、UV 展開、物理設定を別途行います。任意の後付けオブジェクトを出力する汎用エクスポーターではありません。

### 身体と衣装を動かして見る

立ち姿 stand の骨を基準に、present は骨盤の傾きに合わせて両脚を解き、両足の高さを保って手を差し出します。wave は片手を上げ、bend は肘と膝を深く曲げる確認用です。--pose-amount は 0〜1 で、指定した姿勢の強さを変えられます。

~~~bash
python agent.py atelier second/model.blend --pose present --pose-amount 0.85 --expression Joy=0.48 --views front turn side back knees -o offer
~~~

- 腰の付け根、足の接地、袖から手首へのつながりを見ます。左右の肘と膝は断面の面積を直立時と比べ、80% 未満、125% 超のときに確認を促します。体積や自然さを保証する値ではありません。
- 各パーツ内の自己交差と、主な衣服・毛先の接触は別の検査です。重ね着、袖口、靴、独自形状を含めて、違うパーツ同士の全組み合わせは調べません。装飾はピンが台座と支持面の両方に触れているかを調べます。
- 新規生成で関節を支える ShoulderArc、ElbowArc、KneeArc は左右各 1 本です。Blender の回転コピー制約で肩・肘・膝の曲げを半分ずつ受け持ちます。GLB の Wave には補助骨の回転も記録します。ゲーム側で別の動きを付ける場合は、補助骨の動きもベイクするか、対応する骨のローカル回転を単位回転から半分まで球面補間します。対応表はスキンの extras.astraHalfRotation にあります。
- **Astra • Brush** は 1024 × 1024 の編集用テクスチャです。額、左右の虹彩、主な毛束、肩や膝、布の張りを部分的に描き込んでいます。毛束の筋と反射は断面に沿い、複数の束が同じ模様を共有します。瞳の色はパレットの iris・iris_top・iris_light で調整できます。片方だけ塗り直す場合は、マテリアルプレビューで片目の Face.L.Eye.Iris または Face.R.Eye.Iris を選び、共通の画像をテクスチャペイントします。ソリッド表示の目は軽い確認用の頂点色で、画像の変更はレンダーで確認します。前髪の影は生成時の位置で固定されるため、揺れ幅の大きな前髪では fringe_shadow を下げます。共有領域があり、全身を個別に塗り分ける UV は別途必要です。GLB は埋め込みテクスチャと頂点色の両方を使います。

### 立体プレビュー

同じフォルダーの model.html は、GLB と毛束の編集画面を含む単独のファイルです。ローカルに保存し、WebGL 2 対応のブラウザで開きます。ドラッグで回転、ホイールで拡大縮小、Shift を押しながらドラッグで平行移動できます。視線とまばたきを同時に試せます。髪をクリックしたら、選択した束の編集リンクから設計画面へ移れます。開いた設計を変更して保存し、そのレシピで再度生成してください。GLB 内の形状は自動更新されません。

## 画面上の名称

| 日本語表示 | 英語表示 |
|---|---|
| Astra アトリエ | Astra Atelier |
| 毛束の設計図を出力 | Write hair plan |
| 別シーンで毛束を設計 | Edit hair in new scene |
| 別シーンに生成 | Build in new scene |
| 設定画の計測画面を出力 | Write guide editor |
| 計測点に合わせる | Fit draft to marks |
| ポーズと接続を検査 | Inspect deformations |
| 設定画（任意） | Reference sheet |
| 前回の出力先（任意） | Compare with folder |
| 確認画像と編集画面を出力 | Render review board |
| ピンを生成条件に反映 | Read pins into draft |
| ゲーム用 GLB を出力 | Export game GLB |
| 正面・横の輪郭で微調整 | Fit body to outlines |
| SVG の毛束を読み込む | Read SVG curves into draft |
| 装飾のSVGを設計に取り込む | Embed SVG in draft |
| 手を差し出す | Present |
