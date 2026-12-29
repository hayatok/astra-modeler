# SPDX-License-Identifier: GPL-3.0-or-later
"""Bevel a compact, closed SVG design. Fit physical pins to the chosen surfaces."""

import re
from html import escape

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import tessellate_polygon

from ..character.geometry import rgb, section
from ..spec import keys, number
from . import vector
from .body import LEG
from .geometry import stroke, unit

SITES = ("chest", "hair.L", "hair.R", "boot.L", "boot.R")


def read(source, sites=("chest",), scale=1.0):
    svg = vector.document(source, limit=48)
    box = vector.points(svg.get("viewBox", ""), 4).tolist()
    shapes = []
    for node in svg.iter():
        if vector.tag(node) not in ("svg", "g", "path", "title", "desc") or "transform" in node.attrib:
            raise ValueError("Apply transforms and convert insignia geometry to closed paths")
        if vector.tag(node) == "path":
            shapes.append(dict(d=node.get("d"), fill=node.get("fill", "#F9C875")))
    return validate(dict(viewBox=box, paths=shapes, sites=list(sites), scale=scale))


def sheet(data):
    """Re-emit only inert, validated drawing primitives with their original handles."""
    spec = validate(data)
    view = " ".join(str(v) for v in spec["viewBox"])
    paths = [f'<path fill="{item["fill"]}" d="{escape(item["d"], quote=True)}"/>' for item in spec["paths"]]
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view}">', *paths, "</svg>", ""])


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def simple(p):
    """Test segments, including a repeated vertex or touching non-neighbours."""
    e = np.roll(p, -1, axis=0) - p
    if np.min(np.linalg.norm(e, axis=1)) < 1e-5:
        return False
    i, j = np.triu_indices(len(p), k=2)
    keep = (i != 0) | (j != len(p) - 1)
    i, j = i[keep], j[keep]
    delta = p[j] - p[i]
    left = cross(e[i], delta) * cross(e[i], delta + e[j])
    right = cross(e[j], -delta) * cross(e[j], e[i] - delta)
    a, b = np.minimum(p, p + e), np.maximum(p, p + e)
    bounds = np.all(np.maximum(a[i], a[j]) <= np.minimum(b[i], b[j]) + 1e-9, axis=1)
    return not np.any((left <= 1e-15) & (right <= 1e-15) & bounds)


def contour(box, d):
    x, y, w, h = box
    p = vector.polyline(vector.path(d, closed=True, limit=40), steps=5)
    p = (p - [x + w / 2, y + h / 2]) / max(w, h)
    if np.linalg.norm(p[-1] - p[0]) < 1.0e-7:
        p = p[:-1]
    if len(p) < 3 or np.max(abs(p) * [max(w, h) / w, max(w, h) / h]) > 0.501 or not simple(p):
        raise ValueError("Draw a simple, closed shape inside the emblem viewBox")
    a = p - np.roll(p, 1, 0)
    b = np.roll(a, -1, 0)
    if np.any(((a * b).sum(1) < 0) & (np.abs(cross(a, b)) < 1.0e-11)):
        raise ValueError("Remove the reversing edge from the emblem")
    p = p[np.abs(cross(a, b)) > 1.0e-11]
    area = cross(p, np.roll(p, -1, 0)).sum()
    if abs(area) < 0.001:
        raise ValueError("Insignia contour is too small for its viewBox")
    return p if area > 0 else p[::-1]


