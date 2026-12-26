# SPDX-License-Identifier: GPL-3.0-or-later
"""Image picks, edge-distance brushes and world-space mesh edits."""

import heapq
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

from .images import png
from .observe import dump, fresh, manifest, observe, write_comparison
from .scene import Snapshot, array, barycentric, local_vertices, ray, transform, unit

MODES = ("brush", "volume", "face", "island", "object")
TOOLS = ("move", "inflate", "smooth", "scale", "flatten", "fair")


def neighbors(mesh, coords):
    edges = array(mesh.edges, "vertices", 2, np.int32)
    lengths = np.linalg.norm(coords[edges[:, 0]] - coords[edges[:, 1]], axis=1)
    links = [[] for _ in coords]
    for (u, v), length in zip(edges.tolist(), lengths.tolist()):
        links[u].append((v, length))
        links[v].append((u, length))
    return links


def surface_distances(mesh, points, face, hit, limit):
    """Fast marching on source triangles, plus actual mesh edges.

    A shortest path restricted to horizontal and vertical grid edges produces
    diamond-shaped strokes. Update across each triangle by interpolating the
    distances at the endpoints of its already accepted edge.
    """
    seeds = list(mesh.polygons[face].vertices)
    adj = neighbors(mesh, points)
    incident = [[] for _ in points]
    mesh.calc_loop_triangles()
    for a, b, c in array(mesh.loop_triangles, "vertices", 3, np.int32).tolist():
        incident[a].append((b, c))
        incident[b].append((c, a))
        incident[c].append((a, b))
    distances = [math.inf] * len(points)
    accepted = [False] * len(points)
    heap = []

    def offer(i, d):
        if not accepted[i] and d < limit and d < distances[i]:
            distances[i] = d
            heapq.heappush(heap, (d, i))

    for i in seeds:
        offer(i, math.dist(points[i], hit))
    coords = points.tolist()
    while heap:
        d, i = heapq.heappop(heap)
        if accepted[i]:
            continue
        accepted[i] = True
        for j, length in adj[i]:
            offer(j, d + length)
        for j, k in incident[i]:
            if accepted[k]:
                j, k = k, j
            if accepted[k]:
                continue
            a, b, c = coords[i], coords[j], coords[k]
            ac = math.dist(a, c)
            offer(k, d + ac)
            if not accepted[j]:
                offer(j, d + math.dist(a, b))
                continue
            ab = math.dist(a, b)
            if ab < 1e-14:
                continue
            slope = (distances[j] - d) / ab
            if abs(slope) >= 1.0:
                continue
            bc = math.dist(b, c)
            x = (ac * ac + ab * ab - bc * bc) / (2 * ab)
            h = math.sqrt(max(0.0, ac * ac - x * x))
            cosine = math.sqrt(1.0 - slope * slope)
            if 0.0 < x - h * slope / cosine < ab:
                candidate = d + slope * x + h * cosine
                if candidate >= d:
                    offer(k, candidate)
    return np.array(distances)


def falloff(mesh, points, face, hit, mode, radius, hardness):
    if not math.isfinite(radius) or not math.isfinite(hardness):
        raise ValueError("Radius and hardness must be finite")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    seeds = list(mesh.polygons[face].vertices)
    weights = np.zeros(len(points))
    if mode == "face":
        weights[seeds] = 1.0
    elif mode == "object":
        weights.fill(1.0)
    elif mode == "island":
        adj = neighbors(mesh, points)
        stack = seeds.copy()
        while stack:
            idx = stack.pop()
            if not weights[idx]:
                weights[idx] = 1.0
                stack.extend(j for j, _ in adj[idx] if not weights[j])
    else:
        if not math.isfinite(radius) or radius <= 0:
            raise ValueError("brush radius must be positive, in world units")
        if not 0 <= hardness <= 1:
            raise ValueError("hardness must be between 0 and 1")
        # Volume is an explicit opt-in for editing several nearby sheets
        # of one mesh. It can reach through walls and across seams.
        distances = (
            np.linalg.norm(points - hit, axis=1)
            if mode == "volume"
            else surface_distances(mesh, points, face, hit, radius)
        )
        t = np.clip((distances / radius - hardness) / max(1.0 - hardness, 1e-12), 0.0, 1.0)
        weights = 1.0 - t * t * (3.0 - 2.0 * t)
        if not np.any(weights > 0.0):
            minimum = (
                float(distances.min())
                if mode == "volume"
                else min(float(np.linalg.norm(points[i] - hit)) for i in seeds)
            )
            raise ValueError(f"No vertex in brush. Increase radius above {minimum:.6g} or try face mode.")
    return weights


