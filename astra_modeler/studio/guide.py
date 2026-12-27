# SPDX-License-Identifier: GPL-3.0-or-later
"""Evidence for the next turn. Never place user-supplied prose in agent instructions."""

from ..observe import dump
from ..spec import read
from .options import TOPICS


def write_guide(folder, study):
    part = study["part"]
    lines = [
        "# 比較の進め方",
        "",
        TOPICS[part],
        "",
        "1. 制作者は index.html で各案を同じ角度から見比べます。最初は原画を伏せて、視線、表情、全体の印象を記録します。",
        "2. 次に制作者は原画の顔の拡大図で目、頬、口の位置を、全身図で頭身、色、装飾の位置を確認します。補助図と矛盾する場合は、原画を判断の基準にします。",
        "3. 制作者は review-template.json のコピーに、画像で確認できる違い、直したい箇所、残したい形を記録します。原因の推測は観察結果と分けます。",
        "4. 制作者は一度に1部位を調整し、正面と左右の斜め、全身で影響を確認します。差を判断できない場合は元の形を残せます。",
        "",
        "## 形状から確認したい点",
        "",
        "カメラが右へ移動する方向が正の角度です。虹彩の可視率は、髪がないときに見える虹彩のうち、髪を加えても見える割合を示します。",
        "",
    ]
    template = dict(study=study["id"], observations=[])
    for item in study["candidates"]:
        key = item["id"]
        report = read(folder / key / "inspection.json")
        lines += ["### " + key, ""]
        bad = [k for k, status in report["checks"].items() if status != "pass"]
        lines += [
            "- 形状検査で次の項目が不合格または保留になりました。 " + "、".join(bad)
            if bad
            else f"- この案は {len(report['checks'])} 件の形状検査をすべて通過しました。"
        ]
        contact = report.get("failures", {}).get("assembly", {})
        for island in contact.get("details", [])[1:6]:
            names = [name.split(".", 1)[-1] for name in island["objects"][:5]]
            lines.append("- Astra は主な形状から離れた部品を検出しました。該当する部品は " + "、".join(names) + " です。")
        for v in report["visibility"]:
            if v["status"] == "review":
                elevation = f"、仰角 {v['pitch']}°" if "pitch" in v else ""
                block = max(v["blocked"], key=v["blocked"].get, default="未特定")
                lines.append(
                    f"- 水平角 {v['yaw']:+}°{elevation} では、{'右目' if v['side'] == 'R' else '左目'}の虹彩の可視率が {v['ratio']:.0%} です。主に虹彩を隠している部品は {block} です。制作者はこの重なりが意図に合うかを確認できます。"
                )
        for view, r in report["contours"].items():
            if r["status"] == "review":
                peak = max(r["peaks"], key=lambda p: p["turn_deg"])
                x, y = [round(q * study["size"]) for q in peak["uv"]]
                lines.append(
                    f"- 視点 {view} では、輪郭が ({x}, {y}) px 付近で {peak['turn_deg']:.1f}° 曲がっています。髪を外した画像で、制作者は鼻先などの意図した形と不自然なへこみを見分けられます。"
                )
        lines.append("")
        template["observations"].append(
            dict(
                candidate=key,
                view="",
                part=part,
                region_px=[],
                symptom="",
                severity="",
                evidence="",
                possible_cause="",
                proposed_fix="",
                preserve="",
                decision="",
            )
        )
    if not set(("front", "left", "right", "full")) <= set(study["views"]):
        lines.append("今回の比較には正面、左右の斜め、全身のうち一部の視点がありません。制作者は不足した視点を追加してから、採用する案を判断できます。")
    lines += [
        "",
        "## 最終確認",
        "",
        "制作者は選んだ案を別名の .blend に保存します。verify は保存したファイルを開き直し、同じ画角、照明、表情で画像を描きます。",
        "顔や髪を確認する場合、制作者は --audit face turn で、上方35度と45度から見た頬、口角、毛束、後頭部を比較できます。",
        "衣装と接続部には --audit details、静止リグの瞬きには --audit blink、動作には --frames を使えます。",
        "Astra は画像を index.html にまとめ、記入用の一覧を inspect.md に保存します。制作者は画像名と位置を記録し、確認できない箇所を保留にできます。",
    ]
    (folder / "next.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    dump(folder / "review-template.json", template)
