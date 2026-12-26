# SPDX-License-Identifier: GPL-3.0-or-later
"""Anchor reliable, visible edges to sparse original rows and quantify the disagreement."""

import numpy as np

from ..spec import keys, number, vector
from . import sections


def _draw(project, panel, view, part, z):
    ref = next((r for r in project.refs if r["id"] == panel.get("id")), None)
    if not ref or not project.measurable(ref) or ref.get("trust") == "generated":
        raise ValueError("Anchors require an accepted original or approved measurement panel")
    data = sections._view(project, panel, view, part)
    c = data["stamp"]
    edges, rows = sections._sample(data, z)
    if not np.isfinite(edges).all() or len(set(rows)) < len(rows):
        raise ValueError("Anchor heights must map to distinct, visible image edges")
    actual_z = (c["baseline"] - rows - 0.5) / c["vertical_scale"]
    return (
        actual_z,
        edges,
        dict(source=c, rows=rows.tolist(), heights=actual_z.tolist(), edges=edges.tolist()),
    )


def _settings(spec, face=False):
    fields = ["heights", "side", "weight", "limit"]
    if not face:
        fields.append("front")
    keys(spec, fields, ("heights", "side") if face else ("heights", "front", "side"), "original anchors")
    heights = spec["heights"]
    if not isinstance(heights, list) or not 3 <= len(heights) <= 40:
        raise ValueError("Select 3 to 40 distinct heights for original anchors")
    z = np.array(vector(heights, len(heights), "anchor heights"))
    if np.any(np.diff(z) < 1e-5):
        raise ValueError("Select increasing anchor heights")
    weight = number(spec.get("weight", 0.88), 0.01, 1, "anchor strength")
    limit = number(spec.get("limit", 0.045 if face else 0.18), 0.0001, 0.060 if face else 2, "anchor limit")
    for k in ("side",) if face else ("front", "side"):
        if not isinstance(spec[k], dict):
            raise ValueError("Give the image ID and calibration for each anchor panel")
    return z, weight, limit


def _trend(heights, delta, z):
    # Median pair slopes and median intercept resist a stray sleeve, pouch or buckle.
    i, j = np.triu_indices(len(heights), 1)
    slope = np.median((delta[j] - delta[i]) / (heights[j] - heights[i])[:, None], axis=0)
    intercept = np.median(delta - heights[:, None] * slope, axis=0)
    u = np.clip(z, heights[0] - 0.45 * np.ptp(heights), heights[-1] + 0.45 * np.ptp(heights))
    return u[:, None] * slope + intercept


def garment(project, spec, part, path):
    z, weight, limit = _settings(spec)
    if z[0] < path[0, 2] or z[-1] > path[-1, 2] or np.ptp(z) < 0.32 * np.ptp(path[:, 2]):
        raise ValueError(
            "Spread anchor heights over at least a third of the measured range, inside the band"
        )
    out = path.copy()
    result = dict(weight=weight, limit=limit)
    for i, view in enumerate(("front", "side")):
        heights, target, report = _draw(project, spec[view], view, part, z)
        edge = path[:, i, None] + path[:, i + 3, None] * np.array([-1.0, 1.0])

        def at(points):
            return np.stack([np.interp(heights, path[:, 2], v) for v in points.T], axis=1)

        delta = target - at(edge)
        raw = _trend(heights, delta, path[:, 2])
        if np.median(np.abs(delta)) > limit * 1.5:
            raise ValueError("Original anchors and measured sizes disagree. Check scale, crop and pose")
        aligned = edge + np.clip(raw, -limit, limit) * weight
        if np.any(aligned[:, 1] - aligned[:, 0] < 1e-4):
            raise ValueError("Original anchors would collapse the cross section")
        out[:, i] = aligned.mean(1)
        out[:, i + 3] = np.ptp(aligned, axis=1) * 0.5
        report.update(
            before_rms=sections._rms(delta),
            after_rms=sections._rms(target - at(aligned)),
            limited=int((abs(raw) > limit).sum()),
        )
        result[view] = report
    return out, result


def profile(project, spec, part, x, z, depth, cosine):
    heights, weight, limit = _settings(spec, True)
    if heights[0] < -0.423 or heights[-1] > 0.55 or np.ptp(heights) < 0.095:
        raise ValueError("Choose a band of visible face edges in head-local coordinates")
    hz, edges, info = _draw(project, spec["side"], "side", part, heights)
    # In a right view the near edge (nose, lips, chin) is screen left.
    expected = -edges[:, 0]
    predicted = np.interp(hz, z[::-1, 0], np.max(np.where(cosine > 0.25, depth, -2), axis=1)[::-1])
    delta = expected - predicted
    if np.median(abs(delta)) > 0.087 or np.ptp(delta) > 0.182:
        raise ValueError("Profile anchors disagree. Check the face mask, head pose and local Z zero")
    # The low frequency part of the profile supplies depth. The normal gradients
    # supply local relief. Never stamp the jagged silhouette onto the front.
    err = np.median(delta)
    clipped = np.clip(delta, err - 0.018, err + 0.018)
    kernel = np.exp(-0.5 * ((z[:, 0, None] - hz[None]) / 0.079) ** 2)
    trend = (kernel @ clipped) / np.maximum(1e-8, kernel.sum(1))
    release = np.exp(-0.5 * ((z - np.clip(z, hz[0], hz[-1])) / 0.137) ** 2)
    change = weight * np.clip(trend[:, None], -limit, limit) * release * np.exp(-0.5 * (x / 0.31) ** 2)
    info.update(
        weight=weight,
        limit=limit,
        expected=expected.tolist(),
        before=predicted.tolist(),
        before_rms=sections._rms(delta),
        limited=int((abs(delta) > limit).sum()),
    )
    return change, info
