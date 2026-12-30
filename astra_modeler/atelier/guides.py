# SPDX-License-Identifier: GPL-3.0-or-later
"""Round-trip the unmeshed hair plan as native, editable Blender curve objects."""

import json

import bpy
import numpy as np
from mathutils import Quaternion

from ..character.geometry import rgb
from ..surface.stage import _group
from . import sketch
from .diagram import COLOUR
from .hair import Layout
from .settings import RANK, resolve

STAMP = "astra_hair_drawing"
KEY = "astra_path"
FORMAT = "astra-curves-1"
ORIGIN = np.array([0, 0, 104.0])
SCALE = np.array([0.002, 0.002, -0.002])


def native(group, label, tint, coords, radii, *, closed=False, ink=0.00074):
    shape = bpy.data.curves.new(label, "CURVE")
    shape.dimensions = "3D"
    shape.resolution_u = 8
    shape.bevel_resolution = 1
    shape.bevel_depth = ink
    obj = bpy.data.objects.new(label, shape)
    group.objects.link(obj)
    obj.color = (*rgb(tint).tolist(), 1.0)
    spline = shape.splines.new("BEZIER")
    spline.bezier_points.add(len(coords) - 1)
    spline.use_cyclic_u = closed
    for i, p in enumerate(spline.bezier_points):
        p.co = (np.asarray(coords[i]) - ORIGIN) * SCALE
        p.radius = float(radii[i])
        p.handle_left_type = "AUTO"
        p.handle_right_type = "AUTO"
        p.select_control_point = False
        p.select_left_handle = False
        p.select_right_handle = False
    return obj


def head(group, layout):
    def line(label, pts, loop=True, tint="96AAAC", r=1.0):
        obj = native(group, label, tint, pts, [r] * len(pts), closed=loop, ink=0.00064)
        obj.hide_select = True

    a = np.linspace(0, 2 * np.pi, 32, endpoint=False)
    x, y = np.sin(a), np.cos(a)
    rows = sketch.guides(layout.face)
    for key in ("front", "profile", "equator"):
        line("Head • " + key, rows[key])
    for side in ("L", "R"):
        for name, col, loop in (
            ("eyelid", "C26746", True),
            ("iris", "89512E", True),
            ("brow", "87674E", False),
            ("ear", "96AAAC", True),
        ):
            line(name.title() + " • " + side, rows[name + "." + side], loop, tint=col, r=1.35)
    line("Mouth", rows["mouth"], False, tint="AF7457")
    for label, at in (("Whorl", layout.whorl), ("Part", layout.part), ("Tie", layout.tie)):
        if at:
            line(
                "Anchor • " + label,
                np.asarray(at) + np.column_stack((3 * x, 3 * y, x * 0)),
                tint="303846",
                r=2.8,
            )
    line("Parting", [layout.whorl, layout.part], False, "303846", 1.5)
    if layout.cut and layout.outline:
        for sign, index, label in ((-1, 1, "Right"), (1, 2, "Left")):
            line(
                "Reference • " + label,
                [(sign * row[index], 1.0, row[0]) for row in layout.outline],
                False,
                "009280",
                1.0,
            )


