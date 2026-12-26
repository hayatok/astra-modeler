# SPDX-License-Identifier: GPL-3.0-or-later
"""Local biharmonic fairing for coherent smooth patches."""

import numpy as np

from .scene import array


def fair_patch(mesh, points, ids):
    """Minimize ||L (points + d)||² for free vertices, using the graph Laplacian.

    Only rows touching a free vertex affect the minimum. Include the outside
    one-ring as rows too, so that the solve considers the transition across
    the selection boundary. Solve the least squares normal equations with
    matrix-free preconditioned conjugate gradients. No SciPy dependency.
    """
    edges = array(mesh.edges, "vertices", 2, np.int32)
    src, dst = np.vstack((edges, edges[:, ::-1])).T
    deg = np.bincount(src, minlength=len(points))
    index = np.full(len(points), -1, np.int32)
    index[ids] = np.arange(len(ids))
    touches = index[dst] >= 0
    ring = np.unique(src[touches & (index[src] < 0)])
    if len(ring) < 3 or len(ids) < 3:
        raise ValueError("Fair needs a local brush patch with at least three fixed neighbors.")
    rows = np.concatenate((ids, ring))
    row_idx = np.full(len(points), -1, np.int32)
    row_idx[rows] = np.arange(len(rows))
    # Constant Laplacian of the unedited points, including fixed neighbors.
    use = row_idx[src] >= 0
    residual = np.zeros((len(rows), 3))
    np.add.at(residual, row_idx[src[use]], points[src[use]] - points[dst[use]])
    # B = L[rows, ids], sparse matrix represented by its nonzero entries.
    n = len(ids)
    i = np.r_[np.arange(n), row_idx[src[touches]]]
    j = np.r_[np.arange(n), index[dst[touches]]]
    val = np.r_[deg[ids], -np.ones(touches.sum())]
    inverse_diag = 1.0 / np.maximum(np.bincount(j, val * val, minlength=n), 1.0)

    def transpose(x):
        return np.bincount(j, val * x[i], minlength=n)

    def normal(x):
        return transpose(np.bincount(i, val * x[j], minlength=len(rows)))

    disp = np.zeros((n, 3))
    for axis in range(3):
        r = -transpose(residual[:, axis])
        p = r * inverse_diag
        rr = np.sum(r * p)
        tolerance = rr * 1.0e-12
        for _ in range(min(1200, n * 2)):
            if rr <= tolerance:
                break
            v = normal(p)
            divisor = np.sum(p * v)
            if divisor <= 0:
                break
            alpha = rr / divisor
            disp[:, axis] += alpha * p
            r -= alpha * v
            z = r * inverse_diag
            next_rr = np.sum(r * z)
            p = z + (next_rr / rr) * p
            rr = next_rr
    return disp
