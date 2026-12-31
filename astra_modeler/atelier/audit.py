# SPDX-License-Identifier: GPL-3.0-or-later
"""Evaluate the actual Blender meshes, including unscripted sculpt and weight edits.

The body is a single orientable closed surface. The layered costume, hair and
facial applique are deliberately separate, and free edges have narrower checks.
"""

import json
from contextlib import contextmanager

import bmesh
import numpy as np
from mathutils.bvhtree import BVHTree

from ..scene import array, local_vertices, transform
from . import joints
from .edits import BASE_POSES
from .options import status
from .pose import PRESENT_KEYS, channels, set_pose
from .stage import STAMP

BODY = "Body.Skin"
FREEDOM = [
    ("Skirt.Edge", "Sash.Inner"),
    ("Skirt.Edge", "Sash.Outer"),
    ("Skirt.Edge", BODY),
    ("Skirt.Knife", BODY),
    ("Skirt.Lining", BODY),
    ("Skirt.Lip", BODY),
    ("Skirt.Knife", "Shorts.Hem.L"),
    ("Skirt.Knife", "Shorts.Hem.R"),
    ("Skirt.Lining", "Shorts.Hem.L"),
    ("Skirt.Lining", "Shorts.Hem.R"),
    ("Sash.Inner", BODY),
    ("Sash.Outer", BODY),
    ("Boot.L.Upper", "Boot.R.Upper"),
    ("Uniform.Bolero", BODY),
    ("Uniform.Bolero", "Uniform.Top"),
    ("Shorts.Pants", BODY),
    ("Shorts.Pants", "Uniform.Top"),
    ("Arm.L.Cuff", "Arm.R.Cuff"),
    ("Shorts.Hem.L", "Shorts.Hem.R"),
]
# Layers intended to stay clear of a hanging lock in a test pose.
DRAPE = (
    BODY,
    "Uniform.Top",
    "Arm.L.Blouse",
    "Arm.R.Blouse",
    "Uniform.Bolero",
    "Skirt.Knife",
    "Sash.Inner",
    "Sash.Outer",
)
REQUIRED = (
    "Head",
    "Neck",
    "Spine",
    "Hips",
    "Chest",
    *(
        n + "." + s
        for s in ("L", "R")
        for n in ("Shoulder", "UpperArm", "Forearm", "Hand", "Thigh", "Shin", "Foot")
    ),
)


def read_stage(scene):
    try:
        info = json.loads(scene.get(STAMP, "{}"))
    except (ValueError, TypeError) as err:
        raise ValueError("Invalid Atelier metadata") from err
    if not isinstance(info, dict) or info.get("format") != STAMP:
        raise ValueError("Select an Atelier scene")
    return info


def members(scene):
    rigs = [o for o in scene.objects if o.type == "ARMATURE" and o.get("atelier_rig")]
    if len(rigs) != 1:
        raise ValueError("Use a scene containing one Atelier armature")
    parts = {}
    for o in scene.objects:
        k = o.get("astra_piece")
        if not k or o.type != "MESH":
            continue
        if not isinstance(k, str) or k in parts:
            raise ValueError(f"Ambiguous piece identifier on {o.name}")
        parts[k] = o
    if BODY not in parts or "Face.Head" not in parts:
        raise ValueError("Missing the Atelier head or connected body")
    return rigs[0], parts


def connectivity(mesh):
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        bad_edges = sum(not e.is_manifold or not e.is_contiguous for e in bm.edges)
        bad_verts = sum(not v.is_manifold for v in bm.verts)
        remaining = set(bm.verts)
        shells = 0
        while remaining:
            shells += 1
            queue = [remaining.pop()]
            for v in queue:
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w in remaining:
                        remaining.remove(w)
                        queue.append(w)
        return dict(
            components=shells,
            bad_edges=bad_edges,
            bad_vertices=bad_verts,
            vertices=len(bm.verts),
            faces=len(bm.faces),
            quads=sum(len(f.verts) == 4 for f in bm.faces),
            euler=len(bm.verts) - len(bm.edges) + len(bm.faces),
            volume_m3=bm.calc_volume(signed=True),
        )
    finally:
        bm.free()


