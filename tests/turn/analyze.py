# SPDX-License-Identifier: GPL-3.0-or-later
"""Collect developer measurements and compare matched models (standard library only)."""

import argparse
import hashlib
import json
import math
import random
from collections import Counter
from pathlib import Path
from statistics import fmean, median

ROOT = Path(__file__).resolve().parents[2]
PARTS = ("face", "eyes", "hair")
ANGLES = [[-71, 7, -2], [68, -11, 0], [32, 18, 4], [-26, -17, 1]]
CHECKS = [[s * y, p] for s in (-1, 1) for y, p in ((88, -5), (76, 14), (69, -13), (54, 16), (34, -8))]
N_BOOT = 10000


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def methods():
    paths = [ROOT / "tests/turn" / (k + ".py") for k in ("study", "robustness", "occlusion", "analyze")]
    paths.extend(path for path in (ROOT / "astra_modeler").rglob("*.py") if "__pycache__" not in path.parts)
    return {path.relative_to(ROOT).as_posix(): digest(path) for path in sorted(paths)}


def load(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    for row in data.get("methods", {}).values():
        # Keep decisions and numerical outcomes, no shape parameters or saved models.
        row.pop("patch", None)
    return data


def collect(root):
    groups = dict(clean=[], perturbed=[], unchanged=[], clearance=[])
    for p in PARTS:
        for n in range(18):
            groups["clean"].append(load(root / "test" / f"{p}{n:02d}.json"))
        for n in range(12):
            for prefix, group in (("alt", "perturbed"), ("null", "unchanged")):
                groups[group].append(load(root / "stress" / f"{p}{prefix}{n:02d}.json"))
    for n in range(20):
        groups["clearance"].append(load(root / "occlusion" / f"view{n:02d}.json"))
    return dict(method=methods(), held_angles=ANGLES, clearance_angles=CHECKS, groups=groups)


def paired(before, after, *, higher=False):
    """A positive difference always favours the candidate. One value per model."""
    delta = [round((b - a) if higher else (a - b), 9) for a, b in zip(before, after, strict=True)]
    improved = sum(x > 0 for x in delta)
    lost = sum(x < 0 for x in delta)
    n = len(delta)
    changed = improved + lost
    # Two-sided exact sign test, excluding ties. Descriptive, no multiplicity adjustment.
    count = sum(math.comb(changed, k) for k in range(min(improved, lost) + 1))
    p = min(1.0, 2 * count / (2**changed))
    if len(set(delta)) > 1:
        rng = random.Random(928741)
        resamples = sorted(fmean(rng.choices(delta, k=n)) for _ in range(N_BOOT))
        interval = [resamples[N_BOOT // 40], resamples[-N_BOOT // 40 - 1]]
    else:
        interval = [delta[0]] * 2
    return dict(
        n=n,
        better=improved,
        tied=n - changed,
        worse=lost,
        mean_before=round(fmean(before), 6),
        mean_after=round(fmean(after), 6),
        median_before=round(median(before), 6),
        median_after=round(median(after), 6),
        mean_gain=round(fmean(delta), 6),
        median_gain=round(median(delta), 6),
        worst_gain=round(min(delta), 6),
        best_gain=round(max(delta), 6),
        bootstrap95=[round(x, 6) for x in interval],
        sign_p=round(p, 12),
    )


def contour(rows, contrast):
    values = {m: [fmean(r["scores"][m]["held"]) for r in rows] for m in ("base", contrast, "depth")}
    front = {m: [r["scores"][m]["front"] for r in rows] for m in ("base", "depth")}
    # Do not count views of the same head as independent trials.
    return dict(
        accepted=sum(bool(r["methods"]["depth"]["selected"]) for r in rows),
        held_vs_base=paired(values["base"], values["depth"]),
        held_vs_comparison=paired(values[contrast], values["depth"]),
        front_vs_base=paired(front["base"], front["depth"]),
        held_worse_angles=sum(
            x > y
            for r in rows
            for x, y in zip(r["scores"]["depth"]["held"], r["scores"]["base"]["held"], strict=True)
        ),
        maximum_angle_loss=round(
            max(
                x - y
                for r in rows
                for x, y in zip(r["scores"]["depth"]["held"], r["scores"]["base"]["held"], strict=True)
            ),
            6,
        ),
    )


def visibility(rows):
    values = [[[angle["ratio"] for angle in r[method]] for r in rows] for method in ("before", "candidate")]
    return dict(
        decisions=dict(sorted(Counter(r["result"] for r in rows).items())),
        average=paired(*([fmean(x) for x in cases] for cases in values), higher=True),
        minimum=paired(*([min(x) for x in cases] for cases in values), higher=True),
        worse_angles=sum(
            x < y
            for r in rows
            for x, y in zip(
                (a["ratio"] for a in r["candidate"]), (a["ratio"] for a in r["before"]), strict=True
            )
        ),
        maximum_angle_loss=round(
            max(
                a["ratio"] - b["ratio"]
                for r in rows
                for a, b in zip(r["before"], r["candidate"], strict=True)
            ),
            6,
        ),
    )


def analyze(raw):
    result = {"bootstrap_repetitions": N_BOOT, "unit": "model"}
    for name in ("clean", "perturbed", "unchanged"):
        rows = raw["groups"][name]
        label = "front" if name == "clean" else "shape"
        result[name] = dict(
            comparison=label,
            parts={p: contour([r for r in rows if r["part"] == p], label) for p in PARTS},
            combined=contour(rows, label),
        )
    result["clearance"] = visibility(raw["groups"]["clearance"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Parent of test, stress and occlusion")
    parser.add_argument("output", type=Path, help="New directory")
    args = parser.parse_args()
    raw = collect(args.folder)
    summary = analyze(raw)
    args.output.mkdir(parents=True, exist_ok=False)
    for key, data in (("measurements", raw), ("summary", summary)):
        (args.output / (key + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
