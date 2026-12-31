# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender -b -P scripts/extension_shots.py -- work/project (containing delivery/model.blend)."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from astra_modeler import api  # noqa: E402
from astra_modeler.atelier import audit, pose  # noqa: E402


def run(root):
    scene_file = root / "delivery/model.blend"
    output = root / "verify-png"
    orbit = root / "orbit.blend"
    if orbit.exists() or orbit.is_symlink():
        raise FileExistsError(orbit)
    output.mkdir()
    bpy.ops.wm.open_mainfile(filepath=str(scene_file), use_scripts=False)
    scene = bpy.context.scene
    cam = scene.camera
    arm, parts = audit.members(scene)
    scene.render.resolution_x = 480
    scene.render.resolution_y = 340
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 8

    def shoot(label, name, scale, azimuth=0):
        bpy.context.view_layer.update()
        obj = parts[name].evaluated_get(bpy.context.evaluated_depsgraph_get())
        center = obj.matrix_world @ (sum((Vector(p) for p in obj.bound_box), Vector()) / 8)
        az = math.radians(azimuth)
        axis = Vector((math.sin(az), -math.cos(az), 0))
        cam.data.ortho_scale = scale
        cam.location = center + 4 * axis
        cam.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(output / (label + ".png"))
        bpy.ops.render.render(write_still=True)

    for name in ["Rest", "Vowel.A", "Vowel.I", "Vowel.U", "Vowel.E", "Vowel.O"]:
        api.pose(bpy.context, {name: 1})
        shoot(name, "Face.Lip.Smile", 0.082)
    api.pose(bpy.context, {})
    for task in ["stand", "wave", "bend"]:
        pose.set_pose(arm, task)
        shoot(task, "Arm.R.Cuff", 0.145, 8 if task == "stand" else -33)
    # Start from the saved scene again so the source review cameras remain untouched.
    bpy.ops.wm.open_mainfile(filepath=str(scene_file), use_scripts=False)
    scene = bpy.context.scene
    camera = bpy.data.objects.new("Orbit", bpy.data.cameras.new("Orbit"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.type = "PERSP"
    camera.data.lens = 66
    camera.data.shift_x = -0.06
    camera.data.shift_y = 0.04
    arm, parts = audit.members(scene)
    center = sum((Vector(x) for x in parts["Hair.Ripple"].bound_box), Vector()) / 8
    bone = arm.pose.bones["Lock.Fall7.01"]
    bone.rotation_mode = "XYZ"
    for frame, yaw, tilt in [(1, 6, 0), (9, 38, -7), (17, -23, 4)]:
        v = Vector((math.sin(math.radians(yaw)), math.cos(math.radians(yaw)), 0.12))
        camera.location = center + v * 0.8
        camera.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler()
        for k in ["location", "rotation_euler"]:
            camera.keyframe_insert(data_path=k, frame=frame)
        bone.rotation_euler.z = math.radians(tilt)
        bone.keyframe_insert(data_path="rotation_euler", frame=frame)
    scene.frame_set(1)
    scene.render.resolution_x = 540
    scene.render.resolution_y = 480
    bpy.ops.wm.save_as_mainfile(filepath=str(orbit), compress=True)


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
