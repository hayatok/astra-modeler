# SPDX-License-Identifier: GPL-3.0-or-later
"""Subpixel cross-sections on the bare sculpt. A flag means inspect, never 'ugly'."""

import numpy as np

from .optics import axes

SHOTS = ("front", "left", "right", "high_l", "high_r", "low_l", "low_r", "profile_l", "profile")


def cross_sections(points, faces, levels):
    # A triangle contributes the two edges it crosses. Winding can be arbitrary.
    start = points[faces.ravel()]
    stop = points[np.roll(faces, 1, axis=1).ravel()]
    dy = stop[:, 1] - start[:, 1]
    keep = (
        (abs(dy) > 1.0e-8)
        & (np.maximum(start[:, 1], stop[:, 1]) >= min(levels))
        & (np.minimum(start[:, 1], stop[:, 1]) <= max(levels))
    )
    x, y = start[keep].T
    u, v = stop[keep].T
    slope = (u - x) / (v - y)
    lo, hi = np.minimum(y, v), np.maximum(y, v)
    result = []
    for target in levels:
        use = (lo <= target) & (hi >= target)
        cut = x[use] + (target - y[use]) * slope[use]
        result.append((cut.min(), cut.max()) if len(cut) else (np.nan, np.nan))
    return np.asarray(result)


def inspect(world, row, pins, shots=SHOTS):
    surface = world.surface(row["name"] + ".Face.Head")
    names = ("Chin", "L.Eye.Lower", "R.Eye.Lower", "SmileR", "SmileL")
    data = {}
    for shot in shots:
        center, span, mat = axes(row, shot)

        def project(v):
            return (v - center) @ mat[:, [0, 2]] * [1, -1] / span + 0.5

        marks = project(np.array([pins["Face." + k] for k in names]))
        chin = marks[0, 1]
        eyes = marks[1:3, 1].mean()
        # Keep the chin point and the ear/temple out of the curvature scan.
        levels = eyes + np.linspace(0.04, 0.85, 63) * (chin - eyes)
        sections = cross_sections(project(surface.points), surface.tris, np.r_[levels, marks[3:, 1]])
        lips, outline = sections[-2:], sections[:-2]
        if chin <= eyes or not np.all(np.isfinite(sections)):
            data[shot] = dict(status="unmeasurable")
            continue
        margin = np.min(np.abs(lips - marks[3:, 0, None]), axis=1)
        diff = np.diff(
            np.arctan2(outline[4:] - outline[:-4], levels[4:, None] - levels[:-4, None]), n=1, axis=0
        )
        turn = np.abs(np.degrees(diff[0:-3] + diff[1:-2] + diff[2:-1] + diff[3:]))
        # Track the front-facing side in a three-quarter view. Both sides in a front view.
        peaks = []
        for side in (0, 1):
            idx = int(np.argmax(turn[:, side]))
            peaks.append(
                dict(
                    edge=("left", "right")[side],
                    turn_deg=round(float(turn[idx, side]), 3),
                    uv=[round(float(outline[idx + 4, side]), 5), round(float(levels[idx + 4]), 5)],
                )
            )
        data[shot] = dict(
            status="review" if max(p["turn_deg"] for p in peaks) > 22 else "observed",
            peaks=peaks,
            mouth_margin=[round(float(v), 5) for v in margin],
        )
    return data
