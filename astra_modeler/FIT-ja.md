# Reference Fit の使い方　0.7.0

設定画の一部分と、同じカメラで見えるメッシュを比べる機能です。例ではライラの前髪と虹彩を使います。計測と提案の処理は元のモデルを保存・更新しません。反映する案は Studio で選択します。

## まず同梱例で試す

1. Blender 4.3 以降で拡張 ZIP をディスクからインストールします。0.6 と同じ拡張 ID なので、両方を使い分ける場合は Blender のユーザー環境を分けてください。0.6 の ZIP と制作中のファイルは保存しておきます。
2. オブジェクトモードで 3D ビューの **N → Astra → Astra • Reference Fit** を開きます。**Output** は保存場所を指定します。未保存のシーンで相対パスを使うと Blender の一時フォルダに出力します。
3. **Built-in → Examples → Try Lyra • Temporary demo** で、一時シーンに同梱の `courier.json` を組み、基準・全量・半量と、必要な場合だけ 4 分の 1 の補正を調べます。作業中のキャラクターを差し替えません。進捗が消えたら次へ進みます。
4. **Open report folder** の `index.html` をブラウザで開きます。冒頭の画像で前髪の形を確認し、各候補の輪郭・重なりと斜めから見た虹彩の露出を比べます。基準を超えて悪化した項目があれば保留です。髪に隠れている画素を指すと部品名を確認できます。
5. デモから制作に移る場合は Astra Studio の **Best recipe** から `demo/character/courier.json` を読み込み、未使用の名前で組み立てます。**Lyra Hair** または **Lyra Eyes** は計測用のプロジェクトとガイドを読み込むボタンです。Studio の標準サンプル `demo/studio/lyra.json` は別の造形です。

## OpenCV を使うとき

標準の色採取、連結領域抽出、輪郭距離、IoU、重心、補正案は追加インストール不要です。OpenCV を選ぶと、HSV 色域と GrabCut による切り分け、突出・不足の場所の特定、毛先の対応点からの形状提案を使えます。OpenCV の wheel を Blender に直接入れる必要はありません。

信頼できる外部 Python で専用環境を作ります。下は Python 3.12 用の検証済み構成例です。依存パッケージの取得は初回のセットアップだけです。計測・提案・HTML はオフラインで動作します。

~~~bash
python3.12 -m venv .astra-cv
.astra-cv/bin/python -m pip install --only-binary=:all: numpy==1.26.4 opencv-python-headless==4.11.0.86
.astra-cv/bin/python -I -c "import cv2, numpy, sys; print(sys.executable, cv2.__version__, numpy.__version__)"
~~~

Windows PowerShell では次のように実行できます。

~~~powershell
py -3.12 -m venv .astra-cv
.\.astra-cv\Scripts\python.exe -m pip install --only-binary=:all: numpy==1.26.4 opencv-python-headless==4.11.0.86
.\.astra-cv\Scripts\python.exe -I -c "import cv2, numpy, sys; print(sys.executable, cv2.__version__, numpy.__version__)"
~~~

- Blender ではアドオンのプリファレンスにある **OpenCV Python** に、表示された Python 実行ファイルの絶対パスを指定します。仮想環境のパスをそのまま使います。サイドバーの **Backend → OpenCV → Test OpenCV worker** で小さな正解画像を計算し、バージョンを確認できます。
- CLI ではその Python から `agent.py` を起動して `--backend opencv` を付けます。`-I` でワーカーを起動するので、利用者のサイトパッケージだけにインストールしたモジュールは見えません。`opencv-python` 系の複数の配布物を同じ環境に入れないでください。
- 実行ファイルの指定は CLI の起動元またはアドオン設定で管理します。プロジェクトや .blend に Python パスを埋め込みません。対象の画像領域、二値配列、測定条件が一時フォルダを介して同じマシンの外部プロセスに渡ります。ワーカーはネットワークを要求しません。実行環境自体は信頼するものを選んでください。
- ワーカーが使えない場合、OpenCV 指定のまま別方式に切り替えることはありません。標準版に戻すには **Built-in** を選び、HSV や GrabCut を使う部位に通常の色採取または手動マスクを用意してください。

