# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Cycles/EEVEE cel materials driven by normals, light direction and local paint."""

import numpy as np

from ..surface import cel
from . import accents
from .style import Look


def mapped(g, name, x, y, src, start, end):
    node = g.node("MapRange", name, x, y)
    node.interpolation_type = "SMOOTHERSTEP"
    node.clamp = True
    g.feed(node, "Value", src)
    g.feed(node, "From Min", start)
    g.feed(node, "From Max", end)
    return node.outputs[0]


def hair_shadow(palette):
    """Keep a cool or saturated base hue legible on the unlit side."""
    from ..character.geometry import rgb

    base = rgb(palette["hair"])
    tint = (rgb(palette["shadow"]) + 0.012) / (base + 0.021)
    hue = np.clip(tint / tint.mean() - 1.0, -0.63, 0.63)
    warm = (base[0] - base[1]) / (max(base) + 0.055)
    neutral = [0.463 + 0.15 * warm, 0.45 - 0.085 * warm, 0.525 - 0.062 * warm]
    return np.clip(neutral + 0.215 * hue, 0.24, 0.75)


def tones(role, portrait, palette):
    hair = role in cel.HAIR
    metal = role in {"gold", "gem"}
    if portrait:
        shadow = (0.945, 0.718, 0.74)
        width = 0.20
    elif role == "nail":
        shadow = (0.98, 0.87, 0.94)
        width = 0.19
    elif role == "skin":
        shadow = (0.899, 0.59, 0.599)
        width = 0.095
    elif hair:
        shadow = hair_shadow(palette)
        width = 0.12
    elif metal:
        shadow = (0.47, 0.33, 0.39)
        width = 0.04
    elif role in ("shirt", "leather", "lace"):
        shadow = (0.736, 0.621, 0.616)
        width = 0.047
    else:
        shadow = (0.513, 0.48, 0.59)
        width = 0.055
    terminator = -0.03 if portrait else 0.04 if hair else 0.12
    return hair, metal, shadow, width, terminator


def lighting(role, portrait, palette, amount, look):
    """Use one cel threshold and colour ramp in Blender and glTF's static bake."""
    hair, metal, shadow, width, terminator = tones(role, portrait, palette)
    width *= look.blend(cel=0.11, ink=0.18, wash=2.8, jewel=1.56, control=look.edge_softness)
    hard = look.blend(start=0.61, cel=0.99, ink=0.97, wash=0.16, jewel=0.47)
    if look.cel:
        sharp = np.array([0.28, 0.18, 0.21] if hair else [0.56, 0.29, 0.27])
        shadow = np.asarray(shadow) * (1 - look.cel) + sharp * look.cel
        terminator += look.cel * (0.14 if hair else -0.26 if portrait else -0.01)
    level = look.blend(ink=0.09 if portrait or role == "skin" else 0.82, cel=1.23, wash=0.61, jewel=1.18)
    low = np.maximum(0.075, 1.0 + (np.asarray(shadow) - 1.0) * amount * level)
    if not look.amount:
        low = np.maximum(0.12, low)
    upper = 1 + np.array([0.04, 0.03, 0.035]) * look.blend(cel=0, ink=0, wash=0.74, jewel=1.32)
    return (hair, metal, width, terminator, hard, look.mono(low), look.mono(upper))


def flatten(role, portrait, base, normals, cfg):
    """The static component of the shader, in linear RGB, without the rim."""
    if role in cel.FLAT:
        return base

    def smooth(value, a, b):
        t = np.clip((value - a) / (b - a), 0.0, 1.0)
        return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)

    look = Look(cfg.get("style"))
    hair, metal, width, terminator, hard, low, upper = lighting(
        role, portrait, cfg["palette"], cfg["finish"]["shadow"], look
    )
    light = np.asarray(cfg["light"])
    key = normals @ (light / np.linalg.norm(light))
    cut = smooth(key, terminator - width, terminator + width)
    roll = smooth(key, -0.45, 1.0)
    mix = (hard * cut + (1 - hard) * roll)[:, None]
    paint = base * (low + mix * (upper - low))
    if metal:
        paint += smooth(key, 0.76, 0.96)[:, None] * look.mono([0.29, 0.21, 0.075])
    return paint


