# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched crops on the public plates. Source files remain available as lossless PNGs."""

import argparse
import io
import zipfile
import zlib
from pathlib import Path

from face_history import PACK, frame
from face_judge import ART, LEFT, METHODS, SUBJECTS, VIEWS, read
from face_kit import DOC, EVIDENCE, LABELS, TITLES
from PIL import Image, ImageChops, ImageDraw, ImageFont

PAPER = "#f7f6ef"
NAVY = "#172e3c"
GREEN = "#006b5b"
GRAY = "#4c6368"
FONT_DIR = Path("/usr/share/fonts/opentype/noto")
MARGIN = 34
GAP = 12
HEAD = 155
W = 480
ANGLES = dict(front="正面", turn="斜め 35°", profile="斜め 62°", blink="閉眼   −18°", joy="笑顔   −26°")


def text(board, x, y, line, size=22, fill=NAVY, anchor="lm", style="Bold"):
    face = ImageFont.truetype(str(FONT_DIR / ("NotoSansCJK-" + style + ".ttc")), size, index=0)
    ImageDraw.Draw(board).text((x, y), line, fill=fill, font=face, anchor=anchor)


def column(i):
    return MARGIN + i * (W + GAP)


def plate(rows, h, subtitle, note, titles):
    board = Image.new("RGB", (column(4) - GAP + MARGIN, HEAD + rows * (h + 64) + 8), PAPER)
    text(board, MARGIN, 43, "ASTRA     /     0.14.0      ＋      " + subtitle, 31)
    text(board, board.width - MARGIN, 43, note, 23, GREEN, "rm")
    ImageDraw.Draw(board).line([MARGIN, 83, board.width - MARGIN, 83], fill=NAVY, width=2)
    for i, title in enumerate(titles):
        text(board, column(i) + W // 2, 119, title, 24, GREEN if i == 0 else NAVY, "mm")
    return board


def put(board, im, h, j, r):
    y = HEAD + (h + 64) * r
    board.paste(im.convert("RGB").resize((W, h), Image.Resampling.LANCZOS), (column(j), y))


def caption(board, row, h, title, detail):
    y = HEAD + (h + 64) * row + h + 24
    text(board, MARGIN, y, f"{row + 1:02}   {title}", 22)
    text(board, board.width - MARGIN, y, detail, 21, GREEN, "rm", "Regular")


def save(board, stem):
    board.save(DOC / (stem + ".jpg"), quality=96, subsampling=0, optimize=True)


def sheet(names, view, scores):
    side = view in ("turn", "profile")
    source = (
        "斜めは設定画とカメラ角度が異なります"
        if side
        else (
            "表情の原画はないため、参考に通常の顔を表示"
            if view in ("blink", "joy")
            else "6枚・4人    同じ設定と照明で比較"
        )
    )
    h = round(W * 533 / 628)
    board = plate(
        len(names),
        h,
        "再試験     " + ANGLES[view],
        source,
        [
            "設定画" + ("（斜め）" if side else "（正面）"),
            "現行方式（開口補正）",
            "陰影を改善",
            "立体構造を強化",
        ],
    )
    for r, name in enumerate(names):
        ref = 887 + 42 if side else LEFT["front"]
        with Image.open(ART / (name + ".png")) as picture:
            put(board, picture.crop((ref, 225, ref + 628, 758)), h, 0, r)
        left = LEFT[view]
        for i, k in enumerate(METHODS):
            with zipfile.ZipFile(EVIDENCE / f"frames-{k}.zip") as z:
                with Image.open(io.BytesIO(z.read(name + "/" + view + ".png"))) as image:
                    put(board, image.crop((left, 225, left + 628, 758)), h, i + 1, r)
        points = scores["subjects"][name]["total"]
        values = "    ／    ".join(f"{LABELS[k]} {points[k]:.1f}" for k in METHODS)
        caption(board, r, h, TITLES[name], "この設定画の3観点合計     " + values)
    save(board, view)


def geometry(folder):
    rows = [
        ("Mio", "ミオ・通常", "上まぶたと下まぶたの縁、口の合わせ目"),
        ("Smile", "ミオ・笑顔 85%", "笑顔の途中で口の内側を確認"),
        ("Sora", "ソラ・通常", "歯と舌の位置、口を開いたときの奥行き"),
        ("Jewel", "ナオ・ゲーム調", "眼窩とまつ毛、頬の曲面"),
    ]
    h = round(W * 480 / 649)
    board = plate(
        len(rows),
        h,
        "顔の構造",
        "単色の拡散反射で確認      ／      採点外",
        ["現行・陰影   全パーツ", "立体   全パーツ", "現行・陰影   頭部の土台", "立体   頭部の土台"],
    )
    for r, (tag, label, detail) in enumerate(rows):
        for i, (method, part) in enumerate(
            [("control", "clay"), ("form", "clay"), ("control", "base"), ("form", "base")]
        ):
            with Image.open(folder / f"{method}-{tag}-{part}.png") as image:
                assert image.size == (649, 480)
                put(board, image, h, i, r)
        caption(board, r, h, label, detail)
    save(board, "sections")


def repairs():
    """Matched unretouched areas from the two independent rounds."""
    rows = [
        ("control", "Mio", "joy", 310, 448, "現行方式  ／  ミオの笑顔", "顔の土台が舌の手前に出る白い斑点"),
        ("shade", "Mio", "blink", 268, 262, "陰影案  ／  ミオの閉眼", "まぶたと肌の境にある明るい帯"),
        ("form", "Ink", "profile", 22, 464, "立体案  ／  レイの横顔", "白い背景に消える鼻先と顎の輪郭"),
        ("form", "Sora", "joy", 285, 273, "立体案  ／  ソラの笑顔", "持ち上げた下まぶたの下の白い隙間"),
    ]
    h = 296
    board = Image.new("RGB", (2 * W + 2 * MARGIN + GAP, HEAD + len(rows) * (h + 62) + 13), PAPER)
    text(board, MARGIN, 42, "ASTRA   /   0.14.0      ＋      修正箇所", 29)
    text(board, board.width - MARGIN, 42, "同じ範囲を等倍で比較", 21, GREEN, "rm")
    ImageDraw.Draw(board).line([MARGIN, 83, board.width - MARGIN, 83], fill=NAVY, width=2)
    for j, label in enumerate(("初回", "再試験")):
        text(board, column(j) + W // 2, 119, label, 24, NAVY if j == 0 else GREEN, "mm")
    with zipfile.ZipFile(PACK) as delta:
        for r, (method, n, v, x, y, title, description) in enumerate(rows):
            rel = f"{n}/{v}.png"
            with zipfile.ZipFile(EVIDENCE / f"frames-{method}.zip") as bundle:
                after = frame(bundle.read(rel))
            raw = zlib.decompress(delta.read(method + "/" + rel + ".diff"))
            before = ImageChops.add_modulo(after, Image.frombytes("RGBA", after.size, raw))
            top = HEAD + r * (h + 62)
            for j, im in enumerate((before, after)):
                board.paste(im.crop((x, y, x + W, y + h)).convert("RGB"), (column(j), top))
            text(board, MARGIN, top + h + 24, title, 21)
            text(board, board.width - MARGIN, top + h + 24, description, 20, GREEN, "rm", "Regular")
    save(board, "repairs")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("clay", type=Path)
    args = parser.parse_args()
    scores = read(EVIDENCE / "study.json")["scores"]
    for view in VIEWS:
        sheet(SUBJECTS, view, scores)
    geometry(args.clay)
    repairs()


if __name__ == "__main__":
    main()
