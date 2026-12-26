# Astra Modeler 0.6.0 仕様と実例

まず [5 分の作例](QUICKSTART.md) を試してください。この文書は Blender 上の操作と CLI が共有する入力・出力を説明します。コマンド例は配布拡張の展開先で実行します。Codex スキルを展開した場合、同じファイルが scripts/astra_modeler にあります。

0.3 の全身・顔・髪・手・衣装の作成、目印の入力、左右と衣装の検査、既存メッシュの補修は [キャラクター造形](CHARACTER-ja.md) を参照してください。

顔の法線、衣装の断面、追加図の依頼、リグとアニメーションは [Astra Surface](SURFACE-ja.md) を参照してください。

## 1　ファイルと作業の流れ

| 必要なこと | コマンド | 最初に見るもの |
|---|---|---|
| 法線・三面図などの資料依頼 | reference blueprint | requests.json |
| 断面・顔の補正案 | surface | report.json、normals.png、部位ごとの CSV、候補または資料依頼 |
| 別シーンに質感・骨・動きを追加 | finish | 保存した Blender ファイルと指定したカメラの PNG |
| キャラクターのひな型・保存した設定の取り出し | character | recipe.json、project.json、variants.json、保存済みの場合は pins.json |
| 設定画上の目や指先の位置を指定 | trace | board.html、trace.json、形状案があれば variants.json、--suggest-views で requests.json |
| ワールド座標の指先を目標に調整 | fingertips | fit.json、variants.json |
| 部品名、コレクション、モディファイアの把握 | inventory | inventory.json |
| 設定画を使った形の評価 | align | 各 ID の .match.png、alignment.json、対応点があれば landmarks.json |
| 交差、取り付け、遮り、メッシュ品質の検査 | diagnose | diagnostics.json の failed、uncertain、scan.complete |
| 部品の多方向確認と資料の提案 | review | index.png、各部品の review.png、review.json |
| 追加画像の相談と登録 | reference analyze / init / regions / add / panel / accept / reject / check / pack / retry | requests.json、領域案、依頼 ZIP または新しい project.json |
| 曲線、断面、面から新規に作る | build | model.png、result.json |
| 既存メッシュの連動編集 | transform | result.json の changes、checks |
| 独立した案を見比べる | variants | variants.png、variants.json |
| 選んだ案を再現する | choose | result.json と保存した .blend |
| 画像上の点で編集する | observe / pick / edit / compare | 単独視点の画像、selection.png、comparison.png |

~~~bash
python agent.py inventory actor.blend -o names
python agent.py diagnose actor.blend --project project.json -o audit
python agent.py review actor.blend --project project.json -o parts
python agent.py align actor.blend --project project.json -o before
python agent.py variants actor.blend --project project.json --recipe variants.json -o options
python agent.py choose actor.blend --source options --id narrow --require-pass --save actor-02.blend -o chosen
python agent.py align actor-02.blend --project project.json --lock before/alignment.json -o after
~~~

- CLI は Blender を初期状態から起動し、埋め込みスクリプトの自動実行を無効にします。ローカルの信頼できるファイルを使用してください。実行中の Blender の未保存状態は反映されません。
- コマンドの標準出力は JSON です。パスには空白・日本語を使えます。文字コードは UTF-8。通常は標準 Python 3 と Blender 4.3 以降で実行でき、拡張のために pip パッケージを入れる必要はありません。
- 出力フォルダは毎回新しく指定します。build、transform、choose、edit は --save があるときに新しい .blend を保存します。出力フォルダの内部は保存先にできません。相対参照のある素材は別名保存後にも開けるか確認します。ベースメッシュの編集と新規作成はまとめて取り消せます。
- diagnose の実行成功は検査結果の合格を意味しません。failed と uncertain の中身を確認します。--require-pass は build、transform、choose で、登録した検査が 1 件以上あり、すべて pass のときだけ保存を許可します。自動走査の全接触を禁止する機能ではありません。
- 大規模なモデルのレンダリングや交差検査は時間がかかります。--objects や --parts、--checks-only、review の views、modes、size で絞ります。画面操作中は同期処理の完了を待ちます。長い仕事はコピーを CLI で扱うと作業を並行できます。

## 2　プロジェクト

最小のプロジェクトは空の JSON オブジェクトです。多くのコマンドは --project を省いても実行できます。プロジェクト ID、部品 ID、画像 ID、検査 ID、候補 ID には英数字で始まる 63 文字以内の英数字・ハイフン・下線を使います。Windows の予約名や大文字小文字だけが違う ID は使えません。物体名やラベルは日本語でも構いません。

