# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect inconsistent auxiliary drawings before fitting. Does not promote trust."""

import numpy as np

from ..library import _dimensions
from ..projection import basis
from ..registration import crop_slice
from ..spec import digest, identifier, keys, number, vector


def assess(project, config):
    keys(config, ("pairs",), ("pairs",))
    pairs = config["pairs"]
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 32:
        raise ValueError("Use 1 to 32 reference pairs")
    return [pair(project, item) for item in pairs]


def pair(project, item):
    fields = ("a", "b", "anchors", "points")
    keys(item, (*fields, "tolerance"), fields, "pair")
    tolerance = number(item.get("tolerance", 0.065), 0.001, 0.5, "tolerance")
    ids = [identifier(item[k]) for k in ("a", "b")]
    table = {r["id"]: r for r in project.refs}
    if ids[0] == ids[1] or not set(ids) <= set(table):
        raise ValueError("Choose two different registered panels")
    anchors = item["anchors"]
    points = item["points"]
    if not isinstance(points, dict) or not 3 <= len(points) <= 64:
        raise ValueError("Specify two anchors plus at least one independent control")
    if (
        not isinstance(anchors, list)
        or len(anchors) != 2
        or len(set(anchors)) != 2
        or not set(anchors) <= set(points)
    ):
        raise ValueError("Choose two distinct named anchors")
    names = anchors + [identifier(k) for k in points if k not in anchors]
    rows = [table[k] for k in ids]
    coords = np.array([vector(points[k], 4) for k in names]).reshape(-1, 2, 2)
    sources = []
    for i, r in enumerate(rows):
        if project.status(r) == "rejected" or r.get("kind") == "face_pair" and not r.get("crop"):
            raise ValueError("Choose individual, non-rejected panels")
        path = project.asset(r)
        y, x = crop_slice(r, _dimensions(path))
        sources.append((digest(path), x.start, y.start, x.stop, y.stop))
        v = coords[:, i]
        if np.any(v < 0) or np.any(v >= [x.stop - x.start, y.stop - y.start]):
            raise ValueError("Points must be inside their crop in top-left pixel coordinates")
        if len(np.unique(v, axis=0)) < len(names):
            raise ValueError("Duplicate points in " + ids[i])
    if sources[0] == sources[1]:
        raise ValueError("The two panels use the same pixels")
    # A two-point fit removes scale, rotation and translation only. No reflection.
    z = coords[:, :, 0] + 1j * coords[:, :, 1]
    span = z[1] - z[0]
    if min(abs(span)) < 8:
        raise ValueError("Anchor distance too small")
    aligned = (z - z[0]) / span
    residuals = {k: round(float(abs(u - v)), 5) for k, (u, v) in zip(names[2:], aligned[2:])}
    angle = round(float(np.angle(span[1] / span[0], deg=True)), 4)
    same = bool(
        np.allclose(basis(rows[0].get("view", "front")), basis(rows[1].get("view", "front")), atol=1e-4)
    )
    issues = [k for k, v in residuals.items() if v > tolerance]
    if not same:
        issues.append("view_mismatch")
    if abs(angle) > 3:
        issues.append("alignment_rotation")
    if max(abs(aligned[2:, 0].imag)) < 0.02:
        issues.append("nearly_collinear")
    return dict(
        a=ids[0],
        b=ids[1],
        anchors=anchors,
        scale_to_a=round(float(abs(span[0] / span[1])), 5),
        rotation_deg=angle,
        relative_errors=residuals,
        tolerance=tolerance,
        issues=issues,
        status="review" if issues else "consistent",
        measurable=[project.measurable(r) for r in rows],
    )
