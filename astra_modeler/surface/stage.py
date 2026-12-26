# SPDX-License-Identifier: GPL-3.0-or-later
"""Create a separate presentation scene from an unmodified Astra assembly."""

import bpy
import numpy as np
from mathutils import Vector

from ..character.construct import layout, protected_part, read_character, require_pristine
from ..observe import dump, fresh
from ..spec import integer, number, vector

VIEWS = {
    "front": (0, 0),
    "turn": (22, 3),
    "side": (90, 0),
    "back": (-155, 4),
    "portrait": (-15, 2),
    "profile": (74, 2),
}
DATA = (
    "scenes",
    "objects",
    "collections",
    "meshes",
    "materials",
    "worlds",
    "cameras",
    "lights",
    "armatures",
    "actions",
    "node_groups",
    "shape_keys",
    "texts",
)
STAMP = "astra_stage_v31"


def _cameras(scene, collection, row, frame, objects):
    points = np.vstack([p.points for p in frame.pieces.values()])
    local = (points - frame.offset) @ np.linalg.inv(frame.basis).T
    center = (local.min(0) + local.max(0)) * 0.5
    dims = np.ptp(local, axis=0)
    span = max(dims[2], 1.07 * np.linalg.norm(dims[:2])) * 1.105
    kind = row.get("part", "head")
    scale = row.get("scale", 1)
    cameras = {}
    for label, (yaw, tilt) in VIEWS.items():
        face = label in ("portrait", "profile")
        if face and "Face.Head" not in objects:
            continue
        if face:
            target = [0, -0.036, 8.69 if kind == "figure" else -0.21]
            vertical = 2.76
            aspect = 1.0
        else:
            target = center
            vertical = span
            aspect = 0.58 if kind == "figure" else 1.0
        a, b = np.radians([yaw, tilt])
        axis = Vector(frame.basis @ np.array([np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b), np.sin(b)]))
        axis.normalize()
        data = bpy.data.cameras.new("Astra • " + label)
        obj = bpy.data.objects.new(data.name, data)
        collection.objects.link(obj)
        obj.location = Vector(frame.world(target)) + axis * (vertical * 3 + 2) * scale
        obj.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        data.type = "ORTHO"
        data.ortho_scale = float(vertical * scale)
        data.clip_start = 0.008 * scale
        data.clip_end = float((vertical * 8 + 4) * scale)
        data.display_size = 0.24 * scale
        obj["aspect"] = aspect
        obj["shot"] = label
        cameras[label] = obj
    return cameras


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


def make(
    context,
    name,
    style="cel",
    stroke=1.0,
    rig=False,
    light=(-0.49, -0.69, 0.54),
    height=1280,
    samples=16,
    motion=False,
):
    if context.mode != "OBJECT" or style not in ("cel", "studio") or not context.window:
        raise ValueError("Use Object Mode with a working scene and choose cel or studio")
    stroke = number(stroke, 0.0, 2.4, "line weight")
    light = vector(light, 3, "lighting direction")
    if np.linalg.norm(light) < 1e-6:
        raise ValueError("Choose a nonzero key light direction")
    height = integer(height, 96, 4096, "image height")
    samples = integer(samples, 1, 256, "cycles samples")
    source = context.scene
    root, data = read_character(context, name)
    row = data["recipe"]
    frame = layout(row)
    source_objects = {}
    for key, piece in frame.pieces.items():
        obj = protected_part(context, root, name, name + "." + key)
        require_pristine(obj)
        if len(obj.data.vertices) != len(piece.points):
            raise ValueError("Character topology changed since construction")
        source_objects[key] = obj
    started = _ids()
    try:
        scene = bpy.data.scenes.new("Astra • " + name + " • " + style.title())
        scene[STAMP] = name
        scene["source_scene"] = source.name
        scene["style"] = style
        scene["astra_ink_weight"] = stroke if style == "cel" else 0.0
        shots = _group(scene, "Astra • Cameras")
        groups, objects = {}, {}
        for key, obj in source_objects.items():
            category = key.split(".")[0]
            if category not in groups:
                groups[category] = _group(scene, "Stage • " + category)
            mesh = obj.data.copy()
            mesh.name = "Stage." + key
            for prop in list(mesh.keys()):
                del mesh[prop]
            duplicate = bpy.data.objects.new("Stage." + key, mesh)
            duplicate.matrix_world = obj.matrix_world.copy()
            duplicate["astra_piece"] = key
            duplicate["astra_role"] = frame.pieces[key].role
            groups[category].objects.link(duplicate)
            objects[key] = duplicate
        context.window.scene = scene
        context.view_layer.update()
        info = dict(
            format="astra-stage-1",
            name=name,
            style=style,
            scene=scene.name,
            source_scene=source.name,
            meshes=len(objects),
        )
        if rig or motion:
            from .rig import build

            info["rig"] = build(context, frame, row, objects, _group(scene, "Astra • Pose"))
        if style == "cel":
            from .cel import paint

            info["cel"] = paint(objects, frame, row, light, stroke)
        _settings(scene, style, samples)
        _world(scene, style == "studio", frame, row, shots)
        cameras = _cameras(scene, shots, row, frame, objects)
        _set(scene, cameras["turn"], height)
        if any(row.get("art", {}).get(k, 0) for k in ("far_eye", "chin")):
            from ..studio.optics import bind_camera

            info["correction"] = bind_camera(scene, objects, row)
        info["cameras"] = {k: o.name for k, o in cameras.items()}
        if motion:
            from .greeting import keyframes

            info["motion"] = keyframes(scene, bpy.data.objects[info["rig"]["object"]], row)
        context.view_layer.update()
        return scene, info
    except Exception:
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        context.window.scene = source
        new = [
            item for attr in DATA for item in getattr(bpy.data, attr) if item.as_pointer() not in started
        ]
        if new:
            bpy.data.batch_remove(new)
        raise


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


def run(context, args, out):
    from ..commands import save_as, save_path

    save = save_path(args)
    if not save and not args.shots:
        raise ValueError("Use --save for a new Blender file or --shots for render output")
    with fresh(out) as folder:
        scene, report = make(
            context,
            args.name,
            args.style,
            args.stroke,
            args.rig,
            args.light,
            args.height,
            args.samples,
            args.motion,
        )
        render(scene, report, args.shots, folder, args.height)
        report["renders"] = [k + ".png" for k in args.shots]
        dump(folder / "stage.json", report)
        saved = save_as(save)
    return dict(
        report=str(out / "stage.json"),
        saved=saved,
        scene=report["scene"],
        images=[str(out / x) for x in report["renders"]],
    )
