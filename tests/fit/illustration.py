# SPDX-License-Identifier: GPL-3.0-or-later
"""Sparse visual checks on a portrait. Does not measure dense mask IoU.

Usage: python tests/fit/illustration.py [sheet.png points.json] > sparse.json
"""

import argparse
import json
import sys
from itertools import product
from pathlib import Path
from statistics import median

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.fit.measure import segment
from astra_modeler.fit.worker import OpenCV
from astra_modeler.spec import digest


def run(image, points):
    d = json.loads(points.read_text(encoding="utf-8"))
    x, y, width, height = d["crop"]
    sheet = cv2.imdecode(np.frombuffer(image.read_bytes(), dtype=np.uint8), cv2.IMREAD_COLOR)
    photo = sheet[y : y + height, x : x + width, ::-1].copy()
    assert photo.shape == (height, width, 3)
    cv = OpenCV(cv2)
    valid = np.ones(photo.shape[:2], bool)
    positive = d["test_hair"]
    negative = d["test_other"]
    test = positive + negative
    assert len(positive) == len(negative) == 32
    assert len(set(map(tuple, test))) == len(test)
    assert all(0 <= u < width and 0 <= v < height for u, v in test)
    data = []
    for dx, dy in product((-2, 0, 2), repeat=2):

        def translate(key):
            return [(a + dx, b + dy) for a, b in d[key]]

        fg = translate("foreground")
        bg = translate("background")
        assert len(fg) == len(bg) == 12
        assert not set(fg + bg) & set(map(tuple, test))
        assert all(0 <= u < width and 0 <= v < height for u, v in fg + bg)
        row = dict(offset=[dx, dy])
        for method in ("swatches", "grabcut"):
            spec = dict(samples=fg, radius=34, close=1, largest=False)
            if method == "grabcut":
                spec["grabcut"] = dict(foreground=fg, background=bg, iterations=3)
            estimated = segment(photo, spec, valid, cv)
            missed = [i for i, (u, v) in enumerate(positive) if not estimated[v, u]]
            extra = [i for i, (u, v) in enumerate(negative) if estimated[v, u]]
            row[method] = dict(missed=missed, extra=extra, correct=len(test) - len(missed) - len(extra))
        data.append(row)
    stats = {}
    for method in ("swatches", "grabcut"):
        correct = [v[method]["correct"] for v in data]
        stats[method] = dict(low=min(correct), median=median(correct), high=max(correct), center=correct[4])
    return dict(
        name=d["name"],
        image=digest(image),
        points=digest(points),
        opencv=cv2.__version__,
        labels=len(test),
        radius=34,
        close=1,
        stats=stats,
        samples=data,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "sheet", type=Path, nargs="?", default=ROOT / "astra_modeler/demo/character/reference.png"
    )
    parser.add_argument("points", type=Path, nargs="?", default=Path(__file__).with_suffix(".json"))
    args = parser.parse_args()
    print(json.dumps(run(args.sheet, args.points), indent=2))
