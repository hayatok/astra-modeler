# SPDX-License-Identifier: GPL-3.0-or-later
"""Temporary visibility, lighting and projection changes on one live Atelier scene."""

from contextlib import ExitStack, contextmanager

import bpy
from mathutils import Vector

from .. import strand
from ..pose import channels, expression

EXPRESSIONS = {
    "rest": {},
    "half": {"Blink": 0.5},
    "shut": {"Blink": 1.0, "Look.R": 0.65},
    "smile": {"Joy": 0.6},
}
TINTS = {"silhouette": (0.022, 0.035, 0.05, 1), "contrast": (1, 0.003, 0.21, 1)}


def _visible(key, obj, mode, table, attached, lock):
    if mode in ("body", "cloth"):
        body = key.startswith(("Body.", "Face.", "Hand."))
        return body or (
            mode == "cloth"
            and obj.get("astra_role") in {"shirt", "jacket", "skirt", "lining", "tights", "boot", "sole"}
        )
    hair = key.startswith("Hair.") or key in attached or key.startswith(("Emblem.hair.", "Emblem.Hair."))
    if not hair:
        return True
    if mode in ("bare", "bare_color", "clean", "exposed", "contrast"):
        return False
    tag = attached.get(key, key.split(".")[1])
    if mode == "without":
        return tag != lock
    if mode == "solo":
        return key == "Hair.Cap" or tag == lock
    if mode in ("primary", "masses"):
        return key == "Hair.Cap" or table.get(tag, {}).get("rank") in (
            ("primary",) if mode == "primary" else ("primary", "secondary")
        )
    return True


def _tint(mode, source):
    color = source.diffuse_color[:] if mode == "clean" else TINTS[mode]
    mat = bpy.data.materials.new("Astra study • " + mode)
    mat.diffuse_color = color
    if not mat.use_nodes:
        mat.use_nodes = True
    graph = mat.node_tree
    graph.nodes.clear()
    light = graph.nodes.new("ShaderNodeEmission")
    light.inputs["Color"].default_value = color
    output = graph.nodes.new("ShaderNodeOutputMaterial")
    graph.links.new(light.outputs[0], output.inputs["Surface"])
    return mat


def _material(source, mode, owned, lights):
    if mode in TINTS or mode == "clean":
        clone = _tint(mode, source)
        owned.append(clone)
        return clone
    if not source or not source.use_nodes or not source.node_tree:
        return None
    nodes = source.node_tree.nodes
    if not nodes.get("Astra • Key") or (mode == "matte" and not nodes.get("Shine")):
        return None
    clone = source.copy()
    owned.append(clone)
    graph = clone.node_tree
    nodes = graph.nodes
    if mode == "relit":
        old = nodes["Astra • Key"].node_tree
        if old not in lights:
            new = lights[old] = old.copy()
            direction = new.nodes["Light direction"].inputs[0]
            v = list(direction.default_value)
            v[0] = -v[0] if abs(v[0]) > 0.02 else 0.6
            direction.default_value = v
        nodes["Astra • Key"].node_tree = lights[old]
    else:
        # Bypass only the chosen lighting operations. Keep the SVG/UV layers,
        # vertex tint, baked occlusion and the independent outline material.
        upstream = nodes["Shine" if mode == "matte" else "Pigment"].inputs[0]
        emission = next((n for n in nodes if n.type == "EMISSION"), None)
        if not upstream.is_linked or emission is None:
            raise ValueError("Missing Atelier pigment connection on " + source.name)
        graph.links.new(upstream.links[0].from_socket, emission.inputs["Color"])
    return clone


def _restore_slot(obj, link, source):
    slot = obj.material_slots[0]
    slot.material = source if link == "OBJECT" else None
    slot.link = link


@contextmanager
def variant(context, arm, parts, info, mode, lock):
    cache, lights, owned = {}, {}, []
    if mode in ("primary", "masses", "solo", "without"):
        table = strand.lookup(info)
    else:
        table = {}
    attached = strand.attachments(info)
    for k, data in info.get("extensions", {}).get("garments", {}).items():
        if data["anchor"].startswith("Hair."):
            attached[k] = data["anchor"].split(".")[1]
    shader = "color" if mode in ("bare_color", "clean") else mode
    stats = dict(hidden=0, materials=0, outlines=0)
    try:
        with ExitStack() as undo:
            if mode in EXPRESSIONS:
                for k in channels(arm):
                    undo.callback(arm.__setitem__, k, arm[k])
                expression(arm, EXPRESSIONS[mode])
            for k, obj in parts.items():
                if obj.hide_render:
                    continue
                if not _visible(k, obj, mode, table, attached, lock):
                    undo.callback(setattr, obj, "hide_render", False)
                    obj.hide_render = True
                    stats["hidden"] += 1
                    continue
                if mode == "no_ink":
                    for m in obj.modifiers:
                        if m.type == "SOLIDIFY" and m.name.startswith("Atelier • Line") and m.show_render:
                            undo.callback(setattr, m, "show_render", True)
                            m.show_render = False
                            stats["outlines"] += 1
                if shader not in ("matte", "relit", "color", *TINTS):
                    continue
                if mode == "matte" and obj.get("astra_role") != "hair":
                    continue
                if mode == "contrast" and k != "Body.Skin":
                    continue
                if not obj.material_slots:
                    continue
                slot = obj.material_slots[0]
                original = slot.material
                effect = "clean" if mode == "clean" and k == "Face.Head" else shader
                token = (effect, None if effect in TINTS else original)
                if token not in cache:
                    cache[token] = _material(original, effect, owned, lights)
                if cache[token]:
                    undo.callback(_restore_slot, obj, slot.link, original)
                    slot.link = "OBJECT"
                    obj.material_slots[0].material = cache[token]
                    stats["materials"] += 1
            if shader in ("matte", "relit", "color", *TINTS) and not stats["materials"]:
                raise ValueError("No compatible Atelier material for " + mode)
            if mode == "no_ink" and not stats["outlines"]:
                raise ValueError("No enabled Atelier outline shell. Use a different study.")
            if mode in EXPRESSIONS:
                stats["expression"] = EXPRESSIONS[mode]
            context.view_layer.update()
            yield stats
    finally:
        for material in owned:
            bpy.data.materials.remove(material)
        for tree in lights.values():
            bpy.data.node_groups.remove(tree)
        if mode in EXPRESSIONS:
            arm.update_tag()
        context.view_layer.update()


@contextmanager
def projection(context, mode, cam, head):
    """Keep the axial plane through the head the same size, varying only perspective."""
    if mode not in ("near", "far"):
        yield cam
        return
    data = cam.data
    if data.type != "ORTHO" or data.shift_x or data.shift_y:
        raise ValueError("Use centered Atelier orthographic cameras for the lens study")
    axis = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
    center = Vector((head.max(0) + head.min(0)) * 0.5)
    origin = cam.matrix_world.translation
    anchor = origin + axis * (center - origin).dot(axis)
    fraction = 1.55 if mode == "near" else 7.0
    clone = data.copy()
    shot = bpy.data.objects.new("Atelier • Lens study", clone)
    try:
        context.scene.collection.objects.link(shot)
        clone.type = "PERSP"
        clone.sensor_fit = "AUTO"
        clone.lens = clone.sensor_width * fraction
        shot.location = anchor - axis * (fraction * data.ortho_scale)
        shot.rotation_euler = cam.matrix_world.to_quaternion().to_euler()
        context.view_layer.update()
        yield shot
    finally:
        bpy.data.objects.remove(shot, do_unlink=True)
        bpy.data.cameras.remove(clone)
