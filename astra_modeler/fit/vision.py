# SPDX-License-Identifier: GPL-3.0-or-later
"""OpenCV worker only. Find local discrepancies, then track observed shape on request."""

import numpy as np


def precise_l2(cv, mask):
    """Use the same precise EDT for scores, defect locations and tracking inputs.

    Some IPP builds compute approximate roots, varying even with row alignment.
    A single last-bit difference can change a report ID or a tolerance comparison.
    Scope the opt-out to this kernel in the single-threaded, isolated worker.
    """
    ipp = getattr(cv, "ipp", None)
    toggle = getattr(ipp, "setUseIPP", None)
    enabled = toggle is not None and getattr(ipp, "useIPP", lambda: False)()
    if enabled:
        toggle(False)
    try:
        return cv.distanceTransform(mask, cv.DIST_L2, cv.DIST_MASK_PRECISE)
    finally:
        if enabled:
            toggle(True)


def defects(cv, target, model, valid, tolerance):
    """Largest connected cores outside the tolerance band.

    Distance is capped by the closest *unknown* pixel (including the ROI edge).
    This gives a conservative lower bound. No shape is extrapolated into a hole.
    Coordinates are integer ROI pixel indices, top left origin.
    """
    results = []
    for kind, foreground, other in (("missing", target, model), ("outside", model, target)):
        if not (foreground & ~other).any():
            continue
        gap = precise_l2(cv, np.pad((valid & ~other).astype(np.uint8), 1))[1:-1, 1:-1]
        core = foreground & valid & (gap > max(tolerance, 1.0) + 1e-5)
        if not core.any():
            continue
        n, labels, stats, _ = cv.connectedComponentsWithStatsWithAlgorithm(
            core.astype(np.uint8), 4, cv.CV_32S, cv.CCL_SAUF
        )
        # Sort by integrated distance. Do not revisit every pixel for every component.
        score = np.bincount(labels.ravel(), weights=gap.ravel(), minlength=n)
        eligible = np.flatnonzero(stats[:, cv.CC_STAT_AREA] >= 3)
        eligible = eligible[eligible != 0]
        for label in eligible[np.argsort(-score[eligible], kind="stable")[:4]]:
            x, y, w, h, area = stats[label].tolist()
            rect = np.s_[y : y + h, x : x + w]
            region = labels[rect] == label
            masked = np.where(region, gap[rect], 0)
            j, i = np.unravel_index(masked.argmax(), (h, w))
            results.append(
                dict(
                    kind=kind,
                    box=[x, y, w, h],
                    area=area,
                    at=[x + int(i), y + int(j)],
                    gap_px=round(float(masked[j, i]), 3),
                    mass=round(float(score[label]), 2),
                )
            )
    return sorted(results, key=lambda row: -row["mass"])


def field(cv, mask):
    """Smooth truncated signed distances give both masks the same appearance."""
    a = mask.astype(np.uint8)
    d = precise_l2(cv, a)
    d -= precise_l2(cv, 1 - a)
    return cv.GaussianBlur(np.clip(128 + d * 26, 0, 255).astype(np.uint8), (5, 5), 0.95)