def bindings(arm, parts):
    trouble = {}
    missing = []
    preserve_volume = []
    highest = 0
    count = 0
    for k, obj in parts.items():
        mods = [m for m in obj.modifiers if m.type == "ARMATURE"]
        if len(mods) != 1 or mods[0].object != arm or not mods[0].show_viewport or not mods[0].show_render:
            missing.append(k)
        if any(m.use_deform_preserve_volume for m in mods):
            preserve_volume.append(k)
        groups = {
            g.index
            for g in obj.vertex_groups
            if g.name in arm.data.bones and arm.data.bones[g.name].use_deform
        }
        errors = 0
        for v in obj.data.vertices:
            weights = [i.weight for i in v.groups if i.group in groups and i.weight > 0]
            highest = max(highest, len(weights))
            if not abs(sum(weights) - 1.0) < 1.0e-5 or len(weights) > 4:
                errors += 1
        count += len(obj.data.vertices)
        if errors:
            trouble[k] = errors
    return dict(
        vertices=count,
        missing_armature=missing,
        preserve_volume=preserve_volume,
        invalid_weights=trouble,
        unsupported_bends=joints.unsupported(arm),
        max_influences=highest,
        bones=len(arm.data.bones),
        missing_bones=sorted((set(REQUIRED) | set(PRESENT_KEYS)) - set(arm.data.bones.keys())),
    )


class Surface:
    """Triangles and BVH of the evaluated deformation, without the ink hull."""

    def __init__(self, obj, deps):
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.data
        xyz = transform(local_vertices(mesh), evaluated.matrix_world)
        if not len(mesh.polygons) or not np.isfinite(xyz).all():
            raise ValueError(obj.name + ": Empty or nonfinite surface")
        faces = array(mesh.loop_triangles, "vertices", 3, np.int32)
        self.tris = faces.tolist()
        # Swept clumps close with one polygon over the first ring. Do not
        # infer the root from vertex numbers on a retopologised piece.
        self.root = None
        if obj.get("astra_role") == "hair":
            cap = mesh.polygons[-1]
            if cap.loop_total >= 7 and set(cap.vertices) == set(range(cap.loop_total)):
                self.root = xyz[: cap.loop_total]
        self.xyz = xyz
        self.tree = BVHTree.FromPolygons(xyz.tolist(), self.tris, all_triangles=True)
        a, b, c = xyz[faces].transpose(1, 0, 2)
        cross = np.cross(b - a, c - a)
        self.zero = int(np.count_nonzero(np.einsum("ij,ij->i", cross, cross) < 1.0e-28))

    def self_hits(self):
        faces = self.tris
        return [
            (a, b) for a, b in self.tree.overlap(self.tree) if a < b and set(faces[a]).isdisjoint(faces[b])
        ]

    def locations(self, pairs):
        return [self.xyz[self.tris[a]].mean(0).round(6).tolist() for a, _ in pairs[:3]]


@contextmanager
def surfaces_only(context, parts):
    lines = [
        m
        for obj in parts.values()
        for m in obj.modifiers
        if m.name == "Atelier • Line" and m.type == "SOLIDIFY" and m.show_viewport
    ]
    try:
        for m in lines:
            m.show_viewport = False
        context.view_layer.update()
        yield
    finally:
        for m in lines:
            m.show_viewport = True
        context.view_layer.update()


@contextmanager
def restore_pose(context, arm):
    states = [
        (
            b,
            b.rotation_mode,
            tuple(b.rotation_quaternion),
            tuple(b.rotation_euler),
            tuple(b.rotation_axis_angle),
            tuple(b.location),
            tuple(b.scale),
        )
        for b in arm.pose.bones
    ]
    try:
        yield
    finally:
        for b, mode, q, angles, axis, loc, scale in states:
            b.rotation_mode = mode
            b.rotation_quaternion = q
            b.rotation_euler = angles
            b.rotation_axis_angle = axis
            b.location = loc
            b.scale = scale
        arm.update_tag()
        context.view_layer.update()


