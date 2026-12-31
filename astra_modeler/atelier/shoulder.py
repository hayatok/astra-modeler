# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in shoulder correction on existing Atelier skin. Never move the bone pivots."""

import numpy as np

from .dressing import intersections, triangles
from .ease import deform, deformation, matrices
from .edits import ARM_POSES
from .geometry import SHOULDER, ramp


def _field(piece, side):
    # Stored design coordinates are independent of character height and pose.
    # Feather the correction away on the chest, in the armpit, and before the
    # biceps. Only redistribute mass already assigned to the shoulder complex.
    groups = piece.weights()
    names = tuple(k + "." + side for k in ("Shoulder", "ShoulderArc", "UpperArm"))
    if not set(names) <= piece.state.deform:
        raise ValueError("An Atelier shoulder and its arc bone are required")
    x, _, row = piece.design.T
    t = row - SHOULDER
    field = ramp(x if side == "L" else -x, 47, 73) * ramp(t, -40, -13) * ramp(t, 49, 24)
    u = ramp(t, -37, 26)
    arc = 1.68 * u * (1 - u) * np.minimum(u, 1 - u)
    target = np.column_stack((1 - u - arc, 2 * arc, u - arc))
    for i in np.flatnonzero(field > 1e-6).tolist():
        original = groups[i]
        mass = sum(original.get(k, 0) for k in names)
        other = {k: v for k, v in original.items() if k not in names}
        # Keep unrelated channels untouched. Never prune an artist's extra
        # weights to make room for a new correction.
        if mass < 1e-6 or len(other) > 1:
            continue
        yield i, original, names, mass * target[i], float(field[i])


def _apply(groups, rows, strength):
    for i, original, names, target, gain in rows:
        row = original.copy()
        for key, value in zip(names, target):
            old = original.get(key, 0)
            updated = old + strength * gain * (float(value) - old)
            if updated > 1e-8:
                row[key] = updated
            else:
                row.pop(key, None)
        groups[i] = row


def redistribute(state, rule):
    part = state.get("Body.Skin")
    if any(m.type == "ARMATURE" and m.use_deform_preserve_volume for m in part.obj.modifiers):
        raise ValueError("Use linear skinning for shoulder correction")
    sides = ("L", "R") if rule["side"] == "both" else (rule["side"],)
    rows = [row for side in sides for row in _field(part, side)]
    if not rows:
        raise ValueError("No eligible shoulder weights on the original Atelier skin")
    tris = triangles(part.obj.data)

    def collisions(pose):
        coordinates = deform(part.xyz, deformation(part, matrices(state, pose)))
        return intersections(coordinates, tris)

    # This is a local check for *new* non-adjacent body triangle pairs. It
    # neither certifies a motion clip nor makes assumptions about the sleeves.
    baseline = {pose: collisions(pose) for pose in ARM_POSES}
    for factor in (1.0, 0.65, 0.35, 0.15):
        amount = rule["strength"] * factor
        _apply(part.weights(), rows, amount)
        measured = {pose: collisions(pose) for pose in ARM_POSES}
        if all(measured[p] <= baseline[p] for p in ARM_POSES):
            return dict(
                region="shoulder",
                side=rule["side"],
                requested=rule["strength"],
                applied=round(amount, 6),
                self_pairs={p: [len(baseline[p]), len(measured[p])] for p in ARM_POSES},
                check="Review the animated shoulder and clothing separately",
            )
    raise ValueError("Shoulder change creates new skin overlaps. Keep the original and inspect the pose.")
