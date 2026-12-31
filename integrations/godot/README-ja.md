# Astra アトリエの GLB を Godot で使う

Astra Modeler 0.11.0 で `--glb` を指定し、陰影を cel にして書き出したファイルが対象です。連携スクリプトは 0.10.0 と同じです。旧版での確認は Godot 4.7.2 で行いました。Blender で編集するときには不要です。

## エディターで読み込む

1. ZIP の中の `astra` フォルダーを Godot プロジェクト直下に置きます。`res://astra/post_import.gd` が見えることを確認します。
2. GLB をプロジェクトに置き、ファイルシステム欄で選択します。インポート欄の「Import Script」に `res://astra/post_import.gd` を指定し、再インポートします。
3. シーンにインスタンスを置きます。メッシュのサーフェスに「Astra Cel」が適用されたことを確認します。カメラを正面に置き、`--motion` で出力した場合は AnimationPlayer で Wave を再生します。1.05 秒で右手と笑顔、2.71 秒で閉じたまぶたを確認できます。

既に別のインポート処理がある場合は、そちらの `_post_import` から `preload("res://astra/atelier.gd").apply_to(scene)` を呼んでください。頂点色を利用しない設定で元の GLB が白く見える場合にも、再出力は不要です。

## 動的に読み込む

GLTFDocument で生成した Node にも同じ処理を適用できます。以下は Node3D に付ける最小例です。

~~~gdscript
extends Node3D

const Atelier := preload("res://astra/atelier.gd")

func load_model(path: String) -> void:
    var reader := GLTFDocument.new()
    var data := GLTFState.new()
    if reader.append_from_file(path, data) != OK:
        push_error("GLB を開けませんでした")
        return
    var model := reader.generate_scene(data, 60)
    if model == null:
        return
    var count := Atelier.apply_to(model, 0.56, 0.055)
    if count == 0:
        push_warning("新たに適用できるサーフェスがありません")
    add_child(model)
~~~

- `apply_to` はサーフェスに表示用マテリアルを割り当て、処理した数を返します。共有メッシュや元の材質を変更しません。材質名が `Atelier / cel` のものだけが対象です。既に適用済み、名前を変更した材質、Material Override のあるインスタンスなどはスキップします。
- 第2引数は輪郭線の太さです。等倍での単位は mm です。0 にすると輪郭用の追加描画を省けます。第3引数は縁への光の加算量です。元の塗りを比較するときは両方を 0 にしてください。細い毛束がつぶれる場合は線を細くします。
- 色は GLB の線形の頂点色と、目・髪などの描き込みテクスチャを線形空間で乗算して得ます。Compatibility と Forward+ で出力色空間を分けます。ライト不要の固定色です。照明やキャラクターの動きで額の影が移動することはありません。エンジンの露出やトーンマッピングで見え方が変わります。
- 追加メッシュや独自シェーダーがある場合は、インポート前にプロジェクトの控えを残し、個別に調整してください。ランタイムからファイルを読む場合は、その GLB 自体も配布先に含めます。

## 別のモーションを使う場合

同梱の Wave には肘と膝の補助ボーンの動きが含まれています。独自のモーションや IK を使う場合、元の骨格を維持していれば、次のように補助処理を一度だけ追加できます。`skeleton` はモデル内の Skeleton3D です。

~~~gdscript
var bends := preload("res://astra/half_bends.gd").new()
skeleton.add_child(bends)
~~~

IK の後に動くように最後の子にします。上腕・前腕・すねから、左右の ShoulderArc、ElbowArc、KneeArc に曲げの半分を与えます。0.15 以前のリグで肩の補助骨がなければ、その組を飛ばします。

補助ボーンを別途アニメーションしている場合はこの処理を外してください。リターゲットで骨名や親、レスト姿勢を変えた場合は対応する組をスキップします。穏やかな手振りで肘の内側、深く曲げた姿勢で膝の裏を確認します。自動的な衣服の衝突回避や、あらゆる角度での体積維持には対応していません。

## ファイルとライセンス

スクリプト 3 本とシェーダー 2 本に GPL-3.0-or-later を適用します。条件は同梱の LICENSE を参照してください。
