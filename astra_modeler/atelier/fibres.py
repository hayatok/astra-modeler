# SPDX-License-Identifier: GPL-3.0-or-later
"""Longitudinal colour variation on swept sections in a shared paint layer."""

import numpy as np

from ..scene import array
from .geometry import bell, ramp

TILE_WIDTH = 119
TILE_HEIGHT = 184
COLUMN, ROW = 391, 531
N = 5


def tile(index, shine, amount, base):
    y, x = np.mgrid[0:TILE_HEIGHT, 0:TILE_WIDTH]
    x = (x + 0.5 - TILE_WIDTH / 2) / 52
    t = (y + 0.5 - 6) / 172
    wave = 0.54 * np.sin(index * 2.1 + 0.62)
    drift = wave * np.sin(5 * t + 0.25) * 0.24
    u = x - drift
    lit = np.zeros_like(u)
    ink = np.zeros_like(u)
    # Draw a wedge with a subtle taper on the long axis of a clump.
    for j, (c, lean, sz, weight) in enumerate(
        [
            (-0.68, 0.31, 0.036, -0.57),
            (-0.58, 0.21, 0.096, 0.20),
            (-0.49, 0.11, 0.019, -0.48),
            (-0.32, -0.09, 0.034, 0.35),
            (-0.06, -0.18, 0.026, -0.29),
            (0.16, 0.03, 0.11, 0.19),
            (0.28, 0.18, 0.031, -0.41),
            (0.34, 0.24, 0.018, -0.37),
            (0.50, 0.16, 0.051, 0.25),
            (0.70, 0.065, 0.04, -0.21),
            (0.86, -0.11, 0.13, -0.53),
        ]
    ):
        k = np.sin(index * 1.28 + j * 2.4)
        width = sz * (0.55 + 0.45 * np.sin(5 * t + 1.37 * j)) + 0.005
        line = u - (c + (t - 0.46) * lean + 0.053 * k * np.sin(5 * t + j))
        stroke = bell(line, 0, width) * bell(t, 0.52 + 0.14 * k, 0.39)
        if weight < 0:
            ink -= weight * stroke
        else:
            lit += weight * stroke
    # Small groups of narrow reflections that angle across a broader edge.
    for j in (0, 1):
        phase = (0.347 if j == 0 else 0.74) + 0.078 * np.sin(index * 2.16 + j * 0.83)
        arc = phase + x * (0.067 if j == 0 else -0.043) + 0.025 * x * x
        at = t - arc
        bank = 0.32 * np.cos(1.53 * index - 0.55 + j * 2.21)
        v = u - bank
        facets = bell(at, 0, 0.028) * bell(v, 0, 0.43)
        for c, off, r in [
            (-0.21, -0.03, 0.029),
            (-0.12, 0.00, 0.063),
            (-0.026, 0.02, 0.035),
            (0.081, -0.014, 0.032),
            (0.24, 0.00, 0.038),
        ]:
            radius = np.abs(v - c - at * 0.43) / r + np.abs(at - off) / (0.015 + 0.64 * r)
            facets += 0.89 * ramp(radius, 1.4, 0.5)
        lit += facets * (0.58 if j == 0 else 0.39)
    edge = ramp(np.abs(x), 0.64, 0.977)
    ink += 0.22 * edge
    light = np.clip(lit, 0.0, 1) * shine * (1 - edge)
    gain = light[..., None] * np.array([0.71, 0.80, 0.94]) - np.clip(ink, 0, 0.8)[..., None] * [
        0.80,
        0.89,
        0.85,
    ]
    return np.clip(base * (1 + amount * gain), 0, 1)


def apply(canvas, figure, objects, layer, size):
    settings = figure.cfg
    power = settings["finish"]["accents"] * settings["hair"]["rhythm"]
    if not power:
        return
    # Reserve headroom for reflections without clipping pale hair when
    # exporting to the normalized COLOR_0 attribute. All locks share a
    # single multiplier and a single material.
    labels = []
    peak = np.full(3, 0.48)
    for name, record in figure.locks.layout.records.items():
        key = "Hair." + name
        if not record["detail"] or record["rank"] == "accent" or key not in figure.locks.stations:
            continue
        labels.append(key)
        pigment = figure.frame.pieces[key].colors
        peak = np.maximum(peak, np.max(pigment, axis=0) * 1.045)
    if not labels:
        return
    peak = np.minimum(peak, 1)
    for i in range(N):
        cx = COLUMN + i * TILE_WIDTH
        canvas.paper[ROW : ROW + TILE_HEIGHT, cx : cx + TILE_WIDTH] = tile(
            i, settings["hair"]["shine"], power, peak
        )
    for label in labels:
        name = label[5:]
        ix = sum((j + 3) * ord(c) for j, c in enumerate(name))
        mesh = objects[label].data
        t = figure.locks.stations[label]
        section = int(np.sum(t == t[0]))
        phi = np.arange(len(t)) * 2 * np.pi / section
        sign = 1 if ix // 3 % 2 == 1 else -1
        # Map by the transverse coordinate of each ring. Both sides of
        # the section use the same strokes and meet at the outer ridge.
        # The collapsed tip needs only one UV with no extra vertex seam.
        x = np.sin(phi) * sign
        u = COLUMN + (ix % N + 0.5) * TILE_WIDTH + 52 * x
        v = ROW + 6 + 172 * t + 8 * np.sin(ix * 2.07) * np.sin(t * np.pi)
        uv = np.column_stack((u / size, 1 - v / size))
        loop = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
        attr = mesh.uv_layers.new(name=layer)
        attr.data.foreach_set("uv", np.ascontiguousarray(uv[loop], dtype=np.float32).ravel())
        canvas.gain[label] = 1 / peak