def validate(data):
    allowed = ("viewBox", "sites", "paths", "scale")
    keys(data, allowed, allowed[:3], "emblem")
    sites = data["sites"]
    if (
        not isinstance(sites, list)
        or not sites
        or any(k not in SITES for k in sites)
        or len(set(sites)) != len(sites)
    ):
        raise ValueError("Choose distinct emblem sites from " + ", ".join(SITES))
    box = data["viewBox"]
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("Supply four viewBox numbers")
    box = [number(x, -1.0e5, 1.0e5, "viewBox") for x in box]
    if min(box[2:]) <= 1.0e-4:
        raise ValueError("Use a positive emblem viewBox")
    scale = number(data.get("scale", 1), 0.45, 1.24, "emblem scale")
    if not isinstance(data["paths"], list) or not 1 <= len(data["paths"]) <= 8:
        raise ValueError("Use one to eight paths in a single emblem")
    for item in data["paths"]:
        keys(item, ("fill", "d"), ("fill", "d"), "emblem shape")
        if not isinstance(item["fill"], str) or not re.fullmatch("#[A-Fa-f0-9]{6}", item["fill"]):
            raise ValueError("Use a six-digit hex colour for the closed path fill")
        contour(box, item["d"])
    return dict(viewBox=box, sites=list(sites), scale=scale, paths=data["paths"])


def triangulate(p):
    triangles = np.asarray(tessellate_polygon([[Vector(v) for v in p]]), int)
    if len(triangles) != len(p) - 2:
        raise ValueError("Separate close points on the emblem path")
    a, b, c = p[triangles].transpose(1, 0, 2)
    area = cross(b - a, c - a)
    if np.any(abs(area) < 1.0e-11):
        raise ValueError("Simplify collinear points on the emblem")
    triangles[area < 0] = triangles[area < 0, ::-1]
    return triangles


def inset(p):
    e = unit(np.roll(p, -1, 0) - p)
    n = e[:, ::-1] * [-1, 1]
    bisector = n + np.roll(n, 1, 0)
    d = bisector / np.maximum((n * bisector).sum(1, keepdims=True), 0.09)
    for depth in (0.046, 0.03, 0.018, 0.010, 0.005, 0.002, 0.0005):
        q = p + d * depth
        if np.all(((np.roll(q, -1, 0) - q) * e).sum(1) > 1.0e-6) and simple(q):
            return q, depth
    raise ValueError("Open up narrow features to allow a bevel")


