# 美的評価と局所の比較

Astra Studio の出力があれば、API キーなしで、画像の目視比較、形状検査、投票、送信予定の確認ができる。OpenAI Decisions API を使うのは別プロセスの Python から明示的に --live を付けたときだけ。Blender のパネルや .blend の読み込みでは通信しない。

## 評価する順序

1. 案の由来や期待する答えを伏せ、A/B を提示する。原画なしで魅力・かわいさ、部位の完成度、正面、全体像、仕上げを尋ねる。完成度と魅力は段階評価も行う。
2. 原画 PNG を指定した場合は別のリクエストで、同一キャラクターに見えるかと対象部位の忠実度を尋ねる。顔アップは顔、全身図は構成と配色を優先。原画がなければ自動採用は保留。
3. どちらも A と B の順序を反転して再評価する。判定がそろわない、信頼度が低い、回答拒否、悪化や判定保留がある場合は自動採用しない。どちらの順序でも魅力で勝つことが必要。正面、全景、左右斜めを保護する。体形・衣装は左右斜めの代わりに全身斜めと背面を用いる。
4. 必要なら同じ画角の同じ範囲を拡大し、局所だけの判断を得る。局所の勝ちから全体の採否は決めない。結果を index.html の比較と照合する。

~~~bash
python "$AGENT" judge fringe --reference astra_modeler/demo/character/reference.png -o plan
python "$AGENT" judge fringe --reference astra_modeler/demo/character/reference.png --live --max-calls 8 --expect PLAN_ID -o judged
python "$AGENT" judge fringe --detail right 68 140 175 119 --ids plus -o crop-plan
~~~

--expect は任意。事前出力の plan_id で置き換えると、候補・視点・参照画像が変わった時に中断する。領域の座標は左上原点の x,y,幅,高さ（各辺24ピクセル以上）。3行目の例は384pxの正方形。切り出し結果を確認してから、新しい出力先で --live を指定する。--detail は --views や --reference と併用できない。

## 好みをローカルに記録する

比較用の index.html で人が A、B、同点、保留を選ぶと、その時の表示順を含む投票ファイルがダウンロードされる。次の例の vote.json はそのファイル名に置き換える。--evaluation は同じ組の実際の evaluation.json がある場合だけ付ける。

~~~bash
python "$AGENT" prefer fringe --ballot vote.json -o selected
python "$AGENT" profile selected/profile.json
python "$AGENT" prefer eyes --ballot vote2.json --profile selected/profile.json --evaluation judged-eyes/evaluation.json --holdout -o checked
~~~

- 表示順が反転していても元の案に戻して対応づける。投票と比較セットの取り違え、不合格の形状、同じ設計の重複票は拒否する。本人の選択を直接入力する場合は --ballot の代わりに --id plus --choice alternative などを使う。original は初期案、alternative は指定候補。tie と uncertain は初期案を残す。エージェントは本人の投票を作らない。
- 選んだ案は best/recipe.json と best/project.json に出力する。選択前のデータは変更しない。Blender の Astra Studio • Parts で Best recipe にファイルを指定し、未使用の名前で Build separate copy を実行できる。
- --holdout を付けた投票は一致率の検証専用とし、次の候補や選択には反映しない。profile コマンドは保存した履歴を読み、同点込みと両者が勝者を選んだ組だけの一致率を、対象件数と併記する。本人の保留を除き、API の保留件数も表示する。評価できる組がなければ fraction は null となる。
- 個人の好みを反映する範囲は次に試すプリセットの向き。部位ごと・方向ごとに、保留を除く票数を n、変更案の勝ち数を w として (w+1)/(n+2) を比較する。勝ち2件以上、値0.65以上、反対方向との差0.10以上なら片方向を優先し、それ以外は両方を試す。カスタム案は方向の集計から除外する。画像モデルの再学習や API への履歴送信はしない。1組だけで好みを断定しない。
- 配布レポートの投票履歴も同じ形式。既定は検証用で、チェックした場合に限り次の提案に使う。自分で選んだ票だけを保存する。profile.json は端末の個人用フォルダで管理する。

