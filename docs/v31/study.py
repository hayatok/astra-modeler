# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the public results from the archived measurements. Requires Python 3.11+."""

import hashlib
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
E = ROOT / "results/v31/evidence"
D = ROOT / "dist"
TITLE = "Astra-0.3.1"
DATA = E.parent / "summary.json"
CONDITIONS = ("start", "maps", "edges", "both", "tailored", "final")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def write(path, values):
    path.write_text(
        json.dumps(values, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf8"
    )


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def flatten(row):
    if isinstance(row, list):
        for col in row:
            yield from flatten(col)
    else:
        yield float(row)


def independent_rows(data):
    d = []
    n = 0
    for row, obs, tgt in zip(data["rows"], data["observed"], data["target"], strict=True):
        if row in data["control_rows"]:
            continue
        n += 1
        d.extend(a - b for a, b in zip(flatten(obs), flatten(tgt), strict=True))
    rms = math.sqrt(statistics.mean(x**2 for x in d))
    assert abs(rms - data["metrics"]["unused"]["rms"]) < 1e-10
    return dict(rows=n, samples=len(d), rms_px=rms)


def collect(check_hashes=True):
    fixed = read(E / "fixed.json")
    sections = read(E / "profiles.json")
    result = dict(
        format="astra-surface-study-1",
        reference=sha(ROOT / "blank/public/reference.png"),
        post=read(E / "source.json"),
        conditions={},
    )
    for key in CONDITIONS:
        a = fixed[key]
        folder = E / "conditions" / key
        manifest = read(folder / "fixed/renders.json")
        assert a["reference"] == result["reference"] and set(manifest) == {"front", "side", "portrait"}
        if check_hashes:
            assert a["blend"] == sha(folder / "model.blend")
            for view, v in manifest.items():
                assert v["camera"] == sha(ROOT / "blank/public/studio.py")
                assert v["blend"] == a["blend"] and v["png"] == sha(folder / "fixed" / (view + ".png"))
                assert (v["bpy"], v["height"], v["samples"], v["seed"]) == ("5.2.6 LTS", 1024, 12, 124)
        item = dict(
            body_iou=a["body"],
            front_iou=a["front"]["iou"],
            side_iou=a["side"]["iou"],
            head_iou=a["head"],
            portrait_f1_8px=a["portrait"]["8"]["all"]["f1"],
        )
        assert abs(0.5 * (item["front_iou"] + item["side_iou"]) - item["body_iou"]) < 1e-10
        if key in sections:
            item["non_anchor_rows"] = {k: independent_rows(v) for k, v in sections[key].items()}
        result["conditions"][key] = item
    result["deltas"] = {}
    for label, before, after in (
        ("maps_over_edges", "edges", "both"),
        ("over_starter", "start", "both"),
        ("over_tailored", "tailored", "final"),
    ):
        a, b = [result["conditions"][k] for k in (before, after)]
        out = {tag + "_pp": 100 * (b[tag] - a[tag]) for tag in a if tag != "non_anchor_rows"}
        if "non_anchor_rows" in a:
            for p in ("head", "skirt"):
                out[p + "_rms_relative_reduction"] = (
                    1 - b["non_anchor_rows"][p]["rms_px"] / a["non_anchor_rows"][p]["rms_px"]
                )
        result["deltas"][label] = out
    known = read(E / "known/summary.json")["cases"]
    unseen = {}
    for k, case in known.items():
        unseen[k] = {}
        for yaw, v in case["views"].items():
            if yaw == "0":
                continue
            unseen[k][yaw] = dict(
                rays=v["rays"],
                reduction=1 - v["after"]["rms"] / v["before"]["rms"],
                before_rms=v["before"]["rms"],
                after_rms=v["after"]["rms"],
                before_silhouette_errors=v["before"]["silhouette_error"],
                after_silhouette_errors=v["after"]["silhouette_error"],
            )
    rates = [a["reduction"] for row in unseen.values() for a in row.values()]
    assert len(rates) == 9
    result["synthetic"] = dict(
        views=unseen,
        median=statistics.median(rates),
        minimum=min(rates),
        maximum=max(rates),
        improved=sum(x > 0 for x in rates),
    )
    studies = {}
    for label in ("turnaround", "blocked", "maps", "both", "isolated", "final"):
        a = read(E / "studies" / label / "report.json")
        s = a if label == "turnaround" else a["sections"]["skirt"]
        row = {k: s[k] for k in ("total", "measured", "rejected", "jump_rows", "blocked")}
        if "face" in a:
            row["normal_angle_deg"] = [a["face"][k]["mean"] for k in ("before", "after")]
            row["size_rms"] = [s["fit"][k + "_size_rms"] for k in ("before", "after")]
            row["checks"] = {k: v["status"] for k, v in a["proposed_checks"].items()}
            assert all(v == "pass" for v in row["checks"].values())
        if "creases" in s:
            row["creases"] = {k: s["creases"][k] for k in ("measured", "mirrored")}
        studies[label] = row
    result["studies"] = studies
    pose = read(E / "stage/motion.json")
    before = read(E / "stage/before-sample.json")
    assert len(pose) == 97 and pose["1"]["finger"] == pose["97"]["finger"]
    assert {v["pairs"] for v in pose.values()} == {13789}
    stage = read(E / "stage/stage.json")
    info = read(E / "stage/weights.json")
    assert stage["rig"]["vertices"] == info["vertices"] and stage["rig"]["bones"] == info["bones"]
    result["pose"] = dict(
        frames=len(pose),
        pairs_per_frame=pose["1"]["pairs"],
        max_hits=max(len(v["hits"]) for v in pose.values()),
        before_frame_43=len(before["43"]["hits"]),
        spot_frame_count=len(before),
        final_frame_43=len(pose["43"]["hits"]),
        max_loop_delta=max(info["movement"]["97"].values()),
        bones=info["bones"],
        vertices=info["vertices"],
        max_weight_error=info["max_weight_error"],
        max_links=info["max_links"],
        animated=stage["motion"]["animated_bones"],
    )
    if (E / "stage/film-poses.json").is_file():
        film = read(E / "stage/film-poses.json")
        assert set(film) == set(pose)
        for t in film:
            assert not film[t]["hits"] and film[t]["pairs"] == pose[t]["pairs"]
            for key in ("finger", "bounds"):
                a, b = film[t][key], pose[t][key]
                assert max(abs(x - y) for x, y in zip(flatten(a), flatten(b), strict=True)) < 1e-5
        result["pose"]["film_max_frame_ratio"] = max(i["max_frame"] for i in film.values())
        assert result["pose"]["film_max_frame_ratio"] < 1
    return result


if __name__ == "__main__":
    data = collect()
    write(DATA, data)
    print("STUDY", len(data["conditions"]), data["synthetic"]["median"], data["pose"])
