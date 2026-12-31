# Astra Modeler 0.18.0　制作ごとの衣装と表情

プロジェクト固有のメッシュや表情を JSON に書き出すと、アドオンの内部関数を変更せずに次の稿へ引き継げます。公開入口は `astra_modeler.api` です。Python の登録処理は標準ライブラリで動きます。シーンを作る処理から Blender が必要です。

## 付属の作例を再生成する

配布物の `singer.json`、`concert.json`、`finish.json`、`guide.json` を同じ作業フォルダーに置きます。ナオのゲーム調の作例に、金の縁、宝石、5母音、後頭部の飾り束を追加しています。コマンドの `agent.py` は展開したアドオン内の絶対パスに読み替えてください。各出力先には新しい名前を使います。

~~~sh
python agent.py doctor --recipe singer.json --extension concert.json --guide guide.json -o stage
python agent.py atelier --recipe singer.json --extension concert.json --guide guide.json --edits finish.json --views front face profile nape --glb --require-pass -o stage
python agent.py atelier stage/model.blend --pose wave --expression Vowel.O=0.85 --expression Look.L=0.3 --expression Blink=0.4 --views face hand -o check
~~~

Blender では「読み込み・保存」で先にレシピを読み込み、「衣装・表情パック」で `concert.json` を選び「JSON を登録」します。「別シーンに生成」を押し、「表情」で操作します。登録中に「レシピを新規保存」を使うと、登録済みで必要なパックを隣の `extensions` フォルダーへ書き出します。パックを登録せずに保存するとレシピの参照だけが残ります。登録は開いているファイルの作業中だけ有効です。別のファイルを開いた後に**再生成**する場合は登録し直してください。保存済みのモデルを開いて動かすだけならパックは不要です。

## 実際の毛束を読み、保存シーンを調整する

Blender の Python から、モデルを表示しているオブジェクトモードで呼び出します。`api` はインストールした拡張の `api` モジュールです。次の例はソースを Python の検索パスに置いた場合です。

~~~python
import bpy
from pathlib import Path
from astra_modeler import api

ctx = bpy.context
lock = api.hair_sections(ctx, ["RWing"])["locks"]["RWing"]
print(lock["root_m"], lock["tip_m"], lock["child_parts"])
for station in lock["sections"]:
    print(station["s"], station["width_mm"], station["thickness_mm"])

plan = {
    "format":"astra-adjust-1", "id":"ear-01",
    "hair":[{"region":"ear", "locks":["RWing"], "back_mm":3, "hold_view":"face"}],
}
changes = api.adjust(ctx, plan, preview=True)
print(changes["parts"], changes["moved_vertices"])
if changes["moved_vertices"]:
    api.adjust(ctx, plan)
api.capture_poses(ctx, Path(bpy.path.abspath("//check-arms")), samples=4)
~~~

- `api.hair_sections(context, locks=None, posed=False)` は実際のメッシュをワールド座標のメートルで返します。`posed=True` では評価後の変形を使い、輪郭用の殻を外します。`centerline_m` は各断面の中心、`root_m` と `tip_m` は始点と先端、`child_locks` と `child_parts` は枝と子部品、`fixed` は毛束本体に含まれない髪の部品です。
- 各断面の `vertices_m` は実際の頂点列です。`start` 以上 `stop` 未満がオブジェクトの頂点番号です。`s` は長さで正規化した位置、`t` は生成時の位置、`across` と `normal` は幅と厚みの軸です。独立した編み込みでは3本全体で中心と幅を計算します。主列は `vertices_m`、残り2列は `plaits_m` で読み取れます。標準の三つ編みは3束にそれぞれ名前があり、リボンと留め金が3本の先端の平均移動量に追従します。番号はその密度に限ります。対応が失われたリメッシュや並べ替えは拒否します。
- `api.adjust` はプレビューまたは適用した内容を返します。ディスクには保存しません。オブジェクトの共有メッシュは単一ユーザーにしてから編集してください。基準形状の変化量をすべてのシェイプキーに加え、キー間の差分を保ちます。既存のボーンや手塗りは作り直しません。手を入れたシーンは .blend として別名で保存します。
- `api.capture_poses` は出力先に新しいフォルダーを指定します。`poses` を省くと腕の4姿勢、`poses=["current"]` なら保存姿勢を使います。例えば `views=["face","opposite"]` と `trace_locks=["RWing"]` の組み合わせで投影した中心線が分かります。`render=False` なら JSON のみ、`against=Path("before")` なら対応する撮影結果と比較できます。処理後に表示、カメラ、姿勢を戻します。

