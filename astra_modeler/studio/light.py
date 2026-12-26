# SPDX-License-Identifier: GPL-3.0-or-later
"""Soft contact and shaped tones for the stage. Static contact follows the rest face."""

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from .optics import axes


def fringe_shadow(objects, frame, row, light):
    """Bake a soft short-range cast mask onto the head only. Keep skin tint data editable."""
    head = objects.get("Face.Head")
    if head is None:
        return
    center, _, basis = axes(row, "front")
    scale = row.get("scale", 1)

    def space(p):
        return (p - center) @ basis / scale

    coords, faces = [], []
    for key, piece in frame.pieces.items():
        if not key.startswith("Hair."):
            continue
        points = space(piece.points)
        if points[:, 1].min() > -0.15 or points[:, 2].max() < -0.41:
            continue
        off = len(coords)
        coords.extend(points.tolist())
        faces.extend([tuple(i + off for i in face) for face in piece.faces])
    if not faces:
        return
    tree = BVHTree.FromPolygons(coords, faces)
    points = space(frame.pieces["Face.Head"].points)
    mask = np.zeros(len(points))
    valid = (points[:, 1] < -0.1) & (points[:, 2] < 0.55) & (points[:, 2] > -0.45)
    # Upper softbox in head space, steered toward the key light. It does not track the camera.
    d = np.asarray(light, dtype=float)
    axis = np.array([0, -1.0, 0.6]) + 0.43 * (basis.T @ frame.basis @ d) / (scale * np.linalg.norm(d))
    t = np.linspace(0, 2 * np.pi, 9, endpoint=False)
    rays = [Vector(axis).normalized()] + [
        Vector(axis + [0.48 * np.cos(a), 0, 0.38 * np.sin(a)]).normalized() for a in t
    ]
    for i in np.nonzero(valid)[0]:
        origin = Vector(points[i])
        strength = 0
        for ray in rays:
            distance = tree.ray_cast(origin, ray, 0.25)[3]
            if distance is not None:
                strength += max(0, 1 - (distance / 0.25) ** 2)
        mask[i] = strength / len(rays)
    # Smooth the finite set of projected rays along actual mesh edges.
    edges = np.empty(len(head.data.edges) * 2, np.int32)
    head.data.edges.foreach_get("vertices", edges)
    u, v = edges.reshape(-1, 2).T
    a, b = np.r_[u, v], np.r_[v, u]
    weight = np.maximum(1, np.bincount(a, minlength=len(mask)))
    for _ in range(2):
        mask = 0.35 * mask + 0.65 * np.bincount(a, weights=mask[b], minlength=len(mask)) / weight
    attr = head.data.attributes.new("Astra.contact", "FLOAT", "POINT")
    attr.data.foreach_set("value", np.ascontiguousarray(mask, dtype=np.float32))


def contact(g, pigment, amount):
    attr = g.node("Attribute", "Hair proximity", -190, -348)
    attr.attribute_name = "Astra.contact"
    strength = g.math("MULTIPLY", "Fringe shadow", 38, -306, attr.outputs["Fac"], amount)
    factor = g.mix("Warm local shadow", 252, -172, strength, (1.0, 1.0, 1.0, 1.0), (0.65, 0.44, 0.55, 1.0))
    return g.vec("MULTIPLY", "Skin and shadow", 445, 362, pigment, factor)


def show_contact(scene, amount):
    for obj in scene.objects:
        if obj.get("astra_piece") == "Face.Head":
            material = obj.data.materials[0]
            node = material.node_tree.nodes.get("Fringe shadow") if material.use_nodes else None
            if node:
                node.inputs[1].default_value = amount
            return


def gradient(g, step, light, amount, skin):
    # Interpolate the hard cel step and a broad form gradient. The artist can keep a crisp terminator.
    ramp = g.node("MapRange", "Form light", -582, 654)
    ramp.interpolation_type = "SMOOTHERSTEP"
    ramp.clamp = True
    g.feed(ramp, "Value", light)
    g.feed(ramp, "From Min", -0.22 if skin else -0.37)
    g.feed(ramp, "From Max", 0.80 if skin else 0.96)
    return g.math(
        "ADD",
        "Light blend",
        -300,
        590,
        g.math("MULTIPLY", "Hard tone", -362, 79, step, 1 - amount),
        g.math("MULTIPLY", "Soft tone", -336, 797, ramp.outputs[0], amount),
    )