### 同じ条件を維持するには

結果IDは計測値を含みます。比較時は OpenCV、NumPy、モデル、カメラ、マスクをそろえてください。OpenCV の正確なユークリッド距離変換では、CPUにより最下位ビットが変わり得る Intel IPP の経路を呼び出し中だけ外します。判定の許容幅は変えません。異なるバージョンやOS間での完全一致は保証していません。

## 操作中のジョブ

Reference Fit の計測、提案、プラン検査、ガイド作成、比較、再評価、ワーカー診断は、サイドバーから実行するとローカルの別プロセスで処理されます。未保存の形状も開始時点で複製します。複製中は一時的に待ち時間が発生し、出力先には複製と結果の空き容量が必要です。Studio のレンダーとステージ自体の作成は従来どおりです。

- 同時実行は 1 件です。進捗表示の **Cancel job** で停止できます。完了時だけ結果を新しいフォルダに公開します。
- 入力欄や選択を変えた場合は **Open earlier snapshot** に開始時点の結果を分けて保存します。履歴は自動追従しません。外部ファイル、形状、ポーズを編集したら、改めて計測してください。
- Studio 送信、比較レンダー、反映の各段階でガイド、マスク、選択、レシピ、候補を照合します。古い候補は新しい入力で計測し直します。バックグラウンド実行時の Python と CLI は終了まで待ちます。

## 自分の設定画を登録する

`Project` は既存の `astra-project-1` です。計測に使う各 `references` に、元の絵の `image`、必要なら `crop`、正投影の向き `view`、中心 `center` と 1 ワールド単位当たりの画素数 `scale` を指定します。例は同梱ライラの正面拡大図です。

~~~json
{
  "format": "astra-project-1",
  "references": [{
    "id": "face", "image": "reference.png", "trust": "original",
    "view": "front", "crop": [744, 0, 792, 1024],
    "center": [0, 0, 8.63], "scale": 380
  }]
}
~~~

- `crop` は元の画像上で左上を原点とする `[x, y, 幅, 高さ]` です。測定範囲・除外範囲・サンプル点はこの切り抜きの左上から数えます。右と下が正方向です。サンプル点は整数、重心は画素中心の 0.5 を加えた値です。
- アンカーまたは外接枠で校正する場合、基準モデルで一度 `align` を実行します。その `alignment.json` を **Alignment lock** または `--lock` に指定し、全候補で同じファイルを使います。カメラと画像が合わないときは、先に校正を確認してください。
- 参照は計測用に受理された原画または承認済みの画像に限ります。`generated` の補助図、未承認の画像、`isolated`、法線図や構造専用図は Fit の測定に使えません。既存の Align の受理条件は維持しています。

### ブラウザでガイドを作る

1. サイドバーの **Project** を選び、**Ref IDs** に例として `face portrait` のように参照 ID を空白区切りで入力します。**New guide → Open guide folder** で作成した `index.html` をブラウザで開きます。
2. 上部で編集する部位を選びます。計測対象を選んで設定画の範囲をドラッグし、明るい色から影色まで数点を採取します。前髪では毛先と肌の境界が入る範囲を囲みます。虹彩は左・右を別々に、端にかからないように囲みます。左右はキャラクター基準です。
3. 眉や飾りが混ざる場合は **除外範囲** で囲みます。GrabCut は **前景 ＋** と **背景 −** の両方を各 5 点以上なぞります。ブラウザ上の緑色は色の近さの概算です。最終抽出は計測後、レポートの **抽出** で確認します。
4. **この範囲を追加** を押し、必要なだけ繰り返します。`fit` は調整、`guard` は悪化の監視、`report` は検証専用です。別の角度を検証用に残すには、そのビューの全測定を `report` にします。役割は試行前に決めておきます。
5. **ガイドを保存** で JSON をダウンロードし、サイドバーの **Fit guide** に指定します。画像・切り抜き・カメラを変更したらガイドを作り直します。

### 前髪を 3D ビューで選ぶ

