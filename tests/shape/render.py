# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary validation with real Cycles cel renders. Render all cases, including abstentions."""
# ruff: noqa: E402

import argparse
import json
import shutil
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from cases import HOLDOUT, example

from astra_modeler.character.construct import construct
from astra_modeler.motion import Changes
from astra_modeler.projection import basis
from astra_modeler.spec import digest, fingerprint
from astra_modeler.studio import optics, session
from astra_modeler.surface import stage

C = bpy.context
KEY = (-0.49, -0.69, 0.54)
REVERSED = (0.49, -0.69, 0.54)


def shots(row, light, angles, *, center=(0.0, -0.035, 0.084), span=1.60, size=640, samples=8):
    """World-space angles; no view-dependent re-centering or separate exposure adjustment."""
    with session.temporary(C):
        with Changes(C) as txn:
            construct(C, txn, [row])
            txn.commit()
        scene, _ = stage.make(C, row["name"], samples=samples, style="cel", light=light)
        scene.render.use_persistent_data = True
        for path, (yaw, pitch, roll) in angles:
            right, up, eye = basis(dict(yaw=yaw, pitch=pitch, roll=roll))
            axes = np.stack([right, -eye, up], axis=1)
            optics.place(scene, scene.camera, np.asarray(center), span, axes, size)
            C.view_layer.update()
            pending = path.with_suffix(".pending.png")
            scene.render.filepath = str(pending)
            if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                raise RuntimeError("Render failed")
            pending.replace(path)


def draw(folder, variants, angles=HOLDOUT, **kw):
    folder.mkdir(parents=True, exist_ok=True)
    known = {}
    for label, (row, light) in variants.items():
        code = fingerprint([row, light, angles, kw])
        key = folder / (label + ".json")
        items = [(folder / f"{label}-{i}.png", view) for i, view in enumerate(angles)]
        files = [p for p, _ in items]
        if key.is_file():
            data = json.loads(key.read_text(encoding="utf-8"))
            assert data["code"] == code and [digest(p) for p in files] == data["hashes"]
        else:
            if code in known:
                for src, dst in zip(known[code], files):
                    shutil.copyfile(src, dst)
            else:
                shots(row, light, items, **kw)
            data = dict(code=code, hashes=[digest(p) for p in files], blender=bpy.app.version_string)
            key.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        known[code] = files
        print("SHOT", folder.name, label, flush=True)


def render_case(root, out, split, labels, part, i):
    case, base, goal, _ = example(part, i, split)
    rows = {"base": base, "goal": goal}
    variants = {}
    for label in labels:
        source = "baseline" if label == "lighting" else label
        if source not in rows:
            path = root / case / source / "selection.json"
            rows[source] = json.loads(path.read_text(encoding="utf-8"))["row"]
        variants[label] = rows[source], REVERSED if label == "lighting" else KEY
    draw(out / case, variants)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("split", choices=["test", "pilot"])
    parser.add_argument("--labels", nargs="+", default=["base", "goal", "baseline", "shape", "lighting"])
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--count", type=int, default=24)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    assert all(s.isidentifier() for s in args.labels)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for index in range(args.start - 1, args.count):
        for part in ("eyes", "hair"):
            render_case(args.root, args.out.resolve(), args.split, args.labels, part, index)
