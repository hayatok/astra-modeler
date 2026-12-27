# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent audit. No Blender, OpenCV, solver internals or training masks."""

import argparse
import json
import math
import random
from pathlib import Path
from statistics import mean, median


def edge_distance(a, b):
    import numpy as np
    from scipy.ndimage import binary_erosion
    from scipy.spatial import cKDTree

    def outline(mask):
        return np.argwhere(mask & ~binary_erosion(mask, border_value=1))

    p, q = outline(a), outline(b)
    if not len(p) or not len(q):
        return (float(min(a.shape)), 0.0) if len(p) + len(q) else (0.0, 1.0)
    x = cKDTree(p).query(q)[0]
    y = cKDTree(q).query(p)[0]
    precision, recall = (d <= 2 for d in (x, y))
    precision, recall = precision.mean(), recall.mean()
    return float((x.mean() + y.mean()) / 2), float(2 * precision * recall / max(1e-12, precision + recall))


def measure(case, label):
    import numpy as np

    with (
        np.load(case / "goal.npz", allow_pickle=False) as target,
        np.load(case / (label + ".npz"), allow_pickle=False) as current,
    ):
        assert set(current.files) == set(target.files)
        values = {name: edge_distance(target[name], current[name]) for name in sorted(current.files)}
    metrics = dict(
        error=round(mean(x[0] for x in values.values()), 6),
        f1=round(mean(x[1] for x in values.values()), 6),
        distances={k: round(x[0], 5) for k, x in values.items()},
    )
    if label != "base":
        report = json.loads((case / label / "selection.json").read_text(encoding="utf-8"))
        for key in (
            "selection",
            "seconds",
            "stop",
            "attempts",
            "blocked",
            "pass_count",
            "exposure_loss",
            "report",
        ):
            metrics[key] = report[key]
    return metrics


def compare(rows):
    def column(name, stat="error"):
        return [x[name][stat] for x in rows]

    base, prior, new = [column(k) for k in ("base", "prior", "new")]
    diff = [round(a - b, 6) for a, b in zip(prior, new)]
    win = sum(d > 0.05 for d in diff)
    loss = sum(d < -0.05 for d in diff)
    n = win + loss
    p = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(win, loss) + 1)) / (2**n))
    rng = random.Random(7841)
    boot = sorted(sum(rng.choices(diff, k=len(diff))) / len(diff) for _ in range(10000))
    return dict(
        n=len(rows),
        mean_px=[round(mean(c), 5) for c in (base, prior, new)],
        median_px=[round(median(c), 5) for c in (base, prior, new)],
        mean_f1=[round(mean(column(k, "f1")), 5) for k in ("base", "prior", "new")],
        selected=[sum(x != "base" for x in column(k, "selection")) for k in ("prior", "new")],
        seconds=[round(median(column(k, "seconds")), 2) for k in ("prior", "new")],
        win=win,
        tie=len(rows) - n,
        loss=loss,
        mean_gain=round(mean(diff), 5),
        median_gain=round(median(diff), 5),
        improvement=round(mean(diff) / mean(prior), 6) if mean(prior) > 0 else 0,
        ci95=[round(boot[i], 5) for i in (249, 9749)],
        p=p,
    )


def summary(groups):
    res = {k: compare(v) for k, v in groups.items()}
    adjusted = 0.0
    for i, k in enumerate(sorted(res, key=lambda k: res[k]["p"])):
        d = res[k]
        adjusted = min(1, max(adjusted, d["p"] * (len(res) - i)))
        d["p_holm"] = adjusted
        d["gate"] = adjusted < 0.05 and d["improvement"] >= 0.2 and d["mean_gain"] >= 0.5
    return res


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("label")
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=24)
    opts = parser.parse_args()
    groups = {}
    for part in ["eyes", "hair"]:
        entries = []
        for i in range(1, opts.count + 1):
            path = opts.root / f"{part}{i:02}"
            entries.append(
                dict(
                    case=path.name,
                    base=measure(path, "base"),
                    prior=measure(path, "baseline"),
                    new=measure(path, opts.label),
                )
            )
        groups[part] = entries
    stats = summary(groups)
    data = dict(summary=stats, cases=groups)
    with opts.output.open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2, ensure_ascii=False)
        out.write("\n")
    print(json.dumps(stats, indent=2))
