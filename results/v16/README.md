# Astra Modeler 0.16.0　測定の再現

[結果と制約](../../docs/v16/results-ja.md) ・ [集計値](checks.json) ・ [作例](../../examples/v16/README-ja.md)

1. 同じ `singer.json` と `concert.json` で生成した0.15.0のシーンを `old/model.blend` として用意します。0.15.0の[配布物](https://github.com/hayatok/astra-modeler/releases/tag/v0.15.0)に含まれるサンプルと同じ入力です。
2. 作例の説明に従い、0.16.0で `plain/model.blend`（追加の仕上げなし）と `nao/model.blend`（`finish.json` あり）を生成します。各フォルダーをリポジトリ直下に置いた場合は次のように実行します。

~~~sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P scripts/fitting_report.py -- old/model.blend nao/model.blend measured.json plain/model.blend
~~~

出力先は新しいファイル名を指定します。`before` は旧版、`unadjusted` は新版の標準、`after` は新版の仕上げ後です。`poses` は調整に使った腕の4姿勢、`other_poses` は別に測った手振りと前屈です。

`groups` に含まれる部品だけが対象です。`n` は頂点数、`below_1mm` と `below_0_1mm` はそれぞれ法線方向の距離が −1 mm と −0.1 mm 未満の頂点数、`worst_mm` は最小の符号付き距離です。`pairs` は対象頂点を含む衣装三角形と素体の交差ペア、`self_pairs` は対象部品全体で頂点を共有しない三角形同士の自己交差ペアです。`body_self_pairs` は同じ検査を素体全体に適用した結果です。姿勢の合計は延べ数です。浮動小数点やBlenderの版、三角形分割で値が変わり得ます。
