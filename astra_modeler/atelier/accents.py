# SPDX-License-Identifier: GPL-3.0-or-later
"""An editable local paint layer on the skin, forehead, eyes and bodice.

A few sharply tapered shadows explain the joints better than adding
thousands of vertices. Project once from the original cage, before any
posture, sculpt, proportion changes or animation. The arms share a chart,
as do the legs. Each iris has its own chart. Other surfaces keep their original vertex paint.
"""

import bpy
import numpy as np

from ..character.geometry import rgb
from ..scene import array
from . import fibres, iris
from .style import Look

SIZE = 1024
LAYER = "Astra.accents"
NAME = "Astra • Brush"
CHARTS = ("Body.Skin", "Uniform.Top", "Face.Head")
LIPS = ("Face.Lip.Cupid", "Face.Lip.Vermilion")
TARGETS = (*CHARTS, *iris.CHARTS, *LIPS)
# Atlas origin in pixels, magnification and first design row.
# Patches have margin for bilinear filtering. The default neutral sample for
# limbs is separate from the ink. Hand charts are only needed for painted hands.
ARM = (7, 16, 2.46, 167)
LEG = (-3, 605, 1.60, 489)
TOP = (627, 18, 2.51, 176)
BACK = (333, 12, 1.36, 171)
HEAD = (628, 746, 4.0, 82)
HIP_FRONT = (255, 564, 1.48, 363)
HIP_BACK = (255, 799, 1.48, 369)
HAND = (664, 729, 2, 398)
NECK = (406, 32, 1.18, 130)
BOXES = {
    ARM: (3, 24, 224, 553),
    LEG: (2, 565, 136, 1019),
    HIP_FRONT: (138, 555, 376, 770),
    HIP_BACK: (138, 782, 376, 1019),
    TOP: (438, 4, 815, 525),
    BACK: (230, 4, 435, 525),
    HEAD: (382, 721, 873, 1019),
    NECK: (380, 5, 434, 116),
    HAND: (883, 722, 1019, 975),
}
WHITE = (0.965, 0.972)
SKIN = (0.086, 0.017)


def project(points, chart):
    x, y, s, start = chart
    pts = np.asarray(points)
    result = pts * s + [x, y - s * start]
    if chart == ARM:
        # Pack along the slant from shoulder to wrist. The shear is affine,
        # so interpolating the UVs still places a mark at its design position.
        result[..., 0] -= 0.29 * (pts[..., 1] - 200) * s
    return result


def regions(piece, style, center):
    """Same unwarped face selections for mapping, SVG guides and testing."""
    x, y, t = center.T
    if piece == "Body.Skin":
        near_arm = abs(x) > np.maximum(10, 0.29 * (t - 200) + 9)
        yield ARM, (t > 178) & (t < 376) & (y < 1) & near_arm
        if style in ("sport", "training", "shorts"):
            inside = (t > 375) & (t < 478) & (abs(x) < 74)
            yield HIP_FRONT, inside & (y < -12)
            yield HIP_BACK, inside & (y > 13)
        # Fingertips and thighs share some rows. They must never share UVs.
        yield LEG, (t > 502) & (t < 722) & (y < -8) & (abs(x) < 106)
        yield HAND, (t > 406) & (t < 550) & (abs(x) > 111)
    elif piece == "Face.Head":
        yield HEAD, (y < -3) & (t > 80) & (t < 147)
    elif piece == "Uniform.Top":
        yield TOP, y < -12
        yield BACK, y > 10


def polygons(mesh, local):
    ids = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
    size = array(mesh.polygons, "loop_total", 1, np.int32).ravel()
    center = np.add.reduceat(local[ids], np.cumsum(size) - size, axis=0) / size[:, None]
    return ids, size, center


