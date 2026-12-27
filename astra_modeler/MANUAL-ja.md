# Astra Modeler の共通機能とファイルの使い方

この手順書では、制作者が自分の Blender ファイルを調べ、複数の部品を調整し、候補を比較して保存するまでを説明します。例では、青い石と金色の枠を持つ耳飾りを扱います。制作者は各オブジェクト名を手元のモデルに合わせて読み替えます。

初めて頭部を作る方は [入門ガイド](QUICKSTART.md) から始められます。キャラクターの造形には [Character](CHARACTER-ja.md)、設定画との輪郭比較には [Reference Fit](FIT-ja.md)、候補のレンダーには [Studio](STUDIO-ja.md)、法線図や動きの確認には [Surface](SURFACE-ja.md) の手順書があります。

この手順書では、Blender の日本語表示に合わせて操作名を示します。英語表示を使う方は、末尾の対応表で項目名を確認できます。

## 1　元のモデルを残して作業を始める

1. 制作者は信頼できる `.blend` をオブジェクトモードで開き、作業用のコピーを保存します。Astra が扱うのは、現在のビューレイヤーで表示されている実体のメッシュです。カーブやインスタンスをメッシュとして調べるときは、制作者が必要な部分をコピーしてメッシュ化します。
2. 制作者は 3D ビューポートの **N → Astra → Astra Studio** で **「出力先」** に結果の保存先を指定します。プロジェクトがすでにある場合は **「資料JSON」** に指定します。
3. コマンドを使う場合、制作者は展開した拡張の `agent.py` がある場所で次のコマンドを実行します。Codex 版では `scripts/astra_modeler` が同じ構成です。

~~~bash
python agent.py inventory actor.blend -o names
~~~

Astra は `names/inventory.json` にオブジェクト、コレクション、モディファイアなどの一覧を保存します。制作者はその一覧を見ながら第2節で部品を定義します。

### コマンドラインでの共通ルール

CLI は Blender を初期状態から別に起動し、埋め込みスクリプトの自動実行を無効にします。起動中の Blender の未保存の変更は読みません。通常の処理には標準 Python 3 と Blender 4.3 以降を使えます。OpenCV を使う機能には [専用の Python 環境](FIT-ja.md) が必要です。

- 制作者は各コマンドの `-o` に未使用のフォルダー名を指定します。Astra は結果を JSON で標準出力に返し、詳しい結果をフォルダーに保存します。文字コードは UTF-8 です。日本語や空白を含むパスを使えます。
- `build`、`transform`、`choose`、`edit` は `--save` を指定した場合に新しい `.blend` を書き出します。制作者は出力フォルダーの外に未使用の保存先を指定し、保存後にファイルを開き直して相対パスの素材を確認します。
- `build`、`transform`、`choose` の `--require-pass` は、登録済みの検査が1件以上あり、すべて `pass` になったときに保存を許可します。制作者は形状全体の自動走査と個別の検査を区別して結果を読みます。
- 大きなモデルでは、制作者が `--objects`、`--parts`、`--checks-only` などで対象を絞ると、Astra が調べる部品や組み合わせを減らせます。利用できる引数は `python agent.py コマンド名 --help` で確認できます。

## 2　プロジェクトに部品と検査条件を登録する

プロジェクトは、Astra にどのオブジェクトを1つの部品として扱い、どの画像や検査条件を使うかを伝える JSON ファイルです。最小構成は `{}` です。以下では、青い石と枠が接しているか、正面から石が見えるかを検査するために、制作者が次の内容を `project.json` に保存します。

