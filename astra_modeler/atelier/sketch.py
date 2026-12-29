# SPDX-License-Identifier: GPL-3.0-or-later
"""Personalized guides for the drawn hairstyle, measured in head space.

Sample the same profiles and lid curves as the model. Do not generate any
mesh objects here. The iris samples are design landmarks, separate from the
BVH test of the finished, possibly posed or edited mesh.
"""

import numpy as np

from ..character.geometry import stack
from .face import Face


def guides(params):
    face = Face(None, params)
    t = np.linspace(42, 165, 53)
    width, _, back, _ = face.head(t)
    zeros = np.zeros_like(t)
    front = face.surface(zeros, t)

    # Include the upper half of the eye in the equator's construction.
    def ring(a, b):
        return np.concatenate([a[:-1], b[:0:-1]], axis=0)

    a = np.linspace(0, 2 * np.pi, 42, endpoint=False)
    s, c = np.sin(a), np.cos(a)
    r, f, b, _ = face.head(95.0)
    x = r * s
    y = np.where(c > 0, face.surface(x, 95.0), 0.5 * (f + b) - 0.5 * (b - f) * c)
    result = dict(
        front=ring(stack(width, (front + back) * 0.5, t), stack(-width, (front + back) * 0.5, t)),
        profile=ring(stack(zeros, front, t), stack(zeros, back, t)),
        equator=stack(x, y, np.full_like(x, 95.0)),
    )
    u = np.sin(np.linspace(-np.pi / 2, np.pi / 2, 24))
    upper, lower = face.bounds(u)
    lids = ring(stack(u, 0.0, upper), stack(u, 0.0, lower))
    x = face.center + face.half * lids[:, 0]
    t = lids[:, 2]
    brow_u = u[1:-1:2]
    brow_x = face.center + face.half * brow_u
    brow_t = face.brow_row(brow_u)
    for sign, key in ((1, "L"), (-1, "R")):
        result["eyelid." + key] = stack(sign * x, face.eye_y(x, t) - 0.48, t)
        result["brow." + key] = stack(sign * brow_x, face.surface(brow_x, brow_t) - 0.49, brow_t)
        result["ear." + key] = stack(
            sign * (36.3 * params["width"] + 3.1 + 4.5 * s + 1.86 * c), 6.9 * s - 2.0, 126 - 11.5 * c
        )
        w = face.iris_radius
        x0 = face.center - 0.91
        tx = x0 + w * s
        lo, hi = face.bounds((tx - face.center) / face.half)
        ty = np.clip(face.iris_row - 1.14 * w * c, lo, hi)
        result["iris." + key] = stack(sign * tx, face.eye_y(tx, ty) - 0.34, ty)
    x, lip, opening = face.mouth_curve(u * 0.997)
    t = lip + opening * 0.5
    result["mouth"] = stack(x, face.surface(x, t) - 0.44, t)
    return result


def targets(params, studio=False):
    """Cross-sections of the two coloured irises, including their rims."""
    face = Face(None, params)
    x, t, _, _ = face.iris_grid(face.center - 0.91, 36 if studio else 23, 6)
    y = face.eye_y(x, t) - 0.34
    targets = {}
    for key, sign in (("L", 1), ("R", -1)):
        curve = stack(sign * x, y, t)
        targets[key] = np.concatenate([curve, curve[:, ::-1] + [0, 1.1, 0]], axis=1)
    return targets
