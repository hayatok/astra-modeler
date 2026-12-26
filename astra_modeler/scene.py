# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic mesh snapshots. No camera, render settings, or viewport changes."""

import hashlib
from dataclasses import dataclass

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

VIEWS = {
    "front": (0, -1, 0),
    "right": (1, 0, 0),
    "back": (0, 1, 0),
    "left": (-1, 0, 0),
    "top": (0, 0, 1),
    "bottom": (0, 0, -1),
    "iso": (1.3, -2.2, 1.1),
    "rear": (-1.5, 2.3, 0.85),
    "low": (-1.1, -1.8, -0.6),
    "high": (1, 1, 1.9),
}
DEFAULT_VIEWS = ("front", "right", "top", "iso")


def array(seq, field, count=1, dtype=np.float32):
    result = np.empty(len(seq) * count, dtype=dtype)
    seq.foreach_get(field, result)
    return result.reshape((-1, count)) if count != 1 else result


def local_vertices(mesh):
    return array(mesh.vertices, "co", 3)


def transform(pts, matrix):
    matrix = np.asarray(matrix, dtype=float)
    return pts @ matrix[:3, :3].T + matrix[:3, 3]


def topology(mesh):
    return (
        array(mesh.polygons, "loop_start", dtype=np.int32),
        array(mesh.loops, "vertex_index", dtype=np.int32),
    )


def unit(vec):
    return vec / np.maximum(np.linalg.norm(vec, axis=-1, keepdims=True), 1e-16)


@dataclass
class Part:
    obj: object
    world: object
    offset: int
    start: int
    stop: int
    exact: bool


class Snapshot:
    """All visible mesh objects in one world-space BVH. Triangle indices stay private."""

    def __init__(self, context, geometry="evaluated", objects=None):
        if context.mode != "OBJECT":
            raise ValueError("Switch to Object Mode before inspecting the mesh.")
        if geometry not in ("base", "evaluated"):
            raise ValueError("geometry must be base or evaluated")
        if objects is not None and (not isinstance(objects, (tuple, list)) or not objects):
            raise ValueError("objects must be a non-empty list of object names")
        context.view_layer.update()
        graph = context.evaluated_depsgraph_get()
        visible = {
            o.name: o
            for o in context.view_layer.objects
            if o.type == "MESH" and o.visible_get(view_layer=context.view_layer)
        }
        if objects is not None:
            missing = set(objects) - set(visible)
            if missing:
                raise ValueError(f"Missing or invisible mesh objects: {sorted(missing)}")
        self.parts, self.names, self.warnings = [], [], []
        vertices, triangles, faces, normals, part_ids = [], [], [], [], []
        digest = hashlib.sha256(geometry.encode())
        offset, first = 0, 0
        for name in sorted(objects if objects is not None else visible):
            obj = visible[name]
            ev = obj.evaluated_get(graph)
            world = ev.matrix_world.copy()
            mesh = obj.data if geometry == "base" else ev.to_mesh()
            try:
                if not mesh or not len(mesh.polygons):
                    self.warnings.append(f"{name}: empty mesh skipped")
                    continue
                raw = local_vertices(obj.data)
                base_topo = topology(obj.data)
                points = transform(local_vertices(mesh), world)
                if not np.all(np.isfinite(points)):
                    raise ValueError(f"{name}: invalid coordinates")
                mesh.calc_loop_triangles()
                tris = array(mesh.loop_triangles, "vertices", 3, np.int32)
                face_id = array(mesh.loop_triangles, "polygon_index", dtype=np.int32)
                loops = array(mesh.loop_triangles, "loops", 3, np.int32)
                cn = array(mesh.corner_normals, "vector", 3)
                if len(cn) == len(mesh.loops):
                    norm = unit(cn @ np.asarray(world.to_3x3().inverted_safe()))
                    tri_norm = norm[loops]
                else:
                    tri_norm = np.repeat(
                        unit(
                            array(mesh.loop_triangles, "normal", 3)
                            @ np.asarray(world.to_3x3().inverted_safe())
                        )[:, None],
                        3,
                        1,
                    )
                exact = geometry == "base" or (
                    len(points) == len(raw)
                    and all(np.array_equal(a, b) for a, b in zip(base_topo, topology(mesh)))
                )
                if not exact:
                    self.warnings.append(
                        f"{name}: evaluated topology differs. Use base or explicit projection to edit."
                    )
                digest.update(name.encode() + b"\0")
                for buf in (
                    np.asarray(world, np.float32),
                    raw,
                    *base_topo,
                    points.astype(np.float32),
                    tris,
                    face_id,
                    tri_norm.astype(np.float32),
                ):
                    digest.update(str(buf.shape).encode())
                    digest.update(buf.tobytes())
                self.names.append(name)
                part_ids.append(np.full(len(tris), len(self.parts), np.int32))
                self.parts.append(Part(obj, world, offset, first, first + len(tris), exact))
                vertices.append(points)
                triangles.append(tris + offset)
                faces.append(face_id)
                normals.append(tri_norm.astype(np.float32))
                offset += len(points)
                first += len(tris)
            finally:
                if geometry == "evaluated":
                    ev.to_mesh_clear()
        if not triangles:
            raise ValueError("No visible mesh faces in the current view layer.")
        self.signature = digest.hexdigest()
        self.points = np.concatenate(vertices)
        self.tris = np.concatenate(triangles)
        self.part_ids = np.concatenate(part_ids)
        self.faces = np.concatenate(faces)
        self.normals = np.concatenate(normals)
        self.tree = BVHTree.FromPolygons(self.points, self.tris, all_triangles=True)

    def frames(self, views, size, padding=1.14):
        if not views or len(set(views)) != len(views) or set(views) - VIEWS.keys():
            raise ValueError(f"Use unique views from {list(VIEWS)}")
        if not isinstance(size, int) or not 64 <= size <= 2048:
            raise ValueError("size must be an integer from 64 to 2048")
        if not 1.0 <= padding <= 10:
            raise ValueError("padding must be in [1,10]")
        center = (self.points.min(axis=0) + self.points.max(axis=0)) / 2
        frames, span = {}, 0.0
        for view in views:
            eye = Vector(VIEWS[view]).normalized()
            up = Vector((0, 0, 1)) if abs(eye.z) < 0.999 else Vector((0, eye.z, 0))
            right = up.cross(eye).normalized()
            up = eye.cross(right).normalized()
            span = max(span, *np.abs((self.points - center) @ np.array([right, up]).T).max(axis=0))
            frames[view] = dict(
                center=center.tolist(), right=list(right), up=list(up), eye=list(eye), size=size
            )
        width = float(2 * span * padding)
        if width < 1e-8:
            raise ValueError("Cannot frame a mesh with zero projected extent.")
        for f in frames.values():
            f.update(
                width=width,
                distance=float(np.linalg.norm(self.points.max(0) - self.points.min(0)) + 2 * width),
            )
        return frames


