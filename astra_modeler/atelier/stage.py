# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated native Blender scene. Keep all prior versions and manual edits intact."""

import json
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Vector

from ..character.construct import _new_mesh
from ..surface import stage
from . import joints, paint
from .assembly import Character
from .brush import ATTRIBUTE
from .geometry import Proportions
from .options import SHOTS as SHOTS

STAMP = "astra_atelier"


def hair_frame(cfg, paths=None):
    """Size the rear study from the planned hair, before posing the head."""
    if paths is None:
        from .hair import Layout

        paths = Layout(cfg).paths
    # Keep the same camera for all poses. Allow for rotation of a long
    # lock as well as the section carried by each control. Quantization
    # avoids gratuitous framing changes after small grooming edits.
    if not paths:
        return 162, 348
    p = np.vstack(list(paths.values()))
    reach = np.max(p[:, 3:5], axis=1) * max(1, cfg["hair"]["volume"])
    hi = np.max(p[:, 2] + reach)
    lo = np.min(p[:, 2] - reach)
    side = np.max(abs(p[:, 0]) + reach)
    top = min(-18, 12 * np.floor((lo - 20) / 12))
    bottom = max(336, 12 * np.ceil((hi + max(24, 0.093 * hi)) / 12))
    width = 12 * np.ceil((2.22 * side + 23) / 12)
    return 0.5 * (top + bottom), max(bottom - top, width)


def body_aspect(cfg, label, span, minimum):
    """Leave room for the outstretched hand even in the foreshortened reverse view."""
    b = cfg["body"]
    extension = (
        471 * max(0, b["reach"] - 1.0) + 141 * max(0, b["shoulders"] - 1) + 128 * max(0, b["spread"] - 1)
    )
    oblique = label in ("turn", "other")
    width = (711 if oblique else 548) + extension
    return min(0.96, max(minimum, width / span))


def cameras(scene, collection, cfg, paths=None):
    space = Proportions(cfg["body"], sleeve=cfg["outfit"]["sleeve"])
    out = {}
    for label, (yaw, pitch, v, span, aspect) in SHOTS.items():
        if v == 494:
            target = Vector([0, 0, (cfg["body"]["height"] + space.unit * 37 * cfg["body"]["head"]) / 2])
            vertical = space.unit * max(space.floor - space.crown + 124 * cfg["body"]["head"], 1018)
            aspect = body_aspect(cfg, label, vertical / space.unit, aspect)
        elif label == "nape":
            v, span = hair_frame(cfg, paths)
            target = Vector(space.world([0, -12, v], "head"))
            vertical = space.unit * span * cfg["body"]["head"]
        elif v < 180:
            target = Vector(space.world([0, -12, v], "head"))
            vertical = space.unit * span * cfg["body"]["head"]
        else:
            target = Vector(space.world([0, -7 if v < 300 else 0, v]))
            if label == "hand":
                target = Vector(space.world([128, -6, v], "arm"))
            vertical = space.unit * span
        a, b = np.radians([yaw, pitch])
        axis = Vector([np.sin(a) * np.cos(b), -np.cos(a) * np.cos(b), np.sin(b)])
        data = bpy.data.cameras.new("Atelier • " + label)
        obj = bpy.data.objects.new(data.name, data)
        collection.objects.link(obj)
        obj.location = target + axis * 4.0
        obj.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        data.type = "ORTHO"
        data.ortho_scale = vertical
        data.clip_start = 0.005
        data.clip_end = 30
        data.display_size = 0.04
        obj["aspect"] = aspect
        obj["shot"] = label
        obj.hide_set(True)
        out[label] = obj
    return out


