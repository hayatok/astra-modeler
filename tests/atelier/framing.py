# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify whole figure and rear hair framing in actual saved Blender files."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from astra_modeler.atelier import audit, pose
from astra_modeler.scene import array

VIEWS = ("front", "turn", "other", "side", "back", "nape")


def margins(ctx, rig, objects, info):
    """Return the smallest distance to the frame, as a fraction of the relevant dimension."""
    scene = ctx.scene
    results = {}
    with audit.restore_pose(ctx, rig):
        for name in pose.POSES:
            pose.set_pose(rig, name)
            ctx.view_layer.update()
            deps = ctx.evaluated_depsgraph_get()
            parts, locks = [], []
            for key, obj in objects.items():
                if obj.hide_render:
                    continue
                ev = obj.evaluated_get(deps)
                points = array(ev.data.vertices, "co", 3)
                matrix = np.array(ev.matrix_world)
                world = points @ matrix[:3, :3].T + matrix[:3, 3]
                parts.append(world)
                if key.startswith("Hair.") or key == "Face.Head":
                    locks.append(world)
            all_points, head = np.concatenate(parts), np.concatenate(locks)
            row = results[name] = {}
            for view in VIEWS:
                cam = scene.objects[info["cameras"][view]]
                assert cam.data.type == "ORTHO" and cam.data.shift_x == cam.data.shift_y == 0.0
                matrix = np.array(cam.matrix_world.inverted())
                pts = head if view == "nape" else all_points
                projection = (pts @ matrix[:2, :3].T + matrix[:2, 3]) / cam.data.ortho_scale
                row[view] = round(float(0.5 - np.max(abs(projection) / [cam["aspect"], 1])), 6)
    return results


def main(output, *files):
    subjects = {}
    for path in files:
        bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), load_ui=False, use_scripts=False)
        ctx = bpy.context
        rig, parts = audit.members(ctx.scene)
        info = audit.read_stage(ctx.scene)
        assert info["name"] not in subjects
        shots = margins(ctx, rig, parts, info)
        subjects[info["name"]] = shots
        print("Framing", info["name"], min(min(row.values()) for row in shots.values()), flush=True)
    output.write_text(json.dumps(dict(blender=bpy.app.version_string, subjects=subjects), indent=2) + "\n")
    assert subjects
    for name, poses in subjects.items():
        for state, views in poses.items():
            assert min(views.values()) > 0.01, (name, state, views)
    print("ATELIER FRAMING PASS")


if __name__ == "__main__":
    main(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
