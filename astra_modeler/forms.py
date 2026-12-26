# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh construction from small, inspectable section and curve recipes (world units)."""

import json
import math

import bpy
import numpy as np
from mathutils import Vector

from .projection import Surface, linear
from .scene import unit
from .spec import Index, integer, keys, number, vector

EPS = 1e-10
BUDGET = 1_200_000
COMMON = {
    "kind",
    "name",
    "color",
    "roughness",
    "metallic",
    "material",
    "smooth",
    "collection",
    "thickness",
    "grain",
}
SHAPES = {
    "seam": {"path", "radius", "pitch", "gap", "steps", "sides", "closed", "conform", "interpolation"},
    "sweep": {
        "path",
        "radius",
        "steps",
        "sides",
        "axis",
        "profile",
        "power",
        "closed",
        "caps",
        "twist",
        "conform",
        "pleats",
        "interpolation",
        "branches",
    },
    "strand": {
        "path",
        "radius",
        "steps",
        "sides",
        "axis",
        "profile",
        "power",
        "caps",
        "twist",
        "conform",
        "branches",
        "pleats",
        "interpolation",
    },
    "loft": {
        "path",
        "radius",
        "rings",
        "steps",
        "sides",
        "axis",
        "profile",
        "power",
        "caps",
        "twist",
        "pleats",
        "interpolation",
    },
    "pleat": {
        "path",
        "radius",
        "steps",
        "sides",
        "axis",
        "profile",
        "power",
        "caps",
        "twist",
        "pleats",
        "interpolation",
    },
    "patch": {"grid", "steps", "interpolation", "conform"},
    "layer": {"source", "offset"},
}


def _dense(values, steps, closed=False, mode="smooth", monotone=False):
    """Interpolate through control rows. Clamp slopes of positive section radii."""
    a = np.asarray(values, dtype=float)
    if len(a) < (3 if closed else 2) or mode not in ("linear", "smooth"):
        raise ValueError(
            "Need at least two rows (three for a closed ring) and linear or smooth interpolation"
        )
    steps = integer(steps, 1, 96, "steps")
    b = np.roll(a, -1, axis=0)
    forward = b - a
    if not closed:
        forward[-1] = forward[-2]
    back = np.roll(forward, 1, axis=0)
    if not closed:
        back[0] = forward[0]
    m = (back + forward) * 0.5
    if monotone:
        m = np.divide(2 * back * forward, back + forward, out=np.zeros_like(m), where=(back * forward > 0))
    elif a.ndim == 2 and a.shape[1] == 3:
        # Clamp a long handle on either side of a very short segment.
        length = np.linalg.norm(m, axis=-1)
        cap = 1.6 * np.minimum(np.linalg.norm(back, axis=-1), np.linalg.norm(forward, axis=-1))
        m *= np.minimum(1.0, cap / np.maximum(length, EPS))[:, None]
    t = (np.arange(steps) / steps).reshape(1, steps, *([1] * (a.ndim - 1)))
    if mode == "linear":
        result = a[:, None] * (1 - t) + b[:, None] * t
    else:
        result = a[:, None] * (2 * t**3 - 3 * t**2 + 1) + b[:, None] * (-2 * t**3 + 3 * t**2)
        result += m[:, None] * (t**3 - 2 * t**2 + t) + np.roll(m, -1, axis=0)[:, None] * (t**3 - t**2)
    if closed:
        return result.reshape(-1, *a.shape[1:])
    return np.concatenate((result[:-1].reshape(-1, *a.shape[1:]), a[-1:]))


def _tangents(p, closed):
    v = np.roll(p, -1, axis=0) - p
    if not closed:
        v[-1] = v[-2]
    if np.min(np.linalg.norm(v, axis=1)) < EPS:
        raise ValueError("Coincident path samples. Remove duplicate controls or use linear interpolation.")
    v = unit(v)
    out = v + np.roll(v, 1, axis=0)
    if not closed:
        out[0] = v[0]
        out[-1] = v[-1]
    if np.min(np.linalg.norm(out, axis=1)) < 1e-7:
        raise ValueError("A path cannot reverse in a single step. Add a control point off the line.")
    return unit(out)


