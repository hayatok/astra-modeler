# SPDX-License-Identifier: GPL-3.0-or-later
"""Bundle an offline review of rendered holdouts. WebP copies are for display only."""

import argparse
import base64
import hashlib
import json
import subprocess
from pathlib import Path

from analysis import by_angle, read
from cases import HOLDOUT, example
from score import summary

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = (3, 4, 1, 2)


def floats(data):
    return [round(x, 5) for x in data]


def compact(item):
    return dict(px=item["error"], views=floats(by_angle(item)), selected=item.get("selection", "base"))


def details(part, i, pilot):
    case, _, _, locks = example(part, i - 1, "pilot" if pilot else "test")
    targets = ("間隔・高さ", "大きさ・開き・虹彩・傾き") if part == "eyes" else ("毛先", "幅・曲がり")
    edit = targets[(i - 1) % 4] if (i - 1) % 4 <= 1 else " ＋ ".join(targets)
    return dict(key=case, part=part, index=i, edit=edit, locks=locks, refs=2 if i % 2 == 0 else 1)


class Images:
    def __init__(self):
        self.urls = []
        self.seen = {}

    def image(self, file, sha):
        source = file.read_bytes()
        assert hashlib.sha256(source).hexdigest() == sha
        if sha not in self.seen:
            encoded = subprocess.check_output(
                ["convert", "png:-", "-strip", "-quality", "95", "webp:-"], input=source
            )
            assert encoded.startswith(b"RIFF") and encoded[8:12] == b"WEBP"
            self.seen[sha] = len(self.urls)
            self.urls.append("data:image/webp;base64," + base64.b64encode(encoded).decode("ascii"))
        return self.seen[sha]

    def views(self, folder, label):
        sha = read(folder / (label + ".json"))["hashes"]
        assert len(sha) == len(HOLDOUT)
        return [self.image(folder / f"{label}-{i}.png", code) for i, code in enumerate(sha)]


def dataset(paired, images, *, pilot=None, full=False):
    data = read(paired)
    stats = summary(data["cases"])
    assert data["summary"] == stats and set(stats) == {"eyes", "hair"}
    assert all(v["n"] == (8 if pilot else 24) for v in stats.values())
    order = (1,) if pilot else (*SAMPLE, *range(5, 25)) if full else SAMPLE
    records = []
    pixels = Images()
    for i in order:
        for part in ("eyes", "hair"):
            info = details(part, i, pilot)
            row = data["cases"][part][i - 1]
            assert info["key"] == row["case"]
            folder = images / info["key"]
            labels = dict(base="base", prior="baseline", new=pilot or "shape", goal="goal")
            views = {name: pixels.views(folder, tag) for name, tag in labels.items()}
            scores = {name: compact(row[name]) for name in ["base", "prior", "new"]}
            records.append(dict(**info, scores=scores, views=views))
    return dict(
        pilot=bool(pilot), angles=HOLDOUT, summary=stats, cases=records, images=pixels.urls, full=full
    )


def write(path, data):
    text = (ROOT / "docs/v8/compare.html").read_text(encoding="utf-8")
    assert text.count("@@DATA@@") == 1
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("@@DATA@@", payload.replace("<", "\\u003c")))
    print(path, len(data["cases"]), len(data["images"]), path.stat().st_size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("paired", type=Path)
    p.add_argument("images", type=Path)
    p.add_argument("output", type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--full", action="store_true")
    mode.add_argument("--pilot", metavar="LABEL")
    opts = p.parse_args()
    write(opts.output, dataset(opts.paired, opts.images, pilot=opts.pilot, full=opts.full))
