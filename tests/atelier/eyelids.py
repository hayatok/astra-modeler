# SPDX-License-Identifier: GPL-3.0-or-later
"""Check gaze/blink composition on actual skinned models and shape keys.

Open trusted Atelier files in a clean process. For each sample count ocular vertices
uncovered by the head or moving lids from the front and two oblique angles. A pass says nothing about appeal.
"""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

BASE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BASE))
from astra_modeler.atelier import audit, pose, stage
from astra_modeler.atelier.settings import resolve
from astra_modeler.spec import read


def shields(parts, deps):
    cover = [k for k in parts if k == "Face.Head" or ".Eye.Lid" in k]
    assert len(cover) == 5
    verts, faces = [], []
    for key in cover:
        surface = audit.Surface(parts[key], deps)
        faces.extend(tuple(len(verts) + i for i in f) for f in surface.tris)
        verts.extend(surface.xyz)
        if key != "Face.Head":
            assert not surface.self_hits() and not surface.zero, key
    return BVHTree.FromPolygons(verts, faces, all_triangles=True)


def view(eye, skin, yaw):
    angle = math.radians(yaw)
    ray = Vector((math.sin(angle), -math.cos(angle), 0.0))
    return sum(skin.ray_cast(Vector(xyz) - ray * 1e-5, ray)[0] is None for xyz in eye.xyz)


def check(source):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    context = bpy.context
    if source.suffix == ".blend":
        assert bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False) == {
            "FINISHED"
        }
    elif source.suffix == ".json":
        shape = resolve(read(source))
        shape["finish"]["occlusion"] = 0
        stage.make(context, shape)
    else:
        raise ValueError("Use an Atelier model or recipe")
    scene = context.scene
    arm, parts = audit.members(scene)
    pose.set_pose(arm, "stand")
    eyes = {
        k: o
        for k, o in parts.items()
        if k.startswith(("Face.L.Eye.", "Face.R.Eye."))
        and (".Light" in k or k.endswith((".Sclera", ".Iris")))
    }
    assert len(eyes) == 12
    data = []
    with audit.surfaces_only(context, parts):
        deps = context.evaluated_depsgraph_get()
        for gaze in ("Center", "Look.L", "Look.R"):
            for mood in ("Rest", "Joy", "Concern", "Resolve"):
                for shut in (0.0, 0.5, 0.8, 1.0):
                    values = {mood: 1.0, "Blink": shut}
                    if gaze != "Center":
                        values[gaze] = 1.0
                    pose.expression(arm, values)
                    context.view_layer.update()
                    skin = shields(parts, deps)
                    mesh = {k: audit.Surface(o, deps) for k, o in eyes.items()}
                    folded = [k for k, item in mesh.items() if item.zero or item.self_hits()]
                    visible = {k: view(item, skin, 0) for k, item in mesh.items()}
                    angled = {
                        str(yaw): sum(view(item, skin, yaw) for item in mesh.values()) for yaw in (-37, 37)
                    }
                    valid = not folded
                    if shut == 1.0:
                        valid = valid and not any(visible.values()) and not any(angled.values())
                    elif shut == 0.0:
                        valid = valid and all(visible.values())
                    else:
                        valid = valid and all(v > 0 for k, v in visible.items() if k.endswith(".Iris"))
                    data.append(
                        dict(
                            gaze=gaze,
                            mood=mood,
                            blink=shut,
                            visible=visible,
                            sides=angled,
                            self_hits=folded,
                            passed=valid,
                        )
                    )
                    if not valid:
                        print(
                            "EYE MISMATCH",
                            scene.name,
                            gaze,
                            mood,
                            shut,
                            visible,
                            angled,
                            folded,
                            flush=True,
                        )
    return dict(source=source.name, model=audit.read_stage(scene)["settings"]["name"], measurements=data)


def main(output, *files):
    if not files:
        files = [
            BASE / "examples" / "atelier" / (name + ".json") for name in ("nagi", "rei", "sora", "mei")
        ]
    records = []
    for s in files:
        record = check(Path(s).resolve())
        records.append(record)
        print(
            "Eyes",
            record["model"],
            sum(e["passed"] for e in record["measurements"]),
            "/",
            len(record["measurements"]),
            flush=True,
        )
        Path(output).write_text(
            json.dumps(
                dict(
                    blender=bpy.app.version_string,
                    test="Rays from ocular vertices towards yaw 0 and ±37° with 0.01 mm tolerance. Test occlusion by head and two lids per eye. Check iris, glints, sclera and lids for self intersections.",
                    results=records,
                ),
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
    assert all(e["passed"] for r in records for e in r["measurements"])
    print("ATELIER EYELIDS PASS", bpy.app.version_string)


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
