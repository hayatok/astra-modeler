# Astra Modeler 0.3.1　キャラクター造形

設定画から静止フィギュアを作るときに、形を作る工程、絵と照合する工程、修正の確認を分けて進められます。絵の読み取りと採用する案の判断は人や Codex が担当します。出力は通常の Blender メッシュ、マテリアル、頂点カラー、コレクションです。

同梱の「星の配達人」は ImageGen で作った成人のオリジナルキャラクターの設定画を使用しています。モデルはスクリプトで造形し、目や髪、リボン、指を個別の立体として作っています。このひな型は衣装を着せた静止像です。衣装の下に全身の素体はありません。[Astra Surface](SURFACE-ja.md) で別のシーンにリグと表情用シェイプキーを追加できます。UV 展開と布の動力学は含みません。

## 1　まず初稿を開く

Blender 4.3 以降のオブジェクトモードで、3D ビューの **N → Astra → Astra Character** を開きます。新しい空のシーンで **Create Lyra sample** を押すと、全身の初稿を原点に作ります。出力先は Astra の **Output** に設定します。未保存のシーンで既定のまま使うとレポートが一時フォルダに入ります。

- **Select** でモデルを選び、テンキーのピリオドで全身に寄れます。**Solid • Vertex colors** を押すと目、髪、頬の塗り分けを表示します。最終確認には照明を置き、レンダーを使ってください。
- **Check** でその構成に応じた検査を実行します。**Require character checks** を有効にして作成・変更すると、失敗や判定保留の際にシーンを戻します。
- **Load selected** で選んだ部品から親の設定を読み込みます。調整後は **Apply changed controls** を押します。別の候補を採用した場合もいったん読み込み直します。
- **Export saved recipe** で作成条件、検査、変更案、設計上の点を新しいフォルダに保存します。書き出すのは構築時の情報です。手で編集した頂点やマテリアルも残すには別名で .blend を保存してください。
- **New** は新規作成の画面に戻ります。元の形は残ります。ひな型、密度、原点、配色、部品構成を変更したいときは新しい名前で作ります。

### 初稿から試せる二つの例

| やりたいこと | 初稿での操作 |
|---|---|
| 顔と両手を絵に合わせる | **Match drawing → Fit marked points** を押すと、同梱の 29 点を使って提案を作ります。続いて **Shapes, links and candidates → Preview variants** を実行。候補名は **traced** です |
| 髪、衣装、ブーツも調整する | 初稿を開いた直後に **Shapes, links and candidates → Preview variants** を実行します。候補名は **tailored** です |

比較は **Astra Studio → Compare candidates** で表示します。**Return to 3D** で戻り、選んだ案を **Apply verified choice** で採用します。これらの例は同じ初稿から分岐します。別の例を試すときは元の初稿に戻してください。プレビュー後にメッシュや作成条件を変更したら再計算してください。

## 2　Codex とコマンドラインで使う

拡張 ZIP を別途展開し、agent.py のあるフォルダで実行します。スキル版では scripts/astra_modeler です。通常の Python から Blender を別プロセスで呼びます。実行ファイルを PATH または環境変数 BLENDER で指定します。CLI は起動中の Blender の未保存データを参照しません。各コマンドには新しい出力フォルダと未使用の保存名を指定します。

~~~bash
python agent.py character --part figure --name Lyra --quality studio -o starter
python agent.py build --recipe starter/recipe.json --project starter/project.json --require-pass --save start.blend -o base
python agent.py trace start.blend --project demo/character/project.json -o board
python agent.py trace start.blend --project demo/character/project.json --guide demo/character/drawing.json --suggest-views -o fit
python agent.py variants start.blend --project fit/project.json --recipe fit/variants.json -o preview
python agent.py choose start.blend --source preview --id traced --require-pass --save fitted.blend -o accept
python agent.py character fitted.blend --name Lyra -o saved
python agent.py diagnose fitted.blend --project saved/project.json --checks-only -o verify
~~~

board/board.html には原画と初稿の投影位置が入ります。fit/board.html は変更後の位置も重ねます。preview/variants.png には Blender の形状から得た比較画像が入ります。saved/pins.json の positions はワールド座標、owners は対応するメッシュ名です。

調整済みの作例を直接作るには次を実行します。これは人やエージェントが調整した設定を含みます。自動適合だけの例は上の fitted.blend です。

~~~bash
python agent.py build --project demo/character/project.json --recipe demo/character/courier.json --require-pass --save lyra.blend -o build-lyra
python agent.py align lyra.blend --project demo/character/project.json -o alignment
python agent.py reference analyze lyra.blend --project demo/character/project.json -o requests
~~~