### 毛先の飾り

`kind` が `mesh` の装飾は `space` を `head`、`anchor` を `Hair.RWing`、`weights` を `surface` にすると、その束のウェイトを使い、仕上げ時も束に追従します。後付けでは `hair` の一行に `"attach":{"Costume.Bead":"RWing"}` のように書き、`locks` に対象を含めます。登録済みの部品だけ指定できます。同じ部品を後で調整するときもこの対応を利用します。

束の中心線に最も近い位置を求め、移動と向きの変化を飾り全体に渡します。`hold_view` 指定時には向きを維持します。飾りの形を潰さず、動かしたくない飾りは `exclude` で除外できます。`attach` は仕上げ中の連動です。アニメーションの取付先を変更したい場合はパックの `anchor` と `weights` を指定して作り直します。

### 衣装の正負モーフをGLBに出す

衣装の相対シェイプキーに負の値を使い、取り込み先が0〜1だけを受け付けるときに `--glb --split-morphs`、または `api.export(ctx.scene, path, split_morphs=True)` を選びます。通常の出力では分割しません。最小値が負の衣装キー `Cape.Swing` は `Cape.Swing.Pos` と `Cape.Swing.Neg` になり、対応表を `mesh.extras.astraSignedMorphs` に保存します。元の値を `v` とすると、それぞれ `max(v,0)` と `max(-v,0)` を渡します。元の絶対値が1を超えると、0〜1限定の環境では全域を表せません。

顔の表情キーはそのままです。分割後の名前が既存キーと衝突するとき、または衣装と顔が同じ名前を使うときは名前を分けてください。任意のアニメーションを自動で変換する処理は含みません。

## まずボタンで作る

「読み込み・保存 → 衣装・表情パック」で、パック ID を決めます。新しいパックの既定名は `stage` です。

1. 「5母音を追加」で歌唱口を一括登録します。設定済みの母音は維持します。「袖口の縁」では太さと位置を調整して「両袖の縁を設定」を押します。標準の袖口がある衣装で使えます。
2. 「口形を編集」で `Vowel.A` などを指定し、「表情の値を読み込む」を押してから開き・幅・丸み・笑みを調整します。新しい表情名でも「下書きの表情に反映」できます。新規パーツや表情を追加したら「別シーンに生成」します。
3. **すでに生成してある表情の微調整**には、別の操作「このシーンの口形だけ更新」を使います。現在のシーンをメモリー上で直接変更します。作業ファイルを複製してから実行してください。保存したモデルを開き直した場合は「現在の生成条件を読み込む」を使い、元のパックを登録してから調整します。
4. 「レシピとパックを保存」を押します。新しいフォルダーに設定と対応する JSON が保存されます。手直ししたシーンは Blender でも別名で保存してください。

## レシピから手早く派生版を作る

`revise` は Blender を起動せず、元ファイルを残して次の稿を作ります。標準袖口のある `design.json` から始める例です。

~~~sh
python agent.py revise --recipe design.json --vowels --cuffs -o stage1
python agent.py revise --recipe stage1/recipe.json --extension stage1/extensions/stage.json --expression Vowel.A mouth=0.93 smile=0.46 --garment Braid.R radius=1.1 -o stage2
python agent.py atelier --recipe stage2/recipe.json --extension stage2/extensions/stage.json --views face hand front --glb -o show
~~~

