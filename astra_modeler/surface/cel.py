# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-tone lighting, shaped hair highlights and an optional inverted hull. Native Blender nodes."""

import bpy
import numpy as np

from ..character.geometry import rgb
from ..scene import local_vertices, transform

FLAT = {"ink", "glint", "brow", "pupil", "iris", "iris_top", "iris_light", "sclera", "rose", "mouth", "lip"}
METAL = {"gold", "gem", "enamel", "nail"}
HAIR = {"hair", "sheen", "shadow"}


class Graph:
    """Leave node graphs readable and material parameters accessible after export."""

    def __init__(self, tree):
        self.tree = tree
        self.tree.nodes.clear()

    def node(self, kind, name, x, y):
        node = self.tree.nodes.new("ShaderNode" + kind if not kind.startswith("Node") else kind)
        node.label = name
        node.name = name
        node.location = (x, y)
        return node

    def feed(self, node, slot, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, node.inputs[slot])
        else:
            node.inputs[slot].default_value = value

    def calc(self, kind, op, name, x, y, a, b=None):
        node = self.node(kind, name, x, y)
        node.operation = op
        self.feed(node, 0, a)
        if b is not None:
            self.feed(node, 1, b)
        return node.outputs["Value" if kind == "Math" or op == "DOT_PRODUCT" else "Vector"]

    def math(self, *args):
        return self.calc("Math", *args)

    def vec(self, *args):
        return self.calc("VectorMath", *args)

    def mix(self, name, x, y, f, a, b):
        node = self.node("MixRGB", name, x, y)
        self.feed(node, 0, f)
        self.feed(node, 1, a)
        self.feed(node, 2, b)
        return node.outputs["Color"]

    def output(self, x, y, value):
        light = self.node("Emission", "Pigment", x, y)
        self.feed(light, "Color", value)
        output = self.node("OutputMaterial", "Surface", x + 227, y)
        self.feed(output, "Surface", light.outputs[0])


def lighting(frame, light):
    group = bpy.data.node_groups.new("Astra • Cel key", "ShaderNodeTree")
    for name in ("Key", "Grazing", "Gloss"):
        group.interface.new_socket(name=name, in_out="OUTPUT", socket_type="NodeSocketFloat")
    g = Graph(group)
    geo = g.node("NewGeometry", "World surface", -740, 190)
    vec = g.vec("NORMALIZE", "Light direction", -740, 460, frame.basis @ np.array(light))
    n = geo.outputs["Normal"]
    v = geo.outputs["Incoming"]
    dot = g.vec("DOT_PRODUCT", "Key", -111, 405, n, vec)
    rim = g.vec("DOT_PRODUCT", "Incidence", -491, 110, n, v)
    gloss = g.vec("ADD", "Halfway", -478, -105, v, vec)
    normal = g.vec("NORMALIZE", "Normalize", -241, -137, gloss)
    gloss = g.vec("DOT_PRODUCT", "Specular", -13, -117, n, normal)
    edge = g.math("SUBTRACT", "Rim", -237, 139, 1.0, rim)
    sink = g.node("NodeGroupOutput", "Lighting", 245, 154)
    for k, src in enumerate((dot, edge, gloss)):
        g.feed(sink, k, src)
    return group


def _make(name, color):
    mat = bpy.data.materials.new("Astra • Cel • " + name)
    mat.diffuse_color = (*color, 1.0)
    if not mat.use_nodes:
        mat.use_nodes = True
    return mat, Graph(mat.node_tree)


