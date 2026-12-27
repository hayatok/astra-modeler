# SPDX-License-Identifier: GPL-3.0-or-later
"""Rasterize a hand-traced, simple polygon through pixel centers, independent of the backend."""

import numpy as np


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])


def validate(points):
    if len(set(map(tuple, points))) != len(points) or len(points) < 3:
        raise ValueError("Trace a contour with at least three distinct vertices. Closure is automatic.")
    edges = list(zip(points, points[1:] + points[:1]))
    for i, (a, b) in enumerate(edges):
        prev = points[i - 1]
        if not cross(prev, a, b) and sum((u - v) * (w - v) for u, v, w in zip(prev, a, b)) > 0:
            raise ValueError("Do not retrace an edge")
        for c, d in edges[i + 2 :]:
            if d == a:
                continue
            if any(max(u, v) < min(w, z) or min(u, v) > max(w, z) for u, v, w, z in zip(a, b, c, d)):
                continue
            if cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0:
                raise ValueError("Use a simple contour without crossing edges")
    return edges


def trace(points, shape):
    """Input is already checked against ROI bounds. Include pixels lying exactly on each edge."""
    on_edge = np.zeros(shape, bool)
    starts = np.zeros(shape, bool)
    for a, b in validate(points):
        (x, y), (u, v) = (a, b) if a[1] < b[1] else (b, a)
        if y == v:
            on_edge[y, min(x, u) : max(x, u) + 1] = True
            continue
        rows = np.arange(y, v)
        # Half-open edge intervals count a vertex once on a monotone section.
        numerator = (u - x) * (rows - y)
        columns = x - (-numerator // (v - y))
        starts[rows, columns] ^= True
        exact = numerator % (v - y) == 0
        on_edge[rows[exact], columns[exact]] = True
        on_edge[v, u] = True
    return on_edge | (np.cumsum(starts, axis=1, dtype=np.uint8) % 2 != 0)