@dataclass
class Selection:
    source: Path
    view: str
    pixel: tuple
    snap: Snapshot
    part: object
    face: int
    point: np.ndarray
    normal: np.ndarray
    surface: np.ndarray
    projection: float
    weights: np.ndarray
    mode: str
    radius: float
    hardness: float
    frame: dict
    triangle: int

    @property
    def indices(self):
        return np.flatnonzero(self.weights > 0.0)

    def report(self):
        pts = transform(local_vertices(self.part.obj.data), self.part.world)[self.indices]
        return dict(
            signature=self.snap.signature,
            object=self.part.obj.name,
            view=self.view,
            pixel=list(self.pixel),
            mode=self.mode,
            face=int(self.face),
            radius=self.radius,
            hardness=self.hardness,
            surface=self.surface.tolist(),
            through_walls=self.mode == "volume",
            point=self.point.tolist(),
            normal=self.normal.tolist(),
            projected=not self.part.exact,
            projection_distance=self.projection,
            world_per_pixel=self.frame["width"] / self.frame["size"],
            selected=len(pts),
            total=len(self.weights),
            peak_weight=float(self.weights.max()),
            bounds=[pts.min(0).tolist(), pts.max(0).tolist()],
            centroid=np.average(pts, axis=0, weights=self.weights[self.indices]).tolist(),
        )

    def draw(self, folder):
        """Tint visible vertices by interpolated falloff, or show projected base vertices."""
        p, snap, f = self.part, self.snap, self.frame
        with np.load(self.source / f"{self.view}.npz", allow_pickle=False) as cache:
            rgb, tri, depths = cache["rgb"], cache["tri"], cache["depth"]
        n = f["size"]
        mask = (tri >= p.start) & (tri < p.stop)
        if p.exact:
            y, x = np.nonzero(mask)
            indices = tri[y, x]
            w = barycentric(snap, f, x, y, depths[y, x], indices)
            strength = np.sum(self.weights[snap.tris[indices] - p.offset] * w, axis=1)
            alpha = np.where(strength > 0, 0.18 + 0.68 * strength, 0)[:, None]
            rgb[y, x] = (1 - alpha) * rgb[y, x] + alpha * [252.0, 144.0, 49.0]
        pts = (
            snap.points[p.offset + self.indices]
            if p.exact
            else transform(local_vertices(p.obj.data), p.world)[self.indices]
        ) - f["center"]
        coords = (pts @ np.array([f["right"], -np.array(f["up"])]).T / f["width"] + 0.5) * n
        dist = f["distance"] - pts @ np.array(f["eye"])
        inside = np.all((coords >= 0) & (coords < n), axis=1)
        x, y = np.floor(coords[inside]).astype(int).T
        show = mask[y, x] & (dist[inside] <= depths[y, x] + self.projection + 2.0 * f["width"] / n)
        rgb[y[show], x[show]] = [255, 213, 107]
        x, y = self.pixel
        for r, color in ((9, [12, 25, 35]), (8, [63, 254, 217])):
            for j in range(-r, r + 1):
                for i in range(-r, r + 1):
                    if (
                        0 <= x + i < n
                        and 0 <= y + j < n
                        and (
                            r - 1 <= math.hypot(i, j) <= r or (i * j == 0 and max(abs(i), abs(j)) <= r - 4)
                        )
                    ):
                        rgb[y + j, x + i] = color
        png(Path(folder) / "selection.png", rgb)
        dump(Path(folder) / "selection.json", self.report())
        np.savez_compressed(
            Path(folder) / "vertices.npz", indices=self.indices, weights=self.weights[self.indices]
        )

    def preview(self, output):
        with fresh(output) as folder:
            self.draw(folder)
        return self.report()


