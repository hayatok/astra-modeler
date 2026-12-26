# SPDX-License-Identifier: GPL-3.0-or-later
"""Small damped least squares problems with box constraints and a feasible initial point."""

import numpy as np


def minimize(initial, bounds, unit, residual):
    lo, hi = (bounds - initial) / unit
    step = np.zeros(len(initial))
    active = np.where(hi - lo > 1.0e-8)[0]
    error = residual(step)
    damping = 0.003
    improvements = 0
    if not len(active):
        return initial.copy(), 0
    for _ in range(26):
        columns = []
        for j in active:
            up, down = hi[j] - step[j], step[j] - lo[j]
            delta = min(1.0e-3, up) if up > down else -min(1.0e-3, down)
            q = step.copy()
            q[j] += delta
            columns.append((residual(q) - error) / delta)
        grad = np.column_stack(columns)
        # Keep bound-constrained directions from starving the remaining joints.
        free = np.ones(len(active), bool)
        move = np.zeros(len(active))
        for _ in range(len(active)):
            if not free.any():
                break
            sub = grad[:, free]
            rhs = error - grad[:, ~free] @ move[~free]
            move[free] = np.linalg.solve(sub.T @ sub + damping * np.eye(free.sum()), sub.T @ rhs)
            clipped = np.clip(move, step[active] - hi[active], step[active] - lo[active])
            blocked = (move != clipped) & free
            if not blocked.any():
                break
            free[blocked] = False
            move = clipped
        candidate = step.copy()
        candidate[active] -= move
        candidate = np.clip(candidate, lo, hi)
        test = residual(candidate)
        if test @ test < error @ error:
            improvements += 1
            difference = np.linalg.norm(step - candidate)
            error, step = test, candidate
            damping = max(1.0e-6, damping * 0.45)
            if difference < 1.0e-4:
                break
        else:
            damping *= 4.0
            if damping > 50:
                break
    params = np.clip(initial + step * unit, *bounds)
    return params, improvements