次は耳飾りを例にした設定です。実物の名前は inventory.json に合わせてください。

~~~json
{
  "format": "astra-project-1",
  "subject": "配達人",
  "language": "ja",
  "description": "髪は濃紺。耳飾りは金色の枠と青い石。",
  "parts": {
    "gem": {"objects": "Blue stone", "label": "左の石", "priority": 5},
    "setting": {"objects": ["Gold frame", "Hook"], "label": "耳飾りの枠"},
    "earring": {
      "objects": ["@gem", "@setting"],
      "label": "左耳のしずく形の飾り",
      "description": "金具と石のつなぎ方を見せる。",
      "isolate": true,
      "views": ["front", "back", {"yaw": 135, "pitch": 20}]
    }
  },
  "checks": [
    {"id": "seat", "kind": "touch", "a": "@gem", "b": "Gold frame"},
    {"id": "read", "kind": "visible", "target": "@gem", "view": "front", "minimum": 0.65}
  ],
  "review": [{"id": "earring", "objects": "@earring", "views": ["front","right","back","iso"]}],
  "coverage": {"parts": ["earring"], "limit": 2, "samples": 1400, "target": 0.85},
  "features": {"stone_count": 1}
}
~~~

参照パスは project.json があるフォルダを基準にします。メッシュを指定するセレクターは以下の通りです。

| 書式 | 解決方法 |
|---|---|
| Gold frame | 名前を完全一致で検索 |
| Ribbon * または Hair ? | 完全一致する物体がなければパターン検索 |
| =@star | 特殊文字を含めて @star という物体を検索 |
| #Dress | Dress コレクションとその子の表示メッシュ |
| @earring | parts 内の部品を再帰展開 |
| 配列 | 合併して重複を除去。部分的にしか一致しない編集は停止 |

対象は現在のビューレイヤーにあり、表示されている実体のメッシュです。カーブやインスタンスは必要なものをコピーしてメッシュ化します。Object Mode で作業します。未制作の部品は optional を true にすると資料計画で制作前として扱えます。optional は編集の部分失敗を無視する指定にはなりません。

## 3　画像・投影・差分

上を +Z、正面カメラの位置を −Y とした正投影です。正面から見て右が +X。yaw は front が 0 度、right が 90 度、back が 180 度です。pitch は上から見下ろすと正です。方向は front、back、right、left、top、bottom、iso、rear、high、low または {"yaw": 35, "pitch": 12, "roll": 0}。画像依頼では roll は 0 にします。

~~~json
{
  "id": "front",
  "image": "design.png",
  "view": "front",
  "crop": [100, 20, 640, 960],
  "center": [0, 0, 4.5],
  "scale": 100,
  "background": "white",
  "threshold": 240,
  "components": "largest",
  "tolerance": 4,
  "landmarks": [
    {"label":"brooch", "object":"Cabochon", "pixel":[341.5,380.5]}
  ]
}
~~~

この例を references 配列に入れます。画像内の座標は左上が原点で右と下が正。crop は元の画像の左上 X、Y と幅・高さです。pixel と edges の矩形は指定した範囲の左上からの座標です。最初の画素中心は [0.5,0.5]。scale は 1 ワールド単位当たりのピクセル数。center は画像中心に映る XYZ です。画像の一部に対応する部品だけを比べる場合は scope に部品 ID を @ なしで列挙します。align はその部品だけを投影するため、周囲の遮りも検証するには visible を併用します。

**カメラの決め方**

- fixed では center と scale を指定します。複数の修正案を評価するときに適しています。
- anchors では異なる投影位置を持つ 2 点以上の対応から、指定した向きの倍率と平行移動を最小二乗で求めます。各点は point と pixel、または object と pixel の組です。object は評価後の外接箱の中心を使い、vertex を与えるとその頂点番号を参照します。anchors と center / scale は併用できません。anchors と評価用の landmarks には原則として別の点を使います。
- bounds は設定がないときの仮合わせです。画像とモデルの大きさに合わせ直すので、移動・拡縮を比べるときは最初の alignment.json を --lock で再利用します。比較前後で画像、範囲、向き、基準の定義が変わったら新しく測ります。variants の align でもベースラインを固定します。

**輪郭と目印の読み方**

