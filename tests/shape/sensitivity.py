# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory checks of the empty-mask penalty. Never used to select proposals or versions."""

import argparse
import gzip
import json
from pathlib import Path
from statistics import mean, median

from replay import RESULTS, collect, read

LABELS = ("base", "prior", "new")


def overlap(a, b):
    """Use raw pixels, including all interior pixels. Neither distance nor an edge threshold enters."""
    a, b = ({y: int(line, 16) for y, line in shape} for shape in (a, b))
    intersection = sum((a[y] & b[y]).bit_count() for y in a.keys() & b.keys())
    changed = sum((a.get(y, 0) ^ b.get(y, 0)).bit_count() for y in a.keys() | b.keys())
    iou = intersection / (intersection + changed) if intersection + changed else 1.0
    return iou, changed, int(bool(a) != bool(b)), int(not a and not b)


def columns(rows):
    return [round(mean(row[i] for row in rows), 6) for i in range(len(LABELS))]


def examine(primary, projections):
    result = {}
    for part, entries in primary["cases"].items():
        all_masks = []
        scores = []
        thresholds = (2, 5, 10, 20)
        capped = {str(t): [] for t in thresholds}
        for entry in entries:
            example = projections[entry["case"]]
            views = example["views"]
            raw = example["masks"]
            row = []
            for k in LABELS:
                data = [overlap(raw[goal], raw[views[k][key]]) for key, goal in views["goal"].items()]
                assert set(entry[k]["distances"]) == views["goal"].keys()
                if not row:
                    all_masks.append(len(data))
                row.append(
                    [
                        mean(s[0] for s in data),
                        mean(s[1] for s in data),
                        sum(s[2] for s in data),
                        sum(s[3] for s in data),
                    ]
                )
            scores.append(row)
            for t in thresholds:
                capped[str(t)].append(
                    [mean(min(t, d) for d in entry[k]["distances"].values()) for k in LABELS]
                )
        delta = [r[2][0] - r[1][0] for r in scores]
        result[part] = dict(
            n=len(entries),
            masks_per_method=sum(all_masks),
            one_empty=[sum(r[i][2] for r in scores) for i in range(3)],
            both_empty=[sum(r[i][3] for r in scores) for i in range(3)],
            cases_with_one_empty=[sum(r[i][2] > 0 for r in scores) for i in range(3)],
            mean_iou=columns([[x[0] for x in row] for row in scores]),
            mean_different_pixels=columns([[x[1] for x in row] for row in scores]),
            median_iou_change=round(median(delta), 6),
            capped_mean_px={k: columns(v) for k, v in capped.items()},
        )
    return dict(labels=list(LABELS), results=result)


def archived(folder=RESULTS):
    with gzip.open(folder / "projections.json.gz", "rt", encoding="ascii") as h:
        images = json.load(h)["primary"]
    return examine(read(folder / "paired.json"), images)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-trials", type=Path)
    opts = parser.parse_args()
    if opts.from_trials:
        value = examine(read(RESULTS / "paired.json"), collect(opts.from_trials, False))
    else:
        value = archived()
    print(json.dumps(value, indent=2, allow_nan=False))
