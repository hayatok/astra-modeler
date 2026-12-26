# SPDX-License-Identifier: GPL-3.0-or-later
"""World-space edits with explicit, acyclic follow relationships and rollback."""

from collections import OrderedDict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler
from mathutils.bvhtree import BVHTree

from .edit import _coordinates, _set, pick
from .projection import barycentric
from .scene import array, local_vertices, transform, unit
from .spec import Index, boolean_flags, keys, number, vector


class Changes:
    """Restore on exit unless committed. Never save a file or push an undo step here."""

    def __init__(self, context):
        if context.mode != "OBJECT":
            raise ValueError("Use Object Mode")
        self.context = context
        self.originals = OrderedDict()
        self.committed = False
        self.created = []
        self.meshes = []
        self.colors = {}
        self.collections = []
        self.properties = []
        self.replaced = set()
        self.vertex_budget = 2_000_000

    def __enter__(self):
        return self

    def _editable(self, obj):
        mesh = obj.data
        if (
            obj.library
            or mesh.library
            or obj.override_library
            or mesh.shape_keys
            or getattr(mesh, "override_library", None)
            or getattr(obj, "is_editable", True) is False
        ):
            raise ValueError(f"{obj.name}: use a local mesh without shape keys")
        return mesh

    def metadata(self, owner, key, value):
        self.properties.append((owner, key, key in owner, owner.get(key)))
        owner[key] = value

    def swap(self, obj, duplicate):
        mesh = self._editable(obj)
        self.replaced.add(mesh)
        if obj.name not in self.originals:
            self.originals[obj.name] = (obj, mesh, local_vertices(mesh))
        obj.data = duplicate

    def stage(self, obj):
        """Topology operations must never change the rollback copy."""
        mesh = self._editable(obj)
        if obj.name not in self.originals:
            self.originals[obj.name] = (obj, mesh, local_vertices(mesh))
        duplicate = mesh.copy()
        self.meshes.append(duplicate)
        obj.data = duplicate

    def write(self, obj, coords):
        mesh = self._editable(obj)
        new = np.ascontiguousarray(coords, np.float32)
        if new.shape != (len(mesh.vertices), 3) or not np.isfinite(new).all():
            raise ValueError("Invalid target positions")
        if obj.name not in self.originals:
            self.originals[obj.name] = (obj, mesh, local_vertices(mesh))
            if mesh.users > 1:
                copy = mesh.copy()
                self.meshes.append(copy)
                obj.data = copy
        _set(obj.data, new)

    def commit(self):
        self.context.view_layer.update()
        self.committed = True

    def __exit__(self, typ, val, tb):
        if self.committed and typ is None:
            for mesh in self.replaced:
                if mesh.users == 0:
                    bpy.data.meshes.remove(mesh)
            return
        for owner, key, exists, previous in reversed(self.properties):
            if exists:
                owner[key] = previous
            elif key in owner:
                del owner[key]
        for obj, mesh, points in reversed(list(self.originals.values())):
            if obj.data != mesh:
                obj.data = mesh
            if not np.array_equal(local_vertices(mesh), points):
                _set(mesh, points)
        for obj in reversed(self.created):
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in self.meshes:
            if mesh.users == 0:
                bpy.data.meshes.remove(mesh)
        for mat in self.colors.values():
            if mat.users == 0:
                bpy.data.materials.remove(mat)
        for coll in reversed(self.collections):
            bpy.data.collections.remove(coll)
        self.context.view_layer.update()


class Body:
    def __init__(self, obj):
        if obj.modifiers:
            raise ValueError(f"{obj.name}: bake modifiers on a copy for linked world-space edits")
        self.obj = obj
        self.matrix = np.array(obj.matrix_world, dtype=float)
        if np.linalg.matrix_rank(self.matrix[:3, :3]) != 3:
            raise ValueError("Singular transform: " + obj.name)
        self.raw = local_vertices(obj.data)
        self.before = transform(self.raw, self.matrix)
        if not len(self.before) or not np.isfinite(self.before).all():
            raise ValueError("Invalid source geometry: " + obj.name)
        self.after = None
        self.follower = None
        self.faces = None

    def move(self, coords):
        if coords.shape != self.before.shape or not np.isfinite(coords).all():
            raise ValueError("Non-finite or missing geometry")
        raw = self.raw.copy()
        affected = np.any(coords != self.before, axis=1)
        raw[affected] = transform(coords[affected], np.linalg.inv(self.matrix))
        if not np.isfinite(raw).all():
            raise ValueError("Positions out of range")
        self.after = transform(raw, self.matrix)
        self.updated = raw

    def write(self, txn):
        moved = np.any(self.updated != self.raw, axis=1)
        if moved.any():
            txn.write(self.obj, self.updated)
        return dict(
            object=self.obj.name,
            moved=int(moved.sum()),
            max_displacement=float(np.linalg.norm(self.after - self.before, axis=1).max()),
            follower=self.follower,
        )


