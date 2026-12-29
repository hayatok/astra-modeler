# Astra Modeler 0.10.0　アトリエ

髪型を設計してから、顔・身体・衣装を持つアニメ調のキャラクターを組み立て、ポーズを付けた状態で仕上がりを確認できるようになりました。

**新規プロジェクト向けの非互換版です。** 0.9 以前のシーン、レシピ、コマンドの移行には対応していません。以前の作品のために[旧版](https://github.com/hayatok/astra-modeler/releases/tag/v0.9.0)とファイルの控えを残してください。

## まず試す

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Complete-ja.zip) を展開し、`Astra-0.10.0-Start-ja.html` を開くと、手順・配布ファイル・比較画面をまとめて利用できます。Blender には中にある `astra_modeler-0.10.0.zip` を指定します。必要なものだけ個別に取得することもできます。

- [Blender 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/astra_modeler-0.10.0.zip) を Blender 4.3 以降で「ディスクからインストール」し、3D ビューポートの N パネルから **Astra → Astra アトリエ** を開きます。
- [Codex 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/astra-modeler-codex-0.10.0.zip) はプロジェクトの `.agents/skills/` に展開します。Python 3 と Blender が必要です。SVG & 3D Design を併用する場合は両スキルを指定します。[依頼文と前髪・目元の修正手順](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/codex-ja.md)も用意しました。
- [作例のコハク](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Kohaku.zip) は展開して **index.html** で髪と配色の設計、**model.html** で動き、**model.blend** で全身、**hair.blend** でカーブを確認できます。[日本語版の操作画面で前髪を1束直す手順](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/blender-ja.md)も用意しました。

![コハクの設定画、Blender の全身、Godot で手を振る姿と笑顔](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.10.0/docs/v10/playback.jpg)

## 0.9.0 からの変更点

| 対象 | 主な変更 |
| --- | --- |
| 身体 | 首から肩、手指、腰、足先までを一続きの面で構成。肩の傾き、胸郭と骨盤の位置、手首、膝頭とふくらはぎの形を調整。肘と膝を曲げたときの潰れを補助骨4本で軽減 |
| 顔 | 顎・頬・まぶた・目尻・眉・口の形を調整。左右の虹彩に描き込み。全身と別角度の顔のアップを合わせ、表情・まばたき・視線を確認 |
| 髪 | 分け目、つむじ、結び目を決め、主束・補助束・毛先の順で設計。自由曲線、厚み、ねじり、編み込み、左右反転、束のまとめ編集に対応。虹彩にかかる量を予測し、前髪の別案を提示 |
| 衣装・装飾 | プリーツの間隔やフレア、袖、ショートパンツ、ボレロ、ブーツを組み合わせ可能。ベルトの留め具の形状を修正。閉じた SVG から厚みのある装飾を作り、胸・髪・靴に取り付け |
| 配色 | 部品名と下絵を出力し、SVG のパスで髪の色筋や服の切り替え、手袋などを着色。頂点色と部分テクスチャを立体と一緒に保存 |
| 設定画との比較 | 目印と正面・側面の輪郭で体型を合わせ、背面は確認用に保持。確認画像の上で部位を選び、変位を指定。19の撮影方向・部位から修正前後を比較 |
| Codex 連携 | SVG & 3D Design と、設定画、4方向の毛束設計図、編集用 SVG、確認画像、`handoff.json` を受け渡す。追加で役立つ参考画の候補をエージェントに伝える。外部への自動送信や API キーの設定は不要 |
| ゲーム向け | リグ、7つの表情・視線チャンネル、任意の手振りを GLB に保存。ブラウザで回転・再生し、選んだ毛束の編集へ移動。Godot 用の色・輪郭・補助骨の処理は別配布 |
| 構成の整理 | 制作画面と CLI をアトリエに統一。旧版の原型・仕上げ切替、一括採点、任意メッシュ向けの検査、旧 OpenCV 連携と移行処理を削除。Blender 用 ZIP は展開後で130ファイル、1,557,479バイトから75ファイル、748,379バイトに縮小 |

## 効果を確認する

[新旧の全身と顔](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/characters.jpg)　[色を外した造形](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/clay.jpg)　[5人のポーズと表情](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/movement.jpg)　[曲げた関節](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/bends.jpg)　[顔の仕上げ](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/looks.jpg)　[ユラの初期案と採用案](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/design.jpg)　[毛束の設計](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/kohaku.jpg)　[着色の前後](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/paint.jpg)

