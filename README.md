# Astra Modeler 0.7.0

Blender と Codex で、イラストに合わせて編集できるキャラクターを作るツールです。顔、目、髪、体形、衣装、装飾、仕上げを部位ごとに調整し、同じ視点の画像を並べて比較できます。Blender 4.3 以降が対象です。制作、比較、投票、保存後の検査はオフラインで使えます。

[**Blender 拡張をダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/astra_modeler-0.7.0.zip)　・　[Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/astra-modeler-codex-0.7.0.zip)　・　[リリースとチェックサム](https://github.com/hayatok/astra-modeler/releases/tag/v0.7.0)

## 0.7 の新機能　Reference Fit

設定画と同じ角度からモデルを投影し、髪がどこまで足りないか、目を隠しているのはどの部品かを調べます。Blender で毛束を選び、補正案を比較してから、採用する形を決められます。

![Blender の3Dビューで前髪を選択中。左に設定画とモデルの一致・不足・張り出しを表示](docs/v7/viewport.png)

1. **N → Astra → Astra • Reference Fit** でプロジェクトとガイドを指定し、**Measure** を実行します。同梱の作例は **Examples → Try Lyra** です。
2. **Pick in 3D** で毛束をクリックします。M で設定画・差分・非表示、Tab で対象を切り替え、Enter で確定します。橙は不足、青は張り出しです。
3. **Suggest** で補正案を作ります。OpenCV の **Track fringe contours** は毛先の左右・上下のずれを輪郭から推定します。計算中も操作でき、中止もできます。
4. **Send plan to Studio** で通過した候補を比較し、自分で反映します。仕上げた後は **Recheck finish** で輪郭線の影響と、追加の視点での虹彩の見え方を確認します。

基本機能は追加インストール不要です。OpenCV を利用する場合だけ、アドオンの設定で専用の外部 Python を指定します。[画面付きスタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.7.0/Astra-0.7.0-Start-ja.html) ・ [導入と操作手順](astra_modeler/FIT-ja.md) ・ [設計と判定条件](docs/v7/spec-ja.md) ・ [検証手順](docs/v7/testing-ja.md)

[公開サンプル](https://github.com/hayatok/astra-modeler/releases/tag/v0.7.0) の HTML は保存してブラウザーで開けます。**Flow** は推定した向きと補正案、**Finish** は仕上げ後の比較、**Fit** は上下方向の調整、**Locks** は保存済みの毛束の組み合わせです。独自の作品では Blender の **Pick in 3D** を使います。

従来の 0.6 版は [Blender 拡張](dist/astra_modeler-0.6.0.zip) ・ [Codex スキル](dist/astra-modeler-codex-0.6.0.zip) から入手できます。下のライラ画像と従来の Studio 実験は 0.6 の作例です。

<p><img src="dist/Astra-0.6.0-Lyra.png" width="360" alt="星の配達人ライラのセル調レンダー"></p>

[前髪3案を画像で比較](dist/Astra-0.6.0-Angles.jpg) ・ [250枚の比較レポート](dist/Astra-0.6.0-Review-ja.html) ・ [リグ付き .blend](results/v6/Lyra-Studio.blend)

## 手元で使う

| 用途 | ファイル |
|---|---|
| Blender で使う | [拡張 ZIP](dist/astra_modeler-0.7.0.zip) |
| Codex から使う | [Codex スキル ZIP](dist/astra-modeler-codex-0.7.0.zip) |
| 設定画と測り比べる | [ガイド作成・マスクの修正・候補の検査](astra_modeler/FIT-ja.md) |
| 一から作る | [基本操作](astra_modeler/QUICKSTART.md) ・ [造形](astra_modeler/CHARACTER-ja.md) ・ [補助図、表情、リグ](astra_modeler/SURFACE-ja.md) |
| 部位を直す | [Astra Studio の使い方](astra_modeler/STUDIO-ja.md) ・ [作業指示の記入例](docs/v6/brief-ja.md) |
| 好みを記録する | [手動投票、反復調整と任意の API 評価](astra_modeler/DECISIONS-ja.md) |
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

このリポジトリの `v0.7.0` タグを取得し、ルートから実行します。Python 3.11 以降を推奨します。Blender にパスが通っていない場合は環境変数 BLENDER に実行ファイルのフルパスを指定します。以下は Bash の例です。保存先と出力フォルダは毎回新しくします。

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

[0.7 の検査記録](results/v7/validation.json) ・ [テストと比較実験の再現](docs/v7/testing-ja.md)

配布物の検査は `python scripts/check_release.py`、2種類の ZIP の再作成は `python scripts/package.py` を使います。アーカイブの照合は再作成の前に行ってください。

[共通仕様](astra_modeler/MANUAL-ja.md) ・ [v0.3.1 の導入と作例](README-ja.md) ・ [旧版の比較実験](docs/v31/verification-ja.md) ・ [旧版の動画入りレポート](dist/Astra-0.3.1-Report-ja.html)

作例は ImageGen で制作したオリジナル設定画と確認済みの補助図を使用しています。拡張のソースには [GPL-3.0-or-later](astra_modeler/LICENSE) が適用されます。
