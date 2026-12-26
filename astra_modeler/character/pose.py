# SPDX-License-Identifier: GPL-3.0-or-later
"""Static head pose, before clothing clearance. The face moves as a rigid assembly."""

import math

import numpy as np

from ..projection import basis
from ..spec import vector
from .geometry import rotation


def angles(row):
    xyz = vector(row.get("outfit", {}).get("head_turn", [0, 0, 0]))
    if any(abs(v) > limit for v, limit in zip(xyz, [17, 15, 32])):
        raise ValueError("Head pitch, tilt and yaw must stay within 17, 15 and 32 degrees")
    return xyz


def pivot(row):
    return np.array([0.0, 0.021, 8.521 if row.get("part") == "figure" else -0.379])


def pose(g, row):
    xyz = angles(row)
    if not any(xyz):
        return
    center = pivot(row)
    mat = rotation(xyz)
    inverse = np.linalg.inv(g.basis)

    def move(pts, weight):
        q = (np.asarray(pts) - g.offset) @ inverse.T - center
        rotated = q @ mat.T
        if weight:
            # Turn the base of a draping lock with the scalp and let its tip lag behind.
            lo, hi = weight
            t = np.clip((q[..., 2:3] - lo) / (hi - lo), 0.0, 1.0)
            rotated = q + (rotated - q) * (t * t * (3 - 2 * t))
        return g.world(center + rotated)

    for key, piece in g.pieces.items():
        if key == "Shirt.Neck":
            weight = (-0.29, 0.06)
        elif key.startswith("Hair."):
            weight = (
                (-1.32, -0.048)
                if key.split(".")[-1].startswith(("Tendril", "Curl", "Loop", "Flyaway"))
                else None
            )
        elif key.startswith("Face."):
            weight = None
        else:
            continue
        piece.points = move(piece.points, weight)
        piece.pivot = move(piece.pivot, weight)
        for pin, owner in g.owners.items():
            if owner == key:
                g.pins[pin] = move(g.pins[pin], weight).tolist()


def symmetry(row, head=False):
    """The head's sagittal plane can be different from that of the body."""
    origin = np.array(row.get("origin", [0, 0, 0]))
    orient = rotation(row.get("rotate", [0, 0, 0]))
    if head and any(angles(row)):
        origin = origin + orient @ pivot(row) * row.get("scale", 1)
        orient = orient @ rotation(angles(row))
    direction = orient[:, 0]
    direction /= np.linalg.norm(direction)
    data = dict(plane=float(direction @ origin))
    if not np.array_equal(direction, [1, 0, 0]):
        data["normal"] = direction.tolist()
    return data


def views(row):
    """Inspect irises in face-relative views, even for an assembly with a global rotation."""
    out = ["front", dict(yaw=28), dict(yaw=-28)]
    if not any(row.get("rotate", [])) and not any(angles(row)):
        return out
    transform = rotation(row.get("rotate", [0, 0, 0])) @ rotation(angles(row))
    for i, key in enumerate(out):
        right, _, eye = basis(key) @ transform.T
        yaw = math.degrees(math.atan2(eye[0], -eye[1]))
        pitch = math.degrees(math.atan2(eye[2], np.linalg.norm(eye[:2])))
        x, z, _ = basis(dict(yaw=yaw, pitch=pitch))
        out[i] = dict(yaw=yaw, pitch=pitch, roll=math.degrees(math.atan2(z @ right, x @ right)))
    return out
