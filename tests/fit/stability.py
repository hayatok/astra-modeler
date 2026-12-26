# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline stress test, not an approval rule. Shift original masks by one pixel per reference.

Usage: python tests/fit/stability.py path/to/fit-output > stability.json
"""

import json
import sys
from copy import deepcopy
from itertools import product
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import decision
from astra_modeler.fit.measure import measure
from astra_modeler.fit.worker import OpenCV
from astra_modeler.spec import digest, fingerprint, identifier, read

CV = OpenCV(cv2)
OFFSETS = list(product((-1, 0, 1), repeat=2))


def load(root, item, name, suffix):
    filename = identifier(name) + "." + suffix + ".png"
    path = root / identifier(item["id"]) / filename
    if digest(path) != item["files"][filename]:
        raise ValueError("Modified image")
    return cv2.imdecode(np.frombuffer(path.read_bytes(), dtype=np.uint8), cv2.IMREAD_GRAYSCALE) > 127


def translate(mask, step):
    dx, dy = step
    matrix = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(mask.astype(np.uint8), matrix, mask.shape[::-1], flags=cv2.INTER_NEAREST).astype(
        bool
    )


def stress(root):
    data = read(root / "fit.json")
    if data["id"] != fingerprint({k: v for k, v in data.items() if k != "id"}):
        raise ValueError("Modified report")
    if data["mode"] != "suggest" or len(data["frames"]) > 3:
        raise ValueError("Use a suggestion run with 1-3 reference views")
    guide = SimpleNamespace(**data)
    base = data["candidates"][0]
    probes = [c for c in data["candidates"][1:] if c["id"].startswith("r1-")]
    if not probes:
        raise ValueError("No first-round trials")
    cache = {}
    for t in guide.targets:
        name = t["id"]
        target = load(root, base, name, "mask")
        valid = load(root, base, name, "valid")
        for item in [base, *probes]:
            model = load(root, item, name, "model")
            for step in OFFSETS:
                # Fixed ROI. Drop invalid contributions on BOTH sides of each translation.
                domain = valid & translate(valid, step)
                s = measure(translate(target, step) & domain, model & domain, domain, t, CV)
                if "iris_occluded" in item["targets"][name]["issues"]:
                    s["status"] = "unmeasurable"
                cache[item["id"], name, step] = s
    outcomes = {p["id"]: dict(nominal=p["eligible"], passes=0, total=0, reasons={}) for p in probes}
    for combo in product(OFFSETS, repeat=len(guide.frames)):
        steps = dict(zip(guide.frames, combo))
        ref = deepcopy(base)
        for item in [ref, *map(deepcopy, probes)]:
            item["targets"] = {t["id"]: cache[item["id"], t["id"], steps[t["ref"]]] for t in guide.targets}
            item["blocked"] = decision.blocked(guide, item["targets"], dict(checks=item["checks"]))
            if item is not ref:
                decision.evaluate(guide, ref, ref, item)
                stats = outcomes[item["id"]]
                if all(c == (0, 0) for c in combo):
                    assert item["eligible"] == stats["nominal"]
                stats["total"] += 1
                stats["passes"] += int(item["eligible"])
                for reason in item["reasons"]:
                    stats["reasons"][reason] = stats["reasons"].get(reason, 0) + 1
    return dict(
        report=guide.id, backend=cv2.__version__, shift_px=1, views=list(guide.frames), results=outcomes
    )


if __name__ == "__main__":
    print(json.dumps(stress(Path(sys.argv[1])), indent=2))
