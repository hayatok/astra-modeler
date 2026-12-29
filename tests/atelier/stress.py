# SPDX-License-Identifier: GPL-3.0-or-later
"""Check 300 dimension and posture combinations with the actual armature modifier.

Usage: blender -b --factory-startup -P tests/atelier/stress.py -- result.json
"""

import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.atelier import audit, body, joints, pose
from astra_modeler.atelier.geometry import Proportions
from astra_modeler.atelier.rig import Plan
from astra_modeler.atelier.settings import LIMITS, resolve
from astra_modeler.character.construct import _new_mesh
from astra_modeler.character.geometry import Frame
from astra_modeler.surface.rig import bind
from astra_modeler.surface.stage import _group


def configs(n=120):
    rng = random.Random(1682994)
    controls = {k: v for k, v in LIMITS["body"].items() if k != "slope_offset"}
    original = {k: v for k, v in controls.items() if not k.endswith("_offset")}
    for t in (1, 2):
        yield {k: row[t] for k, row in original.items()}
    for k, row in original.items():
        for a in row[1:]:
            yield {k: a}
    for i in range(n):
        yield {
            k: float(round(rng.uniform(low, high), 4)) if i < n * 0.75 else rng.choice([low, high])
            for k, (d, low, high) in original.items()
        }

    # Repeatable posture stress, apart from the 162 baseline shapes.
    for t in (1, 2):
        yield {k: row[t] for k, row in controls.items()}
    for k, row in controls.items():
        if k.endswith("_offset"):
            for a in row[1:]:
                yield {k: a}
    for i in range(90):
        yield {
            k: float(round(rng.uniform(low, high), 4)) if i < 60 else rng.choice([low, high])
            for k, (d, low, high) in controls.items()
        }

    # Preserve the earlier 260 seed cases, then deliberately vary shoulder
    # inclination at both limits with non-neutral limbs and postures.
    for t in (1, 2):
        for i in range(20):
            yield {
                **{k: rng.choice([low, high]) for k, (_, low, high) in controls.items()},
                "slope_offset": LIMITS["body"]["slope_offset"][t],
            }


def test(cfg):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = bpy.context
    frame = Frame(cfg["palette"], cfg["quality"])
    cage = body.Cage(cfg).finish(frame)
    cage.fingertips(frame)
    assert sum(k.startswith("Hand.") for k in frame.pieces) == 10
    w = Proportions(cfg["body"])
    name = "Body.Skin"
    coordinates = {}
    objects = {}
    for k, m in frame.pieces.items():
        coordinates[k] = m.points
        m.points = w.world(m.points, "skin", cage.arms) if k == name else w.world(m.points, "arm")
        objects[k] = bpy.data.objects.new(
            k, _new_mesh(k, m, np.zeros(3), SimpleNamespace(meshes=[]), frame)
        )
        ctx.scene.collection.objects.link(objects[k])
    local = coordinates[name]
    f = SimpleNamespace(
        cfg=cfg,
        space=w,
        cage=cage,
        frame=frame,
        local=coordinates,
        locks=SimpleNamespace(clumps={}, layout=SimpleNamespace(records={})),
    )
    plan = Plan(f)
    obj = objects[name]
    rig, _ = bind(ctx, frame, plan, objects, _group(ctx.scene, "Rig"))
    rig["atelier_rig"] = True
    for part in objects.values():
        for modifier in part.modifiers:
            if modifier.type == "ARMATURE":
                modifier.use_deform_preserve_volume = False
    check = audit.connectivity(obj.data)
    assert (
        check["components"] == 1
        and check["bad_edges"] == check["bad_vertices"] == 0
        and check["euler"] == 2
    )
    result = {}
    sections = {}
    rest = frame.pieces[name].points
    for p in pose.POSES:
        pose.set_pose(rig, p)
        ctx.view_layer.update()
        s = audit.Surface(obj, ctx.evaluated_depsgraph_get())
        for k, part in objects.items():
            if k != name:
                nail = audit.Surface(part, ctx.evaluated_depsgraph_get())
                assert not nail.zero and s.tree.overlap(nail.tree), (k, p, "Nail detached")
        row = sections[p] = joints.measure(rest, s.xyz, cage.section_indices)
        if len(row) != 4 or min(row.values()) < 0.8 or max(row.values()) > 1.25:
            result[p + ".pinch"] = row
        hits = s.self_hits()
        if hits:
            result[p] = dict(
                hits=len(hits), loc=[local[s.tris[a]].mean(0).round(1).tolist() for a, b in hits[:3]]
            )
    return result, sections


def main(output, begin=0, end=300):
    out = []
    for i, base in enumerate(configs()):
        if not int(begin) <= i < int(end):
            continue
        cfg = resolve(dict(body=base, hair=dict(style="crop"), outfit=dict(style="training")))
        x, sections = test(cfg)
        out.append(dict(body=base, issues=x, section_area_ratio=sections, i=i))
        if x:
            print(i, x, flush=True)
        elif i % 10 == 0:
            print("Done", i, flush=True)
        Path(output).write_text(
            json.dumps(
                dict(
                    blender=bpy.app.version_string, skinning="linear", poses=list(pose.POSES), results=out
                ),
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
    print("Result", sum(bool(e["issues"]) for e in out), len(out))
    assert out and all(not e["issues"] for e in out)


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