1. 髪用の **Fit guide** を指定し、**Fringe locks → Load** を押します。ガイドの `locks` が動かせる範囲です。未指定なら Crest、Parting、Wispy が対象です。
2. オブジェクトモードの単一ビューで **Pick in 3D** を押し、表面を左クリックして切り替えます。選択中は緑、カーソル下は橙です。帽子などの奥には届きません。Enter で確定、Esc で復元します。Blender 自体のオブジェクト選択は変えません。
3. 一覧のチェック、**Only**、**All**、**None** も使えます。すでに選択したメッシュを使う場合は **Use selected** を押します。仕上げシーンでは **Edit these in source** で選択を原型へ渡します。
4. 対象を絞ると、変更できるのは選んだ毛束だけです。画面内の計測領域は変わりません。選択外への変更を含む明示プランも拒否します。**Use guide** で追加制限を解除し、**Reload** で変更したガイドを読み直します。
5. 選択を別のガイドにするには **Save as new guide** を使います。外部マスクへの相対パスを含む場合は元のガイドのまま選択を保持してください。マスクのブラシ修正を再利用するときも元のガイドと選択を併用します。

**選択中の小窓**　M で設定画全体、対象範囲の拡大、非表示を切り替えます。計測する部位が複数あるときは Tab で次へ進みます。計測前は緑の枠が対象範囲で、暗い部分は除外領域です。**Measure** または **Recheck finish** を実行してから再び **Pick in 3D** を開くと、元の形を投影した差分を確認できます。橙は不足、青は張り出し、緑は重なりを示します。OpenCV の白い輪は、許容幅を超える領域のうち、ずれの合計が最も大きい領域の代表点です。

小窓は直近の計測時点を表示します。選択する毛束を変えても、計測対象は同じです。手で形状やポーズを編集したときは再計測してください。画像やガイドが変わった場合、前の計測による提案は再計測まで転送できません。グラフィックス環境が小窓に対応しない場合も一覧とクリックで選べます。

### 計測と修正

**Measure** でまず元の形を測ります。**差分** の橙は設定画だけ、青はモデルだけ、緑は重なり、濃色は測定から除外した範囲です。**輪郭** で境界と原画を重ねます。3D の画像は頂点色と簡易照明によるプレビューで、判定には最前面の三角形が属するメッシュ名を使っています。

誤抽出があればレポートの **設定画のマスクを修正** から塗る・消す・取り消しを使います。**修正前・変更箇所・修正後** で比べ、追加した画素数と削除した画素数を確認します。変更箇所の緑は追加、桃は削除です。**修正を保存** した JSON は **Mask edits** または `--corrections` に指定して再計測します。ブラウザ内での編集だけでは表示中の測定値は変わりません。旧版と新版を比べるときは両方に同じ修正を指定します。

OpenCV では許容幅を超えた連結領域を面積と距離から並べ、各種類で最大 4 件を示します。レポートの **突出**・**不足** をクリックすると差分上の範囲と位置を確認できます。部品名はその画素で見えているものです。例えば髪が足りない場所では顔が表示されます。表示した部品を動かせば直るとは限りません。ブラシ編集後は対象の案内を止め、再計測を促します。

**Track fringe contours** は髪の **Suggest** に使う OpenCV のオプションです。毛先付近の輪郭を双方向に追跡し、直線に近い場合は対応する輪郭の法線を照合します。矢印は画像上の推定変位、数字は採用した点数と検査した点数です。元のカメラと頭の向きから、毛先の左右・上下の変更を解きます。奥行きは固定し、各ステップを最大 0.06 ローカル単位に抑えます。手掛かりのない方向、矛盾する画角、微小変位は保留します。従来の上下方向の提案も選べます。

**Suggest** は左右の虹彩または名前付きの前髪を調整します。**Max rounds** は 1～3 で、1 回に全量と半量を試します。各案で実メッシュを組み直すので、最初は 1 を推奨します。**Test plan → Evaluate plan** は既存の Studio プランを比較します。Studio の **Custom plan** に渡るのは通過した案のみです。**Send plan to Studio** を押した後、**Render comparison** で見た目を確認し、採用する ID を選んで **Apply checked choice** を実行します。制作中の .blend は別名で保存してください。

