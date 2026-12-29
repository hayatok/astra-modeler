# SPDX-License-Identifier: GPL-3.0-or-later
"""Predict fringe overlap on a head drawing and offer a reversible variation.

This module samples the planned cross-sections. No Blender geometry, image
segmentation or destructive recipe edit is needed. A real scan of the built
hair remains separate because pose, clips, cutouts and lashes can differ.
"""

import numpy as np

from .locks import sections
from .plait import bundle
from .sketch import targets


def hits(screen, points):
    # Each strip between sampled rings can cast a shadow onto the eye.
    # Drop the strips that are entirely below, above or behind it first.
    x, y, d = points.T
    z = screen[..., 1]
    depth = screen[..., 2]

    def overlaps(condition):
        return condition[1:] | condition[:-1]

    left = overlaps(screen[..., 0].min(axis=1) <= x.max())
    right = overlaps(screen[..., 0].max(axis=1) >= x.min())
    rows = (
        left
        & right
        & overlaps(z.min(axis=1) <= y.max())
        & overlaps(z.max(axis=1) >= y.min())
        & overlaps(depth.max(axis=1) >= d.min())
    )
    if not np.any(rows):
        return None
    v0 = screen[:-1][rows]
    v1 = screen[1:][rows]
    v2 = np.roll(v0, -1, axis=1)
    v3 = np.roll(v1, -1, axis=1)
    a, b, c = [np.concatenate(p).reshape(-1, 3) for p in ((v0, v3), (v1, v2), (v2, v1))]
    u = b - a
    v = c - a
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    valid = np.abs(det) > 1e-7
    if not np.any(valid):
        return None
    a, u, v, det = [q[valid] for q in (a, u, v, det)]
    dx, dy = x[:, None] - a[:, 0], y[:, None] - a[:, 1]
    f = (dx * v[:, 1] - dy * v[:, 0]) / det
    g = (dy * u[:, 0] - dx * u[:, 1]) / det
    h = a[:, 2] + u[:, 2] * f + v[:, 2] * g - d[:, None]
    take = (f >= 0) & (g >= 0) & (f + g <= 1) & (h >= 0)
    return np.where(take, h, np.inf).min(axis=1)


def rings(layout, key, rec):
    if rec["weave"]:
        _, tracks = bundle(rec, layout.cfg["volume"])
        a = np.linspace(0, 2 * np.pi, 20 if layout.studio else 14, endpoint=False)[:, None]
        for center, u, v, _ in tracks:
            yield center[:, None, :] + u[:, None, :] * np.sin(a) + v[:, None, :] * np.cos(a)
    else:
        woven = bool(layout.braids and key.startswith("Weave") and len(key) == 7)
        if layout.studio:
            quality = (6, 18) if rec["detail"] else (5, 12)
        else:
            quality = (4, 12) if rec["detail"] else (3, 8)
        yield sections(layout.cfg, np.asarray(rec["path"]), rec["facing"], rec["turn"], woven, *quality)[0]


def cameras(layout):
    points = targets(layout.face, layout.studio)
    exposures = {}
    for yaw in (-35, 0, 35):
        radians = np.radians(yaw)
        c, s = np.cos(radians), np.sin(radians)
        camera = np.array([[c, 0, s], [s, 0, -c], [0, 1, 0.0]])
        for side, samples in points.items():
            # Sample uniformly in the projected view. At oblique angles,
            # the side wall of the coloured iris adds area near the fringe.
            screen = samples @ camera
            r = screen.reshape(-1, 3)
            low, high = r.min(0), r.max(0)
            axis = np.linspace(low, high, 18)[1:-1]
            right, down = np.meshgrid(axis[:, 0], axis[:, 1])
            pixels = np.column_stack([right.ravel(), down.ravel(), np.full(right.size, -high[2] - 1)])
            screen[..., 2] *= -1
            depth = hits(screen, pixels)
            if depth is None or not np.isfinite(depth).any():
                raise ValueError("Iris has no visible area in this view")
            pixels[:, 2] = high[2] + 1 - depth
            exposures[yaw, side] = (camera, pixels[np.isfinite(depth)])
    return exposures


