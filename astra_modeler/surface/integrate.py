# SPDX-License-Identifier: GPL-3.0-or-later
"""Camera-space normals to physical depth. NumPy only, including inside Blender.

Image coordinates are right and down. Depth increases toward the viewer. A
surface S=(x,-v,d(x,v)) has normal proportional to (-d_x, d_v, 1).
We solve for the *change* in d relative to an optional prior, so disconnected
parts and unreliable areas can fall back to their original depth.
"""

import numpy as np


def sample(a, u, v):
    """Bilinear sample. Coordinates denote pixel centers measured from the top-left edge."""
    h, w = a.shape[:2]
    if min(h, w) < 2:
        raise ValueError("Bilinear interpolation requires at least two pixels per axis")
    x = np.clip(u - 0.5, 0, w - 1.000001)
    y = np.clip(v - 0.5, 0, h - 1.000001)
    i = x.astype(np.intp)
    j = y.astype(np.intp)
    dx, dy = x - i, y - j
    if a.ndim == 3:
        dx, dy = dx[..., None], dy[..., None]
    return (1 - dy) * ((1 - dx) * a[j, i] + dx * a[j, i + 1]) + dy * (
        (1 - dx) * a[j + 1, i] + dx * a[j + 1, i + 1]
    )


def decode(rgb, mask, green="up", floor=0.24):
    """Decode data values without applying a display transfer function."""
    if green not in ("up", "down"):
        raise ValueError("Normal green channel must be up or down")
    if np.ndim(rgb) != 3 or np.shape(rgb)[2] != 3 or np.shape(mask) != np.shape(rgb)[:2]:
        raise ValueError("Use RGB normal data and a binary support mask")
    n = np.asarray(rgb, dtype=float) / 127.5 - 1
    if green == "down":
        n[..., 1] *= -1
    lengths = np.linalg.norm(n, axis=-1)
    n /= np.maximum(lengths, 1e-9)[..., None]
    if n.ndim != 3 or n.shape[2] != 3 or n.shape[:2] != mask.shape or not np.all(np.isfinite(n)):
        raise ValueError("Invalid normal field")
    normal_z = n[..., 2]
    d = np.abs(lengths - 1)
    valid = mask & (d < 0.42) & (normal_z > floor)
    trust = np.where(valid, np.clip((normal_z - floor) / 0.34, 0, 1) / (1 + (d / 0.14) ** 2), 0.0)
    if not np.any(mask):
        raise ValueError("Empty normal support")
    info = dict(
        pixels=int(mask.sum()),
        usable=int(valid.sum()),
        length_outliers=float(np.mean(d[mask] > 0.15)),
        median_length=float(np.median(lengths[mask])),
        facing_away=float(np.mean(normal_z[mask] <= 0)),
        green=green,
    )
    return n, trust, info


def gradients(depth, step):
    dv, du = np.gradient(depth, float(step))
    n = np.stack((-du, dv, np.ones_like(dv)), axis=-1)
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def angular(depth, normals, trust, step):
    """Angular discrepancy at reliable interior grid sites."""
    cosine = np.sum(gradients(depth, step) * normals, axis=2)
    use = trust > 0.15
    use[1:-1, 1:-1] &= (
        (trust[:-2, 1:-1] > 0) & (trust[2:, 1:-1] > 0) & (trust[1:-1, :-2] > 0) & (trust[1:-1, 2:] > 0)
    )
    use[[0, -1]] = False
    use[:, [0, -1]] = False
    if not use.any():
        raise ValueError("No interior normal samples remain")
    deg = np.degrees(np.arccos(np.clip(cosine[use], -1, 1)))
    return dict(
        count=int(len(deg)),
        mean=float(np.mean(deg)),
        median=float(np.median(deg)),
        p90=float(np.percentile(deg, 90)),
    )


def _adjoint(a, b, shape):
    """Transpose of the forward differences, with free (no artificial border) edges."""
    x = np.zeros(shape, dtype=float)
    x[:, :-1] -= a
    x[:, 1:] += a
    x[:-1] -= b
    x[1:] += b
    return x


