# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare plan estimates with ray queries on real hair across a saved design matrix."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, sight, stage
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.settings import resolve


def coverage(result):
    return result["poses"]["current"]["hair"]["iris_covered"]


def flat(values):
    return np.array([values[y][s]["fraction"] for y in ("-35", "0", "35") for s in ("L", "R")])


def run(source, out):
    batch = json.loads(source.read_text())
    records = []
    distances = []
    for row in batch["results"]:
        cfg = resolve(row["settings"])
        layout = Layout(cfg)
        design, change = sight.design(cfg, layout)
        assert not design["excluded"]
        truth = flat(coverage(row))
        proposed = flat(design["predicted"])
        distances.extend(abs(truth - proposed).tolist())
        data = dict(index=row["index"], original=truth.tolist(), forecast=proposed.tolist())
        if change:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            plan = Layout(change)
            option = design["option"]
            assert option["plan_id"] == plan.description()["plan_id"]
            predicted = flat(option["after"])
            assert np.all(predicted <= proposed + 0.01) and predicted.sum() < proposed.sum()
            # Only the chosen parent and procedurally dependent children move.
            assert {k for k, path in layout.paths.items() if plan.paths[k] != path} == set(
                option["updated"]
            )
            assert change["body"] == cfg["body"] and change["face"] == cfg["face"]
            stage.make(bpy.context, change)
            result = audit.inspect(bpy.context)
            actual = flat(coverage(result))
            data.update(
                leader=option["leader"],
                option=actual.tolist(),
                option_forecast=predicted.tolist(),
                errors=result["errors"],
                review=result["review"],
            )
            print(
                row["index"],
                option["leader"],
                round(truth.max(), 3),
                "->",
                round(actual.max(), 3),
                result["errors"],
                result["review"],
                flush=True,
            )
        records.append(data)
    dist = np.array(distances)
    report = dict(
        blender=bpy.app.version_string,
        source=source.name,
        angles=[-35, 0, 35],
        order=["L", "R"],
        mae=float(dist.mean()),
        max_abs=float(dist.max()),
        samples=len(distances),
        results=records,
    )
    out.write_text(json.dumps(report, indent=2) + "\n")
    print("Prediction checks", len(distances), "MAE", report["mae"], "worst", report["max_abs"])
    assert report["mae"] < 0.013 and report["max_abs"] < 0.12
    for row in records:
        if "option" in row:
            assert not row["errors"] and not row["review"], row
            assert sum(row["option"]) < sum(row["original"]), row


if __name__ == "__main__":
    run(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