## 3　絵の上で目印を指定する

1. 元の図の切り出し範囲と正投影カメラを登録します。画面座標の原点は切り出し範囲の左上です。X は右、Y は下。world の正面からは +X が画面右、+Z が上です。L と R はキャラクター本人にとっての左右です。
2. **Match drawing** に Project JSON を指定し、**Export landmark board** を押します。Files 内の board.html をブラウザで開き、図、部位、点を選び、目標の場所をクリックします。ドラッグで移動し、ホイールか＋と−で拡大します。隠れた指の位置を無理に埋める必要はありません。
3. **目印の JSON を保存** でダウンロードしたファイルを Guide JSON に指定します。**Fit marked points** を実行し、Files の board.html と trace.json で点ごとの誤差や見え方を確認します。コマンドでは --guide にこのファイルを渡します。
4. **Preview variants** と **Apply verified choice** の間に、顔の左右と斜め、手の甲と手のひら、指の重なりを必ず見ます。提案の計算では入力ファイルを書き換えません。すでに合っていて変更案がない場合は proposed が false で、variants.json も作りません。

原画に追加画像を使いたい場合は [共通仕様の第 8 節](MANUAL-ja.md) を参照してください。trace で採用するのは status が accepted、用途が measurement、trust が original または approved で、center と scale または複数の anchors がある図です。自動の外接枠合わせや generated の補助図はこの適合計算から除きます。背景やマスクは目印の計算に使いません。ボードには指定図の画素を含めます。配布時は参照画像の共有範囲を確認してください。

### 別角度の参考画像を選ぶ

**Match drawing → Suggest missing views** を有効にして **Fit marked points** を実行します。CLI では目印を渡すときに --suggest-views を追加します。対象は目印を指定した顔、左手、右手です。髪や衣装など他の部品には **Reference requests → Analyze 3D** を使います。

1. board.html の **別角度の確認と追加図の候補** を開きます。既存の図で確認できそうな点があれば **side を見る** などのボタンで移動できます。同じ箇所が見えたらその図にも点を置き、目印を保存して計算し直します。
2. まだ奥行きが決まらない点には、角度見本と依頼文が出ます。見本は提案形状のメッシュから描いたものです。元絵を優先してください。**Reference requests** の依頼一覧で文をコピーするか、**Pack ZIP with originals** でエージェントに渡す一式をローカルに保存できます。生成・送信は自動では行いません。
3. 次のコマンドの REF_ID を fit/requests.json の reference_requests にある id に置き換えます。--project は目印指定時の原画入りプロジェクトです。fit/project.json は変更案の形状検査に使います。

~~~bash
python agent.py reference pack --project demo/character/project.json --queue fit/requests.json --request REF_ID -o briefing
~~~

trace.json の advice に、既存の図で見直せる点 review、未解決の点 unresolved、角度見本で見えそうな点 visible を記録します。各投影軸と30度以上離れ、目印付近の面が見える候補を優先します。正面と背面だけでは奥行きは決まりません。見え方は推定です。図の間に矛盾があれば対応を、返答が保留中ならその内容を先に確認します。

自作プロジェクトでは character で出力した face、hand_l、hand_r の対象を維持し、必要に応じて views と description を調整します。hands は両手をまとめて扱う編集用のグループです。依頼には部品の coverage、isolate、対象の図の scope、coverage.parts、allow_isolation、limit が反映されます。--ids で参照図を絞った場合、依頼には選択した対象図だけを含めます。ZIP には対応する原画ファイル全体が入るので、他の欄やメタデータの扱いを確認してください。

### エージェントが直接書く入力

~~~json
{
  "marks": {
    "face": {
      "Face.R.Eye.Iris": [324,408],
      "Face.L.Eye.Iris": [470,397],
      "Face.Lip": [406,512]
    },
    "front": {
      "Hand.L.Thumb.Tip": [340.5,486.7],
      "Hand.L.Wrist": [330.5,435]
    }
  },
  "face": {"adjust": ["eye_height","gaze","mouth_height"]},
  "hands": {"wrist_limit": 0.16, "resize": true, "size_limit": 0.08}
}
~~~

