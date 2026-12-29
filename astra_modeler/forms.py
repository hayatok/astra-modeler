# SPDX-License-Identifier: GPL-3.0-or-later


import numpy as np
from mathutils import Vector

from .scene import unit
from .spec import integer, vector

EPS = 1e-10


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