def make(context, settings, *, samples=8, height=1200, registry=None):
    if context.mode != "OBJECT" or not context.window:
        raise ValueError("Switch to Object Mode to build a new character scene")
    figure = Character(settings, registry=registry)
    name = figure.cfg["name"]
    source = context.scene
    started = stage._ids()
    scene = bpy.data.scenes.new("Atelier • " + name)
    try:
        context.window.scene = scene
        groups = {}
        txn = SimpleNamespace(meshes=[])
        objects = {}
        for key, p in figure.frame.pieces.items():
            group = key.partition(".")[0]
            if group not in groups:
                groups[group] = stage._group(scene, name + " • " + group)
            mesh = _new_mesh(name + "." + key, p, np.zeros(3), txn, figure.frame)
            attr = mesh.attributes.new(name=ATTRIBUTE, type="FLOAT_VECTOR", domain="POINT")
            attr.data.foreach_set(
                "vector", np.ascontiguousarray(figure.local[key], dtype=np.float32).ravel()
            )
            if key == "Body.Skin":
                joints.annotate(mesh, figure.cage.section_indices)
            obj = bpy.data.objects.new(mesh.name, mesh)
            obj["astra_piece"] = key
            obj["astra_role"] = p.role
            groups[group].objects.link(obj)
            objects[key] = obj
        context.view_layer.update()
        info = dict(format=STAMP, name=name, settings=figure.cfg, meshes=len(objects))
        if figure.selected:
            info["extensions"] = figure.extensions
        info["pieces"] = sorted(objects)
        info["locks"] = figure.locks.paths
        from .strand import index

        info["strand_index"] = index(figure.locks, figure.local)
        plan = figure.locks.layout.description()
        info["hair_plan_id"] = plan["plan_id"]
        info["hair_budget"] = plan["budget"]
        from .rig import create

        info["rig"] = create(context, figure, objects, stage._group(scene, name + " • Controls"))
        if figure.cfg.get("adjustments"):
            from ..scene import local_vertices
            from .adjust import run_pass

            # Adjust first, so contact pigment, custom normals and forehead shadows
            # see the final mesh. Keep the original attribute as the section key.
            scene[STAMP] = json.dumps(info, allow_nan=False)
            change = run_pass(context, info, figure.cfg["adjustments"])
            for key in change["parts"]:
                piece = figure.frame.pieces[key]
                xyz = local_vertices(objects[key].data).astype(float)
                if key.startswith("Hair."):
                    scale = figure.space.unit * figure.cfg["body"]["head"]
                    figure.local[key] = figure.local[key] + (xyz - piece.points) * [1, 1, -1] / scale
                piece.points = xyz
        from .contact import bake

        bake(figure, objects, figure.cfg["finish"]["occlusion"])
        paint.apply(figure, objects)
        from .facial_forms import shell_clearance

        shell_clearance(objects["Face.Head"], figure)
        if "paint" in figure.cfg:
            info["applied_paint"] = figure.pigment
        stage._settings(scene, "cel", samples)
        group = stage._group(scene, name + " • Cameras")
        stage._world(scene, False, figure.frame, figure.cfg, group)
        bg = next(x for x in scene.world.node_tree.nodes if x.type == "BACKGROUND")
        bg.inputs[0].default_value = (0.966, 0.945, 0.925, 1)
        cams = cameras(scene, group, figure.cfg, info["locks"])
        info["cameras"] = {k: o.name for k, o in cams.items()}
        stage._set(scene, cams["turn"], height)
        scene[STAMP] = json.dumps(info, allow_nan=False)
        context.view_layer.update()
        return scene, info
    except Exception:
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        context.window.scene = source
        added = [o for key in stage.DATA for o in getattr(bpy.data, key) if o.as_pointer() not in started]
        if added:
            bpy.data.batch_remove(added)
        raise


def arrange(context, scene):
    """Make a fresh file open at the model and keep the rig easy to select."""
    for area in context.screen.areas:
        if area.type != "VIEW_3D":
            continue
        space = area.spaces.active
        view = space.region_3d
        view.view_location = (0, 0, scene.camera.location.z)
        view.view_rotation = scene.camera.rotation_euler.to_quaternion()
        view.view_distance = scene.camera.data.ortho_scale * 1.10
        view.view_perspective = "ORTHO"
        space.overlay.show_overlays = False
        space.shading.type = "SOLID"
        space.shading.light = "STUDIO"
        if any(light.name == "paint.sl" for light in context.preferences.studio_lights):
            space.shading.studio_light = "paint.sl"
        space.shading.show_specular_highlight = False
        space.shading.color_type = "VERTEX"
        space.shading.show_backface_culling = True
        space.clip_start = 0.002
    for obj in scene.objects:
        if obj.type == "ARMATURE" and obj.get("atelier_rig"):
            obj.select_set(True)
            context.view_layer.objects.active = obj