def material(role, frame, group, art=None, portrait=False):
    art = art or {}
    skin = role == "skin"
    hair = role in HAIR
    mat, g = _make(role, frame.color(role))
    colors = g.node("VertexColor", "Paint • Astra.tint", -866, 396)
    colors.layer_name = "Astra.tint"
    paint = colors.outputs["Color"]
    if role in FLAT:
        g.output(-605, 340, paint)
        return mat
    light = g.node("Group", "Astra key", -856, 38)
    light.node_tree = group
    d = light.outputs["Key"]
    t = g.math("GREATER_THAN", "Terminator", -604, 167, d, 0.087 if skin else 0.195 if hair else 0.158)
    dark = (0.932, 0.612, 0.655) if skin else (0.51, 0.485, 0.68) if hair else (0.56, 0.56, 0.675)
    lit = (1.079, 1.224, 1.224) if skin else (1.54, 1.46, 1.46) if hair else (1.14, 1.12, 1.078)
    if portrait:
        # Preserve low-contrast color on the cheeks, even near the terminator.
        dark = tuple(light + (d - light) * art.get("shade", 1) for d, light in zip(dark, lit))
        width = art.get("softness", 0) * 0.49
        if width:
            ramp = g.node("MapRange", "Soft cheek shadow", -591, -121)
            ramp.interpolation_type = "SMOOTHERSTEP"
            ramp.clamp = True
            g.feed(ramp, "Value", d)
            g.feed(ramp, "From Min", 0.087 - width)
            g.feed(ramp, "From Max", 0.087 + width)
            t = ramp.outputs[0]
    if art.get("gradient", 0):
        from ..studio.light import gradient

        t = gradient(g, t, d, art["gradient"], skin)
    if role in {"lace", "shirt"}:
        lit = (1.0, 0.981, 0.947)
        dark = (0.799, 0.694, 0.690)
    shade = g.mix("Shadow / Light", -350, 347, t, (*dark, 1.0), (*lit, 1.0))
    pigment = g.vec("MULTIPLY", "Two tones", -123, 370, paint, shade)
    if skin:
        if portrait and art.get("contact", 0):
            from ..studio.light import contact

            pigment = contact(g, pigment, art["contact"])
        g.output(720 if portrait else 136, 382, pigment)
        return mat
    if hair:
        # The authored band follows animated vertices, even if a lock bends.
        attr = g.node("Attribute", "Lock sheen", -862, -256)
        attr.attribute_name = "Astra.sheen"
        m = g.math("GREATER_THAN", "Reflective facet", -606, -235, light.outputs["Gloss"], 0.50)
        highlight = g.math("MULTIPLY", "Band", -329, -173, attr.outputs["Fac"], m)
        accent = tuple(c * art.get("shine", 1) for c in (0.073, 0.068, 0.113))
    else:
        highlight = g.math(
            "GREATER_THAN",
            "Highlight",
            -373,
            -227,
            light.outputs["Gloss"],
            0.88 if role in METAL else 0.944 if role in {"boot", "leather"} else 0.994,
        )
        accent = (
            (0.51, 0.38, 0.22)
            if role in METAL
            else (0.035, 0.029, 0.032)
            if role in {"boot", "leather"}
            else (0.014, 0.012, 0.012)
        )
    highlight = g.vec("MULTIPLY", "Shine", -100, -157, accent, highlight)
    paint = g.vec("ADD", "Glints", 157, 340, pigment, highlight)
    rim = g.math("GREATER_THAN", "Rim width", -108, 95, light.outputs["Grazing"], 0.78 if hair else 0.867)
    rim = g.vec(
        "MULTIPLY", "Cool bounce", 147, 69, rim, (0.053, 0.051, 0.096) if hair else (0.042, 0.038, 0.062)
    )
    value = g.vec("ADD", "Edge", 384, 267, paint, rim)
    g.output(620, 257, value)
    return mat


def ink(color):
    shade = rgb(color)
    mat, g = _make("Contour " + color, shade)
    mat.use_backface_culling = True
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    surface = g.node("NewGeometry", "Inverted shell", -493, 38)
    paper = g.node("BsdfTransparent", "Back side", -249, -94)
    line = g.node("Emission", "Ink", -239, 66)
    g.feed(line, "Color", (*shade, 1.0))
    mask = g.node("MixShader", "Hide the back", 2, 120)
    for i, t in enumerate((surface.outputs["Backfacing"], line.outputs[0], paper.outputs[0])):
        g.feed(mask, i, t)
    output = g.node("OutputMaterial", "Contour", 268, 148)
    g.feed(output, "Surface", mask.outputs[0])
    return mat


