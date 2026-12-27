# Astra Modeler 0.8.0

Blender と Codex で、設定画を見ながら編集できるキャラクターを作れます。目、髪、顔、体形、衣装を部位ごとに調整し、同じカメラから比較して、選んだ案を仕上げます。Blender 4.3 以降に対応しています。

[**Blender 拡張をダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/astra_modeler-0.8.0.zip)　・　[Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/astra-modeler-codex-0.8.0.zip)　・　[画面付きスタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Start-ja.html)　・　[リリースとチェックサム](https://github.com/hayatok/astra-modeler/releases/tag/v0.8.0)

## 目と前髪を設定画の輪郭に合わせる

**Fit contours in 3D** では、目の大きさや毛束の太さを少しずつ変えて実際の立体を投影し、どの部分をどれだけ動かすと線が合うかを推定します。OpenCV が画像上のずれを測り、Blender が変更案の形や髪による遮りを検査します。採用する案は自分で選べます。

![左からライラの設定画、v0.7の結果、輪郭補正後の目。まぶたと目尻の位置を見比べられます](docs/v8/comparison.png)

[イラストと3方向の仕上がりを見比べる](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Examples-ja.html)　・　[版名を伏せて見本に近い方を選ぶ](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/Astra-0.8.0-Review-ja.html)

### Blender で試す

1. **N → Astra → Astra • Reference Fit** を開きます。輪郭補正にはアドオン設定で外部 Python と OpenCV を指定し、**Test OpenCV worker** で起動を確認します。基本の計測には追加インストール不要です。
2. **目**は、同じ視点の左右の虹彩を指定します。開口部もなぞると、目の大きさや傾きを合わせられます。[同梱のライラに使えるガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.8.0/lyra-eye-contours.json) を使って試せます。
3. **前髪**は、**Examples → Lyra Hair** で測定し、**Pick in 3D** で動かしたい毛束を指定します。先端の位置、幅、中間部の曲がりを一緒に調整できます。
4. **Fit contours in 3D** と **Check ±1 px** をオンにして **Suggest** を実行。背景での計算を中止することもできます。変更量、輪郭の前後、保留の理由をレポートで確認します。
5. **Send plan to Studio** で通過案を比較してから手動で採用します。仕上げの後は **Recheck finish** で、輪郭線の影響や追加の角度での見え方を確認します。

[日本語の操作手順](astra_modeler/FIT-ja.md) ・ [形を直す仕組みと制限](docs/v8/method-ja.md) ・ [従来の毛束選択と追跡](docs/v7/spec-ja.md)

### どれだけ近づいたか

同じ造形エンジンで作った48課題を使い、入力に使わなかった3方向から正解との輪郭距離を測りました。表はそれぞれ24課題の平均です。無補正の原型と比べて、輪郭補正を使うと目と前髪ともに22件が改善し、2件は通過案がなく原型を維持しました。

| 対象 | 無補正 | v0.7.0 | v0.8.0 の輪郭補正 | v0.7比の距離の減少率 |
| --- | ---: | ---: | ---: | ---: |
| 目 | 2.75 px | 2.11 px | 1.17 px | 44.9% |
| 前髪 | 34.77 px | 33.87 px | 19.22 px | 43.3% |

前髪は毛束が一方の画像にだけ現れると大きな誤差を割り当てるため、少数の例が平均を押し上げています。中央値でも目は2.61 → 0.80 px、前髪は4.17 → 0.27 px に下がりました。目の2課題では旧版が優位でした。

カメラを使わずに、隠れた面を含めて正解メッシュと直接比べた追加検査でも、平均表面距離が目で43.6%、前髪で56.0%縮まりました。目の3課題で旧版のほうが近く、うち1課題は画像の輪郭では同等とした例です。

同梱のライラでは、前髪3束を選んで同時に調整し、輪郭線を含む仕上げ後の誤差が **8.66 → 7.02 px** になりました。こちらは同じ正面の設定画に対する補正前後の値です。斜め上から奥の目が隠れる角度も残っています。

[版名を隠して見た画像の例](docs/v8/sight.png) では、目の開きや前髪の巻き方がどう変わったかを確認できます。輪郭誤差が改善した41件を開発用のAIが見本と比べたところ、新版が近い31件、判別できない8件、旧版が近い2件でした。

測ったのは形状の復元精度です。可愛さの向上や人の好みは未検証です。比較用の学習済みモデルは検証環境だけで使用しました。アドオンから外部サービスへ画像を送る必要はありません。

[検証結果と悪化例](docs/v8/results-ja.md) ・ [仮説と採用条件](docs/v8/protocol-ja.md) ・ [追試の手順](docs/v8/reproduce-ja.md) ・ [GitHub Actions](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml)

## 手元で使う

| 用途 | ファイル |
|---|---|
| Blender で使う | [拡張 ZIP](dist/astra_modeler-0.8.0.zip) |
| Codex から使う | [Codex スキル ZIP](dist/astra-modeler-codex-0.8.0.zip) |
| 設定画と測り比べる | [ガイド作成・マスクの修正・候補の検査](astra_modeler/FIT-ja.md) |
| 一から作る | [基本操作](astra_modeler/QUICKSTART.md) ・ [造形](astra_modeler/CHARACTER-ja.md) ・ [補助図、表情、リグ](astra_modeler/SURFACE-ja.md) |
| 部位を直す | [Astra Studio の使い方](astra_modeler/STUDIO-ja.md) ・ [作業指示の記入例](docs/v6/brief-ja.md) |
| 好みを記録する | [手動投票、反復調整と任意の API 評価](astra_modeler/DECISIONS-ja.md) |
| v0.8 を検証する | [測定と再現](docs/v8/reproduce-ja.md) ・ [テスト集計](results/v8/validation.json) |
| v0.7 を検証する | [判定条件と限界](docs/v7/spec-ja.md) ・ [テスト集計](results/v7/validation.json) |
| v0.6 を検証する | [実験条件と限界](docs/v6/verification-ja.md) ・ [テスト集計](results/v6/validation.json) |

GitHub で開いたファイルは **Download raw file** から保存します。HTML は保存したファイルをローカルのブラウザで開きます。ブラウザ上で前髪の案を切り替え、レシピを保存できます。好みの記録は別タブで行い、投票履歴を手元にダウンロードできます。

### Blender

1. **編集 → プリファレンス → アドオン → ディスクからインストール** で、Blender 用の ZIP を展開せずに選びます。
2. 空のシーンを開き、オブジェクトモードで 3D ビューの N → Astra → **Astra Studio • Parts** を開きます。Best recipe を空欄にして **Build Lyra Studio sample** を押し、Home で全体を表示します。
3. 部位に Hair を選んで **Render comparison** を実行します。まず Quick、上から前髪を確認する場合は High angles を選びます。**Show review folder** から index.html を開き、採用する案を確認して **Apply checked choice** で反映します。元のファイルは残してください。
4. 別の案を同時に持つ場合は、[毛先を上げた案](results/v6/Lyra-lift.json) または [短い案](results/v6/Lyra-short.json) を Best recipe に指定します。未使用のキャラクター名で **Build separate copy** を押します。作例は同じ位置に組み上がるので、見比べるときはコレクションを切り替えます。
5. **Astra Surface** で **Pose controls** を有効にして **Make stage** を実行します。動きを付けるには **Greeting loop** も選びます。仕上げ用のシーンと編集用のシーンは独立しています。

完成品から試す場合は [Lyra-Studio.blend](results/v6/Lyra-Studio.blend) を開きます。保存済みの静止リグには6つの表情と視線の操作があります。動画の例は [旧版の4秒のデモ](dist/Astra-0.3.1-Lyra.mp4) にあります。

### Codex

Codex 用の ZIP を展開し、作業するプロジェクトに `.agents/skills/astra-modeler/SKILL.md` と隣の `scripts` が揃うように置きます。新しいセッションで次のように依頼できます。

> $astra-modeler で同梱の Lyra Studio を開き、正面の前髪の長さを残しながら、右斜め45度、上35度で奥の目が見えやすくなる案を作ってください。髪なしの同角度でも確認し、元の形と比較してください。選んだ案は別名で保存し、開き直して表情と左右の見え方を点検してください。API は使わずに進めてください。

### ソースから使う

このリポジトリの `v0.8.0` タグを取得し、ルートから実行します。Python 3.11 以降を推奨します。Blender にパスが通っていない場合は環境変数 BLENDER に実行ファイルのフルパスを指定します。以下は Bash の例です。保存先と出力フォルダは毎回新しくします。

~~~bash
AGENT=astra_modeler/agent.py
python "$AGENT" studio --recipe astra_modeler/demo/studio/lyra.json --part hair --plan examples/studio/elevated.json --views front left right full upper_l upper_r steep_l steep_r --size 352 --samples 4 -o elevated
~~~

elevated/index.html と各案の inspection.json を確認してください。毛先を上げた lift を選ぶ例です。

~~~bash
python "$AGENT" build --recipe elevated/lift/recipe.json --project elevated/lift/project.json --require-pass --save Lyra.blend -o built
python "$AGENT" finish Lyra.blend --name Lyra --rig --shots portrait turn --save Stage.blend -o stage
python "$AGENT" verify Stage.blend --study elevated --id lift --require-pass --expressions Blink Bright Look.L Look.R -o checked
~~~

## v0.7 の確認結果

[検証記録](results/v7/validation.json) ・ [GitHub Actions](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml)

- 合成した 2 視点の前髪で、同時に動かすと虹彩を隠す 2 本を個別に再検査しました。1 本だけを動かす案は、虹彩の露出を維持したまま、対象の輪郭平均誤差を正面で 4.58 → 3.51 px、斜めで 4.84 → 3.59 px に減らしました。

- 同梱のライラで前髪 2 本を選択。輪郭追跡から得た修正候補を比較すると、全量と半量はボーンが変化したため保留になりました。4 分の 1 の修正を反映すると、仕上げ後の輪郭平均は 8.66 → 8.06 px、境界 F1 は 19.42 → 19.54% になりました。別の案では F1 が仕上げ後に逆転し、再評価が注意を表示しました。
- Linux の Blender 4.3.2、4.5.10 LTS、5.0.1、5.2.0 LTS で選択、取り消し、処理の中断、実行中の入力変更、再評価を確認しました。ほかの環境での動作範囲、合成データと設定画での違いは [検証記録](docs/v7/testing-ja.md) にまとめました。

## v0.6 の検証

- 右斜め45度で髪に隠れずに見える奥の虹彩は、設定画に合わせた旧版の初期案で 0%、前髪3束の修正で 74%、複数部位を組み合わせた配布モデルで 73% でした。上からも比較すると別の隠れ方が分かります。
- 同一キャラクターの22組を Decisions API で比較しました。魅力の判定で候補が両順序とも優勢だったのは2組です。仕上げや原画との一致など、すべての自動採用条件を満たした組はありません。配布モデルは画像を確認して手作業で組み合わせた作例です。人の好みとの一致率は未検証です。
- 比較には Astra のレシピで生成したキャラクターを使います。手作業で変更したメッシュや任意の外部モデルをそのまま再生成する機能には対応していません。

任意の OpenAI Decisions API 評価にはシステム Python での明示的な `--live` が必要です。画像が外部に送信され API 料金が発生します。Blender のパネルと配布レポートは API を呼び出しません。API キー、個人の投票、未公開の原画はコミットしないでください。

## 検証と過去の作例

[0.7 の公式リリース](https://github.com/hayatok/astra-modeler/releases/tag/v0.7.0) ・ [0.6 の拡張](dist/astra_modeler-0.6.0.zip) ・ [0.6 の Codex スキル](dist/astra-modeler-codex-0.6.0.zip)

[前髪3案を画像で比較](dist/Astra-0.6.0-Angles.jpg) ・ [250枚の比較レポート](dist/Astra-0.6.0-Review-ja.html) ・ [リグ付き .blend](results/v6/Lyra-Studio.blend)

[0.7 の検査記録](results/v7/validation.json) ・ [テストと比較実験の再現](docs/v7/testing-ja.md)

配布物の検査は `python scripts/check_release.py`、2種類の ZIP の再作成は `python scripts/package.py` を使います。アーカイブの照合は再作成の前に行ってください。

[共通仕様](astra_modeler/MANUAL-ja.md) ・ [v0.3.1 の導入と作例](README-ja.md) ・ [旧版の比較実験](docs/v31/verification-ja.md) ・ [旧版の動画入りレポート](dist/Astra-0.3.1-Report-ja.html)

作例は ImageGen で制作したオリジナル設定画と確認済みの補助図を使用しています。拡張のソースには [GPL-3.0-or-later](astra_modeler/LICENSE) が適用されます。
