## 水彩のミオの前髪を修正しました

**[Blender 拡張をダウンロード](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/astra_modeler-0.13.1.zip)** ・ [作例を含む一括版](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Complete-ja.zip) ・ [6枚を重ねて見比べる](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Review-ja.html)

0.13.0 で薄い前髪を作ると、生え際で毛束が急に細くなり、眉に向かって等間隔の線が垂れたように見えていました。0.13.1 では、分け目から額へ下ろす髪と耳へ流す髪を分け、顔の丸みに沿って毛先までつなげました。

![左から設定画、0.13.0、0.13.1。水彩のミオの前髪と顔まわり](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/refinement.jpg)

[ナオとミオの比較](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/highlights.jpg) ・ [6枚の正面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/front.jpg) ・ [斜め35度](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/turn.jpg) ・ [頭部全体](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/wide.jpg) ・ [背面](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/back.jpg) ・ [俯瞰・頭頂・横顔](https://raw.githubusercontent.com/hayatok/astra-modeler/v0.13.1/docs/v131/angles.jpg)

### 変更点

- **前髪**　薄い場合は根元から前へ下ろす量を抑えます。厚い場合は毛先まで量感を残します。中央と左右で長さとカーブを変えました。
- **顔まわり**　こめかみ、頬、耳の後ろを別々に通るようにしました。結んだ髪から外れる毛束も耳の上で折れにくくしました。
- **原画への合わせ方**　一か所だけ飛び出した外縁を追いすぎず、連続したふくらみと左右差を残します。手で編集した毛束を優先します。
- **水彩の仕上げ**　前髪が落とす影を軽くし、流れに沿う細い筆跡を加えました。細い先端で法線がゼロになり GLB の出力に失敗する場合も修正しました。
- **Blender と Codex**　設計図の「前髪が途中で急に細くなる箇所を確認」から毛束を選べます。Codex は `handoff.json` の `fringe_taper` で同じ場所を確認できます。

### 同じレシピで比べた結果

ミオの前髪11束で、短い区間に幅が65%以上減る束は **9束から0束** に減りました。通常の尖った毛先を除いて計測しています。正面の外縁のずれは **9.79 px から 7.59 px** になりました。

顔、衣装、画風、カメラ、髪の設定を揃えた4人・6枚の平均です。中段では個別調整前の髪型を使い、調整の効果を別に確認しています。

| 条件 | 正面の外縁のずれ ↓ | 頭部の類似度・正面 ↑ | 頭部の類似度・斜め ↑ |
| --- | ---: | ---: | ---: |
| 0.13.0 最終設定 | 8.88 px | 0.8706 | 0.8496 |
| 0.13.1 個別調整前 | 10.85 px | 0.8562 | 0.8502 |
| 0.13.1 同じ最終設定 | 7.99 px | 0.8679 | 0.8574 |

外縁のずれは正面887 px四方の画像で計測し、平均で約10.1%減りました。画像の特徴類似度は斜めで6枚中5枚が上昇し、正面の平均はわずかに低下しました。ミオも正面の類似度は低下しています。髪の形を選ぶときには、前髪が途中で細くなりすぎないことと、額や耳へのつながりを重視しました。

6枚すべてを開発に使用しました。未知の設定画での再現性と好みは未評価です。原画のない頭頂や背面には推定が含まれます。全身の三角形数は6体合計で約2.4%増えました。GLB のエラー・警告は全6体で0件です。

[各図の結果、測定方法、参考資料](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/results-ja.md) ・ [再現手順](https://github.com/hayatok/astra-modeler/blob/v0.13.1/docs/v131/experiment-ja.md)

### インストールと作例

一括版を展開して [スタートガイド](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Start-ja.html) を開きます。Blender 4.3 以降の「ディスクからインストール」には、内側の `astra_modeler-0.13.1.zip` をそのまま指定します。作例は Blender 4.5.10 LTS で確認しました。

- [設定画・計測点・レシピ](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Recipes.zip) ・ [計測画面](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Guide-ja.html) ・ [制作マニュアル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/ATELIER-ja.md)
- [毛束を編集できる曲線と全身モデル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Portraits.zip) ・ [ゲーム用 GLB 6点](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Game.zip) ・ [ミオを3Dで確認](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/Astra-0.13.1-Mio-ja.html)
- [Codex スキル](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/astra-modeler-codex-0.13.1.zip) ・ [Godot 連携](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/astra_modeler_godot-0.13.1.zip) ・ [SHA-256 照合値](https://github.com/hayatok/astra-modeler/releases/download/v0.13.1/SHA256SUMS.txt)