- .match.png は原図、簡易投影、輪郭、面積差です。.areas.png の橙は原図にだけある部分、青はモデルにだけある部分です。IoU は塗りの共通部分を和集合で割った値です。contour.f1 は指定したピクセル誤差内で相互に近い輪郭の適合率と再現率の調和平均です。
- 背景の推定は auto、white、black、alpha または RGB の 3 値で指定します。白背景では RGB の最小値が threshold 未満の画素を対象にします。components は largest が最大の 4 連結成分、all は小物を含む全成分です。mask は入力画像または比較範囲と同寸の白黒画像で対象を白にします。画像の元ファイルは変更しません。
- edges を true または [x,y,w,h] にすると内部の線の一致も測ります。色、影、模様に影響されるため補助値として使います。写真やパースの強い絵はカメラ差を形の誤差として測りやすいので、数値を過信しないでください。
- delta_px はモデルから目標への右・下方向の差です。world_delta_in_plane は画像面上の移動だけを返します。奥行きを 1 枚から決めることはできません。
- 同じ物体や同じ頂点を示す同じ label を複数の図に設定すると、landmarks.json に 3D での移動量が出ます。許容誤差で重み付けした最小二乗法を使います。正面と背面だけなら depth_ambiguous、角度が近過ぎれば unstable_angles、図ごとの残差が許容値を超すと inconsistent になります。異なる対象や同じ図に重複するラベルも分けて報告します。
- resolved で単一物体の中心が対象の場合は preview_recipe を個別に提示します。これは links をオフにした移動案です。必要な追従先を確認してから variants で試します。補助生成画像だけなら generated_only とし、自動適用用のレシピは出しません。元資料があればその目印を優先します。毎回仮合わせした図では正しい基準が得られないため、先にカメラを確定します。

静止画像は PNG、JPEG、WebP、BMP、TIFF に対応します。ファイルは 100 MiB 以下、各辺 8〜16,384 px、全体で 2,400 万画素以下。1 回の比較範囲は各辺 4,096 px 以下、600 万画素以下です。

## 4　検査と部品シート

diagnose は評価後のメッシュを調べます。自動走査では境界辺・3 面以上が共有する辺・巻き順の不一致・極小の三角形を集計します。外接箱が重なる候補から、三角形が交差する物体の組も報告します。--max-pairs は既定 30,000、上限 100,000 です。上限で打ち切った場合は complete が false になり、未調査の物体を浮きと誤認しないよう isolated を出しません。

組み立てのための重なりはあり得ます。isolated は面交差の相手が見つからない物体です。意図的な隙間、完全に内包されたシェル、接線状の面でもこの結果が出ます。交差した三角形ペアの数は貫通箇所の数とは異なります。物体ごとの意味を与えるには checks を使います。

| kind | どう指定するか | 判定の意味 |
|---|---|---|
| apart | a、b、必要なら tolerance | 両グループ間で表面の交差がないこと。正の許容距離では隙間も確認 |
| touch | a、b、tolerance、require | a の各物体が b のどれかに接することが既定。all は全組、any はどれか 1 組 |
| center | a、b、axes、tolerance | ワールド軸に沿う両外接箱の中心間距離。axes が xy なら高さを除く |
| self | target、limit | 同じメッシュ内で頂点を共有しない三角形同士の交差。limit は 1 物体の三角形数。既定 30,000。超えたものは skipped |
| visible | target、view、minimum | 指定方向で部品だけの投影に対して最前面に見える画素割合 |
| angles | target、views、minimum、floor | 複数方向を均等に扱った平均が minimum 以上、かつ最低の視点でも floor 以上 |

- apart と touch の距離判定は、外接箱間の距離を下界、頂点と面の最近距離を上界として使います。境界を確定できなければ uncertain です。三角形の交差検査だけでは、立体の内外や布の厚みの正しさは保証できません。
- visible、angles は size または center と scale と width・height を指定できます。視野外や画素未満で測れない場合は uncertain。画像上で見える対象は全画素中心で測ります。occluders は最前面の遮蔽物、blocking_layers はさらに奥で重なる物体を最大 4,096 点のサンプルで調べたものです。後者は物体ごとに重複を数えるため、割合の合計が 100% を超えます。透明材質も不透明として扱います。
- 角度の例は {"kind":"angles","id":"ear","target":"@gem","views":["front",{"yaw":30},"right"],"minimum":0.6,"floor":0.2} です。正面さえ通ればよい、といった評価の偏りを避けられます。
- review の各要素は id、objects、views、modes、size、padding、minimum、label を受け取ります。modes には assembly、isolate、clay、normals、visibility、highlight があります。visibility では緑が見える部分、橙が遮られた部分です。部品の角度間で縮尺を共有します。--objects を使うと指定グループに絞れます。多数の部品では review を明示してください。省略時は先頭 12 部品までが自動対象です。
- 画像は頂点色または簡易的なマテリアル色と診断用の陰影を使います。ノード全体、テクスチャ、透明度、実際のシーン照明は再現しません。仕上げは別途 Cycles などで確認してください。

