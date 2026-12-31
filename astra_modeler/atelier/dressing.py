# SPDX-License-Identifier: GPL-3.0-or-later
"""Transfer a surface offset and/or its skinning. Each row names one supporting surface."""

from fnmatch import fnmatchcase

import numpy as np
from mathutils.bvhtree import BVHTree

from ..scene import array, unit
from .geometry import ramp

CLOTH = ("Uniform.", "Shorts.", "Arm.", "Skirt.", "Boot.", "Sash.", "Costume.")
ARMS = ("UpperArm.", "Forearm.", "ElbowArc.", "Hand.", "Shoulder.", "ShoulderArc.")


def matches(name, patterns):
    return any(fnmatchcase(name, p) for p in patterns)


def influence(design, region, side):
    x, y, row = design.T
    outer = abs(x)
    if region == "shoulder":
        w = ramp(row, 167, 197) * ramp(row, 282, 240) * ramp(outer, 11, 41) * ramp(outer, 138, 101)
    elif region == "underarm":
        w = ramp(row, 202, 228) * ramp(row, 311, 269) * ramp(outer, 21, 43) * ramp(outer, 115, 76)
    elif region == "waist":
        w = ramp(row, 279, 325) * ramp(row, 411, 371) * ramp(outer, 105, 74)
    else:
        w = np.ones(len(row))
    if side != "both":
        w *= ramp(x * (1 if side == "L" else -1), 0, 14)
    return w


def triangles(mesh):
    mesh.calc_loop_triangles()
    return array(mesh.loop_triangles, "vertices", 3, np.int32)


def region_faces(source, target, tris, region):
    # Near an armpit the closest point in Euclidean space may be on the other
    # wall. Use the actual rig boundary, retaining the shared clavicle transition.
    if source.name != "Body.Skin":
        return tris
    if not target.startswith("Arm.") and region != "waist" and not target.startswith("Uniform."):
        return tris
    arm_weight = np.array([sum(v for k, v in w.items() if k.startswith(ARMS)) for w in source.weights()])
    if target.startswith("Arm."):
        mask = arm_weight[tris].mean(1) > 0.35
    else:
        mask = arm_weight[tris].mean(1) < (0.08 if region == "waist" else 0.72)
    if not mask.any():
        raise ValueError("No valid attachment surface for " + target)
    return tris[mask]


def barycentric(tri, point):
    u = tri[:, 1] - tri[:, 0]
    v = tri[:, 2] - tri[:, 0]
    delta = point - tri[:, 0]

    def dot(x, y):
        return (x * y).sum(1)

    a, b, c, d, e = dot(u, u), dot(u, v), dot(v, v), dot(u, delta), dot(v, delta)
    det = np.maximum(a * c - b * b, 1.0e-28)
    y = (d * c - b * e) / det
    z = (a * e - b * d) / det
    w = np.clip(np.stack((1 - y - z, y, z), 1), 0, 1)
    return w / np.maximum(w.sum(1)[:, None], 1.0e-16)


def sample(xyz, tris, target, reach):
    tree = BVHTree.FromPolygons(xyz, tris, all_triangles=True)
    contacts = []
    for i, p in enumerate(target):
        q, n, j, d = tree.find_nearest(p, reach)
        if j is not None and n.length_squared > 0.5:
            contacts.append((i, tuple(q), tuple(n), j, d))
    if not contacts:
        return None
    idx, point, normals, faces, dist = [np.asarray(row) for row in zip(*contacts)]
    faces = tris[faces]
    weights = barycentric(xyz[faces], point)
    gap = ((target[idx] - point) * normals).sum(1)
    return idx, faces, weights, normals, gap, dist


def mix_weights(existing, incoming, amount, keep):
    """Keep authored motion groups bit-for-bit, fit the rest in the four skin slots."""
    fixed = {k: v for k, v in existing.items() if matches(k, keep)}
    slots = 4 - len(fixed)
    free = 1 - sum(fixed.values())
    if slots <= 0 or free < 1e-7:
        return existing
    src = {k: v for k, v in incoming.items() if not matches(k, keep) and v > 0}
    total = sum(src.values())
    if not total:
        return existing
    w = {k: v * (1 - amount) for k, v in existing.items() if k not in fixed}
    for k, value in src.items():
        w[k] = w.get(k, 0) + free * value / total * amount
    ordered = sorted(((k, v) for k, v in w.items() if v > 1e-9), key=lambda p: (-p[1], p[0]))
    if not ordered:
        return existing
    # Preserve ratios even for near ties. Subtracting the fifth influence
    # can collapse a shoulder blend such as [.24,.19,.19,.19,.19] to one joint.
    values = dict(ordered[:slots])
    scale = free / sum(values.values())
    return {**fixed, **{k: v * scale for k, v in values.items()}}