def uv_layer(obj, local, style, *, extra=()):
    """Select faces in the unwarped coordinates, including the backs of all seams."""
    mesh = obj.data
    ids, size, center = polygons(mesh, local)
    key = obj["astra_piece"]
    uv = np.tile(SKIN if key == "Body.Skin" else WHITE, (len(ids), 1))
    areas = list(regions(key, style, center))
    if NECK in extra and key == "Body.Skin":
        x, y, t = center.T
        areas.append((NECK, (abs(x) < 18) & (y < 5) & (t < 182)))
    for chart, selection in areas:
        if chart in (HAND, BACK) and chart not in extra:
            continue
        selected = np.repeat(selection, size)
        xy = local[ids[selected]][:, [0, 2]]
        if chart in (ARM, LEG, HAND):
            xy[:, 0] = abs(xy[:, 0])
        px = project(xy, chart)
        box = BOXES[chart]
        if (px < box[:2]).any() or (px > box[2:]).any():
            raise ValueError(f"UVs outside the reserved {key} patch {chart} at {px.min(0)}, {px.max(0)}")
        uv[selected] = px / SIZE
    uv[:, 1] = 1 - uv[:, 1]
    attr = mesh.uv_layers.new(name=LAYER)
    attr.data.foreach_set("uv", np.ascontiguousarray(uv, dtype=np.float32).ravel())


