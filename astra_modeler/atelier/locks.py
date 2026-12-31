# SPDX-License-Identifier: GPL-3.0-or-later
"""Swept hair masses with a convex face, tapered tips, local parting and crown highlights."""

import numpy as np

from ..character.geometry import angles, limit_bend, mix, stack
from ..forms import _dense
from .geometry import bell, ramp, unit
from .hair import Layout
from .patterns import FRONT
from .style import Look


def swept_section(center, u, v):
    """Bound each section with pairwise bisectors along the centerline.

    A curvature estimate alone misses unequal sample spacing near tight curls.
    Limit the support radius of the elliptical sections along their chords.
    """
    u, v = limit_bend(center, u, v)
    # Two adjacent strips can choose different triangulation diagonals
    # on a high-curvature bend. Leave a small local margin there.
    edges = unit(np.diff(center, axis=0))
    bend = np.r_[0.0, 1 - (edges[1:] * edges[:-1]).sum(axis=1), 0.0]
    corner = 1.0 - 0.09 * ramp(bend, 0.018, 0.092)
    scales = np.ones(len(u))
    # Each pair of rings stays on opposite sides of its perpendicular
    # bisector, even when a tight loop comes back past an earlier station.
    for gap in range(1, len(center)):
        delta = center[gap:] - center[:-gap]
        span = np.linalg.norm(delta, axis=1)
        if np.min(span) < 1.0e-5:
            raise ValueError("A sampled hair arc doubles back on itself. Separate its controls.")
        planes = delta / span[:, None]
        for sl in (slice(gap, None), slice(None, -gap)):
            reach = np.hypot((u[sl] * planes).sum(1), (v[sl] * planes).sum(1))
            scales[sl] = np.minimum(scales[sl], 0.447 * span / np.maximum(reach, 1.0e-8))
    for i in (1, 2, 4):
        scales[i:] = np.minimum(scales[i:], scales[:-i] + i * 0.154)
        scales[:-i] = np.minimum(scales[:-i], scales[i:] + i * 0.154)
    scales *= corner
    return u * scales[:, None], v * scales[:, None]


def sections(cfg, path, facing, turn, weave, steps, n):
    """Sample design cross-sections for both the drawing and the later 3D sweep."""
    center = _dense(path[:, :3], steps)
    w, d = _dense(path[:, 3:], steps, monotone=True).T
    w *= cfg["volume"]
    d *= 0.55 + 0.45 * cfg["volume"]
    tangent = unit(np.gradient(center, axis=0))
    v = np.broadcast_to(np.asarray(facing), center.shape)
    u = unit(np.cross(tangent, v))
    for k in range(len(center)):
        if np.linalg.norm(u[k]) < 0.05:
            axis = u[k - 1] if k else np.eye(3)[np.argmin(abs(tangent[k]))]
            u[k] = unit(axis - tangent[k] * np.dot(tangent[k], axis))
        if k:
            # Transport the old width axis through a tight curl. Reapplying
            # the facing vector alone can rotate adjacent rings by 90°.
            prev = u[k - 1] - tangent[k] * np.dot(tangent[k], u[k - 1])
            if np.dot(prev, u[k]) < 0:
                u[k] *= -1.0
            if np.linalg.norm(prev) > 0.05:
                prev = unit(prev)
                dot = np.clip(np.dot(prev, u[k]), 0.0, 1.0)
                limit = 0.988 if cfg.get("construction") == "contour" else 0.95
                if dot < limit:
                    roll = unit(u[k] - dot * prev)
                    u[k] = limit * prev + np.sqrt(1 - limit**2) * roll
    v = unit(np.cross(u, tangent))
    phase = np.linspace(0, 1, len(w))[:, None]
    twist = np.radians(turn) * (phase - 0.4)
    left, right = np.cos(twist) * u + np.sin(twist) * v, np.cos(twist) * v - np.sin(twist) * u
    # The buried root can point up before a lock folds over. Parallel
    # transport has two continuous solutions. Choose the one which
    # presents the broad, glossy surface over the visible arc.
    weight = w * d * ramp(phase[:, 0], 0.08, 0.39)
    if np.dot(weight, right @ facing) < 0.0:
        left, right = -left, -right
    # The woven tracks share horizontal sections. A frame perpendicular to
    # each strand shrinks at the turns and makes the crossings disappear.
    # A user can still sculpt a loop by turning the path back on itself.
    if weave and np.min(np.diff(center[:, 2])) > 0.01:
        v = np.asarray(facing) * d[:, None]
        u = np.array([-facing[1], facing[0], 0.0]) * w[:, None]
    else:
        u, v = swept_section(center, left * w[:, None], right * d[:, None])
    a = angles(n)[None, :]
    xx = np.sin(a)
    yy = np.cos(a)
    # A clump has a shallow rounded keel and a flatter underside. A
    # secondary ridge tapers into the primary near both ends.
    rhythm = cfg["rhythm"]
    skew = 0.26 * np.sin(3.4 * phase + turn * 0.062)
    groove = 1 - (0.041 + 0.05 * rhythm) * bell(xx, 0.36 + skew, 0.16)
    groove += rhythm * (0.078 * bell(xx, skew - 0.16, 0.35) - 0.020 * bell(xx, skew - 0.65, 0.14))
    profile = yy * np.where(yy >= 0, groove, 1 - 0.27 * rhythm)
    if cfg.get("construction") == "contour":
        # A lenticular folded sheet with a narrow trailing edge and a
        # slightly cupped underside. Keep both walls and the single tip.
        profile = yy * np.abs(yy) ** 0.48 * np.where(yy >= 0, 0.91 * groove, 0.76) - 0.17 * xx**2
    p = center[:, None, :] + u[:, None] * xx[..., None] + v[:, None] * profile[..., None]
    return p, center, u, phase, xx, yy, skew