`--pack` で編集対象を選びます。省略時は `stage` です。`--extension` は必要なファイルごとに指定します。`--guide` があれば計測 JSON もコピーします。結果の `atelier_args` は次の生成に引き渡す引数の配列です。プロジェクトの Python からは `updated, new_recipe = project.revise(recipe, "stage", vowels=True, cuffs=True)` と呼び、`updated.save(new_recipe, "extensions")` で保存します。

既存パックは内容が変わると末尾の版が上がり、参照ハッシュも更新されます。外部で直接編集した JSON を意図的に採用するときは、差分を確認して `revise --pack concert --adopt` のように対象を明示します。通常の `atelier` は内容が違うパックを受け入れません。

## 仕上げ後の口形だけ直す

~~~sh
python agent.py retune stage/model.blend --extension stage/extensions/concert.json --pack concert --expression Vowel.A mouth=0.93 smile=0.46 --expression Vowel.U mouth_width=0.69 --glb -o tuning
~~~

`retune` は元の制作シーンを開き、指定した表情の既存キーに、変更前後の造形の差分だけを足します。中立顔、別の表情、衣服、髪、ボーンを再構築しません。調整できるのは `mouth`、`mouth_width`、`mouth_shape`、`smile` です。複数のパックが必要な場合はすべて指定します。

- 新しい `model.blend`、`recipe.json`、`extensions`、変更部品を記録した `changes.json` が出ます。`--glb` を付けると `model.glb` と `model.html` も出ます。「口元」を選び、2表情を「移り変わり」で混ぜると途中の形が見られます。表示操作は GLB に書き込まれません。
- 対象は元の対応点と相対シェイプキーが残っている、ほかのオブジェクトとデータを共有していない部品です。頂点の並びを変えたり、既存のキーを削除したりした場合は新しい稿を生成します。元の表情への手作業の補正値は差分として残るため、変更後に動きを目で確認してください。
- `audit` は `not_run` です。最終版で通常の検査を行うには `python agent.py atelier tuning/model.blend --views face profile front --glb --require-pass -o reviewed` を使います。元の原画ガイドは別に保持してください。

## 最小のパックを書く

次のコードは Python または Blender のスクリプトから実行できます。ソース版ではリポジトリのルートを、Codex 版では展開した `astra-modeler/scripts` を Python のモジュール検索先に含めてください。Blender にインストール済みなら、標準のユーザー用リポジトリでは `from bl_ext.user_default.astra_modeler import api` を使います。

~~~python
import json
from astra_modeler import api

