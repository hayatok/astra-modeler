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
        "1. index.html を開き、原画を隠して各案の視線と表情が自然か、全体の印象が良いかを記録する。",
        "2. 原画の顔アップで目・頬・口、全身図で頭身・色・装飾を照合。生成した補助資料と矛盾した箇所は原画を優先する。",
        "3. 同じ画角を切り替え、直す箇所と残す箇所を review-template.json のコピーに書く。証拠のない問題は作らない。",
        "4. 一度に一部位を直す。正面の基準画像を保管し、両斜めと全身で副作用を調べる。見た目が同等なら元に戻す。",
        "",
        "## 形状から確認したい点",
        "",
        "角度はカメラが右で正。虹彩は髪がない時の投影を分母とし、実際に見えている割合を記す。数値は好みを表さない。",
        "",
    ]
    template = dict(study=study["id"], observations=[])
    for item in study["candidates"]:
        key = item["id"]
        report = read(folder / key / "inspection.json")
        lines += ["### " + key, ""]
        bad = [k for k, status in report["checks"].items() if status != "pass"]
        lines += [
            "- 形状検査の要確認項目 " + ", ".join(bad)
            if bad
            else f"- 形状検査は{len(report['checks'])}項目すべて合格。"
        ]
        contact = report.get("failures", {}).get("assembly", {})
        for island in contact.get("details", [])[1:6]:
            names = [name.split(".", 1)[-1] for name in island["objects"][:5]]
            lines.append("- 主な形状から離れているグループを確認する。対象は " + "、".join(names) + "。")
        for v in report["visibility"]:
            if v["status"] == "review":
                elevation = f"・上{v['pitch']}°" if "pitch" in v else ""
                block = max(v["blocked"], key=v["blocked"].get, default="未特定")
                lines.append(
                    f"- {v['yaw']:+}°{elevation} の {v['side']} 側の虹彩は {v['ratio']:.0%} 見える。主な遮蔽物は {block}。意図した重なりか、毛先だけ動かせるかを確認する。"
                )
        for view, r in report["contours"].items():
            if r["status"] == "review":
                peak = max(r["peaks"], key=lambda p: p["turn_deg"])
                x, y = [round(q * study["size"]) for q in peak["uv"]]
                lines.append(
                    f"- {view} の輪郭が ({x}, {y}) px 付近で {peak['turn_deg']:.1f}° 曲がる。鼻先など意図した特徴か、髪を外した形も確認する。"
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
        lines.append("このセットには正面・左右斜め・全景の一部がない。採用前に足りない角度を追加する。")
    lines += [
        "",
        "## 最終確認",
        "",
        "選んだ案で保存した .blend を verify で再読込し、同じ画角・光・表情で正面と左右を照合する。",
        "顔・目・髪は --audit face turn で上方35°と45°の頬、口角、毛束、後頭部を確認する。遮蔽が意図的なら残す。",
        "衣装と接続部は --audit details、静止リグの閉眼途中は --audit blink、動作は --frames で確認する。",
        "検査画像は index.html、記入用の一覧は inspect.md。画像名と位置を具体的に示し、確かめられない箇所は保留にする。",
    ]
    (folder / "next.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    dump(folder / "review-template.json", template)
