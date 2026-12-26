# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit hair around the finished clothing. This is a static shape operation, not simulation."""

import numpy as np
from mathutils.bvhtree import BVHTree

from .geometry import param

SURFACES = ("Jacket.", "Shirt.", "Ribbon.", "Sleeve.", "Boot.", "Belt.", "Bag.", "Skirt.")


def selectors(row):
    pieces = ["Jacket.*", "Shirt.Blouse", "Shirt.Placket.*", "Shirt.Collar.*", "Shirt.Pearl*"]
    if row.get("outfit", {}).get("bow", True):
        pieces.append("Ribbon.*")
    if row["part"] == "figure":
        pieces.extend(("Sleeve.*", "Boot.*", "Belt.*", "Skirt.*"))
        if row.get("outfit", {}).get("bag", True):
            pieces.append("Bag.*")
    return [row["name"] + "." + key for key in pieces]


def _envelope(z, push, bounds):
    """One displacement per height. Smooth maxima spread a collision over a bend in the lock."""
    lo, hi = bounds
    grid = np.linspace(lo, hi, min(801, max(15, int((hi - lo) / 0.009) + 1)))
    bins = np.clip(np.searchsorted(grid, z), 1, len(grid) - 1)
    need = np.zeros(len(grid))
    np.maximum.at(need, bins, push)
    np.maximum.at(need, bins - 1, push)
    mask = need > 0
    # Intersecting sections get at least the measured displacement. Smooth the transition
    # to untouched sections over a scale proportional to the square root of the depth error.
    values = need[mask][None, :] - 3.8 * (grid[:, None] - grid[mask][None, :]) ** 2
    best = np.maximum(0, values.max(1))
    t = np.arange(-9, 10)
    kernel = np.exp(-0.5 * (t / 4.3) ** 2)
    kernel /= kernel.sum()
    soft = np.convolve(np.pad(best, 9, mode="edge"), kernel, mode="valid")
    return lambda heights: np.interp(heights, grid, soft)


def clear(g, rule):
    gap = param(rule, "hair_gap", 0.026, 0.005, 0.15)
    if not rule.get("drape", True):
        return {}
    inverse = np.linalg.inv(g.basis)

    def local(pts):
        return (np.asarray(pts) - g.offset) @ inverse.T

    points, faces = [], []
    for key, mesh in g.pieces.items():
        if not key.startswith(SURFACES) or key == "Shirt.Neck":
            continue
        start = len(points)
        points.extend(local(mesh.points).tolist())
        faces.extend(tuple(i + start for i in face) for face in mesh.faces)
    tree = BVHTree.FromPolygons(points, faces)
    lo, hi = np.min(points, axis=0), np.max(points, axis=0)
    shifts = {}
    for key, mesh in g.pieces.items():
        if not key.startswith("Hair."):
            continue
        strand = key.split(".")[-1]
        if not strand.startswith(("Tendril", "Curl", "Loop", "Flyaway")):
            continue
        direction = -1 if strand == "Tendril" else 1
        axis = (0, -direction, 0)
        depth = hi[1] + 1 if direction > 0 else lo[1] - 1
        xyz = local(mesh.points)
        active = (xyz[:, 2] >= lo[2]) & (xyz[:, 2] <= hi[2]) & (xyz[:, 0] >= lo[0]) & (xyz[:, 0] <= hi[0])
        if not active.any():
            continue
        hits = []
        for x, y, z in xyz[active]:
            hit = tree.ray_cast((x, depth, z), axis)[0]
            if hit is not None:
                correction = (hit[1] - y) * direction + gap
                if correction > 0:
                    hits.append((z, correction))
        if not hits:
            continue
        z, need = np.array(hits).T
        field = _envelope(z, need, (xyz[:, 2].min(), xyz[:, 2].max()))
        shift = field(xyz[:, 2])
        if shift.max() > 1.5:
            raise ValueError(f"{key}: excessive hair displacement. Check the silhouette profiles.")
        xyz[:, 1] += direction * shift
        mesh.points = g.world(xyz)
        shifts[key] = float(shift.max())

        def move(point):
            p = local(point)
            p[1] += direction * field(p[2])
            return g.world(p)

        mesh.pivot = move(mesh.pivot)
        for pin in (key + ".Root", key + ".Tip"):
            g.pins[pin] = move(g.pins[pin]).tolist()
    return shifts
