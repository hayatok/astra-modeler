# SPDX-License-Identifier: GPL-3.0-or-later
"""Small settings with real thickness, facet normals and open metal hoops."""

import numpy as np

from .geometry import angles, stack


def hoop(g, key, center, rx, rz, wire, role="gold", tilt=0):
    a = angles(32)
    path = np.asarray(center) + stack(rx * np.cos(a), tilt * np.cos(a), rz * np.sin(a))
    g.cord(key, role, path, wire, steps=1, n=g.q(8, 12), closed=True)


def star(g, key, center, size, rotate=0, basis=None):
    a = np.pi / 2 + angles(10) + np.radians(rotate)
    radius = np.resize([1, 0.47], 10)
    pts = stack(np.cos(a) * radius, np.zeros(10), np.sin(a) * radius)
    # Narrow bevel, darkened outer wall, and high center give each ray two flat facets.
    front = pts * 0.92 + [0, -0.132, 0]
    rim = pts + [0, -0.057, 0]
    rear = pts * 0.956 + [0, 0.119, 0]
    vertices = np.concatenate((front, rim, rear, [[0, -0.468, 0], [0, 0.13, 0]])) * size
    faces = []
    for i in range(10):
        j = (i + 1) % 10
        faces.extend(
            ((30, i, j), (j, i, 10 + i, 10 + j), (10 + j, 10 + i, 20 + i, 20 + j), (31, 20 + j, 20 + i))
        )
    gold = g.color("gold")
    accents = np.array([0.08, 0.03, 0.09, 0.01, 0.12, 0.04, 0.16, 0.01, 0.07, 0.02])[:, None]
    tint = np.concatenate(
        (
            gold + (1 - gold) * accents,
            np.tile(gold, (10, 1)),
            np.tile(gold * 0.59, (10, 1)),
            [gold + 0.36 * (1 - gold), gold * 0.6],
        )
    )
    if basis is not None:
        vertices = vertices @ np.asarray(basis).T
    g.mesh(key, "gold", vertices + center, faces, colors=tint, smooth=False, pivot=center)


def earring(g):
    g = g.child("Drop", at=[0.021, -0.053, -0.089])
    hoop(g, "Hoop", [0, 0, 0.002], 0.009, 0.031, 0.006, tilt=0.016)
    g.oval("Bead", "gold", [0, 0, -0.034], [0.012, 0.012, 0.012], n=16)
    a = angles(36)
    path = stack(0.024 * np.cos(a) * (1 - 0.40 * np.sin(a)), 0, -0.091 + 0.051 * np.sin(a))
    g.cord("Rim", "gold", path, 0.0036, steps=1, closed=True)
    g.profile(
        "Jewel",
        "gem",
        [
            (-0.140, 0, 0, 0),
            (-0.134, 0.017, 0.010, 0),
            (-0.114, 0.025, 0.017, 0),
            (-0.081, 0.021, 0.012, 0),
            (-0.043, 0, 0, 0),
        ],
        n=18,
        steps=3,
        colors=lambda p: g.color("gem") * (1.1 + 0.44 * np.cos((p[:, 2] + 0.121) * 51))[:, None],
    )
    g.oval("Spark", "glint", [-0.007, -0.014, -0.10], [0.0022, 0.002, 0.007], rotate=[5, 6, 0], n=10)
    g.pin("Gem", [0, 0, -0.091], "Jewel")