複数の毛束を追跡し、まとめて動かした案がすべて保留になった場合、対応点の残った割合と推定移動量から最大 2 本を選び、1 本ずつ半量で試します。動かす範囲は選択した毛束の内側です。すべての必須部位と遮蔽・リグの検査をやり直し、通過した候補だけを Studio に送れます。

**Keep generated bone hierarchy** は初期状態でオンです。全身の補正候補とプランについて、実際のリグ生成に使うボーン名と親子関係を比較します。全量と半量で通過案がなく、保留理由にボーンの増減や親の変更があるときだけ、自動提案は 4 分の 1 の移動も試します。入力したプランには候補を追加しません。ライラは半量で `Hair.Crest.A` と `Hair.Crest.B` がなくなり、4 分の 1 で残ります。構成の変更を意図している場合はオフにするか CLI の `--allow-rig-change` を使います。その場合も変更点は記録します。リグ計算に失敗した案は常に保留します。

これで確認できるのは Astra が生成する全身用リグの構成です。ボーンの位置、ウェイト、外部で編集したリグとの一致、既存モーションの再生結果は保証しません。仕上げは別名で保存して再検査します。旧版で出した候補を使うときは、その `plan.json` を `--plan` で再評価してください。従来の Studio は既存プランの互換性を維持しています。

**Check ±1 px** は OpenCV を選んだ状態で **Suggest**、**Evaluate plan**、一時デモに使えます。必須の各ビューで参照マスクを X・Y とも −1、0、+1 px 動かし、全条件で基準を満たす案だけを残します。1 ビューは 9 通り、2 ビューは 81 通り、最大 3 ビューで 729 通りです。1 枚の中の測定箇所はまとめて移動し、検証専用のビューは含めません。切り抜きと除外範囲の共通部分で測り、造形自体は固定します。これは小さな位置ずれへの感度を見る任意の厳しい検査です。回転、倍率、抽出色の誤りは別途確認してください。

仕上げシーンでは **Measure** で現在の形を計測します。現在のフレームと表示状態で評価したメッシュを固定し、各参照の正投影を計算します。セル調の輪郭線用メッシュも形状に含めるため、輪郭の太さで値が変わります。仕上げカメラを動かしたときのドライバー変化、透明シェーダーや最終レンダーの色は再現しません。レシピからの再構築では仕上げシーンに追加した小物やポーズは入りません。比較する 2 モデルは同種の入力を使います。

**Compare with** に以前の計測フォルダを指定し、**Compare baselines** で 2 件の基準形状を比べます。計測条件、マスク、画像の整合性を検査します。候補フォルダをそのまま比較したい場合は、対象の `recipe.json` で先に Measure を実行します。

### 仕上げを再評価する

1. 原型の **Finish review → Recheck after creating stage** をオンにして **Make stage** を実行します。既存ステージでは **Recheck finish** を押します。最初は原型、Astra の輪郭線だけを外した仕上げ、実際の仕上げを比較します。
2. 結果が出たら **Use as finish baseline** で基準を指定します。原型とガイドが対応していれば **Earlier finish** が原型側にも引き継がれます。前の出力フォルダを直接指定しても構いません。
3. 原型で補正候補を選び、別のステージを作って再評価します。Fit から Studio に送り反映した場合は **Proposal** に候補フォルダが入ります。ほかの編集も加えた場合はこの欄を空にし、改訂版のレシピ全体で比較してください。
4. **Open recheck → index.html** の表で部位を選びます。旧版と新版で、原型の改善が仕上げ後も残ったか確認します。輪郭誤差と F1 の方向が食い違う場合や、リグ・ポーズ・可視設定などの差がある場合は内容を確認してください。変更の自動適用は行いません。
5. **追加視点での虹彩の見え方** を開きます。設定画の方向と重ならない最大 6 方向について、顔だけのときに見える虹彩のうち、仕上げ後も見える割合と遮った部品を示します。線なしと仕上げの差を見て、輪郭線の影響を確認します。顔だけで 24 画素未満なら数値を出しません。この表は候補の採否と独立した参考情報です。カメラ連動の変形は検査時の状態に固定されます。