def _bounds(bodies):
    lo = np.min([o.before.min(0) for o in bodies], axis=0)
    hi = np.max([o.before.max(0) for o in bodies], axis=0)
    return (lo + hi) * 0.5


def _region(points, rule):
    if rule is None:
        return np.ones((len(points), 1))
    keys(rule, ("center", "radius", "hardness", "bounds", "feather"), location="region")
    if "bounds" in rule:
        if {"center", "radius", "hardness"} & rule.keys():
            raise ValueError("For a box use bounds and feather only")
        lo, hi = map(vector, rule["bounds"])
        if np.any(np.array(lo) > hi):
            raise ValueError("Bounds in the wrong order")
        feather = number(rule.get("feather", 0), 0)
        d = np.max(np.maximum(np.array(lo) - points, points - hi), axis=1)
        t = (d > 0).astype(float) if not feather else np.clip(d / feather, 0, 1)
    else:
        if "feather" in rule:
            raise ValueError("Round regions use hardness, not feather")
        center = np.array(vector(rule["center"]))
        radii = rule["radius"]
        r = np.array(vector(radii) if isinstance(radii, list) else [number(radii)] * 3)
        if np.any(r <= 1e-9):
            raise ValueError("Use positive X, Y and Z radii")
        hardness = number(rule.get("hardness", 0), 0, 1)
        t = np.linalg.norm((points - center) / r, axis=1)
        t = np.clip((t - hardness) / max(1.0 - hardness, 1e-12), 0.0, 1.0)
    return (1.0 - t * t * (3.0 - 2.0 * t))[:, None]


def _field(index, bodies, rule):
    pivot = np.asarray(vector(rule["pivot"])) if "pivot" in rule else _bounds(bodies)
    delta = np.asarray(vector(rule.get("move", [0.0, 0.0, 0.0])))
    if "align_to" in rule:
        other = [Body(index.all[n]) for n in index.resolve(rule["align_to"])]
        axes = rule.get("axes", "xyz")
        if not axes or set(axes) - set("xyz"):
            raise ValueError("Use axes x, y, z or any combination")
        delta = delta + (_bounds(other) - _bounds(bodies)) * np.array([k in axes for k in "xyz"])
    elif "axes" in rule:
        raise ValueError("axes requires align_to")
    scale = np.asarray(vector(rule.get("scale", [1.0, 1.0, 1.0])))
    if np.any(scale <= 0):
        raise ValueError("Scale must be positive")
    rotate = np.asarray(Euler(np.deg2rad(vector(rule.get("rotate", [0.0, 0.0, 0.0]))), "XYZ").to_matrix())

    def field(points):
        relative = points - pivot
        target = (relative * scale) @ rotate.T
        return points + _region(points, rule.get("region")) * (target - relative + delta)

    return field


def _plane(points):
    a, b, c = points.transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    if np.min(np.linalg.norm(normal, axis=1)) <= 1e-15:
        raise ValueError("Cannot bind to a collapsed triangle")
    u = unit(b - a)
    w = unit(normal)
    return np.stack([u, np.cross(w, u), w], axis=1)


def rigid_residual(before, after):
    """Fit a proper rigid transform to corresponding vertices, without allowing scale."""
    source = np.asarray(before, float)
    target = np.asarray(after, float)
    source = source - source.mean(0)
    target = target - target.mean(0)
    # Kabsch fit for row vectors. Do not silently treat a reflection as a rotation.
    u, _, vt = np.linalg.svd(source.T @ target)
    if np.linalg.det(u @ vt) < 0:
        u[:, -1] *= -1
    errors = np.linalg.norm(source @ (u @ vt) - target, axis=1)
    diagonal = float(np.linalg.norm(np.ptp(source, axis=0)))
    maximum = float(errors.max())
    return dict(
        maximum=maximum,
        rms=float(np.sqrt(np.mean(errors**2))),
        fraction_of_diagonal=maximum / diagonal if diagonal > 0 else None,
    )


