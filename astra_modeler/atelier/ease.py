# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit one bind shape to multiple deformations by pulling local contact planes back to rest."""

import numpy as np

from . import audit
from .dressing import sample, soften, triangles
from .geometry import ramp
from .pose import set_pose


def matrices(state, key):
    if key not in state.poses:
        ctx = state.context
        arm = state.arm
        with audit.restore_pose(ctx, arm):
            set_pose(arm, key)
            ctx.view_layer.update()
            posed = arm.evaluated_get(ctx.evaluated_depsgraph_get())
            state.poses[key] = {
                b.name: np.asarray(b.matrix @ b.bone.matrix_local.inverted(), float)[:3].copy()
                for b in posed.pose.bones
                if b.name in state.deform
            }
    return state.poses[key]


def deformation(part, bones):
    # 3x4 LBS maps in armature space. The same weights will reach the game exporter.
    indices = {name: i for i, name in enumerate(bones)}
    basis = np.array(list(bones.values()))
    idx, groups, values = [], [], []
    for i, row in enumerate(part.weights()):
        for key, w in row.items():
            idx.append(i)
            groups.append(indices[key])
            values.append(w)
    result = np.zeros((len(part.xyz), 3, 4))
    np.add.at(result, idx, basis[groups] * np.asarray(values)[:, None, None])
    return result


def deform(xyz, matrix):
    return np.einsum("ijk,ik->ij", matrix[:, :, :3], xyz) + matrix[:, :, 3]


def relieve(state, source, part, rule, delta, weight):
    for item in (part, source):
        if any(m.type == "ARMATURE" and m.use_deform_preserve_volume for m in item.obj.modifiers):
            raise ValueError("Sampling multiple poses requires linear skinning")
    reach = rule["reach_mm"] * 0.001
    step = rule["max_step_mm"] * 0.001
    goal = rule["gap_mm"] * 0.001
    active = np.flatnonzero(weight > 1e-6)
    tris = triangles(source.obj.data)
    constraints = []
    summary = {}
    for key in rule["poses"]:
        bones = matrices(state, key)
        target = deformation(part, bones)[active]
        xyz = deform(source.xyz, deformation(source, bones))
        # Check the whole named surface, even when the arm/torso seam limits
        # the weight donors. A sleeve may collide with the *other* wall.
        hit = sample(xyz, tris, deform(part.xyz[active], target), reach)
        if hit is None:
            continue
        idx, _, _, normal, gap, dist = hit
        rows = active[idx]
        pull = np.einsum("ij,ijk->ik", normal, target[idx, :, :3])
        gain = weight[rows] * rule["strength"] * ramp(dist, reach, 0.7 * reach)
        required = (goal - gap) * np.where(gap < goal, gain, 1.0)
        constraints.append((rows, pull, required))
        summary[key] = dict(
            sampled=len(rows),
            below_gap=int(np.count_nonzero(gap < goal)),
            inside=int(np.count_nonzero(gap < 0)),
        )
    # Two short projection passes, reversing order to avoid preferring the last pose.
    # Clamp the *combined* displacement. There is no guarantee of global separation.
    for planes in (constraints, reversed(constraints)):
        for ids, pull, need in planes:
            deficit = need - (delta[ids] * pull).sum(1)
            correction = np.maximum(0, deficit) / np.maximum((pull * pull).sum(1), 0.05)
            delta[ids] += pull * correction[:, None]
            delta[ids] *= np.minimum(1, step / np.maximum(np.linalg.norm(delta[ids], axis=1), 1e-10))[
                :, None
            ]
        delta = soften(part.obj.data, delta, weight > 1e-6)
    return delta, summary