前提は同じ画角、マスク、測定領域とフレームです。旧版には `fit-recheck` の出力を推奨します。`fit --stage` の出力も使用できますが、原型の前後や旧版のリグ・ポーズ条件は取得できません。別のステージを比較する場合はシーン名を正確に指定します。

## CLI で再現する

拡張 ZIP を別フォルダに展開して `agent.py` の隣から実行する Bash の例です。Codex 版は `astra-modeler/scripts/astra_modeler` が同じ構成です。Blender 実行ファイルの位置は `BLENDER` で指定できます。出力先は常に未使用のフォルダ名を指定します。

~~~bash
# ガイド作成画面と標準版での計測例
python agent.py fit-guide --project demo/character/project.json --refs face front -o guide-editor
python agent.py fit --recipe demo/character/courier.json --project demo/character/project.json \
  --guide demo/fit/hair.json --suggest --rounds 1 -o hair-a

# OpenCV を利用し、最大 3 回の補正を試す
.astra-cv/bin/python agent.py fit --recipe demo/character/courier.json \
  --project demo/character/project.json --guide demo/fit/hair.json \
  --backend opencv --suggest --stability --rounds 3 -o hair-b

# 動かせる 2 本だけを指定して輪郭を追跡
.astra-cv/bin/python agent.py fit --recipe demo/character/courier.json \
  --project demo/character/project.json --guide demo/fit/hair.json \
  --backend opencv --locks Crest Wispy --suggest --flow --stability -o tracked

# 判定を通った案が存在するときだけプランが生成される
python agent.py studio --recipe demo/character/courier.json --part hair \
  --plan hair-b/plan.json --views front left right upper_l upper_r bare \
  --size 320 --samples 4 -o review

# 前回と今回の基準モデルで、抽出マスクや測定結果が一致するか調べる
python agent.py fit-compare hair-a hair-b -o paired
~~~

保存済みファイルの例です。`--stage` は Blender 上の正確なシーン名です。省略すると、編集用シーンの保護対象部品を確認してからレシピを再構築します。

~~~bash
python agent.py fit model.blend --name Lyra --project project.json --guide guide.json -o measured
python agent.py fit model.blend --name Lyra --stage 'Astra • Lyra • Cel' \
  --project project.json --guide guide.json -o saved-stage

# 旧版と新版を同じ条件で再評価。提案から変更がなければ新版に --study tracked を追加できる
.astra-cv/bin/python agent.py fit-recheck original.blend --name Lyra \
  --project project.json --guide guide.json --backend opencv -o finish-before
.astra-cv/bin/python agent.py fit-recheck revised.blend --name Lyra \
  --project project.json --guide guide.json --backend opencv \
  --baseline finish-before -o finish-after
~~~

## JSON の項目

`demo/fit/hair.json` と `demo/fit/eyes.json` を元に調整できます。手書きの最小例です。

~~~json
{
  "format": "astra-fit-1", "part": "hair", "locks": ["Crest", "Parting", "Wispy"],
  "targets": [{
    "id": "fringe", "ref": "face", "match": "Hair.*", "goal": "contour", "role": "fit",
    "roi": [296, 256, 179, 190],
    "source": {"samples": [[320, 281], [379, 358]], "radius": 34, "close": 1, "largest": true},
    "ignore": [[296, 336, 50, 110], [445, 331, 30, 115]]
  }]
}
~~~

