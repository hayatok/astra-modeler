# Reference Fit の検証と再現

> **0.7.0 の記録です。** このページのコマンドでは、当時のファイル配置を使います。 [旧版のファイル配置](https://github.com/hayatok/astra-modeler/tree/v0.7.0) を参照できます。0.8.1 から、開発用の入力資料はリポジトリの [examples/inputs](../../examples/inputs) に保管しています。現在の配布 ZIP に作例は含まれません。[現行版の手順](../../astra_modeler/QUICKSTART.md) と [検証結果の要約](../v81/results-ja.md) は別ページにまとめています。

[仕様と判断根拠](spec-ja.md) ・ [利用手順](https://github.com/hayatok/astra-modeler/blob/v0.7.0/astra_modeler/FIT-ja.md) ・ [検査記録](../../results/v7/validation.json) ・ [操作できる前髪比較](../../dist/Astra-0.7.0-Fit-ja.html)

## 試験環境と実績

Linux x86_64 上の 0.7.0。基準環境は Blender 4.3.2、Blender 内の Python 3.13 と NumPy 2.2.4。ワーカーは Python 3.12 と OpenCV 4.11.0 / NumPy 1.26.4、または OpenCV 5.1.0 / NumPy 2.3.5 を使用した。

| 確認内容 | 結果 |
|---|---:|
| 従来の Blender 連携、v2、v3、v3.1、Studio | 15 + 73 + 78 + 40 + 11 |
| 従来の外部 Python | 13 |
| Fit の計測・校正・造形・ワーカー | 22 |
| Fit の判定と Studio への受け渡し | 16 |
| Fit の選択範囲・中断・再評価の保護 | 23 |
| OpenCV の局所差分・輪郭の対応・距離の再現性 | 9 |
| 重複を除いた単体・結合試験 | **300 件合格** |

Blender 内 239 件、外部 Python 61 件。以下のシナリオは件数に加えていない。

- `tests/fit/flow.py` で 2 視点の既知変位、遮蔽による保留、複数の毛束から 1 本だけを選び直す処理を、`tests/fit/finished.py` でガイド内の 2 本の補正、Studio 比較と反映、ステージ生成後の自動再評価を確認した。
- `tests/fit/native.py` で実ウィンドウでの毛束選択、計測前の設定画、計測後の差分、クリックの透過防止、表示切替、確定と取消、計測の停止、変更中の結果の分離、完了後の基準設定と原型への切り替えを確認した。

- Blender 拡張のマニフェスト検査、隔離したユーザーフォルダーへの導入、再起動後の動作、無効化。両方の配布 ZIP で Surface・Studio・Fit の CLI を実行。拡張 ZIP で旧 CLI を試験した。
- `tests/fit/roundtrip.py` で既知の間隔から作った左右の虹彩を計測。厳密な遮蔽判定を経て一時シーンの補正案を Studio でレンダーし、選択を反映。古いプランの拒否、仕上げの再計測、作業シーンの保護を確認した。
- OpenCV の 2 構成で Fit の同じ 22 件を再実行。さらに公式 `bpy` モジュールで下表の試験を実施した。モジュール版は単体の Blender アプリの導入や GUI の操作性を保証しない。

| bpy | Python | NumPy | 外部 OpenCV | 計測等 22 件 | 選択反映と再計測 |
|---|---|---|---|---|---|
| 4.5.10 LTS | 3.11 | 1.26.4 | 4.11.0 | 合格 | 合格 |
| 5.0.1 | 3.11 | 1.26.4 | 4.11.0 | 合格 | 合格 |
| 5.2.0 LTS | 3.13 | 2.5.5 | 5.1.0 | 合格 | 合格 |

### 配布 ZIP と実アプリ

Linux x86_64 の Blender 4.3.2、4.5.10 LTS、5.0.1、5.2.0 LTS で、拡張 ZIP を一時ユーザー環境にインストールした。実ウィンドウの試験には Xvfb とソフトウェア描画を使用。各版の起動、中止、参照先の移設と復元の記録は [applications](../../results/v7/validation.json) を参照。

1. 0.6.0 の拡張で旧作例を開き、同じプロファイルを 0.7.0 に更新する。元の 323 メッシュを読み込み、保存前後で元ファイルの SHA-256 が変わらないことを検査する。
2. 起動したジョブの中止から終了までを計測し、5 秒以内に終わり、結果と一時ディレクトリが残らないことを確認する。この値は起動直後の中止に対する値で、巨大なシーンのコピー時間は含まない。
3. 相対パスを持つコピーを日本語と空白を含む別フォルダーに移し、ガイド・プロジェクト・補正・プランのパスを再読込する。別のプロファイルに 0.6.0 を入れ直し、元の作例を確認する。
4. 実行した ZIP は Blender 拡張と Codex スキルの両方を検査。外部ワーカーの設定先はユーザー固有の絶対パスとし、`.blend` の内容から実行先を選ばない。

[GitHub Actions](https://github.com/hayatok/astra-modeler/actions/workflows/verify.yml) は Ubuntu、Windows、macOS で公式 Blender 4.5.10 LTS の圧縮ファイルを SHA-256 照合後に展開し、同じインストール試験と OpenCV 4.11 の検査を行う。PR では Intel Mac（`macos-15-intel`）を使う。Apple Silicon は「Run workflow」で同じコミットのタグまたはブランチを選び、`mac_arch` を `arm64` にして検査する。両方とも同じ ZIP と合格条件を使い、Blender 本体は各 CPU 用のハッシュと照合する。成否は当該コミットの各ジョブを参照。

Windows と macOS の対話式 GUI、物理 GPU ごとの見え方、利用者の制作時間と好みは未測定。ベンチマークは 1 台で実施し、独立した複数人による全画素アノテーションは行っていない。

~~~bash
# 専用の外部 Python 3.12 に NumPy と OpenCV を用意して実行
python scripts/test_platform.py --blender /path/to/blender
# 公式 LTS を一時展開して同じ試験をする場合
python scripts/test_platform.py --download
# 配布ファイル一式の構成と、取得後の照合
python scripts/release.py work/assets
python scripts/release.py work/assets --check
~~~

### 距離変換の再現性

OpenCV 4.11 / 5.1 の外部ワーカーで、同じマスクから得た距離の最下位ビットが変わることがあった。値を大まかに丸めると、許容距離に近い画素の境界判定を変えてしまう。そこで、正確なユークリッド距離変換の呼び出し中だけ、近似平方根を使うことがある Intel IPP の経路を無効にした。関数が例外を返した場合も状態を復元する。他の演算では従来の経路を保つ。

`tests/fit/vision.py` は整数格子上で既知の点までの距離を3種類のバッファ配置で検査する。解析値を最後に一度だけ float32 にした値と照合する。IPP がない場合、もともと無効な場合、演算が失敗した場合の復元も確認する。以前の検証記録は各測定時の値とIDを保持している。古い測定との比較ではごく小さい丸め差が残る場合がある。

## 準備

以下はリポジトリのルートから実行する Bash の例。`python` は 3.11 以降、`blender` は PATH 上にあるものを使う。出力先には未使用フォルダーを使う。ワーカーの構築には初回のみパッケージの取得が必要。依存関係を準備した後は、API キーや外部への画像送信は不要。

~~~bash
mkdir -p work
python3.12 -m venv work/cv
work/cv/bin/python -m pip install --only-binary=:all: numpy==2.3.5 opencv-python-headless==5.1.0.95
export ASTRA_TEST_CV_PYTHON="$PWD/work/cv/bin/python"
cv="$ASTRA_TEST_CV_PYTHON"
out=$(mktemp -d)
ext=dist/astra_modeler-0.7.0.zip
demo=astra_modeler/demo
agent=astra_modeler/agent.py
~~~

4 系のワーカーを試すときは別環境の `numpy==1.26.4 opencv-python-headless==4.11.0.86` を使う。アドオンはこのテスト用環境変数を参照しない。通常の利用時はアドオン設定か CLI の Python を指定する。

## 配布物と回帰テスト

~~~bash
# ソースと ZIP、試験記録、HTML に埋め込んだ画像、保存済み判定の再計算
python scripts/package.py --check
python scripts/check_fit.py
python scripts/check_release.py
python docs/v31/check_kit.py

# インストールと公開 CLI
blender --command extension validate "$ext"
python tests/fit/install.py "$ext"
"$cv" tests/fit/kit.py dist/*0.7.0.zip
python tests/studio/kit.py dist/*0.7.0.zip
python tests/v31/cli.py dist/*0.7.0.zip
python tests/cli.py "$ext" models/radio_start.blend

# 300 件と個別の往復テスト
python tests/studio/external.py
python tests/fit/gates.py
python tests/fit/protection.py
"$cv" tests/fit/vision.py
for test in integration v2/suite v3/suite v31/suite studio/blender fit/blender fit/roundtrip
do
  blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "tests/$test.py" || exit 1
done
~~~

`scripts/check_release.py` は 0.6 の保存済みライラ、過去の A/B の応答記録、旧配布物も確認する。開発差分を元のリポジトリへ適用した状態で使う。`scripts/check_fit.py` は OpenCV や Blender なしでも動作し、記録の整合性を検査する。再実行して同じ秒数が出ることを要求しない。

`bpy` モジュール版を試す場合は対象 Python の空の仮想環境に上表の `bpy` と `numpy` をインストールする。`ASTRA_TEST_CV_PYTHON` は別のワーカー環境を指す。そのうえで `python tests/fit/blender.py` と `python tests/fit/roundtrip.py` を実行する。

## Blender 内の選択と再評価

次の試験には作業用の空フォルダーを使う。`flow.py` は既知の正負の移動を投影し、`finished.py` は同梱の原型と設定画を使って、最初の仕上げ、選択、候補の反映、次の仕上げ、自動再評価を実行する。どちらも専用ワーカーの Python が必要。アドオンへの試験用コマンドの追加は不要。

~~~bash
mkdir "$out/flow"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/fit/flow.py -- "$out/flow"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/fit/finished.py -- "$out/finished"
cat "$out/finished/paths.json"
~~~

`paths.json` の `base`、`fit`、`studio`、`post` が各ディレクトリ。候補と再評価の HTML は、後述の Playwright 環境と `tests/fit/viewer.py` で表示を検証できる。

ウィンドウとイベントに関する試験には本物の Blender の画面を使う。Linux で Xvfb、xauth とソフトウェア GL がある場合の例。実行中にほかの操作を入れず、利用者の設定と別のユーザーフォルダーを指定する。入力ファイルは同梱サンプルなどの、ガイドに対応する完成シーンを開いたものにする。

~~~bash
mkdir -p "$out/config" "$out/scripts" "$out/extensions"
BLENDER_USER_CONFIG="$out/config" BLENDER_USER_SCRIPTS="$out/scripts" \
BLENDER_USER_EXTENSIONS="$out/extensions" LIBGL_ALWAYS_SOFTWARE=1 \
xvfb-run -a -s '-screen 0 1600x1080x24 -nolisten tcp' blender \
  --factory-startup --disable-autoexec --enable-event-simulate --python-exit-code 1 \
  results/v6/Lyra-Studio.blend -P tests/fit/native.py -- "$out/native"
~~~

ユーザーの通常のセッションからは実行しない。試験用ウィンドウは終了時に閉じる。左クリックの判定、Esc、Enter、通常の選択の維持、範囲の書き出し、計測の中断、計測中に選択した毛束の変更、作業用フォルダーの後始末、完了後の基準指定と原型への遷移を検査する。描画速度によりステータスの表示回数は変わる。


## 比較実験

~~~bash
"$cv" tests/fit/benchmark.py > "$out/kernels.json"
"$cv" tests/fit/timing.py > "$out/timing.json"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  -P tests/fit/segmentation.py -- "$out/seg"
"$cv" tests/fit/illustration.py > "$out/sparse.json"
~~~

- [距離・連結・エッジ](../../results/v7/kernels.json) は起動済みで同じ配列を各 7 回。[CLI 全体](../../results/v7/timing.json) は順番を入れ替えて各 5 回で、同じ方式内で ID とマスクが再現するかを見る。速度を比べる際は他の Blender 処理を同時に走らせない。
- [合成データ](../../results/v7/segmentation.json) は 3 キャラクター × 5 画角 × 3 通りの採取点。既知の最前面メッシュを教師とした 45 組の対応のある試行。`seg` に正面の入力、正解、2 方式のマスクを出力する。
- [設定画の点検](../../results/v7/sparse.json) は試作者が目視で指定した[採取点と評価点](../../tests/fit/illustration.json)を使う。64 点の正誤は面積の IoU と区別する。全画素を推定していない。配列 `missed` は `test_hair`、`extra` は `test_other` の 0 始まりの添字。

~~~bash
"$cv" "$agent" fit --recipe "$demo/character/courier.json" \
  --project "$demo/character/project.json" --guide "$demo/fit/hair.json" \
  --backend opencv --suggest --rounds 3 --allow-rig-change -o "$out/nominal"
"$cv" tests/fit/stability.py "$out/nominal" > "$out/stability.json"
"$cv" "$agent" fit --recipe "$demo/character/courier.json" \
  --project "$demo/character/project.json" --guide "$demo/fit/hair.json" \
  --backend opencv --suggest --rounds 1 --stability -o "$out/strict"
"$cv" tests/fit/stability.py "$out/strict" > "$out/rig-stability.json"
python "$agent" studio --recipe "$demo/character/courier.json" --part hair \
  --plan "$out/strict/plan.json" --views front left right upper_l upper_r bare \
  --size 384 --samples 4 -o "$out/studio"
~~~

最初の実行はボーン変更を許可して初期試作の条件を再現する試験。[初期の判定](../../results/v7/lyra.json)・[プラン](../../results/v7/plan.json)・[Studio](../../results/v7/studio.json) と [独立再集計](../../results/v7/stability.json) は alpha.1 の記録。alpha.2 ではリグ情報を加えるため ID が変わる。

2 回目が既定のリグ検査と任意の位置ずれ検査を組み合わせる例。[判定](../../results/v7/rig.json)・[プラン](../../results/v7/rig-plan.json)・[Studio](../../results/v7/rig-studio.json)・[独立再集計](../../results/v7/rig-stability.json) を収録。保存マスクから再度計測する独立スクリプトは判定関数を共用する。統合版の `stability.passes` は画像と可視率での通過数、独立スクリプトの `passes` はリグも含めた通過数。半量案は前者が 9 / 9 でも後者は 0 / 9。

繰り返しの検査には、2 回目のコマンドで `--rounds 3` を指定し、別フォルダーへ出力する。記録した [3 回の結果](../../results/v7/rig-rounds.json) はワーカーに OpenCV 4.11.0 を使用した。`scripts/check_fit.py` が基準と前回の通過案に対する 9 候補の判定と累積プランを再現する。

## 保存して開き直す

~~~bash
for id in base r1-quarter
do
  python "$agent" build --recipe "$out/studio/$id/recipe.json" \
    --project "$out/studio/$id/project.json" --require-pass \
    --save "$out/$id.blend" -o "$out/built-$id"
  python "$agent" finish "$out/$id.blend" --name Lyra --style cel --rig \
    --height 896 --samples 6 --shots portrait turn --save "$out/$id-stage.blend" -o "$out/stage-$id"
  python "$agent" verify "$out/$id-stage.blend" --name Lyra --study "$out/studio" \
    --id "$id" --require-pass --expressions Blink Bright Worried Serious Look.L Look.R -o "$out/verified-$id"
  blender -b --factory-startup --disable-autoexec "$out/$id-stage.blend" --python-exit-code 1 \
    -P tests/fit/rig_file.py -- "$out/strict/fit.json" "$id" "$out/rig-$id.json"
  blender -b --factory-startup --disable-autoexec "$out/$id-stage.blend" --python-exit-code 1 \
    -P tests/fit/ink.py -- Lyra "$demo/character/project.json" "$demo/fit/hair.json" "$out/ink-$id"
done
~~~

`rig_file.py` は同梱ライラのリグ付き保存ファイルを開き、予定していたボーン名と親を一つずつ比べる。`ink.py` は新規のバックグラウンドプロセスで、セル調の輪郭部分だけを一時的に 0〜2 倍にする。実際の計測条件は `line-1.0`、外形線のない状態は `line-0.0`。全試験で入力を再保存しない。生成されるバイナリのハッシュは Blender の保存ごとに変わり得る。比較にはレシピ、実際の親子関係、同条件の投影を使う。

1 本だけを調べる再現例では、`--guide examples/fit/lyra-wispy.json` を使う。計測の領域と抽出の色は同じで、動かせる毛束だけを限定する。複数案を比較するときは必ず未使用の保存先を指定する。

## 毛束の選択画面とガイドの往復

[操作できる版](../../dist/Astra-0.7.0-Locks-ja.html)は保存済みの 7 通りの結果を表示できる。独自モデルの選択画面は、開発キットで次のように作る。HTML 生成には標準の Python 3.11 以上を使用する。

~~~bash
python scripts/lock_picker.py "$out/strict" -o "$out/choose.html"
# HTML で Crest と Parting を外してガイドを保存。ダウンロード先に合わせてパスを指定
selected=/path/to/fit-wispy.json
"$cv" "$agent" fit --recipe "$demo/character/courier.json" \
  --project "$demo/character/project.json" --guide "$selected" \
  --backend opencv --suggest --rounds 1 --stability -o "$out/wispy"
python scripts/lock_picker.py "$out/strict" "$out/wispy" -o "$out/compare-locks.html"
python tests/fit/picker_ui.py "$out/compare-locks.html" "$out/picker-downloads"
python tests/fit/picker_ui.py dist/Astra-0.7.0-Locks-ja.html "$out/picker-all" --complete
~~~

**入力の範囲**　先頭に全候補を含むガイドで計測したディレクトリを置く。髪の輪郭だけを対象に、`fit` の計測または `--suggest --rounds 1` を使用する。提案を比較する場合は全身でリグ保護を有効にする。`fit` 担当の輪郭領域が複数あるときは `--target fringe` のように ID を指定する。ステージ計測、手描き PNG や補正ファイルのあるガイドをこの画面には混ぜない。補正ファイルは変更前のガイドに結び付くため、Fit 側で作り直す。

**組み合わせを増やす**　上記画面から出力された `picker-downloads/1.json` などをガイドにし、次のように他の 5 条件を測る。基準モデル、各画像、カメラ、対象マスク、計測領域、環境、位置ずれ検査の有無を統一する。

~~~bash
for i in 1 2 3 5 6
do
  "$cv" "$agent" fit --recipe "$demo/character/courier.json" \
    --project "$demo/character/project.json" --guide "$out/picker-downloads/$i.json" \
    --backend opencv --suggest --rounds 1 --stability -o "$out/sub-$i"
done
python scripts/lock_picker.py "$out/strict" "$out/wispy" "$out"/sub-{1,2,3,5,6} -o "$out/all.html"
python tests/fit/picker_ui.py "$out/all.html" "$out/all-downloads" --complete
~~~

実際にテストしたのは Chromium 上での基準投影のクリック、対象外の点の無視、ボタンとキーボードの操作、空選択時の保存禁止、320 px 幅の表示、7 つの JSON 出力と未計測の案の表示。生成した Wispy の JSON を読み戻したところ、同じ環境で元の結果とプランが一致した。`scripts/check_fit.py` は配布 HTML の再構成、19 案の判定、11 種の不整合の拒否も確認する。

## 追加案の Studio と保存後の検査

`results/v7/selection-plan.json` は 1 回目の検査で通過した 4 案と 2 回目の 1 案を比較用にまとめた従来の Studio 形式。対応関係は `Crest` が 1 の 4 分の 1、`CrestParting` が 3 の 4 分の 1、`CrestWispy` が 5 の 4 分の 1、`PartingWispy` が 6 の半量、`Iterated` が 7 の反復 2 回目の 4 分の 1。既存のローカルレシピに適用するときは、先に同じレシピで `fit --plan` を実行して再検査する。

~~~bash
python "$agent" studio --recipe "$demo/character/courier.json" --part hair \
  --plan results/v7/selection-plan.json --views front left right upper_l upper_r bare \
  --size 384 --samples 4 -o "$out/pooled"
~~~

「保存して開き直す」の例で `studio` ディレクトリを `pooled` にし、ループの ID を `Iterated CrestWispy PartingWispy Crest CrestParting` に置き換える。`rig_file.py` は元の提案 ID で検査するため、上の対応関係に従って元レポートのパスと `r1-quarter`、`r1-half` または `r2-quarter` を使う。もとの ID と各検査記録は [reopened-series.json](../../results/v7/reopened-series.json) に収録した。基準・初期半量・初回 4 分の 1・Wispy 全量および半量と合わせ、生成レシピが同じものを重複させずに 10 ファイルを検査した。

`scripts/check_fit.py` は通過案のレシピの集合が保存済みの集合と一致すること、保存時のハッシュと各検証の対応、ボーン構成、6 視点、6 表情、線幅 0 での毛先のマスクの一致、5 種の線幅と 5 種の境界 F1 の測定を確認する。`verify` が検査した表情は有効化した対象数の一致であり、顔の好みを採点するものではない。

## HTML とブラシの往復

Playwright 1.62、Chromium 156 で HTML 本文をそのまま空白ページに読み込んだ。検証環境は `file://` への直接遷移を制限しているため、OS からのダブルクリックによる起動経路は未確認。画像の復号、候補・部位・表示の切替、ブラシ、取り消し、保存、390 px 幅での横方向のはみ出しと外部通信の有無を調べた。別の設定画を使った 2 モデル比較でも同じ操作を確認した。

~~~bash
python "$agent" fit-guide --project "$demo/character/project.json" --refs face front -o "$out/editor"
python tests/fit/author.py "$out/editor" "$out/editor-test"
"$cv" "$agent" fit --recipe "$demo/character/courier.json" \
  --project "$demo/character/project.json" --guide "$out/editor-test/drawn.json" \
  --backend opencv -o "$out/drawn"
python tests/fit/viewer.py "$out/strict" "$out/ui"
"$cv" "$agent" fit --recipe "$demo/character/courier.json" \
  --project "$demo/character/project.json" --guide "$demo/fit/hair.json" \
  --backend opencv --corrections "$out/ui/edits.json" -o "$out/edited"
python "$agent" fit-compare "$out/nominal" "$out/strict" -o "$out/pair"
python tests/fit/viewer.py "$out/pair" "$out/pair-test"
~~~

前髪のマスクを 16,807 画素から 16,758 画素へ変更した。ダウンロードした連続長の合計と、再計測した `fit.json` の `candidates[0].targets.fringe.target_pixels` が一致した。0.6 の既存レポートは Node.js と jsdom 26 で `node tests/studio/report.test.cjs dist/Astra-0.6.0-Review-ja.html` を実行。

Ruff 0.17.8 で `ruff check astra_modeler tests/fit scripts` と `ruff format --check astra_modeler tests/fit scripts` を実施。全追跡ファイルを対象にした場合、変更対象外の `blank/measure.py`、`blank/public/studio.py`、`blank/study.py` に既存の指摘が計 36 件ある。