class Canvas:
    """Tapered connected brush marks in design units, with a soft one-texel edge."""

    def __init__(self, cfg):
        tone = cfg["body"]["definition"]
        self.power = (0.30 + 0.70 * tone) * cfg["finish"]["accents"]
        self.neutral = np.clip(rgb(cfg["palette"]["skin"]) * 1.055, [0.88, 0.75, 0.699], 1.0)
        self.paper = np.ones((SIZE, SIZE, 3), dtype=np.float32)
        self.paper[:, :378] = self.neutral
        self.paper[:538, 227:378] = 1.0
        self.gain = {"Body.Skin": 1 / self.neutral, "Uniform.Top": np.ones(3), "Face.Head": np.ones(3)}

    def stroke(self, chart, ink, opacity, knots):
        line = np.asarray(knots, dtype=float)
        p = project(line[:, :2], chart)
        radius = line[:, 2] * chart[2]
        lo = np.floor((p - radius[:, None]).min(axis=0) - 1).astype(int)
        hi = np.ceil((p + radius[:, None]).max(axis=0) + 1).astype(int)
        if (lo < 0).any() or (hi > SIZE).any():
            raise ValueError("Brush out of bounds")
        x, y = lo
        i, j = hi
        field = self.paper[y:j, x:i]
        samples = np.mgrid[y:j, x:i][::-1].transpose(1, 2, 0) + 0.5
        mask = np.zeros(field.shape[:2])
        for k, (a, b) in enumerate(zip(p, p[1:])):
            u = np.clip(((samples - a) @ (b - a)) / np.sum((b - a) ** 2), 0, 1)
            delta = np.linalg.norm(samples - a - u[..., None] * (b - a), axis=2)
            size = radius[k] + (radius[k + 1] - radius[k]) * u
            mask = np.maximum(mask, np.clip(0.48 + size - delta, 0, 1))
        field[:] += opacity * mask[..., None] * (np.asarray(ink) - field)

    def bridge(self, cfg):
        # A tapered, editable plane beside the bridge. The direction
        # follows the design light, like the other rest-pose accents.
        from .geometry import ramp

        face = cfg["face"]
        tint = face["nose_bridge"]
        direction = 1 if cfg["light"][0] < 0 else -1
        strength = (0.08 + 0.20 * ramp(tint, 0.65, 1.55)) * cfg["finish"]["shadow"]
        tip = 131.8 + face["nose_level"]
        shoulder = tip - 3.8
        r = 1.12 * tint
        look = Look(cfg.get("style"))
        strength *= look.blend(cel=0, ink=0, wash=0.36, jewel=1.45, control=look.bridge_ink)
        self.stroke(
            HEAD,
            (0.54, 0.22, 0.20),
            strength,
            [
                (direction * 0.45, tip - 9.8 * tint, 0.0),
                (direction * r, shoulder - 1.6, r * 0.73),
                (direction * 1.68 * r, shoulder, r * 1.24),
                (direction * 0.13, tip + 0.76, 0.0),
            ],
        )

    def lip_charts(self, objects, cfg, look):
        """Use the two free strips under the neck patch. UVs follow shape keys."""
        from .geometry import bell, ramp

        strength = cfg["finish"]["accents"] * cfg["face"]["lip_tint"] * look.amount
        strength *= min(1.0, look.lip_colour) * look.texture
        if not strength or look.cel:
            return
        for i, key in enumerate(LIPS):
            # The stable six stations across each closed lip ribbon map
            # to 41 texels. Start and end both leave a two-texel margin.
            mesh = objects[key].data
            count = len(mesh.vertices) // 12
            if len(mesh.vertices) != 12 * count:
                raise ValueError("Unexpected lip ribbon topology")
            x0 = 386
            y0 = 128 + 196 * i
            q, u = np.mgrid[0:47, 0:190]
            q = (q - 3) / 40.0
            x = (u - 3) / 91.5 - 1
            fringe = ramp(abs(x), 0.96, 0.59) * ramp(q, 1, 0.55)
            if look.ink:
                # Several alternating groups, without painting the open
                # mouth cavity, teeth or tongue.
                grain = 2.3 * np.sin(x * 9 + q)
                lead = x * (55 if i else 74) + (11 if i else -8) * q + grain
                strokes = ramp(np.cos(lead), -0.08, 0.85)
                shading = (0.53 if i else 0.97) * strokes * fringe
                shading *= 0.82 + 0.18 * np.cos(17 * x + q)
            else:
                glint = bell(q, 0.41, 0.13) * bell(x, -0.12, 0.49)
                shading = (0.36 if i else 0.79) * fringe
                shading *= 0.69 + 0.27 * np.cos(x * 6 + 2 * q) - 0.37 * glint
            self.paper[y0 : y0 + 190, x0 : x0 + 47] *= 1 - np.minimum(0.90, shading.T * strength)[
                ..., None
            ] * (np.ones(3) if look.ink else np.array([0.04, 0.21, 0.32]))
            self.gain[key] = np.ones(3)
            uv = np.column_stack(
                [
                    x0 + 3.5 + 40.0 * np.tile(np.linspace(0, 1, 6), count),
                    y0 + 3.5 + 183 * np.repeat(np.linspace(0, 1, count), 6),
                ]
            )
            uv = np.tile(uv, (2, 1)) / SIZE
            uv[:, 1] = 1 - uv[:, 1]
            ids = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
            attr = mesh.uv_layers.new(name=LAYER)
            attr.data.foreach_set("uv", np.ascontiguousarray(uv[ids], dtype=np.float32).ravel())

    def collar(self, cfg, look):
        # A small reserved strip between the existing torso and back charts.
        # Keep the shadow in neck space, softening it before the lateral seam.
        from .geometry import ramp

        left, top, right, bottom = BOXES[NECK]
        y, x = np.mgrid[top:bottom, left:right] + 0.5
        y = (y - NECK[1]) / NECK[2] + NECK[3]
        x = (x - NECK[0]) / NECK[2]
        shift = np.clip(-cfg["light"][0] * 13, -9, 9)
        border = 175 + cfg["face"]["chin_length"] - 0.83 * abs(x - shift)
        transition = 0.5 if look.cel else 7 if look.wash else 3.7
        shadow = ramp(y - border, transition, -transition) * ramp(abs(x), 17.0, 13.7) * ramp(y, 182, 177)
        if look.ink:
            pattern = np.cos(2.68 * y + 1.63 * abs(x))
            shadow *= (0.54 + 0.51 * pattern) * look.texture
            shadow = np.clip(shadow, 0, 1)
        depth = look.blend(start=0, cel=1.0, wash=0.51, jewel=1.14, ink=1.0)
        amt = min(1.24, depth * cfg["finish"]["shadow"] * 1.3) * cfg["finish"]["accents"]
        tint = np.array([0.78, 0.78, 0.78] if look.ink else [0.55, 0.78, 0.77])
        self.paper[top:bottom, left:right] = self.neutral * (1 - amt * tint * shadow[..., None])

    def details(self, cfg, look):
        from .geometry import bell, ramp

        face = cfg["face"]
        tip = 131.8 + face["nose_level"]
        pigment = cfg["finish"]["accents"]
        power = min(1.0, look.amount * look.bridge_ink * pigment)

        def line(color, strength, *knots):
            self.stroke(HEAD, color, strength * power, [(x, tip + z, r) for x, z, r in knots])

        if look.ink:
            # Leave the highlight as paper. Small, separately curved pen
            # strokes define the opposite plane and both nostrils.
            for i in range(12):
                z = -0.77 * i - 1.5
                h = 3.0 - i * 0.203
                line(
                    (0.01, 0.01, 0.01),
                    0.93,
                    (0.16, z, 0.04),
                    (0.16 + h * 0.53, z - 0.49, 0.150),
                    (0.16 + h, z - 1.25, 0.035),
                )
            for sign in (-1, 1):
                line(
                    (0.01, 0.01, 0.01),
                    1.0,
                    (0.97 * sign, 0.14, 0),
                    (1.65 * sign, -0.45, 0.19),
                    (2.29 * sign, -0.65, 0.22),
                    (3.0 * sign, -0.52, 0),
                )
            line((0.04, 0.04, 0.04), 0.8, (0.48, 0.46, 0), (0.76, -0.77, 0.138), (1.93, -2.43, 0))
        if look.cel or look.jewel or look.wash:
            # Flat triangular or soft grainy plane. Rasterized in the existing
            # head chart, so it wraps the modeled nose when the head turns.
            left, top, right, bottom = BOXES[HEAD]
            plane = self.paper[top:bottom, left:right]
            y, x = np.mgrid[top:bottom, left:right] + 0.5
            x = (x - HEAD[0]) / HEAD[2]
            y = (y - HEAD[1]) / HEAD[2] + HEAD[3]
            row = y - tip
            if look.cel:
                h = min(1, look.bridge_ink)
                v = row / max(0.31, h**0.61)
                border = np.interp(v, [-13, -2.1, 1.92], [-1.21, -5.5, -0.24]) * h
                end = np.interp(v, [-13, -5, -2.0, 1.92], [-1.16, -0.87, -1.32, -0.24]) * h
                mask = (
                    ramp(x - border, -0.14, 0.14)
                    * ramp(x - end, 0.14, -0.14)
                    * ramp(v, -13.1, -12.8)
                    * ramp(v, 2.04, 1.82)
                )
                plane[:] *= 1 - mask[..., None] * power * np.array([0.59, 0.78, 0.77])
            if look.jewel or look.wash:
                # Soft root shadow at the upper lid. Do not draw another
                # static eyelid on the head. A cheek-coloured falloff
                # stays behind the moving feature while the eye closes.
                eye = 19.5 * face["spacing"]
                span = 10.95 * face["eyes"]
                lateral = (abs(x) - eye) / span
                lid = 118 + face["eye_level"] - 11.68 * face["opening"] * face["lid_balance"]
                wing = bell(lateral, 0.68, 0.56) * bell(y, lid - 0.5, 4.82)
                under = bell(lateral, 0.21, 1.21) * bell(y, lid + 3.52, 5.38)
                eye_shadow = (0.39 * wing + 0.41 * under) * pigment * look.amount
                plane[:] *= 1 - eye_shadow[..., None] * np.array([0.29, 0.72, 0.66])
            if look.wash:
                # Low-frequency pools with short fibres. Limit grain to the
                # front of the head; no new UV island and no screen noise.
                rng = np.random.default_rng(1723)
                fibre = rng.standard_normal(x.shape)
                flow = np.sin(x * 0.7 + np.cos(y * 0.94)) * np.cos(y * 0.48 + np.sin(x * 0.23))
                bleed = np.cos(1.6 * x + 0.48 * y + np.sin(0.73 * y)) * np.sin(0.61 * y + np.sin(0.45 * x))
                weight = ramp(abs(x), 38, 26) * ramp(y, 86, 108) * ramp(y, 146, 141)
                grain = np.clip(0.031 + 0.041 * fibre + 0.036 * flow + 0.031 * bleed, 0, 0.147)
                plane[:] *= 1 - (weight * grain * look.texture * pigment * look.wash)[..., None] * np.array(
                    [0.35, 0.91, 1.0]
                )
                # Reserve a crisp wedge for the cel treatment. Let the wash
                # pool softly along the bridge and break before the nostrils.
                shade = 1 if cfg["light"][0] < 0 else -1
                bridge = bell(x, 1.35 * shade, 1.74) * bell(row, -4.6, 6.1)
                base = bell(x, 0.42 * shade, 2.70) * bell(row, 0.57, 1.39)
                tint = (0.62 * bridge + base) * (1 + 0.07 * bleed * look.texture)
                plane[:] *= 1 - tint[..., None] * power * np.array([0.11, 0.30, 0.27])
                for sign in (-1, 1):
                    line(
                        (0.22, 0.063, 0.12),
                        0.74,
                        (0.73 * sign, 1.26, 0.01),
                        (1.45 * sign, 0.43, 0.115),
                        (2.09 * sign, 0.32, 0.14),
                        (2.74 * sign, 0.55, 0.01),
                    )
            if look.jewel:
                depth = bell(x, -1.36, 2.94) * bell(row, -2.3, 3.24)
                plane[:] *= 1 - depth[..., None] * power * np.array([0.21, 0.55, 0.55])
                line(
                    (0.24, 0.03, 0.03), 0.74, (0.26, 1.92, 0.0), (-0.15, -1.82, 0.24), (-0.40, -4.32, 0.03)
                )
                line(
                    (0.42, 0.11, 0.06),
                    0.65,
                    (-0.24, -2.47, 0.10),
                    (-0.63, -5.31, 0.197),
                    (-0.91, -12.35, 0.0),
                )
                for sign in (-1, 1):
                    line(
                        (0.42, 0.18, 0.17),
                        0.43,
                        (1.59 * sign, -0.13, 0),
                        (2.05 * sign, -0.52, 0.12),
                        (2.5 * sign, -0.39, 0),
                    )

    def freckles(self, face):
        strength = face["freckles"]
        if not strength:
            return
        # Stable per-side variation. Keep the bridge sparse and the two
        # clusters on the cheeks, not on the eyelid or in the hair.
        rng = np.random.default_rng(1803)
        for sign in (-1, 1):
            for _ in range(28):
                u = rng.uniform(0, 1)
                x = sign * (2 + 24 * u**0.72)
                y = 126 + 4.7 * u + face["eye_level"] * 0.64 + np.clip(rng.normal(0, 2.17), -3.5, 4.2)
                radius = rng.uniform(0.16, 0.44)
                self.stroke(
                    HEAD,
                    (0.65, 0.24, 0.18),
                    strength * rng.uniform(0.26, 0.66),
                    [(x, y, radius), (x + 0.15, y - 0.16, radius * 0.83)],
                )

    def fringe(self, figure):
        """Paint a short contact shadow from the actual planned hair onto the forehead.

        The head chart uses design-space X and row. Like the other local
        accents this is a rest-space illustration detail, not a light pass.
        Restrict the shadow to the area above each moving eyelid and let
        side locks fade before the jaw. Never sample the source drawing.
        """
        from mathutils.bvhtree import BVHTree

        from .face import Face
        from .geometry import bell, ramp

        cfg = figure.cfg
        opacity = cfg["finish"]["fringe_shadow"] * cfg["finish"]["accents"]
        if not opacity:
            return
        vertices, faces = [], []
        for lock in figure.locks.clumps:
            key = "Hair." + lock
            points = figure.local[key]
            if points[:, 1].min() >= 0 or points[:, 2].min() > 141:
                continue
            n = len(vertices)
            faces.extend(tuple(i + n for i in f) for f in figure.frame.pieces[key].faces)
            vertices.extend(points.tolist())
        if not faces:
            return
        bvh = BVHTree.FromPolygons(vertices, faces)
        cx, cy, scale, top = HEAD
        x0 = cx - 225
        z, u = np.mgrid[0:250, -225:225]
        x = (u + 0.5) / scale
        t = (z + 0.5) / scale + top
        face = Face(None, cfg["face"])
        r = face.head(t)[0]
        fall = ramp(r - abs(x), 0.25, 4.5) * ramp(t, 82, 89) * ramp(t, 137, 125)
        lateral = (abs(x) - face.center) / face.half
        lid = face.bounds(np.clip(lateral, -1, 1), 0)[0]
        fall *= 1 - ramp(abs(lateral), 1.36, 0.97) * ramp(t, lid - 4.8, lid - 1.9)
        sel = fall > 0
        positions = np.column_stack((x[sel], face.surface(x[sel], t[sel]), t[sel]))
        # A high key in the character's frame places a thin umbra just
        # below each tip. Limit the reach for distant sweeping flyaways.
        direction = (-0.116, -0.92, -0.374)
        depth = np.array([bvh.ray_cast(p, direction, 28)[3] or 30 for p in positions.tolist()])
        mask = np.zeros_like(x)
        mask[sel] = 0.87 * ramp(depth, 28, 12) + 0.13 * bell(depth, 2, 12)
        if figure.locks.layout.cut and cfg["hair"]["fringe"] == "straight":
            # A handful of fine strands casts a softer shadow than a full bang.
            sparse = 1 - ramp(cfg["hair"]["density"], 0.09, 0.77)
            mask *= 1 - 0.74 * sparse * ramp(abs(x), 34, 21)
        # Supersample the boundary with a separable tent, preserving tips.
        mask[:, 1:-1] = (mask[:, :-2] + 2 * mask[:, 1:-1] + mask[:, 2:]) * 0.25
        mask[1:-1] = (mask[:-2] + 2 * mask[1:-1] + mask[2:]) * 0.25
        self.paper[cy : cy + 250, x0 : x0 + 450] *= 1 - (fall * mask * opacity)[..., None] * [
            0.16,
            0.43,
            0.37,
        ]

    def anatomy(self):
        skin = self.neutral

        def brush(chart):
            def apply(strength, *knots):
                pigment = (1, 1, 0.986) if strength > 0 else skin * (0.36, 0.13, 0.24)
                self.stroke(chart, pigment, abs(strength) * self.power, knots)

            return apply

        shoulder = brush(ARM)
        knee = brush(LEG)
        shoulder(-0.29, (18, 195, 0), (32, 198, 0.35), (42, 198.6, 0.67), (58, 196.2, 0))
        shoulder(1.0, (62, 205, 0), (68, 202.8, 2.32), (72, 203, 3.47), (76.8, 206, 2.36), (79, 212, 0))
        shoulder(0.52, (78, 208, 0), (80, 214, 1.01), (79.9, 219, 0))
        shoulder(-0.28, (48, 221, 0), (56, 224, 0.59), (59, 226, 0.46), (63, 231, 0))
        shoulder(-0.47, (48, 234, 0), (53, 230, 0.92), (55, 230, 0.86), (57, 232, 0.54), (60, 244, 0))
        shoulder(-0.215, (82, 239, 0), (77, 249, 0.54), (72, 254, 1.1), (69, 261, 0))
        shoulder(-0.19, (63, 246, 0), (65, 257, 1.34), (67, 270, 0))
        shoulder(0.55, (80, 261, 0), (84, 273, 1.56), (85, 285, 0))
        shoulder(-0.20, (74, 263, 0), (71, 274, 0.64), (74, 280, 0.82), (78, 284, 0))
        shoulder(-0.13, (95, 283, 0), (91, 294, 0.93), (91, 302, 0.62), (92, 306, 0))
        shoulder(-0.39, (84, 317, 0), (90, 322, 0.74), (97, 325, 0.9), (101, 325, 0))
        shoulder(-0.25, (87, 328, 0), (92, 326, 1.17), (98, 328, 0.51), (103, 333, 0))
        shoulder(0.52, (101, 331, 0), (106, 335, 1.5), (112, 344, 0))
        knee(0.49, (63, 512, 0), (63, 532, 1.49), (61, 559, 0.94), (58, 576, 0))
        knee(-0.20, (37, 578, 0), (34, 597, 1.21), (31, 606, 0.83), (30, 610, 0))
        knee(-0.48, (37, 603, 0), (33, 616, 0.64), (32, 621, 1), (34, 629, 0))
        knee(-0.28, (54, 605, 0), (57, 616, 0.72), (57, 622, 0.84), (55, 625, 0))
        knee(0.54, (37, 625, 0), (43, 622.6, 1.24), (47, 622, 1.81), (51, 624, 0))
        knee(0.38, (35, 626, 0), (37, 630, 0.91), (42, 635, 0))
        knee(-0.43, (35, 633, 0), (37, 639, 1.09), (41, 643, 0.70), (44, 644, 0))
        knee(-0.40, (48, 649, 0), (51, 643, 1.02), (55, 637, 0.88), (56, 632, 0))
        knee(-0.31, (27, 637, 0), (36, 650, 1.18), (38, 656, 0.67), (38, 662, 0))
        knee(0.46, (48, 655, 0), (51, 669, 1.34), (54, 703, 0.91), (54, 716, 0))
        knee(-0.211, (46, 657, 0), (40, 662, 0.71), (35, 681, 0))

    def cloth(self, cfg):
        amount = (
            (0.86 if cfg["outfit"]["style"] in ("sport", "training") else 0.56)
            * cfg["outfit"]["wrinkles"]
            * cfg["finish"]["accents"]
        )

        if cfg["outfit"]["style"] in ("sport", "training", "shorts"):
            # Diagonal drag under the waistband. The front and back have
            # separate seams, and both follow the original cage while posed.
            def seam(chart, alpha, *knots):
                self.stroke(chart, self.neutral * [0.105, 0.105, 0.178], alpha * amount, knots)

            seam(HIP_FRONT, 0.49, (-3, 363, 0.74), (0.1, 389, 0.62), (0.1, 421, 1.15), (0.1, 455, 0.72))
            seam(HIP_FRONT, 0.47, (0, 438, 0.41), (7, 430, 1.32), (19, 423, 1.84), (42, 418, 0))
            seam(HIP_FRONT, 0.33, (4, 432, 0), (16, 417, 1.68), (32, 408, 0.74), (47, 403, 0))
            seam(HIP_FRONT, 0.19, (16, 418, 0.55), (28, 415, 2.15), (52, 412, 0))
            seam(HIP_FRONT, 0.43, (56, 383, 0), (40, 379, 1.34), (17, 379, 1.45), (3, 382, 0))
            seam(HIP_BACK, 0.45, (0.2, 372, 0.86), (0.3, 396, 1.22), (0.4, 433, 0.69), (0, 448, 1.1))
            seam(HIP_BACK, 0.42, (0, 443, 1.18), (14, 448, 1.73), (34, 446, 1.98), (44, 443, 0))
            seam(HIP_BACK, 0.32, (11, 448, 0.26), (28, 453, 1.24), (56, 452, 0))

        def fold(strength, *knots):
            self.stroke(TOP, (0.29, 0.20, 0.33), strength * amount, knots)

        fold(0.38, (-43, 254, 0), (-35, 263, 1.12), (-27, 269, 1.42), (-17, 271, 0.68), (-8, 269, 0))
        fold(0.32, (-19, 275, 0), (-10, 272, 1.43), (-2, 275, 0.67), (9, 280, 0))
        fold(0.45, (-20, 283, 0), (-5, 278, 1.75), (11, 276, 0.95), (25, 268, 0))
        fold(0.35, (5, 285, 0), (20, 279, 1.48), (32, 269, 0.62), (41, 258, 0))
        fold(0.32, (-33, 291, 0), (-21, 298, 1.37), (-8, 302, 0))
        fold(0.42, (0, 304, 0), (17, 298, 0.94), (26, 294, 1.18), (38, 287, 0))
        fold(0.45, (-36, 311, 0), (-20, 319, 1.24), (-14, 321, 0.93), (-9, 325, 0))
        fold(0.41, (-6, 315, 0), (1, 322, 0.53), (17, 329, 1.29), (29, 339, 0))
        fold(0.37, (-15, 340, 0), (-8, 336, 0.79), (3, 334, 1.33), (17, 337, 0))
        fold(0.39, (-24, 335, 0), (-31, 343, 0.71), (-36, 346, 1.31), (-43, 346, 0))
        fold(0.42, (8, 350, 0), (20, 344, 1.42), (34, 341, 0.91), (41, 338, 0))


