# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose photo plates from the unretouched Blender comparisons, plus an offline viewer."""

import argparse
import base64
import io
import json
from pathlib import Path

from hair_kit import ADDITIONAL, ART, DOC, EVIDENCE, FRAMES, SUBJECTS, VARIANTS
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
            accent if VERSION in title else fg,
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
        if slots[0][1] == "back":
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
        slots = [("art", view, "設定画"), ("baseline", view, "0.13.0"), ("v131", view, "0.13.1")]
        sheet(source, DOC / (view + ".jpg"), slots)
        if view == "front":
            sheet(source, DOC / "highlights.jpg", slots, names=("Mio", "Wash"), width=491)
    for view in ("wide", "back"):
        sheet(
            source,
            DOC / (view + ".jpg"),
            [("baseline", view, "0.13.0"), ("v131", view, "0.13.1")],
            width=440,
        )
    sheet(source, DOC / "angles.jpg", [("v131", v, ANGLES[v]) for v in ADDITIONAL], width=365)
    mio_detail(source, DOC / "refinement.jpg")


def mio_detail(source, target):
    """The same forehead crop and two uncropped head views in all three columns."""
    width, gutter, margin = 548, 16, 34
    columns = (("art", "設定画"), ("baseline", "0.13.0"), ("v131", VERSION))
    rows = (
        ("front", (170, 0, 718, 386), "01    生え際から眉まで", "中央の透け方と毛束の幅"),
        ("front", None, "02    正面", "前髪とこめかみのつながり"),
        ("turn", None, "03    斜め 35°", "耳にかけた髪と頬に残る毛束"),
    )
    paper, ink, accent = "#f5f5f0", "#182b34", "#006859"
    w = margin * 2 + width * 3 + 2 * gutter
    h = 150 + 3 * 62 + 2 * width + rows[0][1][3] + 8
    page = Image.new("RGB", (w, h), paper)
    draw = ImageDraw.Draw(page)

    def label(x, y, text, size, anchor="lm", color=ink, bold=True):
        draw.text((x, y), text, font=font(size, bold), anchor=anchor, fill=color)

    label(margin, 45, "ASTRA    /    " + VERSION + "     ·     HAIR", 25)
    label(w - margin, 45, "水彩のミオ　　前髪と顔まわり", 26, "rm", accent)
    draw.line((margin, 79, w - margin, 79), fill=ink, width=2)
    for i, (run, title) in enumerate(columns):
        x = margin + i * (width + gutter)
        label(x + width // 2, 113, title, 25, "mm", accent if run == "v131" else ink)
        y = 150
        for view, crop, text, focus in rows:
            frame = sample(source, "Mio", run, view)
            assert frame.size == (887, 887)
            pic = frame.crop(crop) if crop else frame.resize((width, width), Image.Resampling.LANCZOS)
            page.paste(pic, (x, y))
            y += pic.height
            if i == 0:
                label(margin, y + 24, text, 22)
                label(w - margin, y + 24, focus, 21, "rm", accent, False)
            y += 62
    page.save(target, "JPEG", quality=95, subsampling=0, optimize=True)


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
            runs = ("art", *VARIANTS) if view in FRAMES else ("baseline", "v131")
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
