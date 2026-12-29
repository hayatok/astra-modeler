# Astra Modeler v0.11.0　原画の表情を立体にする

[**一括ダウンロード**](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Complete-ja.zip)　[Blender 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra_modeler-0.11.0.zip)　[Codex 用 ZIP](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra-modeler-codex-0.11.0.zip)　[比較室](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Review-ja.html)

目の大きさが合っているのに表情が違うとき、上まぶたの位置、光の大きさ、眉と目の間隔、口角を個別に直せるようにしました。顔だけで試行し、気に入った形を髪の設計と全身生成に引き継げます。

![原画、0.10.0、0.11.0 の手仕上げ例を同じカメラで比較](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.11.0/docs/v11/front.jpg)

**左は原画、中央は0.10.0、右は0.11.0の手仕上げ例です。** 右には計測点の追加と造形・彩色の手作業が含まれます。[同じ入力での比較](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.11.0/docs/v11/default.jpg) ・ [目と眉](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.11.0/docs/v11/eyes.jpg) ・ [斜めの比較](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.11.0/docs/v11/turn.jpg)

## 0.10.0 からの変更点

- **造形**　顔の設定を22項目から49項目に拡張。輪郭と鼻、まぶた、虹彩、眉、唇と頬の5つに分けました。あご先の長さと丸み、頬の面、鼻筋の陰影、唇の山と色、そばかすを調整できます。
- **目と眉**　上下まぶたの丸みとピーク、目尻のはね、虹彩の寄りと縦横比、瞳孔、光の位置と大きさ、眉の長さ・太さ・眉頭の反りを別々に設計できます。
- **計測**　正面の絵に余計な俯きが生じるのを抑えました。顔の細部に左右計24個の任意点を追加。調整用の点と検証用の点を分け、目尻の上がりや口角などの差を画素単位で表示します。
- **原画から線を読む**　`--trace-face` は目の周囲の線や光をローカルで測ります。手動点を保護し、曖昧な点は見送ります。眉の太さは `--trace-brows` で追加できます。
- **顔だけを試す**　`--study-face` で全身の生成を省き、`--face-parts` で調整部位を制限できます。Blender 側にも範囲選択を追加しました。
- **修正と引き継ぎ**　`face-guide.html` で自動点の確認、拡大、1 px の微調整、手動点の保持と取り消しができます。Codex 用スキルに SVG & 3D Design と連携する顔の確認手順を追加しました。
- **配布作例**　新しい原画4枚と4体の編集用シーン、GLB、レシピ、比較室を同梱します。作例と原画はアドオン本体の外に分けています。

## 比較結果

以前の完成モデルは使わず、4人とも同じ初期条件、照明、カメラで制作しました。各人の正面は 887 × 887 px です。

| 4人の平均 | 共通26点の位置誤差 ↓ | 調整に使わない瞳孔2点の誤差 ↓ | 目元の暗い画素の重なり ↑ |
|---|---:|---:|---:|
| 0.10.0 | 10.99 px | 3.90 px | 45.7% |
| 0.11.0 同じ点 | 2.31 px | 3.51 px | 55.8% |
| 0.11.0 同じ点＋目の線 | 2.34 px | 2.17 px | 60.2% |
| 0.11.0 手仕上げを含む | 2.17 px | 2.09 px | 62.6% |

4人とも目元の画素の重なりが改善しました。ヒナタの瞳孔位置は旧版のほうが近く、一部の口元は仕上げで線の一致が下がりました。数値は魅力やかわいさの評価には使っていません。[測定方法、個別結果と限界](https://github.com/hayatok/astra-modeler/blob/v0.11.0/docs/v11/results-ja.md)

配布モデルはまばたき・視線・表情の192条件を通過しました。4体の GLB で Khronos 検証のエラー・警告はゼロです。Blender 4.5.10 LTS でモデルを開き直し、アニメーションと表情も照合しました。

## 配布ファイル

| ファイル | 用途 |
|---|---|
| [一括ダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Complete-ja.zip) | 展開後に Start-ja.html を開くと、各ファイルを選べます。 |
| [Blender 用アドオン](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra_modeler-0.11.0.zip) | Blender 4.3 以降で「ディスクからインストール」に指定します。 |
| [Codex 用スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra-modeler-codex-0.11.0.zip) | プロジェクトの .agents/skills/ に展開します。 |
| [顔の比較室](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Review-ja.html) | 原画と新旧の顔を並べ、正面、斜め、横顔、表情を切り替えます。 |
| [ルリの立体を見る](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Ruri-ja.html) | WebGL 2 対応ブラウザーで顔を回し、まばたきと視線を確認します。 |
| [4人の .blend と GLB](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Portraits.zip) | 生成済みの編集用シーンとゲーム用の書き出しです。 |
| [原画とレシピ](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Recipes.zip) | 初期条件、計測点、仕上げ、測定結果が入っています。 |
| [設定画の計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Guide-ja.html) | 原画を開いて目や眉の位置を記録します。画像は端末内で処理します。 |
| [日本語マニュアル](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/ATELIER-ja.md) | 顔、毛束、全身、衣装の調整と書き出しを説明します。 |
| [検証結果](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/results-ja.md) | 同じ入力での比較と、手仕上げ後の比較を分けて掲載しています。 |
| [Godot 連携](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/astra_modeler_godot-0.11.0.zip) | 頂点色の表示や関節の補正に使います。 |
| [最初に読む](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/Astra-0.11.0-Start-ja.html) | 一括ダウンロードを展開した場所で開く案内ページです。 |
| [SHA-256 一覧](https://github.com/hayatok/astra-modeler/releases/download/v0.11.0/SHA256SUMS.txt) | 受け取ったファイルの照合に使います。 |

ブラウザー用の HTML は保存してから開きます。Blender 用 ZIP を展開する必要はありません。制作は新規シーンから始めてください。旧版との互換性は保証していません。ゲームへの組み込みは実際のエンジンで輪郭、陰影、負荷を確認してください。