def ray(frame, x, y):
    """Pixel centers, top left origin. Shared by renderer and picker."""
    n = frame["size"]
    eye = Vector(frame["eye"])
    origin = Vector(frame["center"]) + eye * frame["distance"]
    step = frame["width"] / n
    origin += Vector(frame["right"]) * ((x + 0.5 - n / 2) * step)
    origin += Vector(frame["up"]) * ((n / 2 - 0.5 - y) * step)
    return origin, -eye


def barycentric(snap, frame, x, y, depths, indices):
    """Blend vertex attributes at the exact visible triangle position."""
    n, step = frame["size"], frame["width"] / frame["size"]
    hit = (
        np.array(frame["center"])
        + (frame["distance"] - depths[:, None].astype(float)) * frame["eye"]
        + ((x[:, None] + 0.5 - n / 2) * step) * frame["right"]
        + ((n / 2 - 0.5 - y[:, None]) * step) * frame["up"]
    )
    a, b, c = snap.points[snap.tris[indices]].transpose(1, 0, 2)
    v0, v1, v2 = b - a, c - a, hit - a

    def dot(p, q):
        return np.einsum("ij,ij->i", p, q)

    aa, ab, ac, bb, bc = dot(v0, v0), dot(v0, v1), dot(v0, v2), dot(v1, v1), dot(v1, v2)
    det = np.maximum(aa * bb - ab * ab, 1e-32)
    u, v = (bb * ac - ab * bc) / det, (aa * bc - ab * ac) / det
    w = np.clip(np.column_stack((1 - u - v, u, v)), 0, 1)
    return w / w.sum(axis=1, keepdims=True)