def soften(mesh, delta, active):
    """Blend adjacent *displacements*, never the original silhouette or loose seams."""
    edges = array(mesh.edges, "vertices", 2, np.int32)
    if len(edges) == 0:
        return delta
    i, j = edges.T
    ok = active[i] & active[j]
    i, j = i[ok], j[ok]
    count = np.bincount(np.r_[i, j], minlength=len(delta))
    total = np.zeros_like(delta)
    np.add.at(total, i, delta[j])
    np.add.at(total, j, delta[i])
    return np.where(
        (count > 0)[:, None], 0.72 * delta + 0.28 * total / np.maximum(count, 1)[:, None], delta
    )


def facings(part):
    """Pair lining and shell at the very same pattern station on double-sided lofts.
    Confirm the row and separation against the immutable pattern before pairing.
    """
    rows = {"Uniform.Top": (44, 61), "Shorts.Belt": (5, 6), "Arm.R.Blouse": (16,), "Arm.L.Blouse": (16,)}
    if part.name not in rows or len(part.xyz) % 2:
        return None
    n = len(part.xyz) // 2
    front = np.arange(n)
    for count in rows[part.name]:
        if n % count:
            continue
        back = n + front.reshape(count, -1)[::-1].ravel()
        difference = part.design[front] - part.design[back]
        d = np.linalg.norm(difference, axis=1)
        # A gathered inner sleeve tapers to .81 design units beneath the arm.
        lower = 0.79 if part.name.startswith("Arm.") else 1.4
        if np.max(abs(difference[:, 2])) < 0.0002 and d.min() > lower and d.max() < 5.01:
            return front, back
    return None


def bind_facings(delta, pair):
    if pair is None:
        return
    a, b = pair
    amount = np.linalg.norm(delta, axis=1)
    # The larger displacement carries both sides. This keeps the original
    # thickness vector instead of crushing it against the clearance threshold.
    shared = np.where((amount[a] >= amount[b])[:, None], delta[a], delta[b])
    delta[a] = shared
    delta[b] = shared


def intersections(xyz, tris):
    tree = BVHTree.FromPolygons(xyz, tris, all_triangles=True)
    return {(a, b) for a, b in tree.overlap(tree) if a < b and set(tris[a]).isdisjoint(tris[b])}


def protect(part, delta, pair, poses):
    """Local backtracking on the edit field, including the selected arm poses."""
    from .ease import deform, deformation, matrices

    tris = triangles(part.obj.data)
    frames = [(part.xyz, None)]
    for pose in poses:
        maps = deformation(part, matrices(part.state, pose))
        frames.append((deform(part.xyz, maps), maps[:, :, :3]))
    initial = [intersections(xyz, tris) for xyz, _ in frames]

    def new_overlaps(shift):
        hits = set()
        for (xyz, matrix), existing in zip(frames, initial):
            step = shift if matrix is None else np.einsum("ijk,ik->ij", matrix, shift)
            hits.update(intersections(xyz + step, tris) - existing)
        return hits

    # Preserve the shoulder correction if a facing only folds near the elbow.
    edges = array(part.obj.data.edges, "vertices", 2, np.int32)
    i, j = edges.T
    enabled = np.linalg.norm(delta, axis=1) > 1e-10
    gain = np.ones(len(delta))
    for _ in range(8):
        shift, limited = safe_shift(part, delta * gain[:, None], pair)
        hits = new_overlaps(shift)
        if not hits:
            return shift, limited, float(np.min(gain))
        ids = np.unique(tris[np.asarray(list(hits)).ravel()])
        patch = np.zeros(len(delta))
        patch[ids] = 1.0
        for step in (0.85, 0.56, 0.32, 0.14):
            include = (patch[i] > 0) | (patch[j] > 0)
            vertices = edges[include].ravel()
            patch[vertices] = np.maximum(patch[vertices], step)
            if pair is not None:
                a, b = pair
                patch[a] = patch[b] = np.maximum(patch[a], patch[b])
        gain *= 1 - 0.34 * patch
        delta = soften(part.obj.data, delta, enabled)
        bind_facings(delta, pair)
    for scale in (0.65, 0.4, 0.2, 0.08):
        shift, limited = safe_shift(part, delta * gain[:, None] * scale, pair)
        if not new_overlaps(shift):
            return shift, limited, float(np.min(gain) * scale)
    return np.zeros_like(delta), len(delta), 0.0


def safe_shift(part, delta, pair):
    """Back off locally if a fit would fold a thin facing, pinch a trim or invert a triangle."""
    t = triangles(part.obj.data)
    t = t[np.any(np.linalg.norm(delta[t], axis=2) > 1e-9, axis=1)]
    if not len(t):
        return delta, 0

    def cross(pts):
        a, b, c = pts[t].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    base = cross(part.xyz)
    limit = 0.14 * (base * base).sum(1)
    clamped = set()
    for _ in range(10):
        bad = (base * cross(part.xyz + delta)).sum(1) < limit
        if not bad.any():
            return delta, len(clamped)
        ids = np.unique(t[bad])
        if pair is not None:
            a, b = pair
            mirror = np.empty(len(delta), int)
            mirror[a], mirror[b] = b, a
            ids = np.unique(np.r_[ids, mirror[ids]])
        delta[ids] *= 0.48
        clamped.update(ids.tolist())
    if np.any((base * cross(part.xyz + delta)).sum(1) < limit):
        raise ValueError(f"{part.name}: smaller max_step_mm needed near a fold")
    return delta, len(clamped)


