# Astra Modeler 0.6.0　設定画から立体と動きへ

**Astra Surface** は、顔の凹凸を法線画像から読み取り、衣装の太さを複数の図から推定します。修正を見比べたあと、別のシーンにセル調の質感とポーズ用のリグを作れます。各工程を単独でも使えます。

[ち～ぽんさんの投稿](https://x.com/gamemangaanime/status/2135703201211146331) に登場する三面図、断面、顔の法線、セル調の表現、動きの確認が発想の出発点です。計算方法、Blender のモデル、リグ、アクションは Astra 独自の実装です。投稿の映像や素材は含みません。

## 1　最初の作例

1. **空のシーン**を用意します。オブジェクトモードで 3D ビューの N → Astra を開き、必要なら Output に新しい作業フォルダを設定します。**Astra Character → Create Lyra sample** を押し、別名で保存します。
2. **Astra Surface → Example → Lyra • face, sections and pleats → Load example inputs** を押します。原画と、目視確認を済ませた作例用の補助図 4 枚が登録された Project と、初稿用の Surface guide を指定します。自分のプロジェクトを使う場合は両方のパスを指定します。
3. **Run study** を押します。計算に数分かかる場合があります。元の形状はそのままです。Study フォルダの normals.png、skirt-scan.png、skirt-creases.png、report.json と、Comparison フォルダの variants.png で顔の横顔、袖やポーチの混入、裾の形を見ます。予想外の輪郭やずれがあれば例のガイドをコピーして修正します。
4. よければ **Apply candidate** で反映し、別名で保存します。キャラクターの検査に失敗した場合は反映を取り消します。適用後も Ctrl+Z で戻せます。初稿を作らず空のシーンで手順 2 から始めると、新規作成になります。
5. **Separate presentation scene** の名前欄に Lyra を指定し、セル調を選び、**Pose controls** と **Greeting loop** をオンにして **Make stage** を押します。**Space** で 4 秒間の挨拶を再生します。カメラを切り替え、**F12** で質感と輪郭線を確認します。ソリッド表示はポーズの確認用です。
6. **Back to editable scene** で元の造形に戻れます。変更後はあらためて別のステージを作ります。既存ステージと編集用シーンのメッシュは独立しています。**Go to stage** は最後に作ったステージを開きます。

0.3.0 の調整済み Lyra を持っている場合は **Lyra • existing fitted figure** を選びます。顔に向きがついた作例なので顔の側面アンカーを外した設定です。通常のキャラクターの作り方は [キャラクター造形](CHARACTER-ja.md) にあります。

## 2　Codex から試す

以下は拡張の展開先を作業ディレクトリにした例です。スキル版は scripts/astra_modeler が同じ構成です。実際の作業では書き込み可能な別フォルダを使い、スクリプトと demo のパスを絶対パスにすると管理しやすくなります。毎回新しい出力名を使ってください。

~~~bash
python agent.py surface --project demo/surface/project.json --guide demo/surface/pleats.json -o study
python agent.py build --recipe study/recipe.json --project study/project.json --require-pass --save Lyra.blend -o build
python agent.py finish Lyra.blend --name Lyra --style cel --motion --save Greeting.blend --shots portrait turn --height 960 --samples 12 -o stage
~~~

最初に標準出力の proposed、blocked、checks と report.json の警告を確認します。案の生成が見送られる場合もコマンド自体は正常終了します。**proposed が true のときだけ**次に進みます。既存の Astra キャラクターからの変更は次のように比較します。

~~~bash
python agent.py surface Start.blend --project demo/surface/project.json --guide demo/surface/anchored.json -o edit
python agent.py variants Start.blend --recipe edit/variants.json --project edit/project.json -o compare
python agent.py choose Start.blend --source compare --id surface --require-pass --save Selected.blend -o verified
~~~

- recipe.json は新規の場合は作成用、既存のキャラクターの場合は変更用です。rebuild.json には新規構築に必要な設定が入っています。元画像のパスに依存せず、符号付き 16 ビットの顔の変位とチェックサムも保持します。
- project.json は提案を確かめる検査用です。追加の画像を登録するときは元の資料を持つ Project を使います。
- 同じ名前の断面調整は置換します。手で追加した別の調整は残します。顔も未補正の基準面から再計算します。再実行で変更がなければ already_applied が記録されます。
- 既存の Astra キャラクター以外では、まず **Standalone loft** を試してください。loft.json の計測値から独立したメッシュを作る方式です。新規 loft の作成ではキャラクター検査は付きません。

## 3　欲しい画像を依頼する

**Request a drawing** をオンにし、Drawing、Part ID、Source IDs を設定して **Prepare request** を押します。Source IDs は承認済みの参照元をカンマで区切ります。全身のときは Part ID を空にします。**Reference requests** のキューで確認できます。アドオンによる外部送信や自動課金はありません。

| 種類 | 用途 |
|---|---|
| turnaround | 正面、鼻先が画面左を向く側面、背面のカラー三面図 |
| without_accessory | 指定した装飾品を外した状態の取り付け位置 |
| base_layer | 不透明な長袖の運動着と帽子で体格を確認する三面図 |
| normal | 顔や部品のカメラ空間 RGB 法線図 1 枚 |
| normal_sheet | 全身または指定部品の法線三面図 |

原画だけの demo/character/project.json を使う例です。既に同等の資料があると依頼が省略されることがあります。REF_ID を requests.json の reference_requests にある id に置き換えます。画像生成に対応するエージェントには依頼文と該当する元絵を渡します。参照元を外部へ共有できるか確認してください。

~~~bash
python agent.py reference blueprint --project demo/character/project.json --kind normal --part face --ids face -o question
python agent.py reference pack --project demo/character/project.json --queue question/requests.json --request REF_ID -o brief
python agent.py reference add reply.png --project demo/character/project.json --queue question/requests.json --request REF_ID --id aux-face -o pending
python agent.py reference accept aux-face --project pending/project.json --notes "原画の傾きと頬を確認。髪は使わない" -o reviewed
~~~

登録直後は pending です。受け入れ前に図の向き、ポーズ、顔や服の一致、隠れた所の創作、背景色を点検します。構造参考として受け入れた生成画像を使う場合も、ガイドの**対象図ごと**に allow_generated を true と指定します。確認待ちの資料はこの設定でも使用できません。原画のアンカーや法線画像の評価先に、別の生成図を正解として流用しないでください。法線図は通常の原画照合から除かれます。依頼と回答の詳しい扱いは [共通仕様](MANUAL-ja.md) にあります。

## 4　自作のガイドへ置き換える

demo/surface の JSON をコピーし、format は astra-surface-1 のまま、name に対象の名前を入れます。face と sections は少なくとも一方を指定します。生成された絵は投影法や縮尺がずれることがあります。原画を優先し、見えない場所は未確定として扱います。

### 顔

- face.json の id は正面の顔を示す参照 ID です。髪やメイクのないカメラ空間法線図を使います。RGB の各成分を 0〜255 から −1〜1 に変換し、赤を画面右、緑を上、青を手前に対応させます。接空間の凹凸テクスチャには対応しません。緑が下向きなら green を down にします。
- crop は画像左上からの [左, 上, 幅, 高さ] です。axis は切り出した図の中心軸のピクセル位置、scale は横方向の 1 単位あたりのピクセル数です。rows には [頭部ローカル Z, 図の縦座標] を下あごから頭頂に向けて昇順で指定します。目や口で中間点を足し、除外箇所は ignore に矩形のリストを指定します。
- 信頼度の低い法線、輪郭付近の急傾斜や除外領域の重みを下げ、元の曲面を拘束にして傾きを積分します。radius で元の面を残す範囲、amount で補正量、limit で法線由来の変位の上限を調整します。左右対称の変位を皮膚と目・口の配置に反映します。
- 横顔の原画があれば anchored.json の face.anchors で鼻やあごの奥行きを補正できます。正面を向いた頭部を想定しています。原画の向きが異なる場合は先に向きを合わせてください。
- normals.png は左から入力の対応領域、元の法線、案の法線、変位です。赤寄りは手前への変位です。confidence.png の暗い部分は弱い拘束です。平均角度は入力への一致を表します。造形の正しさは原画や別の角度でも確認します。

### 衣装と断面

- sections は部位ごとの配列です。id は項目間で重複しない名前、part はプロジェクト上の部位、span は組み立て前のローカル Z の下端と上端です。front と side が必須で、back があれば左右を反転して照合します。
- 三面図では図ごとに crop を与えます。切り出し後の axis、baseline は横方向のゼロと高さゼロのピクセル位置で、画像外も指定できます。縦座標は baseline − Z × vertical_scale です。横方向の scale と同じ場合は vertical_scale を省略できます。正面では横軸は X、側面では Y、背面では −X です。
- 各高さで probe を通る連続した輪郭を使います。probe には横のピクセル位置または [Z, 横位置] の配列を指定できます。skip は除外する画像の行の [開始, 終了) のリストです。scan.png と CSV で使った行を点検します。
- diagnostic、fit、loft から 1 方式を選択します。診断用の scan-turnaround.json と scan-normal_sheet.json では袖が重なります。端の欠落、長い未観測区間、急な輪郭変化、採用率不足があると自動適用を止めます。report.json の next と requests.json を確認し、部品単独の図を依頼します。図が既にあれば利用可能な資料を再確認します。
- scan-skirt.json は単独のスカートを調べます。surface.json は補助図を使った顔と衣装の調整、anchored.json は原画の少数の高さから大まかな形を補正する例です。count 個の制御断面を作り、fit.target と match で対象を指定します。pin_above などで影響範囲を抑えます。
- pleats.json はさらにスカートのひだを読み取ります。creases.count は設計上の本数です。図から読める谷の位置を測り、mirror が有効なら不足分を反転して補える場合があります。fit_lining は下のタイツの張り出しを調整し、専用の検査を足します。物理的な布シミュレーションは行いません。

## 5　仕上げと制約

finish は cel または studio に対応します。cel の光はノードグループ **Astra • Cel key** で調整します。輪郭線の太さは --stroke、光源方向は --light X Y Z で指定します。--shots の候補は front、turn、side、back、portrait、profile です。作成対象によって使えるカメラが異なります。

全身キャラクターの **Pose controls** または --rig はアーマチュアと、Blink、Bright、Worried、Serious、Look.L、Look.R の 6 つの表情コントロールを作ります。手で表情を付けるときは Greeting loop をオフにします。--motion はリグも作り、24 fps の 1〜96 フレームに挨拶を付けます。97 は先頭につながる確認用のキーです。動きはキーフレームです。異なる体格や衣装では接触の確認と調整が必要です。

この版は Astra のキャラクター構造を使います。任意の絵から自動で衣装の構造や骨格を決定する機能、全身法線を統合して隠れた面を復元する機能、既存の外部リグの編集、UV 展開は範囲外です。仕上げに入る前に元の造形を保存し、比較用のカメラと演出用のカメラを分けておくと変化を判別しやすくなります。