- キーはプロジェクトの図の ID と trace.json の views 内の点名です。位置を測るときはボードで指定するか元画像の画素を使います。表示用に縮小したスクリーンショットの座標はそのまま渡せません。
- stamp はボードから書き出すと付与されます。作成条件、画像、カメラ、対象ビューが変わると古いボードを拒否します。--ids で絞った場合は同じ ID 群を指定してください。エージェントが新規に入力を作るときも、対応する guide.json の stamp を残すと取り違えを検出できます。
- 使える顔の点は Face.Chin、JawL/R、Nose、Lip、SmileL/R、Face.L.Eye と Face.R.Eye の各 Inner、Outer、Iris、Brow、Upper、Lower です。手は Hand.L と Hand.R の各 Thumb、Index、Middle、Ring、Little の .Tip、全身モデルでは Wrist も指定できます。
- adjust は動かす変数を絞ります。既定は eyes、openness、eye_height、spacing、tilt、brow、smile、lip、mouth_height、jaw、width、nose、gaze。figure と portrait のみ head_turn も明示できます。regularity は元の形を残す強さで、既定値は顔 0.004、手 0.018 です。大きくすると変更を控えます。
- 手は投影上で指と手首を同時に合わせます。figure の trace では手首の可動幅は既定で各軸 0.19 です。固定時は wrist_limit を 0 にし、Wrist の指定を外します。
- errors.geometry の depth_ambiguous は奥行きが一意に決まらず、unstable_angles は角度差が小さく不安定です。multi_view は方向の条件を満たしたことだけを示します。conflicts には、2 図の視線の最短距離が両図の許容幅を足した値を超える点を記録します。図ごとの tolerance は既定で 4 ピクセルです。図同士が矛盾したら位置やカメラを見直し、ポーズが違う場合は一方の目印を外します。
- before_rms_px と after_rms_px は指定点ごとの二次元距離の二乗平均平方根です。worsened には悪化した点の数を記録します。適合には図の拡大率を考慮し、表示誤差は各図のピクセル単位で集計します。合わせた点の誤差だけでは他の場所や裏側の精度は判断できません。

## 4　形を作るレシピ

最初は character コマンドが書き出す recipe.json を編集すると便利です。character 配列の次に、共通の shapes、steps が順に実行されます。1 つの例を示します。

~~~json
{
  "character": [
    {
      "name": "Noa",
      "part": "portrait",
      "quality": "studio",
      "style": "frost",
      "origin": [0,0,0],
      "face": {"eyes": 1.01, "smile": 0.54, "gaze": [-0.3,0.1]},
      "hair": {"style": "bob", "wave": 0.64, "stars": false},
      "outfit": {"head_turn": [2,-4,12], "drape": true}
    }
  ]
}
~~~

| part | 内容と原点 |
|---|---|
| figure | ブーツから髪先までの全身。靴底付近が Z=0、顔の基準点が Z=8.9。全高は約 10 |
| portrait | 上半身、衣装、頭髪。顔の基準点が原点 |
| head、face、hair | 頭部、顔のみ、髪のみ。いずれも顔の基準点が原点 |
| hand、hands | 手首が基準。両手の場合は左右に 0.41 ずつ離します |
| lock | 指定した曲線に沿う毛束 |
| skirt | ウエストが基準。裏地、裾飾り、折り目を別々に調整できます |
| sleeve | 肩からカフスに向かう袖。任意の通過点を指定できます |

name は 1〜22 字、UTF-8 で 25 バイト以内の文字・数字・下線・ハイフンです。CLI の character は figure が既定です。JSON では part を省略すると head になるため明記してください。quality は draft または studio。作り直しが必要な変更では、先に軽い draft で形を探し、別名で studio を作ります。

- origin は原点、rotate は XYZ の度数、scale は 0.01〜100 の一様倍率です。style は配色で courier、dawn、frost の 3 種類です。palette に {"hair":"#40315C","jacket":"294C53"} のように sRGB の 6 桁を指定できます。頂点色の属性名は Astra.tint です。
- face は顔の幅 width、あご jaw、鼻 nose、目の大きさ eyes、間隔 spacing、開き openness、傾き tilt、目と口の高さ eye_height と mouth_height、唇の幅 lip、眉 brow、笑み smile、頬 blush、視線 gaze、耳飾り earrings に対応します。gaze は [横,縦] で各 −1〜1。smile と brow も −1〜1。look は star と clear から選びます。
- outfit.head_turn は [上下,傾き,左右] の度数で、絶対値の上限は順に 17、15、32 です。顔を回し、首と長い毛束の動きを徐々に弱めます。リボンの有無は bow、倍率は bow_scale、全身のポーチは bag で指定します。
- hair.style は long と bob。length は long で 1.45〜4.4、bob で 0.54〜1.38。wave、width、part、bangs、sweep、shine、tuft、stars を指定できます。guides は追加の毛束の配列です。長さを省略して髪型を変更すると新しい型の既定長を使います。
- lock.path は [x,y,z,半幅] を 2〜128 個。端の半幅を 0 にすると先細りします。grooves は 1〜16。twist は度数または通過点と同じ個数の度数列です。単体の sleeve.path は [x,y,z] を 2〜40 個。Blender では開いたポリまたはベジェ曲線をアクティブにして **Use active curve** を選べます。
- skirt は style が knife、box、soft。folds は 6〜36。長さ length、ウエスト半径 waist、裾半径 hem、厚み方向の倍率 depth、折り目の深さ pleat、ひねり twist、うねり lift、裏地の有無 lining、隙間 clearance、金線 trim、レース lace を指定できます。sleeve は style が bishop と fitted、ほかに puff、gathers、radius、twist です。
- outfit.drape は標準で有効です。髪と衣装の組み合わせを作り、断面変形と首の回転を適用してから、主な巻き毛を衣装表面の手前または奥に沿わせます。hair_gap はローカル奥行きの目安で 0.005〜0.15。すべての頂点の最短距離を保証する値ではありません。変更後は hair_clear と全身の見え方を確認します。