def material(role, frame, light, portrait, amount, overlay, key, look):
    mat, g = cel._make(role + (" • portrait" if portrait else ""), frame.color(role))
    attr = g.node("VertexColor", "Astra • Pigment", -1030, 420)
    attr.layer_name = "Astra.tint"
    color = attr.outputs["Color"]
    if key:
        color = accents.apply(g, color, overlay, key)
    if role in cel.FLAT:
        g.output(-790, 410, color)
        return mat
    source = g.node("Group", "Astra • Key", -1050, 40)
    source.node_tree = light
    key = source.outputs["Key"]
    hair, metal, width, terminator, hard, lower, upper = lighting(
        role, portrait, frame.palette, amount, look
    )
    t = mapped(g, "Cel break", -803, 65, key, terminator - width, terminator + width)
    soft = mapped(g, "Soft roll", -801, -242, key, -0.45, 1.0)
    cut = g.math("MULTIPLY", "Painted shadow", -575, 90, t, hard)
    roll = g.math("MULTIPLY", "Roundness", -575, -145, soft, 1 - hard)
    mix = g.math("ADD", "Form", -353, 80, cut, roll)
    factor = g.mix("Shadow colours", -135, 160, mix, (*lower, 1.0), (*upper, 1.0))
    painted = g.vec("MULTIPLY", "Pigment", 97, 415, color, factor)
    if not portrait or look.jewel:
        edge = mapped(g, "Thin rim", -320, -315, source.outputs["Grazing"], 0.69, 0.87)
        rim = (0.071, 0.048, 0.041) if role == "skin" else (0.037, 0.032, 0.050)
        if portrait:
            rim = np.array([0.64, 0.41, 0.16]) * look.jewel
        else:
            rim = np.asarray(rim) * look.blend(cel=0.01, ink=0, wash=0.79, jewel=1.9)
            if hair:
                rim += np.array([0.27, 0.060, 0.008]) * look.jewel * look.hair_gloss
        fresnel = g.vec("MULTIPLY", "Rim colour", -23, -174, edge, rim)
        painted = g.vec("ADD", "Grazing light", 320, 410, painted, fresnel)
    if metal or hair or role == "boot":
        power = 0.79 if metal else 0.92 if hair else 0.975
        spot = mapped(
            g, "Specular", -512, -576, source.outputs["Gloss"], power, power + (0.079 if hair else 0.049)
        )
        tint = (0.55, 0.49, 0.235) if metal else (0.031, 0.015, 0.018) if hair else (0.053, 0.035, 0.064)
        tint = np.asarray(tint) * look.blend(
            cel=0, ink=0, wash=0.54, jewel=1.63, control=look.hair_gloss if hair else 1.0
        )
        spec = g.vec("MULTIPLY", "Lustre", 223, -213, spot, tint)
        painted = g.vec("ADD", "Shine", 560, 360, painted, spec)
    g.output(806, 363, painted)
    return mat


def contour(key, role):
    if ".Eye.Lid" in key:
        return None
    if key == "Body.Skin":
        return "814344", 0.84
    if key == "Face.Head" or role == "skin":
        return "813A38", 0.52
    if role == "hair":
        return "512133", 0.50
    if role in (
        "skirt",
        "lining",
        "jacket",
        "shirt",
        "tights",
        "boot",
        "leather",
        "enamel",
        "ribbon",
        "sole",
    ):
        return "311E31", 0.72
    if role == "gold":
        return "814324", 0.24
    return None


def portrait_normals(figure, head):
    # Blend toward the broad facial plane around the bridge and lips.
    # Preserve geometric normals at the silhouette, behind the head, and
    # on every separate detail. The rig carries these split normals.
    from ..scene import array
    from .geometry import ramp, unit

    amount = figure.cfg["face"]["softness"]
    if not amount:
        return
    x, y, t = figure.local["Face.Head"].T
    region = ramp(np.abs(x), 22, 7) * ramp(t, 96, 117) * ramp(t, 158, 147) * ramp(y, -24, -38)
    weight = (amount * region)[:, None]
    raw = array(head.vertices, "normal", 3)
    plane = unit(np.column_stack((x / 70, -np.ones_like(y), (123 - t) / 145)))
    broad = unit(raw * (1 - weight) + plane * weight)
    head.normals_split_custom_set_from_vertices(broad.tolist())


