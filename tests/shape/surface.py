# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary, camera-free check on actual Blender surfaces, including hidden regions."""

import argparse
import json
import math
import sys
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
LABELS = ("base", "prior", "new")
PARTS = ("eyes", "hair")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def directed(source, target):
    """Area-weighted distance to the other triangle mesh. Three samples per face."""
    import numpy as np

    nearest = target.tree.find_nearest
    vertices = source.points[source.tris]
    weights = source.areas
    assert np.isfinite(weights).all() and weights.sum() > 0
    center = vertices.mean(axis=1)
    distances = np.zeros(len(center), dtype=float)
    for i in range(3):
        samples = 0.5 * (center + vertices[:, i])
        distances += np.fromiter((nearest(tuple(p))[3] for p in samples), float, count=len(samples))
    return float(np.average(distances / 3, weights=weights))


def self_check():
    from types import SimpleNamespace

    import numpy as np

    from astra_modeler.projection import triangle_tree

    # Two triangles with areas 1 and 2. The larger one is 0.6 units above its peer.
    triangles = np.arange(6, dtype=np.int32).reshape((2, 3))

    def pair(z):
        points = np.array([(0, 0, 0), (2, 0, 0), (0, 1, 0), (8, 0, z), (12, 0, z), (8, 1, z)], dtype=float)
        return SimpleNamespace(
            points=points, tris=triangles, tree=triangle_tree(points, triangles), areas=np.array([1, 2])
        )

    a, b = pair(0), pair(0.6)
    for x, y, expected in ((a, a, 0.0), (a, b, 0.4), (b, a, 0.4)):
        assert math.isclose(directed(x, y), expected, abs_tol=1e-6)


def surfaces(row, names):
    import bpy

    from astra_modeler.character.construct import construct
    from astra_modeler.motion import Changes
    from astra_modeler.projection import World
    from astra_modeler.studio import session

    ctx = bpy.context
    with session.temporary(ctx):
        with Changes(ctx) as txn:
            construct(ctx, txn, [row])
            txn.commit()
        world = World(ctx, paint=False)
        return {n: world.surface(row["name"] + "." + n) for n in names}


def names_for(part, locks):
    if part == "eyes":
        return [f"Face.{s}.Eye.{piece}" for s in "RL" for piece in ("Iris", "Sclera")]
    return ["Hair." + n for n in locks]


def collect(root, part, i, split, label):
    from cases import example

    from astra_modeler.spec import fingerprint

    key, origin, goal, locks = example(part, i, split)
    folder = root / key
    names = names_for(part, locks)
    (base,) = read(folder / "input/recipe.json")["character"]
    assert base == (goal if split == "stress" and i >= 12 else origin)
    truth = surfaces(goal, names)
    cache = {fingerprint(goal): [0.0] * len(names)}
    entry = {"case": key}
    for item, version in zip(LABELS, ("base", "baseline", label)):
        if item == "base":
            spec = base
            metadata = {}
        else:
            record = read(folder / version / "selection.json")
            spec = record["row"]
            metadata = {k: record[k] for k in ("selection", "report")}
            if record["selection"] == "base":
                assert spec == base
        recipe = fingerprint(spec)
        if recipe not in cache:
            actual = surfaces(spec, names)
            cache[recipe] = [
                round((directed(truth[n], actual[n]) + directed(actual[n], truth[n])) / 2, 10)
                for n in names
            ]
        entry[item] = dict(**metadata, distances=cache[recipe])
    return entry


def summary(items):
    errors = {label: [mean(row[label]["distances"]) for row in items] for label in LABELS}
    delta = [x - y for x, y in zip(errors["prior"], errors["new"])]
    return dict(
        n=len(items),
        mean=[round(mean(v), 10) for v in errors.values()],
        median=[round(median(v), 10) for v in errors.values()],
        lower=sum(d > 1e-5 for d in delta),
        higher=sum(d < -1e-5 for d in delta),
        tied=sum(abs(d) <= 1e-5 for d in delta),
    )


def summarize(groups, split):
    if split == "stress":
        return {
            k: dict(
                rough=summary(rows[:12]), rough_null=summary(rows[12:18]), exact_null=summary(rows[18:])
            )
            for k, rows in groups.items()
        }
    return {k: summary(rows) for k, rows in groups.items()}


def verify(folder):
    import cases
    import stress

    for name, split in (("paired", "test"), ("stress", "stress")):
        report = read(folder / f"surface-{name}.json")
        original = read(folder / f"{name}.json")["cases"]
        groups = report["cases"]
        assert report["seed"] == (stress.SEED if split == "stress" else cases.SEEDS["test"])
        assert report["summary"] == summarize(groups, split)
        assert set(groups) == set(PARTS)
        for part, rows in groups.items():
            assert len(rows) == 24
            for i, (row, comparison) in enumerate(zip(rows, original[part], strict=True)):
                assert row["case"] == comparison["case"] == f"{part}{i + 1:02}"
                locks = cases.example(part, i, "test")[3]  # Same lock names for both seeds.
                for label in LABELS:
                    details = row[label]
                    values = details["distances"]
                    assert len(values) == len(names_for(part, locks))
                    assert all(math.isfinite(v) and 0 <= v < 2 for v in values)
                    if label == "base":
                        if i >= 12 and split == "stress":
                            assert max(values) == 0
                        else:
                            assert max(values) > 0
                    else:
                        assert all(details[k] == comparison[label][k] for k in ("report", "selection"))
                        if details["selection"] == "base":
                            assert values == row["base"]["distances"]
    print("Checked direct 3D surface summaries and selected reports")


def main():
    import bpy

    sys.path[:0] = [str(HERE), str(HERE.parents[1])]
    import cases
    import stress

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("split", choices=("pilot", "test", "stress"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--label", default="shape")
    parser.add_argument("--count", type=int, default=24)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    assert __debug__ and not args.output.exists()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    self_check()
    cases.SEEDS["stress"] = stress.SEED
    groups = {k: [] for k in PARTS}
    for i in range(args.count):
        for part in PARTS:
            row = collect(args.root, part, i, args.split, args.label)
            groups[part].append(row)
            print("SURFACE", row["case"], flush=True)
    stats = summarize(groups, args.split)
    data = dict(seed=cases.SEEDS[args.split], cases=groups, summary=stats)
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")
    print("SURFACE COMPLETE", stats)


if __name__ == "__main__":
    main()
