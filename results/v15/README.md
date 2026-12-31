# 0.15.0 の検証を再現する

リポジトリのルートで、Python 3.11 以降と Blender 4.5.10 LTS を使います。次の例は Bash です。`blender` が検索パスにない場合は `BLENDER` にその絶対パスを設定します。出力先には未使用の名前を選びます。次のコマンドは保存済みの検証記録を書き換えません。

## 入力検査とモデル

~~~sh
export BLENDER="${BLENDER:-blender}"
AGENT=astra_modeler/agent.py
P=examples/v15
D=work/project
python -S tests/atelier/preflight.py
python "$AGENT" doctor --recipe "$P/singer.json" --extension "$P/concert.json" --guide "$P/guide.json" -o "$D/delivery"
python "$AGENT" atelier --recipe "$P/singer.json" --extension "$P/concert.json" --guide "$P/guide.json" --views face turn profile nape front --height 620 --samples 6 --glb --require-clean -o "$D/delivery"
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P tests/atelier/extensions.py -- "$D/delivery"
~~~

`EXTENSIONS PASS` に続く JSON が `checks.json` の `blender` から `reimport` までに対応します。別の Blender 版で単独試験するには、末尾の `-- "$D/delivery"` を外します。テスト中に一時ファイルを生成して、公開 API とパネルから作ったシーンを比較します。`extension` はレシピの参照、`source` はソース版での相対パスです。

## 動く髪の特定とエディター

Node.js、Playwright、Chromium、Noto Sans CJK JP が必要です。Playwright 付属の Chromium を使用しない場合は実行ファイルのパスを環境変数 `CHROME` に設定します。テストは手元の HTML と画像だけを使います。

~~~sh
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/extension_shots.py -- "$D"
python "$AGENT" capture "$D/orbit.blend" --camera Orbit --frames 1 9 17 --render --samples 4 -o "$D/turn"
node tests/atelier/authoring.cjs "$D/delivery" "$D/turn" "$D/clicked.json"
python "$AGENT" pick "$D/orbit.blend" --pins "$D/clicked.json" -o "$D/picked"
node scripts/extension_plate.cjs "$D" "$D/checks.jpg"
~~~

`picks_by_frame` は `pick` の標準出力 `selected` と `clicked.json` の `pins[].at` の組です。撮り直した場合はそのフレームのピンを使います。元の計測と画像が一致しているか確認してから、検証図を作成してください。

## 要確認が残るケース

`guide.json` をコピーし、`portrait.protect.tolerances_px` の `outer.L` を 0.15 に変更して `work/project/strict.json` に保存します。以下の1行目は技術検査を通ります。2行目の終了コードは意図的にゼロ以外になります。

~~~sh
python "$AGENT" atelier "$D/orbit.blend" --pins "$D/clicked.json" --guide "$D/strict.json" --no-render --require-pass -o "$D/notice"
python "$AGENT" atelier "$D/orbit.blend" --pins "$D/clicked.json" --guide "$D/strict.json" --no-render --require-clean -o "$D/blocked"
~~~

`status_test` は2行目の標準エラーの `error` オブジェクトです。`blocked` が作成されていないことを確認します。