def pick(
    context,
    source,
    view,
    pixel,
    *,
    mode="brush",
    radius=0.1,
    hardness=0.0,
    max_projection=None,
    expect=None,
):
    """Require a current observation. Never assume evaluated face IDs are base face IDs."""
    info = manifest(source)
    if view not in info["frames"]:
        raise ValueError(f"Unknown view. Choose from {list(info['frames'])}")
    f = info["frames"][view]
    if len(pixel) != 2 or any(type(t) is not int or not 0 <= t < f["size"] for t in pixel):
        raise ValueError(f"pixel must contain two integers in [0,{f['size'] - 1}]")
    snap = Snapshot(context, info["geometry"], info["filter"])
    if info["signature"] != snap.signature:
        raise ValueError("Stale observation. Geometry or visibility changed. Observe again.")
    hit, normal, tri, _ = snap.tree.ray_cast(*ray(f, *pixel))
    if tri is None:
        raise ValueError("Pixel falls on the background. Pick a visible mesh.")
    with np.load(Path(source) / f"{view}.npz", allow_pickle=False) as cache:
        if cache["tri"][pixel[1], pixel[0]] != tri:
            raise ValueError("Pick cache mismatch. Observe again.")
    part = snap.parts[snap.part_ids[tri]]
    obj = part.obj
    if expect is not None and obj.name != expect:
        raise ValueError(f"Expected {expect!r}, hit {obj.name!r}. Edit cancelled.")
    points = transform(local_vertices(obj.data), part.world)
    face = int(snap.faces[tri])
    surface = np.array(hit)
    distance = 0.0
    if part.exact:
        # A deformation modifier can move the evaluated surface far away from its
        # cage even when vertex and face indices match. Transfer the location
        # through the visible triangle instead of using evaluated XYZ as a seed.
        tri_ids = snap.tris[tri]
        raw_tri = points[tri_ids - part.offset]
        if not np.array_equal(raw_tri, snap.points[tri_ids]):
            from mathutils import Vector
            from mathutils.geometry import barycentric_transform

            hit = barycentric_transform(hit, *map(Vector, snap.points[tri_ids]), *map(Vector, raw_tri))
            normal = unit(np.cross(raw_tri[1] - raw_tri[0], raw_tri[2] - raw_tri[0]))
    else:
        if max_projection is None or not math.isfinite(max_projection) or max_projection <= 0:
            raise ValueError("Topology changed. Capture geometry='base' or set a positive max_projection.")
        if not obj.data.polygons:
            raise ValueError("No source faces to edit.")
        tree = BVHTree.FromPolygons(points, [list(p.vertices) for p in obj.data.polygons])
        hit, normal, face, distance = tree.find_nearest(hit, max_projection)
        if hit is None:
            raise ValueError("Base surface exceeds max_projection. Try a base observation.")
    weights = falloff(obj.data, points, face, np.array(hit), mode, radius, hardness)
    return Selection(
        Path(source),
        view,
        tuple(pixel),
        snap,
        part,
        face,
        np.array(hit),
        np.array(normal),
        surface,
        distance,
        weights,
        mode,
        radius,
        hardness,
        f,
        tri,
    )


def vec3(value, name):
    v = np.asarray(value, dtype=float)
    if v.shape != (3,) or not np.all(np.isfinite(v)):
        raise ValueError(f"{name} must contain three finite numbers")
    return v


