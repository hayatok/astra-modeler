# SPDX-License-Identifier: GPL-3.0-or-later
"""Longitudinal colour variation on swept sections in a shared paint layer."""

import numpy as np

from ..scene import array
from .geometry import bell, ramp
from .style import Look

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


def dry_brush(art, u, t, index, strength, shine):
    """Alternate tapered light and dark lines along the same UV grain."""
    rng = np.random.default_rng(227 + index)
    brush = np.zeros_like(t)
    for i in range(32):
        # Keep strands in loose families, with a short offset break.
        phase = rng.uniform(-1, 1)
        centre = (i + 0.27 * phase - 15.5) / 16
        wave = 0.075 * np.sin(3.3 * t + index + centre)
        strand = u - centre - wave - 0.09 * phase * (t - 0.5)
        offset = 0.51 + 0.25 * rng.uniform(-1, 1)
        weight = bell(t, offset, 0.17 + 0.44 * rng.random())
        stroke = bell(strand, 0, 0.009 + 0.014 * rng.random())
        brush += weight * stroke * (0.58 if i % 3 else -0.47)
        if i % 5 == 0:
            brush -= 0.34 * weight * bell(strand, 0.024, 0.015)
    # Narrow, broken light on the outer part of the bend.
    facet = t - 0.42 + 0.021 * np.sin(7.5 * u + index) + 0.027 * u
    teeth = (0.51 + 0.22 * np.sin(18 * u) + 0.27 * np.sin(67 * u + 3 * index)) ** 2
    light = bell(facet, 0, 0.03) * (0.12 + 1.62 * teeth) * bell(u, 0, 0.71)
    gain = np.clip(brush * 1.98 + 2.14 * light * shine, -0.74, 1.7)
    art[:] = np.clip(art * (1 + strength * gain[..., None]), 0, 1)


