# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
import numpy as np

from ..character.geometry import rgb

FLAT = {"ink", "glint", "brow", "pupil", "iris", "iris_top", "iris_light", "sclera", "rose", "mouth", "lip"}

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
