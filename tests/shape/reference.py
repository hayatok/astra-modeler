# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce the alternate guide for 0.7 and audit matched artist-reference comparisons."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")


def masks(folder):
    import cv2 as cv
    import numpy as np

    sys.path.insert(0, str(ROOT))
    from astra_modeler.fit.polygon import trace

    folder.mkdir(parents=True)
    guide = load(ROOT / "examples/fit/lyra-eye-contours.json")
    project = load(ROOT / "astra_modeler/demo/character/project.json")
    dims = {r["id"]: tuple(r["crop"][2:]) for r in project["references"] if "crop" in r}
    for target in guide["targets"]:
        mask = trace(target["source"]["polygon"], dims[target["ref"]][::-1])
        filename = target["id"] + ".png"
        ok, payload = cv.imencode(".png", np.repeat(mask[:, :, None].astype(np.uint8), 3, axis=2) * 255)
        assert ok
        (folder / filename).write_bytes(payload.tobytes())
        target["source"] = {"mask": filename}
    write(folder / "guide.json", guide)


def best(report):
    options = [c for c in report["candidates"] if c["eligible"]]
    if not options:
        return report["candidates"][0]
    chosen = max(options, key=lambda c: c["comparisons"][0]["mean_gain_units"])
    assert set(chosen["checks"].values()) == {"pass"}
    assert chosen["stability"]["passes"] == chosen["stability"]["total"]
    assert not chosen["blocked"] and not chosen["reasons"]
    return chosen


def outline(candidate):
    groups = candidate["targets"]
    row = dict(selection=candidate["id"])
    for key in ("center_px", "contour_px", "iou"):
        values = {name: t[key] for name, t in groups.items() if t.get(key) is not None}
        if values:
            row[key] = values
            row["mean_" + key] = round(mean(values.values()), 6)
    if candidate["id"] != "base":
        row["loss"] = round(candidate["comparisons"][0]["max_visibility_loss"], 6)
        row["stability"] = candidate["stability"]["passes"]
        row["patch"] = candidate["patch"]
    return row


def matched(old, new):
    prior, update = (load(p / "fit.json") for p in [old, new])
    assert update["solver"] == "shape"
    for attr in ("source", "part", "frames", "backend", "limits", "blender", "stability_px"):
        assert prior[attr] == update[attr], attr
    a = prior["candidates"][0]
    b = update["candidates"][0]
    assert a["targets"].keys() == b["targets"].keys()
    assert outline(a) == outline(b)
    sha = {}
    for name in a["targets"]:
        for kind in ("mask", "valid", "model"):
            path = f"{name}.{kind}.png"
            h = a["files"][path]
            for base, folder in [(a, old), (b, new)]:
                assert (
                    h
                    == base["files"][path]
                    == hashlib.sha256((folder / "base" / path).read_bytes()).hexdigest()
                )
            sha[path] = h
    result = dict(inputs=sha, source=prior["source"], base=outline(a))
    for label, report in (("prior", prior), ("new", update)):
        value = outline(best(report))
        value["report"] = report["id"]
        value["attempts"] = {c["id"]: c["reasons"] for c in report["candidates"][1:]}
        value["blocked"] = report["candidates"][0]["blocked"]
        result[label] = value
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("masks").add_argument("folder", type=Path)
    pair = sub.add_parser("compare")
    for arg in ("old", "new", "output"):
        pair.add_argument(arg, type=Path)
    a = parser.parse_args()
    if a.action == "masks":
        masks(a.folder)
    else:
        write(a.output, matched(a.old, a.new))