def _axes(tangents, axis, closed):
    """Parallel transport with a distributed roll correction for the closing edge."""
    first = tangents[0]
    if axis is None:
        axis = np.eye(3)[np.argmin(np.abs(first))]
    else:
        axis = np.array(vector(axis))
    u = axis - first * np.dot(first, axis)
    if np.linalg.norm(u) < EPS:
        raise ValueError("Section axis must not be parallel to the start tangent")
    columns = [unit(u)]
    for i in range(1, len(tangents) + int(closed)):
        t = tangents[i % len(tangents)]
        prev = tangents[i - 1]
        c = Vector(prev).rotation_difference(Vector(t)) @ Vector(columns[-1])
        c = np.array(c)
        columns.append(unit(c - t * np.dot(t, c)))
    u = np.stack(columns[: len(tangents)])
    if closed:
        end = columns[-1]
        angle = np.arctan2(np.dot(np.cross(end, u[0]), first), np.dot(end, u[0]))
        delta = angle * (np.arange(len(tangents)) / len(tangents))[:, None]
        u = np.cos(delta) * u + np.sin(delta) * np.cross(tangents, u)
    return u, np.cross(tangents, u)


def _projection(index, positions, rule):
    keys(rule, ("target", "offset", "direction", "max_distance"), ("target",), "conform")
    surf = Surface(index.one(rule["target"]), index.context.evaluated_depsgraph_get(), paint=False)
    offset = number(rule.get("offset", 0))
    maximum = number(rule.get("max_distance", 1e8), 1e-9)
    direction = rule.get("direction")
    if direction is not None:
        direction = Vector(vector(direction))
        if direction.length < 1e-10:
            raise ValueError("Use a nonzero projection direction")
        direction.normalize()
    output = []
    for i, p in enumerate(positions.reshape(-1, 3)):
        if direction is not None:
            hit, n, _, _ = surf.tree.ray_cast(p, direction, maximum)
        else:
            hit, n, _, _ = surf.tree.find_nearest(p, maximum)
        if hit is None:
            raise ValueError(f"No surface for sample {i}. Check direction and max_distance.")
        output.append(np.asarray(hit) + np.asarray(n) * offset)
    return np.asarray(output).reshape(positions.shape)


def _profiles(spec, rings, closed):
    mode = spec.get("profile", "ellipse")
    if isinstance(mode, list):
        if not 3 <= len(mode) <= 512:
            raise ValueError("Custom section needs 3 to 512 ordered XY points")
        points = np.array([vector(p, 2) for p in mode])
        area = np.sum(points[:, 0] * np.roll(points[:, 1], -1) - points[:, 1] * np.roll(points[:, 0], -1))
        if abs(area) < EPS:
            raise ValueError("Degenerate section")
        if "pleats" in spec or "power" in spec:
            raise ValueError("Custom sections cannot also request automatic pleats or power")
        return np.broadcast_to(points if area > 0 else points[::-1], (rings, len(points), 2))
    if mode not in ("ellipse", "superellipse"):
        raise ValueError("profile must be ellipse, superellipse, or a list of XY pairs")
    k = spec.get("kind")
    pleats = spec.get("pleats", {} if k == "pleat" else None)
    if pleats is not None:
        keys(
            pleats,
            ("count", "depth", "phase", "end_depth", "sharpness", "profile", "envelope"),
            location="pleats",
        )
        count = integer(pleats.get("count", 16), 2, 128, "fold count")
    n = integer(spec.get("sides", count * 12 if pleats is not None else 24), 4, 2048, "sides")
    if n * rings > BUDGET:
        raise ValueError("Too many vertices. Reduce sides or path steps.")
    theta = np.arange(n) * math.tau / n
    power = number(spec.get("power", 0.44 if mode == "superellipse" else 1.0), 0.12, 4.0, "power")
    p = np.column_stack((np.cos(theta), np.sin(theta)))
    p[np.abs(p) < 1e-12] = 0.0
    profile = np.sign(p) * np.abs(p) ** power
    if pleats is not None:
        if closed or n < count * 6:
            raise ValueError("Pleats require an open path and at least six sides per fold")
        phase = math.radians(number(pleats.get("phase", 0)))
        first = number(pleats.get("depth", 0.06), 0, 0.65)
        last = number(pleats.get("end_depth", first), 0, 0.65)
        envelope = pleats.get("envelope", [first, last])
        if not isinstance(envelope, list) or not 2 <= len(envelope) <= 128:
            raise ValueError("Supply 2 to 128 fold depths from the first to last section")
        e = np.array([number(x, 0, 0.65) for x in envelope])
        depths = np.interp(np.linspace(0, 1, rings), np.linspace(0, 1, len(e)), e)
        sharp = number(pleats.get("sharpness", 1.6), 0.1, 12.0)
        wave = theta * count + phase
        style = pleats.get("profile", "soft")
        if style == "box":
            amount = np.tanh(np.cos(wave) * sharp) / math.tanh(sharp)
        elif style == "knife":
            # Offset the fold and bias its return without opening the seam.
            wave = wave + 0.88 * np.cos(wave)
            amount = np.tanh(np.cos(wave) * sharp) / math.tanh(sharp)
        elif style == "soft":
            amount = np.cos(wave)
        else:
            raise ValueError("Fold profile must be soft, box or knife")
        profile = profile[None] * (1 + depths[:, None] * amount[None])[:, :, None]
    return np.broadcast_to(profile, (rings, n, 2))