### 既存の組み立てを変更する

~~~json
{"character":[{"name":"Lyra","update":true,"face":{"smile":0.2},"hands":{"L":{"pose":"grace"}}}]}
~~~

update は指定された項目を保存済みの作成条件に重ねます。部品名、個数、原点などを維持し、変化したメッシュのデータのみを差し替えます。衣装に合わせて髪や袖が動く場合があります。手編集を検出した部品が変更対象であれば中止します。親子関係、モディファイア、シェイプキー、頂点グループ、共有メッシュなども再構築の対象外です。表情だけを変えるときに、変更不要な別の部品は再作成しません。

構成が変わる操作や、初期条件へ巻き戻す必要のある場合は、書き出した recipe.json に別名を付けて新たに build してください。独自の手編集を残すには元ファイルを保管して、必要な部分だけ手動で移します。

## 5　手を動かす

手のひらと指の間は頂点を共有します。爪は細分化後の指先に沿う個別メッシュです。単体の hand は side に L または R、両手と全身の hands は共通値と L、R の上書きを指定できます。

- pose は relaxed、open、point、grace、cup。curl は親指、人差し指、中指、薬指、小指の順に 0〜1 の曲げ量を 5 つ指定します。Blender では各手の **Custom** から各指を変更できます。JSON で両方を指定すると curl が優先され、更新時に pose だけ変えると新しいプリセットに戻ります。
- spread は 0.19〜1.5、親指の opposition は 0〜1、turn は手首まわりの XYZ 角度、size は 0.78〜1.22。nails は爪の有無、nail_size は 0.66〜1.12 です。
- figure の wrist は [X,Y,Z] の組み立て座標です。両側とも X を正で与え、R は自動で反転します。X は 1.05〜1.62、Y は −0.42〜0.44、Z は 5.42〜5.98。袖口が追従します。fingertips の目標座標は左右とも実際のワールド座標を指定します。

~~~bash
python agent.py fingertips start.blend --name Lyra --guide demo/character/fingertips.json -o finger-fit
python agent.py variants start.blend --project starter/project.json --recipe finger-fit/variants.json -o poses
python agent.py choose start.blend --source poses --id pose --require-pass --save posed.blend -o pose-result
~~~

部分的な指定もできます。次は左手の 2 指を正面から見た位置に寄せ、奥行きは未指定にする例です。

~~~json
{"L":{"Index":[1.397,null,5.086],"Middle":[1.443,null,4.924]},"rotation_limit":30}
~~~

指名は Thumb、Index、Middle、Ring、Little です。Wrist は figure で wrist_limit を明示して可動にする場合に追加します。rotation_limit は元からの各軸の角度差、resize は倍率の調整許可、size_limit は倍率の変化幅です。fit.json の before_rms と after_rms は指定した指先の座標成分単位の二乗平均平方根です。手首と未指定軸は集計外です。可動範囲や正則化があるため完全一致しないことがあります。

## 6　大きな輪郭から局所的な補修へ

キャラクターの profiles は部品をまとめて変形します。例ではブーツとタイツの断面を左右同時に変えます。

~~~json
{"character":[{"name":"Lyra","update":true,"profiles":[
  {"match":["Boot.*","Tights.L","Tights.R"],"bilateral":true,"pivot":[0.764,0],
   "rows":[[0,1.05,1.20,-0.04,0.07,0],[1.3,1.08,1.11,-0.06,0.04,1.32],[4.15,1,1,0,0,4.15]]}
]}]}
~~~