## 5　断面と曲線で形を作る

build は .blend を省略すると空のシーンから始めます。引数に元の .blend を置くと、既存のモデルに追加します。すべてワールド座標です。steps は形の内部では補間分割数、レシピ直下では順に実行する編集の配列です。

~~~json
{
  "shapes": [
    {
      "name": "Lock",
      "kind": "strand",
      "path": [[0,0,1],[0.2,-0.04,0.7],[0.14,0.1,0.26]],
      "radius": 0.09,
      "twist": 32,
      "color": "484B7C",
      "branches": [
        {"name":"Fine lock","at":0.45,"path":[[0.31,0.05,0.5],[0.35,0.1,0.33]],"radius":0.026}
      ]
    },
    {
      "name": "Cloth",
      "kind": "pleat",
      "path": [[0,0,0,0.4,0.33],[0,0,-0.8,0.82,0.65]],
      "pleats": {"count":12,"profile":"soft","envelope":[0.01,0.04,0.067]},
      "thickness": 0.008,
      "color": "22667B"
    }
  ]
}
~~~

| 形 | 主な入力 |
|---|---|
| sweep | path に沿って断面を平行移動し、向きの急変を抑える。closed で閉じた輪にする |
| strand | 扁平な毛束。XYZ のみの制御点では先端を自動的に絞る。branches で枝を分ける |
| loft | 高さ順の水平断面を結ぶ。対応する点数をそろえた複数の XYZ 閉曲線 rings も可 |
| pleat | 高さ、半径、折り数を指定したひだ。profile は soft、box、knife。envelope は始点から終点までの深さの列 |
| patch | 格子状の XYZ を grid に渡す。列方向と行方向の外積が表の向き |
| layer | source に 1 個の実メッシュを指定し、offset だけ頂点法線に沿って離した三角形の層を作る |
| seam | XYZ の列に沿って pitch 間隔で糸を生成。radius は半径、gap は縫い目の隙間の比率。1 物体内に独立した糸のメッシュが並ぶ |

**形の制御**

- path の制御点は [x,y,z]、[x,y,z,半径]、[x,y,z,横半径,奥行半径] または最後にねじり角度を加えた 6 数です。別指定の radius、断面分割数 sides、初期軸 axis、全体のねじり twist、端面 caps、interpolation に smooth または linear を使えます。ループを作るときは最初の点を末尾に重複させません。閉曲線の総ねじりは 360 度の整数倍です。
- profile は ellipse、superellipse、または断面内 XY の列です。superellipse では power を 1 より小さくすると角が張ります。branches の at は補間後のサンプル番号に対する 0〜1 の位置です。
- thickness は面から内側へ肉厚を持たせ、開いた縁をふさぎます。急曲率や狭い部分では自己交差が起き得ます。ひだの付け根で厚みを減らす、envelope を浅くする、self で再確認する、という順に試してください。
- sweep、strand、seam、patch の conform は {"target":"Body","offset":0.01,"direction":[0,1,0],"max_distance":0.4} のように使います。指定した向きへの投影、または direction がなければ最近面に合わせます。曲線は中心線、patch は各頂点を投影します。許容距離内に投影先がないと停止します。
- 色は 6 桁の sRGB、roughness と metallic は 0〜1。grain に {"pattern":"pebbled","scale":22,"strength":0.56,"distance":0.009} を指定すると細かな凹凸をシェーダーで表現します。pattern は noise も選べます。既存のマテリアル名を material に指定する場合は色や表面パラメーターを併記しません。
- 生成物はローカルの編集可能なメッシュで、生成時の入力をカスタムプロパティ astra_recipe に記録します。カーブとの常時同期はありません。1 形状あたり 120 万頂点、1 レシピの追加分に 200 万頂点の上限があります。
- [同梱作例](demo/start.json) の Mount、Compass、Skirt、Accent を見ると、断面・分岐・布を組み合わせる例が分かります。


## 6　部品を連動させる

transform のレシピでは steps を上から順に実行します。1 ステップでは targets に選んだメッシュが駆動側です。複数をまとめて動かすときの pivot は全体の外接箱中心が既定です。拡縮、XYZ オイラー角による回転（度）、平行移動の順です。オブジェクトの行列や原点を残して、頂点の座標を変えます。

~~~json
{
  "steps": [
    {
      "targets": "Left lock",
      "pivot": [0, 0, 1.24],
      "move": [0.046, 0.028, 0],
      "rotate": [0, -8, 0],
      "region": {"center":[0.3, -0.1, 1.32], "radius":[0.23, 0.42, 0.57], "hardness":0.18},
      "followers": [
        {"targets":"Gold thread", "mode":"surface", "max_distance":0.03},
        {"targets":"Pin", "mode":"rigid", "max_distance":0.12},
        {"targets":"Right lock", "mode":"mirror", "axis":"x", "plane":0}
      ]
    },
    {"targets":"Blue stone", "align_to":"Gold frame", "axes":"xy"}
  ]
}
~~~

