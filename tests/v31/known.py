# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground truth with a known head. Fit only a front map, ray cast three unused directions."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.character.construct import layout
from astra_modeler.images import png
from astra_modeler.observe import dump, fresh
from astra_modeler.spec import Project
from astra_modeler.surface import integrate, portrait


def make_map(folder, truth):
    step = 0.0025
    x, z = np.meshgrid(np.arange(-180, 181) * step, (260 - np.arange(441)) * step)
    skin = portrait._sculpt(truth)
    depth = -skin.surface(x, z)
    colors = integrate.gradients(depth, step)
    valid = (abs(x) < 0.982 * skin.dims(z)[0]) & (z > -0.430) & (z < 0.615)
    texture = np.rint((colors + 1) * 127.5).astype(np.uint8)
    texture[~valid] = 0
    png(folder / "field.png", texture)
    p = Project(dict(references=[dict(id="known", view="front", image="field.png", kind="normal")]), folder)
    guide = dict(
        id="known",
        resolution=9,
        amount=0.88,
        axis=180.5,
        scale=400,
        rows=[[-0.432, 433.3], [0.616, 14.1]],
        limit=0.041,
        polish=2,
        radius=0.06,
    )
    return p, guide


def head(spec):
    part = layout(dict(name="Test", part="face", quality="studio", face=spec)).pieces["Face.Head"]
    return BVHTree.FromPolygons(part.points.tolist(), part.faces)


def depths(tree, angle):
    a = np.radians(angle)
    camera = np.array([np.sin(a), -np.cos(a), 0.0])
    across = np.array([np.cos(a), np.sin(a), 0.0])
    u, v = np.meshgrid(np.linspace(-0.53, 0.53, 146), np.linspace(-0.391, 0.19, 110))
    coords = u.ravel()[:, None] * across + v.ravel()[:, None] * [0, 0, 1] + 1.6 * camera
    values = []
    direction = (-camera).tolist()
    for xyz in coords.tolist():
        hit = tree.ray_cast(xyz, direction)[3]
        values.append(hit if hit is not None else np.nan)
    return np.asarray(values).reshape(u.shape)


def evaluate(folder, truth):
    p, cfg = make_map(folder, truth)
    correction, stats = portrait.fit(p, cfg, {}, folder)
    before, after, goal = head({}), head(dict(normal_fit=correction)), head(truth)
    result = dict(truth=truth, fit=stats, settings=cfg, views={})
    for yaw in [0, 35, 65, 85]:
        a, b, t = [depths(tree, yaw) for tree in (before, after, goal)]
        mask = np.isfinite(a) & np.isfinite(b) & np.isfinite(t)

        def metrics(arr):
            d = arr[mask] - t[mask]
            return dict(
                rms=float(np.mean(d * d) ** 0.5),
                mae=float(abs(d).mean()),
                p95=float(np.quantile(abs(d), 0.95)),
                silhouette_error=int(np.count_nonzero(np.isfinite(arr) != np.isfinite(t))),
            )

        info = dict(before=metrics(a), after=metrics(b), rays=int(mask.sum()))
        result["views"][str(yaw)] = info
        print(
            "MESH",
            truth["nose"],
            yaw,
            info["rays"],
            round(info["before"]["rms"], 6),
            round(info["after"]["rms"], 6),
            flush=True,
        )
    dump(folder / "results.json", result)
    return result


def main(out):
    with fresh(out) as dest:
        summary = dict(blender=bpy.app.version_string, cases={})
        for label, truth in [
            ("low", dict(nose=0.60, smile=0.16)),
            ("high", dict(nose=1.44, smile=1.0)),
            ("mixed", dict(nose=0.71, smile=-0.56, mouth_height=-0.018, lip=1.125)),
        ]:
            folder = dest / label
            folder.mkdir()
            info = evaluate(folder, truth)
            summary["cases"][label] = info
        dump(dest / "summary.json", summary)


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
