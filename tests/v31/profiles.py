# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the selected Blender meshes against visible edges of the original reference."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.observe import dump
from astra_modeler.registration import reference_arrays
from astra_modeler.spec import Project
from astra_modeler.surface.sections import _run


def section(mesh, heights):
    verts = np.empty((len(mesh.data.vertices), 3), np.float32)
    mesh.data.vertices.foreach_get("co", verts.ravel())
    mat = np.array(mesh.matrix_world)
    points = verts @ mat[:3, :3].T + mat[:3, 3]
    edges = np.empty((len(mesh.data.edges), 2), np.int32)
    mesh.data.edges.foreach_get("vertices", edges.ravel())
    p, q = points[edges[:, 0]], points[edges[:, 1]]
    want = np.abs(p[:, 2] - q[:, 2]) > 1.0e-9
    p, q = p[want], q[want]
    lo = np.minimum(p[:, 2], q[:, 2])
    hi = np.maximum(p[:, 2], q[:, 2])
    slope = (q[:, :2] - p[:, :2]) / (q[:, 2:] - p[:, 2:])
    intercept = p[:, :2] - p[:, 2:] * slope
    out = []
    for z in heights:
        use = (lo <= z) & (hi >= z)
        x = intercept[use] + slope[use] * z
        out.append(np.stack((x.min(0), x.max(0)), 1))
    return 200 + 100 * np.array(out)


def score(a, b):
    d = a - b
    return dict(
        rms=float(np.mean(d**2) ** 0.5),
        mae=float(np.abs(d).mean()),
        p95=float(np.percentile(abs(d), 95)),
        mean=float(np.mean(d)),
        count=int(d.size),
    )


def metrics(blend, images, controls):
    bpy.ops.wm.open_mainfile(filepath=str(Path(blend).resolve()), load_ui=False, use_scripts=False)
    mats = {"head": "Lyra.Face.Head", "skirt": "Lyra.Skirt.Shell"}
    results = {}
    for key, rows in [("head", np.arange(126, 155)), ("skirt", np.arange(430, 570))]:
        observed = section(bpy.data.objects[mats[key]], (1002.0 - rows - 0.5) / 100.0)
        if key == "head":
            b = np.array([np.flatnonzero(images["side"][y])[0] for y in rows])
            a = observed[:, 1, 0]
            metrics = dict(profile=score(a, b))
            # Also measure after removing a single global horizontal translation.
            metrics["shape"] = score(a - (a - b).mean(), b)
        else:
            b = np.array([[_run(images[v][y], 200, 1) for v in ("front", "side")] for y in rows], float)
            assert np.all(np.isfinite(b)) and np.max(np.abs(np.diff(b, axis=0))) < 6
            a = observed
            metrics = dict(
                left_right=score(a[:, 0], b[:, 0]),
                near_far=score(a[:, 1], b[:, 1]),
                combined=score(a, b),
                width_depth=score(np.diff(a, axis=2), np.diff(b, axis=2)),
            )
        mask = ~np.isin(rows, controls[key])
        metrics["unused"] = score(a[mask], b[mask])
        metrics["anchors"] = score(a[~mask], b[~mask])
        results[key] = dict(
            rows=rows.tolist(),
            target=b.tolist(),
            observed=a.tolist(),
            metrics=metrics,
            control_rows=controls[key],
        )
        print(key, " ".join(f"{k} {v['rms']:.3f}" for k, v in metrics.items()), flush=True)
    return results


def main(target, paths):
    p = Project.load(ROOT / "examples/v3/project.json")
    masks = {r["id"]: reference_arrays(p, r)[1].copy() for r in p.refs[:2]}
    import json

    guide = json.loads((ROOT / "examples/v31/anchored.json").read_text())
    controls = {
        "head": [int(112 - 100 * z) for z in guide["face"]["anchors"]["heights"]],
        "skirt": [int(1002 - 100 * z) for z in guide["sections"][0]["anchors"]["heights"]],
    }
    data = {}
    for row in paths:
        name, file = row.split("=", 1)
        print("MEASURE", name, flush=True)
        data[name] = metrics(file, masks, controls)
    dump(Path(target), data)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    main(args[0], args[1:])
