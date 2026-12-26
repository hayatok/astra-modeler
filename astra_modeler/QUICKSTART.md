# Astra Modeler 0.6.0

Blender 4.3 以降のオブジェクトモードで使います。モデリングと検査はローカルで動きます。画像生成は、依頼内容を受け取った Codex などのエージェントが別途行います。

調整済みの作例を直接作るには、空のシーンで N → Astra → **Astra Studio • Parts** を開き、Best recipe は空欄のまま **Build Lyra Studio sample** を押します。Home で全体を表示します。部位を選び **Render comparison** を実行すると、元の形を保ったまま同じ画角で見比べられます。既存のキャラクター名は使えません。詳しくは [部位の調整と保存後の点検](STUDIO-ja.md) と [好みと比較評価](DECISIONS-ja.md) を参照してください。API は任意です。

**Astra Surface** では、顔の法線画像や衣装の三面図を使って形状の案を作り、セル調の質感や手を振る動きを追加できます。初稿を作ったら [設定画から立体と動きへ](SURFACE-ja.md) の手順 2 に進んでください。

## 初めて使うとき

1. Blender の「編集 → プリファレンス → アドオン」右上のメニューで「ディスクからインストール」を選び、配布 ZIP を展開せずに指定します。旧版と同じ拡張 ID を使います。更新後の表示が 0.6.0 になっていることを確かめてください。
2. **空のシーン**を用意し、3D ビューで N キー → **Astra** を開きます。初期キューブを残すと作例の一部が隠れます。
3. **Astra Character → Create Lyra sample** を押すと、原点に「星の配達人」の初稿を作り、設定画と調整例が読み込まれます。全身が収まるように Home キーを押し、**Solid • Vertex colors** で虹彩や肌の色を表示します。軽く試すには代わりに **Head → Draft → Create meshes** を使えます。
4. 初稿で **Match drawing → Fit marked points** を押します。登録した原画上の目印を使って顔と両手の調整案を作ります。Files のフォルダにある board.html をブラウザで開くと、現在・目標・提案の位置を確認できます。**Suggest missing views** がオンなら、既存の図を見直したい点、別角度で見たい部品と依頼文も表示します。**Reference requests** にも候補が入ります。
5. **Shapes, links and candidates → Preview variants** で比較を計算し、**Astra Studio → Compare candidates** で見比べます。**Return to 3D** で戻り、採用する場合は **traced → Apply verified choice** を押します。Ctrl+Z で戻せます。変更後は部品を選択して **Load selected** でスライダーを再読み込みしてください。

初稿から衣装や髪まで変える例は、手順 4 を飛ばして手順 5 の **tailored** を選びます。計算中は操作に応答しない時間があります。調整前後を別々に保存しておくと比較できます。詳しい使い方は [キャラクター造形](CHARACTER-ja.md) にあります。

レポートは Output で指定したフォルダ以下に毎回別名で保存されます。既定の //AstraViews/ は保存した .blend の隣です。未保存のシーンで既定値を使うと一時フォルダに出るので、残したい結果には出力先を指定してください。形の編集を取り消しても、書き出したファイルは残ります。

## 小さなアクセサリーで比較する

1. 別の空のシーンで **Shapes, links and candidates → North Star sample → Load recipe** を押します。**Require all checks to pass → Apply recipe** を押すと 40 個のメッシュで星の房飾りができます。
2. **Load variants → Preview variants** を押します。**Astra Studio → Compare candidates** を開き、元の形と細身・広がりのある案を比較します。**Return to 3D** で戻り、候補の **flare → Apply verified choice** を押すと房に合わせて金線と糸も動きます。
3. **Astra Studio → Parts** に部品ごとの確認シート、**Checks** に登録した検査結果を表示します。各行の画像ボタンで拡大し、選択ボタンで原因のメッシュを選べます。

## 設定画から追加画像を依頼する