project = api.Registry()
pack = api.extension(
    "stage", "1.0.0",
    garments={"Trim": {
        "kind": "cuff_trim", "anchor": "Arm.R.Cuff", "role": "gold",
        "position": 0.52, "radius": 1.3,
        "check_against": ["Body.Skin"], "max_gap_mm": 2
    }},
    expressions={"Vowel.A": {"mouth": 0.88, "mouth_width": 0.97, "smile": 0.55}}
)
recipe = {"name": "Solo", "extensions": [project.register(pack)]}
for name, data in [("stage.json", pack), ("solo.json", recipe)]:
    with open(name, "x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
~~~

~~~sh
python agent.py atelier --recipe solo.json --extension stage.json --expression Vowel.A=1 --views front face hand -o solo
~~~

次は Blender の Python で、上の登録から続ける例です。作り直すときは新しいレジストリに `project.load("stage.json")` で明示的に登録します。

~~~python
import bpy
from pathlib import Path

scene, info = api.build(bpy.context, recipe, registry=project)
api.pose(bpy.context, {"Blink": 0.2, "Vowel.A": 0.8})
report = api.inspect(bpy.context)
print(report["status"], report["errors"], report["review"])
if report["passed"]:
    exported = api.export(scene, Path("solo.glb"))
    print(exported["targets"])
~~~

- `api.extension` の戻り値は `astra-extension-1` 形式の辞書です。`register` と `load` は `id`、`version`、`sha256` を返します。名前は英字で始まる半角英数字と `_ - .` で付け、識別子は32文字以内、衣装は28文字以内、表情は31文字以内です。版は `1.0.0` などの完全な指定です。
- レシピに必要な識別子と版を記載します。ハッシュを省略して読み込んだ場合も、出力レシピには登録時の値を記録します。ハッシュはキーを並べ替えた JSON 内容に対する値です。ハッシュに信頼性の判定機能はありません。出所を確認したファイルを選んでください。レシピからコードの検索や実行は行いません。
- CLI での新規生成ではパックごとに `--extension` を繰り返します。保存したレシピと `extensions` 内の JSON で、同じ版の手続き的な生成を再現できます。後から手作業で加えた造形・材質・アニメーションの基準は保存したシーンです。
- 未登録・版違い・内容違いは `missing_extension`、`extension_version`、`extension_content` として、必要な名前付きで返します。Python では `project.save(recipe, "extensions")` で必要なパックだけを新しいフォルダーへ書き出せます。1つの JSON の上限は32 MiB。登録上限は16パック、合計64衣装・24追加表情、独自メッシュ合計12万頂点・24万面です。

## 衣装とウェイト

| 項目 | 指定 |
| --- | --- |
| `kind` | `cuff_trim` は標準の袖口の外側に沿う縁取り。左右の `Arm.R.Cuff` または `Arm.L.Cuff` を使います。`position` は袖口の列に沿った位置 0.04〜0.96、`radius` は作図単位で 0.12〜1.9 です。 |
| `mesh` | 自作の場合は `kind` に `mesh` を指定し、`vertices` に [本人の左、後方、下方] の作図座標、`faces` に0始まりの三角形か四角形の頂点番号、`weights` に下記の方式を入れます。座標と部品は `surfaces.json` と `paint-map.svg` で確認できます。 |
| `space` | 体型の変形をかける領域です。既定は `torso`。ほかに `head`、`arm`、`foot`、`shorts`、`leg` を選べます。 |
| `anchor`・`role` | 取付先の標準部品名とパレットの役割です。例は `Uniform.Top` と `gold`。登録した部品名には `Costume.` が付きます。 |
| `weights` | `surface` は取付先の最近傍三角形から補間します。固定する場合は `Chest` 等の骨名。手動の場合は頂点ごとに `{"Chest":0.8,"Spine":0.2}` 等の辞書を並べ、各頂点で1〜4本、合計1にします。 |
| `check_against` | 接触を避けたい標準部品の配列です。意図して重ねる取付先を除き、最大12個です。 |
| `max_gap_mm` | 取付先との許容間隔は既定2 mm。交差すれば0、ほかは最も近い衣装頂点から取付面への距離で概算します。部品全体の密着や、すべての接触を保証しません。 |

`audit.json` の `poses.*.garment_mounts` と `free_edge_contacts` を確認します。`extensions` には必要な版、部品ごとの骨、監査対象、表情の定義が入ります。`extension_issues` は欠けた部品やドライバーなどの技術的な異常を記録します。GLB にはメッシュの `extras.astraExtensions` に同じ定義を残します。

## 表情と最終確認

`mouth`、`mouth_width`、`mouth_level`、`mouth_shape`、`smile`、`lip_bow`、`brow`、`brow_arch` は完成時の目標値です。値域は `atelier/settings.py` の `LIMITS["face"]` に従います。形状の頂点対応を維持できる範囲の表情を扱います。標準7系統に作例の5母音を加えると12系統です。`api.pose` は指定しない値をゼロに戻します。表情グループは合計1以内、左右視線の合計も1以内で、瞬きは独立しています。Blender のスライダーを直接操作する場合も同じ範囲に収めてください。

`status.overall` は `failed`、`needs_review`、`visual_pending` の順で優先されます。`technical`、`review`、`visual` と件数もそれぞれ確認します。制作側の目視判断は別に記録します。書き出しはバインド姿勢の GLB です。顔、目線、屈曲、衣装の接触は使用先の環境でも確認してください。
