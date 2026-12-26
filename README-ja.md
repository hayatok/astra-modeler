# Astra Modeler 0.3.1

このページは旧版の記録です。[0.6.0 の導入と検証](README.md) はこちらです。

このキットには、Blender 拡張、Codex スキル、作例、元の設定画と生成した補助図、比較データ、テストとソースコードが入っています。ZIP 全体を展開してからお使いください。

## 最初に見ていただきたいもの

- [4 秒の動画](dist/Astra-0.3.1-Lyra.mp4) で仕上がりを確認できます。音声はありません。
- [比較レポート](dist/Astra-0.3.1-Report-ja.html) の左右の欄で原画、初稿、補助図のみ、原画の輪郭のみ、両方、調整済みと最終形を切り替えられます。結果はローカルで動作する HTML に埋め込まれています。
- [Lyra-Film.blend](results/v31/models/Lyra-Film.blend) は Blender で開けます。ステージで Space を押すと挨拶の動き、F12 で最終的な質感を確認できます。通常のメッシュのままのシーンも入っています。アドオンを入れずに再生・レンダーできます。

## 制作で使う

1. Blender 4.3 以降で、編集 → プリファレンス → アドオン → ディスクからインストールを選び、[拡張 ZIP](dist/astra_modeler-0.3.1.zip) をそのまま指定します。
2. Codex から利用する場合は [スキル ZIP](dist/astra-modeler-codex-0.3.1.zip) の astra-modeler フォルダをリポジトリの .agents/skills/ に展開し、新しいセッションで $astra-modeler を指定します。通常の Python 3 と Blender の実行ファイルが必要です。Blender の実行パスは BLENDER 環境変数でも指定できます。
3. [初稿の作り方](astra_modeler/QUICKSTART.md) と [新しい造形機能の使い方](astra_modeler/SURFACE-ja.md) を参照してください。確認の済んだサンプル入力が付いているので、最初の作例に画像生成サービスは不要です。

3D ビューで N → Astra に切り替えます。新しい **Astra Surface** が画面下に隠れていたら、上にある **Astra Character** の見出しを折りたたむか、サイドバーを下へスクロールしてください。配布した作例は Blender 上部のシーン選択欄で **Scene** と **Astra • Lyra • Cel** を行き来できます。前者が造形用、後者が再生用です。

エージェントへの依頼例です。

> $astra-modeler で同梱の Lyra の初稿を作り、原画の輪郭と補助図を使って顔とスカートの案を作成してください。全身で重なりがあれば部品図を確認してください。横顔とスカートの輪郭を見て、採用案にセル調の質感と挨拶の動きを付けてください。元のファイルは保持してください。

## 結果の検証

[比較と再現の手引き](docs/v31/verification-ja.md) に元の投稿のタイムコードと検査の範囲を記載しました。メッシュを測り直す場合は results/v31/evidence/conditions にあるモデルを使えます。エージェントとの追加図の受け渡しは [tests/v31/incoming.py](tests/v31/incoming.py) で再生できます。

[ライセンス](astra_modeler/LICENSE) は拡張のソースコードに適用されます。参考にした X 投稿の動画はキットに含めていません。テスト用の旧版 ZIP は tests/fixtures 専用です。現在の配布物は dist にあります。
