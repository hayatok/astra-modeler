# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical checks for hair on evaluated (posed) meshes, independent of guide intent."""

import numpy as np
from mathutils.bvhtree import BVHTree


def connected(surfaces, locks):
    """A path of overlapping volumes to the hair cap or skull, via other locks."""
    candidates = {"Hair." + k for k in locks if "Hair." + k in surfaces}
    bounds = {
        k: (s.xyz.min(axis=0), s.xyz.max(axis=0))
        for k, s in surfaces.items()
        if k in candidates or k in ("Hair.Cap", "Face.Head")
    }
    queue = sorted(bounds.keys() - candidates)
    while queue and candidates:
        k = queue.pop()
        item = surfaces[k]
        lo, hi = bounds[k]
        for name in sorted(candidates):
            start, end = bounds[name]
            if np.any(start > hi) or np.any(lo > end):
                continue
            piece = surfaces[name]
            # A finely layered tuft can be fully inside a mass. Test
            # containment only when bounds overlap and no triangles cross.
            if not item.tree.overlap(piece.tree):
                near, normal, index, _ = item.tree.find_nearest(piece.xyz[0])
                if index is None or np.dot(piece.xyz[0] - near, normal) > 1.0e-6:
                    continue
            queue.append(name)
            candidates.remove(name)
    return sorted(candidates)


def aggregate(surfaces):
    points = []
    triangles = []
    names = []
    for k, s in surfaces.items():
        if not k.startswith("Hair.") or ".Lite" in k or ".Thread" in k:
            continue
        triangles.extend((len(points) + np.asarray(s.tris)).tolist())
        points.extend(s.xyz.tolist())
        names.extend([k] * len(s.tris))
    return BVHTree.FromPolygons(points, triangles, all_triangles=True), names


def irises(surfaces):
    """Measure coverage over projected iris area, ignoring skin and lashes.

    Use the silhouette of the current iris at each yaw. This reports occlusion
    by all the hair masses including hairpins, not gaze or facial appeal.
    """
    mass, names = aggregate(surfaces)
    result = {}
    for yaw in (-35, 0, 35):
        angle = np.radians(yaw)
        front = np.array([np.sin(angle), -np.cos(angle), 0.0])
        right = np.array([np.cos(angle), np.sin(angle), 0.0])
        row = {}
        for side in ("L", "R"):
            eye = surfaces.get("Face." + side + ".Eye.Iris")
            if not eye:
                continue
            pts = eye.xyz
            u = pts @ right
            x = np.linspace(u.min(), u.max(), 18)[1:-1]
            z = np.linspace(pts[:, 2].min(), pts[:, 2].max(), 18)[1:-1]
            total = 0
            blocked = {}
            for xx in x:
                start = xx * right + front * ((pts @ front).max() + 0.018)
                for zz in z:
                    start[2] = zz
                    hit, *_ = eye.tree.ray_cast(start, -front)
                    if hit is None:
                        continue
                    total += 1
                    _, _, tri, _ = mass.ray_cast(hit, front)
                    if tri is not None:
                        name = names[tri]
                        blocked[name] = blocked.get(name, 0) + 1
            if total:
                row[side] = dict(
                    fraction=round(sum(blocked.values()) / total, 4), samples=total, by_piece=blocked
                )
        result[str(yaw)] = row
    return result


def exposed(surfaces, locks):
    """Look for the sawn end of a clump rather than its intended outside wall.

    Sample the interior of each original root polygon, including the centre.
    A ray must first hit that same root at the target. Occluders include the
    cap, head and accessories. Union/contact elsewhere on the strand cannot
    conceal a floating root in this check.
    """
    directions = {
        "front": (0, -1, 0),
        "back": (0, 1, 0),
        "profile": (1, 0, 0),
        "opposite": (-1, 0, 0),
        "top": (0, 0, 1),
        "nape_high": (0, 1, 1),
        "left_front": (1, -1, 0),
        "right_front": (-1, -1, 0),
        "left_back": (1, 1, 0),
        "right_back": (-1, 1, 0),
        "left_high": (1, -1, 1),
        "right_high": (-1, -1, 1),
    }
    pts, triangles, faces = [], [], []
    for k, s in surfaces.items():
        if not k.startswith(("Face.", "Hair.")) or ".Lite" in k or ".Thread" in k:
            continue
        part = np.asarray(s.tris)
        cap = getattr(s, "root", None)
        if cap is not None:
            faces.extend([k if b else None for b in (part.max(axis=1) < len(cap))])
        else:
            faces.extend([None] * len(part))
        triangles.extend((part + len(pts)).tolist())
        pts.extend(s.xyz.tolist())
    volume = BVHTree.FromPolygons(pts, triangles, all_triangles=True)
    reach = float(np.linalg.norm(np.ptp(pts, axis=0))) + 0.01
    out = {}
    for name in locks:
        k = "Hair." + name
        cap = getattr(surfaces.get(k), "root", None)
        if cap is None:
            continue
        center = cap.mean(axis=0)
        targets = np.vstack([center, center + (cap - center) * 0.73])
        votes = {}
        for view, entry in directions.items():
            d = entry / np.linalg.norm(entry)
            hits = 0
            for point in targets:
                _, _, j, dist = volume.ray_cast(point + d * reach, -d)
                if j is not None and faces[j] == k and abs(dist - reach) < 0.0001 * reach:
                    hits += 1
            if hits >= 2:
                votes[view] = hits
        if votes:
            out[k] = dict(views=votes, samples_per_view=len(targets), center_m=center.tolist())
    return out


def check(surfaces, locks):
    locks = list(locks) + [
        k[5:] for k in surfaces if k.startswith("Hair.") and k.endswith((".Plait1", ".Plait2"))
    ]
    return dict(
        detached=connected(surfaces, locks),
        exposed_roots=exposed(surfaces, locks),
        iris_covered=irises(surfaces),
        scope="Current pose only. Lock contact graph to cap or skull; samples on original root faces visible from 12 directions before other head or hair surfaces; projected iris area behind hair or ornaments at yaw -35, 0, 35 degrees. Intentional occlusion is possible.",
    )
