# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit measured responses of projected geometry, inside the isolated OpenCV worker."""

from collections import Counter

import numpy as np

if __package__:
    from .vision import precise_l2
else:
    from vision import precise_l2


def distance(cv, mask, solid):
    """Signed distance to the half-pixel boundary. Ignore glint holes in the proposal only."""
    a = mask.astype(np.uint8)
    if solid:
        outlines, _ = cv.findContours(a, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        cv.drawContours(a, outlines, -1, 1, cv.FILLED)
    if not a.any() or a.all():
        return None
    f = precise_l2(cv, 1 - a) - precise_l2(cv, a)
    f += a.astype(np.float32) - 0.5
    return cv.GaussianBlur(f, (5, 5), 0.82)


def system(cv, sample, valid, bounds, solid, scale):
    """Symmetric narrow band on both contours. Never continue a contour across unknown pixels."""

    def field(m):
        return distance(cv, m & valid, solid)

    goal, start = field(sample[0]), field(sample[1])
    if goal is None or start is None:
        return None
    # Unknown pixels, including ROI edges, must not become shape constraints.
    support = precise_l2(cv, np.pad(valid.astype(np.uint8), 1))[1:-1, 1:-1]
    b = np.minimum(np.abs(start), np.abs(goal)) <= 1.25
    b &= support > np.maximum(np.abs(goal), np.abs(start)) + 1.25
    b &= np.abs(start - goal) < max(5, 0.12 * scale)
    y, x = np.nonzero(b)
    if len(y) < 12:
        return None
    if len(y) > 3072:
        i = np.linspace(0, len(y) - 1, 3072, dtype=int)
        y, x = y[i], x[i]
    base = start[y, x]
    rows = []
    for i, (lo, hi) in enumerate(bounds):
        low = field(sample[2 + 2 * i]) if lo else start
        high = field(sample[3 + 2 * i]) if hi else start
        if low is None or high is None:
            rows.append(np.zeros(len(base)))
            continue
        # Drop a spurious correspondence when the two probes cross different occluders.
        d = (high[y, x] - low[y, x]) / (hi - lo)
        if lo < 0 < hi:
            a = (base - low[y, x]) / (-lo)
            c = (high[y, x] - base) / hi
            d = np.where(np.abs(a - c) > np.abs(d) * 2 + 4, 0, d)
        rows.append(np.where(np.abs(d) < max(8, 0.16 * scale), d, 0))
    J = np.stack(rows, axis=1).astype(float)
    active = np.linalg.norm(J, axis=1) > 0.24
    if np.count_nonzero(active) < 10:
        return None
    return J[active], (goal[y, x] - base)[active].astype(float)


def bounded(J, target, low, high, weights_per_row):
    """Bounded robust least squares in units of one admissible step per control."""
    x = np.zeros(J.shape[1])
    for _ in range(5):
        error = np.abs(J @ x - target)
        weights = weights_per_row * np.minimum(1, 0.011 / np.maximum(error, 1e-9))
        A = J.T @ (J * weights[:, None]) + np.eye(len(x)) * 0.0018**2
        b = J.T @ (target * weights)
        for _ in range(32):
            previous = x.copy()
            for k in range(len(x)):
                x[k] = np.clip(x[k] + (b[k] - A[k] @ x) / A[k, k], low[k], high[k])
            if np.max(np.abs(previous - x)) < 1e-6:
                break
    return x


def solve(cv, specs, arrays):
    """Calibrate a local Jacobian of the silhouette from pairs of real mesh projections."""
    bounds = arrays["probes"]
    low, high = arrays["box"].T
    blocks = []
    evidence = {}
    depth = any(t.get("depth") for t in specs)
    observed = np.zeros(len(bounds), dtype=int)
    for i, t in enumerate(specs):
        scale = t["scale"]
        data = system(cv, arrays[f"m{i}"], arrays[f"valid{i}"], bounds, t["solid"], scale)
        evidence[t["id"]] = 0 if data is None else len(data[1])
        if data is not None:
            if t.get("depth") == "angled":
                observed += np.count_nonzero(np.abs(data[0]) > 0.24, axis=0) * np.asarray(t["observed"])
            blocks.append((t["ref"], data[0] / scale, data[1] / scale))
    if depth:
        evidence_ids = dict(angled_support=observed.tolist())
        if not np.any(observed >= 10):
            return dict(support=evidence, step=None, **evidence_ids)
        for _, block, _ in blocks:
            block[:, observed < 10] = 0
    else:
        evidence_ids = {}
    if not blocks or any(t["solid"] and not t.get("depth") and not evidence[t["id"]] for t in specs):
        return dict(support=evidence, step=None, **evidence_ids)
    views = Counter(ref for ref, _, _ in blocks)
    J = np.vstack([a for _, a, _ in blocks])
    target = np.concatenate([z for _, _, z in blocks])
    weights = np.concatenate(
        [np.full(len(z), 1 / (len(z) * views[ref] * len(views))) for ref, _, z in blocks]
    )
    move = bounded(J, target, low, high, weights)
    return dict(support=evidence, step=move.tolist(), **evidence_ids)