- 0.9.0 と 0.10.0 の初期候補で、同じ4枚の設定画からモデルを作り、正面・側面・背面の12組で比較しました。シルエットの平均 IoU は **75.26% → 81.95%**。10組で上がり、ソラの正面と背面では下がりました。撮影後にソラを修正した案は集計から外しました。
- 0.10.0 の5人で同じポーズを再現し、補助骨の重みだけを切り替えました。立ち姿を100%とした断面積の平均は、手振り時の右肘で **65% → 92%**、膝曲げ時の左膝で **83% → 96%** でした。
- コハクでは主束13本から合計73本まで段階的に設計しました。初期候補で髪を設計し、正式版では同じ73束・顔・体型を使って着色前後を確認しました。
- 比較画面の **レイ → 顔の仕上げ** では、顔の24点を同じ位置に保って配色と光を変えた例と、前髪・眉・まぶたにも手を入れた例を切り替えられます。右の案のレシピをそのまま保存できます。さらに [鼻の影だけを直した例](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/shadow.jpg) も用意しました。

正式版では初期候補からベルトと部分着色を修正し、ナギ、レイ、ユラと着色済みのコハクで追加確認しました。全員分の再撮影は行わず、集計には完了済みの初期候補の実験を使いました。新旧の比較は衣装・髪型や各版の生成条件の差を含みます。輪郭の一致率から見た目の好みは推定できません。比較画面の「好みで比べる」では顔・身体・髪を版名を伏せて見比べられます。回答は端末内で扱います。

## 配布ファイル

| ファイル | 用途とダウンロード |
|---|---|
| astra_modeler-0.10.0.zip | [Blender 拡張](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/astra_modeler-0.10.0.zip) |
| astra-modeler-codex-0.10.0.zip | [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/astra-modeler-codex-0.10.0.zip) |
| Astra-0.10.0-Start-ja.html | [最初の一体を作る手順](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Start-ja.html) |
| Astra-0.10.0-Guide-ja.html | [設定画の範囲と目印を記録する編集画面](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Guide-ja.html) |
| Astra-0.10.0-Review-ja.html | [新旧比較、顔合わせ、ポーズと表情、レイとソラの修正例](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Review-ja.html) |
| Astra-0.10.0-Kohaku-ja.html | [13・44・73束の比較、前髪の修正と部分着色](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Kohaku-ja.html) |
| Astra-0.10.0-Kohaku.zip | [編集可能なコハクと設定画、毛束の各段階、GLB と3Dビューア](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Kohaku.zip) |
| Astra-0.10.0-Recipes.zip | [6人の生成条件とソラ・コハクの別案、全8点の JSON](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Recipes.zip) |
| ATELIER-ja.md | [操作手順、パラメーター、SVG の仕様、検査範囲](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/ATELIER-ja.md) |
| results-ja.md | [検証結果と制約](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/results-ja.md) |
| astra_modeler_godot-0.10.0.zip | [任意。Godot 4.7.2 向けの表示用スクリプト](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/astra_modeler_godot-0.10.0.zip) |
| Astra-0.10.0-Complete-ja.zip | [上記11ファイルとその照合値を一括取得](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/Astra-0.10.0-Complete-ja.zip) |
| SHA256SUMS.txt | [一括版を含む12ファイルの照合値](https://github.com/hayatok/astra-modeler/releases/download/v0.10.0/SHA256SUMS.txt) |

## 使用上の注意

編集用の .blend とレシピは両方保存してください。手作業でメッシュを変更した内容はレシピに入りません。GLB の頂点色と部分テクスチャには固定の陰影が入ります。全身を独立に塗れる UV、髪・布の物理シミュレーション、Blender 固有のシェーダーは含みません。新しいモーションでは肘と膝の補助骨も動かします。ゲームで使う際は負荷や骨数を実際の対象環境で確認してください。

[日本語ガイド](https://github.com/hayatok/astra-modeler/blob/v0.10.0/README-ja.md)　[検証の詳細](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/results-ja.md)　[再現方法](https://github.com/hayatok/astra-modeler/blob/v0.10.0/docs/v10/testing-ja.md)
