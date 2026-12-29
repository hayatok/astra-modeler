# SPDX-License-Identifier: GPL-3.0-or-later


import numpy as np


def array(seq, field, count=1, dtype=np.float32):
    result = np.empty(len(seq) * count, dtype=dtype)
    seq.foreach_get(field, result)
    return result.reshape((-1, count)) if count != 1 else result


def local_vertices(mesh):
    return array(mesh.vertices, "co", 3)


def transform(pts, matrix):
    matrix = np.asarray(matrix, dtype=float)
    return pts @ matrix[:3, :3].T + matrix[:3, 3]


def unit(vec):
    return vec / np.maximum(np.linalg.norm(vec, axis=-1, keepdims=True), 1e-16)