| 項目 | 意味 |
|---|---|
| `part` | Studio の部位。自動案は `eyes` と `hair`。それ以外の部位は計測と既存プランの比較が可能。ライティングや色だけの変更は形状指標に現れない |
| `frames` | ガイド作成画面が保存する、参照 ID ごとの画像・画角情報のハッシュ。手書きでは省略可能 |
| `adjust` | 目の自動案で動かす項目。既定は `["spacing","eye_height"]`。`"gaze"` は明示した場合のみ |
| `locks` | 前髪の候補。Crest、Parting、Wispy、LeftArc、RightArc、Comma から選ぶ。既定は最初の 3 本 |
| `match` | キャラクター名を除いた部品名またはパターンの配列。例は `Hair.*` と `Face.L.Eye.Iris`。各パターンにメッシュが必要 |
| `roi` と `ignore` | 省略時は切り抜き全体を使用。矩形は `[x,y,幅,高さ]`。外周 1 画素と除外域に接する境界は輪郭比較に含めない |
| `goal` | `contour` は双方向の最近傍距離の平均。`center` は重心間距離。単位は参照の px |
| `tolerance` と `min_pixels` | 輪郭 F1 の許容幅は既定 2 px。対象の最小面積は既定 8 px |
| `source` | 参照マスクの作り方。下のいずれかを指定 |

- `{"samples":[[304,400]],"colors":["274056"],"radius":39,"largest":true,"close":1}` は採取点または 6 桁の RGB 値から、8 bit sRGB 空間で半径内の画素を選びます。`close` は正方形カーネルの半径 0〜6、`largest` は最大の 4 連結領域のみを採用します。
- `{"hsv":[[[76,45,42],[126,255,255]]],"close":1,"largest":true}` は OpenCV 専用です。H は 0〜179、S と V は 0〜255 の両端を含む範囲です。赤のように色相の端をまたぐ場合は 2 範囲を列挙します。RGB の指定と併用できません。
- 色指定に `"grabcut":{"foreground":[...],"background":[...],"iterations":3}` を追加すると色の初期値と前景・背景の確定点から再分割します。各クラスの点は重複を除いて 5〜64 個、反復は 1〜5 回。OpenCV 専用です。
- `{"mask":"hair.png"}` は原画全体または参照の切り抜きと同サイズの白黒 PNG をガイドからの相対位置で読みます。白が対象で、赤チャンネル 128 以上かつアルファ 0.5 以上を採用します。`sha256` を追加してファイル変更を検知できます。

### 判定と出力

- `fit.json` の `selected_locks` は追加の選択制限、`solver=contour_flow` は輪郭追跡を示します。`defects` と `flow` の座標は測定領域の左上から右・下が正です。`axis` がある場合に測定できる変位はその軸への射影です。
- `recheck.json` は仕上げ、比較条件、各部位の警告を保存します。`before_gain` は原型の改訂、`after_gain` は仕上げの改訂、`ink_effect` は輪郭線を足した効果です。これらは正の値が改善です。単独の仕上げでは比較元が原型になります。`recipe`、`finished`、該当すれば `without-ink` のフォルダに各計測が残ります。

- `fit.json` に基準と各候補の数値、差分の大きい部品、可視率、理由、入力と成果物のハッシュを保存します。`index.html` 単体で表示できます。**設定画の切り抜きや部品名が HTML に含まれる**ため、共有時に確認してください。
- `base/` と各候補のフォルダには `recipe.json`、`pieces.json`、画角別の `*.ids.png` と `*.preview.png`、部位別の `*.model.png` と `*.diff.png` が入ります。ID は R + 256G + 65536B で復号し、0 は背景です。基準にだけ `*.crop.png`、`*.ref.png`、`*.mask.png`、`*.valid.png` を保存します。
- `inspection.json` はレシピ再構築時の形状検査です。仕上げシーン計測はレシピ検査と自動提案を実行しません。`pair.json` は同じ測定条件での比較後 − 比較前を記録します。
- `plan.json` は基準と直前の案を両方チェックし、基準を満たした候補がある場合だけ作ります。`--plan` を指定すると最大 6 件の Studio 候補を同じ条件で検査できます。`--suggest` との併用はできません。
- 既定の `limits` は `gain_px=0.15`、`slack_px=0.35`、`iou_loss=0.01`、`visibility_loss=0.05`、`iris_visible=0.75` です。画素数が少ない場合や測定範囲が虹彩にかかる場合は補正を保留します。これらは試用の初期値で、すべての作画に共通の合格点ではありません。
- 参照の画角ずれ、眉と髪の混同、隠れている瞳、輪郭線の太さが結果に影響します。良い値だけで同一性や好みを判断できません。元画像とレンダー、反対側のビューを確認して採否を決めてください。
