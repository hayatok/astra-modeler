# SPDX-License-Identifier: GPL-3.0-or-later
"""Recalculate every holdout distance from the recorded masks using only standard Python.

The initial analysis uses binary erosion and a SciPy KD-tree. This check uses row bitsets,
four-neighbour intersections and an expanding search over rows. No source Blender files,
NumPy, model weights, Blender installation or network are required to verify the archive.
"""

import argparse
import gzip
import json
import math
from functools import lru_cache
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parents[1] / "results/v8"
PARTS = ("eyes", "hair")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(mask):
    import numpy as np

    assert mask.dtype == bool
    packed = np.packbits(mask, axis=1, bitorder="little")
    return [
        [i, format(int.from_bytes(line.tobytes(), "little"), "x")]
        for i, line in enumerate(packed)
        if line.any()
    ]


def collect(root, extended, count=24, new="shape"):
    import numpy as np

    labels = dict(goal="goal", base="base", prior="baseline", new=new)
    if extended:
        labels["extended"] = "extended"
    data = {}
    for part in PARTS:
        for i in range(count):
            key = f"{part}{i + 1:02}"
            case = root / key
            masks = {}
            views = {}
            for label, filename in labels.items():
                with np.load(case / (filename + ".npz"), allow_pickle=False) as archive:
                    ids = {}
                    for name in sorted(archive.files):
                        plane = archive[name]
                        assert plane.shape == (216 if part == "eyes" else 396, 424)
                        encoded = json.dumps(rows(plane), separators=(",", ":"))
                        ids[name] = masks.setdefault(encoded, len(masks))
                    views[label] = ids
            data[key] = dict(masks=[json.loads(a) for a in masks], views=views)
    return data


def write(root, stress, output):
    data = dict(primary=collect(root, True), stress=collect(stress, False))
    with output.open("xb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as dest:
        dest.write(json.dumps(data, separators=(",", ":")).encode("ascii"))
    print(output, output.stat().st_size, "bytes")


def outline(bits, height, width=424):
    # A clipped image boundary does not constitute an observed silhouette. Treat missing
    # neighbours at the edge as occupied, just as in the published erosion definition.
    values = [0] * (height + 2)
    values[0] = values[-1] = (1 << width) - 1
    right = 1 << (width - 1)
    last = -1
    for y, row in bits:
        assert last < y < height
        last = y
        value = int(row, 16)
        assert 0 < value < (1 << width)
        values[y + 1] = value
    result = {}
    for y in range(1, height + 1):
        m = values[y]
        edge = m ^ (m & ((m << 1) | 1) & ((m >> 1) | right) & values[y - 1] & values[y + 1])
        if edge:
            result[y - 1] = edge
    return result


def nearest(x, y, target):
    # Evaluate the closest occupied bit on each side of x, skipping rows once dy alone
    # exceeds the best distance seen so far. Coordinates are integer pixel centers.
    best = 424**2 + 396**2
    dy = 0
    mask = (1 << (x + 1)) - 1
    while dy * dy < best:
        for line in (y,) if dy == 0 else (y - dy, y + dy):
            bits = target.get(line, 0)
            if not bits:
                continue
            left = bits & mask
            right = bits >> x
            dx = x + 1 - left.bit_length() if left else 424
            if right:
                dx = min(dx, (right & -right).bit_length() - 1)
            best = min(best, dy * dy + dx * dx)
        dy += 1
    return best


def directed(first, second):
    hits = points = 0
    total = 0.0
    for y, row in first.items():
        points += row.bit_count()
        common = row & second.get(y, 0)
        hits += common.bit_count()
        row ^= common
        while row:
            bit = row & -row
            row ^= bit
            value = nearest(bit.bit_length() - 1, y, second)
            hits += int(value <= 4)
            total += math.sqrt(value)
    return total / points, hits / points


def metric(a, b, height):
    if not a or not b:
        return (height, 0.0) if a or b else (0.0, 1.0)
    x, p = directed(a, b)
    y, r = directed(b, a)
    return (x + y) * 0.5, 2 * p * r / (p + r) if p + r else 0.0


def check_case(bits, entry, extended=None):
    case = entry["case"]
    height = 216 if case.startswith("eyes") else 396
    views = bits["views"]
    assert set(views) == {"goal", "base", "prior", "new"} | (
        {"extended"} if extended is not None else set()
    )
    masks = [outline(a, height) for a in bits["masks"]]
    assert {i for v in views.values() for i in v.values()} == set(range(len(masks)))
    targets = views["goal"]
    labels = [
        {name[len(f"reserved{j}") :] for name in targets if name.startswith(f"reserved{j}")}
        for j in range(3)
    ]
    assert labels[0] and labels[0] == labels[1] == labels[2] and 3 * len(labels[0]) == len(targets)
    if case.startswith("eyes"):
        assert labels[0] == {"irisL", "irisR", "openL", "openR"}
    else:
        assert len(labels[0]) in (1, 2)

    @lru_cache(maxsize=None)
    def compare(i, j):
        return metric(masks[i], masks[j], height)

    for key, values in views.items():
        if key == "goal":
            continue
        expected = extended if key == "extended" else entry[key]
        assert set(values) == set(targets)
        scores = {name: compare(targets[name], i) for name, i in values.items()}
        distance = mean(s[0] for s in scores.values())
        assert abs(distance - expected["error"]) <= 0.00000051, (case, key, distance, expected["error"])
        if "distances" in expected:
            assert set(expected["distances"]) == set(scores)
            assert all(
                abs(pair[0] - expected["distances"][name]) <= 0.0000051 for name, pair in scores.items()
            )
            assert abs(mean(v[1] for v in scores.values()) - expected["f1"]) <= 0.00000051
        if expected.get("selection") == "base":
            assert values == views["base"]
    return len(targets) * (len(views) - 1)


def verify(folder=RESULTS):
    with gzip.open(folder / "projections.json.gz", "rt", encoding="ascii") as f:
        data = json.load(f)
    assert set(data) == {"primary", "stress"}
    extended = read(folder / "secondary.json")["extended"]
    for group, file in (("primary", "paired.json"), ("stress", "stress.json")):
        cases = read(folder / file)["cases"]
        assert set(cases) == set(PARTS)
        assert set(data[group]) == {f"{p}{i + 1:02}" for p in PARTS for i in range(24)}
        count = 0
        for part, entries in cases.items():
            assert [e["case"] for e in entries] == [f"{part}{i + 1:02}" for i in range(24)]
            for e in entries:
                case = e["case"]
                count += check_case(data[group][case], e, extended[case] if group == "primary" else None)
        print(group, "verified", count, "independent contour distances", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without optimization flags")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", metavar=("PRIMARY", "STRESS"), type=Path, nargs=2)
    p.add_argument("--folder", default=RESULTS, type=Path)
    args = p.parse_args()
    if args.pack:
        write(*args.pack, args.folder / "projections.json.gz")
    verify(args.folder)