class Locks:
    def __init__(self, g, cfg):
        self.g = g
        self.cfg = cfg["hair"]
        self.look = Look(cfg.get("style"))
        self.layout = Layout(cfg)
        self.replaced = any(k.startswith("hair.") for k in cfg.get("emblem", {}).get("sites", []))
        self.paths = {}
        self.clumps = {}
        self.stations = {}

    def track(self, piece, steps):
        """Store one skinning coordinate per vertex, including the collapsed tip."""
        n = len(steps)
        # The first ring of a clump is open. Both ends of an accent
        # collapse to a pole. These layouts follow Frame.rings and Frame.cord.
        if piece.role == "hair":
            section, rem = divmod(len(piece.points) - 1, n - 1)
            if rem or section < 3:
                raise ValueError("Hair root must have a nonzero section")
            sizes = [section] * (n - 1) + [1]
        else:
            section, rem = divmod(len(piece.points) - 2, n - 2)
            if rem or section < 3:
                raise ValueError("A hair accent needs two tapered ends")
            sizes = [1] + [section] * (n - 2) + [1]
        self.stations[piece.key] = np.repeat(steps, sizes)
        return piece

    def draw(self, key, path, facing=(0, -1, 0), detail=1, turn=0, palette=1.0):
        path = np.asarray(path, float)
        if np.min(np.linalg.norm(np.diff(path[:, :3], axis=0), axis=1)) < 0.1:
            raise ValueError("Successive hair controls must be distinct: " + key)
        self.paths[key] = path.tolist()
        g = self.g
        steps = g.q(4, 6) if detail else g.q(3, 5)
        n = g.q(12, 18) if detail else g.q(8, 12)
        weave = bool(self.layout.braids and key.startswith("Weave") and len(key) == 7)
        p, center, u, phase, xx, yy, skew = sections(self.cfg, path, facing, turn, weave, steps, n)
        rhythm = self.cfg["rhythm"]
        base = mix(
            g.color("shadow"),
            g.color("hair"),
            palette * (0.78 + 0.22 * yy) * (0.64 + 0.38 * np.sin(phase * 2.9))
            - 0.115 * np.cos(11 * xx + phase * 2),
        )
        # Broad glossy zones break up into narrow tapered accents. Their positions
        # live on the moving hair arcs so the game export retains the colour design.
        high = 0.4 * bell(phase, 0.4, 0.28) * np.maximum(yy, 0)
        high *= self.cfg["shine"]
        color = mix(base, g.color("sheen"), 0.28 * high)
        zone = self.layout.records[key]["zone"]
        if zone in ("tail", "crown", "back", "temple") and not weave:
            # Carry a coloured edge into the shadowed side. Place the two
            # flashes along the arc of a clump, wrapping them around a bend
            # instead of flattening a stripe across neighbouring sections.
            rim = ramp(abs(xx), 0.62, 0.98)
            color = mix(color, g.color("shadow"), rim * (0.38 + 0.13 * rhythm))
            bank = 0.34 * np.sin(phase * 6.2 + turn * 0.064)
            long = zone == "tail" or (zone == "back" and self.cfg["style"] == "flow")
            peak = (0.265 if long else 0.40) + 0.066 * np.sin(turn * 0.092)
            facet = bell(phase, peak - xx * 0.054, 0.058) * (0.32 + 0.68 * bell(xx, bank, 0.37))
            if long:
                facet += 0.58 * bell(phase, 0.702 + xx * 0.058, 0.061) * bell(xx, -0.27, 0.52)
            streak = bell(xx, bank - 0.41, 0.255) * bell(phase, peak, 0.29)
            color = mix(
                color, g.color("sheen"), self.cfg["shine"] * (0.315 * facet + 0.14 * streak) * (1 - rim)
            )
        look = self.look
        if look.amount:
            # Carry the graphic shadow and colour bands on the swept surface
            # itself. Position the reflection across locks in head space.
            if look.cel or look.ink:
                front = ramp(yy, 0.18, 0.46) * ramp(phase, 0.12, 0.21)
                target = mix(g.color("shadow"), g.color("hair"), front * (0.82 + 0.18 * palette))
                t = p[..., 2]
                slash = t - (66 + 3.5 * np.sin(p[..., 0] * 0.087) + p[..., 0] * 0.102)
                bevel = 4.2 + 3.0 * np.cos(9 * xx + turn * 0.01) + 1.84 * xx
                glint = ramp(bevel - abs(slash), -0.45, 0.33) * ramp(yy, 0.28, 0.65)
                glint *= ramp(p[..., 1], 6, -19)
                target = mix(
                    target,
                    g.color("sheen"),
                    glint * (0.29 if look.cel else 0.08) * self.cfg["shine"] * look.hair_gloss,
                )
            elif look.wash:
                shadow = mix(g.color("shadow"), g.color("hair"), 0.44 + 0.5 * yy)
                target = mix(
                    shadow,
                    g.color("sheen"),
                    0.32 * bell(phase, 0.47, 0.22) * look.hair_gloss * self.cfg["shine"],
                )
                target = mix(target, g.color("sheen"), 0.43 * ramp(phase, 0.64, 1.0))
                target = mix(target, g.color("skin"), 0.056)
                pool = 0.19 + 0.15 * np.sin(5 * xx - 3 * phase - 0.03 * turn)
                target = mix(target, g.color("shadow"), pool * bell(phase, 0.71, 0.24) * look.texture)
            else:
                edge = bell(xx, 0.64, 0.096) * bell(phase, 0.76, 0.39)
                highlight = bell(p[..., 2] - 3 * np.sin(p[..., 0] * 0.074), 75, 5.0) * ramp(yy, 0.08, 0.9)
                target = mix(
                    color,
                    g.color("sheen"),
                    (highlight * 0.45 + edge * 0.79) * look.hair_gloss * self.cfg["shine"],
                )
            color = mix(color, target, look.amount)
        if self.layout.cut:
            # A continuous highlight shared in head space. Keep the roots in
            # shadow and let the fine strokes lighten toward the open air.
            rec = self.layout.records[key]
            t = p[..., 2]
            gain = ramp(phase, 0.06, 0.33)
            if look.cel or look.ink:
                soft = mix(g.color("shadow"), g.color("hair"), (0.88 + 0.13 * yy) * palette * gain)
                art = mix(color, soft, 0.78)
                if key.endswith("Root"):
                    art = mix(art, g.color("shadow"), 0.69)
                band = t - 72.6 - 0.062 * p[..., 0] - 2.15 * np.cos(p[..., 0] * 0.21)
                cut = ramp(5.2 + 3.6 * np.cos(8.0 * xx + turn * 0.13) - abs(band), -0.35, 0.2)
                strength = cut * ramp(yy, 0.13, 0.37) * ramp(p[..., 1], 4, -35)
                if key.endswith(("Root", "Curl")):
                    strength *= 0.08
                art = mix(
                    art, g.color("sheen"), strength * 0.31 * look.cel * look.hair_gloss * self.cfg["shine"]
                )
                color = mix(color, art, look.amount)
            if zone == "crown":
                dx = abs(p[..., 0] - self.layout.part[0])
                soft = mix(g.color("shadow"), g.color("hair"), 0.67 + 0.22 * ramp(dx, 1, 9))
                color = mix(color, soft, 0.79 * ramp(t, 75, 54))
            if self.cfg["fringe"] == "split" and zone == "fringe":
                # A single dark part connects both banks. Retain the long
                # highlights on the outside of the arch.
                dx = abs(p[..., 0] - self.layout.part[0])
                shade = ramp(t, self.cfg["hairline"] - 30, self.cfg["hairline"] - 11)
                shade *= ramp(dx, 14, 3) * ramp(t, self.cfg["hairline"] + 2, self.cfg["hairline"] - 4)
                color = mix(color, g.color("shadow"), 0.8 * shade)
            if self.cfg["fringe"] == "split" and zone in ("crown", "temple", "fringe"):
                # Share the root shadow across the layers that meet
                # above the forehead so no bright patch splits the part.
                dx = abs(p[..., 0] - self.layout.part[0])
                shade = ramp(dx, 9, 0) * ramp(p[..., 1], -25, -41) * ramp(t, 42, 54)
                color = mix(color, g.color("shadow"), shade * 0.82)
            if look.wash:
                spread = abs(p[..., 0] - self.layout.part[0])
                centre = 71.3 - 0.05 * p[..., 0] + 5.1 * np.sin(0.08 * spread)
                streak = 0.25 + 0.55 * bell(xx, 0.17, 0.26) + 0.27 * bell(xx, -0.52, 0.21)
                curved = bell(t, centre, 3.7) * streak * ramp(yy, 0.02, 0.68)
                curved *= ramp(spread, 8, 21) * ramp(p[..., 1], -6, -31)
                color = mix(
                    color, g.color("sheen"), 1.04 * look.wash * curved * look.hair_gloss * self.cfg["shine"]
                )
                if self.cfg["fringe"] == "straight" and key.endswith(("Frame", "Swathe", "SweepOut")):
                    color = mix(
                        color,
                        g.color("sheen"),
                        look.wash
                        * (0.064 + 0.44 * ramp(t, 90, 131) + 0.12 * bell(xx, -0.31, 0.22))
                        * (0.78 - 0.45 * xx),
                    )
                if self.cfg["fringe"] == "straight":
                    hair = g.color("hair")
                    cool = look.wash * np.clip((hair[2] - hair[1]) * 7, 0, 1)
                    tip = ramp(t, 119, 177)
                    color *= 1 + cool * (
                        np.array([-0.047, -0.013, 0.131]) + tip[..., None] * [0.31, 0.29, 0.27]
                    )
                    shade = ramp(spread, 17, 3) * ramp(t, 84, 63)
                    color = mix(color, g.color("shadow"), 0.49 * look.wash * shade)
                if rec["rank"] == "accent":
                    color = mix(color, g.color("sheen"), 0.29 * look.wash)
            if look.wash and zone == "fringe":
                # The airy ends pick up reflected skin colour. Their actual
                # gaps stay open from other views, including game exports.
                strength = look.wash * (1 - self.cfg["density"]) * ramp(t, 77, 104)
                color = mix(color, g.color("skin"), strength * 0.48)
                if self.cfg["fringe"] == "straight":
                    airy = 1 - ramp(self.cfg["density"], 0.08, 0.85)
                    light = look.wash * airy * ramp(t, 64, 87)
                    paper = mix(g.color("skin"), g.color("hair"), 0.39 + 0.27 * ramp(xx, 0.71, -0.79))
                    tint = mix(paper, g.color("sheen"), 0.41 * bell(xx, 0.26, 0.31))
                    color = mix(color, tint, 0.91 * light)
            if key[1:].startswith("Hairline"):
                color = mix(color, g.color("shadow"), 0.62)
            elif rec["rank"] == "accent":
                brightness = look.blend(start=0.26, wash=0.31, cel=0.10, ink=0.014, jewel=0.43)
                color = mix(color, g.color("sheen"), brightness * gain * self.cfg["shine"])
        if self.layout.cut and zone in ("crown", "back", "temple") and rec["rank"] != "accent":
            from .locks_color import support

            # Short crest pieces must not darken as though each one were a full
            # lock ending at the jaw. Shade the outer volume in head space.
            side = support(p.reshape(-1, 3)).reshape(p.shape[:2])
            level = 0.65 + 0.25 * bell(t, 84, 35) + 0.045 * np.sin(p[..., 0] * 0.16 + 2 * yy + 0.018 * t)
            mass = mix(g.color("shadow"), g.color("hair"), level)
            band = bell(t - 3 * np.sin(p[..., 0] * 0.069) - 2.7 * np.cos(p[..., 1] * 0.077), 77, 12)
            sheen = (
                band
                * look.blend(start=0.065, jewel=0.091, ink=0.012, wash=0.093, cel=0.065)
                * self.cfg["shine"]
                * look.hair_gloss
            )
            mass = mix(mass, g.color("sheen"), sheen)
            color = mix(
                color, mass, side * look.blend(start=0.45, cel=0.33, wash=0.39, ink=0.23, jewel=0.56)
            )
        if self.cfg["ombre"]:
            h = center[:, 2, None]
            length = self.cfg["length"]
            end = {
                "tail": 69.0 + 196 * length,
                "braids": 112.0 + 230 * length,
                "bob": 87.0 + 86 * length,
                "flow": 87.0 + 251 * length,
                "crop": 156.0,
                "free": 112.0 + 230 * length,
            }[self.cfg["style"]]
            tip = ramp(h, 86.0 + 0.22 * (end - 86), end) * self.cfg["ombre"]
            color = mix(color, g.color("sheen") * (0.81 + 0.162 * yy[..., None]), tip * (0.86 + 0.14 * yy))
        if weave:
            # A dark margin at each over/under, with small glints following
            # the crossing strand. Let the section read from the nape too.
            edge = 0.74 * ramp(abs(xx), 0.59, 1.0)
            glint = bell(xx, 0.33 - skew, 0.16) + 0.42 * bell(xx, -0.17, 0.21)
            glint *= (0.2 + 0.8 * np.maximum(0.0, np.sin(phase * 15.0 + turn))) * self.cfg["shine"]
            color = mix(color, g.color("sheen"), glint * 0.45)
            color = mix(color, g.color("shadow"), edge)
        piece = g.rings(key, "hair", p, colors=color, pivot=path[0, :3])
        self.clumps[key] = center
        self.track(piece, phase[:, 0])
        if detail and (
            key in FRONT
            or key.startswith(("Tail", "Fan", "Bang", "Parting", "Temple", "LPart", "RPart"))
            or "Comb" in key
        ):
            self.lines(key, p, detail)

        if detail >= 2:
            self.highlight(key, p, u, detail, turn)
        return piece

    def lines(self, key, grid, detail):
        # Thin irregular seams follow actual ring vertices and taper at both ends.
        # No camera-facing ribbons or photographed details.
        if len(grid) < 7:
            return
        g = self.g
        k = grid.shape[1]
        near = key in FRONT or key.startswith(("Bang", "Parting", "Temple"))
        phase = np.arange(len(grid)) / (len(grid) - 1)
        strokes = [(0.12, 0.06, 0.91), (-0.085, 0.31, 0.82)]
        if self.look.ink and self.look.texture:
            strokes.extend([(0.044, 0.09, 0.58), (-0.17, 0.14, 0.75)])
        for i, (angle, start, end) in enumerate(strokes):
            if i and detail < 2:
                continue
            j = round(k * angle)
            portion = 0.08 + 0.66 * phase**1.6
            curve = grid[:, j] * (1 - portion[:, None]) + grid[:, j - 1] * portion[:, None]
            select = (phase > start) & (phase < end)
            segment = curve[select]
            u = np.linspace(0, np.pi, len(segment))
            if len(segment) < 4 or np.min(np.linalg.norm(np.diff(segment, axis=0), axis=1)) < 0.65:
                continue
            taper = np.sin(u) ** 0.68
            taper[[0, -1]] = 0
            width = (0.205 if near else 0.28) * taper
            if self.look.ink:
                width *= 0.46 if i > 1 else 0.69
            tint = mix(g.color("shadow"), g.color("hair"), 0.07 if not i else 0.43)
            tint = mix(tint, np.ones(3), self.look.ink * 0.43 * self.look.texture)
            tint = mix(tint, g.color("hair"), self.look.wash * 0.64 + self.look.cel * 0.61)
            piece = g.cord(key + ".Thread" + str(i), "ink", segment, width, n=4, steps=1, colors=tint)
            self.track(piece, phase[select])

    def highlight(self, key, grid, width, detail, turn):
        if self.cfg["shine"] < 0.01:
            return
        # Tapered strokes cling to the outside of the swept volume. Scale and
        # inclination vary to avoid a uniform stripe across the fringe.
        phase = 0.415 + 0.061 * np.sin(2.54 * len(key) + turn)
        if key.startswith("Tail"):
            phase = 0.41
        if key.startswith(("Bang", "Temple", "Fan")):
            phase = 0.33 + 0.033 * np.sin(turn + len(key))
        if key.startswith("Bang") and self.cfg["fringe"] == "split":
            phase += 0.16  # Below the lifted part, along the broad sweep.
        albedo = mix(self.g.color("hair"), self.g.color("sheen"), 0.74 * self.cfg["shine"])

        def interp(data, s):
            idx = np.minimum((s * (len(data) - 1)).astype(int), len(data) - 2)
            t = s * (len(data) - 1) - idx
            return data[idx] * (1 - t[:, None]) + data[idx + 1] * t[:, None]

        for j, (a, offset, r) in enumerate([(-0.41, -0.014, 0.98), (-0.17, 0.017, 1.18), (0.015, 0, 0.6)]):
            if j >= 2 and detail < 3:
                continue
            h = phase + offset + np.linspace(-1, 1, 7) * 0.063 * r
            x = interp(width, h)
            section = interp(grid.reshape(len(grid), -1), h).reshape(len(h), grid.shape[1], 3)
            xy = a + 0.04 * np.linspace(-1.0, 1.0, 7)
            # Interpolate the actual ridge at this angle. Substituting an
            # ideal ellipse here buries bright marks in the keel and leaves
            # others hovering above the groove at grazing angles.
            k = grid.shape[1]
            angular = np.arcsin(xy) * k / (2 * np.pi)
            j0 = np.floor(angular).astype(int)
            f = (angular - j0)[:, None]
            rows = np.arange(len(h))
            points = section[rows, j0 % k] * (1 - f) + section[rows, (j0 + 1) % k] * f
            size = np.linalg.norm(x, axis=1) * 0.117 * r * np.array([0, 0.30, 0.78, 1, 0.62, 0.35, 0])
            gap = np.linalg.norm(np.diff(points, axis=0), axis=1)
            if gap.min() < 0.42:
                continue
            size[1:-1] = np.minimum(size[1:-1], 0.66 * np.minimum(gap[1:], gap[:-1]))
            piece = self.g.cord(
                key + ".Lite" + str(j),
                "glint",
                points,
                size,
                size * 0.58,
                n=5,
                steps=1,
                axis=unit(x[2]).tolist(),
                colors=albedo,
            )
            self.track(piece, h)

    def cap(self):
        if self.layout.cut:
            from .coiffure import scalp

            return scalp(self.g, self.layout)
        g = self.g
        a = angles(g.q(48, 76))[None, :]
        k = np.linspace(0, 1, g.q(15, 25))[:, None]
        s, c = np.sin(a), np.cos(a)
        # Shape the cap around the temple and open it above the eyebrows.
        arc = (1.16 + 1.44 * ((1 - c) / 2) ** 0.74 + 0.18 * np.sin(a) ** 2) * k
        tuck = self.cfg["tuck"]
        exposed = np.where(s > 0, tuck in ("left", "both"), tuck in ("right", "both"))
        ear = exposed * bell(c, 0.0, 0.35)
        arc -= 0.475 * k * ear
        strand = np.sin(12 * a + 2.3 * k) * ramp(k, 0, 0.53)
        r = (1 + 0.015 * strand + 0.006 * np.cos(19 * a + 4 * k) * ramp(k, 0, 0.45)) * np.sin(arc)
        x = 50 * r * s * (1 - 0.16 * ear * ramp(k, 0.61, 1.0))
        y = 5 - 65 * r * c
        z = 97 - 63 * np.cos(arc) - self.cfg["lift"] * 5.5 * ramp(arc, 1.02, 0.0)
        if self.cfg["style"] in ("bob", "flow"):
            f = ramp(c, 0.81, 0.14) * ramp(k, 0.0, 0.45)
            x *= 1 - 0.04 * f
            y -= 7 * f
            z += 2.5 * f
        p = stack(x, y, z)
        # Close against the interior of the skull, well behind the bangs.
        p = np.concatenate(
            [p, p[-1:] * [0.77, 0.76, 1.0] + [0, 1, -3], np.broadcast_to([0, 2, 92], p[:1].shape)]
        )
        tint = mix(g.color("shadow"), g.color("hair"), 0.91 - 0.52 * k**2 + 0.09 * strand)
        g.rings("Cap", "hair", p, colors=np.concatenate([tint, tint[-1:] * 0.53, tint[-1:] * 0.35]))

    def tie(self):
        from .drapery import bow, streamer

        if self.cfg["ribbon"] == "none":
            return
        f = self.g.child("Tie", at=self.layout.tie, rotate=(-9, 0, 0))
        if self.layout.cut and self.cfg["ribbon"] == "band":
            f.oval("Band", "hair", [0, 2, 2], [15.6, 13.5, 13.0], n=20)
            f.oval("Ring", "ribbon", [0, 4, 0], [16.3, 7.6, 13.2], n=20)
            return
        f.oval("Band", "jacket", [0, 1, 0], [20.0, 17.0, 17.0], n=16)
        if self.cfg["ribbon"] == "band":
            f.oval("Ring", "gold", [0, 2, 0], [20.6, 17.5, 14.0], n=16)
            return
        # The front silhouette reads as a knot and two ears. Both back
        # streamers follow the scalp instead of floating in screen space.
        lift = (self.cfg["lift"] - 0.45) * 7 + (self.cfg["volume"] - 1.0) * 8
        # The gathered hair sits below the crown. Bring the twist and
        # the piping out over the hairline as the roots lift.
        wrap = f.child("Bow", at=[0, -12, -20 - lift], rotate=[0, 180, 0], scale=[1.14, 1, 1])
        bow(wrap, "jacket", wide=1.0, drop=0.87, edged=True)
        for s, k in ((1, "L"), (-1, "R")):
            streamer(
                f.child(k, scale=(s, 1, 1)),
                "Ribbon",
                [
                    [6, -10, -20 - lift, 4, 155, 0],
                    [21, -10, -16 - lift, 8, 151, 3],
                    [34, -8, -9 - lift, 10, 141, 2],
                    [43, -4, 5 - lift, 11, 126, 1],
                    [49, 1, 20 - lift, 12, 115, -4],
                    [48, 7, 42 - lift, 11, 127, -6],
                ],
                True,
                "jacket",
                False,
            )

    def placement(self):
        # Raycast in head space against the combed strands, including
        # edits. Ignore flyaways, shine strokes and unrelated ornaments.
        from mathutils.bvhtree import BVHTree

        verts, faces = [], []
        for name in ("Cap", *self.layout.records):
            if name != "Cap" and self.layout.records[name]["rank"] == "accent":
                continue
            if name != "Cap" and self.layout.records[name]["zone"] in ("back", "tail"):
                continue
            part = self.g.pieces[self.g.prefix + name]
            origin = len(verts)
            faces.extend(tuple(origin + i for i in row) for row in part.faces)
            verts.extend(part.points)
        surface = BVHTree.FromPolygons(verts, faces)

        def mount(angle, row):
            a = np.radians(angle)
            direction = np.array([np.sin(a), -np.cos(a), 0.0])
            location = surface.ray_cast([0, 0, row] + direction * 110, -direction, 110)[0]
            if location is None:
                raise ValueError("Hair clip needs a solid support. Change the part or remove the clips.")
            return np.array(location)

        return mount

    def bar(self, mount):
        # A curved, bevelled enamel bar with a narrow metal edge.
        s = -1 if self.cfg["tuck"] == "right" else 1
        angle = 46.5 * s
        if self.layout.cut:
            angle = 39 * s
            point = mount(angle, 92) + [1.14 * s, -1.41, 0]
            ornament = self.g.child(
                "Slide", at=point, rotate=[-1, 35 * s, angle - 12 * s], scale=[0.72, 1, 0.78]
            )
        else:
            ornament = self.g.child("Slide", at=mount(angle, 80), rotate=[-5, 28 * s, angle])
        a = angles(self.g.q(24, 40))
        contour = np.sign(np.cos(a)) * abs(np.cos(a)) ** (0.21 if self.layout.cut else 0.32)
        height = np.sign(np.sin(a)) * abs(np.sin(a)) ** (0.24 if self.layout.cut else 0.45)

        def plate(name, material, w, h, back, front):
            x = w * contour
            z = h * height
            shell = stack(x, 0, z)
            bend = (0.74 if self.layout.cut else 1.43) * contour**2
            rows = [
                shell * r + stack(0, bend * r * r + d, 0)
                for r, d in (
                    (0.88, back),
                    (1.0, back - 0.36),
                    (1.0, front + 0.39),
                    (0.93, front),
                    (0.66, front - 0.12),
                )
            ]
            ornament.rings(name, material, rows)

        plate("Rim", "lining", 14.4, 4.36, 2.2, -1.21)
        plate("Pin", "gold", 14.1, 4.1, -0.87, -2.20)
        if self.layout.cut:
            plate("Enamel", "enamel", 10.0, 2.19, -1.78, -2.82)
            ornament.oval("Light", "glint", [-6.3, -2.17, -3.12], [3.34, 0.26, 0.27], n=8)
        else:
            plate("Enamel", "enamel", 12.85, 3.22, -1.99, -2.93)
            ornament.oval("Light", "glint", [-5.0, -3.0, -1.91], [4.1, 0.28, 0.29], n=8)

    def style(self):
        from .tailor import badge

        self.cap()
        if self.cfg["style"] == "tail":
            self.tie()
        for key, rec in self.layout.records.items():
            if rec["weave"]:
                from .plait import weave

                weave(self, key, rec)
                continue
            self.draw(key, rec["path"], rec["facing"], rec["detail"], rec["turn"], rec["palette"])
        for label, chain in self.layout.braids.items():
            ring = self.g.child("Weave" + label + "Tie", at=chain[-1] + [0, 0, -4])
            ring.oval("Knot", "ribbon", [0, 0, 0], [9.1, 9.1, 8.3], n=16)
            for i, offset in enumerate((-4, 4)):
                ring.oval("Band" + str(i), "gold", [0, 0, offset], [9.8, 9.8, 1.9], n=16)
        if self.replaced:
            return
        if self.cfg["clips"] == "bar":
            self.bar(self.placement())
        elif self.cfg["clips"] == "pair":
            mount = self.placement()
            side = self.cfg["fringe"] == "sweep"
            for i, angle in enumerate((28, 33) if side else (45, 49)):
                p = mount(angle, 79 + i * 10)
                badge(self.g, "Pin" + str(i), p, 6.1, 4, 0.64, turn=angle, rot=-14)
