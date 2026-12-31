# SPDX-License-Identifier: GPL-3.0-or-later
"""Gathered fabric, open bow loops and rolled tails with independent silhouettes."""

import numpy as np

from ..character.geometry import angles, stack
from ..forms import _dense
from .geometry import ramp, ribbon, stroke
from .tailor import badge


def bow(g, role, wide=1.0, drop=1.0, edged=False):
    # An open silk loop has separate exterior and interior walls, connected
    # along both lips. The free ends twist around the knot.
    for s, label in ((1, "L"), (-1, "R")):
        f = g.child(label, scale=[s, 1, 1])
        v = np.linspace(0, 1, g.q(12, 19))[:, None]
        a = angles(g.q(20, 32))[None, :]
        w = (5.1 + 14.6 * np.sin(1.73 * v)) * drop
        x = 3 + 39 * wide * v + v * (3.2 * np.cos(a) ** 2 - 0.8 * np.sin(a))
        droop = (2.5 + s + 1.7 * np.sin(np.pi * v)) if edged else 15 - 5 * s
        z = 1 + droop * v**1.35
        y = -11 * v**1.5 + 1.35 * np.cos(2 * a - 0.58) * np.sin(v * 3)
        # The second lip folds back against the first towards the outside.
        # A thin dark slot is still visible from a grazing angle.
        if edged:
            y += 7.8 * v * v
            z += 3.5 * np.sin(np.pi * v)
        depth = 3.7 + 3.4 * np.sin(np.pi * v) - 0.9 * v
        grid = stack(x, y - depth * np.cos(a), z + w * np.sin(a))
        inner = stack(x - 0.63 * v, y - (depth - 1.48) * np.cos(a), z + (w - 1.65) * np.sin(a))
        fold = 0.79 + 0.21 * np.cos(a) + 0.16 * v - 0.19 * (1 - v) * np.cos(3 * a)
        tint = g.color(role) * fold[..., None]
        f.rings(
            "Loop",
            role,
            np.concatenate([grid, inner[::-1]]),
            closed=True,
            colors=np.concatenate([tint, 0.42 * tint[::-1]]),
        )
        stroke(f, "Turn", role, grid[-1], 0.33, closed=True)
        if edged:
            stroke(f, "Gold", "gold", grid[:, -1, :] + [0, -0.71, 0], 0.65)
            stroke(f, "Piping", "gold", grid[:, len(a[0]) // 4] + [0.0, 0.0, 0.3], 1.0)
            stroke(f, "Stripe", "gold", grid[:, len(a[0]) // 4 - 1] + [0.0, -0.59, -0.45], 0.85)
    g.oval("Knot", role, [0, -3, 0], [9.6, 10, 11.3], n=16, power=0.82)
    a = angles(20)
    if edged:
        for i in (-1, 1):
            stroke(
                g,
                "Gold" + str(i),
                "gold",
                stack(i * 1.7, -3 - 10.2 * np.cos(a), 11.1 * np.sin(a)),
                1.83,
                closed=True,
            )
    for s in (-1, 1):
        stroke(
            g, "Tuck" + str(s), role, stack(s * 5.4, -3 - 9 * np.cos(a), 9.6 * np.sin(a)), 1.3, closed=True
        )


def streamer(g, name, path, finish, role="enamel", stars=True):
    # Rows are centre, half-width, turn around vertical, end slope.
    base = _dense(path, g.q(4, 7), monotone=False)
    x, y, t, w, rot, pitch = base.T[:, :, None]
    u = np.linspace(-1, 1, g.q(9, 13))[None, :]
    s = np.linspace(0, 1, len(x))[:, None]
    a = np.deg2rad(rot)
    depth = (np.sin(5.7 * u + s * 4.8) + 0.27 * np.sin(10.2 * u - s * 3.2)) * (2.4 - 1.1 * s)
    across = w * u
    v = t + pitch * u
    pos = stack(x + np.cos(a) * across - np.sin(a) * depth, y + np.sin(a) * across + np.cos(a) * depth, v)
    norm = stack(-np.sin(a), np.cos(a), 0)
    col = g.color(role) * (0.82 + 0.12 * np.sin(4 * u + s * 5) + 0.13 * s)[..., None]
    ribbon(g, name, role, pos, pos + norm * 2.15, col)
    if finish:
        direction = pos[-2] - pos[-1]
        length = np.linalg.norm(direction, axis=1, keepdims=True)
        band = pos[-1] + np.linspace(6.0, 1.7, 3)[:, None, None] * direction / np.maximum(length, 1)
        ribbon(g, name + ".Edge", "gold", band - 1.04 * norm[-1], band + 0.35 * norm[-1])
    if stars:
        at = pos[-3, len(u[0]) // 2] - 0.75 * norm[-3, 0]
        badge(g, name + ".Star", at, 9.3, 4, 0.41, turn=float(rot[-3, 0]), rot=-9.0)


def _wrap_pleats(band, radial, folds, skirt, sign):
    """Fit the folded sash to the generated skirt at each station of its sloping hem."""
    height = band[..., 2]
    radius = (band * radial).sum(axis=-1)
    # Take the outer support along each direction. Sampling the nearest
    # pleat can seat the sash inside a valley, exposing both adjacent ridges.
    support = np.full_like(height, -np.inf)
    for column in skirt.transpose(1, 0, 2):
        x, y, z = column.T
        projection = sign * radial[..., 0] * np.interp(height, z, x)
        projection += radial[..., 1] * np.interp(height, z, y)
        support = np.maximum(support, projection)

    # Start blending just above the top edge. Leave a shallower version
    # of the folds where the cloth is pressed against the waistband.
    fit = ramp(height, skirt[0, 0, 2] - 11, skirt[0, 0, 2])
    shortfall = support + 2.55 + 0.31 * folds - radius
    lift = 0.5 * (shortfall + np.hypot(shortfall, 0.8)) * fit
    thickness = 4.1 + fit * (np.clip(radius + lift - support - 0.75, 0.75, 4.1) - 4.1)
    return lift[..., None] * radial, thickness[..., None]


def sash(g, opts, skirt):
    sign = 1 if opts["sash"] == "left" else -1
    g = g.child("Sash", scale=[sign, 1, 1])
    a = angles(56)[None, :]
    u = np.linspace(0, 1, 11)[:, None]
    front = np.cos(a)
    right = np.sin(a)
    v = 341 + 28 * u - 6 * np.sin(a - 0.81) * np.cos(u * 1.6) + 1.1 * np.sin(a * 3 + u * 1.8)
    folds = 2.6 * np.sin(9.2 * u + 1.7 * right) + 1.35 * np.sin(16 * u + 1.9 * front + right * 1.3)
    radial = stack(right, -front, 0)
    band = stack((55 + 11 * u) * right, -3 - (44 + 9 * u) * front, v)
    band += radial * folds[..., None]
    lift, thickness = _wrap_pleats(band, radial, folds, skirt, sign)
    band += lift
    color = g.color("enamel") * (0.85 + 0.069 * folds)[..., None]
    g.rings(
        "Silk",
        "enamel",
        np.concatenate([band, (band - thickness * radial)[::-1]]),
        colors=np.concatenate([color, color[::-1] * 0.66]),
        closed=True,
    )
    for i in [0, -1]:
        stroke(g, "Hem" + str(i), "dark", band[i], 0.91, closed=True)
    clasp = stack([-23, -29, -35], [-43.5, -47, -49], [334, 352, 367])
    # Keep the fasteners on the same patch of fabric as before the fit.
    for point in clasp:
        distances = np.linalg.norm(band - lift - point, axis=-1)
        point += lift[np.unravel_index(distances.argmin(), distances.shape)]
    stroke(g, "Clasp", "jacket", clasp, 6.8, depth=3.0, axis=[1, 0, 0], steps=3, n=8)
    for i, p in enumerate(clasp):
        g.oval("Bead" + str(i), "gold", p - [0, 3.0, 0], [3.2, 2.7, 4.0], n=10)
    f = g.child("Bow", at=[45, -41, 354], rotate=[7, 8, 22])
    bow(f, "enamel", wide=0.88, drop=1.03)
    # Place fabric outside of the skirt hem; both ends are separate strips.
    length = opts["length"]
    extra = (length - 1.0) * 115
    expand = (opts["flare"] - 1.0) * 45
    streamer(
        g,
        "Outer",
        [
            [48, -48, 356, 8, 43, 0],
            [61, -66, 391, 14, 34, -4],
            [80 + expand, -93, 444 + extra * 0.77, 22, 45, -8],
            [89 + expand, -95, 498 + extra, 24, 50, -16],
            [99 + expand, -76, 542 + extra, 21, 65, 9],
            [109 + expand, -58, 594 + extra, 23, 49, -21],
        ],
        True,
    )
    streamer(
        g,
        "Inner",
        [
            [44, -41, 354, 8, 21, 0],
            [57, -67, 393, 15, 17, -6],
            [66, -104, 435 + extra * 0.6, 22, 25, -6],
            [73, -110, 482 + extra, 22, 19, -10],
            [88, -99, 511 + extra, 22, 33, -15],
        ],
        True,
    )
