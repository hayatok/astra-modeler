# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared orthographic camera, CPU ray queries and material previews for v2."""

import math
import struct
from dataclasses import dataclass
from functools import cached_property

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .scene import VIEWS, array, local_vertices, transform, unit
from .spec import Index, integer, keys, number, vector


def triangle_tree(points, triangles):
    """Avoid per-row NumPy objects in Blender's sequence converter on large geometry.

    Pass the same native doubles and int32 indices. Blender consumes each iterator
    in sequence. Limit the temporary tuple array on very large assemblies and
    keep the ordinary path for other dtypes, layouts and small objects.
    """
    if (
        512 <= len(triangles) <= 1_100_000
        and len(points) <= 1_100_000
        and points.dtype == np.float64
        and triangles.dtype == np.int32
        and points.flags.c_contiguous
        and triangles.flags.c_contiguous
        and points.shape[1:] == triangles.shape[1:] == (3,)
    ):
        return BVHTree.FromPolygons(
            struct.iter_unpack("=3d", points),
            struct.iter_unpack("=3i", triangles),
            all_triangles=True,
        )
    return BVHTree.FromPolygons(points, triangles, all_triangles=True)


def angles(view):
    if isinstance(view, str):
        if view not in VIEWS:
            raise ValueError(f"Unknown view {view!r}, use {list(VIEWS)} or yaw and pitch.")
        x, y, z = VIEWS[view]
        return (
            math.degrees(math.atan2(x, -y)) if x or y else 0.0,
            math.degrees(math.atan2(z, math.hypot(x, y))),
            0.0,
        )
    keys(view, ("yaw", "pitch", "roll"), ("yaw",), "angle")
    return (
        number(view["yaw"]),
        number(view.get("pitch", 0), -90, 90, "pitch"),
        number(view.get("roll", 0)),
    )


def basis(view):
    yaw, pitch, roll = map(math.radians, angles(view))
    s, c = math.sin(yaw), math.cos(yaw)
    eye = np.array([s * math.cos(pitch), -c * math.cos(pitch), math.sin(pitch)])
    right = np.array([c, s, 0.0])
    up = np.cross(eye, right)
    return np.array(
        [right * math.cos(roll) + up * math.sin(roll), up * math.cos(roll) - right * math.sin(roll), eye]
    )


@dataclass
class Camera:
    view: object
    center: object
    scale: float
    width: int
    height: int
    distance: float

    def __post_init__(self):
        self.axes = basis(self.view)
        self.distance = number(float(self.distance), 1e-9, 1e12, "camera distance")
        self.center = np.asarray(vector(np.asarray(self.center).tolist()), dtype=float)
        self.scale = number(float(self.scale), 1e-9, 1e9, "pixels per world unit")
        integer(self.width, 8, 4096, "view width")
        integer(self.height, 8, 4096, "view height")
        self.origin = np.array([self.width / 2, self.height / 2])
        self.step = np.array([self.scale, -self.scale])

    @classmethod
    def fit(cls, points, view, size=320, padding=1.14, distance=100, center=None, span=None):
        integer(size, 32, 2048, "view size")
        padding = number(padding, 1, 10, "padding")
        center = (points.min(0) + points.max(0)) / 2 if center is None else np.array(center)
        if span is None:
            span = 2 * np.max(np.abs((points - center) @ basis(view)[:2].T)) * padding
        if span < 1e-10:
            raise ValueError("Cannot frame a point or empty part")
        return cls(view, center, size / span, size, size, distance)

    def record(self):
        return dict(
            view=self.view,
            center=self.center.tolist(),
            scale=float(self.scale),
            width=self.width,
            height=self.height,
            distance=float(self.distance),
        )

    def project(self, points):
        return ((np.asarray(points) - self.center) @ self.axes[:2].T) * self.step + self.origin

    def lift(self, pixels):
        return ((np.asarray(pixels) - self.origin) / self.step) @ self.axes[:2] + self.center

    def delta(self, px):
        return (np.asarray(px) / self.step) @ self.axes[:2]

    def rect(self, points, extra=1):
        p = self.project(points)
        a, b = np.floor(p.min(0) - extra).astype(int), np.ceil(p.max(0) + extra).astype(int)
        x, y = np.maximum(a, 0)
        z, w = np.minimum(b, [self.width, self.height])
        return list(map(int, (x, y, z, w)))

    def rays(self, tree, rect=None, pixels=None):
        """Return triangle IDs and distances. NaN/inf never written to reports."""
        cast = tree.ray_cast
        eye = Vector(self.axes[2])
        towards = -eye
        start = Vector(self.center) + eye * self.distance
        dx = Vector(self.axes[0]) / self.scale
        dy = -Vector(self.axes[1]) / self.scale
        base = start + dx * (0.5 - self.origin[0]) + dy * (0.5 - self.origin[1])
        if pixels is not None:
            tri = np.full(len(pixels), -1, np.int32)
            z = np.full(len(pixels), np.inf, np.float32)
            for i, (x, y) in enumerate(pixels.tolist()):
                _, _, index, d = cast(base + dx * x + dy * y, towards)
                if index is not None:
                    tri[i], z[i] = index, d
            return tri, z
        tri = np.full((self.height, self.width), -1, np.int32)
        z = np.full(tri.shape, np.inf, np.float32)
        x0, y0, x1, y1 = rect or (0, 0, self.width, self.height)
        row = [base + dx * x for x in range(x0, x1)]
        for y in range(y0, y1):
            offset = dy * y
            for x, col in enumerate(row, x0):
                _, _, index, d = cast(col + offset, towards)
                if index is not None:
                    tri[y, x] = index
                    z[y, x] = d
        return tri, z


