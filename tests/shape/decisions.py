# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay all proposal gates before looking at the independently projected images."""
# ruff: noqa: E402

import argparse
import gzip
import json
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cases
import reference
import stress

from astra_modeler.fit import decision
from astra_modeler.spec import fingerprint
from astra_modeler.studio import options

DEFAULT = ROOT / "results/v8"
NAME = "proposals.json.gz"


def check_case(report, baseline, source, part, kind):
    """Compare stored checksums, recompute all candidate decisions and choose by training gain."""
    assert report["id"] == fingerprint({k: v for k, v in report.items() if k != "id"})
    assert report["source"] == fingerprint(source)
    assert report["part"] == part
    assert report["backend"]["name"] == "opencv" and report["stability_px"] == 1
    assert (report.get("solver") == "shape") == (kind in {"shape", "blur"})
    for field in (
        "guide",
        "source",
        "part",
        "backend",
        "frames",
        "limits",
        "stability_px",
        "blender",
        "targets",
    ):
        assert report[field] == baseline[field], (report["id"], kind, field)
    targets = report["targets"]
    base = report["candidates"][0]
    assert base["id"] == "base" and not base["eligible"]
    for t in targets:
        for suffix in ("mask", "valid", "model"):
            name = t["id"] + "." + suffix + ".png"
            assert base["files"][name] == baseline["candidates"][0]["files"][name]
    guide = SimpleNamespace(**report)
    earlier = {}
    for candidate in report["candidates"]:
        assert candidate["id"] not in earlier
        assert candidate["blocked"] == decision.blocked(
            guide, candidate["targets"], dict(checks=candidate["checks"])
        )
        recipe = source
        if candidate is not base:
            recipe = options.proposed(source, part, candidate["patch"])
            parent = earlier[candidate["comparisons"][-1]["against"]]
            assert parent is base or parent["eligible"]
            rebuilt = deepcopy(candidate)
            for key in ("stability", "rig_delta", "eligible", "comparisons", "reasons"):
                rebuilt.pop(key, None)
            decision.evaluate(guide, base, parent, rebuilt)
            assert rebuilt == candidate, (report["id"], kind, candidate["id"])
        assert fingerprint(recipe) == candidate["recipe_id"]
        earlier[candidate["id"]] = candidate
    selected = reference.best(report)
    return selected


def group(name, split, studies, folder):
    """Bind each selected candidate to the matching public record."""
    primary = reference.load(folder / (name + ".json"))["cases"]
    extended = extra = None
    if name == "paired":
        extended = reference.load(folder / "secondary.json")["extended"]
        extra = reference.load(folder / "ablation.json")["cases"]
    assert set(studies) == {d["case"] for rows in primary.values() for d in rows}
    tested = 0
    items = 0
    for part, rows in primary.items():
        for index, row in enumerate(rows):
            key, start, truth, _ = cases.example(part, index, split)
            assert key == row["case"]
            if name == "stress" and index >= 12:
                start = truth
            matches = {"baseline": row["prior"], "shape": row["new"]}
            if name == "paired":
                matches.update(extended=extended[key], blur=extra[part][index]["prior"])
            assert set(studies[key]) == set(matches)
            for k, target in matches.items():
                report = studies[key][k]
                choice = check_case(report, studies[key]["baseline"], start, part, k)
                candidates = report["candidates"]
                assert target["selection"] == choice["id"] and target["report"] == report["id"]
                assert target["blocked"] == candidates[0]["blocked"]
                if "attempts" in target:
                    assert target["stop"] == report["stop"]
                    assert target["attempts"] == len(candidates) - 1
                    assert target["pass_count"] == sum(c["eligible"] for c in candidates)
                    loss = (
                        choice["comparisons"][0]["max_visibility_loss"]
                        if choice is not candidates[0]
                        else 0
                    )
                    assert target["exposure_loss"] == loss
                tested += len(candidates) - 1
                items += 1
    print(name, items, "reports and", tested, "candidate decisions match")


def verify(folder=DEFAULT):
    if not __debug__:
        raise RuntimeError("Replaying results requires assertions")
    with gzip.open(folder / NAME, "rt", encoding="utf-8") as f:
        data = json.load(f)
    assert set(data) == {"paired", "stress"}
    try:
        cases.SEEDS["stress"] = stress.SEED
        for n, split in [("paired", "test"), ("stress", "stress")]:
            group(n, split, data[n], folder)
    finally:
        cases.SEEDS.pop("stress", None)


def pack(first, second, alternate, folder):
    groups = {}
    for n, root, labels in (
        ("paired", first, ("baseline", "shape", "extended", "blur")),
        ("stress", second, ("baseline", "shape")),
    ):
        records = {}
        for part in stress.PARTS:
            for i in range(1, 25):
                name = f"{part}{i:02}"
                versions = {}
                for k in labels:
                    directory = (alternate if k == "blur" else root) / name / k
                    d = reference.load(directory / "study/fit.json")
                    choice = reference.best(d)
                    selected = reference.load(directory / "selection.json")
                    assert d["id"] == selected["report"] and choice["id"] == selected["selection"]
                    assert choice["recipe_id"] == fingerprint(selected["row"])
                    versions[k] = d
                records[name] = versions
        groups[n] = records
    with (folder / NAME).open("xb") as f, gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as g:
        g.write(json.dumps(groups, separators=(",", ":"), allow_nan=False).encode("ascii"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pack", type=Path, nargs=3, metavar=("TEST", "STRESS", "CONTROL"))
    p.add_argument("--folder", type=Path, default=DEFAULT)
    args = p.parse_args()
    if args.pack:
        pack(*args.pack, args.folder)
    verify(args.folder)
