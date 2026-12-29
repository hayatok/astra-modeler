# SPDX-License-Identifier: GPL-3.0-or-later
"""Predict frontal and oblique iris coverage on deliberately difficult fringe designs.

Independent of the normal style matrix. Reference measurements use Blender
triangles and BVH queries on both eyes and the full head of hair. No body or
armature is needed for this rest-space check.
"""

import json
import random
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, coverage, sight
from astra_modeler.atelier.face import Face
from astra_modeler.atelier.geometry import Proportions
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.locks import Locks
from astra_modeler.atelier.settings import resolve
from astra_modeler.character.geometry import Frame


def variants():
    # Deliberately cross each eye with a clump of varying gauge, pitch and
    # endpoint. The seeds do not use fitted faces or the five example designs.
    rng = random.Random(185136)
    for i in range(36):
        side = 1 if i % 2 == 0 else -1
        u = rng.uniform
        x = u(11, 27)
        tip = u(114.5, 132.5)
        thick = u(2, 6)
        half = u(4, 12)
        d = u(53, 63)
        path = [
            [u(-4, 4), -23, 40, 3, 2.5],
            [side * 6, -44, 48, half * 0.92, thick],
            [side * x * 0.76, -d, 69, half * 1.1, thick],
            [side * x, -d - 2, 97, half, thick],
            [side * (x + u(-4, 4)), -d, 111, half * 0.67, thick * 0.75],
            [side * (x + u(-8, 8)), -d + 1, tip, 0, 0],
        ]
        yield resolve(
            dict(
                quality="game" if i % 4 < 2 else "studio",
                face=dict(
                    eye_level=u(-2, 2),
                    eyes=u(0.84, 1.13),
                    opening=u(0.77, 1.21),
                    tilt=u(-1, 1),
                    iris=u(0.82, 1.15),
                    spacing=u(0.92, 1.06),
                    width=u(0.92, 1.08),
                ),
                hair=dict(
                    style=("crop", "bob", "flow", "braids")[i % 4],
                    fringe=("sweep", "split", "straight")[i % 3],
                    part=u(-0.8, 0.8),
                    volume=u(0.84, 1.17),
                    rhythm=u(0.35, 1),
                ),
                locks={"Veil": path},
                lock_style={"Veil": {"zone": "fringe", "turn": u(-49, 49), "detail": i % 4}},
            )
        )


def scan(cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    frame = Frame(cfg["palette"], cfg["quality"])
    Face(frame.child("Face"), cfg["face"]).draw()
    Locks(frame.child("Hair"), cfg).style()
    warp = Proportions(cfg["body"])
    ctx = bpy.context
    pieces = {}
    for key, part in frame.pieces.items():
        if not (key.startswith("Hair.") or key.endswith(".Eye.Iris")):
            continue
        mesh = bpy.data.meshes.new(key)
        mesh.from_pydata(warp.world(part.points, "head").tolist(), [], part.faces)
        mesh.update()
        obj = bpy.data.objects.new(key, mesh)
        ctx.scene.collection.objects.link(obj)
        obj["astra_role"] = part.role
        pieces[key] = obj
    ctx.view_layer.update()
    deps = ctx.evaluated_depsgraph_get()
    surfaces = {k: audit.Surface(o, deps) for k, o in pieces.items()}
    assert not surfaces["Hair.Veil"].self_hits()
    return coverage.irises(surfaces)


def flat(record):
    return np.array([record[str(angle)][side]["fraction"] for angle in (-35, 0, 35) for side in ("L", "R")])


def main(path):
    output = []
    for i, cfg in enumerate(variants()):
        plan, edit = sight.design(cfg, Layout(cfg))
        assert not plan["excluded"]
        before = flat(scan(cfg))
        estimate = flat(plan["predicted"])
        result = dict(index=i, before=before.tolist(), forecast=estimate.tolist())
        if edit:
            after = flat(scan(edit))
            result.update(
                leader=plan["option"]["leader"],
                after=after.tolist(),
                after_forecast=flat(plan["option"]["after"]).tolist(),
            )
        print(
            i,
            round(before.max(), 3),
            round(abs(before - estimate).max(), 4),
            round(max(result.get("after", [-1.0])), 4),
            flush=True,
        )
        output.append(result)
        path.write_text(json.dumps(dict(blender=bpy.app.version_string, results=output), indent=2) + "\n")
    delta = np.array([np.subtract(e["before"], e["forecast"]) for e in output])
    changed = [e for e in output if "after" in e]
    print("MAE", abs(delta).mean(), "max", abs(delta).max(), "changed", len(changed))
    assert np.count_nonzero([e["before"] for e in output]) > 60
    assert len(changed) >= 24 and all(sum(e["after"]) < sum(e["before"]) for e in changed)
    assert abs(delta).mean() < 0.012 and abs(delta).max() < 0.095


if __name__ == "__main__":
    main(Path(sys.argv[-1]))