def to_srgb(values):
    a = np.clip(values, 0.0, 1.0)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def linear(colors):
    c = np.clip(colors, 0.0, 1.0)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _pigment(mat):
    if not mat:
        return (0.62, 0.67, 0.72)
    if mat.node_tree and (bpy.app.version >= (5, 0, 0) or mat.use_nodes):
        node = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if node:
            f = node.inputs.get("Base Color")
            if f and not f.is_linked:
                return tuple(f.default_value[:3])
    return tuple(mat.diffuse_color[:3])


class Surface:
    """Owned arrays only. Evaluated datablocks never survive a dependency graph update."""

    def __init__(self, obj, graph, geometry="evaluated", paint=True):
        ev = obj.evaluated_get(graph)
        base = geometry == "base"
        mesh = obj.data if base else ev.to_mesh()
        self.name = obj.name
        try:
            if not mesh or not mesh.polygons:
                raise ValueError(f"{self.name}: no mesh faces")
            mat = np.asarray(ev.matrix_world)
            self.points = transform(local_vertices(mesh), mat)
            if not np.all(np.isfinite(self.points)):
                raise ValueError(f"{self.name}: non-finite world coordinates")
            mesh.calc_loop_triangles()
            self.tris = array(mesh.loop_triangles, "vertices", 3, np.int32)
            if len(self.tris) == 0:
                raise ValueError(f"{self.name}: no triangles")
            self.bounds = np.array([self.points.min(0), self.points.max(0)])
            self.colors = self.normals = None
            if paint:
                loops = array(mesh.loop_triangles, "loops", 3, np.int32)
                cn = array(mesh.corner_normals, "vector", 3)
                if len(cn) == len(mesh.loops):
                    self.normals = unit(cn @ np.linalg.pinv(mat[:3, :3]))[loops].astype(np.float32)
                color = mesh.color_attributes.active_color
                if color and len(color.data) and color.domain in ("POINT", "CORNER"):
                    vals = array(color.data, "color", 4)[:, :3]
                    self.colors = vals[self.tris if color.domain == "POINT" else loops]
                else:
                    palette = np.array(
                        [_pigment(m.material) for m in obj.material_slots] or [(0.56, 0.60, 0.67)],
                        np.float32,
                    )
                    slots = array(mesh.loop_triangles, "material_index", 1, np.int32)
                    self.colors = palette[np.clip(slots, 0, len(palette) - 1), None]
        finally:
            if not base:
                ev.to_mesh_clear()

    @cached_property
    def tree(self):
        return triangle_tree(self.points, self.tris)

    @cached_property
    def areas(self):
        a, b, c = self.points[self.tris].transpose(1, 0, 2)
        return np.linalg.norm(np.cross(b - a, c - a), axis=1) * 0.5