def _loft(spec, index):
    k = spec["kind"]
    steps = integer(spec.get("steps", 5), 1, 96, "steps")
    closed = spec.get("closed", False)
    mode = spec.get("interpolation", "smooth")
    if "rings" in spec:
        if set(spec) & {"path", "radius", "sides", "axis", "profile", "power", "twist", "pleats"}:
            raise ValueError("A loft with explicit rings only needs rings, steps, interpolation and caps")
        control = np.asarray(spec["rings"], dtype=float)
        if (
            control.ndim != 3
            or control.shape[2] != 3
            or not 3 <= control.shape[1] <= 2048
            or not np.isfinite(control).all()
        ):
            raise ValueError("rings are corresponding loops of XYZ points with no duplicated seam")
        if control.shape[0] * steps * control.shape[1] > BUDGET:
            raise ValueError("Reduce the number of loft segments")
        return _dense(control, steps, False, mode)
    if "path" not in spec:
        raise ValueError(f"{k} requires a path")
    path = spec["path"]
    if not 2 <= len(path) <= 4096:
        raise ValueError("Supply 2 to 4096 path controls")
    coords, radii, twists = [], [], []
    for j, row in enumerate(path):
        if len(row) not in (3, 4, 5, 6):
            raise ValueError("A control is [x,y,z] with optional radius, depth radius, and twist degrees")
        coords.append(vector(row[:3]))
        size = row[3:5] or spec.get("radius", 0.1)
        size = size if isinstance(size, list) else [size]
        if len(size) == 1:
            size = [size[0], size[0] * 0.42 if k == "strand" else size[0]]
        if len(size) != 2:
            raise ValueError("radius needs one or two numbers")
        values = [number(value, 0, 1e6, "radius") for value in size]
        if min(values) == 0 and (max(values) > 0 or j not in (0, len(path) - 1) or closed):
            raise ValueError("Only a tip can have zero radius, in both dimensions")
        radii.append(values)
        twists.append(number(row[5]) if len(row) == 6 else 0.0)
    centers = _dense(coords, steps, closed, mode)
    if spec.get("conform"):
        centers = _projection(index, centers, spec["conform"])
    radius = _dense(radii, steps, closed, mode, monotone=True)
    if k == "strand" and all(len(row) == 3 for row in path):
        progress = np.linspace(0, 1, len(radius))
        radius *= ((1 - progress**2.1) * (1 + 0.12 * np.sin(math.pi * progress)))[:, None]
        radius[-1] = 0
    if k in ("loft", "pleat"):
        right = np.array(vector(spec.get("axis", [1, 0, 0])))
        if abs(right[2]) > 1e-7 or np.linalg.norm(right) < EPS:
            raise ValueError("Loft axis must be horizontal")
        heights = np.diff(centers[:, 2])
        if not (np.all(heights > EPS) or np.all(heights < -EPS)):
            raise ValueError(
                "Loft heights must be strictly ordered. Try linear interpolation or use sweep."
            )
        u = np.broadcast_to(unit(right), centers.shape)
        v = np.cross([0, 0, np.sign(heights[0])], u)
    else:
        u, v = _axes(_tangents(centers, closed), spec.get("axis"), closed)
    twist = number(spec.get("twist", 0))
    if closed and abs(twist / 360 - round(twist / 360)) > 1e-7:
        raise ValueError("A closed strand needs a total twist in whole turns")
    angle = np.deg2rad(
        _dense(twists, steps, closed, mode) + np.linspace(0, twist, len(u), endpoint=not closed)
    )[:, None]
    left = u * np.cos(angle) + v * np.sin(angle)
    up = -u * np.sin(angle) + v * np.cos(angle)
    section = _profiles(spec, len(u), closed)
    if section.shape[0] * section.shape[1] > BUDGET:
        raise ValueError("Too many section samples")
    offsets = section * radius[:, None, :]
    return centers[:, None] + left[:, None] * offsets[:, :, 0:1] + up[:, None] * offsets[:, :, 1:2]