- region を省略すると全体、半径を 1 個にすると球、3 個にすると楕円体になります。hardness は完全に効かせる中心域の割合です。箱の場合は {"bounds":[[最小X,最小Y,最小Z],[最大X,最大Y,最大Z]],"feather":0.1} にします。外側に向かって効果が滑らかに弱まります。
- align_to は対象と目標の外接箱中心を指定軸だけ一致させます。move を併記すると追加で平行移動します。中心が一致しても取り付いていない場合があるため、touch で確認してください。
- 複数ステップで共有したい関係は project.json の links 配列に入れます。上例の各 followers 要素に "source":"Left lock" を加えます。特定ステップで共有関係を使わない場合は "links":false を設定します。そのステップの followers は引き続き有効です。

| mode | 追従の意味 |
|---|---|
| surface | 各頂点の変形前の最近面を探し、その面内の位置と局所方向のずれを変形後に再現。刺繍や縁取り向き |
| rigid | 頂点群の平均位置で同じ計算をし、飾り全体の形を保って回転・移動 |
| translate | 取り付け点の移動量だけを使う。向きを保ちたいパーツ向き |
| field | 同じワールド座標の変形を再利用。房と飾り糸、多層の裾など |
| mirror | 指定した axis と plane の鏡面の対側に変形を適用。左右の毛束など |

strength は 0〜1 です。surface、rigid、translate は max_distance を指定すると、遠い面に誤って追従することを防げます。field と mirror は直接指定した駆動側からだけ出せます。1 ステップ内で同じ物体を二度動かす関係や循環は停止します。最後に実際に動いた頂点の数と最大移動量、追従先を result.json で確認してください。

**金具のつぶれを防ぐ**　各ステップで、追従部品の頂点に移動と回転だけを最小二乗で合わせ、なお残る距離を follower.shape_error に記録します。maximum は最大、rms は二乗平均平方根で、どちらもワールド単位です。fraction_of_diagonal は最大距離を移動前の外接箱対角長で割った比率です。これは意図した曲げや拡縮でも増えます。複数ステップではステップごとに判定します。

例として、革を変形しつつ鋲を保護する場合は followers に {"targets":"Brass stud","mode":"rigid","max_shape_error":0.00001} を追加します。許容距離を超えるとレシピ全体が中断されます。浮動小数点誤差を考慮し、モデルの大きさに合う正の値にしてください。初めは制限なしで試し、結果を見て決めます。候補の largest_follower_change に相対変形の最大値が入ります。Blender の候補には 0.1% 以上で Shape Δ が出ます。既存部品ならこのボタンで選択できます。

駆動側の代わりに、0.1 の画像選択を使う場合の例です。source はレシピファイルからの相対パスです。座標と名前は最新の observe と pick の結果に置き換えます。

~~~json
{
  "steps": [{
    "pick":{"source":"capture","view":"front","at":[212,178],"radius":0.08,"expect":"Body"},
    "tool":"move",
    "params":{"delta":[0,0.02,0]},
    "followers":[{"targets":"Stitch","mode":"surface","max_distance":0.06}]
  }]
}
~~~

連動編集には、シェイプキー、モディファイア、ライブラリリンク、オーバーライドのないメッシュを使います。共有メッシュの書き換えはそのユーザーだけを複製します。評価状態を編集したい場合はコピーで実体化し、リグやモーフを使う原本を残します。links はレシピ適用時の計算で、アニメーション制約を常設しません。

## 7　候補を比較する

各案を同じ元シーンから試します。前の案の影響を次に持ち越しません。original は予約 ID です。候補は一度に 1〜8 案、視点は 1〜8 方向です。既存のプロジェクトに references がなければ align を省いてください。

~~~json
{
  "focus": "@earring",
  "context": true,
  "views": ["front", {"yaw":35,"pitch":0}, "right"],
  "size": 360,
  "padding": 1.5,
  "align": ["front"],
  "variants": [
    {"id":"narrow","steps":[{"targets":"Left lock","move":[0.03,0.02,0]}]},
    {"id":"open","steps":[{"targets":"Left lock","move":[0.06,0.02,0]}]}
  ]
}
~~~

