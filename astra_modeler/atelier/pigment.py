# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour selected meshes or paint local UV patches with bounded SVG paths.

Coordinates always refer to the construction cage. Changes survive proportions,
sculpting and posing. The paint travels to the GLB in the existing attributes
and atlas. Neither source XML nor a filesystem dependency enters the recipe.
"""

import fnmatch
import re
from functools import lru_cache
from xml.etree import ElementTree as ET

import numpy as np

from ..character.geometry import rgb
from ..scene import array
from . import accents, vector
from .brush import ATTRIBUTE

LAYER = "Astra.tint"
VIEW = "-250 0 500 1000"
ATTRIBUTES = {
    "id",
    "d",
    "data-pieces",
    "fill",
    "fill-opacity",
    "data-mirror",
    "data-chart",
    "data-effect",
    "data-side",
}
# All marks are clipped to the logical chart, clear of all other UVs.
CHARTS = {
    "bodice": ("Uniform.Top", accents.TOP, (-74, 176, 74, 370)),
    "back": ("Uniform.Top", accents.BACK, (-74, 176, 74, 370)),
    "forehead": ("Face.Head", accents.HEAD, (-47, 82, 47, 139)),
    "arm": ("Body.Skin", accents.ARM, (0, 171, 141, 375)),
    "hand": ("Body.Skin", accents.HAND, (113, 399, 175, 517)),
    "leg": ("Body.Skin", accents.LEG, (5, 502, 86, 719)),
    "shorts": ("Body.Skin", accents.HIP_FRONT, (-74, 375, 74, 478)),
    "seat": ("Body.Skin", accents.HIP_BACK, (-74, 375, 74, 478)),
}
SHARED = {"arm", "hand", "leg"}


@lru_cache(maxsize=192)
def contour(data):
    shape = vector.polyline(vector.path(data, closed=True, limit=36), steps=10)
    if len(shape) < 3 or np.max(abs(shape)) > 2000 or (np.ptp(shape, axis=0) <= 0).any():
        raise ValueError("Short or oversized paint path")
    shape.flags.writeable = False
    return shape


def parse(item):
    if (
        not isinstance(item, dict)
        or item.keys() - ATTRIBUTES
        or not all(
            isinstance(v, str)
            and v.isascii()
            and len(v) <= (4096 if k == "d" else 1600)
            and all(c.isprintable() or c in "\t\n\r" for c in v)
            for k, v in item.items()
        )
    ):
        raise ValueError("Use closed SVG paths with supported paint attributes only")
    if "id" in item and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,62}", item["id"]):
        raise ValueError("Use short SVG path IDs")
    shape = contour(item.get("d"))
    code = item.get("fill", "")
    if not re.fullmatch("#[a-fA-F0-9]{6}", code):
        raise ValueError("Use six-digit hex fills")
    value = item.get("fill-opacity", "1")
    if not re.fullmatch(vector.NUMBER, value) or not 0 < float(value) <= 1:
        raise ValueError("Use opacity between zero (exclusive) and one")
    mirror = "data-mirror" in item
    if mirror and (item["data-mirror"] != "x" or shape[:, 0].min() < 0):
        raise ValueError("Use data-mirror=x with a path on the positive X side")
    chart = item.get("data-chart")
    names = item.get("data-pieces", "").split()
    effect = item.get("data-effect", "multiply" if chart else "tint")
    side = item.get("data-side", "both")
    if side not in ("front", "back", "both") or effect not in ("multiply", "tint", "flat"):
        raise ValueError("Unknown pigment effect or side")
    if chart is not None:
        if chart not in CHARTS or effect == "tint" or "data-pieces" in item or side != "both":
            raise ValueError("Use one known chart with a flat or multiply fill")
        box = CHARTS[chart][2]
        if (shape < box[:2]).any() or (shape > box[2:]).any():
            raise ValueError(f"Keep the paint inside {chart} bounds {box}")
        if mirror and chart in SHARED:
            raise ValueError("This chart is already shared by both limbs")
    elif not (0 < len(names) <= 16 and all(re.fullmatch(r"[A-Za-z0-9_.?-]{1,96}", k) for k in names)):
        raise ValueError("Specify up to sixteen exact piece names or ? wildcards")
    return shape, code, float(value), chart, names, mirror, effect, side


def validate(strokes, *, settings=None):
    if not isinstance(strokes, list) or not 1 <= len(strokes) <= 96:
        raise ValueError("Use a list of 1 to 96 paint paths")
    names = set()
    total = 0
    for item in strokes:
        _, _, _, chart, *_ = parse(item)
        if "id" in item:
            if item["id"] in names:
                raise ValueError("Use a unique ID for each paint path")
            names.add(item["id"])
        total += sum(map(len, item.values()))
        if total > 100000:
            raise ValueError("Simplify the paint sheet")
        if settings and chart:
            if not settings["finish"]["accents"]:
                raise ValueError("Set finish.accents above zero to enable chart painting")
            if chart in ("shorts", "seat") and settings["outfit"]["style"] not in (
                "sport",
                "training",
                "shorts",
            ):
                raise ValueError("Use shorts or seat with a fitted shorts style")
    return [dict(item) for item in strokes]


def read(source):
    root = vector.document(source, limit=112)
    if set(root.attrib) - {"width", "height", "viewBox", "data-name"} or root.get("viewBox") != VIEW:
        raise ValueError(f'Use viewBox="{VIEW}" and optional size only')
    strokes = []
    for node in root:
        if vector.tag(node) in ("title", "desc") and not len(node):
            continue
        if vector.tag(node) != "path" or len(node):
            raise ValueError("Use direct SVG paths without transforms or styles")
        if node.get("data-guide") in CHARTS and not set(node.attrib) - {
            "data-guide",
            "d",
            "fill",
            "fill-opacity",
        }:
            continue
        strokes.append(dict(node.attrib))
    return validate(strokes)


def sheet(strokes, guides=None):
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="800", height="1600", viewBox=VIEW)
    if guides:
        ET.SubElement(root, "title").text = "Astra • local paint areas • guides skipped on import"
        for name, data in guides.items():
            fill = "#53ABA7" if name in SHARED else "#7775A2"
            ET.SubElement(
                root, "path", {"data-guide": name, "fill": fill, "fill-opacity": ".25", "d": data}
            )
    if strokes is not None:
        for item in validate(strokes):
            ET.SubElement(root, "path", item)
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode") + "\n"


def design(obj):
    mesh = obj.data
    layer = mesh.attributes.get(ATTRIBUTE)
    if not layer or layer.domain != "POINT" or layer.data_type != "FLOAT_VECTOR":
        raise ValueError("No original design positions on " + obj.name)
    xyz = array(layer.data, "vector", 3)
    if not np.isfinite(xyz).all():
        raise ValueError("Invalid original design attribute")
    return xyz


def silhouettes(obj, xyz, style):
    """Trace the visible contour of each paintable patch in construction space.

    Cancel shared edges before writing the SVG guide. Keep equally directed
    boundary runs so overlapping front-facing surfaces use nonzero winding.
    """
    mesh = obj.data
    ids, sizes, centers = accents.polygons(mesh, xyz)
    if not len(ids):
        return
    triangles = array(mesh.loop_triangles, "vertices", 3, np.int32)
    faces = array(mesh.loop_triangles, "polygon_index", 1, np.int32).ravel()
    for chart, active in accents.regions(obj.get("astra_piece"), style, centers):
        name = next(k for k, (_, c, _) in CHARTS.items() if c == chart)
        if name in ("seat", "back"):
            continue
        # Shared regions are drawn once on the designated side of the paper.
        if name in SHARED:
            active &= centers[:, 0] > 0
        xy = xyz[:, [0, 2]]
        tri = triangles[active[faces]]
        if len(tri) == 0:
            continue
        p, q, r = xy[tri].transpose(1, 0, 2)
        u, v = q - p, r - p
        reverse = u[:, 0] * v[:, 1] < u[:, 1] * v[:, 0]
        tri[reverse] = tri[reverse, ::-1]
        edges = np.column_stack([tri.ravel(), tri[:, [1, 2, 0]].ravel()])
        pairs, indices = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True)
        weights = np.bincount(indices.ravel(), np.sign(edges[:, 1] - edges[:, 0]))
        next_point = {}
        for (a, b), n in zip(pairs, weights.astype(int)):
            if n and a != b:
                a, b = (a, b) if n > 0 else (b, a)
                next_point.setdefault(a, []).extend([b] * abs(n))
        data = []
        while next_point:
            origin = a = next(iter(next_point))
            command = "M"
            while True:
                x, t = xy[a]
                data.append(f"{command}{x:.1f} {t:.1f}")
                command = "L"
                b = next_point[a].pop()
                if not next_point[a]:
                    del next_point[a]
                a = b
                if a == origin:
                    break
            data.append("Z")
        if data:
            yield name, "".join(data)


def inventory(parts, settings):
    entries = {}
    guides = {}
    style = settings["outfit"]["style"]
    unavailable = []
    for key, obj in sorted(parts.items()):
        try:
            xyz = design(obj)
        except ValueError:
            unavailable.append(key)
            continue
        if not len(xyz):
            unavailable.append(key)
            continue
        entries[key] = dict(
            vertices=len(xyz),
            role=obj.get("astra_role"),
            min=np.round(xyz.astype(float).min(axis=0), 2).tolist(),
            max=np.round(xyz.astype(float).max(axis=0), 2).tolist(),
        )
        if key in accents.CHARTS:
            guides.update(silhouettes(obj, xyz, style))
    windows = {
        k: dict(piece=q, window=box, both_limbs=k in SHARED)
        for k, (q, _, box) in CHARTS.items()
        if k in guides or (k == "seat" and "shorts" in guides) or (k == "back" and "bodice" in guides)
    }
    return dict(
        format="astra-surfaces-1",
        axes=["x", "y (back)", "row (down)"],
        space="Construction coordinates before proportions, sculpt, pose or manual mesh edits",
        svg="paint-map.svg",
        viewBox=VIEW,
        input="Add paths to the map, keep or remove data-guide paths, rebuild a copy using --paint-svg",
        texture_enabled=bool(settings["finish"]["accents"]),
        charts=windows,
        parts=entries,
        unavailable=unavailable,
    ), guides


def covered(obj):
    """Texels reached by actual triangles, excluding the constant colour samples."""
    from .outline import scan

    mesh = obj.data
    uv = array(mesh.uv_layers[accents.LAYER].data, "uv", 2).astype(float)
    uv[:, 1] = 1 - uv[:, 1]
    uv *= accents.SIZE
    tri = array(mesh.loop_triangles, "loops", 3, np.int32)
    p, q, r = uv[tri].transpose(1, 0, 2)
    u, v = q - p, r - p
    reverse = u[:, 0] * v[:, 1] < u[:, 1] * v[:, 0]
    tri[reverse] = tri[reverse, ::-1]
    return scan(uv, tri, (accents.SIZE, accents.SIZE), 1)[0]


def raster(shape, chart, mirror):
    """Fill a closed contour with a 4 x 4 subpixel grid and even-odd winding."""
    px = accents.project(shape, chart)
    lo, hi = np.floor(px.min(0)).astype(int), np.ceil(px.max(0)).astype(int)
    if mirror:
        lo[0] = 2 * chart[0] - hi[0]
    box = accents.BOXES[chart]
    if chart == accents.ARM:
        # Clip the horizontal stroke intervals to this slanted patch.
        lo[0] = max(lo[0], box[0])
        hi[0] = min(hi[0], box[2])
        if lo[0] >= hi[0]:
            raise ValueError("The stroke lies outside the arm patch")
    if (lo < box[:2]).any() or (hi > box[2:]).any():
        raise ValueError("Paint path exceeds the reserved patch")
    x0, y0 = lo
    x1, y1 = hi
    w, h = (hi - lo) * 4
    a = (px - lo) * 4
    b = np.roll(a, -1, axis=0)
    start = np.ceil(np.minimum(a[:, 1], b[:, 1]) - 0.5).astype(int)
    stop = np.ceil(np.maximum(a[:, 1], b[:, 1]) - 0.5).astype(int)
    n = stop - start
    ids = np.repeat(np.arange(len(n)), n)
    y = start[ids] + np.arange(len(ids)) - (np.cumsum(n) - n)[ids]
    dx, dy = (b[ids] - a[ids]).T
    hit = a[ids, 0] + dx * (y + 0.5 - a[ids, 1]) / dy
    x = np.clip(np.ceil(hit - 0.5).astype(int), 0, w)
    changes = np.zeros((h, w + 1), dtype=np.uint8)
    np.bitwise_xor.at(changes, (y, x), 1)
    fill = np.bitwise_xor.accumulate(changes[:, :-1], axis=1)
    sample = fill.reshape(h // 4, 4, w // 4, 4).mean(axis=(1, 3), dtype=np.float32)
    if mirror:
        sample = np.maximum(sample, sample[:, ::-1])
    return np.s_[y0:y1, x0:x1], sample


def inside(points, shape):
    """Even-odd fill for a short closed SVG contour, evaluated in design space."""
    x, y = points.T
    coverage = np.zeros(len(x), bool)
    (a, b) = shape[-1]
    for u, v in shape:
        if v != b:
            coverage ^= ((y >= v) != (y >= b)) & (x < a + (u - a) * (y - b) / (v - b))
        a, b = u, v
    return coverage


def match(parts, patterns):
    found = set()
    for pattern in patterns:
        names = [k for k in parts if fnmatch.fnmatchcase(k, pattern)]
        if not names:
            raise ValueError("No piece matches " + pattern)
        found.update(names)
    return sorted(found)


def vertices(obj, polygon, mirror, ink, alpha, effect, side):
    chart = design(obj)[:, [0, 2]]
    if mirror:
        chart[:, 0] = abs(chart[:, 0])
    mask = inside(chart, polygon)
    if side != "both":
        y = design(obj)[:, 1]
        mask &= y < 0 if side == "front" else y >= 0
    if not mask.any():
        return 0
    layer = obj.data.color_attributes.get(LAYER)
    if not layer or layer.domain != "POINT" or obj.data.users != 1:
        raise ValueError("Use single-user meshes with the original POINT pigment")
    samples = array(layer.data, "color", 4)
    base = samples[mask, :3]
    if effect == "tint":
        # Preserve local lightness variation from the authored sections, glints
        # and baked contact shadows. Avoid multiplying bright pixels out of gamut.
        luminance = base @ np.array([0.2126, 0.7152, 0.0722])
        relative = luminance / max(1e-4, np.median(luminance))
        tone = np.sqrt(np.maximum(0, relative))
        colour = ink * np.minimum(tone[:, None], 1)
        colour += (1 - ink) * np.clip(tone[:, None] - 1, 0, 0.85)
    elif effect == "multiply":
        colour = base * ink
    else:
        colour = ink
    samples[mask, :3] = base * (1 - alpha) + alpha * colour
    layer.data.foreach_set("color", samples.ravel())
    obj.data.update()
    return int(mask.sum())


def apply(parts, strokes, paper):
    """Run in scene-linear light before packing the single sRGB image."""
    record = []
    masks = {}
    for i, op in enumerate(strokes):
        shape, code, strength, chart, keys, mirror, effect, side = parse(op)
        label = op.get("id", str(i + 1))
        item = dict(path=label, pigment=code, opacity=strength, effect=effect)
        ink = rgb(code)
        if chart:
            key, patch, _ = CHARTS[chart]
            if paper is None or key not in parts:
                raise ValueError(f"Missing paint chart {chart}")
            if key not in masks:
                masks[key] = covered(parts[key])
            crop, weight = raster(shape, patch, mirror)
            alpha = weight[..., None] * strength
            target = paper[crop]
            target[:] = target * (1 - alpha) + alpha * (ink if effect == "flat" else ink * target)
            count = (weight > 0) & masks[key][crop]
            item.update(chart=chart, pixels=int((weight > 0).sum()), mapped_pixels=int(count.sum()))
            if not item["mapped_pixels"]:
                raise ValueError(f"Paint path {label} misses the mapped area of {chart}")
        else:
            painted = {}
            for key in match(parts, keys):
                count = vertices(parts[key], shape, mirror, ink, strength, effect, side)
                if count:
                    painted[key] = count
            if not painted:
                raise ValueError(f"Paint path {label} misses its pieces {keys}")
            item.update(vertices=painted)
        record.append(item)
    return record
