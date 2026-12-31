# SPDX-License-Identifier: GPL-3.0-or-later
"""Give adjacent contour locks a common colour mass without merging meshes or IDs."""

import numpy as np

from ..scene import array
from .geometry import ramp
from .style import Look


def support(points):
    x, y, row = points.T
    # Keep the exposed fringe, cut ends and open space beyond the head distinct.
    return ramp(y, -42, -14) * ramp(row, 156, 121) * ramp(row, 39, 55)


def local_tint(points, values, weight):
    # Trilinear splat / tent filter / trilinear read. The grid has no wrap-around.
    stride = np.array([5.4, 5.4, 7.0])
    cells = points / stride
    indices = np.floor(cells).astype(int)
    fraction = cells - indices
    indices -= indices.min(axis=0)
    shape = indices.max(axis=0) + 2
    if np.prod(shape) > 2_000_000:
        return values
    grid = np.zeros((*shape, 4))
    maps = []
    signal = np.column_stack((values * weight[:, None], weight))
    for code in range(8):
        corner = np.array([(code >> i) & 1 for i in range(3)])
        gain = np.prod(np.where(corner, fraction, 1 - fraction), axis=1)[:, None]
        pos = tuple((indices + corner).T)
        np.add.at(grid, pos, signal * gain)
        maps.append((pos, gain))
    for i in range(3):
        tmp = grid.swapaxes(0, i)
        nxt = tmp * 0.5
        nxt[1:] += tmp[:-1] * 0.25
        nxt[:-1] += tmp[1:] * 0.25
        grid = nxt.swapaxes(0, i)
    total = sum(grid[pos] * gain for pos, gain in maps)
    return total[:, :3] / np.maximum(total[:, 3, None], 1e-12)


def blend(records, design, objects, cfg):
    look = Look(cfg.get("style"))
    region = []
    for name, rec in records.items():
        if (
            rec.get("zone") not in ("crown", "back", "temple")
            or rec.get("rank") == "accent"
            or rec.get("weave")
        ):
            continue
        key = "Hair." + name
        mesh = objects[key].data
        attr = mesh.color_attributes.get("Astra.tint")
        if attr is None:
            continue
        pts = design[key]
        select = np.flatnonzero(support(pts) > 0)
        if not len(select):
            continue
        rgba = array(attr.data, "color", 4)
        # Small tapered rings must not outvote a much wider adjoining surface.
        ids = array(mesh.loop_triangles, "vertices", 3, np.int32)
        a, b, c = pts[ids].transpose(1, 0, 2)
        areas = np.linalg.norm(np.cross(a - b, c - b), axis=1)
        influence = np.bincount(ids.ravel(), weights=np.repeat(areas, 3), minlength=len(pts))
        region.append((attr, pts[select], select, rgba, np.sqrt(np.maximum(influence[select], 0.01))))
    if not region:
        return
    color = np.vstack([rgba[i, :3] for _, _, i, rgba, _ in region])
    points = np.vstack([p for _, p, _, _, _ in region])
    shared = local_tint(points, color, np.concatenate([area for *_, area in region]))
    cursor = 0
    for attr, pts, idx, rgba, _ in region:
        mask = support(pts) * look.blend(start=0.61, cel=0.56, ink=0.48, wash=0.62, jewel=0.78)
        rgba[idx, :3] += mask[:, None] * (shared[cursor : cursor + len(idx)] - rgba[idx, :3])
        attr.data.foreach_set("color", np.ascontiguousarray(rgba, dtype=np.float32).ravel())
        cursor += len(idx)