1. focus は比較の中心です。context を false にすると周囲を隠します。明示したい場合は views・padding・size の代わりに frames 配列で正方形のカメラを指定できます。style は paint、clay、normal など。構造の読める画像と、周囲から浮いていないことの両方を確認します。
2. align が true のとき比較可能なすべての画像、配列のとき指定 ID を基準にします。checks の既定は true で各案の検査を実行します。variants.json の candidates にある warnings、checks、references、changes と各候補画像を見ます。外にはみ出した場合は padding を増やして再実行します。
3. choose に元の .blend、--source に比較フォルダ、--id に採用案を指定します。プレビュー時の記録、元の評価メッシュと簡易材質、再実行後の形が合わない場合は適用を中断します。候補のレシピに古い画像選択を使う場合、その観測フォルダも元のパスで必要です。Blender の版や評価状態が変わったら再プレビューします。
4. 完成版をもう一度開き、diagnose と review、必要に応じて --lock を使う align と本番レンダリングを行います。候補画像のダイジェストは意図した編集の再現確認に使います。照明・ノード全体や外部素材の保証、第三者のファイルの安全性評価には使えません。

顔と裾のように離れた部品を同じ候補シートで確かめる場合は、各カメラにも focus と context を設定できます。指定した部品がそのカメラの外に出たときだけ、その部品の見切れを警告します。省略するとレシピ全体の値を使います。中心と縮尺はすべての案で固定されます。以下の frames をレシピに入れると、耳飾りを周囲と一緒に、裾を単独で確認できます。部品 ID や数値はモデルに合わせます。

~~~json
{
  "frames": [
    {"focus":["@pendantL","@pendantR"],"view":"front","center":[0,0,8.5],"scale":145,"width":320,"height":320,"distance":30},
    {"focus":"@lace","context":false,"view":"front","center":[0,0,4.75],"scale":98,"width":320,"height":320,"distance":30}
  ]
}
~~~

## 8　追加の参考画像を依頼する

Blender からエージェントに情報を渡す単位は **requests.json と現在の project.json** です。CLI では reference analyze と review の標準出力にも reference_requests が入ります。Astra は通信・常駐・API キーを必要としません。画像生成機能のあるエージェントが依頼を読み、用途を確認して原画とともに画像生成ツールへ渡します。手動の場合は Blender の Use prompt でも依頼文をコピーできます。

顔と手では **Match drawing → Suggest missing views** で目印の調整時にも依頼を作れます。CLI は trace --guide と --suggest-views を併用します。trace.json の advice に既存の図で再確認できる点が入り、追加図の候補があると requests.json に部位ごとの依頼が入ります。focus_points は角度見本で見えると推定した目印です。pack と add には trace の入力に使った project.json を指定します。[キャラクター造形の第3節](CHARACTER-ja.md) に操作例があります。

### 何を描いてほしいか

- view は全体の別角度、isolated は服や小物の単体図、detail は取り付け位置も分かる拡大図、construction は内側の作りを示す図です。後ろの留め具を確認するための指定例を示します。
- 部品の request を省くと自動提案になります。isolate が true の部品は自動提案を単体図に限定します。全体図に絞る coverage.allow_isolation が false の場合、この組み合わせはエラーです。部品の isolate を false にするか、全体図に絞る指定を外します。手動の request があればそちらを優先します。
- 視点の候補を views に入れ、必要なら priority を 1〜5（5 が最高）で指定します。元資料がない段階の案は source_mode が description です。生成した資料だけを次の原画として使い回すことは避けます。
- 手動指定の例を project.json の parts に追加します。

~~~json
{
  "bag": {
    "label":"腰のポーチ",
    "objects":["Leather","Stitches *","Clasp"],
    "description":"茶革のかぶせと金の留め具。ベルト通しと縫い目を明示。",
    "priority":5,
    "request":{
      "kind":"isolated",
      "view":{"yaw":155,"pitch":-12},
      "reason":"腰に隠れる取り付け部と底の厚みを見たい。"
    }
  }
}
~~~

### 裏面と厚みを使い分ける

通常の分析では、よく見えていない面が多く見える角度を選びます。正面しかなければ反対側が候補になりやすくなります。正面の絵でわからない厚みや前後のずれを見たいときは、基準にする原画の ID を指定します。

~~~sh
python agent.py reference analyze --project project.json --depth-from front -o depth01
python agent.py reference analyze actor.blend --project project.json --depth-from front --parts bag -o depth02
~~~

Blender では Reference requests の **Depth from ID** に front を入れて Preflight または Analyze 3D を押します。プロジェクトで既定値を決めるには coverage の depth_from に画像 ID を書きます。コマンドまたは入力欄の値が優先です。parts の request で部品ごとに角度を指定している場合、その手動指定を優先します。