## 複数の部位を順に直す

~~~bash
python "$AGENT" refine --recipe examples/studio/lyra.json --parts hair eyes --direction plus --rounds 1 --size 320 --samples 4 -o trial
python "$AGENT" refine --recipe examples/studio/lyra.json --parts hair eyes --direction plus --rounds 1 --reference astra_modeler/demo/character/reference.png --live --max-calls 16 --save Best.blend -o evolving
~~~

1行目はオフライン。各工程の study/index.html と review/plan.json を作り、選ぶまでは元の案を維持する。途中から手動で進める場合は prefer の best/recipe.json を次の入力にする。--profile で実際の投票履歴を読み込み、既定の --direction auto で使える。--first-plan は1工程目にだけカスタム案を指定する。--rounds は1〜4周。周回ごとに変更の強さを0.6倍とする。

2行目は有料の例。画像共有と費用の了承がある場合のみ実行する。各部位で現在の案と比べ、魅力が優勢で他の条件にも合格した場合に限り、最初の形と再比較する。後者は上方と下方、体形・衣装では側方と斜め後方の2視点を追加する。最初の形との再比較では他の条件に問題のない同点も許容する。悪化や不確かさが残ればその工程を取り消す。

工程ごとに片方向は最大8回、両方向は12回、カスタムは 4 × (候補数+1) 回を見込む。refine の --max-calls は同じ実行全体の上限で既定12回。見込みが上限を超えると送信前に止まる。--live には原画が必要。結果は schedule.json、各工程の decision.json と retained、最初の initial、最後の best、履歴 timeline.json。--save は既存のファイルと出力フォルダ内を避けた新しい .blend に限る。採用後も [保存後の点検](STUDIO-ja.md) を行う。

## 送信範囲と費用

- 標準 Python で OPENAI_API_KEY を用意するか、--env-file にローカルのファイルを指定する。対象行の値だけを読み、ファイル内のコマンドは実行しない。キーはコマンドの引数、ログ、.blend、配布 ZIP、リポジトリに書かない。ファイルは自分だけが読める場所に置く。
- 送信先は https://api.openai.com/v1/decisions に固定。モデルは gpt-6-luna。ファイル名、作業指示、パラメータ、点数、投票履歴は送らない。選択された PNG の画像情報と、定型質問・画角の説明を渡す。画像内に描かれた情報は送られるので、送信してよい原画だけを明示する。--reference は2枚まで。URL、フォルダ丸ごと、自動的な参考資料の追跡には対応しない。
- 判定可能な組につき原画なし2回、原画あり4回、局所比較のみなら2回。形状の不合格・同一画像は除外。--max-calls は1実行あたりのリクエスト数上限で、既定8。請求額の上限ではない。中断時も完了済みの呼び出しには料金が発生しうる。自動で再送しない。
- 料金とクレジット適用の確認は [Decisions の仕様](https://developers.openai.com/api/docs/guides/decisions) と [Platform の使用状況](https://platform.openai.com/usage) を参照。input_tokens にはキャッシュ書き込みと読み出しが含まれる。Astra から実際の請求先や残高は判定できない。

## 結果の解釈

plan.json に送信対象のハッシュ、対象視点、除外理由、順序がある。--live では call-*.json に構造化回答と使用量、evaluation.json に統合結果が残る。モデルは選択肢の確率とスコアを返す。自由文での批評や理由の生成は行わない。具体的な修正理由は画像と inspection.json を確認して記録する。

段階評価は 0〜4 の5段階に対する期待値で、小数を含む。同じ組での差と順序依存を確認する。0 は破綻の大きい状態、2 は標準的、4 は非常に高い評価。0.01刻みの数値を人の選好の差とみなさない。選択の信頼度の既定下限は0.55。0.25を超える平均点の悪化、目立つ問題の確率の上昇、眼が新たに隠れる場合も自動採用しない。これらは保守的な運用設定で、検証済みの心理尺度ではない。

「同じくらい」と「判断できない」は別に扱う。A/B反転は同じモデルでの整合性のチェックであり、複数人の独立した評価には相当しない。重要なデザインの選択では人が確認する。