def _features(cv, model, target, valid, labels, scale, outline):
    """Forward/backward pyramidal Lucas–Kanade on *shape*, not render color.

    Pool only within a visible control. No guessing on a textureless edge, an
    occlusion or empty overlap. This is a proposal input, never a final score.
    """
    h, w = model.shape
    radius = int(np.clip(round(0.024 * scale), 4, 10))
    size = 2 * radius + 1
    kernel = np.ones((size, size), np.uint8)
    interior = cv.erode(valid.astype(np.uint8), kernel, borderType=cv.BORDER_CONSTANT, borderValue=0) > 0
    seeds = outline(model) & (labels > 0) & interior
    if not seeds.any() or not target.any():
        return {}
    # Deterministic bounded sample per lock, with two-dimensional edge support.
    src, dst = field(cv, model), field(cv, target)
    response = cv.cornerMinEigenVal(src, blockSize=size, ksize=3)
    points = []
    for group in np.unique(labels[seeds]):
        y, x = np.nonzero(seeds & (labels == group) & (response > 1e-5))
        if len(x) < 4:
            continue
        ids = np.linspace(0, len(x) - 1, min(len(x), 256), dtype=int)
        points.append(np.column_stack((x[ids], y[ids])))
    if not points:
        return {}
    p = np.concatenate(points).astype(np.float32).reshape(-1, 1, 2)
    options = dict(
        winSize=(size, size),
        maxLevel=min(2, max(0, int(np.log2(min(w, h) / size)) - 1)),
        criteria=(cv.TERM_CRITERIA_EPS | cv.TERM_CRITERIA_COUNT, 35, 0.015),
        minEigThreshold=1e-4,
    )
    q, forward, err = cv.calcOpticalFlowPyrLK(src, dst, p, None, **options)
    ok = forward.ravel().astype(bool) & np.isfinite(q).all(axis=(1, 2))
    ok &= err.ravel() < 35
    q[~ok] = p[~ok]
    back, reverse, _ = cv.calcOpticalFlowPyrLK(dst, src, q, None, **options)
    p, q, back = (a[:, 0, :] for a in (p, q, back))
    error = np.linalg.norm(p - back, axis=1)
    displacement = q - p
    speed = np.linalg.norm(displacement, axis=1)
    ok &= reverse.ravel().astype(bool) & (error < 1.0) & (speed <= 0.15 * scale)
    ok &= (q[:, 0] >= 0) & (q[:, 1] >= 0) & (q[:, 0] <= w - 1) & (q[:, 1] <= h - 1)
    peak = precise_l2(cv, (~outline(target)).astype(np.uint8))
    ok &= cv.remap(peak, q[:, 0:1].copy(), q[:, 1:2].copy(), cv.INTER_LINEAR).ravel() <= 1.6
    grouped = {}
    for i in np.flatnonzero(ok):
        # Reject a straight track that crosses a censored stripe, including its local support.
        x, y = np.rint(np.linspace(p[i], q[i], int(np.ceil(speed[i] * 2)) + 2)).astype(int).T
        if interior[y, x].all():
            group = int(labels[y[0], x[0]])
            grouped.setdefault(group, []).append(i)
    result = {}
    for group, indices in grouped.items():
        if len(indices) < 4:
            continue
        a, b = p[indices], q[indices]
        cv.setRNGSeed(0)
        transform, mask = cv.estimateAffinePartial2D(
            a, b, method=cv.RANSAC, ransacReprojThreshold=1.6, maxIters=600, confidence=0.995, refineIters=8
        )
        if transform is None:
            continue
        consistent = mask.ravel().astype(bool)
        if consistent.sum() < max(4, len(a) * 0.60):
            continue
        ids = np.asarray(indices)[consistent]
        observed = displacement[ids]
        delta = np.median(observed, axis=0)
        spread = np.median(np.linalg.norm(observed - delta, axis=1))
        if spread > max(1.8, 0.015 * scale) or np.linalg.norm(np.ptp(p[ids], axis=0)) < 3:
            continue
        result[str(group)] = dict(
            method="lucas_kanade",
            tracks=int(len(indices)),
            inliers=int(len(ids)),
            delta_px=delta.astype(float).tolist(),
            spread_px=float(spread),
            reverse_px=float(np.median(error[ids])),
            start_px=np.median(p[ids], axis=0).astype(float).tolist(),
        )
    return result


def _field(cv, mask, valid, outline, inside):
    """Return nearest usable boundary point and a smoothed inward normal."""
    contour = outline(mask) & inside
    if not contour.any():
        return None
    _, ids = cv.distanceTransformWithLabels(
        (~contour).astype(np.uint8), cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL
    )
    # Do not assume the label order used by a particular OpenCV build.
    lut = np.zeros((int(ids.max()) + 1, 2), np.int32)
    lut[ids[contour]] = np.column_stack(np.nonzero(contour)[::-1])

    def smooth(a):
        return cv.GaussianBlur(a.astype(np.float32), (7, 7), 1.35)

    strength = smooth(mask & valid) / np.maximum(1.0e-6, smooth(valid))
    normal = np.stack([cv.Sobel(strength, cv.CV_32F, i, 1 - i, ksize=3) for i in (1, 0)], -1)
    normal /= np.maximum(0.35, np.linalg.norm(normal, axis=2, keepdims=True))
    return ids, lut, normal