def registered_issues(arm, parts, info):
    """Check the baked contract without loading project files when a scene is reopened."""
    meta = info.get("extensions", {})
    issues = []
    if info["settings"].get("extensions", []) != meta.get("requires", []):
        issues.append("extension_manifest")
    for key, item in meta.get("garments", {}).items():
        for name in (key, item["anchor"], *item["check_against"]):
            if name not in parts:
                issues.append(name + ".missing")
        if key in parts:
            obj = parts[key]
            influences = {g.group for v in obj.data.vertices for g in v.groups if g.weight > 0}
            used = {g.name for g in obj.vertex_groups if g.index in influences and g.name in arm.data.bones}
            if not used or used - set(item["bones"]):
                issues.append(key + ".binding")
    expected = meta.get("expressions", {})
    if expected:
        try:
            labels = channels(arm)
        except (ValueError, TypeError):
            labels = ()
        driven = dict.fromkeys(expected, 0)
        for obj in parts.values():
            shapes = obj.data.shape_keys
            if not shapes or not shapes.animation_data:
                continue
            for curve in shapes.animation_data.drivers:
                driver = curve.driver
                if curve.mute or driver.type != "AVERAGE" or len(driver.variables) != 1:
                    continue
                target = driver.variables[0].targets[0]
                if target.id != arm or driver.variables[0].type != "SINGLE_PROP":
                    continue
                label = target.data_path[2:-2]
                if label in expected and target.data_path == f'["{label}"]':
                    shape = shapes.key_blocks.get(label)
                    if shape and not shape.mute and curve.data_path == shape.path_from_id("value"):
                        driven[label] += 1
        for label, count in driven.items():
            if label not in labels or not count or count != info["rig"]["expressions"].get(label):
                issues.append(label + ".driver")
    return sorted(set(issues))


def check_pose(context, parts, *, all_pieces=False, locks=None, garments=None):
    context.view_layer.update()
    deps = context.evaluated_depsgraph_get()
    falling = sorted(
        "Hair." + name for name, path in (locks or {}).items() if max(p[2] for p in path) > 161
    )
    falling.extend(
        k for k in parts if k.endswith((".Plait1", ".Plait2")) and k.rsplit(".", 1)[0] in falling
    )
    pairs = FREEDOM + [(name, panel) for name in falling for panel in DRAPE if panel in parts]
    garments = garments or {}
    pairs.extend((k, target) for k, item in garments.items() for target in item["check_against"])
    keys = {k for pair in pairs for k in pair}
    for k, item in garments.items():
        keys.update((k, item["anchor"]))
    anchors = {}
    for key in parts:
        if ".Emblem." not in key or not key.endswith(".Peg"):
            continue
        plate = key[:-3] + "Plate"
        if key.startswith("Boot."):
            support = [key[:7] + "Upper"]
        elif key.startswith("Hair."):
            support = ["Hair.Cap", *("Hair." + k for k in (locks or {}))]
        else:
            support = ["Uniform.Top"]
        anchors[key] = (plate, support)
        keys.update((key, plate, *support))
    surfaces = {k: Surface(o, deps) for k, o in parts.items() if all_pieces or k in keys}
    crossing = {}
    flat = {}
    for k, s in surfaces.items():
        hits = s.self_hits()
        if hits:
            crossing[k] = dict(count=len(hits), examples_m=s.locations(hits))
        if s.zero:
            flat[k] = s.zero
    contact = []
    for u, v in pairs:
        if u in surfaces and v in surfaces:
            hits = surfaces[u].tree.overlap(surfaces[v].tree)
            if hits:
                contact.append(dict(parts=[u, v], count=len(hits), examples_m=surfaces[u].locations(hits)))
    separated = []
    for key, (plate, support) in anchors.items():
        pin = surfaces[key].tree
        if plate not in surfaces or not pin.overlap(surfaces[plate].tree):
            separated.append(plate)
        if not any(k in surfaces and pin.overlap(surfaces[k].tree) for k in support):
            separated.append(key)
    mounts = {}
    for key, item in garments.items():
        anchor = item["anchor"]
        if key in surfaces and anchor in surfaces:
            support = surfaces[anchor].tree
            piece = surfaces[key]
            gap = (
                0.0
                if piece.tree.overlap(support)
                else min(support.find_nearest(point)[3] * 1000 for point in piece.xyz)
            )
            if gap > item["max_gap_mm"]:
                separated.append(key)
            mounts[key] = dict(anchor=anchor, nearest_vertex_mm=round(gap, 5), limit_mm=item["max_gap_mm"])
    result = dict(
        garment_mounts=mounts,
        section_area_ratio=joints.inspect(parts[BODY], deps, surfaces[BODY].xyz),
        checked_posts=len(anchors),
        separated=separated,
        body_self_pairs=crossing.get(BODY, {}).get("count", 0),
        self_intersections=crossing,
        free_edge_contacts=contact,
        degenerate_triangles=flat,
        surfaces_checked=len(surfaces),
    )
    if all_pieces and locks:
        from .coverage import check

        result["hair"] = check(surfaces, locks)
    return result