def _join_rings(grid, closed, caps):
    verts = []
    faces = []
    ids = []
    n = len(grid[0])
    for i, ring in enumerate(grid):
        tip = np.max(np.linalg.norm(ring - ring[0], axis=1)) < EPS
        if tip and (closed or i not in (0, len(grid) - 1)):
            raise ValueError("Interior section collapsed")
        if tip:
            ids.append([len(verts)] * n)
            verts.append(ring[0])
        else:
            ids.append(list(range(len(verts), len(verts) + n)))
            verts.extend(ring)
    for i in range(len(ids) if closed else len(ids) - 1):
        a, b = ids[i], ids[(i + 1) % len(ids)]
        for j in range(n):
            f = tuple(dict.fromkeys((a[j - 1], a[j], b[j], b[j - 1])))
            if len(f) < 3:
                raise ValueError("Adjacent tips. Increase interpolation steps.")
            faces.append(f)
    if not closed and caps:
        for ring, index, direction in [(grid[0], ids[0], -1), (grid[-1], ids[-1], 1)]:
            if len(set(index)) > 1:
                # Preserve concave profiles, let Blender tessellate the planar cap.
                faces.append(tuple(index[::direction]))
    return np.asarray(verts), faces


def _seam(spec, index):
    """Spaced, independently capped stitches on an arc length parameterization."""
    path = spec["path"]
    if not isinstance(path, list) or not 2 <= len(path) <= 4096:
        raise ValueError("Supply 2 to 4096 seam controls")
    if spec.get("thickness", 0):
        raise ValueError("Stitches are solid. Use radius for the thread size.")
    radius = number(spec.get("radius", 0.01), 1e-8, 1e4, "thread radius")
    pitch = number(spec.get("pitch", 12 * radius), 1e-8, 1e5, "stitch spacing")
    gap = number(spec.get("gap", 0.2), 0.02, 0.9, "gap fraction")
    sides = integer(spec.get("sides", 8), 4, 64, "thread sides")
    closed = spec.get("closed", False)
    center = _dense(
        [vector(q) for q in path], spec.get("steps", 8), closed, spec.get("interpolation", "smooth")
    )
    if spec.get("conform"):
        center = _projection(index, center, spec["conform"])
    if closed:
        center = np.concatenate([center, center[:1]], axis=0)
    lengths = np.r_[0.0, np.linalg.norm(np.diff(center, axis=0), axis=1).cumsum()]
    if np.min(np.diff(lengths)) < EPS:
        raise ValueError("Coincident seam controls. Check path and surface.")
    count = max(1, round(lengths[-1] / pitch))
    if count * (5 * sides + 2) > BUDGET:
        raise ValueError("Too many stitches. Increase pitch or reduce sides.")
    stride = lengths[-1] / count
    if stride * (1 - gap) < 2 * radius:
        raise ValueError("Stitches are too short. Reduce radius or gap.")
    # The central cylinder follows local curvature. Rounded tips have one center vertex.
    fraction = np.array([0, 0.08, 0.21, 0.5, 0.79, 0.92, 1])
    along = (np.arange(count)[:, None] + gap / 2 + fraction[None, :] * (1 - gap)) * stride
    centers = np.stack([np.interp(along, lengths, coord) for coord in center.T], axis=-1)
    t = np.arange(sides) * math.tau / sides
    width = radius * np.asarray([0, 0.86, 0.98, 1, 0.98, 0.86, 0])
    vertices = []
    faces = []
    offset = 0
    for points in centers:
        x, y = _axes(_tangents(points, False), None, False)
        rings = (
            points[:, None]
            + (x[:, None, :] * np.cos(t)[None, :, None] + y[:, None, :] * np.sin(t)[None, :, None])
            * width[:, None, None]
        )
        v, f = _join_rings(rings, False, False)
        vertices.append(v)
        faces.extend([tuple(i + offset for i in face) for face in f])
        offset += len(v)
    return np.concatenate(vertices), faces


