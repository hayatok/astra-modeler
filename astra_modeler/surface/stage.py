# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from mathutils import Vector

DATA = (
    "scenes",
    "objects",
    "collections",
    "meshes",
    "materials",
    "images",
    "worlds",
    "cameras",
    "lights",
    "armatures",
    "actions",
    "node_groups",
    "shape_keys",
    "texts",
)


def _set(scene, camera, height):
    scene.camera = camera
    scene.render.resolution_x = max(8, round(height * camera["aspect"]))
    scene.render.resolution_y = height


def _world(scene, studio, frame, row, collection):
    scene.world = bpy.data.worlds.new("Astra • Paper")
    w = scene.world
    if not w.use_nodes:
        w.use_nodes = True
    color = (0.873, 0.899, 0.89)
    w.color = color
    background = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    background.inputs[0].default_value = (*color, 1.0)
    background.inputs[1].default_value = 0.53 if studio else 1.0
    if not studio:
        return
    center = Vector(frame.world([0, 0, 6.25 if row.get("part") == "figure" else 0]))
    unit = row.get("scale", 1)
    for label, offset, power, size, light in (
        ("Key", (-3.7, -5, 4.6), 695, 4.8, (1.0, 0.855, 0.771)),
        ("Fill", (4.8, -3.5, 0.95), 394, 5.0, (0.797, 0.86, 1.0)),
        ("Edge", (2.6, 3.9, 4.7), 806, 3.2, (0.98, 0.914, 0.84)),
    ):
        lamp = bpy.data.lights.new("Astra • " + label, "AREA")
        lamp.shape = "DISK"
        lamp.size = size * unit
        lamp.energy = power * unit**2
        lamp.color = light
        obj = bpy.data.objects.new(lamp.name, lamp)
        collection.objects.link(obj)
        obj.location = center + Vector(frame.basis @ offset)
        obj.rotation_euler = (center - obj.location).to_track_quat("-Z", "Y").to_euler()


def _settings(scene, style, samples):
    render = scene.render
    render.engine = "CYCLES"
    render.film_transparent = False
    render.resolution_percentage = 100
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA"
    render.use_sequencer = False
    render.use_compositing = False
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 0 if style == "cel" else 4
    scene.cycles.transparent_max_bounces = 36
    scene.cycles.seed = 319
    if style == "cel":
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
    else:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"


def _group(scene, name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c


def _ids():
    return {item.as_pointer() for attr in DATA for item in getattr(bpy.data, attr)}


def render(scene, info, views, folder, height):
    unknown = set(views) - info["cameras"].keys()
    if unknown or len(set(views)) != len(views):
        raise ValueError("Select distinct views of this assembly")
    prev = scene.camera, scene.render.resolution_y, scene.render.filepath
    try:
        for key in views:
            _set(scene, bpy.data.objects[info["cameras"][key]], height)
            target = folder / (key + ".png")
            scene.render.filepath = str(target)
            if (
                "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name)
                or not target.is_file()
            ):
                raise RuntimeError("Could not render " + key)
    finally:
        _set(scene, prev[0], prev[1])
        scene.render.filepath = prev[2]
