# SPDX-License-Identifier: GPL-3.0-or-later
"""Bake short-range local occlusion into pigment, without camera or key-light information."""

import numpy as np
from mathutils.bvhtree import BVHTree

from ..scene import array
from .geometry import unit


def occluder(key):
    if key.startswith("Face."):
        return key == "Face.Head" or key.endswith(".Ear.Shell")
    if ".Lite" in key or ".Thread" in key:
        return False
    return True


def radius(key, role):
    if key == "Face.Head":
        return 14.5
    if key == "Body.Skin":
        return 17.0
    if role == "hair":
        return 9.0
    return 6.5


def bake(figure, objects, amount):
    if not amount:
        return
    points = []
    faces = []
    n = 0
    for key, part in figure.frame.pieces.items():
        if not occluder(key):
            continue
        points.append(part.points)
        faces.extend(tuple(n + i for i in f) for f in part.faces)
        n += len(part.points)
    area = BVHTree.FromPolygons(np.concatenate(points).tolist(), faces)
    unit_length = figure.space.unit
    for key, obj in objects.items():
        role = obj["astra_role"]
        if not occluder(key) or role in ("gold", "glint", "gem", "nail"):
            continue
        part = figure.frame.pieces[key]
        if len(part.points) < 18:
            continue
        normals = array(obj.data.vertices, "normal", 3).astype(float)
        tangent = unit(np.cross(normals, np.eye(3)[np.argmin(abs(normals), axis=1)]))
        bitangent = np.cross(normals, tangent)
        reach = unit_length * radius(key, role)
        sources = part.points + normals * (0.12 * unit_length)
        ao = np.zeros(len(sources))
        # Deterministic rays relative to the local surface. A hidden lash,
        # ambient environment, or imported scene cannot shadow the result.
        directions = [normals]
        for angle in np.arange(6) * np.pi / 3.0:
            directions.append(0.60 * normals + 0.80 * (tangent * np.sin(angle) + bitangent * np.cos(angle)))
        origins = sources.tolist()
        for vectors in directions:
            for i, (p, d) in enumerate(zip(origins, vectors.tolist())):
                distance = area.ray_cast(p, d, reach)[3]
                if distance is not None:
                    ao[i] += (1 - distance / reach) ** 1.15
        ao /= len(directions)
        edges = array(obj.data.edges, "vertices", 2, np.int32)
        u, v = edges.T
        a, b = np.r_[u, v], np.r_[v, u]
        degree = np.bincount(a, minlength=len(ao))
        for _ in range(2):
            ao = 0.53 * ao + 0.47 * np.bincount(a, weights=ao[b], minlength=len(ao)) / np.maximum(1, degree)
        attr = obj.data.color_attributes["Astra.tint"]
        values = array(attr.data, "color", 4)
        warm = [0.42, 0.84, 0.82] if role == "skin" else [0.86, 0.93, 0.78]
        values[:, :3] *= np.maximum(0.22, 1 - (ao[:, None] ** 0.83) * amount * warm)
        attr.data.foreach_set("color", np.ascontiguousarray(values, dtype=np.float32).ravel())