def fit(state, rule):
    support = rule["source"]
    if support != "Body.Skin" and not support.startswith(CLOTH):
        raise ValueError("Choose Body.Skin or an underlying garment as source")
    source = state.get(support)
    targets = set()
    for pattern in rule["pieces"]:
        names = [
            name
            for name in state.parts
            if name.startswith(CLOTH) and name != support and fnmatchcase(name, pattern)
        ]
        if not names:
            raise ValueError("No target garments match " + pattern)
        targets.update(names)
    targets = {k for k in targets if not matches(k, rule["exclude"])}
    if not targets:
        raise ValueError("All matching pieces are excluded")
    all_tris = triangles(source.obj.data)
    reach = rule["reach_mm"] * 0.001
    report = dict(region=rule["region"], source=support, pieces={})
    for name in sorted(targets):
        part = state.get(name)
        scale = influence(part.design, rule["region"], rule["side"])
        active = np.flatnonzero(scale > 1.0e-6)
        item = report["pieces"][name] = dict(selected=len(active), sampled=0)
        if not len(active):
            continue
        tris = region_faces(source, name, all_tris, rule["region"])
        # A second row can transfer an earlier jacket displacement to its
        # piping without forcing coincident or sewn surfaces apart.
        pair = support, name
        previous = state.carriers.get(pair, state.bases.get(support, source.original))
        hit = sample(previous, tris, part.xyz[active], reach)
        if hit is None:
            continue
        idx, faces, bary, normal, old_gap, distance = hit
        ids = active[idx]
        item["sampled"] = len(ids)
        w = scale[ids] * ramp(distance, reach, 0.7 * reach)
        carried = ((source.xyz - previous)[faces] * bary[:, :, None]).sum(1)
        state.carriers[pair] = source.xyz.copy()
        if np.any(carried):
            a, b, c = source.xyz[faces].transpose(1, 0, 2)
            normal = unit(np.cross(b - a, c - a))
        shift = carried.copy()
        if "gap_mm" in rule:
            need = rule["gap_mm"] * 0.001 - old_gap
            if rule["gap_mode"] == "minimum":
                need = np.maximum(need, 0)
            shift += normal * need[:, None]
        amount = rule["strength"]
        delta = np.zeros_like(part.xyz)
        step = rule["max_step_mm"] * 0.001
        size = np.linalg.norm(shift, axis=1)
        delta[ids] = shift * (np.minimum(1, step / np.maximum(size, 1e-12)) * w * amount)[:, None]
        if rule["weights"] > 0:
            old = part.weights()
            donors = source.weights()
            locked = [g.name for g in part.obj.vertex_groups if g.lock_weight]
            keep = rule["keep"] + locked
            for i, face, blend, gain in zip(ids, faces, bary, w):
                if gain <= 1e-7:
                    continue
                sample_weights = {}
                for j, portion in zip(face, blend):
                    for key, value in donors[j].items():
                        sample_weights[key] = sample_weights.get(key, 0) + value * portion
                if name == "Uniform.Top" and (abs(part.design[i, 0]) <= 26 or part.design[i, 2] >= 289):
                    sample_weights = {k: v for k, v in sample_weights.items() if not k.startswith(ARMS)}
                old[i] = mix_weights(old[i], sample_weights, rule["weights"] * gain, keep)
        if rule["poses"] and rule["strength"]:
            from .ease import relieve

            delta, item["pose_fit"] = relieve(state, source, part, rule, delta, scale)
        if np.max(abs(delta)) > 1e-10:
            delta = soften(part.obj.data, delta, np.linalg.norm(delta, axis=1) > 1.0e-10)
            pair = facings(part)
            bind_facings(delta, pair)
            if pair is not None:
                delta = soften(part.obj.data, delta, np.linalg.norm(delta, axis=1) > 1.0e-10)
                bind_facings(delta, pair)
                item["matched_facings"] = len(pair[0])
            delta, limited, gain = protect(part, delta, pair, rule["poses"])
            item["minimum_fold_scale"] = gain
            part.xyz += delta
            item["fold_limited"] = limited
        after = old_gap + ((delta[ids] - carried) * normal).sum(1)
        item["normal_gap_mm"] = {
            k: np.round(np.percentile(v * 1000, [5, 50, 95]), 4).tolist()
            for k, v in (("p05_p50_p95_before", old_gap), ("p05_p50_p95_after", after))
        }
    return report