def _patch(spec, index):
    m = np.asarray(spec["grid"], dtype=float)
    if m.ndim != 3 or min(m.shape[:2]) < 2 or m.shape[2] != 3 or not np.isfinite(m).all():
        raise ValueError("Supply a rectangular grid of control points")
    steps = integer(spec.get("steps", 4), 1, 96, "steps")
    if m.shape[0] * m.shape[1] * steps**2 > BUDGET:
        raise ValueError("Too many patch subdivisions")
    mode = spec.get("interpolation", "smooth")
    u = _dense(m, steps, False, mode)
    v = _dense(u.transpose(1, 0, 2), steps, False, mode).transpose(1, 0, 2)
    rows, cols = v.shape[:2]
    pts = v.reshape(-1, 3)
    if spec.get("conform"):
        pts = _projection(index, pts, spec["conform"])
    faces = [(i, i + 1, i + cols + 1, i + cols) for i in range((rows - 1) * cols) if (i + 1) % cols]
    return pts, faces


def _offset(vertices, faces, amount, wall):
    normals = np.zeros_like(vertices)
    boundary = {}
    for face in faces:
        pts = vertices[list(face)]
        n = np.sum(np.cross(pts - pts[0], np.roll(pts, -1, axis=0) - pts[0]), axis=0)
        normals[list(face)] += n
        if wall:
            for a, b in zip(face, face[1:] + face[:1]):
                key = (min(a, b), max(a, b))
                if key in boundary:
                    del boundary[key]
                else:
                    boundary[key] = (a, b)
    if np.min(np.linalg.norm(normals, axis=1)) < 1e-15:
        raise ValueError("Zero offset normal. Check winding or disconnected points.")
    inner = vertices + unit(normals) * amount
    if not wall:
        return inner, faces
    n = len(vertices)
    return np.concatenate([vertices, inner]), faces + [tuple(i + n for i in reversed(f)) for f in faces] + [
        (b, a, a + n, b + n) for a, b in boundary.values()
    ]


def geometry(spec, index):
    kind = spec.get("kind")
    if kind not in SHAPES:
        raise ValueError(f"Choose one of {list(SHAPES)}")
    keys(spec, COMMON | SHAPES[kind], ("kind", "name"), kind)
    thickness = number(spec.get("thickness", 0), 0, 1e4, "thickness")
    if kind == "seam":
        vertices, faces = _seam(spec, index)
    elif kind == "patch":
        vertices, faces = _patch(spec, index)
    elif kind == "layer":
        src = Surface(index.one(spec["source"]), index.context.evaluated_depsgraph_get(), paint=False)
        offset = number(spec["offset"])
        vertices, faces = _offset(src.points, [tuple(map(int, x)) for x in src.tris], offset, False)
    else:
        grid = _loft(spec, index)
        caps = spec.get("caps", not thickness)
        if thickness and caps:
            raise ValueError("Turn off caps when generating walled sections.")
        vertices, faces = _join_rings(grid, spec.get("closed", False), caps)
    if thickness:
        vertices, faces = _offset(vertices, faces, -thickness, True)
    if len(vertices) > BUDGET or not np.isfinite(vertices).all():
        raise ValueError("Mesh exceeds vertex budget or has non-finite positions")
    return vertices, faces