class Binding:
    def __init__(self, body):
        self.body = body
        mesh = body.obj.data
        mesh.calc_loop_triangles()
        self.tri = array(mesh.loop_triangles, "vertices", 3, np.int32)
        if not len(self.tri):
            raise ValueError("A surface follower needs a driver with faces")
        self.tree = BVHTree.FromPolygons(body.before, self.tri, all_triangles=True)

    def follow(self, points, kind, link):
        body = self.body
        maximum = number(link.get("max_distance", 1e8), 0)
        coords = points if kind == "surface" else points.mean(0, keepdims=True)
        nearest = [self.tree.find_nearest(p) for p in coords]
        if any(hit[0] is None for hit in nearest):
            raise ValueError("No surface for attachment")
        d = np.asarray([hit[3] for hit in nearest])
        if np.max(d) > maximum:
            raise ValueError(
                f"Follower is too far from {body.obj.name}: {float(np.max(d)):.6g} > {maximum}"
            )
        hits = np.asarray([hit[0] for hit in nearest])
        ids = self.tri[[hit[2] for hit in nearest]]
        src, dst = body.before[ids], body.after[ids]
        wa = barycentric(hits, *src.transpose(1, 0, 2))
        src_center = np.einsum("ij,ijk->ik", wa, src)
        dst_center = np.einsum("ij,ijk->ik", wa, dst)
        if kind == "translate":
            return points + (dst_center - src_center)
        f0, f1 = _plane(src), _plane(dst)
        # Parallel local frames: preserve offsets in world units, even under scale.
        local = np.einsum("ni,nji->nj", points - src_center, f0)
        target = dst_center + np.einsum("ni,nij->nj", local, f1)
        same = np.all(src == dst, axis=(1, 2))
        return np.where(same[:, None], points, target)


def _relations(index, roots, steps):
    """Only apply relations whose source is active. A mesh is never moved twice per step."""
    moved = set(roots)
    links = []
    for rel in steps:
        keys(
            rel,
            (
                "source",
                "targets",
                "mode",
                "max_distance",
                "strength",
                "axis",
                "plane",
                "label",
                "max_shape_error",
            ),
            ("source", "targets"),
            "link",
        )
        hits = index.resolve(rel["source"])
        if len(hits) != 1:
            raise ValueError("Each relationship needs exactly one driver")
        links.append((hits[0], index.resolve(rel["targets"]), rel))
    result = []
    pending = links
    while pending:
        remain = []
        for source, dest, rel in pending:
            if source not in moved:
                remain.append((source, dest, rel))
                continue
            if not moved.isdisjoint(dest):
                raise ValueError(
                    "Cyclic or duplicate linked edit: " + ", ".join(sorted(moved.intersection(dest)))
                )
            moved.update(dest)
            result.append((source, dest, rel))
        if len(remain) == len(pending):
            break
        pending = remain
    return result


