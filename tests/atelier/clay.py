# SPDX-License-Identifier: GPL-3.0-or-later
"""Photograph two dressed models as neutral sculpture using the same Workbench matcap.

Run with Blender -b --factory-startup --disable-autoexec -P tests/atelier/clay.py
-- path/to/study/Rei new_pair_directory. This never saves a modified .blend.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def photograph(path, destination, legacy, pixels):
    bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert bool(scene.get("astra_stage_v31")) == legacy
    parts = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
    excluded = {}
    for obj in parts:
        for modifier in obj.modifiers:
            if modifier.type == "SOLIDIFY" and modifier.name in ("Astra • Ink", "Atelier • Line"):
                modifier.show_render = False
                modifier.show_viewport = False
                excluded[modifier.name] = excluded.get(modifier.name, 0) + 1
    assert len(excluded) == 1
    bpy.context.view_layer.update()
    crown_obj = next(
        o for o in parts if (o.name == "Stage.Face.Head" if legacy else o.get("astra_piece") == "Face.Head")
    )
    crown = max((crown_obj.matrix_world @ v.co).z for v in crown_obj.data.vertices)
    floor = min(
        (o.matrix_world @ v.co).z
        for o in parts
        if str(o.get("astra_piece")).startswith("Boot.") or o.name.startswith("Stage.Boot.")
        for v in o.data.vertices
    )
    height = crown - floor
    assert height > 0
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.use_border = False
    scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0
    scene.view_settings.gamma = 1
    scene.display.render_aa = "8"
    settings = scene.display.shading
    settings.light = "MATCAP"
    settings.studio_light = "clay_studio.exr"
    settings.color_type = "SINGLE"
    settings.single_color = (0.61, 0.62, 0.66)
    settings.show_cavity = True
    settings.cavity_type = "BOTH"
    settings.curvature_ridge_factor = 0.68
    settings.curvature_valley_factor = 0.94
    settings.cavity_valley_factor = 1.0
    settings.cavity_ridge_factor = 0.68
    settings.show_object_outline = False
    settings.show_specular_highlight = True
    settings.show_shadows = False
    scene.world.color = (0.887, 0.87, 0.838)
    body = [o for o in parts if o.get("astra_piece") == "Body.Skin"]
    assert bool(body) is not legacy
    camera = bpy.data.cameras.new("Matched sculpture study")
    cam = bpy.data.objects.new("Matte", camera)
    scene.collection.objects.link(cam)
    scene.camera = cam
    camera.type = "ORTHO"
    camera.clip_start = height * 0.005
    camera.clip_end = height * 10
    destination.mkdir()
    frames = {}
    for name, angle, top, bottom, ratio in (
        ("turn", 24, -0.075, 1.038, 0.537),
        ("side", 90, -0.075, 1.038, 0.537),
        ("shoulder", -22, 0.151, 0.503, 0.995),
        ("knees", 38, 0.482, 0.849, 0.862),
    ):
        middle = (top + bottom) / 2
        point = Vector((0, 0, crown - height * middle))
        axis = Vector((math.sin(math.radians(angle)), -math.cos(math.radians(angle)), 0))
        cam.location = point + axis * height * 2.8
        cam.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        camera.ortho_scale = height * (bottom - top)
        scene.render.resolution_x = round(pixels * ratio)
        scene.render.resolution_y = pixels
        file = destination / (name + ".png")
        scene.render.filepath = str(file.resolve())
        assert bpy.ops.render.render(write_still=True) == {"FINISHED"}
        frames[name] = dict(yaw=angle, top=top, bottom=bottom, aspect=ratio, sha256=digest(file))
    return dict(
        source=digest(path), crown=crown, floor=floor, parts=len(parts), frames=frames, excluded=excluded
    )


def run(folder, out, pixels="1350"):
    out.mkdir()
    results = dict(blender=bpy.app.version_string, light="clay_studio.exr", pixels=int(pixels))
    results["legacy"] = photograph(folder / "legacy.blend", out / "legacy", True, int(pixels))
    results["model"] = photograph(folder / "model/model.blend", out / "model", False, int(pixels))
    for name, params in results["model"]["frames"].items():
        assert all(v == results["legacy"]["frames"][name][k] for k, v in params.items() if k != "sha256")
    (out / "proof.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("MATCHED CLAY PASS", folder.name, flush=True)


if __name__ == "__main__":
    folder, out, *opts = sys.argv[sys.argv.index("--") + 1 :]
    run(Path(folder), Path(out), *opts)
