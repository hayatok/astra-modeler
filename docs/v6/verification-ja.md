# Astra Modeler 0.6.0 の検証

> **0.6.0 の記録です。** このページのコマンドでは、当時のファイル配置を使います。 [旧版のファイル配置](https://github.com/hayatok/astra-modeler/tree/6000978eaf90d7abd6718941f6de4d956de01513) を参照できます。0.8.1 から、開発用の入力資料はリポジトリの [examples/inputs](../../examples/inputs) に保管しています。現在の配布 ZIP に作例は含まれません。[現行版の手順](../../astra_modeler/QUICKSTART.md) と [検証結果の要約](../v81/results-ja.md) は別ページにまとめています。

対象は、同梱のオリジナルキャラクター「星の配達人ライラ」1人。Blender 4.3.2 で実施した。キャラクターの生成、部位の変更、見た目の判断、保存後の再現性を別々に検査した。初稿から独立に制作した2人の比較や、複数の作家による人気投票は行っていない。

[比較レポート](../../dist/Astra-0.6.0-Review-ja.html) をダウンロードしてブラウザで開くと、前髪の調整、保存後の検査、22組の投票、集計を確認できる。画像は表示用に WebP に変換した。数値の測定と API への送信には圧縮前の PNG またはメッシュを使った。レポートを開いても通信しない。

## 1　原画の照合と水平の見え方

[全身と顔アップの設定画](../../examples/inputs/character/reference.png) にある両虹彩の中心を基準点とし、顔アップを全身図に合わせた。鼻、唇、顎、左右の口角の誤差は最大で基準点間距離の4.84%。事前に指定した許容値6.5%未満だった。[対応点](../../examples/studio/pairs.json) は目視で指定。すべての部位の一致を保証する検査ではない。

原画に合わせた [v0.3.1 由来のレシピ](../../examples/studio/lyra.json) を共通の初期形状として、目、顔、髪、体形、衣装、装飾、仕上げの7部位で検査した。比較は同じ環境で描き直した。旧版と新版の生成エンジン全体の性能差を推定する試験ではない。

| 髪に隠れず見える奥の虹彩 | 初期形状 | 前髪を3束調整 | 複数部位を調整した配布版 |
|---|---:|---:|---:|
| 左45° | 75.2% | 79.7% | 78.5% |
| 右45° | 0.0% | 74.0% | 72.9% |
| 右60° | 9.2% | 30.0% | 31.4% |

髪を外しても顔自体の陰になる領域は分母から除いた。768px 四方の正投影で、髪を外したときに見える虹彩への光線のうち、髪を戻しても届く割合を測った。画面に占める目の大きさや魅力の点数とは区別する。前髪だけを直した右45°の例では0/615から455/615に増えた。逆向きの提案は目の検査に不合格で、API の比較から除外した。配布版では目自体の形も変わっているため、分母は624。

[基準](../../results/v6/hair-base.json) ・ [前髪](../../results/v6/hair-plus.json) ・ [逆向き](../../results/v6/hair-minus.json) ・ [配布版](../../results/v6/art-base.json) ・ [原画の対応点の検査](../../results/v6/reference.json)

## 2　上から検査して見つかった問題

[hajimetwi3 氏の投稿と動画](https://x.com/hajimetwi3/status/2135384584892416125) を参考に、保存した .blend を開き直して、斜め上からも点検した。水平の右45°で奥の虹彩が約73%見えた配布モデルも、上方35°では左右とも0%だった。実際の影響は髪なしの画像と照合した。右上35°で自然に見える454画素はすべて中央の Hair.Crest に遮られていた。

この結果から3束の毛先だけを動かす追加実験を行った。目の位置や頭の向き、カメラ補正は変えていない。既存の頭部と髪の交点を再利用し、毛先の変位を与えた34通りを512pxで簡易計測した。最初の24通りのうち14通りで、毛先付近のサンプルに肌への埋まりを示す符号付き距離があった。次の10通りは高さ、奥行き、細さを組み合わせた。この近似は形状の最終確認には使わず、2案を選んで全身モデルを組み直した。

| 奥の虹彩 | 長め・配布版 | 毛先を上げた lift | さらに短い short |
|---|---:|---:|---:|
| 左45°、水平 | 78.5% | 100% | 100% |
| 右45°、水平 | 72.9% | 100% | 100% |
| 左45°、上35° | 0% | 75.8% | 92.1% |
| 右45°、上35° | 0% | 84.4% | 100% |
| 左45°、上45° | 0% | 7.4% | 69.2% |
| 右45°、上45° | 0% | 8.5% | 68.7% |

正面の虹彩はどの案でも両目とも99.9%以上見えていた。全3案が14項目の検査に合格した。目の間まで垂れた原画の特徴を残すため、配布モデルには長めの案を選んだ。ここで調整に使った上方の角度は検証用に取り置いた未知のデータではない。これら2案は下の22組の API 評価には含めていない。カメラ連動の変形は全案で無効。

追加の両案もそれぞれリグ付きの .blend に保存し、別プロセスで開き直した。8視点すべてで元の比較画像との照合に合格し、まばたき・笑顔・左右の視線を確認した。最大の RGB 平均絶対差は lift が0.001676、short が0.001706（範囲0〜255）。GitHub には同じモデルを組み立てる JSON と [lift の確認結果](../../results/v6/lift-reopened.json)、[short の確認結果](../../results/v6/short-reopened.json) を収録した。

[比較画像](../../dist/Astra-0.6.0-Angles.jpg) ・ [探索結果](../../results/v6/probes.json) ・ [比較条件](../../results/v6/elevated.json) ・ [長め](../../results/v6/high-base.json) ・ [lift](../../results/v6/high-lift.json) ・ [short](../../results/v6/high-short.json)

## 3　Decisions API の見た目の判定

OpenAI Decisions API の gpt-6-luna を使用した。候補名や変更意図を伏せ、原画なしでキャラクターとしての魅力と仕上げ、別の呼び出しで原画ありの同一性を尋ねた。各組で A/B を反転。2回の答えが不一致なら順序依存、信頼度または選択した確率が0.55未満なら保留にした。スコアの算出と自動採用の条件は [評価手順](../../astra_modeler/DECISIONS-ja.md) にある。

通常の全身モデルは7部位各2案から不合格の1案を除いた13組。加えて、目元、表情、仕上げの変化を強めたドラフト頭部を3組ずつ用意した。計22組。髪は448px・8サンプル、その他の通常案は352px・4サンプル、変化を強めた例は352px・5サンプル。提示は部位に応じて4〜6視点。

| 観点と画像の並べ方 | 変更案 | 元の案 | 同点 | 保留 | 順序依存 |
|---|---:|---:|---:|---:|---:|
| 魅力、案ごとにまとめる | 2 | 0 | 12 | 5 | 3 |
| 魅力、同じ視点を隣接させる | 3 | 0 | 11 | 5 | 3 |
| 原画との同一性、案ごとにまとめる | 6 | 0 | 11 | 5 | 0 |
| 原画との同一性、同じ視点を隣接させる | 6 | 0 | 11 | 3 | 2 |

標準配置で魅力が優勢だった2組は、どちらも変化を強めた表情の例。通常の13組で魅力が優勢な変更案はなかった。同じ画像を並べ替えた再試行でも、7観点 × 22組のうち同点を含む安定判定の数は両方112/154。両配置で同じ安定判定を得たのは104/154。2つの配置を合わせて44組とは数えない。すべての条件を満たして自動採用できた案はどちらの配置でも0組。5組の局所比較でも安定した勝者は得られなかった。

反復では顔の候補 bright が一次判定を通った。最初の形と上方・下方の追加視点を含めて再評価すると仕上げが保留になり、その工程を巻き戻した。次の目元の案も採用しなかった。2工程で20回、入力75,424トークン。初期の試験コードでは工程の評価回数と HTTP の呼び出し数が混同されていたため、保存した個別応答から件数を再集計し、実装も修正した。

### 配布用に部位を組み合わせた別の作例

[調整済みレシピ](../../examples/inputs/studio/lyra.json) をエージェントが選び、初期形状と正面、左右斜め、全景、横顔、右上の6視点で比べた。数値は0〜4の5段階に対する期待値を2順序で平均したもの。

| 項目 | 初期形状 | 配布版 | 直接比較 |
|---|---:|---:|---|
| 魅力 | 2.960 | 2.985 | 保留 |
| 仕上げ | 2.590 | 2.930 | 保留 |
| 原画らしさ | 2.465 | 2.860 | 保留 |

段階スコアでは仕上げと原画らしさが上昇した。魅力の差は小さい。1人の作例に対する同一モデルの判断で、統計的有意性やユーザーの好みとの一致は示していない。レポートの投票は空の状態から始まる。テストの模擬投票は個人の履歴や結果に含めていない。

### 実行記録

比較の標準配置88回、再配置88回、局所10回、反復20回、組み合わせた作例4回、接続確認1回。合計211回、入力760,329トークン。キャッシュ書き込み428,696トークンは入力の内数。実際の請求額、支払い元、サブスクリプションのクレジット消化額はこの結果から確定できない。公開している記録に鍵や認証ヘッダーは含まれない。

[集計](../../results/v6/counts.json) ・ [回答と使用量](../../results/v6/answers.json) ・ [比較結果と反復履歴](../../results/v6/evaluations.json) ・ [質問の定義](../../astra_modeler/studio/rubric.py)

## 4　保存後の確認

静止リグ付き [Lyra-Studio.blend](../../results/v6/Lyra-Studio.blend) を開き直した。323メッシュ、14項目の検査、比較案との10視点の照合を通過。チャンネルごとの平均絶対差は最大0.281491/255、いずれかのチャンネルが12を超えて違う画素は最大1.23%。Blink、Bright、Worried、Serious、Look.L、Look.R を個別に撮影した。

追加検査は上・下と髪なし計18枚、後頭部を含む16方向、10部位の拡大、閉眼率25〜100%の4枚。閉眼の各段階で30個のシェイプキーすべてが指定値に追従した。別途、モーション版で1、12、43、60、96フレームを確認。全フレームでの物体間の干渉や GLB / VRM での再生は未検証。

[照合](../../results/v6/verification.json) ・ [追加検査](../../results/v6/audit.json) ・ [角度ごとの虹彩と遮蔽物](../../results/v6/angles.json) ・ [動作](../../results/v6/motion.json)

## 5　オフラインで再現する

Python 3.11 以降と Blender 4.3.2 を使い、リポジトリのルートから実行する。以下のコマンドはすべてオフライン。Blender の実行ファイルは環境に合わせて変更する。出力先は未使用の名前にする。

~~~bash
python scripts/check_release.py
python docs/v31/check_kit.py
python tests/studio/install.py dist/astra_modeler-0.6.0.zip
python tests/studio/kit.py dist/*0.6.0.zip
python tests/v31/cli.py dist/*0.6.0.zip
python tests/studio/external.py
for test in integration v2/suite v3/suite v31/suite studio/blender
do
  blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P "tests/$test.py" || exit 1
done
~~~

Blender 内で217件と外部 Python で13件、合計230件が合格した。インストール、両 ZIP の新旧の CLI 手順、レポートの操作確認は別枠。[検査記録](../../results/v6/validation.json) を参照。レポートの操作試験は Node.js と jsdom 26 がある環境で `node tests/studio/report.test.cjs` を実行する。配布物の利用に Node.js は不要。

~~~bash
AGENT=astra_modeler/agent.py
REF=astra_modeler/demo/character/reference.png
python "$AGENT" reference check --project astra_modeler/demo/character/project.json --pairs examples/studio/pairs.json -o matching
python "$AGENT" studio --recipe examples/studio/lyra.json --part hair --views front left right full bare_r high_r low_l profile --size 448 --samples 8 -o hair
python "$AGENT" judge hair --reference "$REF" -o plan
python "$AGENT" studio --recipe astra_modeler/demo/studio/lyra.json --part face --direction base --views front right left full bare_r high_r low_l profile turn back --size 448 --samples 8 -o art
python "$AGENT" verify results/v6/Lyra-Studio.blend --study art --id base --expressions Blink Bright Worried Serious Look.L Look.R --require-pass -o verified
python "$AGENT" verify results/v6/Lyra-Studio.blend --views front full --audit face turn details blink --size 320 --samples 4 --require-pass -o audit
blender -b --factory-startup --disable-autoexec results/v6/Lyra-Studio.blend --python-exit-code 1 -P tests/studio/fringe_probe.py -- probes.json
~~~

[README の8視点の比較](../../README.md) を実行すると前髪3案を再生成できる。比較表の出力には ImageMagick と日本語フォントを使う。例は `python tests/studio/board.py elevated angles.jpg`。

通常の他の6部位では --part に eyes、face、body、costume、detail、finish を指定し、--views を省略する。強調案は `python tests/studio/controls.py controls-fixed` で作る。[並べ方の試験](../../tests/studio/order_trial.py) と [配布版の比較](../../tests/studio/combined.py) も既定では送信しない。API の実行には費用と画像送信の明示的な許可が必要で、再実行しても同じ判断になるとは限らない。検証スクリプトは保存済みの応答から件数・判定・スコアを再計算する。[レポート生成スクリプト](../../tests/studio/report.py) は開発時のレンダーと全応答のフォルダを必要とする。公開版には完成したレポートと集計用のデータを収録し、開発途中のフォルダは含めていない。