- 使用できる基準は採用済みの original または approved です。landmarks.json で depth_ambiguous や unstable_angles になったときは、利用可能なら request_hint.depth_from に候補 ID が入ります。対応点を確認し、既存図で不足している場合にだけ追加を依頼します。
- カメラの投影軸のなす角を 0〜90 度に折り返します。反対側は同じ投影軸なので 0 度です。30 度未満を除外し、90 度に近い候補を優先します。3D では対象がまったく見えない角度を除き、角度が同じなら見える標本数を比較します。単体の標本数は比較時に 0.88 倍します。通常の追加面積のしきい値は使いません。expected_gain は引き続き見える面積の推定です。
- coverage 内の各部品の depth に選定理由を記録します。primary_view_available は別角度の原画がある状態です。対応する点をその図に追加できるか確認します。supplementary_view_available は同じ用途の補助図があります。どちらも対応点の位置が確定したという意味ではありません。
- outside_scope、source_not_visible なら、その部品が写る基準図を選びます。no_complementary_view なら views に別の角度を加えるか、単体の図を許可します。手動で確認済みの生成図は参考にできます。正しい角度の生成図であっても、その目印から原画の奥行きを自動確定することはありません。

### 依頼から返答の確認まで

~~~bash
python agent.py reference init design.png --subject "星の配達人" --id front --view front -o r0
python agent.py reference analyze --project r0/project.json -o preflight
python agent.py reference analyze actor.blend --project r0/project.json --limit 2 -o queue
~~~

必要なら 1 行目の後に project.json の parts を設定します。別の原画は reference add side.png --project r0/project.json --id side --view right -o r1 で追加し、以降は新しい r1/project.json を使います。制作前の preflight は資料の向きだけを見ます。モデルを渡すとレイで遮りを確認します。各依頼には次の情報が入ります。

| フィールド | エージェントが読む内容 |
|---|---|
| id、part、target、kind | 依頼 ID、部品 ID、表示名、用途 |
| reason、priority、expected_gain | 欲しい理由・優先順位・新たに確認できそうな割合。制作前や手動指定は推定なし |
| view、yaw、pitch、isolated | 向きと単体指定。guide がある場合はキューの隣の画像を確認 |
| sources、inputs | 参照する原画の ID・領域・ハッシュと実行時のファイル位置。実体は最新プロジェクトから確認 |
| suggested_prompt | 原画の色・形状・個数・左右を維持する依頼文案。language が en のときは英語 |
| default_status | 生成画像は pending。登録しただけでは比較や資料の充足率には使われない |

**別の作業環境の Codex へ渡す場合**は、キュー内の ID を例の REF_ID に置き換えて、1 件の依頼だけを ZIP にできます。Blender の Pack ZIP with originals と同じ処理です。

~~~bash
python agent.py reference pack --project r0/project.json --queue queue/requests.json --request REF_ID -o brief
~~~

ZIP には brief.json、prompt.txt、README.txt、参照する原画全体（同じ原画は 1 回）、存在する場合は角度見本の camera.png が入ります。元ファイルのメタデータや指定範囲外の図を含め、共有する内容を事前に確認してください。原画合計の上限は 256 MiB です。.blend、過去の生成画像、手元のプロジェクトは入りません。カメラ見本は試作中の形を示すので、色や細部は原画を優先します。返答は元の requests.json を使って登録します。brief.json は生成依頼用です。

以下は同じ依頼の返答を異なる方針で扱う例です。途中のスナップショットを直接書き換えず、出力される新しい project.json に進みます。

~~~bash
python agent.py reference add reply.png --project r0/project.json --queue queue/requests.json --request REF_ID --id back01 -o r2
python agent.py reference check --project r2/project.json -o inspection
python agent.py reference accept back01 --project r2/project.json --view back --confirm-camera --notes "構造のみ。長さは原画を優先" -o r3
python agent.py reference analyze actor.blend --project r3/project.json -o next
~~~

