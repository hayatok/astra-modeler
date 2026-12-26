# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired segmentation experiment with known mesh labels. Not an illustration accuracy claim.

ASTRA_TEST_CV_PYTHON=/absolute/path/to/python blender -b --factory-startup --disable-autoexec \
  --python-exit-code 1 -P tests/fit/segmentation.py -- new_output_dir
"""

import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.character.construct import construct
from astra_modeler.fit.backend import Backend
from astra_modeler.fit.capture import bw, project_view
from astra_modeler.fit.measure import interior
from astra_modeler.images import png
from astra_modeler.motion import Changes
from astra_modeler.observe import dump, fresh
from astra_modeler.spec import read
from astra_modeler.studio.session import temporary

ANGLES = ((-45, 0), (-22, 10), (0, 0), (22, 10), (45, 0))
SEEDS = (7, 29, 83)
SIDE = 384
N = 12


def compare(backend, rgb, truth):
    # Oracle clicks are available to both arms. The same foreground samples
    # define the sRGB palette. The GrabCut arm also uses fixed background seeds.
    fg = np.argwhere(interior(interior(truth)))
    bg = np.argwhere(interior(interior(~truth)))
    specs = []
    arrays = {}
    probes = []
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        a, b = (arr[rng.choice(len(arr), size=N, replace=False)][:, ::-1].tolist() for arr in (fg, bg))
        probes.append(a + b)
        for kind in ("swatches", "grabcut"):
            i = len(specs)
            source = dict(samples=a, radius=34, close=1, largest=False)
            if kind == "grabcut":
                source["grabcut"] = dict(foreground=a, background=b, iterations=3)
            specs.append(
                dict(
                    id=str(i),
                    goal="contour",
                    roi=[0, 0, SIDE, SIDE],
                    min_pixels=8,
                    tolerance=2,
                    source=source,
                )
            )
            arrays.update({f"model{i}": truth, f"rgb{i}": rgb, f"valid{i}": np.ones_like(truth)})
    _, segments = backend.run(specs, arrays)
    # Exclude all seed pixels from both IoUs. Keep the observations paired.
    results = []
    for i, seed in enumerate(SEEDS):
        valid = np.ones_like(truth)
        xs, ys = np.asarray(probes[i]).T
        valid[ys, xs] = False
        result = dict(seed=seed)
        for j, kind in enumerate(("swatches", "grabcut")):
            est = segments[f"target{i * 2 + j}"]
            result[kind] = round(float((est & truth & valid).sum() / ((est | truth) & valid).sum()), 6)
        results.append(result)
    return results, segments


def main(out):
    ctx = bpy.context
    backend = Backend("opencv", os.environ["ASTRA_TEST_CV_PYTHON"])
    data = []
    for key in ("courier", "frost", "dawn"):
        row = read(ROOT / "astra_modeler/demo/character" / (key + ".json"))["character"][0]
        with temporary(ctx):
            with Changes(ctx) as txn:
                construct(ctx, txn, [row])
                txn.commit()
            world = World(ctx)
            mask = np.array([False] + [n.startswith(row["name"] + ".Hair.") for n in world.scene.names])
            for yaw, pitch in ANGLES:
                _, ids, rgb = project_view(
                    world,
                    dict(
                        width=SIDE,
                        height=SIDE,
                        center=[0, 0, 8.96],
                        scale=225,
                        view=dict(yaw=yaw, pitch=pitch),
                    ),
                )
                truth = mask[ids]
                assert 0.03 < truth.mean() < 0.97
                results, segments = compare(backend, rgb, truth)
                data.append(dict(character=key, yaw=yaw, pitch=pitch, results=results))
                if not yaw:
                    png(out / (key + ".png"), rgb)
                    bw(out / (key + ".truth.png"), truth)
                    for i, method in enumerate(("swatches", "grabcut")):
                        bw(out / (key + "." + method + ".png"), segments["target" + str(i)])
    pairs = np.array([[s["swatches"], s["grabcut"]] for d in data for s in d["results"]])
    stats = dict(
        pairs=len(pairs),
        medians=np.median(pairs, axis=0).tolist(),
        wins=int(np.sum(pairs[:, 1] > pairs[:, 0])),
        losses=int(np.sum(pairs[:, 1] < pairs[:, 0])),
        median_delta=float(np.median(pairs[:, 1] - pairs[:, 0])),
    )
    dump(
        out / "study.json",
        dict(
            blender=bpy.app.version_string,
            backend=backend.info,
            settings=dict(
                size=SIDE,
                clicks_per_class=N,
                oracle=True,
                exclude_clicks=True,
                methods=["swatches", "grabcut"],
            ),
            stats=stats,
            views=data,
        ),
    )
    print(json.dumps(stats))


if __name__ == "__main__":
    from astra_modeler.projection import World

    with fresh(Path(sys.argv[-1])) as out:
        main(out)
