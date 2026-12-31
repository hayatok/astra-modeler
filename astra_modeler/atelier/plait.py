# SPDX-License-Identifier: GPL-3.0-or-later
"""Plait an authored ribbon in its moving cross-section, including a sweep over the crown."""

import numpy as np

from ..character.geometry import angles, mix
from .geometry import bell, unit
from .hair import distribute
from .locks import swept_section


def bundle(rec, volume, studio=False):
    """Advance three centres on the two lobes of a figure eight.

    The outer section turns with the master curve. Using the tangent of
    each child would pinch its volume at every other crossing, particularly
    on a circular braid.
    """
    count = rec["weave"]
    t = np.linspace(0, 1, 1 + max(len(rec["path"]) * 3, count * (16 if studio else 12)))
    p = distribute(rec["path"], t)
    center = p[:, :3]
    tangent = unit(np.gradient(center, axis=0))
    side = unit(np.cross(tangent, rec["facing"]))
    for j, normal in enumerate(tangent):
        axis = side[j - 1] if j else np.eye(3)[np.argmin(abs(normal))]
        prev = unit(axis - normal * (axis @ normal))
        if np.linalg.norm(side[j]) < 0.1:
            side[j] = prev
        if j and side[j] @ prev < 0:
            side[j] *= -1
        if j:
            side[j] = unit(0.7 * prev + 0.3 * side[j])
    depth = unit(np.cross(side, tangent))
    spin = np.radians(rec["turn"]) * (t[:, None] - 0.5)
    u, v = swept_section(
        center,
        (side * np.cos(spin) + depth * np.sin(spin)) * p[:, 3, None] * volume,
        (depth * np.cos(spin) - side * np.sin(spin)) * p[:, 4, None] * (0.55 + 0.45 * volume),
    )
    tracks = []
    for j in range(3):
        phase = 2 * np.pi / 3 * (count * t[:, None] + j)
        across = np.sin(phase)
        over = np.sin(2 * phase)
        path = center + u * 0.545 * across + v * 0.427 * over
        tracks.append((path, u * (0.57 - 0.059 * across**2), v * (0.61 - 0.056 * over**2), phase))
    return center, tracks


def weave(locks, key, record):
    g = locks.g
    center, tracks = bundle(record, locks.cfg["volume"], g.quality == "studio")
    locks.clumps[key] = center
    locks.paths[key] = np.asarray(record["path"]).tolist()
    a = angles(g.q(14, 20))[None, :]
    sn, cs = np.sin(a), np.cos(a)
    for j, (path, u, v, phase) in enumerate(tracks):
        # A shadow rim and tapered marks turn with each interleaved lobe.
        ridge = 0.32 * np.cos(phase)
        band = 1 - 0.075 * bell(sn, ridge - 0.28, 0.15)
        points = path[:, None, :] + u[:, None, :] * sn[..., None] + v[:, None, :] * (cs * band)[..., None]
        tone = record["palette"] * (1, 0.84, 0.94)[j]
        face = mix(g.color("shadow"), g.color("hair"), tone * (1 - 0.72 * abs(sn) ** 3))
        face = face * (0.91 + 0.19 * np.sin(phase * 2) * cs)[..., None]
        shine = bell(sn, ridge, 0.29) * (0.35 + 0.65 * np.sin(phase + 0.5) ** 2)
        color = mix(face, g.color("sheen"), 0.41 * locks.cfg["shine"] * shine)
        name = key if not j else key + ".Plait" + str(j)
        piece = g.rings(name, "hair", points, colors=color, pivot=center[0])
        locks.track(piece, np.linspace(0, 1, len(center)))