def support(g, settings, site, shapes):
    """Cast in a local tangent frame. Keep the relief rigid on steep surfaces."""
    at = site[-1]
    s = -1 if at == "R" else 1
    if site == "chest":
        labels = ["Uniform.Top"]
        label = "Uniform.Pin.Emblem"
        x, t, yaw, width = 0, 219, 0, 38.8
    elif site.startswith("hair"):
        labels = [
            key
            for key, row in g.pieces.items()
            if key == "Hair.Cap" or (row.role == "hair" and key.startswith("Hair.") and "." not in key[5:])
        ]
        label = "Hair.Emblem." + at
        x, t, yaw, width = 0, 77, 46 * s, 29.6
    else:
        labels = ["Boot." + at + ".Upper"]
        label = "Boot." + at + ".Emblem"
        outfit = settings["outfit"]
        t = 899 - 65 * outfit["boot"] + 52 if outfit["shoes"] == "heel" else 913
        x = s * section(LEG, t)[0]
        width = min((section(LEG, t)[2] + 4.7) * 1.40, 36)
        yaw = 6 * s
    points, faces = [], []
    for key in labels:
        part = g.pieces[key]
        offset = len(points)
        faces.extend(tuple(i + offset for i in f) for f in part.faces)
        points.extend(part.points)
    tree = BVHTree.FromPolygons(points, faces)
    width *= settings["emblem"]["scale"]
    posts = np.asarray([shape[-1] for shape in shapes])
    samples = [posts]
    for p, _, _, triangles, *_ in shapes:
        for pts in (p, p[triangles].mean(1)):
            samples.append(pts[:: max(1, len(pts) // 15)])
    probes = np.vstack(samples) * width
    up = np.array([0.0, 0.0, 1.0])
    best = np.inf
    result = None
    # A normal estimated from just one hair fragment can point sideways.
    # Search neighbouring sites and tangents, minimising standoff over all
    # the filled regions. Use the very same plane for the separate islands.
    if site.startswith("hair"):
        positions = [(yaw + da * s, t + dt) for da in (-7, 0, 7, 13) for dt in (-6, 0, 6)]
        tangents = [(da * s, tilt) for da in (-14, -7, 0, 7, 14) for tilt in (-0.61, -0.37, -0.19, 0, 0.23)]
    elif site == "chest":
        positions = [(yaw, t)]
        tangents = [(0, k) for k in np.linspace(-1.26, 0, 16)]
    else:
        positions = [(yaw, t)]
        tangents = [(da, k) for da in (-10, 0, 10) for k in (-0.35, -0.15, 0, 0.15, 0.35)]

    def radial(angle):
        a = np.radians(angle)
        return np.array([np.sin(a), -np.cos(a), 0.0])

    for angle, row in positions:
        d = radial(angle)
        hit = tree.ray_cast(np.array([x, 0, row]) + d * 160, -d, 250)[0]
        if hit is None:
            continue
        center = np.array(hit)
        for da, tilt in tangents:
            n = unit(radial(angle + da) + up * tilt)
            u = unit(np.cross(up, n))
            basis = np.array([u, np.cross(n, u)])
            starts = center + 128 * n + probes @ basis
            distances = [tree.ray_cast(q, -n, 190)[3] for q in starts.tolist()]
            if None in distances:
                continue
            depth = 128 - np.array(distances)
            z = depth.max() + 0.38
            standoff = z - depth[: len(posts)]
            cost = standoff.mean() + 0.57 * standoff.max() + 0.28 * np.mean(z - depth)
            cost += 0.094 * abs(row - t) + 0.050 * abs(angle - yaw) + 0.044 * abs(angle + da - yaw)
            if cost < best:
                best = cost
                result = (label, center, basis, n, width, depth[: len(posts)], z)
    if result is None:
        raise ValueError(
            "No support for the complete emblem on " + site + ". Reduce its size or change the mount."
        )
    return result


def pin_center(p, triangles):
    """Find an interior location even for a crescent missing its geometric centre."""
    tris = p[triangles]
    a, b, c = tris.transpose(1, 0, 2)
    length = np.linalg.norm(np.roll(tris, 1, 1) - np.roll(tris, -1, 1), axis=-1)
    best = np.argmax(cross(b - a, c - a) / length.sum(1))
    return np.average(tris[best], axis=0, weights=length[best])


def mount(g, settings):
    data = settings["emblem"]
    shapes = []
    for item in data["paths"]:
        p = contour(data["viewBox"], item["d"])
        q, bevel = inset(p)
        ends = triangulate(p)
        shapes.append((p, q, bevel, ends, triangulate(q), rgb(item["fill"]), pin_center(p, ends)))
    for site in data["sites"]:
        label, center, basis, n, width, starts, level = support(g, settings, site, shapes)
        for i, (p, q, bevel, caps, front, color, post) in enumerate(shapes):
            start = starts[i]
            z = level + i * 0.16
            group = g.child(label + "." + str(i))
            # Use a mounting post for each island, including a floating star.
            root = center + post @ basis * width
            stroke(
                group,
                "Peg",
                "gold",
                [root + (start - 1.64) * n, root + (z + 0.34) * n],
                min(1.32, 0.035 * width),
                n=10,
            )
            rows, colors = [], []
            for shape, h, shade in ((p, 0, 0.48), (p, 0.057, 0.77), (q, 0.057 + bevel, 1.0)):
                rows.append(center + (shape @ basis + h * n) * width + n * z)
                gleam = np.clip(0.98 - 0.37 * shape[:, 1] - 0.22 * shape[:, 0], 0.62, 1.32)
                colors.append(color * shade * gleam[:, None])
            count = len(p)
            faces = list(map(tuple, caps[:, ::-1])) + list(map(tuple, front + 2 * count))
            for base in (0, count):
                for j in range(count):
                    a, b = base + j, base + (j + 1) % count
                    faces.append((a, b, b + count, a + count))
            group.mesh("Plate", "gold", np.vstack(rows), faces, colors=np.vstack(colors), smooth=False)
