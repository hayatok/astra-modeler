## 髪の造形を刷新しました

0.13.0 は、髪が頭に大きく被さって見える問題に取り組みました。頭の曲面から毛束を伸ばし、額の見える範囲、こめかみの幅、耳の前後を通る毛の流れを設定画に合わせられます。ミオの眉が前髪の隙間から見えるところと、ナオの頬の外側から襟足へ巻き込む毛先に注目してください。

**[一括版をダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Complete-ja.zip)**　・　[Blender 拡張本体](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra_modeler-0.13.0.zip)　・　[原画と新旧モデルを重ねる比較ビューアー](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Review-ja.html)

![左から設定画、0.12.0、0.13.0。ナオとミオの前髪と顔まわり](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/highlights.jpg)

[6枚の正面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/front.jpg) ・ [斜め35度](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/turn.jpg) ・ [頭部全体](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/wide.jpg) ・ [背面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/back.jpg) ・ [俯瞰・頭頂・横顔](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/angles.jpg) ・ [頭頂の試作と採用案](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.0/docs/v13/refinement.jpg)

### Blender と Codex でできること

- **原画に幅を合わせる**　髪型を設計し、位置合わせ済みの正面画から左右の外縁を高さごとに計測します。Blender の「原画の髪に合わせる」と Codex の `--fit-hair` が同じ計測を使います。
- **顔を囲む毛束を調整する**　生え際、額の開き、前髪の密度、頬に沿う長さ、毛先の流れを個別に指定できます。つむじから短い分け目に沿って毛束を広げ、耳まわり、結び目、髪留めの取り付けも見直しました。
- **修正する束を見つける**　`--plan-hair` で設計図を開き、原画とのずれが大きい位置から該当する束を選べます。Blender の曲線でも編集できます。

### 0.12.0 と比較

前回の設定画6枚（4人、うちナオは3画風）を使い、顔の49項目、身体、衣装、画風、カメラ、照明を固定しました。数値は6枚の平均です。

| 条件 | 正面の外縁のずれ ↓ | 頭部の特徴類似度・正面 ↑ | 頭部の特徴類似度・斜め ↑ |
| --- | ---: | ---: | ---: |
| 0.12.0 | 60.12 px | 0.8291 | 0.8116 |
| 0.13.0 自動調整直後 | 11.62 px | 0.8568 | 0.8449 |
| 0.13.0 採用案 | 8.88 px | 0.8706 | 0.8496 |

887 px 四方の正面像で、左右の外縁の平均絶対誤差は **自動調整で80.7%減、採用案で85.2%減** でした。自動調整では旧版の髪型や長さの指定を使いました。採用案では各設定画に合わせて分け目や密度なども調整しました。個々の毛束の制御点を手で修正した例はありません。

採用案の DINOv2 特徴類似度は旧版を正面・斜めの全12比較で上回り、自動調整直後と比べると9比較で上がりました。採用時には頭頂の不自然な横筋や斜めからの毛流れも見ています。類似度は好みや美しさを評価する尺度には使えません。全6枚を開発に使用しており、未知の設定画への効果は未検証です。

ソラの頭頂側の幅とミオの毛先の規則性にはまだ調整の余地があります。頭頂と背面は設定画にない方向を推定しました。全身の三角形数は6体合計で約16.6%増えました。髪の自動物理は含みません。

[検証結果と各画像の数値](https://github.com/hayatok/astra-modeler/blob/v0.13.0/docs/v13/results-ja.md) ・ [再現手順](https://github.com/hayatok/astra-modeler/blob/v0.13.0/docs/v13/experiment-ja.md) ・ [検証結果を保存](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/results-ja.md)

### インストールと作例

一括版を展開して [スタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Start-ja.html) を開きます。Blender 4.3 以降の「ディスクからインストール」には、内側の `astra_modeler-0.13.0.zip` をそのまま指定します。作例は Blender 4.5.10 LTS で確認しました。

- [設定画・計測点・レシピ](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Recipes.zip) ・ [計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Guide-ja.html) ・ [制作マニュアル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/ATELIER-ja.md)
- [毛束を編集できる曲線と全身モデル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Portraits.zip) ・ [ゲーム用 GLB 6点](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Game.zip) ・ [ナオを3Dで確認](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/Astra-0.13.0-Jewel-ja.html)
- [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra-modeler-codex-0.13.0.zip) ・ [Godot 連携](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/astra_modeler_godot-0.13.0.zip) ・ [SHA-256 照合値](https://github.com/hayatok/astra-modeler/releases/download/v0.13.0/SHA256SUMS.txt)