def make(figure, objects):
    layer = Canvas(figure.cfg)
    layer.anatomy()
    layer.cloth(figure.cfg)
    layer.fringe(figure)
    layer.bridge(figure.cfg)
    look = Look(figure.cfg.get("style"))
    if look.amount:
        layer.details(figure.cfg, look)
    layer.freckles(figure.cfg["face"])
    iris.apply(layer, figure, objects, LAYER, SIZE)
    fibres.apply(layer, figure, objects, LAYER, SIZE)
    strokes = figure.cfg.get("paint", [])
    extra = {
        c for n, c in (("hand", HAND), ("back", BACK)) if any(a.get("data-chart") == n for a in strokes)
    }
    if look.amount:
        layer.collar(figure.cfg, look)
        layer.lip_charts(objects, figure.cfg, look)
        extra.add(NECK)
    if HAND in extra:
        layer.paper[719:979, 879:1021] = layer.neutral
    for key in CHARTS:
        uv_layer(objects[key], figure.local[key], figure.cfg["outfit"]["style"], extra=extra)
    if strokes:
        from . import pigment

        figure.pigment = pigment.apply(objects, strokes, layer.paper)
    if look.ink:
        layer.paper[:] = look.mono(layer.paper)
        layer.gain = {k: look.mono(g) for k, g in layer.gain.items()}
    img = bpy.data.images.new(NAME, width=SIZE, height=SIZE, alpha=False)
    pixels = np.ones((SIZE, SIZE, 4), dtype=np.float32)
    colour = np.clip(layer.paper[::-1], 0.0, 1.0)
    pixels[:, :, :3] = np.where(colour < 0.0031308, 12.92 * colour, 1.055 * colour ** (1 / 2.4) - 0.055)
    img.pixels.foreach_set(pixels.ravel())
    img.update()
    img.pack()
    return img, layer.gain