- 一度のキューで複数の返答を受け取るときは、同じ --queue と各 ID を使って最新のスナップショットに 1 枚ずつ追加します。元絵が変わった場合や部品設定を変えた場合は再分析します。応答待ちの取り違えを防ぐため、登録された pending がある部品には新しい提案を抑えます。
- 元絵からの推定に違いがあれば notes で記録します。features で指定した個数や色、固定カメラ間の同一ラベルに矛盾があれば consistency.json で確認できます。目で見た特徴には担当者が名前と値を付ける必要があります。自動で画像の意味まで判定する機能はありません。
- 1 枚に何方向も描かれた場合は consistency.json の suggested_crops を見て、領域を自分で確認します。左右、上下、上下の段に異なる数の図が並ぶ白地の資料を想定した候補です。図が接したり離れた飾りがあったりすると、候補を誤ることがあります。
- 登録前に **python agent.py reference regions sheet.png -o boxes** を実行すると、boxes/regions.json に左上を原点とした候補が並び、許容サイズの各領域は boxes/region-01.json などに出ます。上の段から左→右の順です。候補がなければ配列は空です。実際に絵を見たうえで --metadata に選んだファイル、または {"crop":[1058,126,667,675],"purpose":"structure"} などの JSON を保存したファイルを渡せます。方向は別途 --view に指定します。
- Blender では Image を選ぶか Registered images で画像 ID を押し、**View sheet** を押します。画像エディターで候補の番号を選ぶか、**Drag region** を押して図を囲みます。ドラッグは逆方向にもでき、Esc で取り消せます。原画と返答のどちらでも使えます。領域は入力欄へ入るだけです。座標と向きを確認してから登録・採否を決めてください。画像ファイルそのものは変更しません。
- 同じ画像の別の領域を使う場合は、別の ID で reference panel back01 --project r3/project.json --id side01 --view right --metadata side.json -o r4 とします。side.json に crop は必須です。新しい図も個別に pending から確認します。元の依頼がキューにない場合は reference add に --origin generated、--view と --id を指定してください。
- 生成図の既定の用途は structure です。向きと範囲が確かであれば --confirm-camera を付けて見通せる範囲にも反映できます。位置比較にも使う場合は確認に加え、--metadata の purpose を measurement にします。手書きの JSON でも用途を省いた生成図は構造の確認に限ります。フラグには引用符を付けず true または false と書きます。モデルとの一致は補助図の提案と合うことを示すだけです。
- 保留中の案と原画で部品数などが異なる場合、その差を表示し、原画の登録は許可します。差を解決せずにその案を採用すると停止します。目印の位置の整合性は、位置比較に使える画像どうしで調べます。
- **角度が違ったとき**は、実際の向きに直して使うか、以下のように却下した後に再依頼します。明示的に retry を実行すると新しい ID、前の依頼 ID と修正理由を付けて、元と同じ部品・向きを原画から再度依頼します。再依頼でも画像の生成と取り込みは別の操作です。

~~~bash
python agent.py reference reject back01 --project r2/project.json --notes "側面になっている。真後ろから留め具を確認したい" -o refused
python agent.py reference retry back01 actor.blend --project refused/project.json -o retry
python agent.py reference add corrected.png --project refused/project.json --queue retry/requests.json --request NEW_REF_ID --id back02 -o r5
~~~

--feedback で訂正内容を指定できます。Blender では画像 ID を選んで Review note に入力し **Retry with review note** を押します。確認待ちのままの部品、希望した向きを既に確認できた返答、後継のある古い依頼は再依頼できません。

### coverage の意味

対象の三角形の面積に比例させて、固定シードで点を選びます。各候補方向について、全体と部品単体で最初に見える点を調べます。既定は 1,400 点、候補の上限は 48 方向です。center と scale または anchors がある画像は画角も考慮します。

- tested_exposed は、登録図と調査した候補方向から一度でも見える点の和集合です。already_visible は登録した資料の方向で幾何的に見える点の数です。coverage は後者を前者で割った値です。primary_coverage には原画と明示的な一次資料だけを数えます。
- 既定では coverage が 85% 未満で、新たな点が分母の 3.5% 以上見込める場合に提案します。単体の場合は比較時の利得を 0.88 倍し、組み立てた図で同程度に見えればそちらを選びます。個別の request はこの得点に依存しません。
- 調べる範囲や対象の形を変えると分母も変わります。画材の描き込み、画像の内容、透明度、奥行きの正しさ、見えない面の美しさまでは測れません。数値を造形品質の百分率として使わないでください。

## 9　うまくいかないとき

| 表示・症状 | 確認箇所 |
|---|---|
| Stale variants / Replayed geometry differs | 元ファイル、版、評価状態、簡易材質を確認。新しいフォルダにプレビューを取り直す |
| Stale request queue | 原画の変更や別のプロジェクトでないか確認し、最新 project.json から再分析 |
| No projected surface / uncertain | 視野、遮り、部品名、寸法、検査上限を確認。通ったものとして扱わない |
| Missing, unconfirmed or unaccepted | pending、structure、方向確認、--ids の対象を確認 |
| 画面上で時間がかかる | 先に部品と方向を絞り、全体走査や多数の候補はコマンドからコピーで実行 |
| 画像生成が起きない | 正常動作。エージェントが requests.json を読み、利用可能な画像生成機能で別途処理する |

