# SPDX-License-Identifier: GPL-3.0-or-later
"""Make and audit additional cases, including exact and disturbed null controls."""

import argparse
import json
import random
import shutil
import sys
from pathlib import Path
from statistics import mean

SEED = 612167
PARTS = ("eyes", "hair")


def data(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, obj, *, replace=False):
    with path.open("w" if replace else "x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def produce(root, held):
    import bpy

    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    import cases
    import project

    bpy.ops.wm.read_factory_settings(use_empty=True)
    split = "stress"
    cases.SEEDS[split] = SEED
    for i in range(24):
        for part in PARTS:
            name, _, truth, _ = cases.example(part, i, split)
            case = root / name
            if not held:
                project.drawings(root, part, i, split)
                # The recipe itself is the input when an artist has already matched the drawing.
                if i >= 12:
                    save(case / "input/recipe.json", dict(character=[truth]), replace=True)
            else:
                if i >= 12:
                    assert data(case / "input/recipe.json") == dict(character=[truth])
                project.reserved(root, part, i, split, ["baseline", "shape"])
                if i >= 12:
                    shutil.copyfile(case / "goal.npz", case / "base.npz")


def roughen(root):
    import cv2 as cv
    import numpy as np

    cv.setNumThreads(1)
    rng = random.Random(SEED)
    for i in range(18):
        for part in PARTS:
            case = root / f"{part}{i + 1:02}"
            source = case / "input"
            if (case / "disturbance.json").exists() or any(source.glob("*.pending.png")):
                raise FileExistsError(case)
            guide = data(source / "guide.json")
            project = data(source / "project.json")
            changes = {}
            for ref in project["references"]:
                name = ref["id"]
                dx, dy = rng.choice([-1, 1]), rng.choice([-1, 1])
                records = {}
                composite = None
                for t in guide["targets"]:
                    if t["ref"] != name:
                        continue
                    mask = source / t["source"]["mask"]
                    image = cv.imdecode(np.frombuffer(mask.read_bytes(), np.uint8), cv.IMREAD_GRAYSCALE)
                    h, w = image.shape
                    low = cv.resize(image / 255.0, (w // 3, h // 3), interpolation=cv.INTER_AREA)
                    high = cv.resize(low, (w, h), interpolation=cv.INTER_LINEAR)
                    shifted = cv.warpAffine(high, np.float32([[1, 0, dx], [0, 1, dy]]), (w, h))
                    threshold = rng.choice([0.32, 0.5, 0.68])
                    result = (shifted >= threshold).astype(np.uint8) * 255
                    records[t["id"]] = dict(
                        threshold=threshold, pixels=int(np.count_nonzero(image != result))
                    )
                    composite = result if composite is None else composite | result
                    ok, payload = cv.imencode(".png", result)
                    assert ok
                    mask.with_suffix(".pending.png").write_bytes(payload.tobytes())
                ok, payload = cv.imencode(".png", composite)
                assert ok
                (source / ref["image"]).with_suffix(".pending.png").write_bytes(payload.tobytes())
                changes[name] = dict(dx=dx, dy=dy, regions=records)
            save(case / "disturbance.json", changes)
            for p in source.glob("*.pending.png"):
                p.replace(p.with_name(p.name.replace(".pending.png", ".png")))
    print("Disturbed 36 inputs")


def summarize(groups):
    output = {}
    for part, items in groups.items():
        assert [e["case"] for e in items] == [f"{part}{i + 1:02}" for i in range(24)]
        assert all(e["base"]["error"] == 0 for e in items[12:])
        rows = {}
        for label, subset in (
            ("rough", items[:12]),
            ("rough_null", items[12:18]),
            ("exact_null", items[18:]),
        ):
            stats = dict(n=len(subset))
            for version in ("base", "prior", "new"):
                errors = [e[version]["error"] for e in subset]
                costs = [round(x - e["base"]["error"], 6) for e, x in zip(subset, errors)]
                stats[version] = dict(
                    mean=round(mean(errors), 5),
                    improved=sum(d < -0.05 for d in costs),
                    harmed=sum(d > 0.05 for d in costs),
                    harmed_half=sum(d > 0.5 for d in costs),
                    held=sum(e[version].get("selection", "base") == "base" for e in subset),
                    max_harm=max(0.0, max(costs)),
                )
            delta = [round(e["new"]["error"] - e["prior"]["error"], 6) for e in subset]
            stats["wins"] = sum(v < -0.05 for v in delta)
            stats["losses"] = sum(v > 0.05 for v in delta)
            rows[label] = stats
        output[part] = rows
    return output


def calculate(root):
    from score import measure

    groups = {}
    for part in PARTS:
        rows = []
        for i in range(24):
            case = root / f"{part}{i + 1:02}"
            disturbed = i < 18
            assert (case / "disturbance.json").exists() == disturbed
            row = dict(case=case.name, disturbed=disturbed)
            for key, label in (("base", "base"), ("prior", "baseline"), ("new", "shape")):
                item = measure(case, label)
                row[key] = {k: item[k] for k in ("error", "selection", "report", "blocked") if k in item}
            rows.append(row)
        groups[part] = rows
    return dict(summary=summarize(groups), cases=groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("action", choices=["generate", "roughen", "held", "audit"])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    if args.action in ("generate", "held"):
        produce(args.root, args.action == "held")
    elif args.action == "roughen":
        roughen(args.root)
    else:
        if not args.output:
            parser.error("Choose an --output file")
        report = calculate(args.root)
        save(args.output, report)
        print(json.dumps(report["summary"], indent=2))
