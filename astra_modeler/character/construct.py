# SPDX-License-Identifier: GPL-3.0-or-later


import re

import bpy
import numpy as np

from ..scene import array


def collection_name(name):
    if not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,22}", name) or len(name.encode()) > 25:
        raise ValueError("Use 1 to 22 letters, digits, _ or - (up to 25 UTF-8 bytes) for a character name")
    return "Astra." + name


def _new_mesh(name, piece, origin, txn, frame):
    m = bpy.data.meshes.new(name)
    txn.meshes.append(m)
    local = piece.points - origin
    if not np.isfinite(local).all() or abs(local).max() > 1e6:
        raise ValueError(name + ": invalid geometry")
    m.from_pydata(local.tolist(), [], piece.faces)
    m.update(calc_edges=True)
    if m.validate(clean_customdata=False):
        raise ValueError(name + ": invalid topology")
    if piece.smooth:
        m.polygons.foreach_set("use_smooth", np.fromiter((len(f) <= 4 for f in piece.faces), np.bool_))
    # A complete color layer also covers parts that use plain Principled base colors.
    # This lets the fast Solid / Attribute viewport show the irises and their surroundings.
    tint = m.color_attributes.new(name="Astra.tint", type="FLOAT_COLOR", domain="POINT")
    colors = piece.colors if piece.colors is not None else frame.color(piece.role)
    if not np.isfinite(colors).all():
        raise ValueError("Invalid vertex colors")
    rgba = np.ones((len(local), 4), np.float32)
    rgba[:, :3] = np.clip(colors, 0, 1)
    tint.data.foreach_set("color", rgba.ravel())
    m.color_attributes.active_color = tint
    m.update()
    m.calc_loop_triangles()
    areas = array(m.loop_triangles, "area")
    if not len(areas) or not np.isfinite(areas).all() or areas.min() <= 1.0e-16:
        raise ValueError(name + ": collapsed faces. Check parameters or scale.")
    return m
