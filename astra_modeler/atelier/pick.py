# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn ortho render marks into local, guardable edits on real 3D surfaces."""

import hashlib

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

from ..scene import array, local_vertices, transform
from ..spec import boolean_flags, fingerprint, keys, number, vector
from .audit import members, surfaces_only
from .brush import ATTRIBUTE, MAX_LAYERS
from .geometry import Proportions
from .settings import resolve
from .stage import SHOTS


def capture(scene):
    """Guard offline marks against changing the model, pose or camera between runs."""
    arm, parts = members(scene)

    def quant(values):
        return np.rint(np.asarray(values, dtype=float) * 100000).astype(int).tolist()

    neutral = np.allclose(arm.matrix_world, np.eye(4), atol=1.0e-5) and all(
        np.allclose(b.matrix_basis, np.eye(4), atol=1.0e-5) for b in arm.pose.bones
    )
    imprint = dict(
        arm=quant(arm.matrix_world),
        pose={b.name: quant(b.matrix_basis) for b in arm.pose.bones},
        shapes={},
        cams={},
    )
    state = hashlib.sha256()
    for k, obj in sorted(parts.items()):
        mesh = obj.data
        state.update(k.encode("utf-8") + b"\0")
        state.update(local_vertices(mesh).astype("<f4").tobytes())
        state.update(array(mesh.loops, "vertex_index", 1, np.int32).astype("<i4").tobytes())
        state.update(array(mesh.polygons, "loop_total", 1, np.int32).astype("<i4").tobytes())
        attr = mesh.attributes.get(ATTRIBUTE)
        if attr and attr.domain == "POINT" and attr.data_type == "FLOAT_VECTOR":
            state.update(array(attr.data, "vector", 3).astype("<f4").tobytes())
        values = [s.value for s in mesh.shape_keys.key_blocks] if mesh.shape_keys else []
        imprint["shapes"][k] = [quant(obj.matrix_world), bool(obj.hide_render), quant(values)]
        neutral = neutral and np.allclose(obj.matrix_world, np.eye(4), atol=1.0e-5)
    for obj in scene.objects:
        if obj.type == "CAMERA" and obj.get("shot") in SHOTS:
            k = obj["shot"]
            if k in imprint["cams"]:
                raise ValueError("Duplicate camera " + k)
            imprint["cams"][k] = [
                quant(obj.matrix_world),
                obj.data.type,
                obj.get("aspect"),
                quant([obj.data.ortho_scale, obj.data.shift_x, obj.data.shift_y]),
            ]
    imprint["points"] = state.hexdigest()
    return dict(capture_id=fingerprint(imprint), can_move=bool(neutral))


def geometry(context, parts, *, state=None, build=True):
    deps = context.evaluated_depsgraph_get()
    blocks = []
    rest = []
    faces = []
    owners = []
    n = 0
    for k, obj in sorted(parts.items()):
        if obj.hide_render or not obj.visible_camera or obj.name not in context.view_layer.objects:
            continue
        ev = obj.evaluated_get(deps)
        mesh = ev.data
        attr = mesh.attributes.get(ATTRIBUTE)
        if not attr or attr.domain != "POINT" or len(mesh.vertices) != len(attr.data):
            raise ValueError(f"{k} lacks design coordinates. Use a fresh generated model")
        xyz = transform(local_vertices(mesh), ev.matrix_world)
        local = array(attr.data, "vector", 3)
        if not np.isfinite(xyz).all() or not np.isfinite(local).all():
            raise ValueError("Nonfinite vertex coordinates")
        tris = array(mesh.loop_triangles, "vertices", 3, np.int32)
        if state is not None:
            state.update(k.encode() + b"\0")
            state.update(np.rint(xyz * 100000).astype("<i8").tobytes())
            state.update(local.astype("<f4").tobytes())
            state.update(tris.astype("<i4").tobytes())
        if build:
            blocks.append(xyz)
            rest.append(local)
            faces.append(n + tris)
            owners.extend([k] * len(tris))
        n += len(xyz)
    if not n:
        raise ValueError("No selectable surfaces")
    if not build:
        return None
    points = np.concatenate(blocks)
    design = np.concatenate(rest)
    tris = np.concatenate(faces)
    tree = BVHTree.FromPolygons(points.tolist(), tris.tolist(), all_triangles=True)
    return tree, points, design, tris, owners