class Geometry:
    """A disposable aggregate tree with a stable triangle to mesh mapping."""

    def __init__(self, items):
        self.items = list(items)
        if not self.items:
            raise ValueError("No visible mesh surfaces")
        self.names = [x.name for x in self.items]
        offsets = np.cumsum([0] + [len(x.points) for x in self.items])
        self.start = np.cumsum([0] + [len(x.tris) for x in self.items])
        if len(self.items) == 1:
            self.points = self.items[0].points
            self.tris = self.items[0].tris
        else:
            self.points = np.concatenate([x.points for x in self.items])
            self.tris = np.concatenate([x.tris + int(i) for x, i in zip(self.items, offsets)])

    @cached_property
    def tree(self):
        if len(self.items) == 1:
            return self.items[0].tree
        return triangle_tree(self.points, self.tris)

    def owners(self, ids):
        return np.searchsorted(self.start[1:], ids, "right")

    def render(self, camera, *, style="paint", background=(247, 248, 250), highlight=None):
        if style not in ("paint", "clay", "normal", "parts"):
            raise ValueError(f"Unsupported style {style}")
        tri, depth = camera.rays(self.tree, rect=camera.rect(self.points))
        rgb = np.full((*tri.shape, 3), background, np.uint8)
        owners = np.full_like(tri, -1)
        rows, cols = np.nonzero(tri >= 0)
        owners[rows, cols] = self.owners(tri[rows, cols])
        key = unit(np.array([-0.47, 0.66, 0.59]))
        half = unit(key + [0, 0, 1])
        marked = set(highlight or ())
        # Sort once by part so even large character assemblies take O(pixels log pixels).
        order = np.argsort(owners[rows, cols], kind="stable")
        y, x = rows[order], cols[order]
        cuts = np.cumsum([0] + np.bincount(owners[y, x], minlength=len(self.items)).tolist())
        for idx, obj in enumerate(self.items):
            for low in range(cuts[idx], cuts[idx + 1], 75000):
                high = min(low + 75000, cuts[idx + 1])
                r, c = y[low:high], x[low:high]
                ids = tri[r, c] - self.start[idx]
                v = obj.points[obj.tris[ids]]
                hit = (
                    camera.lift(np.stack([c + 0.5, r + 0.5], axis=-1))
                    + (camera.distance - depth[r, c, None]) * camera.axes[2]
                )
                a, b, d = v.transpose(1, 0, 2)
                w = barycentric(hit, a, b, d)
                if obj.normals is not None:
                    ns = unit(np.einsum("ij,ijk->ik", w, obj.normals[ids]))
                else:
                    ns = unit(np.cross(b - a, d - a))
                ns = ns @ camera.axes.T
                ns *= np.where(ns[:, 2:3] < 0, -1.0, 1.0)
                if style == "normal":
                    color = 0.5 + 0.5 * ns
                else:
                    if style == "paint" and obj.colors is not None:
                        paint = obj.colors[ids]
                        base = paint[:, 0] if paint.shape[1] == 1 else np.einsum("ij,ijk->ik", w, paint)
                    elif style == "parts":
                        from .observe import PALETTE

                        base = linear(PALETTE[idx % len(PALETTE)] / 255)
                    else:
                        base = np.array([0.58, 0.652, 0.762])
                    lighting = (0.39 + 0.64 * np.maximum(ns @ key, 0) + 0.12 * np.clip(ns[:, 1], 0, 1))[
                        :, None
                    ]
                    spec = (
                        0.091 * np.maximum(ns @ half, 0) ** 34 + 0.024 * (1 - np.clip(ns[:, 2], 0, 1)) ** 3
                    )[:, None]
                    color = to_srgb(base * lighting + spec)
                if marked:
                    if obj.name in marked:
                        color = color * 0.56 + np.array([0.44, 0.22, 0.035])
                    else:
                        color = color * 0.5 + 0.40
                rgb[r, c] = np.rint(color * 255).clip(0, 255).astype(np.uint8)
        return rgb, owners, depth


def barycentric(hits, a, b, c):
    ab, ac, ah = b - a, c - a, hits - a

    def dot(u, v):
        return np.einsum("ij,ij->i", u, v)

    e, f, g, x, y = dot(ab, ab), dot(ab, ac), dot(ac, ac), dot(ab, ah), dot(ac, ah)
    det = np.maximum(e * g - f * f, 1e-40)
    u = (g * x - f * y) / det
    v = (e * y - f * x) / det
    w = np.clip(np.column_stack((1 - u - v, u, v)), 0, 1)
    return w / np.maximum(w.sum(1, keepdims=True), 1e-15)


class World(Index):
    """Lazy scene snapshot shared by analysis tools during one immutable inspection."""

    def __init__(self, context, project=None, geometry="evaluated", paint=True):
        super().__init__(context, project)
        if geometry not in ("base", "evaluated"):
            raise ValueError("geometry must be base or evaluated")
        self.geometry = geometry
        self.paint = paint
        self.graph = context.evaluated_depsgraph_get()
        self._surfaces = {}

    def surface(self, name):
        if name not in self._surfaces:
            self._surfaces[name] = Surface(self.all[name], self.graph, self.geometry, self.paint)
        return self._surfaces[name]

    def group(self, names):
        return Geometry(self.surface(n) for n in sorted(set(names)))

    @cached_property
    def scene(self):
        items = []
        self.skipped = []
        for name in self.names:
            try:
                items.append(self.surface(name))
            except ValueError as e:
                if "no mesh faces" not in str(e) and "no triangles" not in str(e):
                    raise
                self.skipped.append(name)
        return Geometry(items)

    @cached_property
    def bounds(self):
        return np.array([self.scene.points.min(0), self.scene.points.max(0)])

    @cached_property
    def span(self):
        return max(float(np.linalg.norm(self.bounds[1] - self.bounds[0])), 1e-8)

    def distance(self, center):
        return float(np.linalg.norm(np.max(np.abs(self.bounds - center), axis=0))) + max(1.0, self.span)
