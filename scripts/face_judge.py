# SPDX-License-Identifier: GPL-3.0-or-later
"""Masked face comparison sheets and an exactly reproducible rank aggregation."""

import argparse
import hashlib
import json
import random
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "examples/styles"
METHODS = ("control", "shade", "form")
PEOPLE = {"Mio": ["Mio"], "Sora": ["Sora"], "Rei": ["Ink"], "Nao": ["Cel", "Wash", "Jewel"]}
SUBJECTS = tuple(n for group in PEOPLE.values() for n in group)
WEIGHTS = {"reference": 45, "depth": 30, "expression": 25}
PAIRS = {"reference": ("front", "turn"), "depth": ("turn", "profile"), "expression": ("blink", "joy")}
VIEWS = ("front", "turn", "profile", "blink", "joy")
# Fixed film windows for all six subjects. Do not centre each candidate independently.
LEFT = {"front": 135, "turn": 38, "profile": 0, "blink": 181, "joy": 218}
SHA_PROTOCOL = "06067da8826bbfd87710075b4595e62f0410f5c09094e9e56d04e58911919005"
SHA_RETEST = "7ecf84f53c7d54b504733a2caee0f4262900e025e8641fd3c57ce2fa13b60ff6"


def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def save(file, data):
    file.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def sheet(path, src, name, topic, order):
    """Create a PNG of equal crops, no style filters or image-specific tuning."""
    from PIL import Image, ImageDraw, ImageFont

    width = 496
    height = 421
    gap = 9
    panel = width + gap
    extra = height + gap if topic == "reference" else 0
    board = Image.new("RGB", (panel * 3 + gap, 2 * height + gap * 3 + 48 + extra), "#f4f3f1")
    draw = ImageDraw.Draw(board)
    font = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)

    def put(source, view, x, y, original=False):
        start = LEFT[view]
        if original and view == "turn":
            start = 887 + 42
        with Image.open(source) as im:
            assert im.size == (1774 if original else 887, 887)
            box = (start, 225, start + 628, 758)
            crop = im.convert("RGB").crop(box)
            board.paste(crop.resize((width, height), Image.Resampling.LANCZOS), (x, y))

    if extra:
        for i, view in enumerate(PAIRS[topic]):
            put(ART / (name + ".png"), view, gap + panel // 2 + i * panel, gap, True)
    for i, method in enumerate(order):
        x = gap + i * panel
        draw.text((x + width // 2, gap + extra + 22), str(i + 1), "#123943", font=font, anchor="mm")
        for j, view in enumerate(PAIRS[topic]):
            put(src / method / name / (view + ".png"), view, x, gap + 48 + extra + j * (height + gap))
    board.save(path, compress_level=2)


def make(src, out, prior=None, initial=False):
    assert digest(ROOT / "docs/v14/protocol-ja.md") == SHA_PROTOCOL
    assert digest(ROOT / "docs/v14/retest-ja.md") == SHA_RETEST
    out.mkdir(parents=True, exist_ok=False)
    (out / "cards").mkdir()
    (out / "sealed").mkdir()
    rng = random.SystemRandom()
    orders = {}
    material = {}
    for topic in WEIGHTS:
        for name in SUBJECTS:
            key = f"{topic}-{name}"
            order = rng.sample(METHODS, 3) if prior is None else prior[key]
            assert sorted(order) == sorted(METHODS)
            orders[key] = order
            p = out / "cards" / (key + ".png")
            sheet(p, src, name, topic, order)
            material[key] = digest(p)
    code = out / "sealed" / "order.json"
    save(code, orders)
    manifest = {"protocol": SHA_PROTOCOL, "order": digest(code), "cards": material}
    if not initial:
        manifest["retest"] = SHA_RETEST
    save(out / "deal.json", manifest)
    print("18 cards created. Order SHA256", digest(code))


def rank(order, value):
    groups = value.split(">")
    ranks = {}
    for place, group in enumerate(groups):
        for no in group.split("="):
            if no not in ("1", "2", "3") or no in ranks:
                raise ValueError("Expected a weak ordering of 1, 2 and 3")
            ranks[no] = place
    assert len(ranks) == 3 and sorted(order) == sorted(METHODS)
    return {method: ranks[str(i + 1)] for i, method in enumerate(order)}


def scores(row):
    """Percentage of pair outcomes including half points for a tie."""
    return {
        m: sum((50 if v > row[m] else 25 if v == row[m] else 0) for n, v in row.items() if n != m)
        for m in METHODS
    }


def mean(rows):
    return {m: sum(Fraction(r[m]) for r in rows) / len(rows) for m in METHODS}


def merge(row):
    assert sum(WEIGHTS.values()) == 100
    return {m: sum(Fraction(row[t][m]) * w for t, w in WEIGHTS.items()) / 100 for m in METHODS}


def ordinal(points):
    return sorted(METHODS, key=lambda m: -points[m])


def tally(order, ballots):
    """Calculate before rounding. The declared tie-break is method order."""
    assert set(order) == set(ballots) == {f"{t}-{n}" for t in WEIGHTS for n in SUBJECTS}
    per = {}
    comparisons = {m: {"win": 0, "tie": 0, "loss": 0} for m in METHODS}
    for name in SUBJECTS:
        row = {}
        for topic in WEIGHTS:
            key = f"{topic}-{name}"
            choice, reason = ballots[key]
            assert reason.strip()
            ranks = rank(order[key], choice)
            for m in METHODS:
                for n in METHODS:
                    if n != m:
                        comparisons[m][
                            "win" if ranks[m] < ranks[n] else "tie" if ranks[m] == ranks[n] else "loss"
                        ] += 1
            row[topic] = scores(ranks)
        per[name] = {**row, "total": merge(row)}
    by_person = {
        person: {t: mean([per[n][t] for n in group]) for t in (*WEIGHTS, "total")}
        for person, group in PEOPLE.items()
    }
    by_topic = {t: mean([person[t] for person in by_person.values()]) for t in WEIGHTS}
    headline = merge(by_topic)
    flat = mean([row["total"] for row in per.values()])
    leave_one = {k: mean([p["total"] for other, p in by_person.items() if other != k]) for k in PEOPLE}
    assert headline == mean([p["total"] for p in by_person.values()])
    assert sum(headline.values()) == 150

    def rounded(v):
        if isinstance(v, dict):
            return {k: rounded(row) for k, row in v.items()}
        return round(float(v), 6) if isinstance(v, Fraction) else v

    return rounded(
        dict(
            weights=WEIGHTS,
            subjects=per,
            people=by_person,
            criteria=by_topic,
            headline=headline,
            ranking=ordinal(headline),
            equal_sheets=flat,
            equal_sheets_ranking=ordinal(flat),
            leave_one_out=leave_one,
            comparisons=comparisons,
            leave_one_out_winners={k: ordinal(p)[0] for k, p in leave_one.items()},
            scope="One evaluator, masked order, not an independent panel. Rank points are relative to this set. No improvement percentages.",
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    deal = actions.add_parser("deal")
    deal.add_argument("source", type=Path)
    deal.add_argument("out", type=Path)
    deal.add_argument("--replay", type=Path)
    deal.add_argument("--initial", action="store_true")
    score = actions.add_parser("tally")
    score.add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.action == "deal":
        make(args.source, args.out, read(args.replay) if args.replay else None, args.initial)
    else:
        root = args.folder
        deal = read(root / "deal.json")
        assert deal["protocol"] == SHA_PROTOCOL
        if "retest" in deal:
            assert deal["retest"] == digest(ROOT / "docs/v14/retest-ja.md") == SHA_RETEST
        assert deal["order"] == digest(root / "order.json")
        print(json.dumps(tally(read(root / "order.json"), read(root / "ballots.json")), indent=2))


if __name__ == "__main__":
    main()