def request(scene, cell, unit):
    keys(
        cell,
        ("view", "size", "at", "move", "radius", "mirror", "expect", "scope"),
        ("view", "size", "at"),
        "pin",
    )
    boolean_flags(cell, "mirror")
    view = cell["view"]
    if not isinstance(view, str) or view not in SHOTS:
        raise ValueError("Select a named orthographic shot")
    cameras = [o for o in scene.objects if o.type == "CAMERA" and o.get("shot") == view]
    if len(cameras) != 1 or cameras[0].data.type != "ORTHO":
        raise ValueError("Missing or ambiguous orthographic shot " + view)
    cam = cameras[0]
    width, height = vector(cell["size"], 2, "image width and height")
    if not (
        1 <= width <= 4096
        and 8 <= height <= 4096
        and int(height) == height
        and width == max(8, round(height * cam["aspect"]))
    ):
        raise ValueError("Check pixel dimensions for " + view)
    if scene.render.pixel_aspect_x != scene.render.pixel_aspect_y or scene.render.use_border:
        raise ValueError("Use square pixels without a render border")
    if cam.data.shift_x or cam.data.shift_y:
        raise ValueError("Use a centered camera for picking")
    x, y = vector(cell["at"], 2, "pick coordinates")
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("Point outside the source render")
    step = cam.data.ortho_scale / max(width, height)
    rotation = cam.matrix_world.to_quaternion()
    origin = cam.matrix_world.translation + rotation @ Vector(
        ((x + 0.5 - width * 0.5) * step, (height * 0.5 - y - 0.5) * step, 0)
    )
    axis = rotation @ Vector((0.0, 0.0, -1.0))
    move = None
    if "move" in cell:
        dx, dy = vector(cell["move"], 2, "pixel displacement")
        delta = rotation @ Vector((dx, -dy, 0))
        radius = number(cell.get("radius", 32), 1.0, 2048.0, "pixel radius")
        move = dict(
            delta=(np.asarray(delta) * [1.0, 1.0, -1.0] * (step / unit)).round(6).tolist(),
            radius=round(radius * step / unit, 6),
            scope=cell.get("scope", "figure"),
            mirror=cell.get("mirror", False),
        )
    elif any(k in cell for k in ("radius", "mirror", "scope")):
        raise ValueError("Set move to use the brush")
    return origin, axis, move


def intersection(mesh, cell, origin, axis, info, distance=None):
    tree, pts, rest, tris, owners = mesh
    pos, normal, index, dist = (
        tree.ray_cast(origin, axis, distance) if distance is not None else tree.ray_cast(origin, axis)
    )
    if index is None:
        raise ValueError("Pin missed the mesh. Select a point inside the silhouette")
    key = owners[index]
    if "expect" in cell and cell["expect"] != key:
        raise ValueError("Selected " + key + " instead of the expected piece")
    rows = tris[index]
    center = barycentric_transform(pos, *map(Vector, pts[rows]), *map(Vector, rest[rows]))
    lock = key.split(".")[1] if key.startswith("Hair.") else None
    return dict(
        piece=key,
        lock=lock if lock in info.get("locks", {}) else None,
        design_point=np.array(center).round(5).tolist(),
        world_point_m=list(pos),
        normal=list(normal),
        depth_m=dist,
        pin=cell,
    )


def propose(context, info, job, *, layout=None):
    if job.get("format") == "astra-pins-2":
        from .frames import select

        return select(context, info, job), None
    keys(job, ("format", "recipe_id", "capture_id", "pins"), ("format", "pins"), "picks")
    pins = job["pins"]
    if job["format"] != "astra-pins-1" or not isinstance(pins, list) or not 1 <= len(pins) <= MAX_LAYERS:
        raise ValueError("Use astra-pins-1 with 1 to 32 pixel targets")
    cfg = info["settings"]
    stamp = fingerprint(cfg)
    if "recipe_id" in job and job["recipe_id"] != stamp:
        raise ValueError("Pin recipe changed. Pick again on this model")
    moving = any(isinstance(cell, dict) and "move" in cell for cell in pins)
    if moving and ("recipe_id" not in job or "capture_id" not in job):
        raise ValueError("Use recipe_id and capture_id from handoff.json for a move")
    if "capture_id" in job:
        state = capture(context.scene)
        if job["capture_id"] != state["capture_id"]:
            raise ValueError("The view or geometry changed. Pick again on this pose")
        if moving and not state["can_move"]:
            raise ValueError(
                "Propose moves in the bind pose with the original transforms. Posed picks are for inspection"
            )
    _, parts = members(context.scene)
    unit = Proportions(cfg["body"]).unit
    with surfaces_only(context, parts):
        tree, pts, rest, tris, owners = geometry(context, parts)
    edits = []
    selected = []
    for cell in pins:
        origin, axis, move = request(context.scene, cell, unit)
        hit = intersection((tree, pts, rest, tris, owners), cell, origin, axis, info)
        selected.append(hit)
        anchor = hit["design_point"]
        if move is not None:
            edits.append(dict(at=anchor, **move))
    proposal = resolve({**cfg, "sculpt": [*cfg.get("sculpt", []), *edits]}) if edits else None
    result = dict(
        format="astra-selection-1",
        recipe_id=stamp,
        selected=selected,
        new_layers=len(edits),
        note="The proposal is a new procedural draft. Hand edits stay in the source file.",
    )
    if proposal and layout:
        from .portrait import guard

        policy = guard(cfg, proposal, layout)
        if policy:
            result["protection"] = policy
            if policy["blocked"]:
                result["new_layers"] = 0
                return result, None
    return result, proposal
