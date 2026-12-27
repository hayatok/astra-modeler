# SPDX-License-Identifier: GPL-3.0-or-later
"""Aggregate secondary comparisons. One observation per case, including rejections."""

import argparse
import json
from pathlib import Path
from statistics import mean, median

import pixels
from score import measure, summary


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def output(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, allow_nan=False, indent=2)
        f.write("\n")


def by_angle(record):
    groups = [[] for _ in range(3)]
    for name, value in record["distances"].items():
        view = int(name.removeprefix("reserved")[0])
        groups[view].append(value)
    assert min(map(len, groups)) == max(map(len, groups)) > 0
    return [mean(group) for group in groups]


def as_source(item):
    # The unedited model incurs no search cost.
    return dict(item, selection="base", seconds=0)


def outline(primary, extended):
    by_part = primary["cases"]
    assert summary(by_part) == primary["summary"]
    groups = {}
    extra = {}
    for part, rows in by_part.items():
        for key, ref, candidate in [
            ("published_vs_base", "base", "prior"),
            ("shape_vs_base", "base", "new"),
            ("shape_vs_extended", "extended", "new"),
        ]:
            data = []
            for e in rows:
                alt = extended[e["case"]]
                old = as_source(e["base"]) if ref == "base" else alt
                data.append(dict(base=e["base"], prior=old, new=e[candidate]))
            groups[part + "_" + key] = data
        worst = {}
        attempts = {}
        labels = ("base", "prior", "new")
        views = {k: [by_angle(e[k]) for e in rows] for k in labels}
        for label, arrays in views.items():
            values = [max(group) for group in arrays]
            worst[label] = dict(
                mean=round(mean(values), 5), median=round(median(values), 5), max=round(max(values), 5)
            )
        for k in ("prior", "new", "extended"):
            records = [e[k] if k in e else extended[e["case"]] for e in rows]
            attempts[k] = dict(
                total=sum(v["attempts"] for v in records),
                max=max(v["attempts"] for v in records),
                median=median(v["attempts"] for v in records),
                max_iris_loss=round(max(v["exposure_loss"] for v in records), 6),
            )
        worst_delta = [max(b) - max(a) for a, b in zip(views["new"], views["prior"])]
        weakest = [min(y - x for x, y in zip(a, b)) for a, b in zip(views["new"], views["prior"])]
        extra[part] = dict(
            worst=worst,
            attempts=attempts,
            worst_better=sum(d > 0.05 for d in worst_delta),
            worst_worse=sum(d < -0.05 for d in worst_delta),
            any_view_worse=sum(d < -0.05 for d in weakest),
            any_view_worse_half=sum(d < -0.5 for d in weakest),
            all_views_better=sum(d > 0.05 for d in weakest),
            one_px_gain=sum(e["prior"]["error"] - e["new"]["error"] >= 1 for e in rows),
            changed=sum(e["new"]["selection"] != "base" for e in rows),
            base_fail=sum(bool(e["new"]["blocked"]) for e in rows),
            harmed_vs_base=sum(e["new"]["error"] > e["base"]["error"] + 0.05 for e in rows),
        )
    comparisons = summary(groups)
    for k in comparisons:
        comparisons[k].pop("gate")
    return dict(secondary=comparisons, angular=extra)


def stat(items):
    data = list(items)
    return dict(
        n=len(data),
        mean=round(mean(data), 8) if data else None,
        median=round(median(data), 8) if data else None,
        higher=sum(x > 0 for x in data),
        lower=sum(x < 0 for x in data),
    )


def perception(primary, ratings, index):
    changed_pairs = pixels.verify(index, ratings)
    rows = {e["case"]: e for part in primary["cases"].values() for e in part}
    assert set(rows) == set(ratings["cases"])
    result = {}
    for group in ("eyes", "hair", "all"):
        entries = {k: v for k, v in ratings["cases"].items() if group == "all" or k.startswith(group)}
        out = {}
        for data in entries.values():
            assert set(data) == {"shape", "base", "goal", "baseline", "lighting"}
            for shots in data.values():
                assert [s["view"] for s in shots] == [0, 1, 2]
            assert all(s["mae"] == 0 and s["cosine_distance"] == 0 for s in data["goal"])
        for metric in ("mae", "cosine_distance", "text", "waifu"):

            def values(data, label):
                return [row[metric] for row in data[label]]

            def shift(data, label):
                return [b - a for a, b in zip(values(data, "baseline"), values(data, label))]

            def delta(data, label):
                return mean(abs(x) for x in shift(data, label))

            changed = [d for k, d in entries.items() if k in changed_pairs]
            closer = [
                d
                for k, d in entries.items()
                if round(rows[k]["prior"]["error"] - rows[k]["new"]["error"], 6) > 0.05
            ]
            results = dict(
                averages={
                    label: round(mean(mean(values(d, label)) for d in entries.values()), 9)
                    for label in ("base", "baseline", "shape", "goal", "lighting")
                },
                difference=stat(round(mean(shift(d, "shape")), 9) for d in entries.values()),
                when_closer=stat(round(mean(shift(d, "shape")), 9) for d in closer),
                truth_minus_start=stat(
                    round(mean(values(d, "goal")) - mean(values(d, "base")), 9) for d in entries.values()
                ),
                shape_delta=stat(delta(d, "shape") for d in changed),
                lighting_delta=stat(delta(d, "lighting") for d in changed),
                more_sensitive_to_light=sum(delta(d, "lighting") > delta(d, "shape") for d in changed),
            )
            out[metric] = results
        result[group] = out
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("primary", type=Path)
    p.add_argument("out", type=Path)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--extended", type=Path)
    g.add_argument("--perception", type=Path)
    a = p.parse_args()
    primary = read(a.primary)
    if a.extended:
        extended = {
            e["case"]: measure(a.extended / e["case"], "extended")
            for entries in primary["cases"].values()
            for e in entries
        }
        result = outline(primary, extended)
        output(a.out, dict(result, extended=extended))
    else:
        result = perception(primary, read(a.perception), read(a.perception.with_name("pixels.json")))
        output(a.out, result)
    print(json.dumps(result, indent=2))
