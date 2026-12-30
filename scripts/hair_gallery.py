# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose photo plates from the unretouched Blender comparisons, plus an offline viewer."""

import argparse
import base64
import io
import json
from pathlib import Path

from hair_kit import ADDITIONAL, ART, DOC, EVIDENCE, FRAMES, SUBJECTS, VARIANTS, WIDE
from package import VERSION
from PIL import Image, ImageDraw, ImageFont
from style_kit import REVIEW
from style_report import LABELS, read

LABELS = {**LABELS, "Sora": "ソラ・ポニーテール", "Mio": "ミオ・水彩"}
ANGLES = {
    "front": "正面",
    "turn": "斜め 35°",
    "wide": "頭部全体",
    "far": "斜め全体",
    "back": "背面",
    "high": "俯瞰",
    "crown": "頭頂",
    "side": "真横",
}
CUTS = {
    "Cel": "額の開きと髪留め",
    "Wash": "柔らかな毛先",
    "Jewel": "光沢と額の影",
    "Ink": "片流しと耳まわり",
    "Sora": "結び目と頬の束",
    "Mio": "透ける前髪と襟足",
}


def sample(source, name, run, view):
    if run == "art":
        with Image.open(ART / (name + ".png")) as pic:
            off = pic.height if view == "turn" else 0
            return pic.crop((off, 0, off + pic.height, pic.height)).convert("RGB")
    with Image.open(source / run / name / (view + ".png")) as pic:
        return pic.convert("RGB")


def font(size, bold=False):
    path = "/usr/share/fonts/opentype/noto/NotoSansCJK-" + ("Bold" if bold else "Regular") + ".ttc"
    return ImageFont.truetype(path, size, index=0)


def sheet(source, target, slots, names=SUBJECTS, width=400):
    gap = 16
    margin = 36
    step = width + 67
    top = 154
    cols = len(slots)
    page = Image.new(
        "RGB", (2 * margin + cols * width + gap * (cols - 1), top + step * len(names) + 4), "#f5f5f0"
    )
    draw = ImageDraw.Draw(page)
    fg = "#182b34"
    accent = "#006859"

    def text(x, y, label, size, bold=False, fill=fg, anchor="lm"):
        draw.text((x, y), label, font=font(size, bold), fill=fill, anchor=anchor)

    draw.line([(margin, 77), (page.width - margin, 77)], fill=fg, width=2)
    text(margin, 44, "ASTRA    /    " + VERSION + "     ·     HAIR", 25, True)
    text(
        page.width - margin,
        44,
        "髪の造形比較　　"
        + (ANGLES[slots[0][1]] if len(set(v for _, v, _ in slots)) == 1 else "立体の確認"),
        22,
        True,
        accent,
        "rm",
    )
    for col, (_, _, title) in enumerate(slots):
        text(
            margin + col * (width + gap) + width // 2,
            113,
            title,
            23,
            True,
            accent if "0.13" in title else fg,
            "mm",
        )
    for row, name in enumerate(names):
        y = top + row * step
        for col, (run, view, _) in enumerate(slots):
            x = margin + col * (width + gap)
            pic = sample(source, name, run, view)
            page.paste(pic.resize((width, width), Image.Resampling.LANCZOS), (x, y))
        text(margin, y + width + 24, f"{row + 1:02}     {LABELS[name]}", 21, True)
        focus = CUTS[name]
        if slots[0][0] == "prototype":
            focus = {
                "Cel": "分け目から額への流れ",
                "Ink": "つむじと片流しの接続",
                "Mio": "頭頂の毛束の向き",
            }[name]
        elif slots[0][1] == "back":
            focus = {
                "Cel": "短いボブの丸み",
                "Wash": "毛先の散らし方",
                "Jewel": "外側の光沢",
                "Ink": "短い襟足",
                "Sora": "結び目から毛先まで",
                "Mio": "襟足と肩の重なり",
            }[name]
        text(page.width - margin, y + width + 24, focus, 19, False, accent, "rm")
    page.save(target, "JPEG", quality=93, subsampling=0, optimize=True)


def plates(source):
    for view in FRAMES:
        slots = [("art", view, "設定画"), ("baseline", view, "0.12.0"), ("v13", view, "0.13.0")]
        sheet(source, DOC / (view + ".jpg"), slots)
        if view == "front":
            sheet(source, DOC / "highlights.jpg", slots, names=("Cel", "Mio"), width=440)
    for view in ("wide", "back"):
        sheet(
            source,
            DOC / (view + ".jpg"),
            [("baseline", view, "0.12.0"), ("v13", view, "0.13.0")],
            width=440,
        )
    sheet(source, DOC / "angles.jpg", [("v13", v, ANGLES[v]) for v in ADDITIONAL], width=365)
    if (source / "prototype").is_dir():
        sheet(
            source,
            DOC / "refinement.jpg",
            [
                ("prototype", "crown", "試作　長い分け目"),
                ("v13", "crown", "0.13.0　短い分け目"),
                ("v13", "high", "0.13.0　斜め上"),
            ],
            names=("Cel", "Ink", "Mio"),
            width=390,
        )


def url(pic):
    f = io.BytesIO()
    pic.save(f, "JPEG", quality=93, subsampling=0, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(f.getvalue()).decode("ascii")


def html(source):
    study = read(EVIDENCE / "study.json")
    data = {}
    for name in SUBJECTS:
        item = {
            "name": LABELS[name],
            "focus": CUTS[name],
            "frames": {},
            "outline": study["subjects"][name]["outline"],
        }
        for view in ANGLES:
            runs = (
                ("art", *VARIANTS) if view in FRAMES else ("baseline", "v13") if view in WIDE else ("v13",)
            )
            item["frames"][view] = {run: url(sample(source, name, run, view)) for run in runs}
        data[name] = item
    template = Path(__file__).with_name("hair_gallery.html").read_text(encoding="utf-8")
    doc = template.replace("__VERSION__", VERSION).replace(
        "__SHOTS__", json.dumps(ANGLES, ensure_ascii=False)
    )
    doc = doc.replace(
        "__STUDY__", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    )
    REVIEW.write_text(doc, encoding="utf-8", newline="\n")
    print("Review", REVIEW.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--only", choices=("plates", "html"))
    args = p.parse_args()
    for task in (plates, html):
        if not args.only or task.__name__ == args.only:
            task(args.source)
