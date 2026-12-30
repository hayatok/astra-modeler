# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary diagnostic. Render the actual face rig without textures or ink."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from astra_modeler.atelier import audit, pose


def render(source, out, method, n, tag, values):
    p = source / method / n / "model.blend"
    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(p), load_ui=False, use_scripts=False)
    s = bpy.context.scene
    arm, _ = audit.members(s)
    pose.expression(arm, values)
    for obj in s.objects:
        if obj.type == "MESH" and obj.get("astra_piece", "").startswith("Face."):
            for modifier in obj.modifiers:
                if modifier.type == "SOLIDIFY":
                    modifier.show_viewport = False
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    cam = s.camera
    assert cam.data.type == "ORTHO"
    s.render.engine = "CYCLES"
    s.cycles.samples = 6
    s.cycles.use_denoising = True
    s.cycles.max_bounces = 1
    s.cycles.diffuse_bounces = 0
    s.render.film_transparent = False
    s.render.use_border = s.render.use_crop_to_border = True
    s.render.border_min_x = 120 / 887
    s.render.border_max_x = 768 / 887
    s.render.border_min_y = 176 / 887
    s.render.border_max_y = 656 / 887
    s.render.resolution_percentage = 100
    s.use_nodes = False
    s.view_settings.view_transform = "Standard"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0
    s.render.image_settings.file_format = "PNG"
    s.render.image_settings.color_mode = "RGB"
    w = bpy.data.worlds.new("Softbox")
    w.use_nodes = True
    b = w.node_tree.nodes.get("Background")
    b.inputs[0].default_value = (0.49, 0.53, 0.59, 1)
    b.inputs[1].default_value = 0.65
    s.world = w
    mat = bpy.data.materials.new("Plaster")
    mat.use_nodes = True
    t = mat.node_tree
    t.nodes.clear()
    bsdf = t.nodes.new("ShaderNodeBsdfDiffuse")
    bsdf.inputs[0].default_value = (0.59, 0.585, 0.575, 1)
    node = t.nodes.new("ShaderNodeOutputMaterial")
    t.links.new(bsdf.outputs[0], node.inputs[0])
    parts = {}
    for o in list(s.objects):
        if o == cam:
            continue
        o.hide_render = True
        key = o.get("astra_piece", "")
        if not key.startswith("Face.") or o.type != "MESH":
            continue
        m = o.evaluated_get(deps).data
        raw = bpy.data.meshes.new(key + " raw")
        raw.from_pydata([tuple(x.co) for x in m.vertices], [], [tuple(f.vertices) for f in m.polygons])
        raw.update()
        for f in raw.polygons:
            f.use_smooth = True
        raw.materials.append(mat)
        fresh = bpy.data.objects.new(key, raw)
        s.collection.objects.link(fresh)
        fresh.matrix_world = o.matrix_world.copy()
        parts[key] = fresh
    light = bpy.data.lights.new("Raking light", "SUN")
    light.energy = 3.15
    light.angle = 0.30
    obj = bpy.data.objects.new("Key", light)
    s.collection.objects.link(obj)
    obj.rotation_euler = Vector((0.85, 0.49, -0.51)).to_track_quat("-Z", "Y").to_euler()
    print("STUDY", n, len(parts), cam.name, flush=True)
    for run in ("clay", "base"):
        if run == "base":
            for k, o in parts.items():
                o.hide_render = k != "Face.Head"
        s.render.filepath = str((out / (method + "-" + tag + "-" + run + ".png")).resolve())
        bpy.ops.render.render(write_still=True)
        print("DONE", n, run, flush=True)


def main():
    source, out = [Path(p) for p in sys.argv[sys.argv.index("--") + 1 :]]
    for method in ["control", "form"]:
        for n, tag, values in [
            ("Mio", "Mio", {}),
            ("Sora", "Sora", {}),
            ("Mio", "Smile", {"Joy": 0.85, "Look.R": 0.56}),
            ("Jewel", "Jewel", {}),
        ]:
            render(source, out, method, n, tag, values)


if __name__ == "__main__":
    main()
