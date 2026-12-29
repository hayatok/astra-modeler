# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolate the effect of the two half-rotation pairs on the same mesh and poses.

Only the in-memory comparison copy is changed. The control divides every helper
weight evenly between its driver and its parent. It retains the longitudinal
weight gradient, the armature, and the same linear skinning used for export.
"""

import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, joints, pose
from astra_modeler.scene import local_vertices, transform

TARGETS = {
    "wave": ("Elbow.R", "Forearm.R", (0.0, -1.0, 0), 0.139),
    "bend": ("Knee.L", "Shin.L", (1.0, 0.0, 0), 0.185),
}


def reroute(arm, pieces):
    changed = set()
    for key, obj in pieces.items():
        groups = obj.vertex_groups
        for driver, helper in joints.DRIVERS.items():
            source = groups.get(helper)
            if source is None:
                continue
            pairs = [
                (v.index, g.weight)
                for v in obj.data.vertices
                for g in v.groups
                if g.group == source.index and g.weight > 0.0
            ]
            if not pairs:
                continue
            for name in (driver, arm.pose.bones[driver].parent.name):
                target = groups.get(name) or groups.new(name=name)
                for idx, weight in pairs:
                    target.add([idx], weight * 0.5, "ADD")
            source.remove([idx for idx, _ in pairs])
            if key == "Body.Skin":
                changed.add(helper)
    assert changed == set(joints.DRIVERS.values())


def position_camera(cam, arm, pose_name, height):
    _, driver, towards, fraction = TARGETS[pose_name]
    bone = arm.pose.bones[driver]
    pivot = bone.head
    near, far = bone.parent.head - pivot, bone.tail - pivot
    look = near.cross(far).normalized()
    out = Vector(towards)
    if out.dot(look) < 0:
        look.negate()
    view = (out * 0.5 + look * 0.5).normalized()
    focus = pivot + (near.normalized() + far.normalized()) * height * 0.021
    cam.location = focus + view * 2
    cam.rotation_euler = (-view).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = height * fraction


def inspect(source, output):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), use_scripts=False, load_ui=False)
    ctx = bpy.context
    scene = ctx.scene
    info = audit.read_stage(scene)
    arm, pieces = audit.members(scene)
    skin = pieces["Body.Skin"]
    for obj in pieces.values():
        for mod in obj.modifiers:
            if mod.type == "ARMATURE":
                mod.use_deform_preserve_volume = False
    scene.render.resolution_x = scene.render.resolution_y = 844
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 12
    scene.render.image_settings.file_format = "PNG"
    output = output / info["name"]
    output.mkdir()
    metrics = {}
    captures = {}
    frames = {}
    stand = None
    for tag in ("assisted", "control"):
        if tag == "control":
            reroute(arm, pieces)
        rows = metrics[tag] = {}
        for pose_name in pose.POSES:
            pose.set_pose(arm, pose_name)
            ctx.view_layer.update()
            with audit.surfaces_only(ctx, pieces):
                deps = ctx.evaluated_depsgraph_get()
                data = skin.evaluated_get(deps)
                body = transform(local_vertices(data.data), data.matrix_world)
                record = joints.inspect(skin, deps, body)
                assert set(record) == set(joints.SIZES)
                rows[pose_name] = record
                if pose_name == "stand":
                    if stand is None:
                        stand = body
                    else:
                        assert np.max(np.abs(stand - body)) < 1e-6
            if pose_name not in TARGETS:
                continue
            position_camera(scene.camera, arm, pose_name, info["settings"]["body"]["height"])
            ctx.view_layer.update()
            camera = [list(row) for row in scene.camera.matrix_world] + [scene.camera.data.ortho_scale]
            assert camera == frames.setdefault(pose_name, camera)
            target = output / (pose_name + "-" + tag + ".png")
            scene.render.filepath = str(target.resolve())
            assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
            captures[target.name] = hashlib.sha256(target.read_bytes()).hexdigest()
    for k, (joint, *_) in TARGETS.items():
        print(
            "BEND",
            info["name"],
            k,
            joint,
            *(metrics[tag][k][joint] for tag in ("control", "assisted")),
            flush=True,
        )
        assert metrics["assisted"][k][joint] > metrics["control"][k][joint]
    return info["name"], dict(
        source=hashlib.sha256(source.read_bytes()).hexdigest(),
        frames=frames,
        png=captures,
        **metrics,
    )


def main(path, *sources):
    output = Path(path)
    output.mkdir()
    records = dict(inspect(Path(file), output) for file in sources)
    assert records
    result = dict(blender=bpy.app.version_string, characters=records)
    (output / "bends.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print("HALF BENDS PASS", len(records))


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