def _coordinates(
    sel,
    tool,
    *,
    delta=None,
    amount=None,
    factors=None,
    pivot=None,
    strength=0.5,
    iterations=1,
    plane_normal=None,
):
    part = sel.part
    mesh = part.obj.data
    world = np.asarray(part.world, dtype=float)
    if np.linalg.matrix_rank(world[:3, :3]) < 3:
        raise ValueError("Cannot edit a singular object transform. Check the object's scale.")
    raw = local_vertices(mesh)
    pts = transform(raw, world)
    w = sel.weights[:, None]
    if tool == "move":
        dest = pts + w * vec3(delta, "delta")
    elif tool == "scale":
        factors = vec3(factors, "factors")
        if np.any(factors <= 0.0):
            raise ValueError("Scale factors must be positive")
        center = np.average(pts, axis=0, weights=sel.weights) if pivot is None else vec3(pivot, "pivot")
        dest = pts + w * (pts - center) * (factors - 1.0)
    elif tool == "inflate":
        if amount is None or not math.isfinite(amount):
            raise ValueError("inflate needs a finite amount")
        normals = unit(array(mesh.vertices, "normal", 3) @ np.linalg.inv(world[:3, :3]))
        dest = pts + normals * w * amount
    elif tool in ("smooth", "flatten", "fair"):
        if not 0.0 < strength <= 1.0:
            raise ValueError("strength must be in (0,1]")
        if tool == "fair":
            from .fair import fair_patch

            if sel.mode != "brush":
                raise ValueError("Use a local brush selection for fairing.")
            dest = pts.copy()
            ids = sel.indices
            dest[ids] += strength * w[ids] * fair_patch(mesh, pts, ids)
        elif tool == "smooth":
            if type(iterations) is not int or not 1 <= iterations <= 100:
                raise ValueError("iterations must be between 1 and 100")
            edges = array(mesh.edges, "vertices", 2, np.int32)
            a, b = np.vstack([edges, edges[:, ::-1]]).T
            use = sel.weights[a] > 0
            a, b = a[use], b[use]
            counts = np.maximum(np.bincount(a, minlength=len(pts)), 1)[:, None]
            dest = pts.copy()
            for _ in range(iterations):
                step = np.zeros_like(pts)
                np.add.at(step, a, dest[b] - dest[a])
                dest += strength * w * step / counts
        else:
            normal = sel.normal if plane_normal is None else vec3(plane_normal, "plane_normal")
            if np.linalg.norm(normal) < 1e-12:
                raise ValueError("Invalid plane normal")
            normal = unit(normal)
            point = sel.point if pivot is None else vec3(pivot, "pivot")
            dest = pts - w * strength * ((pts - point) @ normal)[:, None] * normal
    else:
        raise ValueError(f"Unknown tool. Choose from {TOOLS}.")
    out = raw.copy()
    # Never re-transform untouched vertices, even on scaled/rotated objects.
    ids = sel.indices
    out[ids] = transform(dest[ids], np.linalg.inv(world))
    if not np.isfinite(out).all():
        raise ValueError("Edit produced non-finite values.")
    displacement = np.linalg.norm(transform(out, world) - pts, axis=1)
    if not np.any(displacement > 0.0):
        raise ValueError("No vertex moved. Adjust selection or tool parameters.")
    return out, dict(
        tool=tool,
        moved=int(np.count_nonzero(displacement)),
        max_displacement=float(displacement.max()),
        object=part.obj.name,
    )


def _set(mesh, coords):
    mesh.vertices.foreach_set("co", coords.ravel())
    mesh.update()


def apply(context, selection, tool, *, output=None, **params):
    """Single edit. If comparison generation fails, restore original mesh data."""
    s = selection
    old = manifest(s.source)
    now = Snapshot(context, old["geometry"], old["filter"])
    if now.signature != s.snap.signature or old["signature"] != s.snap.signature:
        raise ValueError("Stale selection. Observe and pick again.")
    obj = s.part.obj
    if context.view_layer.objects.get(obj.name) != obj:
        raise ValueError("Object changed. Pick again.")
    mesh = obj.data
    if obj.library or mesh.library or mesh.shape_keys or obj.override_library:
        raise ValueError("Linked, overridden or shape-key meshes are read-only here. Use a local copy.")
    coords, result = _coordinates(s, tool, **params)
    backup = local_vertices(mesh)
    duplicate = mesh.users > 1
    result["made_single_user"] = duplicate

    def write():
        if duplicate:
            obj.data = mesh.copy()
        _set(obj.data, coords)
        context.view_layer.update()

    try:
        if output is None:
            write()
        else:
            with fresh(output) as folder:
                s.draw(folder)
                write()
                after = observe(context, folder / "after", reference=s.source)
                result["after"] = after["signature"]
                result["warnings"] = after["warnings"]
                write_comparison(s.source, folder / "after", folder)
                dump(folder / "edit.json", dict(result=result, params=params))
    except Exception:
        if obj.data != mesh:
            import bpy

            new_mesh = obj.data
            obj.data = mesh
            if not new_mesh.users:
                bpy.data.meshes.remove(new_mesh)
        elif not np.array_equal(backup, local_vertices(mesh)):
            _set(mesh, backup)
        context.view_layer.update()
        raise
    return result
