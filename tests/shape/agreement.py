# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory camera consistency and agreement with the developer's visual choices."""

import argparse
from pathlib import Path
from statistics import mean

import pixels
from analysis import output, read

# The first two scores are distances. Negative signs turn smaller into better.
SCORES = {"mae": (-1, 1e-8), "cosine_distance": (-1, 1e-8), "text": (1, 1e-4), "waifu": (1, 1e-4)}


def preference(delta, tolerance):
    return 1 if delta > tolerance else -1 if delta < -tolerance else 0


def compare(path):
    ratings = read(path / "ratings.json")
    changed = sorted(pixels.verify(read(path / "pixels.json"), ratings))
    labels = {"shape": 1, "tie": 0, "baseline": -1}
    observations = read(path / "blind.json") + read(path / "blind-extra.json")
    votes = {d["case"]: labels[d["winner"]] for d in observations}
    assert len(votes) == len(observations) and set(votes) == set(ratings["cases"])
    decided = [key for key in changed if votes[key]]
    report = {}
    for metric, (direction, tolerance) in SCORES.items():
        orders, views = {}, {}
        for key in changed:
            data = ratings["cases"][key]
            differences = [
                direction * (new[metric] - old[metric])
                for new, old in zip(data["shape"], data["baseline"], strict=True)
            ]
            assert len(differences) == 3
            views[key] = [preference(d, tolerance) for d in differences]
            orders[key] = preference(mean(differences), tolerance)
        report[metric] = dict(
            numerical_tolerance=tolerance,
            different_winners=sum(1 in v and -1 in v for v in views.values()),
            shape_all_angles=sum(v == [1, 1, 1] for v in views.values()),
            old_all_angles=sum(v == [-1, -1, -1] for v in views.values()),
            matches=sum(orders[k] == votes[k] for k in decided),
            indeterminate=sum(orders[k] == 0 for k in decided),
            by_case={k: dict(views=views[k], average_choice=orders[k]) for k in changed},
        )
    return dict(
        changed=len(changed),
        decisive=len(decided),
        always_new=sum(votes[k] == 1 for k in decided),
        measures=report,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    output(args.folder / "agreement.json", compare(args.folder))