各行は [元の高さ,幅倍率,奥行き倍率,横の移動,奥の移動,新しい高さ]。高さは両方とも昇順にします。組み立てのローカル座標で、名前から Lyra. を除いたパターンを使います。bilateral は変形する部分が左右に分かれた部品向けです。配列は指定順に作用し、更新時は丸ごと置き換えます。元の指定も残すには先に character で取り出してください。

### ほかのモデルにも使える操作

steps はワールド座標です。各操作を一つずつプレビューできます。次の名前は説明用で、手元の inventory の名前に合わせます。

~~~json
{"steps":[
  {"targets":"Head","sculpt":{"radius":[0.18,0.14,0.22],"mirror":"x",
    "pins":[{"at":[0.16,-0.32,0.05],"move":[0.01,-0.018,0]},{"at":[0,-0.35,0.02],"fixed":true}]}},
  {"targets":"Boot.*","profile":{"rows":[[0,1,1.08,0,0,0],[1,1,1,0,0,1]]}},
  {"targets":"Misplaced.Nail.*","links":false,"reflect":{"axis":"x","plane":0}},
  {"targets":"Misplaced.Nail.*","links":false,"seat":{"supports":"Hand.R","max_distance":0.03,"embed":0.001}}
]}
~~~

- sculpt は指定点の変位を滑らかに補間します。各点には to、move、fixed のいずれか一つを指定します。mirror は x、y、z から選び、片側だけを入力します。limit は最大移動量、stretch は辺長の変化を抑える上限です。元から遠い部分は動かしません。
- profile は指定メッシュに断面変形をかけます。sculpt と profile は共通の links や followers と組み合わせられます。
- reflect は平面で反転し、面の向きも直します。axis の代わりに normal で傾いた平面を指定できます。seat は既に接触している部品をそのままにして、離れた部品を指定した支持面に近づけます。最大距離は食い込み量を含みます。この二つの操作では対象を明示します。
- steps や Blender の編集モードで既存メッシュを変えると、作成レシピと一致しなくなる場合があります。以後同じ部品を update したい場合は、組み立ての設定や profiles を優先します。

## 7　検査結果の読み方

| 検査 | 判断できること | 限界 |
|---|---|---|
| pairs | 指定した平面の両側に count 個ずつあるか。tolerance 指定時は外接枠中心を反転して一対一で照合 | 平面をまたぐ物体は判定保留になり得ます。形全体の一致は検査しません |
| mounts | 各対象が一つの支持部品に接触し、支持側の個数指定も満たすか | 指一本ずつの所属や爪の向きには目視も必要です |
| layers | 指定断面の各半直線で、内側の最外面と外側の最内面が正しい順序で並ぶか | 通らない方向、サンプル間は保証できません。apart も併用します |
| assembly | 共有頂点や三角形の交差でつながるグループが count 個か。単一オブジェクト内の孤立した島も扱います | 一体化、強度、3D プリント適性の証明には使えません。検査上限に達すると判定保留です |

~~~json
{"checks":[
  {"id":"balance","kind":"pairs","target":"Lyra.Hand.*.Nail.*","count":5},
  {"id":"support","kind":"mounts","target":"Lyra.Hand.*.Nail.*","supports":"Lyra.Hand.*.Skin","count":5},
  {"id":"hem","kind":"layers","inner":"Lyra.Skirt.Lining","outer":"Lyra.Skirt.Shell",
   "levels":[4.3,4.8,5.2,5.8,6.2],"rays":240,"minimum":0.018},
  {"id":"body","kind":"assembly","target":"Lyra.*","count":1}
]}
~~~

カメラや検査は作成条件から生成します。頭の向き、全体の座標、スカートの長さなどを変えた場合は採用後に character コマンドで project.json を再作成し、必要な参照図や独自のチェックを引き継ぎます。--require-pass は指定プロジェクトの全検査が pass のときだけ保存を許可します。

## 8　うまくいかないとき

- **入力が違うと表示される**。比較後に部品を移動、再作成、改名した場合は、保存し直したファイルからボードやプレビューを新規作成します。--ids を使った場合は対象図も揃えます。
- **画面が白い、髪が一色**。Solid 表示の頂点色、またはマテリアルプレビューを選びます。CLI で生成した .blend は照明なしで開ける確認用データです。レンダリングではカメラと照明を用意してください。
- **結果が不自然**。指の対応やキャラクターの左右を確認し、絵で見えない目印を外します。髪が袖に重なった場合は毛束のカーブ、head_turn、hair_gap を少しずつ変えて斜めと背面も確認します。
- **保存できない**。保存名の重複、既存部品の改変、判定保留の項目を確認します。検査の details に対象名や欠測数があります。見落としやすい点は [共通仕様](MANUAL-ja.md) も参照してください。