~~~json
{
  "format": "astra-project-1",
  "subject": "耳飾り",
  "language": "ja",
  "description": "金色の枠が青い石を支えています。",
  "parts": {
    "gem": {"objects": "Blue stone", "label": "青い石", "priority": 5},
    "setting": {"objects": ["Gold frame", "Hook"], "label": "枠とフック"},
    "earring": {
      "objects": ["@gem", "@setting"],
      "label": "耳飾り全体",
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

制作者はプロジェクト、部品、画像、検査、候補の ID に、英数字で始まる63文字以内の英数字、ハイフン、下線を使います。Windows の予約名と大文字小文字だけが異なる ID は使えません。オブジェクト名やラベルには日本語も使えます。ファイルへの相対パスの基準は `project.json` がある場所です。

| 制作者が指定する書式 | Astra が対象を見つける方法 |
|---|---|
| `Gold frame` | 同名のオブジェクトを探します。 |
| `Ribbon *`、`Hair ?` | 名前が完全に一致する物体がない場合、パターンを使って検索します。 |
| `=@star` | 特殊文字を含めて `@star` という名前のオブジェクトを探します。 |
| `#Dress` | Dress コレクションとその子にある表示メッシュを選びます。 |
| `@earring` | `parts` の定義をたどり、石と枠とフックに展開します。 |
| 複数の指定を含む配列 | 一覧をまとめ、重複を取り除きます。編集対象の一部しか見つからない場合は処理を止めます。 |

制作前の部品を資料の計画に含める場合、制作者はその部品に `"optional":true` を指定できます。Astra はその指定があっても、編集対象の一部が見つからない場合には編集を中止します。

## 3　設定画と同じ方向からモデルを見る

設定画がない場合、制作者は第4節へ進めます。絵と比べる場合は、制作者が `project.json` に `references` 配列を追加し、その配列に画像ごとの指定を入れます。以下は1枚分の書式です。制作者は画像名、切り抜き、目印の位置、倍率を自分の資料に合わせます。

~~~json
{
  "id": "front", "image": "design.png", "view": "front",
  "crop": [100, 20, 640, 960], "center": [0, 0, 4.5], "scale": 100,
  "background": "white", "threshold": 240, "components": "largest", "tolerance": 4,
  "landmarks": [{"label":"gem", "object":"Blue stone", "pixel":[341.5,380.5]}]
}
~~~

Astra は上を +Z、正面カメラの位置を −Y とする正投影を使います。正面から見て右は +X です。水平角 `yaw` は `front` が0度、`right` が90度、`back` が180度です。上から見下ろす場合の仰角 `pitch` は正です。

制作者は `front`、`back`、`right`、`left`、`top`、`bottom`、`iso`、`rear`、`high`、`low` または `{"yaw":35,"pitch":12,"roll":0}` のような角度を指定できます。追加画像の依頼では `roll` は0です。

### 画像の位置と縮尺を決める

制作者は `crop` に `[左, 上, 幅, 高さ]` を指定します。`pixel` と `edges` の原点は切り抜いた領域の左上で、右と下が正、最初の画素の中心は `[0.5,0.5]` です。制作者が `scope` に部品 ID を `@` なしで列挙すると、Astra はその部品だけを投影します。ほかの物体による遮りは第4節の `visible` で調べます。

| 方法 | 制作者の指定 | Astra が決める内容 |
|---|---|---|
| `fixed` | `center` に画像の中央に投影するワールド座標、`scale` に1ワールド単位あたりの画素数を指定します。 | 候補の形が変わっても、同じ中心と縮尺を保ちます。 |
| `anchors` | 異なる位置の2点以上について `point` と `pixel`、または `object` と `pixel` を指定します。 | 指定した向きで倍率と平行移動を最小二乗法で求めます。物体の基準は評価後の外接枠の中心です。`vertex` があればその頂点を使います。 |
| `bounds` | 位置や倍率が未定の場合に、外接枠で仮の位置を求めます。 | 絵と物体の大きさから画角を合わせます。候補ごとに合わせ直すと、モデルの移動や拡縮が分かりにくくなります。 |

制作者は `anchors` と `center`、`scale` を同時に使わず、カメラ合わせ用の点と評価用の `landmarks` を分けます。最初の投影を固定するには、制作者が次のコマンドで `before/alignment.json` を作り、次回以降に `--lock before/alignment.json` を付けます。画像、範囲、向き、基準を変えた場合は新しい位置合わせが必要です。

~~~bash
python agent.py align actor.blend --project project.json -o before
~~~

### 差分と目印を読む

- `*.match.png` では Astra が原画、簡易投影、輪郭、面積差を並べます。`*.areas.png` の橙は原画だけ、青はモデルだけにある領域です。IoU は共通面積を和集合の面積で割った値、`contour.f1` は許容画素数以内で対応する輪郭の適合率と再現率の調和平均です。
- 制作者は `background` に `auto`、`white`、`black`、`alpha` または RGB の3値を指定できます。白背景では、Astra は RGB の最小値が `threshold` 未満の画素を対象にします。`components` の `largest` は最大の4連結領域、`all` は小物も含む全領域を使います。`mask` は原画または比較範囲と同じ寸法で、対象を白にした画像です。
- `edges` が `true` または `[x,y,w,h]` の場合、Astra は内部の線も比べます。色や影、模様、強い遠近感が一致度に影響します。制作者は差分の位置を原画と照合します。
- `delta_px` はモデルから目標への右・下方向の差、`world_delta_in_plane` は画像面上だけの移動量です。1枚の図から奥行きは決まりません。
- 制作者が同じ物体や同じ頂点に複数の図で同じ `label` を指定すると、Astra は許容誤差で重み付けした最小二乗法で3Dの移動量を求め、`landmarks.json` に保存します。`depth_ambiguous` は奥行きが不明、`unstable_angles` は角度が近すぎる状態、`inconsistent` は図の間の矛盾です。
- `resolved` で対象が単一物体の中心の場合、Astra は連動を切った `preview_recipe` を提案します。制作者は追従先を確認してから第7節の候補比較で試します。生成補助図だけなら `generated_only` になり、Astra は適用用のレシピを作りません。

静止画像には PNG、JPEG、WebP、BMP、TIFF を使えます。容量は100 MiB 以下、各辺8～16,384画素、全体で2,400万画素以下です。1回の比較範囲は各辺4,096画素以下、合計600万画素以下です。


## 4　交差、取り付け、見え方を確認する

制作者は Blender の **「Astra Studio → 検査」** で検査を行い、**「部品一覧」** で部品ごとの画像を見ます。コマンドの場合は、次の2行が同じ目的に対応します。

~~~bash
python agent.py diagnose actor.blend --project project.json -o audit
python agent.py review actor.blend --project project.json -o parts
~~~

制作者は `diagnostics.json` の `failed`、`uncertain`、`scan.complete` を先に確認します。コマンドが正常に終了しても、形状検査の一部が失敗している場合があります。

| `kind` | 制作者が指定する項目 | Astra が調べる内容 |
|---|---|---|
| `apart` | `a`、`b`、必要なら `tolerance` | 2グループの表面の交差と、正の許容距離を指定した場合は隙間を調べます。 |
| `touch` | `a`、`b`、`tolerance`、`require` | 既定では a の各物体が b のどれかに接するかを調べます。`all` は全組、`any` は少なくとも1組を要求します。 |
| `center` | `a`、`b`、`axes`、`tolerance` | ワールド軸に沿う外接枠の中心間距離を測ります。`axes` が `xy` なら高さを除きます。 |
| `self` | `target`、`limit` | 物体内で頂点を共有しない三角形同士の交差を調べます。1物体の三角形数が上限（既定30,000）を超えると `skipped` になります。 |
| `visible` | `target`、`view`、`minimum` | 指定方向から部品だけを見た投影面積のうち、組み立て後も見える割合を測ります。 |
| `angles` | `target`、`views`、`minimum`、`floor` | 各方向を同じ重みで扱い、平均が `minimum` 以上、最も低い方向でも `floor` 以上かを調べます。 |

`apart` と `touch` では、Astra は外接枠間の距離を下限、頂点と面の最近距離を上限として使います。Astra が条件の成立を確定できない場合は `uncertain` が残ります。`visible` と `angles` では、制作者は `size` または `center`、`scale`、`width`、`height` を指定できます。視野外や画素より小さく測れない対象も `uncertain` になります。

Astra は全画素の中心で可視性を調べ、透明な素材も不透明として扱います。`occluders` は最前面で隠す部品、`blocking_layers` はその奥も含めた重なりを最大4,096点で調べた結果です。同じ位置に複数の部品が重なるため、後者の合計は100%を超え得ます。

### 自動走査の結果を読む

Astra は評価後のメッシュで境界辺、3面以上が共有する辺、巻き順の不一致、極小の三角形を数え、外接枠の重なる物体の三角形同士を調べます。`--max-pairs` の既定は30,000、上限は100,000です。上限で打ち切ると `complete` は `false` になり、Astra は未調査の物体を浮きと誤認しないよう `isolated` を出力しません。

`isolated` は面が交差する相手を見つけられなかった物体です。意図した隙間、内側に収まった部品、接するだけの面でもこの結果が出ます。三角形の交差ペアの数だけでは、貫通箇所の数や服の厚みは分かりません。制作者は `review` の画像と個別の `checks` で取り付けの意図を確かめます。

### 部品の画像を確認する

`review` では、制作者が `id`、`objects`、`views`、`modes`、`size`、`padding`、`minimum`、`label` を指定できます。表示方式は `assembly`、`isolate`、`clay`、`normals`、`visibility`、`highlight` です。`visibility` の緑が見える部分、橙が隠れた部分です。Astra は角度が変わっても同じ部品の縮尺を保ちます。

制作者が一覧を省略した場合、Astra は先頭の12部品までを自動で選びます。`--objects` を指定すると対象を絞れます。制作者は `index.png`、各部品の `review.png`、`review.json` で結果を確認できます。画像は頂点色や簡易的な材質と陰影を使うため、制作者は最終的なシェーダー、テクスチャ、透明度、照明を本番のレンダーで確認します。

## 5　曲線や断面から新しい部品を作る

既存の部品だけを動かす方は第6節へ進めます。曲線を使う場合、制作者はスプラインを1本持つベジェ曲線またはポリ曲線をアクティブにし、**「形状の操作と候補の比較」** で **「生成方法」**、**「新しい名前」**、**「半径」** を指定して **「選択したカーブから作る」** を押します。Astra は元の曲線を残して編集可能なメッシュを作ります。

レシピを使う場合、制作者は `shapes` 配列の各要素に `name`、`kind` と形状に必要な値を指定します。例えば、耳飾りに沿う細い縁には次のような曲線を指定できます。

~~~json
{
  "shapes": [{
    "name": "Rim", "kind": "sweep", "radius": 0.01,
    "path": [[0,0,0],[0.06,0,0.12],[0,0,0.20]],
    "color": "BE994C"
  }]
}
~~~

| `kind` | Astra が作る形と主な入力 |
|---|---|
| `sweep` | `path` に沿って向きの急変を抑えながら断面を動かします。`closed` で輪を閉じます。 |
| `strand` | 扁平な毛束を作ります。XYZ だけの制御点では先端を自動で絞り、`branches` があれば枝を作ります。 |
| `loft` | 高さ順の水平断面を結びます。対応点数をそろえた複数の閉曲線 `rings` も使えます。 |
| `pleat` | 高さ、半径、折り数からひだを作ります。`profile` は `soft`、`box`、`knife`、`envelope` は始点から終点までの深さの列です。 |
| `patch` | 格子状の XYZ を `grid` から読みます。列方向と行方向の外積が表の向きです。 |
| `layer` | `source` のメッシュから頂点法線に沿って `offset` だけ離れた三角形の層を作ります。 |
| `seam` | XYZ の列に沿って `pitch` ごとに糸を作ります。`radius` は糸の半径、`gap` は隙間の比率です。1物体内に独立した縫い目が並びます。 |

- **経路と断面**　制作者は `path` の各点に XYZ、必要なら半径または横と奥行きの2半径、さらにねじり角を指定します。`radius`、`sides`、`axis`、`twist`、`caps`、`interpolation`（`smooth` または `linear`）も使えます。閉曲線では始点を末尾に重複させず、総ねじりを360度の整数倍にします。
- **断面の形**　`profile` は `ellipse`、`superellipse` または断面内の XY の列です。`superellipse` の `power` が1より小さいと角が張ります。`branches` の `at` は補間後のサンプル番号を0～1で表した位置です。
- **表面に沿わせる方法**　`sweep`、`strand`、`seam`、`patch` では、制作者が `conform` に `{"target":"Body","offset":0.01,"direction":[0,1,0],"max_distance":0.4}` のような条件を指定できます。Astra は曲線の中心線か面の各頂点を指定方向に投影し、方向を省略した場合は最近面に合わせます。許容距離内に投影先がない場合は処理を止めます。
- **厚み**　`thickness` を指定すると、Astra は面の内側に厚みを付けて縁を閉じます。自己交差がある場合、制作者は厚みやひだの深さを小さくし、`self` で再検査します。
- **材質**　制作者は `color` に6桁の sRGB、`roughness` と `metallic` に0～1を指定します。`grain` は `{"pattern":"pebbled","scale":22,"strength":0.56,"distance":0.009}` のように凹凸をシェーダーで表現します。`noise` も選べます。既存の `material` を指定する場合、色や表面パラメーターを併記する必要はありません。

Astra は生成時の条件を `astra_recipe` に記録します。作成後に元の曲線を動かしても、メッシュは自動では変わりません。頂点数の上限は1形状あたり120万、1レシピの追加分全体で200万です。


## 6　枠と飾りを一緒に動かす

制作者が枠を変形させるとき、Astra は飾りの位置を枠に合わせて動かせます。画面から操作する場合、制作者は追従させる部品を先に選び、動きの基準になるメッシュを最後に選んでアクティブにします。次に **「形状の操作と候補の比較」** で **「追従方法」** と **「移動」** を指定し、**「連動するメッシュを移動」** を押します。

レシピでは `steps` に操作を順に記録します。次の例では、Astra が枠を移動させ、青い石を元の形のまま枠に追従させます。

~~~json
{
  "steps": [{
    "targets": "Gold frame",
    "move": [0.01, 0, 0],
    "followers": [{"targets":"Blue stone","mode":"rigid","max_distance":0.12}]
  }]
}
~~~

| `mode` | Astra が計算する動き | 主な用途 |
|---|---|---|
| `surface` | 各頂点に近い面を見つけ、変形後も面上の位置と局所方向のずれを保ちます。 | 刺繍、縁取り |
| `rigid` | 頂点群の平均位置を基準にし、部品全体を回転、移動します。 | 石、鋲、金具 |
| `translate` | 取り付け位置の移動量だけを使い、部品の向きを保ちます。 | 方向を固定した飾り |
| `field` | 同じワールド座標での変形を別の部品にも使います。 | 房と飾り糸、多層の裾 |
| `mirror` | `axis` と `plane` が指定する鏡面の反対側に変形を反映します。 | 左右の毛束 |

**移動範囲**　制作者が `region` を省略すると、Astra は全体を動かします。`center` と `radius` を指定した場合、半径が1個なら球、3個なら楕円体が範囲になります。`hardness` は中心から効果が完全に及ぶ割合です。箱の範囲は `bounds` に最小と最大の XYZ を入れ、`feather` で境界をぼかします。`align_to` は指定した `axes` に沿って外接枠の中心をそろえ、`move` はそこからの平行移動を加えます。制作者は `touch` で接触も確認します。

**共通の連動関係**　制作者は複数の操作で使う関係に `"source":"Gold frame"` のような基準を付け、プロジェクトの `links` 配列に入れます。個別の操作に `"links":false` を指定すると、Astra はその操作で共通の関係を使わず、操作内の `followers` だけを扱います。同じ物体に二重に作用する指定や循環があると、Astra は処理を止めます。

**変形の制限**　`strength` は0～1です。`surface`、`rigid`、`translate` は `max_distance` を指定すると遠い面への追従を防げます。`field` と `mirror` は直接指定した基準側のメッシュから使えます。Astra はレシピ適用時に連動を計算します。アニメーションの制約は追加しません。

**金具の形を守る方法**　Astra は追従先に回転と平行移動だけを当てはめ、それでも残る変形を `follower.shape_error` に記録します。`maximum` は最大距離、`rms` は二乗平均平方根、`fraction_of_diagonal` は最大距離を変更前の外接枠の対角長で割った値です。意図した曲げや拡縮でも値は増えます。

制作者は `result.json` の移動頂点数、最大移動量、追従先を見て、必要なら `max_shape_error` にモデルの大きさに合う正の許容距離を設定します。どこかの操作で上限を超えると、Astra はレシピ全体を中止します。`largest_follower_change` は最も大きな相対変形です。Blender は0.1%以上で候補に **Shape Δ** を表示し、既存部品ならそのボタンで対象を選べます。

**画像から編集位置を選ぶ方法**　制作者は **「Astra Modeler → 4方向から記録 → 1方向の画像 → 画像で選ぶ」** で位置を選び、`selection.png` で対象を確認します。**「編集モードで選択」** で編集箇所を選ぶか、**「変更を反映して比較 → 比較結果を表示」** で変化を確認します。前後の比較では緑が輪郭の追加、赤が削除、黄が面の変化です。CLI では `observe`、`pick`、`edit`、`compare` が対応します。`steps` に `pick` を書く場合、`source` はレシピから観測フォルダーへの相対パスです。制作者は最新の観測結果から `view`、`at`、`radius`、`expect` を指定します。

連動編集にはシェイプキー、モディファイア、ライブラリリンク、オーバーライドのないメッシュを使います。共有メッシュの場合、Astra は変更するユーザーの分だけ複製します。評価後の形を直接編集したい場合、制作者はリグやモーフを持つ原本を残し、コピー上でメッシュを実体化します。

## 7　同じ原型から作った候補を比較して保存する

`variants` は各候補を同じ元シーンから作ります。候補は1～8案、視点は1～8方向です。`original` は予約済みの ID です。例えば制作者は石と枠の位置関係を2通り試すために、次の入力を `variants.json` に保存できます。

~~~json
{
  "focus": "@earring", "context": true,
  "views": ["front", {"yaw":35,"pitch":0}, "right"],
  "size": 360, "padding": 1.5,
  "variants": [
    {"id":"centered","steps":[{"targets":"Blue stone","align_to":"Gold frame","axes":"xy"}]},
    {"id":"higher","steps":[{"targets":"Blue stone","move":[0,0,0.01]}]}
  ]
}
~~~

~~~bash
python agent.py variants actor.blend --project project.json --recipe variants.json -o options
~~~

1. 制作者は `options/variants.png` と `options/variants.json` の `warnings`、`checks`、`references`、`changes` を確認します。Astra は `focus` に指定した部品を中心に描き、`context` が `false` なら周囲を隠します。画像から部品がはみ出したら、制作者は `padding` を増やして別のフォルダーに再出力します。
2. 設定画を登録した場合、制作者は `align` に `true` または参照 ID の配列を指定できます。Astra はカメラを固定して候補を比べます。`checks` は既定で有効です。
3. 離れた部品を同じシートに載せる場合、制作者は `views`、`padding`、`size` の代わりに `frames` に正方形のカメラを指定できます。各カメラには `view`、`center`、`scale`、`width`、`height`、`distance` を指定し、必要なら `focus` と `context` を個別に与えます。Astra は各視点に指定した部品について見切れを警告します。
4. `centered` が検査を通過し、制作者がその案を採用すると決めた場合、次のコマンドが別名のファイルを作ります。2行目と3行目は保存後の再検査です。

~~~bash
python agent.py choose actor.blend --source options --id centered --require-pass --save actor-02.blend -o chosen
python agent.py diagnose actor-02.blend --project project.json -o audit-02
python agent.py review actor-02.blend --project project.json -o parts-02
~~~

Astra は元の評価メッシュ、簡易材質、プレビューの記録、再実行後の形を照合します。内容が一致しなければ Astra は反映を中止します。画像選択を使ったレシピでは以前の観測フォルダーも必要です。制作者が Blender の版や評価状態を変えた場合は、新しい条件で候補を作り直します。最後に制作者は保存済みファイルを開き、必要に応じてカメラを固定した `align` と本番のレンダーを行います。


## 8　足りない参考画像を依頼して登録する

制作者は、現在の資料で判断できない部分を明確にしてから、必要な角度や部位を選びます。Astra が作るのは依頼文と資料の一覧です。制作者が画像制作者や画像生成機能を持つエージェントに依頼を渡すと、その相手が別途画像を用意します。

### 元の設定画を登録する

**「追加資料の依頼」** の **「画像」** に画像を指定し、制作者は **「画像ID」**、**「方向」**、必要なら切り抜きの範囲を決めます。**「資料を新規作成」** で最初のプロジェクトを作り、**「原画を追加」** で別の原画を追加できます。Astra は登録のたびに新しいプロジェクトと資料のコピーを出力します。制作者は直近の `project.json` を次の操作に使います。

1枚に複数の方向が描かれている場合、制作者は **「一覧を表示」** で画像を開きます。画像エディターで候補の番号を選ぶか、**「ドラッグで範囲を指定」** を押して範囲を囲みます。**Esc** で制作者は選択を取り消せます。Astra は入力欄に座標を入れ、画像ファイルはそのまま残します。制作者は向きと範囲を確認してから登録します。

~~~bash
python agent.py reference regions sheet.png -o boxes
python agent.py reference init design.png --subject "耳飾り" --id front --view front -o r0
~~~

最初のコマンドは `boxes/regions.json` に候補を上の段から左、右の順で保存します。候補がなければ配列は空です。制作者は `--metadata` に `boxes/region-01.json` などの選んだファイル、または `{"crop":[100,20,640,960],"purpose":"structure"}` のような JSON を保存したファイルを渡せます。向きは `--view` で指定します。

### 追加する図を選ぶ

制作者が部品を選択して **「選択した部品を登録」** を押すと、Astra は説明と部位をプロジェクトに登録します。**「事前確認」** は資料だけを、**「立体を解析」** はモデルから見える面も使って不足を調べます。顔と手の目印には **「設定画の目印に合わせる → 不足する角度の資料を提案」** も使えます。

~~~bash
python agent.py reference analyze --project r0/project.json -o preflight
python agent.py reference analyze actor.blend --project r0/project.json --limit 2 -o queue
~~~

制作者は必要に応じて `r0/project.json` に部品の定義を加えてから分析します。`request` を省略すると、Astra は別の角度の全体図（`view`）、単体図（`isolated`）、取り付け位置を含む拡大図（`detail`）、内部構造の図（`construction`）などから候補を選びます。制作者は `views` に候補方向、`priority` に1～5の優先度を指定できます。5が最優先です。

**裏側を確認したい場合**　Astra は、今の設定画で隠れている面が多く見える向きを探します。制作者は `isolate` で単体図を指定したり、`coverage.allow_isolation` で全体図に絞ったりできます。

**厚みを確認したい場合**　制作者は **「奥行き用ID」** に基準の原画の ID を入れます。コマンドでは `--depth-from front`、プロジェクトでは `coverage.depth_from` に相当します。Astra は受理済みの `original` または `approved` を基準にし、投影軸が30度以上離れ、90度に近い方向を優先します。正面と真後ろは軸が同じなので、背面しか増えなくても厚みは確定しません。

Astra は `coverage` の各部品の `depth` に選定理由を残します。`primary_view_available` なら制作者は手元の原画に目印を追加できるかを確認します。`outside_scope` または `source_not_visible` なら制作者は部品が写る基準図を選びます。`no_complementary_view` なら、制作者が `views` に別の角度を追加するか、部品単独の図を許可します。

### 依頼内容と送る範囲を確認する

| `requests.json` の項目 | 依頼を受ける人が確認する内容 |
|---|---|
| `id`、`part`、`target`、`kind` | 依頼の ID、部品の ID、表示名、図の用途 |
| `reason`、`priority`、`expected_gain` | 資料が必要な理由、優先度、新たに確認できそうな面の割合。制作前や手動指定では推定がない場合があります。 |
| `view`、`yaw`、`pitch`、`isolated` | 図の向きと単体指定。`guide` がある場合は角度見本も確認できます。 |
| `sources`、`inputs` | 原画の ID、領域、ハッシュ、実行時のファイル位置 |
| `suggested_prompt` | 原画の色、形、個数、左右を保つための依頼文案。`language` が `en` なら英語です。 |
| `default_status` | 生成された返答の初期状態は `pending` です。確認が済むまで Astra は比較や資料の充足率に使いません。 |

制作者は **「元の画像を含むZIPを作成」** で1件分の資料を保存できます。コマンドでは `REF_ID` を `reference_requests` の中の実際の ID に置き換えます。

~~~bash
python agent.py reference pack --project r0/project.json --queue queue/requests.json --request REF_ID -o brief
~~~

Astra は `brief.json`、`prompt.txt`、`README.txt`、該当する原画全体と、存在する場合は `camera.png` を ZIP に入れます。原画の合計上限は256 MiB です。ZIP には切り抜きの外側や元画像のメタデータも入るため、制作者は共有前に全ファイルを確認します。`.blend`、過去の生成画像、ローカルプロジェクトは入りません。

### 返答を確認して採否を決める

制作者は **「届いた画像を登録」** を使い、元の `requests.json` の依頼 ID と返答を対応付けます。次の例では、制作者が後ろからの図を依頼して受け取ったものとします。

~~~bash
python agent.py reference add reply.png --project r0/project.json --queue queue/requests.json --request REF_ID --id back01 -o r2
python agent.py reference check --project r2/project.json -o inspection
~~~

1. 制作者は元の絵と返答の向き、左右、個数、色、ポーズを確認します。`features` に指定した特徴や固定カメラ間の同じ目印に矛盾があると、Astra が `consistency.json` に記録します。画像に描かれた内容の意味や意図は制作者が判断します。
2. 返答が複数方向を含む場合、制作者は **「一覧ID」** に登録済みの ID、**「画像ID」** に新しい ID、**「方向」** に向き、領域欄に切り抜きを指定して **「一覧から1枚を登録」** を押します。Astra は図ごとに確認待ちにします。
3. 制作者は **「確認メモ」** に採否の理由を記入します。向きと範囲を確認した場合は **「向きと切り抜きを確認済み」** をオンにし、位置合わせにも使いたい場合だけ **「位置合わせにも使う」** を選び、**「承認」** を押します。生成図の既定の用途は `structure` です。Reference Fit と目印の調整は生成補助図を計測の基準に使いません。
4. 想定外の角度や形だった場合、制作者は実際の方向で登録するか、却下して **「確認メモを添えて再依頼」** を使います。資料の取り違えを防ぐため、Astra は確認待ちの返答がある部品への追加提案を抑えます。

**制作者が承認した場合のコマンド**

~~~bash
python agent.py reference accept back01 --project r2/project.json --view back --confirm-camera --notes "私はこの図で裏側の構造を確認しました。寸法には原画を使います。" -o r3
python agent.py reference analyze actor.blend --project r3/project.json -o next
~~~

**制作者が却下して依頼し直す場合のコマンド**

~~~bash
python agent.py reference reject back01 --project r2/project.json --notes "返答は側面図でした。制作者は真後ろから留め具を確認したいと考えています。" -o refused
python agent.py reference retry back01 actor.blend --project refused/project.json -o retry
~~~

制作者は新しい依頼 ID で修正版を登録します。同じ一覧から複数の返答を登録するときは、制作者が最新のプロジェクトに1枚ずつ追加します。元の依頼が一覧にない場合は `reference add` に `--origin generated`、`--view`、`--id` を指定します。原画や部品の定義が変わったら、制作者は追加資料の分析をやり直します。

### `coverage` が表す割合

Astra は対象の三角形の面積に比例して点を取り、最大48方向から各点が見えるかを調べます。初期設定は1,400点です。Astra は同じ条件で同じ点を選び、登録済みの画像に位置や倍率があれば、その画角も考慮します。

- `tested_exposed` は、登録済みの方向と調べた候補方向のうち、どこかから見えた点の総数です。
- `already_visible` は、登録済みの方向だけで見えた点の数です。Astra はこの数を `tested_exposed` で割り、`coverage` を求めます。`primary_coverage` は原画と明示した一次資料だけを対象にします。
- 既定では、`coverage` が85%未満で、新たに分母の3.5%以上を確認できそうなときに Astra が追加図を提案します。単体図の場合は利得に0.88を掛け、全体図で同程度に見えるなら全体図を優先します。個別に指定した依頼はこの条件に依存しません。

形や候補方向が変わると分母も変わります。この割合から、絵の描き込み、奥行きの正しさ、作品の完成度や魅力を判断することはできません。

## 9　操作が止まったときに原因を確かめる

| 表示や症状 | 制作者が次に行う作業 |
|---|---|
| `Stale variants`、`Replayed geometry differs` | 元ファイル、Blender の版、評価状態、簡易材質を確認し、新しいフォルダーに候補を再出力します。 |
| `Stale request queue` | 原画やプロジェクトの変更を確認し、最新の `project.json` で再分析します。 |
| `No projected surface`、`uncertain` | 画角、遮り、部品名、寸法、検査上限を調べます。Astra が確認できなかった箇所は保留として扱います。 |
| `Missing, unconfirmed or unaccepted` | 承認状態、構造用と計測用の区別、向きの確認、`--ids` の対象を見直します。 |
| 計算に時間がかかる | 部品や角度を絞り、長い検査は保存済みのコピーを使って CLI で実行します。 |
| 依頼後も画像が増えない | 制作者が `requests.json` の内容と共有範囲を確認し、画像制作者や画像生成機能を持つエージェントに依頼します。 |

## 付録　Blender の日本語表示と英語表示の対応

以下の表では、この手順書に登場する項目を本文と同じ順番で掲載しています。左の列は日本語表示での名前、右の列は英語表示での名前です。

| 日本語表示 | 英語表示 |
|---|---|
| 出力先 | Output |
| 資料JSON | Project JSON |
| 検査 | Checks |
| 部品一覧 | Parts |
| 形状の操作と候補の比較 | Shapes, links and candidates |
| 生成方法 | From curve |
| 新しい名前 | New mesh |
| 半径 | Radius |
| 選択したカーブから作る | Build from active curve |
| 追従方法 | Followers |
| 移動 | Move |
| 連動するメッシュを移動 | Move linked meshes |
| 4方向から記録 | Capture 4 views |
| 1方向の画像 | Single view |
| 画像で選ぶ | Pick in image |
| 編集モードで選択 | Select in Edit Mode |
| 変更を反映して比較 | Apply and compare |
| 比較結果を表示 | Show comparison |
| 追加資料の依頼 | Reference requests |
| 画像 | Image |
| 画像ID | Image ID |
| 方向 | View |
| 資料を新規作成 | Start project |
| 原画を追加 | Add original |
| 一覧を表示 | View sheet |
| ドラッグで範囲を指定 | Drag region |
| 選択した部品を登録 | Register selected part |
| 事前確認 | Preflight |
| 立体を解析 | Analyze 3D |
| 設定画の目印に合わせる | Match drawing |
| 不足する角度の資料を提案 | Suggest missing views |
| 奥行き用ID | Depth from ID |
| 元の画像を含むZIPを作成 | Pack ZIP with originals |
| 届いた画像を登録 | Register generated reply |
| 一覧ID | Sheet ID |
| 一覧から1枚を登録 | Add panel from sheet |
| 確認メモ | Review note |
| 向きと切り抜きを確認済み | I verified the view and crop |
| 位置合わせにも使う | Also allow alignment |
| 承認 | Accept |
| 確認メモを添えて再依頼 | Retry with review note |