def normals(cv, model, target, valid, labels, scale, outline):
    """Measure normal displacement where there are no reliable corner tracks.

    Reciprocal contour matches with consistent inward normals. Tangential
    movement is unobservable along a straight edge and must stay unconstrained.
    """
    inside = (
        cv.erode(
            valid.astype(np.uint8), np.ones((5, 5), np.uint8), borderType=cv.BORDER_CONSTANT, borderValue=0
        )
        > 0
    )
    edge = outline(model) & inside & (labels > 0)
    if not edge.any():
        return {}
    first = _field(cv, model, valid, outline, inside)
    second = _field(cv, target, valid, outline, inside)
    if first is None or second is None:
        return {}
    ids, source, ng = first
    nearest, dest, nh = second
    results = {}
    for group in np.unique(labels[edge]):
        y, x = np.nonzero(edge & (labels == group))
        count = len(x)
        if count < 6:
            continue
        # Keep the matching cost bounded on very high resolution drawings.
        cut = np.linspace(0, count - 1, min(256, count), dtype=int)
        x, y = x[cut], y[cut]
        p = np.column_stack([x, y])
        q = dest[nearest[y, x]]
        u, v = q.T
        back = source[ids[v, u]]
        d = q - p
        distances = np.linalg.norm(d, axis=1)
        reverse = np.linalg.norm(back - p, axis=1)
        A = ng[y, x].astype(float)
        B = nh[v, u].astype(float)
        ok = (A * B).sum(axis=1) > 0.8
        ok &= (distances <= min(32, 0.09 * scale)) & (reverse < 2.0)
        ok &= labels[back[:, 1], back[:, 0]] == group
        n = A + B
        n /= np.maximum(1e-6, np.linalg.norm(n, axis=1, keepdims=True))
        normal_offset = (d * n).sum(axis=1)
        ok &= np.abs(d[:, 1] * n[:, 0] - d[:, 0] * n[:, 1]) <= 1.35 + 0.23 * distances
        for i in np.flatnonzero(ok):
            a, b = np.rint(np.linspace(p[i], q[i], int(np.ceil(distances[i] * 2)) + 2)).astype(int).T
            if not inside[b, a].all():
                ok[i] = False
        if ok.sum() < max(6, 0.32 * len(x)):
            continue
        # Huber iterations, truncated SVD. A smooth edge often yields only one axis.
        J = n[ok]
        z = normal_offset[ok]
        weights = np.ones(len(J))
        for _ in range(5):
            w = weights[:, None] ** 0.5
            step = np.linalg.lstsq(J * w, z * w[:, 0], rcond=0.36)[0]
            error = abs(J @ step - z)
            weights = 1 / np.maximum(1.0, error / 1.15)
        keep = error <= max(1.35, min(2.0, 0.006 * scale))
        if keep.sum() < max(0.68 * len(J), 6):
            continue
        move, _, rank, _ = np.linalg.lstsq(J[keep], z[keep], rcond=0.36)
        support = p[ok][keep]
        if np.linalg.norm(np.ptp(support, axis=0)) < 5 or np.linalg.norm(move) > 0.09 * scale:
            continue
        residual = np.abs(J[keep] @ move - z[keep])
        if np.median(residual) > 1.0:
            continue
        result = dict(
            method="normal",
            tracks=int(len(z)),
            inliers=int(len(support)),
            delta_px=move.tolist(),
            spread_px=float(np.median(residual)),
            reverse_px=float(np.median(reverse[ok][keep])),
            start_px=np.median(support, axis=0).tolist(),
        )
        if rank == 1:
            axis = np.linalg.svd(J[keep], full_matrices=False)[2][0]
            result["axis"] = axis.tolist()
        results[str(group)] = result
    return results


def tracks(cv, model, target, valid, labels, scale, outline):
    """Prefer reliable two-dimensional features. Try point-to-line matches elsewhere."""
    tips, edges = labels
    result = _features(cv, model, target, valid, tips, scale, outline)
    remaining = edges.copy()
    for method in (_features, normals):
        for group in result:
            remaining[remaining == int(group)] = 0
        if not remaining.any():
            break
        result.update(method(cv, model, target, valid, remaining, scale, outline))
    return result


def clearance(cv, specs, arrays):
    """Prefer the smallest depth offset clearing the interior of each visible iris.

    Each moving lock is independently depth-tested against the same bare eye.
    This includes strands initially hidden behind other selected strands.
    Distance from the iris rim downweights sampling noise near the boundary.
    """
    loss = np.zeros_like(arrays["offsets"], dtype=float)
    baseline = np.zeros(len(loss))
    for i in range(len(specs)):
        bare = arrays[f"iris{i}"]
        available = arrays[f"clear{i}"]
        depths = arrays[f"cover{i}"]  # lock, probe, y, x
        inner = precise_l2(cv, np.pad(bare.astype(np.uint8), 1))[1:-1, 1:-1]
        weight = (1 + np.minimum(inner, 5)) * available
        # Use a fixed denominator, including pixels that no selected lock can uncover.
        weight /= max(float(((1 + np.minimum(inner, 5)) * bare).sum()), 1)
        cost = np.sum(depths * weight, axis=(2, 3), dtype=float)
        if specs[i]:
            baseline = np.maximum(baseline, cost[:, 0])
            loss += cost
        else:
            # Favor no additional cost in intermediate views, even if moving
            # forward is slightly shorter than moving back in the requested view.
            loss += 1.5 * np.maximum(cost - cost[:, :1], 0)
    offsets = arrays["offsets"]
    loss += np.abs(offsets) * 0.75
    loss[~arrays["allowed"]] = np.inf
    best = loss.argmin(axis=1)
    best[baseline < 0.01] = 0
    return dict(probes=best.tolist(), baseline=baseline.tolist())
