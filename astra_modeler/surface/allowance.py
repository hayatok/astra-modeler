# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the covered upper tights within the new lining. Preserve the exposed legs."""

import numpy as np

from .sections import _segments


def _ring(pair, z):
    a, b = pair
    alive = (a[:, 2] - z) * (b[:, 2] - z) <= 0
    if not alive.any():
        return None
    lo, hi = a[alive], b[alive]
    return lo[:, :2] + (hi[:, :2] - lo[:, :2]) * ((z - lo[:, 2]) / (hi[:, 2] - lo[:, 2]))[:, None]


def settle(frame, label):
    name = "Skirt.Lining"
    if name not in frame.pieces or "Tights.Hip" not in frame.pieces:
        raise ValueError("Fit the inner layer only on a lined figure")
    lining = _segments(frame, name)
    tights = [_segments(frame, k) for k in ("Tights.L", "Tights.R", "Tights.Hip")]
    top = min(6.77, float(lining[0][:, 2].max() - 0.002))
    start = max(5.23, float(lining[0][:, 2].min() + 0.1))
    if top - start < 0.35:
        raise ValueError("Give the fitted skirt a larger upper overlap")
    rows = []
    for z in np.linspace(start, top, 21):
        cloth = _ring(lining, z)
        inside = np.vstack([r for pair in tights if (r := _ring(pair, z)) is not None])
        if cloth is None:
            raise ValueError("Lining has a gap")
        t = np.clip((z - start) / (0.54 * (top - start)), 0, 1)
        t = t * t * (3 - 2 * t)
        center = (cloth.min(0) + cloth.max(0)) * 0.5
        body = (inside.min(0) + inside.max(0)) * 0.5
        delta = np.clip(center - body, -0.20, 0.20) * t
        radii = np.maximum(1.0e-5, np.ptp(cloth, axis=0) * 0.5)
        # Reserve for concave folds, the thickness of the inner surface and mild armature motion.
        tolerance = np.linalg.norm((cloth - center) / radii, axis=1).min() - 0.018 / radii.min()
        needed = np.linalg.norm((inside + delta - center) / radii, axis=1).max()
        factor = 1 + t * (min(1.0, tolerance / max(needed, 0.001)) - 1.0)
        if factor < 0.78:
            raise ValueError("The waist is too tight for a small correction. Increase the measured depth.")
        move = delta + (1 - factor) * body
        rows.append([float(z), float(factor), float(factor), *move.tolist(), float(z)])
    return dict(match="Tights.*", rows=rows, scan_id=label), dict(
        minimum_scale=min(r[1] for r in rows),
        maximum_translation=max(float(np.linalg.norm(r[3:5])) for r in rows),
        band=[start, top],
    )
