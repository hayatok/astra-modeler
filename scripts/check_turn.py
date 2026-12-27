# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the v0.9 model-level comparisons without loading a model or running external code."""

import importlib.util
import json
import math
import re
from statistics import fmean

from package import ROOT

RESULT = ROOT / "results/v9"
SPEC = importlib.util.spec_from_file_location("angle_metrics", ROOT / "tests/turn/analyze.py")
metrics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(metrics)


def read(name):
    return json.loads((RESULT / name).read_text(encoding="utf-8"))


def sha(text):
    assert re.fullmatch("[a-f0-9]{64}", text)


def check_contours(data, name, count):
    rows = data["groups"][name]
    assert len(rows) == 3 * count
    ids = {(p, i) for p in metrics.PARTS for i in range(count)}
    other = "front" if name == "clean" else "shape"
    null = name == "unchanged"
    for r in rows:
        ids.remove((r["part"], r["number"]))
        assert r["blender"] == "4.5.10 LTS"
        for k in ("source", "goal"):
            sha(r[k])
        assert (r["source"] == r["goal"]) == null
        poses = r["training"]
        assert 2 <= len(poses) <= 4 and poses[0] == [0, 0, 0]
        assert all(p not in data["held_angles"] for p in poses)
        if name == "clean":
            assert r["split"] == "test"
        else:
            assert r["negative"] is null and len(r["errors"]) == len(poses) - 1
            for y, p, s in r["errors"]:
                assert abs(y) <= 2 and abs(p) <= 1.25 and abs(s) <= 0.01
        assert set(r["scores"]) == {"base", "depth", other}
        assert set(r["methods"]) == {"depth", other}
        for key, values in r["scores"].items():
            assert len(values["held"]) == len(data["held_angles"])
            all_values = values["held"] + [values["front"]]
            assert all(math.isfinite(x) and x >= 0 for x in all_values)
            if key == "base":
                if null:
                    assert not any(all_values)
                continue
            method = r["methods"][key]
            assert "patch" not in method
            if r["part"] == "face" and key == other:
                assert method == {"selected": None, "stop": "no_profile_solver"}
            else:
                assert method["backend"]["opencv"] == "4.11.0"
            if method["selected"] is None:
                assert r["scores"]["base"] == values
            else:
                assert method["shifts"] == 9 ** (1 if key == "front" else len(poses))
    assert not ids
    return {(r["part"], r["number"]): (r["source"], r["training"], r.get("errors")) for r in rows}


def angle_errors(rows, comparison):
    """Check the largest error per model separately from losses at any individual camera."""
    before = [r["scores"][comparison]["held"] for r in rows]
    after = [r["scores"]["depth"]["held"] for r in rows]
    worst = list(zip(map(max, before), map(max, after), strict=True))
    mean = tuple(round(fmean(a), 2) for a in zip(*worst, strict=True))
    fewer = sum(b < a for a, b in worst)
    same = sum(b == a for a, b in worst)
    more = sum(b > a for a, b in worst)
    changes = [[b - a for a, b in zip(x, y, strict=True)] for x, y in zip(before, after, strict=True)]
    by_angle = tuple(sum(delta > 0 for delta in view) for view in zip(*changes, strict=True))
    better_everywhere = sum(max(row) < 0 for row in changes)
    worse_somewhere = sum(max(row) > 0 for row in changes)
    print("Worst-view mean", comparison, mean, "models with losses by direction", by_angle)
    return mean, (fewer, same, more), by_angle, better_everywhere, worse_somewhere


def check_turn():
    data = read("measurements.json")
    assert data["method"] == metrics.methods(), "Changed method. Repeat the angle study."
    assert data["held_angles"] == metrics.ANGLES
    assert data["clearance_angles"] == metrics.CHECKS
    assert set(data["groups"]) == {"clean", "perturbed", "unchanged", "clearance"}
    clean = check_contours(data, "clean", 18)
    noise = check_contours(data, "perturbed", 12)
    assert noise == check_contours(data, "unchanged", 12)
    assert angle_errors(data["groups"]["clean"], "front") == ((5.81, 2.32), (44, 9, 1), (0, 1, 1, 1), 40, 1)
    assert angle_errors(data["groups"]["perturbed"], "shape") == (
        (5.26, 1.67),
        (33, 2, 1),
        (1, 1, 2, 3),
        29,
        3,
    )
    sources = [s for s, _, _ in [*clean.values(), *noise.values()]]
    rows = data["groups"]["clearance"]
    assert len(rows) == 20 and {r["case"] for r in rows} == set(range(20))
    for r in rows:
        sha(r["source"])
        sha(r["after"])
        sources.append(r["source"])
        assert (r["result"] == "proposal") == (r["source"] != r["after"])
        if r["source"] == r["after"]:
            assert r["before"] == r["candidate"]
        for key in ("before", "candidate"):
            angles = [[a["yaw"], a["pitch"]] for a in r[key]]
            assert sorted(angles) == sorted(metrics.CHECKS)
            assert all(a["bare"] >= 24 and 0 <= a["ratio"] <= 1 for a in r[key])
    assert len(set(sources)) == len(sources)
    summary = metrics.analyze(data)
    assert summary == read("summary.json")
    for name in ("clean", "perturbed"):
        for key in ("held_vs_base", "held_vs_comparison"):
            assert summary[name]["combined"][key]["bootstrap95"][0] > 0
    for name in ("minimum", "average"):
        assert summary["clearance"][name]["bootstrap95"][0] > 0
    print("Verified depth, matched calibration controls and occlusion on", len(sources), "models")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without Python optimization flags")
    check_turn()