def apply(canvas, figure, objects, layer, size):
    settings = figure.cfg
    power = settings["finish"]["accents"] * settings["hair"]["rhythm"]
    look = Look(settings.get("style"))
    power *= look.blend(cel=0.055, ink=0.54, wash=0.72, jewel=1.24, control=look.texture)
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
        if figure.locks.layout.cut and name.endswith(("Root", "Curl")):
            continue
        labels.append(key)
        pigment = figure.frame.pieces[key].colors
        peak = np.maximum(peak, np.max(pigment, axis=0) * 1.045)
    if not labels:
        return
    peak = np.minimum(peak, 1)
    if look.cel or look.jewel:
        from ..character.geometry import rgb

        # Reserve enough headroom in all three channels for yellow rim
        # streaks on deep red hair. Keep the vertex multiplier in [0,1]
        # in both Cycles and glTF, even on sharply lit ridges.
        base = rgb(settings["palette"]["hair"])
        minimum = 0.089 if look.cel else 0.046
        limit = np.clip(base * 1.43 + minimum, 0.048, 1)
        peak = peak * (1 - look.amount) + look.amount * np.minimum(peak, limit)
    if look.wash and figure.locks.layout.cut:
        # Trade a little local contrast at the top of a reflection
        # for room to draw individual strokes with the shared atlas.
        peak = peak * (1 - 0.16 * look.wash * (1 if settings["hair"]["fringe"] == "straight" else 0.25))
    if look.ink:
        peak = peak * (1 - look.ink) + look.ink * np.full(3, 0.031)
    for i in range(N):
        cx = COLUMN + i * TILE_WIDTH
        canvas.paper[ROW : ROW + TILE_HEIGHT, cx : cx + TILE_WIDTH] = tile(
            i, settings["hair"]["shine"], power, peak
        )
        if look.amount:
            art = canvas.paper[ROW : ROW + TILE_HEIGHT, cx : cx + TILE_WIDTH]
            y, x = np.mgrid[0:TILE_HEIGHT, 0:TILE_WIDTH]
            t = (y - 6) / 172
            u = (x - TILE_WIDTH / 2) / 52
            if look.cel:
                cut = np.abs(t - 0.50 - 0.025 * u - 0.011 * np.sin(i + 11 * u))
                wedge = 0.072 + 0.042 * np.sin(8 * u + i * 3.5) + 0.029 * np.sin(16 * u + 0.3 * i)
                slash = ramp(cut - wedge, 0.004, -0.004) * ramp(abs(u), 0.86, 0.7)
                color = np.array([0.61, 0.237, 0.104])
                art[:] += (slash * look.cel * settings["hair"]["shine"] * look.hair_gloss)[
                    ..., None
                ] * color
            elif look.ink:
                # Fine white pen cuts travel along the bending locks.
                band = 0.0
                for j in range(14):
                    q = np.sin(7.8 * j + 3.46 * i)
                    axis = 0.113 * (j - 6.5) + 0.13 * np.sin(t * 5.2 + q) + q * 0.19 * t
                    band += bell(u, axis, 0.007 + 0.005 * (q + 0.9)) * bell(
                        t, 0.46 + q * 0.23, 0.20 + 0.08 * q
                    )
                band += (
                    0.74
                    * bell(t + u * 0.089, 0.34 + 0.1 * np.sin(i), 0.026)
                    * ramp(np.cos(93 * u + 17 * t), -0.1, 0.34)
                    * ramp(abs(u), 0.91, 0.48)
                )
                art[:] += (band * 1.55 * look.ink * power * look.hair_gloss * settings["hair"]["shine"])[
                    ..., None
                ]
            elif look.wash:
                rng = np.random.default_rng(103 + i)
                noise = 0.038 * rng.standard_normal(x.shape) + 0.052 * np.sin(
                    12 * u + np.cos(13 * t)
                ) * np.sin(16 * t + u)
                art[:] *= 1 + noise[..., None] * look.wash * power
                if figure.locks.layout.cut:
                    brush = 0.97 if settings["hair"]["fringe"] == "straight" else 0.29
                    dry_brush(
                        art, u, t, i, look.wash * power * brush, look.hair_gloss * settings["hair"]["shine"]
                    )
            else:
                strand = t - 0.019 * u - 0.009 * np.sin(11 * u + 3.3 * i)
                d = abs(strand - 0.49)
                crest = bell(d, 0, 0.011 + 0.034 * abs(np.sin(12 * u + 1.5 * i))) * ramp(abs(u), 0.94, 0.52)
                # Warm off-axis streaks with broken, narrower white cores.
                facet = np.abs(np.cos(21 * u + t * 4.51)) ** 6
                glare = bell(d, 0, 0.020) * (0.36 + 0.64 * facet) * bell(u, 0, 0.61)
                scale = look.jewel * power * look.hair_gloss * settings["hair"]["shine"]
                taper = ramp(abs(u), 0.93, 0.31)
                rel = bell(t, 0.705 + 0.12 * u + 0.022 * np.sin(i * 4), 0.015)
                art[:] += (rel * taper * scale * facet)[..., None] * np.array([0.51, 0.22, 0.15])
                art[:] += (crest * scale)[..., None] * np.array([0.71, 0.32, 0.16])
                art[:] += (glare * scale)[..., None] * np.array([0.55, 0.71, 0.89])
    for label in labels:
        name = label[5:]
        ix = sum((j + 3) * ord(c) for j, c in enumerate(name))
        mesh = objects[label].data
        if look.cel or look.jewel:
            attr = mesh.color_attributes["Astra.tint"]
            color = array(attr.data, "color", 4)
            color[:, :3] = np.minimum(color[:, :3], peak)
            attr.data.foreach_set("color", np.ascontiguousarray(color, dtype=np.float32).ravel())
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
        if look.cel or look.jewel:
            # Resolve the bright ribbon with UVs across the rest-space
            # clumps. It follows their motion and retains pointed breaks at
            # strand boundaries instead of relying on coarse vertex colours.
            dx, depth, row = figure.local[label].T
            center = 72 - 0.11 * dx + 3.8 * np.sin(0.08 * dx) + 1.5 * np.sin(ix)
            if look.jewel:
                center += 1.6 * np.sin(1.25 * ix) + 0.065 * abs(dx) + 1.41 * x * np.cos(ix + 3.4)
            height = np.clip(0.5 + (row - center) / 101 + ramp(depth, -31, -4) * 0.43, 0, 1)
            if figure.locks.layout.cut and figure.locks.layout.records[name]["zone"] == "crown":
                # Keep the hot band off the top while turning it into
                # the crest near the sides. The glint follows the head.
                carry = ramp(row, 42, 64) * ramp(abs(dx), 13, 38)
                height = np.clip(0.5 + (row - center) / 101 + 0.27 * carry * ramp(depth, -35, 13), 0, 1)
            layer_mix = look.cel + look.jewel
            v = v * (1 - layer_mix) + (ROW + 6 + 172 * height) * layer_mix
        if look.wash and figure.locks.layout.cut:
            dx, depth, row = figure.local[label].T
            centre = 71.3 - 0.05 * dx + 5.1 * np.sin(0.08 * abs(dx)) + 1.35 * np.sin(ix * 1.7)
            centre -= ramp(abs(dx), 14, 4) * 25
            shift = ramp(row, 94, 74) * ramp(depth, -5, -27)
            y = np.clip(0.42 + (row - centre) / 106, 0, 1)
            blend = look.wash * shift
            v = v * (1 - blend) + (ROW + 6 + 172 * y) * blend
        uv = np.column_stack((u / size, 1 - v / size))
        loop = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
        attr = mesh.uv_layers.new(name=layer)
        attr.data.foreach_set("uv", np.ascontiguousarray(uv[loop], dtype=np.float32).ravel())
        canvas.gain[label] = 1 / peak
