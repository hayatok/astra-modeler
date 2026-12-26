# SPDX-License-Identifier: GPL-3.0-or-later
"""Sparse surface handles with compact support and explicit world-space reflection."""

import numpy as np

from ..scene import array, unit
from ..spec import keys, number, vector
from .audit import _axis, plane_normal


def handles(spec):
    """Interpolate displacement at pins exactly. Outside every support the field is zero."""
    keys(spec, ("pins", "radius", "mirror", "plane", "limit", "stretch"), ("pins", "radius"), "sculpt")
    pins = spec["pins"]
    if not isinstance(pins, list) or not 1 <= len(pins) <= 64:
        raise ValueError("Use 1 to 64 control points")
    radius = spec["radius"]
    scale = np.array(vector(radius) if isinstance(radius, list) else [number(radius)] * 3)
    if np.min(scale) < 1.0e-7:
        raise ValueError("Sculpt radii must be positive")
    if "plane" in spec and "mirror" not in spec:
        raise ValueError("A plane needs a mirror axis")
    axis = _axis({"axis": spec["mirror"]}) if "mirror" in spec else None
    plane = number(spec.get("plane", 0))
    points, shifts = [], []
    for p in pins:
        keys(p, ("at", "to", "move", "fixed"), ("at",), "sculpt pin")
        if len(set(p) & {"to", "move", "fixed"}) != 1 or ("fixed" in p and p["fixed"] is not True):
            raise ValueError("Give each handle one target, one move or fixed=true")
        at = np.array(vector(p["at"]))
        shift = np.array(vector(p["to"])) - at if "to" in p else np.array(vector(p.get("move", [0, 0, 0])))
        points.append(at)
        shifts.append(shift)
        if axis is not None:
            if at[axis] == plane:
                if shift[axis] != 0:
                    raise ValueError("A mirrored pin on the plane must stay on that plane")
                continue
            other, delta = at.copy(), shift.copy()
            other[axis] = 2 * plane - at[axis]
            delta[axis] *= -1
            points.append(other)
            shifts.append(delta)
    centers = np.asarray(points)
    limit = number(spec.get("limit", float(scale.max()) * 0.8), 1.0e-9, name="sculpt limit")

    def basis(xyz):
        # Wendland C2, dimension three.
        r = np.linalg.norm((xyz[:, None, :] - centers[None, :, :]) / scale, axis=2)
        return np.maximum(1 - r, 0) ** 4 * (4 * r + 1)

    matrix = basis(centers)
    if not np.isfinite(matrix).all() or np.linalg.cond(matrix) > 1.0e8:
        raise ValueError("Duplicate or nearly coincident pins. Specify only one side for mirror.")
    weights = np.linalg.solve(matrix, shifts)
    if np.max(np.linalg.norm(shifts, axis=1)) > limit:
        raise ValueError("Target exceeds the displacement limit")

    def apply(xyz):
        result = np.array(xyz, dtype=float, copy=True)
        for j in range(0, len(xyz), 4096):
            chunk = result[j : j + 4096]
            move = basis(chunk) @ weights
            if np.any(np.linalg.norm(move, axis=1) > limit):
                raise ValueError("Interpolated displacement exceeds limit")
            chunk += move
        return result

    return apply


def validate_stretch(body, spec):
    """Reject extreme edge stretch or severe local flips before touching the scene."""
    stretch = number(spec.get("stretch", 2.5), 1, 1000, "edge length ratio")
    mesh = body.obj.data
    ep = array(mesh.edges, "vertices", 2, np.int32)
    if not len(ep):
        raise ValueError("No edges to shape")

    def length(pts):
        return np.linalg.norm(pts[ep[:, 0]] - pts[ep[:, 1]], axis=1)

    a, b = length(body.before), length(body.after)
    if np.any((a > b * stretch) | (b > a * stretch)):
        raise ValueError(f"{body.obj.name}: sculpt exceeds permitted stretch. Use a wider radius.")
    mesh.calc_loop_triangles()
    tri = array(mesh.loop_triangles, "vertices", 3, np.int32)

    def normals(pts):
        a, b, c = pts[tri].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    n, m = normals(body.before), normals(body.after)
    if np.any((np.sum(n * m, axis=1) <= 0) & (np.sum(n * n, axis=1) > 1.0e-28)):
        raise ValueError(f"{body.obj.name}: local turn of 90 degrees or more. Reduce the sculpt.")


def reflect(bodies, rule, txn):
    """Reverse winding and transform custom loop normals on a staged copy of each mesh."""
    keys(rule, ("axis", "normal", "plane", "move"), location="reflection")
    direction, plane = plane_normal(rule), number(rule.get("plane", 0))
    shift = np.asarray(vector(rule.get("move", [0, 0, 0])))
    report = []
    for body in bodies:
        obj = body.obj
        old = obj.data
        dst = body.before.copy()
        dst += 2 * (plane - dst @ direction)[:, None] * direction
        body.move(dst + shift)
        if not np.any(body.updated != body.raw):
            raise ValueError("Refusing to reverse faces on the mirror plane")
        normals = None
        if old.has_custom_normals:
            normal = array(old.corner_normals, "vector", 3)
            mat = body.matrix[:3, :3]
            world = normal @ np.linalg.inv(mat)
            world -= 2 * (world @ direction)[:, None] * direction
            normals = unit(world @ mat)
        txn.stage(obj)
        report.append(body.write(txn))
        new = obj.data
        new.flip_normals()
        new.update()
        if normals is not None:
            # Reorder by (face, vertex) instead of relying on a particular Blender loop order.
            order = []
            for f, g in zip(old.polygons, new.polygons):
                source = dict(zip(f.vertices, f.loop_indices))
                order.extend(source[i] for i in g.vertices)
            new.normals_split_custom_set(normals[order].tolist())
            new.update()
    return report


def seat(bodies, index, rule):
    """Translate separate details to a nearby support. Do not infer the anatomical side."""
    from ..projection import World

    keys(rule, ("supports", "max_distance", "embed"), ("supports", "max_distance"), "seat")
    if not rule["supports"]:
        raise ValueError("Select the supports explicitly")
    anchors = index.resolve(rule["supports"])
    if any(b.obj.name in anchors for b in bodies):
        raise ValueError("A detail cannot support itself")
    limit = number(rule["max_distance"], 1.0e-9, name="max_distance")
    embed = number(rule.get("embed", 0), 0, limit, "embed")
    world = World(index.context, index.project, paint=False)
    host = world.group(anchors)
    results = []
    for body in bodies:
        src = world.surface(body.obj.name)
        if host.tree.overlap(src.tree):
            body.move(body.before)
            results.append(dict(already_touching=True))
            continue
        best = None
        for v in body.before:
            co, _, tri, dist = host.tree.find_nearest(v)
            if co is not None and (best is None or dist < best[0]):
                best = dist, np.asarray(co) - v, tri
        if best is None or best[0] < 1.0e-10:
            raise ValueError(f"{body.obj.name}: no reliable seating direction")
        dist, delta, tri = best
        delta *= 1 + embed / dist
        if np.linalg.norm(delta) > limit:
            raise ValueError(f"{body.obj.name}: support beyond max_distance including embed")
        body.move(body.before + delta)
        results.append(
            dict(already_touching=False, vertex_gap=dist, delta=delta.tolist(), support_triangle=int(tri))
        )
    return results