def apply(graph, base, atlas, key):
    image, gains = atlas
    uv = graph.node("UVMap", "Paint coordinates", -1720, 716)
    uv.uv_map = LAYER
    layer = graph.node("TexImage", NAME, -1460, 690)
    layer.image = image
    layer.extension = "EXTEND"
    graph.feed(layer, "Vector", uv.outputs["UV"])
    white = graph.vec("MULTIPLY", "Local pigment", -1135, 640, layer.outputs["Color"], gains[key])
    return graph.vec("MULTIPLY", "Surface marks", -805, 585, base, white)


def texture(parts):
    """Keep the user's texture paint on re-export. Do not reconstruct from the settings."""
    from ..images import encode

    image = None
    gains = {}
    for key, obj in parts.items():
        if key not in TARGETS and not key.startswith("Hair."):
            continue
        mesh = obj.data
        layer = mesh.uv_layers.get(LAYER)
        mat = mesh.materials[0] if mesh.materials else None
        nodes = mat.node_tree.nodes if mat and mat.node_tree else {}
        node = nodes.get(NAME)
        if not node and not layer:
            continue
        gain = nodes.get("Local pigment")
        if not (node and node.type == "TEX_IMAGE" and node.image and layer and gain):
            raise ValueError("Restore the painted layer before exporting " + key)
        if image and image != node.image:
            raise ValueError("Use one shared accent atlas")
        image = node.image
        gains[key] = np.array(gain.inputs[1].default_value)
    if not image:
        return None, {}
    if (
        image.is_float
        or image.colorspace_settings.name != "sRGB"
        or tuple(image.size) != (SIZE, SIZE)
        or image.channels != 4
        or not image.has_data
    ):
        raise ValueError("Use the packed 8-bit sRGB Astra accent atlas")
    pixels = np.empty((SIZE, SIZE, 4), dtype=np.float32)
    image.pixels.foreach_get(pixels.ravel())
    rgb = np.rint(np.clip(pixels[::-1, :, :3], 0, 1) * 255).astype(np.uint8)
    return encode(rgb), gains


def seams(mesh):
    """Index the exact (vertex, UV) pairs. All copies get the same skin and morphs."""
    uv = array(mesh.uv_layers[LAYER].data, "uv", 2)
    uv[:, 1] = 1 - uv[:, 1]
    vi = array(mesh.loops, "vertex_index", 1, np.int32)
    row = np.column_stack([vi, uv])
    table, index = np.unique(row, axis=0, return_inverse=True)
    triangles = array(mesh.loop_triangles, "loops", 3, np.int32)
    return table[:, 0].astype(np.int32), table[:, 1:], index.ravel()[triangles]