def make(context, settings):
    if context.mode != "OBJECT" or not context.window:
        raise ValueError("Use Object Mode to start a hairstyle")
    cfg = resolve(settings)
    layout = Layout(cfg)
    plan = layout.description()
    source = context.scene
    stores = (bpy.data.scenes, bpy.data.collections, bpy.data.objects, bpy.data.curves)
    before = {o.as_pointer() for store in stores for o in store}
    scene = bpy.data.scenes.new("Atelier • " + cfg["name"] + " • Hair")
    try:
        context.window.scene = scene
        group = _group(scene, "00 • Head guides")
        head(group, layout)
        stages = {rank: _group(scene, f"{i + 1:02d} • " + rank.capitalize()) for i, rank in enumerate(RANK)}
        for key, rec in layout.records.items():
            p = np.array(rec["path"])
            obj = native(stages[rec["rank"]], key, COLOUR[rec["zone"]], p[:, :3], p[:, 3])
            obj[KEY] = key
            obj["rank"] = rec["rank"]
            if key in layout.independent:
                obj["weave"] = rec["weave"]
                obj.id_properties_ui("weave").update(
                    min=0, max=16, description="Braid repeats along this clump (0 for plain)"
                )
            if rec["parent"]:
                obj["parent_clump"] = rec["parent"]
        scene[STAMP] = json.dumps(
            dict(format=FORMAT, settings=cfg, plan_id=plan["plan_id"]), allow_nan=False
        )
        context.view_layer.update()
        reveal(context, "primary")
        for area in context.screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            space.overlay.show_overlays = True
            space.overlay.show_floor = False
            space.overlay.show_axis_x = False
            space.overlay.show_axis_y = False
            space.overlay.show_cursor = False
            space.shading.type = "SOLID"
            space.shading.light = "FLAT"
            space.shading.color_type = "OBJECT"
            view = space.region_3d
            pts = (np.vstack(list(layout.paths.values()))[:, :3] - ORIGIN) * SCALE
            lo, hi = pts.min(0), pts.max(0)
            view.view_location = (lo + hi) * 0.5
            view.view_rotation = Quaternion((1, 0, 0), np.pi / 2)
            view.view_distance = max(0.46, max(hi - lo) * 1.4)
            view.view_perspective = "ORTHO"
            space.clip_start = 0.001
        return scene
    except Exception:
        context.window.scene = source
        new = [o for store in stores for o in store if o.as_pointer() not in before]
        if new:
            bpy.data.batch_remove(new)
        raise


def reveal(context, limit):
    if limit not in RANK or not context.scene.get(STAMP):
        raise ValueError("Select a drawing scene and layer")
    count = 0
    for obj in context.scene.objects:
        if obj.get(KEY):
            show = RANK.index(obj["rank"]) <= RANK.index(limit)
            obj.hide_set(not show)
            if show:
                count += 1
    context.view_layer.update()
    return count


def read(scene):
    data = json.loads(scene.get(STAMP, "{}"))
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("Open an Atelier hairstyle drawing")
    cfg = resolve(data["settings"])
    layout = Layout(cfg)
    if layout.description()["plan_id"] != data["plan_id"]:
        raise ValueError("Hair layout version changed. Load the original recipe and re-create the drawing")
    pending = layout.paths.copy()
    for o in scene.objects:
        k = o.get(KEY)
        if not k:
            continue
        if k not in pending or o.type != "CURVE" or len(o.data.splines) != 1 or o.modifiers:
            raise ValueError("Edit only the original hair curves")
        original = np.asarray(pending.pop(k))
        spline = o.data.splines[0]
        knots = spline.bezier_points
        if len(knots) != len(original) or spline.use_cyclic_u or spline.type != "BEZIER":
            raise ValueError("Keep the control count and an open Bezier curve on " + k)
        if any(p.handle_left_type != "AUTO" or p.handle_right_type != "AUTO" for p in knots):
            raise ValueError("Use automatic handles. Edit the control locations and radii on " + k)
        if knots[-1].radius > 1.0e-6:
            raise ValueError("Keep the final radius zero on " + k)
        if k in layout.independent and o.get("weave", 0) != layout.records[k]["weave"]:
            cfg["lock_style"].setdefault(k, {})["weave"] = o.get("weave", 0)
        path = original.copy()
        changes = False
        for i, p in enumerate(knots):
            xyz = np.asarray(o.matrix_world @ p.co) / SCALE + ORIGIN
            diff = abs(xyz - original[i, :3]) > 5e-5
            if diff.any():
                path[i, :3] = np.where(diff, xyz.round(5), original[i, :3])
                changes = True
            if i < len(knots) - 1 and abs(p.radius - original[i, 3]) > 1.0e-5:
                path[i, 3] = round(p.radius, 5)
                path[i, 4] = round(original[i, 4] * p.radius / original[i, 3], 5)
                changes = True
        if changes:
            cfg["locks"][k] = path.tolist()
    if pending:
        raise ValueError("Missing original clump " + next(iter(pending)))
    checked = resolve(cfg)
    Layout(checked)
    return checked