def inspect(context, *, poses=True):
    scene = context.scene
    info = read_stage(scene)
    arm, parts = members(scene)
    body = connectivity(parts[BODY].data)
    rig = bindings(arm, parts)
    errors = []
    if (
        body["components"] != 1
        or body["bad_edges"]
        or body["bad_vertices"]
        or body["euler"] != 2
        or body["volume_m3"] <= 0
    ):
        errors.append("body_topology")
    if rig["unsupported_bends"]:
        errors.append("joint_rig")
    if rig["invalid_weights"] or rig["missing_armature"] or rig["missing_bones"]:
        errors.append("binding")
    absent = sorted(set(info.get("pieces", ())) - parts.keys())
    if absent:
        errors.append("missing_pieces")
    issues = registered_issues(arm, parts, info)
    if issues:
        errors.append("extensions")
    garments = info.get("extensions", {}).get("garments", {})
    trials = {}
    unavailable = {}
    with surfaces_only(context, parts):
        trials["current"] = check_pose(
            context, parts, all_pieces=True, locks=info.get("locks"), garments=garments
        )
        if poses:
            with restore_pose(context, arm):
                for k in BASE_POSES:
                    try:
                        set_pose(arm, k)
                    except ValueError as exc:
                        errors.append(k + ".rig")
                        unavailable[k] = str(exc)
                        continue
                    trials[k] = check_pose(context, parts, locks=info.get("locks"), garments=garments)
    review = []
    hair = trials["current"].get("hair")
    if hair:
        if hair["detached"]:
            review.append("hair.detached")
        if hair["exposed_roots"]:
            review.append("hair.root_caps")
        if any(row["fraction"] > 0.15 for row in hair["iris_covered"]["0"].values()):
            review.append("hair.eye_overlap")
    for k, trial in trials.items():
        if trial["body_self_pairs"] or BODY in trial["degenerate_triangles"]:
            errors.append(k + ".body")
        ratios = trial["section_area_ratio"]
        if len(ratios) != 4:
            review.append(k + ".joint_markers")
        elif min(ratios.values()) < 0.80 or max(ratios.values()) > 1.25:
            review.append(k + ".joint_area")
        if trial["separated"]:
            review.append(k + ".mounts")
        if trial["free_edge_contacts"]:
            review.append(k + ".clothing")
        if set(trial["self_intersections"]) - {BODY} or set(trial["degenerate_triangles"]) - {BODY}:
            review.append(k + ".pieces")
    return dict(
        status=status(errors, review),
        passed=not errors,
        extensions=info.get("extensions", {}),
        extension_issues=issues,
        hair_budget=info.get("hair_budget"),
        errors=errors,
        review=review,
        body=body,
        rig=rig,
        missing_pieces=absent,
        triangles=sum(len(o.data.loop_triangles) for o in parts.values()),
        meshes=len(parts),
        poses=trials,
        unavailable_poses=unavailable,
        scope="Evaluated body and bindings. Check elbow and knee loop vector areas relative to the bind mesh (review outside 80–125%). Costume warnings cover selected pairs only. Mount checks estimate minimum attachment distance from overlap or the nearest garment vertex. No aesthetic score.",
    )