def step(context, txn, index, op, root):
    if not isinstance(op, dict):
        raise ValueError("Expected a step object")
    if "targets" in op and not op["targets"]:
        raise ValueError("Specify the targets")
    boolean_flags(op, "links")
    common = {"links", "followers", "label"}
    if "reflect" in op or "seat" in op:
        from .character.deform import reflect, seat

        action = "reflect" if "reflect" in op else "seat"
        keys(op, ("label", "targets", action, "links"), ("targets",), action + " edit")
        if not op["targets"]:
            raise ValueError("Specify the targets")
        sources = index.resolve(op["targets"])
        if op.get("links", True) is not False and any(
            set(sources).intersection(index.resolve(rel["source"])) for rel in index.project.data["links"]
        ):
            raise ValueError("Select the related details explicitly and disable links for this step")
        pieces = [Body(index.all[n]) for n in sources]
        if action == "reflect":
            report = reflect(pieces, op[action], txn)
        else:
            details = seat(pieces, index, op[action])
            report = [dict(**b.write(txn), seat=d) for b, d in zip(pieces, details)]
        context.view_layer.update()
        return dict(label=op.get("label"), objects=report, total=sum(r["moved"] for r in report))
    if "pick" in op:
        keys(op, common | {"pick", "tool", "params"}, ("pick", "tool"), "pick edit")
        args = dict(op["pick"])
        keys(
            args,
            ("source", "view", "at", "pixel", "mode", "radius", "hardness", "max_projection", "expect"),
            ("source", "view"),
            "pixel selection",
        )
        if ("at" in args) == ("pixel" in args):
            raise ValueError("Choose one pixel with at or pixel")
        if "at" in args:
            args["pixel"] = args.pop("at")
        source = Path(root) / args.pop("source")
        selected = pick(context, source, **args)
        name = selected.part.obj.name
        sources = [name]
        body = Body(index.all[name])
        new, _ = _coordinates(selected, op["tool"], **op.get("params", {}))
        body.after = transform(new, body.matrix)
        body.updated = new
        bodies = {name: body}
        field = None
    else:
        keys(
            op,
            common
            | (
                {"targets", "sculpt"}
                if "sculpt" in op
                else {"targets", "profile"}
                if "profile" in op
                else {"targets", "move", "scale", "rotate", "pivot", "region", "align_to", "axes"}
            ),
            ("targets",),
            "edit",
        )
        sources = index.resolve(op["targets"])
        bodies = {n: Body(index.all[n]) for n in sources}
        if "sculpt" in op:
            from .character.deform import handles, validate_stretch

            field = handles(op["sculpt"])
        elif "profile" in op:
            from .character.profiles import profile

            field = profile(op["profile"])
        else:
            field = _field(index, list(bodies.values()), op)
        for b in bodies.values():
            b.move(field(b.before))
    relations = []
    if op.get("links", True):
        relations.extend(index.project.data["links"])
    for r in op.get("followers", []):
        if "source" not in r and len(sources) != 1:
            raise ValueError("Select a driver for the follower group")
        relations.append({"source": "=" + sources[0], **r})
    for source, targets, rel in _relations(index, sources, relations):
        driver = bodies[source]
        mode = rel.get("mode", "surface")
        strength = number(rel.get("strength", 1.0), 0, 1)
        if mode not in ("surface", "rigid", "field", "translate", "mirror"):
            raise ValueError("Choose surface, rigid, translate, field or mirror")
        if mode in ("field", "mirror") and (field is None or source not in sources):
            raise ValueError("A direct transform is needed to mirror or repeat a field")
        if mode in ("surface", "rigid", "translate") and driver.faces is None:
            driver.faces = Binding(driver)
        for target in targets:
            b = bodies[target] = Body(index.all[target])
            if mode == "field":
                dst = field(b.before)
            elif mode == "mirror":
                axis = rel.get("axis", "x")
                if axis not in {"x", "y", "z"}:
                    raise ValueError("Mirror axis must be x, y or z")
                axis = "xyz".index(axis)
                plane = number(rel.get("plane", 0))
                xyz = b.before.copy()
                xyz[:, axis] = 2 * plane - xyz[:, axis]
                dst = field(xyz)
                dst[:, axis] = 2 * plane - dst[:, axis]
            else:
                dst = driver.faces.follow(b.before, mode, rel)
            b.move(b.before + (dst - b.before) * strength)
            error = rigid_residual(b.before, b.after)
            b.follower = dict(driver=source, mode=mode, shape_error=error)
            if "max_shape_error" in rel:
                limit = number(rel["max_shape_error"], 0, name="max_shape_error")
                if error["maximum"] > limit:
                    raise ValueError(
                        f"{target}: shape error {error['maximum']:.6g} exceeds {limit:.6g} world units. "
                        "For hardware use rigid or translate at full strength."
                    )
    if "sculpt" in op:
        for b in bodies.values():
            validate_stretch(b, op["sculpt"])
    report = [b.write(txn) for b in bodies.values()]
    context.view_layer.update()
    if not any(r["moved"] for r in report if not r["follower"]):
        raise ValueError("No driver vertices changed. Check the region and transform.")
    return dict(label=op.get("label"), objects=report, total=sum(r["moved"] for r in report))


def execute(context, txn, project, recipe, root):
    from .forms import construct

    keys(recipe, ("shapes", "steps", "character", "label"), location="recipe")
    steps = recipe.get("steps", [])
    shapes = recipe.get("shapes", [])
    if not steps and not shapes and "character" not in recipe:
        raise ValueError("An edit recipe needs shapes, character or steps")
    if not isinstance(steps, list) or len(steps) > 256:
        raise ValueError("Use at most 256 steps")
    result = dict(created=[], steps=[])
    if "character" in recipe:
        from .character.construct import construct as make_character

        result["created"], result["character"] = make_character(context, txn, recipe["character"])
    if shapes:
        result["created"].extend(construct(context, txn, shapes, project))
    index = Index(context, project)
    for op in steps:
        result["steps"].append(step(context, txn, index, op, root))
    # Keep the complete measurements in each step. The largest relative change
    # is an inspection aid. A deformable strip is allowed to change shape.
    summaries = []
    for i, entry in enumerate(result["steps"]):
        for obj in entry["objects"]:
            linked = obj["follower"]
            if linked and linked["shape_error"]["fraction_of_diagonal"] is not None:
                summaries.append(dict(object=obj["object"], step=i + 1, **linked))
    if summaries:
        result["largest_follower_change"] = max(
            summaries, key=lambda row: row["shape_error"]["fraction_of_diagonal"]
        )
    return result