def cast(layout, key, rec, eyes):
    path = np.asarray(rec["path"])
    extra = 1.5 * path[:, 3:].max() + 5.0
    if path[:, 2].max() + extra < 102 or path[:, 2].min() - extra > 134 or path[:, 1].min() - extra > 2:
        return {}
    result = {}
    for pts in rings(layout, key, rec):
        if pts[:, :, 2].max() < 102 or pts[:, :, 2].min() > 134:
            continue
        for view, (cam, target) in eyes.items():
            screen = pts @ cam
            if screen[..., 2].max() < target[:, 2].min():
                continue
            dist = hits(screen, target)
            if dist is not None and np.isfinite(dist).any():
                result[view] = np.minimum(dist, result.get(view, np.inf))
    return result


def report(eyes, casts):
    ready = {}
    for view, (_, samples) in eyes.items():
        yaw, side = view
        blockers = [k for k, row in casts.items() if view in row]
        by = {}
        if blockers:
            all_hits = np.array([casts[k][view] for k in blockers])
            blocked = np.isfinite(all_hits.min(axis=0))
            ids, counts = np.unique(all_hits[:, blocked].argmin(axis=0), return_counts=True)
            by = {blockers[i]: int(count) for i, count in zip(ids, counts)}
        ready.setdefault(str(yaw), {})[side] = dict(
            fraction=round(sum(by.values()) / len(samples), 4), by_piece=by, samples=len(samples)
        )
    return ready


def estimate(layout):
    eyes = cameras(layout)
    casts = {name: cast(layout, name, record, eyes) for name, record in layout.records.items()}
    return report(eyes, casts)


def cost(state):
    return sum(
        (2.0 if yaw == "0" else 1.0) * v["fraction"] for yaw, cell in state.items() for v in cell.values()
    )


def alternative(cfg, layout, eyes, casts, base):
    """Only consider the most obstructive fringe group, keeping the root fixed."""
    from .geometry import ramp
    from .hair import Layout
    from .settings import resolve

    ranking = {}
    for view, cell in base.items():
        for eye in cell.values():
            if eye["fraction"] < (0.10 if view == "0" else 0.18):
                continue
            for k, n in eye["by_piece"].items():
                row = layout.records[k]
                if row["zone"] not in ("fringe", "temple") or row["weave"]:
                    continue
                key = row["parent"] if row["parent"] and not row["edited"] else k
                ranking[key] = ranking.get(key, 0.0) + n * (2 if view == "0" else 1)
    if not ranking:
        return None, None
    key = max(ranking, key=ranking.get)
    path = np.array(layout.paths[key])
    # Only lift the hanging part near an eye, protecting roots and long tails.
    arc = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path[:, :3], axis=0), axis=1))]
    falloff = ramp(arc / arc[-1], 0.08, 0.5) * ramp(path[:, 2], 60, 110) * ramp(path[:, 2], 172, 123)
    if falloff.max() < 0.1:
        return None, None
    best = cost(base)
    selection = None
    output = None
    for lift in (2.5, 5.0, 7.5, 10.0):
        candidate = path.copy()
        candidate[:, 2] -= lift * falloff
        try:
            new = resolve({**cfg, "locks": {**cfg["locks"], key: candidate.round(5).tolist()}})
            plan = Layout(new)
            if set(plan.paths) != set(layout.paths):
                continue
            moves = {k: pts for k, pts in plan.paths.items() if pts != layout.paths[k]}
            groups = {**casts, **{k: cast(plan, k, plan.records[k], eyes) for k in moves}}
        except ValueError:
            continue
        change = report(eyes, groups)
        score = cost(change) + 0.009 * lift
        if score > best - 0.022 or any(
            eye["fraction"] > base[yaw][side]["fraction"] + 0.01
            for yaw, cell in change.items()
            for side, eye in cell.items()
        ):
            continue
        best = score
        selection = dict(
            leader=key,
            updated=moves,
            after=change,
            maximum_lift=round(float(lift * falloff.max()), 4),
            file="fringe-option.json",
            plan_id=plan.description()["plan_id"],
        )
        output = new
    return selection, output


def design(cfg, layout):
    """Inspect a drawing before building it. A bad guide can still be edited."""
    eyes = cameras(layout)
    casts = {}
    unresolved = []
    for name, row in layout.records.items():
        try:
            casts[name] = cast(layout, name, row, eyes)
        except ValueError:
            unresolved.append(name)
    base = report(eyes, casts)
    option, output = (None, None) if unresolved else alternative(cfg, layout, eyes, casts, base)
    return dict(
        predicted=base,
        excluded=unresolved,
        option=option,
        scope="Estimated obstruction of iris samples in head space at three angles. Includes the planned clumps, excludes scalp, pins, lash occlusion, expressions and pose. Validate on rendered geometry.",
    ), output
