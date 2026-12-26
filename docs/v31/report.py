# SPDX-License-Identifier: GPL-3.0-or-later
"""Build one offline, portable document from measured objects, renders and the local demonstration."""

import argparse
import base64
import html
import json
import math
import re
from pathlib import Path

from study import CONDITIONS, DATA, ROOT, TITLE, D, E, flatten, read

HERE = Path(__file__).resolve().parent


def uri(src):
    mime = "video/mp4" if src.suffix == ".mp4" else "image/png"
    return f"data:{mime};base64," + base64.b64encode(src.read_bytes()).decode("ascii")


def img(src, label):
    return '<img src="' + uri(src) + '" alt="' + html.escape(label) + '">'


def compact(x):
    return json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")


def rows(values, header):
    lines = []
    for k, v in values:
        cells = header(k, v)
        text = "".join("<td>" + str(t) + "</td>" for t in cells)
        lines.append(f'<tr data-row="{k}">{text}</tr>')
    return "".join(lines)


def plots():
    profiles = read(E / "profiles.json")
    output = {}
    for part in ("head", "skirt"):
        origin = profiles["start"][part]
        item = dict(rows=origin["rows"], control=origin["control_rows"], values={})
        for name, setting in profiles.items():
            r = setting[part]
            assert all(r[k] == origin[k] for k in ("rows", "control_rows", "target"))
            values = []
            for a, b in zip(r["observed"], r["target"], strict=True):
                sq = [(x - y) ** 2 for x, y in zip(flatten(a), flatten(b), strict=True)]
                values.append(round(math.sqrt(sum(sq) / len(sq)), 5))
            item["values"][name] = values
        output[part] = item
    return output


def build(target, clip=None):
    stats = read(DATA)
    m = stats["conditions"]
    photos = {
        k: {
            view: uri(E / "conditions" / k / "fixed" / (view + ".png"))
            for view in ("front", "side", "portrait")
        }
        for k in CONDITIONS
    }
    photos["drawing"] = uri(ROOT / "blank/public/reference.png")
    for k in ("face", "skirt", "turnaround", "normal_sheet"):
        photos[k] = uri(ROOT / "examples/v31/drawings" / (k + ".png"))
    labels = dict(
        start="初稿",
        maps="補助図のみ",
        edges="原画の輪郭のみ",
        both="原画＋補助図",
        tailored="0.3.0 調整済み",
        final="0.3.1 最終形",
    )

    def initial(k, v):
        a = v["non_anchor_rows"]
        return (
            labels[k],
            f"{100 * v['body_iou']:.3f}%",
            *(f"{a[t]['rms_px']:.3f} px" for t in ("head", "skirt")),
        )

    def finished(k, v):
        return (
            labels[k],
            *(f"{v[t] * 100:.3f}%" for t in ("front_iou", "side_iou", "body_iou", "portrait_f1_8px")),
        )

    def known(k, v):
        label = {"low": "小さな鼻", "high": "高い鼻", "mixed": "口元も変更"}
        return (label[k], *(f"{v[t]['reduction'] * 100:.2f}%" for t in ("35", "65", "85")))

    poster = D / (TITLE + "-Lyra.png")
    if clip:
        movie = (
            '<video id="film" aria-label="星の配達人が手を振る 4 秒の作例" controls loop muted playsinline preload="metadata" poster="'
            + uri(poster)
            + '" src="'
            + uri(clip)
            + '"></video>'
        )
    else:
        movie = img(poster, "Lyra の挨拶")
    data = dict(conditions=m, plot=plots())
    components = dict(
        CSS=(HERE / "report.css").read_text(encoding="utf8"),
        JS=(HERE / "report.js").read_text(encoding="utf8"),
        PICTURES=compact(photos),
        JSON=compact(data),
        FILM=movie,
        ROWS=rows([(k, m[k]) for k in CONDITIONS[:4]], initial),
        FINALROWS=rows([(k, m[k]) for k in CONDITIONS[4:]], finished),
        KNOWN=rows(stats["synthetic"]["views"].items(), known),
        BLOCKED=img(E / "studies/blocked/skirt-scan.png", "全身法線での測定範囲"),
        CREASES=img(E / "studies/final/skirt-creases.png", "スカートのひだを測る位置"),
        NORMALS=img(E / "studies/maps/normals.png", "入力法線、基準形状、補正案、補正量の比較"),
        PORTRAIT=img(E / "stage/portrait.png", "最終形の顔をセル調でレンダー"),
        BLINK=img(E / "stage/Blink.png", "目を閉じた笑顔"),
        LOOK=img(E / "stage/Look.png", "心配そうな表情"),
        POSTHASH=stats["post"]["sha256"],
        REQUEST=html.escape(read(E / "studies/blocked/request-excerpt.json")["suggested_prompt"]),
    )
    src = (HERE / "report.html").read_text(encoding="utf8")
    assert set(re.findall(r"@@([A-Z]+)@@", src)) == set(components)
    doc = re.sub(r"@@([A-Z]+)@@", lambda r: components[r[1]], src)
    assert "/workspace/" not in doc
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf8")
    print("HTML", target.name, target.stat().st_size, "video", bool(clip), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--draft", type=Path)
    p.add_argument("--movie", type=Path)
    a = p.parse_args()
    if a.draft:
        build(a.draft, a.movie)
    else:
        build(D / (TITLE + "-Report-ja.html"), a.movie or D / (TITLE + "-Lyra.mp4"))