def _material(spec, transaction):
    if spec.get("material"):
        if set(spec) & {"color", "grain", "metallic", "roughness"}:
            raise ValueError("Use either an existing material or new material parameters")
        mat = bpy.data.materials.get(spec["material"])
        if mat is None:
            raise ValueError(f"Unknown material {spec['material']}")
        return mat
    color = spec.get("color", "799fb0")
    if not isinstance(color, str):
        raise ValueError("color is a six-digit sRGB hex value")
    rgb = bytes.fromhex(color.removeprefix("#"))
    if len(rgb) != 3:
        raise ValueError("color is a six-digit sRGB hex value")
    rough = number(spec.get("roughness", 0.4), 0, 1)
    metallic = number(spec.get("metallic", 0), 0, 1)
    grain = None
    if "grain" in spec:
        rule = keys(spec["grain"], ("scale", "strength", "distance", "pattern"), location="grain")
        pattern = rule.get("pattern", "noise")
        if pattern not in ("noise", "pebbled"):
            raise ValueError("Use grain pattern noise or pebbled")
        grain = (
            number(rule.get("scale", 65), 0.001, 1e5, "grain scale"),
            number(rule.get("strength", 0.4), 0, 1, "grain strength"),
            number(rule.get("distance", 0.006), 0, 1e3, "grain height"),
            pattern,
        )
    signature = (rgb, rough, metallic, grain)
    if signature in transaction.colors:
        return transaction.colors[signature]
    m = bpy.data.materials.new("Astra " + rgb.hex())
    transaction.colors[signature] = m
    m.diffuse_color = (*linear(np.array(list(rgb)) / 255), 1.0)
    m.roughness = rough
    m.metallic = metallic
    if bpy.app.version < (5, 0, 0):
        m.use_nodes = True
    node = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    node.inputs["Base Color"].default_value = m.diffuse_color
    node.inputs["Roughness"].default_value = rough
    node.inputs["Metallic"].default_value = metallic
    if grain:
        nodes, links = m.node_tree.nodes, m.node_tree.links
        scale, strength, distance, pattern = grain
        tex = nodes.new("ShaderNodeTexCoord")
        tex.location = (-940, 0)
        noise = nodes.new("ShaderNodeTexNoise")
        noise.location = (-720, 0)
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 2.0
        noise.inputs["Roughness"].default_value = 0.65
        bump = nodes.new("ShaderNodeBump")
        bump.location = (-455, 0)
        bump.inputs["Distance"].default_value = distance
        bump.inputs["Strength"].default_value = strength
        links.new(tex.outputs["Object"], noise.inputs["Vector"])
        height = noise.outputs["Fac"]
        if pattern == "pebbled":
            tex.location = (-1480, 0)
            noise.location = (-1250, -375)
            noise.inputs["Scale"].default_value = scale * 2.2
            cells = nodes.new("ShaderNodeTexVoronoi")
            cells.location = (-1250, 20)
            cells.feature = "DISTANCE_TO_EDGE"
            cells.inputs["Scale"].default_value = scale
            links.new(tex.outputs["Object"], cells.inputs["Vector"])
            dome = nodes.new("ShaderNodeMapRange")
            dome.location = (-990, 20)
            dome.interpolation_type = "SMOOTHSTEP"
            dome.inputs["From Max"].default_value = 0.32
            links.new(cells.outputs["Distance"], dome.inputs[0])
            mix = nodes.new("ShaderNodeMixRGB")
            mix.location = (-740, 20)
            mix.inputs[0].default_value = 0.42
            links.new(dome.outputs[0], mix.inputs[1])
            links.new(height, mix.inputs[2])
            height = mix.outputs[0]
        links.new(height, bump.inputs["Height"])
        links.new(bump.outputs["Normal"], node.inputs["Normal"])
    return m


def _name(value):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value.encode()) > 63
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Name must be 1 to 63 UTF-8 bytes with no control characters")
    return value


