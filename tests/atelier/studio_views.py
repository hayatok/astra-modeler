# SPDX-License-Identifier: GPL-3.0-or-later
"""Photograph a 0.9 cel rig with the new study's exact normalized cameras.

Use a finished legacy .blend as input. Pass final Atelier recipe.json, new folder,
height and shot IDs after --. Camera and world changes are session-local.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import stage
from astra_modeler.atelier.settings import resolve
from astra_modeler.observe import dump, fresh
from astra_modeler.spec import digest, read


def main(recipe, output, height, *shots):
    scene = bpy.context.scene
    if not scene.get("astra_stage_v31"):
        raise ValueError("Open the finished 0.9 cel study")
    cfg = resolve(read(Path(recipe)))
    mesh = [o for o in scene.objects if o.type == "MESH"]
    head = next(o for o in mesh if o.name == "Stage.Face.Head")
    crown = max((head.matrix_world @ v.co).z for v in head.data.vertices)
    floor = min(
        (o.matrix_world @ v.co).z for o in mesh if o.name.startswith("Stage.Boot.") for v in o.data.vertices
    )
    ratio = (crown - floor) / cfg["body"]["height"]
    cameras = stage.cameras(scene, scene.collection, cfg)
    scene.cycles.samples = 8
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    node = next(x for x in scene.world.node_tree.nodes if x.type == "BACKGROUND")
    node.inputs[0].default_value = (0.966, 0.945, 0.925, 1)
    with fresh(Path(output)) as folder:
        records = {}
        for key in shots:
            cam = cameras[key]
            cam.location = cam.location * ratio + Vector((0, 0, floor))
            cam.data.ortho_scale *= ratio
            cam.data.clip_start = 0.01
            cam.data.clip_end = 120
            scene.camera = cam
            scene.render.resolution_x = round(int(height) * cam["aspect"])
            scene.render.resolution_y = int(height)
            target = folder / (key + ".png")
            scene.render.filepath = str(target.resolve())
            if bpy.ops.render.render(write_still=True, scene=scene.name) != {"FINISHED"}:
                raise RuntimeError("Missing view " + key)
            records[key] = dict(
                sha256=digest(target),
                normalized_height=cam.data.ortho_scale / (crown - floor),
                yaw=stage.SHOTS[key][0],
                pitch=stage.SHOTS[key][1],
            )
        dump(
            folder / "capture.json",
            dict(
                blender=bpy.app.version_string,
                source=digest(Path(bpy.data.filepath)),
                fit_recipe=digest(Path(recipe)),
                floor=floor,
                crown=crown,
                ratio=ratio,
                height=int(height),
                views=records,
            ),
        )


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
