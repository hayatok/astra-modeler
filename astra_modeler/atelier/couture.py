# SPDX-License-Identifier: GPL-3.0-or-later
"""Realize registered clothing against the same rest geometry as standard pieces."""

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

from .geometry import stroke, unit


def trim(frame, cloth, key, item):
    # The sleeve maker exposes the outside panel, independent of its row count.
    panel = cloth.get(item["anchor"])
    if panel is None:
        raise ValueError(key + ": missing outer cuff surface " + item["anchor"])
    level = float(item.get("position", 0.5)) * (len(panel) - 1)
    row = int(level)
    ring = panel[row] + (level - row) * (panel[row + 1] - panel[row])
    radius = float(item.get("radius", 0.78))
    axis = unit((ring - ring.mean(0)) * [1, 1, 0])
    # Partly inset the piping to keep contact as the sleeve rotates.
    stroke(frame, key, item["role"], ring + axis * (0.38 * radius), radius, closed=True, n=8, steps=2)


def dress(frame, cloth, chosen):
    attachments = {}
    channels = {}
    standard = set(frame.pieces)
    for ref, pack in chosen:
        for label, controls in pack.get("expressions", {}).items():
            channels[label] = dict(extension=ref["id"], controls=controls)
        for label, item in pack.get("garments", {}).items():
            key = "Costume." + label
            checks = item.get("check_against", [])
            for target in (item["anchor"], *checks):
                if target not in standard:
                    raise ValueError(f"{ref['id']}.{label}: missing anchor or audit target {target}")
            if item["kind"] == "cuff_trim":
                trim(frame, cloth, key, item)
                space = "arm"
            else:
                space = item.get("space", "torso")
                frame.mesh(key, item["role"], np.asarray(item["vertices"], dtype=float), item["faces"])
            weights = item.get("weights", "surface")
            attachments[key] = dict(
                extension=ref["id"],
                kind=item["kind"],
                anchor=item["anchor"],
                space=space,
                weights=weights if isinstance(weights, str) else "per_vertex",
                role=item["role"],
                check_against=checks,
                max_gap_mm=item.get("max_gap_mm", 2.0),
            )
    return dict(requires=[ref for ref, _ in chosen], garments=attachments, expressions=channels)


def _transfer(plan, key, anchor, cache):
    """Interpolate donor skin weights on the closest triangle of this named support only."""
    from .rig import compact

    bones, source = plan.assigned[anchor]
    if source is None:
        plan.bind(key, bones)
        return
    if anchor not in cache:
        mesh = plan.frame.pieces[anchor]
        triangles = [
            (face[0], face[j], face[j + 1]) for face in mesh.faces for j in range(1, len(face) - 1)
        ]
        cache[anchor] = BVHTree.FromPolygons(mesh.points.tolist(), triangles, all_triangles=True), triangles
    tree, triangles = cache[anchor]
    points = plan.frame.pieces[anchor].points
    basis = tuple(map(Vector, np.eye(3)))
    donor = []
    blending = []
    for p in plan.frame.pieces[key].points:
        q, _, index, _ = tree.find_nearest(p)
        if index is None:
            raise ValueError(key + ": attachment has no surface")
        face = triangles[index]
        coords = barycentric_transform(q, *(Vector(points[k]) for k in face), *basis)
        donor.append(face)
        blending.append(coords[:])
    weights = np.einsum("ij,ijk->ik", np.clip(blending, 0, 1), np.asarray(source)[donor])
    plan.bind(key, bones, compact(weights))


def bind(plan):
    cache = {}
    for _, pack in plan.figure.selected:
        for label, item in pack.get("garments", {}).items():
            key = "Costume." + label
            spec = item.get("weights", "surface")
            if spec == "surface":
                _transfer(plan, key, item["anchor"], cache)
            elif isinstance(spec, str):
                if spec not in plan.bones:
                    raise ValueError(f"{key}: missing bone {spec}")
                plan.bind(key, spec)
            else:
                names = sorted({b for row in spec for b in row})
                if missing := set(names) - plan.bones.keys():
                    raise ValueError(f"{key}: missing bones {sorted(missing)}")
                weights = np.array([[row.get(k, 0.0) for k in names] for row in spec])
                plan.bind(key, names, weights)
            names, weights = plan.assigned[key]
            if weights is not None:
                names = [b for b, used in zip(names, (weights > 0).any(axis=0)) if used]
            plan.figure.extensions["garments"][key]["bones"] = list(names)