def groom_normals(figure, objects):
    """Blend normals on outward ridges into the overall cranial surface.

    Use head space, never the camera. Keep facing changes on folds and the
    underside so the clumps read in profile as well as from the front.
    """
    from ..scene import array
    from .geometry import ramp, unit

    look = Look(figure.cfg["style"])
    for name, rec in figure.locks.layout.records.items():
        if rec["rank"] == "accent":
            continue
        key = "Hair." + name
        mesh = objects[key].data
        x, y, t = figure.local[key].T
        nx, ny, nz = (x / 51, (y - 4) / 63, (93 - t.clip(max=110)) / 68)
        plane = unit(np.column_stack([nx, ny, nz]))
        raw = array(mesh.vertices, "normal", 3)
        strength = look.blend(start=0.38, cel=0.46, wash=0.52, ink=0.46, jewel=0.32)
        strength += ramp(t, 78, 51) * (0.81 - strength)
        if rec["zone"] in ("crown", "back", "temple"):
            from .locks_color import support

            strength += (0.78 - strength) * support(figure.local[key])
        mix = strength * ramp((plane * raw).sum(1), -0.36, 0.48) * ramp(t, 186, 128)
        if look.wash and figure.cfg["hair"]["fringe"] == "straight" and rec["zone"] in ("fringe", "temple"):
            mix += (1 - mix) * look.wash * 0.97 * ramp(t, 65, 97) * ramp((plane * raw).sum(1), -0.76, 0.13)
        blended = unit(raw * (1 - mix[:, None]) + plane * mix[:, None])
        mesh.normals_split_custom_set_from_vertices(blended.tolist())
        # An extremely fine closed fan can have zero-length custom
        # corner normals in Blender. Keep that last fan faceted, using
        # its actual triangle normals. Leave every other station smooth.
        if mesh.vertices[-1].normal.length_squared < 1.0e-12:
            pole = len(mesh.vertices) - 1
            for tri in mesh.polygons:
                if pole in tri.vertices and len(tri.vertices) == 3:
                    tri.use_smooth = False
            mesh.update()


def vertex_normals(mesh):
    # Export the actual custom shading from the saved mesh. The head is
    # smooth and all face corners at a vertex share its normal.
    from ..scene import array

    if mesh.has_custom_normals:
        ids = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
        vectors = array(mesh.corner_normals, "vector", 3)
        if len(ids) == len(vectors):
            result = np.zeros((len(mesh.vertices), 3))
            np.add.at(result, ids, vectors)
            return result
    return array(mesh.vertices, "normal", 3)


def apply(figure, objects):
    portrait_normals(figure, objects["Face.Head"].data)
    if figure.locks.layout.cut:
        from .locks_color import blend

        blend(figure.locks.layout.records, figure.local, objects, figure.cfg)
        groom_normals(figure, objects)
    frame = figure.frame
    finish = figure.cfg["finish"]
    group = cel.lighting(frame, figure.cfg["light"])
    materials = {}
    ink = {}
    overlay = accents.make(figure, objects) if finish["accents"] else None
    if not overlay and "paint" in figure.cfg:
        from . import pigment

        figure.pigment = pigment.apply(objects, figure.cfg["paint"], None)
    look = Look(figure.cfg.get("style"))
    for key, obj in objects.items():
        if look.ink:
            from ..scene import array

            # Desaturate both the preview and export colors once, including
            # painted SVG tints, after recording the unmodified design.
            for label in ("Astra.tint", "Astra.preview"):
                attr = obj.data.color_attributes.get(label)
                if attr:
                    rgba = array(attr.data, "color", 4).copy()
                    rgba[:, :3] = look.mono(rgba[:, :3])
                    attr.data.foreach_set("color", np.ascontiguousarray(rgba, dtype=np.float32).ravel())
        role = frame.pieces[key].role
        chart = key if overlay and key in overlay[1] else None
        portrait = key == "Face.Head" or ".Eye.Lid" in key
        token = (role, portrait, "Hair" if chart and role == "hair" else chart)
        if token not in materials:
            materials[token] = material(
                role, frame, group, portrait, finish["shadow"], overlay, chart, look
            )
        obj.data.materials.append(materials[token])
        line = contour(key, role)
        if not line or not finish["stroke"]:
            continue
        color, width = look.line(*line, role, frame.palette)
        if role == "hair" and figure.locks.layout.cut:
            record = figure.locks.layout.records.get(key.split(".")[1], {})
            if record.get("rank") == "accent":
                continue
            if look.wash and record.get("zone") == "fringe" and figure.cfg["hair"]["fringe"] == "straight":
                width *= 0.37
            if record.get("zone") == "crown":
                width *= 0.41
            width *= look.blend(start=0.50, cel=0.54, ink=0.45, wash=0.19, jewel=0.29)
        if color not in ink:
            ink[color] = cel.ink(color)
        obj.data.materials.append(ink[color])
        m = obj.modifiers.new("Atelier • Line", "SOLIDIFY")
        m.offset = 1.0
        m.thickness = width * finish["stroke"] * figure.space.unit
        m.use_rim = False
        m.use_flip_normals = True
        m.material_offset = 1
