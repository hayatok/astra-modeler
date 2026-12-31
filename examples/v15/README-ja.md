# ナオのステージ衣装　Astra Modeler 0.15.0

袖口の装飾、発音用の口、後頭部の飾り束を一緒に再生成できる作例です。元のナオは 0.14.0 で使ったゲーム調のキャラクターです。

| ファイル | 内容 |
| --- | --- |
| `singer.json` | 顔・髪・体型・衣装のレシピと、必要なパックの版、内容のハッシュ |
| `concert.json` | `concert` 1.0.0。左右の金の縁、宝石、5母音の目標値 |
| `guide.json` | 固定した顔のカメラと目尻の許容差。本人の右が 1.2 px、左が 1.0 px |
| `Jewel.png` | 顔の見比べ用の原画。一括版の作例 ZIP に同梱。ソース版では `examples/styles` 内 |

## Blender で試す

Astra アトリエの「読み込み・保存」で `singer.json` を読み込みます。「衣装・表情パック」から `concert.json` を選び、「JSON を登録」「別シーンに生成」の順に実行します。表情を戻してから `Vowel.A`、`Vowel.I`、`Vowel.U`、`Vowel.E`、`Vowel.O` を一つずつ試します。腕を曲げたときの左右の縁と宝石も確認します。

## CLI で試す

作例を展開した `concert` フォルダーで実行します。`agent.py` を Codex スキル内の `astra-modeler/scripts/astra_modeler/agent.py` の絶対パスに置き換えてください。`BLENDER` には必要に応じて実行ファイルのパスを設定します。`doctor` はファイルを作りません。各出力先には新しい名前を使います。

~~~sh
python agent.py doctor --recipe singer.json --extension concert.json --guide guide.json -o draft
python agent.py atelier --recipe singer.json --extension concert.json --guide guide.json --views face turn profile nape front --height 620 --samples 6 --glb --require-pass -o draft
python agent.py atelier draft/model.blend --expression Vowel.I=0.9 --expression Blink=0.3 --expression Look.L=0.2 --pose wave --views face hand -o singing
~~~

`draft/index.html` の写真、`draft/model.html` の GLB、`draft/audit.json` の `status` を確認します。`--require-pass` は技術エラーで出力を止めます。要確認も残さない納品では `--require-clean` を選び、最後に原画・表情・変形を目で確認します。

## 編集を試す

~~~sh
python agent.py atelier --recipe singer.json --extension concert.json --plan-hair -o strands
python agent.py atelier --recipe singer.json --extension concert.json --guide guide.json --fit --face-parts lips --study-face -o mouth
~~~

- `strands/index.html` で `Ripple` を選択します。`lock_style.Ripple.follow` の `Fall7` が主束です。`follow_range` は根元側から毛先側のどこまでを共有するかを表します。
- `mouth/fit.json` の `portrait.protection` で両目尻を確認します。作例の口はすでに調整済みです。数値はこの作例専用で、別の原画にはそのまま使えません。
- 衣装と口形をまとめて変える場合は次の1行目、仕上げたモデルで口形だけを微調整する場合は2行目を使います。パックの版とハッシュが自動で更新されます。

~~~sh
python agent.py revise --recipe singer.json --extension concert.json --pack concert --guide guide.json --expression Vowel.A smile=0.46 --garment Braid.R radius=1.1 -o revision
python agent.py retune draft/model.blend --extension concert.json --pack concert --expression Vowel.A mouth=0.93 smile=0.46 --expression Vowel.U mouth_width=0.69 --glb -o voice
~~~

`voice/model.html` の「口元」を選び、「移り変わり」で2つの表情を混ぜます。`voice/changes.json` には調整した部品が記録されています。書き出したパックは対応するレシピと一緒に保存してください。