def _line(key, role):
    if key == "Face.Head" or key.endswith("Ear.Shell"):
        return "7B4340", 0.0049
    if key.endswith("Hand.L.Skin") or key.endswith("Hand.R.Skin") or key == "Shirt.Neck":
        return "804646", 0.0055
    if key.startswith(("Hair.", "Lock.")) and role in HAIR:
        return "201934", 0.0056
    if key == "Skirt.Scallop":
        return "895C53", 0.005
    if key.startswith("Skirt.") and key != "Skirt.Shell":
        return None
    if key.startswith(
        ("Tights.", "Sleeve.", "Jacket.", "Shirt.", "Ribbon.", "Bag.", "Belt.", "Boot.", "Skirt.")
    ):
        if role in {"shirt", "lace"}:
            return "674941", 0.0074
        if role in {"boot", "leather", "dark", "sole", "tights", "lining", "jacket", "skirt", "ribbon"}:
            return "271D31", 0.0077 if role != "ribbon" else 0.0056
    return None


def _band(obj, frame, row):
    mesh = obj.data
    p = transform(local_vertices(mesh), obj.matrix_world)
    x, y, z = ((p - frame.offset) @ np.linalg.inv(frame.basis).T).T
    z -= 8.9 if row.get("part") == "figure" else 0
    # A hand-drawn arc across the forehead with an irregular tapered boundary.
    u = z - 0.372 + 0.77 * x * x + 0.016 * np.sin(31 * x + 7 * y) + 0.008 * np.cos(63 * x)
    width = 0.031 + 0.013 * np.cos(67 * x + 11 * y) + 0.006 * np.sin(95 * x + 13 * y)
    band = np.clip((width - abs(u)) / 0.011 + 0.48, 0, 1)
    band += 0.28 * np.clip((0.012 - abs(u - 0.078)) / 0.008 + 0.5, 0, 1)
    band *= np.clip((0.07 - y) * 7.0, 0, 1) * np.clip((0.60 - abs(x)) * 7.0, 0, 1)
    attr = mesh.attributes.new("Astra.sheen", "FLOAT", "POINT")
    attr.data.foreach_set("value", np.ascontiguousarray(band, np.float32))


def paint(objects, frame, row, light=(-0.49, -0.69, 0.54), stroke=1.0):
    group = lighting(frame, light)
    materials, inks = {}, {}
    art = row.get("art", {})
    if art.get("contact", 0):
        from ..studio.light import fringe_shadow

        fringe_shadow(objects, frame, row, light)
    count = 0
    for key, obj in objects.items():
        role = frame.pieces[key].role
        portrait = (
            role == "skin"
            and key.startswith("Face.")
            and bool({"shade", "softness", "contact"} & art.keys())
        )
        token = role, portrait
        if token not in materials:
            materials[token] = material(role, frame, group, art, portrait)
        obj.data.materials.clear()
        obj.data.materials.append(materials[token])
        if role in HAIR:
            _band(obj, frame, row)
        choice = _line(key, role)
        if choice is None or not stroke:
            continue
        color, width = choice
        region = (
            "face_line"
            if key.startswith("Face.")
            else "hair_line"
            if key.startswith("Hair.")
            else "cloth_line"
        )
        width *= art.get(region, 1)
        if not width:
            continue
        if color not in inks:
            inks[color] = ink(color)
        obj.data.materials.append(inks[color])
        m = obj.modifiers.new("Astra • Ink", "SOLIDIFY")
        m.offset = 1
        m.thickness = width * row.get("scale", 1) * stroke
        m.use_rim = False
        m.use_flip_normals = True
        m.material_offset = 1
        count += 1
    return dict(
        materials=len(materials), outlines=count, stroke=stroke, light=list(light), light_group=group.name
    )