def _pcg(hor, ver, screen, rhs, guess, max_iter, precision):
    """Matrix-free symmetric screened Poisson solve with a diagonal preconditioner."""
    diag = screen.copy()
    diag[:, :-1] += hor
    diag[:, 1:] += hor
    diag[:-1] += ver
    diag[1:] += ver
    if np.any(diag <= 0):
        raise ValueError("Invalid Poisson system")

    def apply(x):
        return screen * x + _adjoint(hor * (x[:, 1:] - x[:, :-1]), ver * (x[1:] - x[:-1]), x.shape)

    x = guess.copy()
    r = rhs - apply(x)
    p = r / diag
    rz = float((r * p).sum())
    norm = float((rhs**2).sum()) ** 0.5
    tol = precision * max(norm, 1e-8)
    steps = 0
    while steps < max_iter and float((r * r).sum()) > tol * tol:
        q = apply(p)
        a = rz / max(1e-30, float((p * q).sum()))
        x += a * p
        r -= a * q
        z = r / diag
        new = float((r * z).sum())
        p *= new / max(1e-30, rz)
        p += z
        rz = new
        steps += 1
    fraction = float((r * r).sum()) ** 0.5 / max(norm, 1e-8)
    if not np.isfinite(x).all() or not np.isfinite(fraction) or fraction > max(0.001, precision * 10):
        raise ValueError("Depth solve did not converge. Increase the anchor weight or reduce resolution.")
    return x, dict(iterations=steps, relative_residual=fraction)


def reconstruct(
    n,
    confidence,
    base,
    step,
    *,
    radius=0.044,
    smooth=0.10,
    robust=0.45,
    passes=3,
    precision=1e-6,
    max_iter=440,
):
    """Minimize differences from the measured slopes, the prior slopes and the prior depth.

    radius is a physical screening length, independent of raster resolution. The
    robust penalty is reweighted from the residual after each solve, rather than
    clamping the two slopes independently or integrating along a single path.
    """
    base = np.asarray(base, dtype=float)
    w = np.asarray(confidence, dtype=float)
    if (
        n.shape != (*base.shape, 3)
        or w.shape != base.shape
        or base.ndim != 2
        or min(base.shape) < 3
        or base.size > 400000
        or not np.all(np.isfinite(base))
        or not np.all(np.isfinite(n))
        or not np.isfinite(w).all()
        or w.min() < 0
        or w.max() > 1.000001
    ):
        raise ValueError("Invalid or oversized normal integration arrays")
    if not 0 < step <= 1e4 or not 0 < radius or smooth < 0 or robust <= 0 or not 1 <= passes <= 5:
        raise ValueError("Invalid normal integration settings")
    if np.count_nonzero(w > 0.1) < 9:
        raise ValueError("Too few reliable normals")
    p = -n[..., 0] / np.maximum(0.05, n[..., 2])
    q = n[..., 1] / np.maximum(0.05, n[..., 2])
    a = (p[:, 1:] + p[:, :-1]) * 0.5 * step - np.diff(base, axis=1)
    b = (q[1:] + q[:-1]) * 0.5 * step - np.diff(base, axis=0)
    left = np.minimum(w[:, 1:], w[:, :-1])
    above = np.minimum(w[1:], w[:-1])
    screen = (step / radius) ** 2 * (1 + 2 * (1 - w) ** 2)
    delta = np.zeros_like(base)
    history = []
    for iteration in range(passes):
        hx = left
        hy = above
        if iteration or passes > 1:
            # Large mutually inconsistent slopes have less leverage.
            cutoff = robust * step * (2 if iteration == 0 else 1)
            hx = left / np.sqrt(1 + ((a - np.diff(delta, axis=1)) / cutoff) ** 2)
            hy = above / np.sqrt(1 + ((b - np.diff(delta, axis=0)) / cutoff) ** 2)
        rhs = _adjoint(hx * a, hy * b, base.shape)
        delta, item = _pcg(hx + smooth, hy + smooth, screen, rhs, delta, max_iter, precision)
        history.append(item)
    return delta, history


def curl_error(n, trust):
    """Median cycle error in slope units. Low values are necessary, not sufficient."""
    nz = np.maximum(0.05, n[..., 2])
    p = -n[..., 0] / nz
    q = n[..., 1] / nz
    top = (p[:, :-1] + p[:, 1:]) * 0.5
    side = (q[:-1] + q[1:]) * 0.5
    curl = top[:-1] + side[:, 1:] - top[1:] - side[:, :-1]
    good = (
        (trust[:-1, :-1] > 0.15)
        & (trust[1:, :-1] > 0.15)
        & (trust[1:, 1:] > 0.15)
        & (trust[:-1, 1:] > 0.15)
    )
    if not np.any(good):
        raise ValueError("Insufficient adjacent samples in normal map")
    residual = np.abs(curl[good])
    return dict(
        cells=int(len(residual)), median=float(np.median(residual)), p90=float(np.percentile(residual, 90))
    )