1. **Reference requests → Import local files** で Image に原画、Image ID に front、View に Front を指定します。三面図なら **View sheet** で開き、**Suggested regions** の番号を選ぶか **Drag region** で正面図を囲みます。左上の X・Y と幅 W・高さ H を原寸ピクセルで微調整できます。**Start project** を押し、2 図目以降は ID を変えて **Add original** を使います。
2. メッシュがあれば必要な部品を選び、**Describe selected meshes** で Part ID を bag、Description を「茶革のポーチ」などとし、**Register selected part** を押します。自動で選ぶときは **Find missing view**。部品単独の角度を決めたいときは **Part only** を選び、Yaw と Pitch、確認したい点を入力してから登録します。
3. **Preflight** は制作前の資料だけを確認し、**Analyze 3D** は現在の形と遮りも考慮します。**Guide** で見たい向きを確認し、**Use prompt** で依頼文をコピーします。同じ作業場所のエージェントには Requests JSON と最新の Project JSON を示します。別の環境へは **Pack ZIP with originals** で原画・依頼文・角度の見本をひとまとめにできます。ZIP のパスがクリップボードに入ります。原画は指定範囲外も含む元ファイル全体です。内容を確認して共有範囲を決めてください。ボタンを押しても画像生成や外部送信は始まりません。
4. 生成された画像は、対応する依頼を **Use prompt** で選び、Image で指定して **Register generated reply** を押します。最初は pending です。元絵と比べて向き・部品数・左右や模様の一貫性を見ます。該当の ID を選んで確認メモを入力し、**Accept** または **Reject** で判断を残します。
5. 形の構造だけに使う場合は **Also allow alignment** をオフにします。複数図の返答は登録済みの画像 ID を押して **View sheet** で実際に使う図を指定できます。向きと範囲を確認してから **I verified the view and crop** をオンにすると、その向きが資料のカバー範囲に入ります。位置比較にも使うときだけ両方をオンにします。別の図を使うときは Sheet ID に登録済み ID、Image ID に別の新しい ID、View と領域を指定し **Add panel from sheet** で個別に確認できます。
6. 欲しい角度と違う場合は実際の向きで確認するか、却下します。**Review note** に直してほしい点を入力して **Retry with review note** を押すと、同じ部品・元の角度と訂正内容で別の依頼を作れます。
7. **Astra Studio → Reference overlay** を開きます。面積差の橙は原画にだけある部分、青はモデルにだけある部分です。絵を変形させずに比較します。追加の絵に推測が含まれる点を必ず考慮してください。

登録・採否・部品追加のたびに新しい project.json と参照ファイルのコピーができます。画面は新しいプロジェクトを自動で指します。古いファイルに戻せば以前の状態を参照できます。

**厚みや前後の位置関係を知りたい場合**は、Reference requests の **Depth from ID** に、基準にする原画の画像 ID（例 front）を入れ、Preflight または Analyze 3D を押します。正面と背面だけでは決まらない奥行きのため、元絵と投影軸が直交に近い向きを優先します。生成図は造形の参考に使えます。目印の位置を数値で求めるには、信頼できる別角度の資料が必要です。通常の見えない部分の提案に戻るには入力欄を空にします。

## 曲線や選択から編集する

- 1 本のベジェまたはポリスプラインを持つカーブを選択し、From curve、New mesh、Radius を設定して **Build from active curve** を押します。Sweep は断面の押し出し、Strand は先細りの毛束、Seam は一針ごとに形のある縫い目です。元のカーブは残ります。
- 動かす部品を最後に選択してアクティブにし、一緒に動かす部品を選択状態にします。Followers と Move を設定し **Move linked meshes**。すでにプロジェクトに同じ追従先がある場合は重複選択を外します。
- 候補の **Shape Δ** は、追従中に形が最も変わった部品を示します。服と一緒に鋲やボタンまでつぶれたときは、金具だけを rigid に変えます。保護するレシピの例は [仕様書の第 6 節](MANUAL-ja.md) にあります。
- 旧版の **Astra Modeler → Capture 4 views → Single view → Pick in image** も使えます。選択を確認し **Select in Edit Mode** または **Apply and compare → Show comparison** へ進みます。ここでの時間差分では緑が輪郭の追加、赤が削除、黄が面の変化です。

## Codex から同じ作例を試す

拡張 ZIP を別のフォルダに展開し、agent.py がある場所から実行します。Blender を起動済みにしておく必要はありません。実行ファイルが PATH にない場合は BLENDER 環境変数にその場所を指定します。

~~~bash
python agent.py build --project demo/project.json --recipe demo/start.json --require-pass --save star.blend -o make
python agent.py variants star.blend --project demo/project.json --recipe demo/variants.json -o options
python agent.py choose star.blend --source options --id flare --require-pass --save star-flare.blend -o choice
python agent.py review star-flare.blend --project demo/project.json -o review
~~~

CLI は保存済みファイルを別の Blender プロセスで開きます。保存する場合は新しい .blend 名を指定します。出力フォルダと .blend は同じ親フォルダに並べて置けます。再実行時は別の名前を使ってください。

プロジェクト仕様、角度・対応点の定義、失敗時の扱いは [MANUAL-ja.md](MANUAL-ja.md) を参照してください。