def _make(context, txn, spec, project):
    name = _name(spec["name"])
    if bpy.data.objects.get(name):
        raise ValueError(f"Choose a new object name: {name}")
    index = Index(context, project) if spec.get("conform") or spec.get("kind") == "layer" else None
    vertices, faces = geometry(spec, index)
    txn.vertex_budget -= len(vertices)
    if txn.vertex_budget < 0:
        raise ValueError("Total vertex budget exceeded")
    mesh = bpy.data.meshes.new(name)
    txn.meshes.append(mesh)
    mesh.from_pydata(vertices.tolist(), [], faces)
    mesh.update(calc_edges=True)
    if mesh.validate(clean_customdata=False):
        raise ValueError(f"{name}: invalid topology. Check section order and steps.")
    mesh.calc_loop_triangles()
    tiny = sum(t.area <= 1e-15 for t in mesh.loop_triangles)
    if tiny:
        raise ValueError(f"{name}: {tiny} degenerate triangles. Adjust sections.")
    smooth = spec.get("smooth", True)
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = p.loop_total <= 4
    obj = bpy.data.objects.new(name, mesh)
    txn.created.append(obj)
    group = context.scene.collection
    if spec.get("collection"):
        label = _name(spec["collection"])
        group = bpy.data.collections.get(label)
        if not group:
            group = bpy.data.collections.new(label)
            txn.collections.append(group)
            context.scene.collection.children.link(group)
        elif group.library or group not in context.scene.collection.children_recursive:
            raise ValueError("Collection must be local and linked to this scene")
    group.objects.link(obj)
    if obj.name != name:
        raise ValueError(f"Blender changed the requested name: {name}")
    mesh.materials.append(_material(spec, txn))
    obj["astra_recipe"] = json.dumps(
        {k: v for k, v in spec.items() if k != "branches"}, ensure_ascii=False, allow_nan=False
    )
    return dict(
        name=name,
        vertices=len(vertices),
        faces=len(faces),
        triangles=len(mesh.loop_triangles),
        kind=spec["kind"],
    )


def expand(spec):
    yield {k: v for k, v in spec.items() if k != "branches"}
    if "branches" not in spec:
        return
    if spec["kind"] not in ("strand", "sweep"):
        raise ValueError("Branches require a sweep or strand")
    if len(spec["branches"]) > 256:
        raise ValueError("At most 256 branches")
    centers = _dense(
        [row[:3] for row in spec["path"]],
        spec.get("steps", 5),
        spec.get("closed", False),
        spec.get("interpolation", "smooth"),
    )
    for branch in spec["branches"]:
        part = {
            k: v
            for k, v in spec.items()
            if k not in ("path", "name", "branches", "closed", "twist", "axis")
        }
        part.update(branch)
        t = number(part.pop("at"), 0, 1, "branch position")
        point = centers[round(t * (len(centers) - 1))]
        if "branches" in part:
            raise ValueError("Use one level of branching")
        part["path"] = [point.tolist()] + part["path"]
        yield part


def construct(context, txn, recipes, project=None):
    if not isinstance(recipes, list) or not 1 <= len(recipes) <= 512:
        raise ValueError("Provide a list of 1 to 512 shapes")
    result = []
    for recipe in recipes:
        for spec in expand(recipe):
            result.append(_make(context, txn, spec, project))
    context.view_layer.update()
    return result


def curve_recipe(obj, name, radius, kind="sweep"):
    """Read a single Blender spline into an independent editable mesh recipe."""
    if not obj or obj.type != "CURVE" or len(obj.data.splines) != 1:
        raise ValueError("Select a curve with one Bezier or poly spline")
    spline = obj.data.splines[0]
    if spline.type not in ("BEZIER", "POLY"):
        raise ValueError("Convert this spline to poly or Bezier first.")
    points = []
    if spline.type == "BEZIER":
        from mathutils.geometry import interpolate_bezier

        ctrl = list(spline.bezier_points)
        pairs = zip(ctrl, ctrl[1:] + ctrl[: int(spline.use_cyclic_u)])
        for a, b in pairs:
            coords = interpolate_bezier(a.co, a.handle_right, b.handle_left, b.co, 9)
            for j, p in enumerate(coords[:-1]):
                points.append((p, (1 - j / 8) * a.radius + (j / 8) * b.radius))
        if not spline.use_cyclic_u:
            points.append((ctrl[-1].co, ctrl[-1].radius))
    else:
        points = [(p.co.xyz, p.radius) for p in spline.points]
    if len(points) < 2:
        raise ValueError("Use a curve with at least two points")
    path = [[*list(obj.matrix_world @ co), float(r * radius)] for co, r in points]
    spec = dict(name=name, kind=kind, path=path, steps=2)
    if kind == "seam":
        return dict(spec, path=[p[:3] for p in path], radius=radius, closed=spline.use_cyclic_u)
    if kind == "strand":
        if spline.use_cyclic_u:
            raise ValueError("Strands use open paths")
        for j, p in enumerate(path):
            p[3] *= 1 - (j / (len(path) - 1)) ** 2
    else:
        spec["closed"] = spline.use_cyclic_u
    return spec
