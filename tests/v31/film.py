# SPDX-License-Identifier: GPL-3.0-or-later
"""A four-second turn and greeting on the original Lyra rig. Everything is rendered in Blender."""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


def geometry(name, verts, faces, collection, parent, colors):
    mesh = bpy.data.meshes.new(name)
    xyz = np.array(verts).reshape(-1, 3)
    mesh.from_pydata(xyz.tolist(), [], faces)
    mesh.update()
    c = mesh.color_attributes.new(name="Paper", type="FLOAT_COLOR", domain="POINT")
    rgba = np.ones((len(xyz), 4), np.float32)
    rgba[:, :3] = np.broadcast_to(np.asarray(colors).reshape(-1, 3), (len(xyz), 3))
    c.data.foreach_set("color", rgba.ravel())
    mesh.color_attributes.active_color = c
    mat = bpy.data.materials.new(name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    att = nt.nodes.new("ShaderNodeVertexColor")
    att.layer_name = "Paper"
    att.location = (-450, 0)
    light = nt.nodes.new("ShaderNodeEmission")
    light.location = (-205, 0)
    surface = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(att.outputs["Color"], light.inputs["Color"])
    nt.links.new(light.outputs[0], surface.inputs[0])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.parent = parent
    return obj


def backdrop(scene, cam):
    col = bpy.data.collections.new("Paper stage")
    scene.collection.children.link(col)
    u = np.linspace(-4.55, 4.55, 174)
    v = np.unique(np.r_[np.linspace(-5.72, 5.72, 219), np.linspace(-5.28, -4.67, 72)])
    x, y = np.meshgrid(u, v)
    depth = -41.0
    p = np.stack([x, y, np.full_like(x, depth)], axis=2)
    a = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    w = len(u)
    faces = np.stack([a, a + 1, a + w + 1, a + w], axis=1)
    t = (5.75 - y[..., None]) / 11.5
    colors = (1 - t) * np.array([0.936, 0.943, 0.85]) + t * np.array([0.503, 0.724, 0.684])
    colors += np.exp(-0.5 * (((x - 0.6) / 2.4) ** 2 + ((y - 0.55) / 3.6) ** 2))[..., None] * np.array(
        [0.113, 0.112, 0.122]
    )
    colors += np.exp(-0.5 * ((y + 4.85) / 0.66) ** 2)[..., None] * np.array([0.106, 0.084, 0.067])
    weight = 0.12 * np.exp(-0.5 * ((x / 1.28) ** 2 + ((y + 5.005) / 0.143) ** 2))
    for sign in [-1, 1]:
        weight += 0.46 * np.exp(-0.5 * (((x - 0.752 * sign) / 0.336) ** 2 + ((y + 4.994) / 0.039) ** 2))
    colors *= 1 - weight[..., None]
    geometry("Mint • cyclorama", p, faces.tolist(), col, cam, colors)
    for i, (radius, width, from_angle, to_angle) in enumerate(
        [(3.03, 0.013, 5, 362), (3.14, 0.024, 39, 119), (3.14, 0.024, 196, 274)]
    ):
        phi = np.linspace(math.radians(from_angle), math.radians(to_angle), 390)
        p = [
            [r * math.cos(a), r * math.sin(a) + 0.704, depth + 0.06]
            for a in phi
            for r in (radius - width * 0.5, radius + width * 0.5)
        ]
        f = [(j, j + 1, j + 3, j + 2) for j in range(0, len(p) - 2, 2)]
        geometry(
            "Orbit " + str(i + 1), p, f, col, cam, [0.982, 0.960, 0.768] if not i else [0.68, 0.786, 0.668]
        )
    for i, (a, r, size) in enumerate(
        [
            (35, 3.02, 0.17),
            (37.7, 3.4, 0.055),
            (139, 3.04, 0.135),
            (151, 3.22, 0.046),
            (219, 3.02, 0.078),
            (333, 3.02, 0.126),
            (335, 2.73, 0.052),
        ]
    ):
        x = r * math.cos(math.radians(a))
        y = r * math.sin(math.radians(a)) + 0.704
        p = [[x, y, depth + 0.1]]
        for j in range(8):
            a = j * math.pi / 4
            s = size * (0.29 if j % 2 else 1)
            p.append([x + 0.788 * s * math.cos(a), y + 1.26 * s * math.sin(a), depth + 0.1])
        geometry(
            "Spark " + str(i + 1),
            p,
            [(0, j + 1, (j + 1) % 8 + 1) for j in range(8)],
            col,
            cam,
            [0.81, 0.559, 0.213] if i in (0, 2, 5) else [0.99, 0.976, 0.791],
        )


def setup(source, target):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    assert scene.get("astra_stage_v31") and scene.frame_end == 96
    cam = scene.camera.copy()
    cam.data = scene.camera.data.copy()
    cam.name = "Camera • Lyra"
    cam["shot"] = "film"
    cam["aspect"] = 2 / 3
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.ortho_scale = 10.99
    cam.data.clip_end = 100
    for k in range(1, 98):
        time = (k - 1) * math.pi / 48
        a = math.radians(4.0 - 16.8 * math.cos(time + 0.45))
        e = math.radians(2.6 + 0.48 * math.sin(time))
        axis = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
        cam.location = Vector((0.0, 0.0, 4.988)) + axis * 33.0
        cam.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert("location", frame=k)
        cam.keyframe_insert("rotation_euler", frame=k)
    backdrop(scene, cam)
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1350
    scene.render.resolution_percentage = 100
    scene.render.use_persistent_data = True
    scene.cycles.samples = 16
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.cycles.filter_width = 1.32
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = "//frames/lyra-"
    scene.frame_set(43)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            s = area.spaces.active
            s.camera = cam
            s.region_3d.view_perspective = "CAMERA"
            s.region_3d.view_camera_zoom = 20
            s.overlay.show_overlays = False
            s.shading.type = "SOLID"
            s.shading.color_type = "VERTEX"
            s.shading.show_specular_highlight = False
            s.shading.show_backface_culling = True
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(exist_ok=True, parents=True)
    bpy.ops.wm.save_as_mainfile(
        filepath=str(target.resolve()), compress=True, copy=True, relative_remap=False
    )


def render(source, folder, ids):
    bpy.ops.wm.open_mainfile(filepath=str(source.resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    folder.mkdir(exist_ok=True, parents=True)
    scene.render.use_persistent_data = True
    scene.render.filepath = str(folder.resolve() / "lyra-")
    scene.render.use_overwrite = False
    if ids:
        for k in ids:
            scene.frame_set(int(k))
            scene.render.filepath = str(folder.resolve() / f"lyra-{int(k):04d}.png")
            bpy.ops.render.render(write_still=True)
    else:
        scene.render.resolution_percentage = 80
        scene.cycles.samples = 12
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    mode, source, target, *rest = sys.argv[sys.argv.index("--") + 1 :]
    if mode == "setup":
        setup(Path(source), Path(target))
    else:
        render(Path(source), Path(target), rest)
