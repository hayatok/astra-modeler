# Astra Modeler

Blender と Codex を使い、設定画から編集できる 3D キャラクターを作るためのツールです。原画と形を比べ、顔の法線画像や衣装の三面図を使って形状を調整できます。仕上げ用のシーンには、セル調の質感、表情、リグ、手を振る動きを追加できます。

**v0.3.1**　Blender 4.3 以降に対応。作例の再生や造形の計算はローカルで完結します。

<p><img src="dist/Astra-0.3.1-Lyra.png" width="312" alt="星の配達人 Lyra のセル調レンダー"></p>

[4 秒の実演動画](dist/Astra-0.3.1-Lyra.mp4) ・ [Blender 作例](results/v31/models/Lyra-Film.blend) ・ [動画入りの比較レポート](dist/Astra-0.3.1-Report-ja.html)

## 手元で使う

| 目的 | ファイル |
|---|---|
| Blender に入れる | [Blender 拡張 ZIP](dist/astra_modeler-0.3.1.zip) |
| Codex から使う | [Codex スキル ZIP](dist/astra-modeler-codex-0.3.1.zip) |
| 初めての制作 | [基本操作](astra_modeler/QUICKSTART.md) ・ [法線・断面・リグの設定](astra_modeler/SURFACE-ja.md) |

GitHub 上でファイルを開いた場合は **Download raw file** で保存します。HTML のレポートは保存したファイルをブラウザで開きます。

### Blender

1. 編集 → プリファレンス → アドオン → ディスクからインストールで、拡張 ZIP を展開せずに選択します。
2. 空のシーンで 3D ビューにマウスを置き、N → Astra → Astra Character → **Create Lyra sample** を選びます。
3. **Astra Surface** で **Load example inputs** → **Run study** を実行します。候補を確認して **Apply candidate** で反映します。
4. **Pose controls** と **Greeting loop** をオンにして **Make stage** を押します。Space で再生し、F12 でレンダーできます。

すぐに動きを見るには、同梱の `results/v31/models/Lyra-Film.blend` を開いてください。アドオンを入れる前でも再生できます。

### Codex

スキル ZIP を展開して、作業するプロジェクトに `.agents/skills/astra-modeler/SKILL.md` と隣の `scripts` が揃うように置きます。新しいセッションで `$astra-modeler` を指定してください。

> $astra-modeler で同梱の Lyra の初稿を作ってください。原画と照らし合わせて横顔とスカートを調整し、候補を比較してから別名で保存してください。

### ソースから使う

Python 3 と Blender を使います。Blender にパスが通っていないときは、環境変数 `BLENDER` に実行ファイルのフルパスを指定します。macOS では通常 `/Applications/Blender.app/Contents/MacOS/Blender` です。Windows では実際にインストールしたバージョンの `blender.exe` を指定します。

~~~sh
git clone https://github.com/hayatok/astra-modeler.git
cd astra-modeler
python astra_modeler/agent.py --help
python astra_modeler/agent.py surface --project examples/v31/project.json --guide examples/v31/pleats.json -o study
~~~

`study/report.json` と画像を確認します。提案が作られ、必要な検査に合格している場合に次へ進みます。再実行の際は新しいフォルダ名と保存先を指定してください。

~~~sh
python astra_modeler/agent.py build --recipe study/recipe.json --project study/project.json --require-pass --save Lyra.blend -o build
python astra_modeler/agent.py finish Lyra.blend --name Lyra --style cel --motion --save Greeting.blend --shots turn --height 960 --samples 12 -o stage
~~~

## 検証と仕様

配布物の照合には Python 3.11 以降を使います。クローン直後の状態で `python docs/v31/check_kit.py` を実行すると、同梱データのハッシュ、配布 ZIP とソースの一致、測定結果を確認できます。

- [作例の案内](README-ja.md) ・ [キャラクター造形](astra_modeler/CHARACTER-ja.md) ・ [共通仕様](astra_modeler/MANUAL-ja.md)
- [比較と再現の手引き](docs/v31/verification-ja.md) ・ [集計](results/v31/summary.json) ・ [テスト記録](results/v31/verification.json)

サンプルは ImageGen で制作したオリジナルの設定画と、確認済みの補助図を使っています。別の絵に合わせる場合は切り出す位置、縮尺、部位の対応を指定します。アドオンから画像生成サービスへの自動送信はありません。

拡張のソースコードには [GPL-3.0-or-later](astra_modeler/LICENSE) が適用されます。
