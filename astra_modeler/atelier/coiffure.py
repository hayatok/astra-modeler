# SPDX-License-Identifier: GPL-3.0-or-later
"""Contour cuts. Plan connected, editable volumes in the same rest space as the face.

A portrait supplies sparse widths. It does not supply textures or the hidden side.
"""

from math import cos, pi, sin

import numpy as np

from ..character.geometry import angles, mix, stack
from .face import Face
from .geometry import bell, ramp


def scalp(g, layout):
    """Thin recessed lining over the actual skull with a V part, ear notches and nape."""
    cfg = layout.cfg
    a = angles(g.q(84, 120))[None, :]
    s, c = np.sin(a), np.cos(a)
    d = abs(s * 42 - layout.part[0])
    ear = np.where(s > 0, cfg["tuck"] in ("both", "left"), cfg["tuck"] in ("both", "right"))
    edge = cfg["hairline"] - 3.9 + 4.9 * np.exp(-0.25 * d) + 21 * ramp(abs(s), 0.31, 0.97)
    edge = edge * ramp(c, 0.0, 0.61) + (111 + 33 * ramp(c, 0.04, -0.83)) * ramp(c, 0.61, 0.0)
    edge += 5 * bell(c, 0.44, 0.17) - 6.5 * ear * bell(c, 0.06, 0.29)
    u = np.linspace(0, 1, g.q(25, 37))[:, None]
    h = 42.0 + u**1.39 * (edge - 42)
    r, f, b, power = Face(None, layout.face).head(h)
    gain = ramp(u, 0.0, 0.18)
    comb = 0.12 * np.sin(a * 19 + 0.68 * np.sin(7 * u)) * gain
    stand = (
        (1.15 + 0.55 * cfg["lift"] + comb + 1.4 * ramp(-c, 0.0, 0.85))
        * gain
        * (1 - 0.45 * ramp(u, 0.87, 1))
    )
    stand *= 1 - 0.58 * ramp(h, 82, 52)
    x = (r + stand) * s
    y = (b + f) / 2 - np.sign(c) * abs(c) ** np.where(c > 0, power, 1.0) * ((b - f) / 2 + stand)
    z = h - (1.1 + 1.24 * cfg["lift"]) * ramp(h, 77, 42)
    grid = stack(x, y, z)
    inner = grid[-1:] * [0.90, 0.89, 1] + [0, 0, -2.8]
    grid = np.concatenate([grid, inner, np.broadcast_to([0, 1, 87], grid[:1].shape)])
    colour = mix(g.color("shadow"), g.color("hair"), 0.86 - 0.39 * u**3 + 0.42 * comb)
    g.rings("Cap", "hair", grid, colors=np.concatenate([colour, 0.61 * colour[-1:], 0.55 * colour[-1:]]))


class Coiffure:
    def __init__(self, layout):
        self.layout = layout
        self.original = {}
        self.cfg = cfg = layout.cfg
        self.face = Face(None, layout.face)
        self.width = layout.face["width"]
        self.part = cfg["part"] * 16
        self.weight = cfg["density"]
        self.fine = cfg["feather"]
        self.lift = cfg["lift"]
        self.length = cfg["length"]
        self.crop = cfg["style"] == "crop"
        self.tie = cfg["style"] == "tail"
        self.long = cfg["style"] == "flow"
        self.outline = np.array(layout.outline)
        self.fringe = cfg["fringe"]
        self.swing = cfg["swing"]
        self.arc = cfg["opening"]
        self.row = cfg["hairline"]
        self.crest = cfg["whorl"] * 13
        layout.whorl = [self.crest, 8, 40 - 2.5 * self.lift]
        layout.part = [self.part, -41, 58 - 4 * self.lift]

    def radius(self, s, t):
        wide = not (self.tie or self.crop)
        fallback = np.interp(
            t,
            [40, 60, 76, 93, 110, 135, 160, 200, 400],
            [8, 39, 46, 51, 54, 59, 55, 59, 78] if wide else [8, 38, 43, 47, 46, 37, 30, 24, 24],
        )
        if len(self.outline):
            axis = self.outline[:, 0]
            influence = ramp(t, axis[0] - 11, axis[0]) * ramp(t, axis[-1] + 10, axis[-1])
            observed = np.interp(t, axis, self.outline[:, 1 if s < 0 else 2])
            fallback += influence * np.clip(observed - fallback, -13, 17)
        w = np.interp(
            t, [40, 48, 60, 75, 91, 108, 119, 130, 148, 165], [1, 26, 37.5, 42, 42, 39.5, 38, 36, 26, 2]
        )
        return max(w * self.width + 2.5, fallback)

    def fit_upper(self, key, p):
        """Carry measured temple widths over the parietal curve.

        A sharp clamp on just the measured rows produces a shelf above
        the ear. Ease the compression into the rest of the fan and limit
        its amplitude to keep the tip and buried root well separated.
        """
        if not len(self.outline) or min(p[:, 2]) >= 83:
            return
        axis = self.outline[:, 0]
        if axis[0] > 82 or axis[-1] < 50:
            return
        x, t = p[:, 0], p[:, 2]
        column = np.where(
            x < 0, np.interp(t, axis, self.outline[:, 1]), np.interp(t, axis, self.outline[:, 2])
        )
        skull = self.face.head(np.clip(t, 42, 89))[0]
        outer = (
            self.width * np.interp(t, [42, 55, 60, 65, 70, 76, 81], [18, 37, 39, 40.5, 41.5, 43, 46]) + 3.2
        )
        target = np.maximum(column, skull + 1.5)
        ease = ramp(t, axis[0] - 29, axis[0] - 14) * ramp(t, 83, 66)
        weight = ramp(abs(x), 15, 37) * ease
        shrink = np.clip(outer - target, 0, 3.6)
        if "Crest" in key:
            # Carry the temple correction over the peak, tapering
            # towards the part, so that the clump remains a single arc.
            top = np.interp(61, axis, self.outline[:, 1 if key[0] == "R" else 2])
            pull = np.clip(self.width * 41.5 - top, 0, 4.5)
            shrink = np.maximum(shrink, pull)
            weight = ramp(abs(x), 12, 31) * ramp(t, 74, 58)
        x -= np.sign(x) * weight * shrink

    def add(
        self,
        k,
        coords,
        zone="fringe",
        rank="primary",
        normal=(0, -1, 0),
        detail=1,
        turn=0,
        tone=1,
        segments=0,
        parent=None,
    ):
        p = np.array(coords, float)
        p[:, 1] *= 1 + (self.cfg["drape"] - 1) * ramp(p[:, 1], -9, 27)
        if zone in ("crown", "back", "temple", "tail"):
            self.fit_upper(k, p)
        if zone == "back" and p[-1, 2] > 167:
            # Route the free ends around the shoulder and uniform, without
            # moving a short bob away from the jaw.
            u = ramp(p[:, 2], 144, 183)
            behind = 54 if self.long or self.layout.jacket else 40 + 14 * ramp(abs(p[:, 0]), 43, 15)
            p[:, 1] += np.maximum(0, behind - p[:, 1]) * u
        if zone == "temple" and p[-1, 2] > 164:
            # A strand over the collar needs space on the near side
            # through a head turn. The back fan passes behind the shoulder.
            u = ramp(p[:, 2], 150, 189)
            limit = 53 if self.layout.jacket else 36
            p[:, 1] -= np.maximum(0, p[:, 1] + limit) * u
        if zone in ("fringe", "temple") and ("Frame" in k or "Silk" in k or "Point" in k):
            self.stand_off(p)
        if parent and self.layout.records[parent]["edited"] and k not in self.layout.overrides:
            self.follow(p, self.original[parent], np.asarray(self.layout.records[parent]["path"]))
        self.original[k] = p
        self.layout.add(k, p, zone, rank, normal, detail, turn, tone, parent)
        if segments and "segments" not in self.layout.annotations.get(k, {}):
            self.layout.records[k]["segments"] = segments

    @staticmethod
    def follow(p, original, edited):
        # Bind each child knot to the closest point of the original parent
        # polyline, then transfer that point's displacement after a guide
        # edit. An explicitly edited child retains its own authored path.
        a = original[:-1, :3]
        v = np.diff(original[:, :3], axis=0)
        delta = p[:, None, :3] - a
        u = np.clip((delta * v).sum(-1) / (v * v).sum(-1), 0, 1)
        rest = a + v * u[..., None]
        idx = np.argmin(np.linalg.norm(p[:, None, :3] - rest, axis=2), axis=1)
        at = np.arange(len(idx)), idx
        phase = (idx + u[at]) / (len(original) - 1)
        axis = np.linspace(0, 1, len(edited))
        p[:, :3] += np.stack([np.interp(phase, axis, c) for c in edited[:, :3].T], axis=1) - rest[at]

    def stand_off(self, p):
        # Hold slender locks a little forward of the actual cheek while
        # allowing their tips to drift free beyond the jaw.
        x, y, t, w, d = p.T
        surface = self.face.surface(x, t)
        front = surface - np.hypot(d, 0.63 * w) - 2.8
        weight = ramp(t, 88, 107) * ramp(t, 151, 132)
        y -= weight * np.maximum(y - front, 0)

    def design(self):
        self.rear()
        self.comb()
        self.mantle()
        if self.tie:
            self.ponytail()
        if self.fringe == "straight":
            self.veil()
        if self.fringe == "sweep":
            self.sweep()
        for s, side in [(-1, "R"), (1, "L")]:
            self.side(s, side)
            self.tendril(s, side)
            self.strays(s, side)
            if not self.tie and not self.long and self.fine > 0.56:
                self.wisps(s, side)
            if self.fringe == "split":
                self.curtain(s, side)

    def rear(self):
        """Comb down from a whorl, turning each fan into its own radial plane."""
        for j in range(-7, 8):
            s = 1 if j >= 0 else -1
            a = abs(j) * pi / 14
            sa, ca = sin(a), cos(a)
            k = abs(j) / 7
            wave = sin(j * 3.72 + 0.5)
            row = []
            end = (81 + 86 * self.length if not self.long else 87 + 240 * self.length) + 2.45 * wave
            if self.crop:
                end = 158 - 22 * k**3 + 2.8 * wave
            if self.tie:
                end = 142 - 24 * k**3 + 1.5 * wave
            for t, r, y, w, d in [
                (45.6, 4, 5, 1.8, 1.25),
                (41.9 - self.lift * 1.77, 14, 20, 4.7, 2.2),
                (47.1, 26, 36, 6.6, 2.45),
                (58.6, 37, 48, 8.3, 2.9),
                (78, 43, 55, 8.8, 3.7),
                (97, 47, 59, 9.1, 4.7),
                (111, 49, 57, 9.2, 5.1),
            ]:
                r *= self.width
                if t >= 57:
                    r = min(r + 4 * ramp(t, 64, 92), self.radius(s, t) - d - 0.9)
                    if self.tie or self.crop:
                        r = min(r, 42 * self.width + 0.5)
                xx = s * r * sa + self.crest * ramp(t, 83, 46)
                yy = 6 + y * ca + 4 * ramp(t, 49, 96) * k**3
                bend = sin(1.59 * j - 0.43) + 0.33 * wave
                u = ramp(t, 40, 103)
                xx += ca * (2.1 * (1 - u) * ramp(y, 5, 24) + 4.5 * bend * u)
                yy += ca * (wave * 2.48 + 1.14 * k) * u
                weight = 1 + 0.148 * wave
                if self.tie:
                    yy -= ramp(t, 65, 103) * 6
                row.append([xx, yy, t + wave * 0.72 + 1.85 * k * ramp(t, 57, 42), w * weight, d * weight])
            if self.crop or self.tie:
                for v, xx, yy, w, d in [
                    (0.37, 0.92, 0.91, 8, 4.8),
                    (0.73, 0.79, 0.74, 6.2, 3.1),
                    (0.89, 0.67, 0.55, 2.95, 2.1),
                    (1, 0.56, 0.43, 0, 0),
                ]:
                    t = 111 + v * (end - 111)
                    row.append(
                        [
                            s * sa * (xx * 41.5 + self.width * wave * v**2) + ca * (1 - v) * 4 * bend,
                            9 + 51 * ca * yy + 6 * k - 3 * v,
                            t,
                            w,
                            d,
                        ]
                    )
            else:
                for v, w, d in [
                    (0.30, 10.6, 6.4),
                    (0.57, 11.8, 7.5),
                    (0.78, 7.8, 4.5),
                    (0.91, 3.8, 2.3),
                    (1, 0, 0),
                ]:
                    t = 111 + v * (end - 111)
                    r = self.radius(s, min(t, 142)) - 6.5 + 1.2 * wave
                    r += 1.4 * sin(3.9 * v) - ramp(v, 0.50, 1) * (18 - 6 * wave)
                    y = 10 + ca * (56 + 4.2 * sin(3.4 * v) - 16 * ramp(v, 0.56, 1)) + 7 * k - 11 * v**3
                    if self.long:
                        r = 51 + 15 * v + self.cfg["waves"] * 9 * sin(3 * pi * v + 0.45 * j)
                        y += ramp(t, 138, 214) * (49 + self.cfg["waves"] * 10 * sin(2 * pi * v + j * 0.26))
                        w *= 1 + 0.20 * v
                    x = s * r * sa + self.swing * (5 if not self.long else 57) * v**1.4
                    # Broad S-bends separate the volumes over the nape.
                    # Stagger the curl and leave fine openings at the hem.
                    x += ca * (bend * (4.5 - 9 * v) + 5.5 * sin(4 * v + 0.51 * j) * v)
                    y += ca * wave * (2.4 + 3.4 * v)
                    w *= 1 + 0.16 * wave
                    d *= 1 - 0.09 * bend
                    if not self.long and v > 0.75:
                        # Turn a broad taper into a fine hooked tip. Keep
                        # the tips offset from the central line at the nape.
                        x -= s * (6 + 3 * k) * v**6
                        y -= (3 + 7 * k) * v**5
                    row.append([x, y, t, w, d])
            key = "Fall" + str(j + 7)
            self.add(
                key,
                row,
                "back",
                "primary" if j % 2 == 0 else "secondary",
                (s * sa, ca, 0),
                1,
                15 * wave,
                0.90 + 0.12 * wave,
                0 if self.tie or self.crop else 3,
            )
            if self.fine > 0.33 and abs(j) < 6 and j % 2 == 0:
                arc = np.array(row[1:], float)
                u = np.linspace(0, 1, len(arc))
                ease = ramp(u, 0.18, 0.51)
                arc[:, 0] += ease * (6.0 * np.sin(6.0 * u + 1.2 * j) + s * sa * 3.3)
                arc[:, 1] += ease * (ca * (4 + 2.0 * wave + 4 * np.sin(u * 3.37)))
                arc[:, 2] += wave * 2.9 * u**2
                arc[:, 3:] *= (0.038 + 0.066 * ease[:, None]) * self.fine
                self.add(
                    "Echo" + str(j + 7), arc, "back", "accent", (s * sa, ca, 0), 0, 0, 1.15, parent=key
                )

    def side(self, s, side):
        """Lift the part, break over the temple and turn the tips behind the ear."""
        cfg = self.cfg
        crop = self.crop
        tuck = cfg["tuck"] in ("both", "left" if s > 0 else "right")
        p = self.part
        root = p if self.fringe != "sweep" else p * 0.86
        peak = 67 - 6 * self.lift
        vol = 1.0 if not crop else 0.7
        for i in range(4):
            # Side ridges run in depth from the forelock over the crown.
            q = i / 3
            start = root * (1 - 0.7 * q) + self.crest * q * 0.7
            r80 = self.radius(s, 80) - 4.9
            r94 = self.radius(s, 94) - 5.4
            r109 = self.radius(s, 109) - 5.6
            k = sin(s * 1.7 + i * 5)
            row = [
                (start - s * 1.3, -32 + q * 39, 59 - 13 * q, 2.1, 1.6),
                (start * 0.8 + s * 5.5, -39 + q * 37, 55 - 14 * q, 5.9, 3.4),
                (start * 0.55 + s * (16 + q * 4), -42 + q * 36, 58 - 10 * q, 8.6, 3.9),
                (start * 0.34 + s * (26 + q * 5), -41 + q * 37, peak - 9 * q, 10.4, 4.0),
                (s * (30 + q * (r80 - 31)), -40 + q * 37, 79 - 4 * q, 10.6, 4.9),
                (s * (37 + q * (r94 - 37)), -34 + q * 39, 93 - 2 * q, 10.3, 5.1),
                (s * (42 + q * (r109 - 42)), -20 + q * 30, 103 + 4 * q, 9.8, 4.6),
            ]
            # Slip side roots under the radial crests. Otherwise the
            # diagonal of the rear bridge cuts across the part in plan.
            row = [
                (x, y, t + (q**1.6) * h, w, d)
                for (x, y, t, w, d), h in zip(row, (1.7, 4.9, 5.8, 5.2, 1.9, 0, 0))
            ]
            if i == 0 and self.fringe == "split":
                row[:4] = [
                    (p - s * 1.5, -38, 66, 1.8, 1.3),
                    (p + s * 4.9, -46.8, 55.7, 7, 4.7),
                    (p * 0.76 + s * 15.4, -46.7, 54.8, 8.5, 4.4),
                    (p * 0.46 + s * 24.9, -43.1, 63.8, 9.4, 4.5),
                ]
            if crop:
                row[4] = (s * (29 + q * (r80 - 30)), -37 + q * 35, 79 - 4 * q, 9.2, 4.3)
                row[5] = (s * (35 + q * (r94 - 34)), -29 + q * 34, 94 - 2 * q, 9.0, 4.65)
                row[6] = (s * (39 + q * (r109 - 37.6)), -16 + q * 26, 104 + 5 * q, 8.1, 4.2)
            if tuck:
                if i == 0:
                    row.extend(
                        [
                            (s * (41 + vol), -8, 109, 5.9, 3.2),
                            (s * 40, 3, 117, 3, 1.9),
                            (s * 39, 12, 123, 0, 0),
                        ]
                    )
                elif crop or self.tie:
                    row.extend(
                        [
                            (s * 43, 7 + 11 * q, 112 + 3 * q, 6.9, 3.6),
                            (s * 42, 15 + 12 * q, 124 + k * 5, 4, 2.2),
                            (s * (38 + 2 * k), 11 + 10 * q, 132 + k * 6, 0, 0),
                        ]
                    )
                else:
                    r = self.radius(s, 126)
                    inner = r - 5.6 - 4.0 * q
                    row.extend(
                        [
                            (s * inner, 2 + q * 16, 117, 9.0, 5.5),
                            (s * (inner - 1), 9 + q * 18, 128, 6.3, 3.7),
                            (s * (inner - 3), 18 + q * 18, 135 + 2 * k, 3.1, 2.4),
                            (s * (inner - 6), 24 + q * 16, 141 + 3 * k, 0, 0),
                        ]
                    )
            else:
                end = 138 if crop else 153 + 9 * self.length if not self.long else 174 + 23 * self.length
                row.extend(
                    [
                        (s * (44 + 4 * q), -16 + q * 20, 118, 9, 5.1),
                        (s * (46 + 6 * q), -13 + q * 17, 132, 6.7, 4),
                        (s * (42 + 5 * q), -16 + 10 * q, end + 3 * k, 0, 0),
                    ]
                )
            self.add(
                side + "Bridge" + str(i),
                row,
                "temple",
                "primary" if i % 2 == 0 else "secondary",
                (s * (0.62 + 0.21 * i), -1 + 0.32 * i, -0.18),
                1,
                s * (9 + 6 * i),
                0.97 + 0.06 * k,
            )
        if not crop:
            # The outside silhouette has a narrow, detached tip. Its root
            # is carried inside the ridge, not suspended above the skull.
            r = self.radius(s, 102) + 1.3 * self.fine
            q = 0.91 if s > 0 else 1.0
            self.add(
                side + "Wing",
                [
                    (p, -28, 52, 2, 1.6),
                    (p * 0.45 + s * 17, -36, 57, 6.2, 3.2),
                    (s * 31, -35, 75, 7.8, 4.2),
                    (s * (self.radius(s, 91) - 8), -28, 91, 6.8, 4.5),
                    (s * (r - 4), -23, 102, 4.6, 3.4),
                    (s * (r - 2), -17, 112, 2.4, 1.9),
                    (s * (q * r - 2), -11, 121 if s < 0 else 117, 0, 0),
                ],
                "temple",
                "secondary",
                (s * 0.75, -0.8, -0.13),
                1,
                -16 * s,
                1.04,
            )
        if not self.tie and not crop:
            end = 81 + 86 * self.length if not self.long else 100 + 196 * self.length
            for i in range(3):
                k = sin(2.55 * i + 0.63 * s)
                r = self.radius(s, 138) - 0.9
                yy = 7 + i * 10.0
                extra = i * 4.8
                point = end + 0.8 + 3.4 * k - 0.3 * i
                xx = r - 7 - i * 1.7
                row = [
                    (s * 28, 7 + 10 * i, 65, 3, 2),
                    (s * 37, yy, 83, 7.4, 3.9),
                    (s * (self.radius(s, 103) - 9 - extra * 0.5), yy + 5, 104, 8.9, 5.7),
                    (s * (self.radius(s, 119) - 6.8 - extra * 0.5), yy + 4, 118, 10.7, 6.7),
                ]
                if self.long:
                    row.extend(
                        [
                            (s * xx, yy + 8, 149, 10, 6.1),
                            (s * (xx + 6), yy + 29, 184, 11, 5.8),
                            (s * (xx + 16 + cfg["waves"] * 11), yy + 40, point * 0.74, 9.8, 7.2),
                            (s * (xx + 17), yy + 45, point, 0, 0),
                        ]
                    )
                else:
                    off = point - 118
                    row.extend(
                        [
                            (s * xx, yy + 2, 118 + 0.43 * off, 10, 6.2),
                            (s * (xx - 2.8), yy - 3, 118 + 0.67 * off, 7.7, 4.2),
                            (s * (xx - 9.1), yy - 7, 118 + 0.88 * off, 3.95, 2.1),
                            (s * (xx - 20.4 + 4.5 * k), yy - 8, point, 0, 0),
                        ]
                    )
                self.add(
                    side + "Roll" + str(i),
                    row,
                    "back",
                    "primary",
                    (s * 0.96, -0.48 + 0.44 * i, 0),
                    1,
                    s * (17 - i * 13),
                    1 + 0.08 * k,
                    2,
                )
            if self.fine > 0.06:
                r = self.radius(s, 137) + 2.25 * self.fine
                self.add(
                    side + "Outcurl",
                    [
                        (s * 40, 12, 92, 1.3, 1.1),
                        (s * (self.radius(s, 111) - 6), 9, 112, 3, 2.7),
                        (s * (r - 3), 6, 128, 2.8, 2.3),
                        (s * (r - 1), 4, 138, 2.4, 1.4),
                        (s * (r - 1), 1, 144, 1.33, 0.85),
                        (s * (r - 6), -2, 154 + 2.6 * s, 0, 0),
                    ],
                    "back",
                    "secondary",
                    (s * 0.61, -0.9, 0),
                    1,
                    12 * s,
                    1,
                )

    def tendril(self, s, side):
        """A narrow sideburn and an independent longer curl in front of it."""
        a = self.cfg["framing"]
        w = self.width
        x = s * 36 * w
        self.add(
            side + "Point",
            [
                (s * 26, -26, 74, 3.5, 1.5),
                (s * 32, -35, 91, 6.1, 3.4),
                (s * 36, -26, 105, 4.3, 3.1),
                (x + s * 1.2, -18, 115, 1.84, 1.6),
                (x - s * 0.38, -17, 125 + 3 * a, 0, 0),
            ],
            "temple",
            "secondary",
            (s * 0.53, -1, 0),
            1,
            7 * s,
            0.77,
        )
        if a < 0.28 or (self.crop and a <= 0.36):
            return
        end = 113 + (53 if self.tie else 49) * a
        tip = 4.4 * a
        n = 1.1 if self.fringe != "straight" else 0.50
        reach = 1.0 if self.fringe == "straight" else -0.36
        row = [
            (s * 17, -31, 58, 1.5, 1.2),
            (s * 23, -43, 75, 3.8 * n, 2.6 * n),
            (s * 29, -45, 94, 3.8 * n, 2.9 * n),
            (x - s * 2, -36, 108, 2.4 * n, 2.0 * n),
            (x - s * (2.3 + reach), -36, 108 + (end - 108) * 0.31, 1.96 * n, 1.68 * n),
            (x - s * 4, -36, 108 + (end - 108) * 0.53, 1.62 * n, 1.38 * n),
            (x - s * (2.1 + reach * tip), -32, 108 + (end - 108) * 0.76, 1.35 * n, 0.95 * n),
            (x - s * (0.5 + reach * tip * 1.75), -32, 108 + (end - 108) * 0.91, 0.86 * n, 0.64 * n),
            (x - s * (3.0 + reach * tip * 1.55), -32 + 4 * reach, end + 1.2 * s, 0, 0),
        ]
        if self.fringe == "straight":
            self.add(
                side + "Swathe",
                [
                    (s * 11, -34, 57, 2.1, 1.5),
                    (s * 18, -49, 64, 5.3, 3.7),
                    (s * 23, -52, 75, 5.1, 3.3),
                    (s * 27, -51, 89, 4.1, 2.6),
                    (s * 29, -45, 105, 2.65, 1.9),
                    (s * 28, -40, 121, 1.4, 1.2),
                    (s * 27, -40, 136, 0.65, 0.53),
                    (s * 23, -42, 144, 0, 0),
                ],
                "temple",
                "secondary",
                (s * 0.43, -0.9, -0.1),
                1,
                s * 12,
                1.13,
            )
            self.add(
                side + "SweepOut",
                [
                    (s * 18, -36, 63, 1.1, 1.0),
                    (s * 29, -45, 86, 1.9, 1.46),
                    (s * 34, -36, 110, 1.65, 1.32),
                    (s * 36, -23, 128, 1.35, 1.01),
                    (s * 44, -22, 143, 0.64, 0.51),
                    (s * 48, -19, 155, 0.37, 0.33),
                    (s * 43, -19, 169, 0, 0),
                ],
                "temple",
                "secondary",
                (s * 0.28, -1, 0),
                1,
                -s * 4,
                1.1,
            )
        self.add(
            side + "Frame",
            row,
            "temple",
            "secondary",
            (s * 0.42, -1, 0),
            1,
            s * 20,
            1.05,
            2 if a > 0.56 else 0,
        )
        if self.fine > 0.4:
            for i in range(1 + int(a > 0.79)):
                curve = np.array(row[1:], float)
                u = np.linspace(0, 1, len(curve))
                curve[:, 0] += s * (1 if i else -1) * (2 + 3.9 * np.sin(u * 4.2)) * u
                curve[:, 1] -= 2.1 * np.sin(2.7 * u)
                curve[:, 2] -= u * (5 + 6 * i)
                curve[:, 3:] *= 0.23
                self.add(
                    side + "Silk" + str(i),
                    curve,
                    "temple",
                    "accent",
                    (0, -1, 0),
                    0,
                    s * 16,
                    1.1,
                    parent=side + "Frame",
                )

    def curtain(self, s, side):
        # Work from the shape of the forehead opening outwards, with a
        # second, tighter strand peeling across the brow on the inside.
        p = self.part
        c = self.arc
        open_cut = ramp(c, 13, 21)
        h = 85 + 0.80 * (self.row - 85)
        loose = 1 - open_cut
        line = (self.cfg["bangs"] - 1.0) * 36
        apex = h - 22 - self.lift * 7
        tip = 105 + line + 1.3 * s
        half = 16 + open_cut * 4
        # The root starts in the skull and turns back to suggest a natural part.
        self.add(
            side + "Curtain",
            [
                (p - s * 0.7, -41, h - 6, 1.5, 1.4),
                (p + s * 1.1, -51, h - 9, 4.3, 3.6),
                (p + s * 3.0, -54, h - 14, 5.1, 4.2),
                (p + s * 8.3, -54, h - 21, 6.5, 5.8),
                (p * 0.84 + s * 15, -54, apex + 2.4, 8.0, 5.65),
                (p * 0.47 + s * 22, -54, apex + 8.4, 9.34, 5.7),
                (s * (half + 9), -51, 81, 9.5, 5.0),
                (s * (half + 13.2), -45, 94, 8.3, 4.5),
                (s * 36.5, -37, 104, 6.3, 4.3),
                (s * 42, -28, 110, 4.4, 3.8),
                (s * 45, -19, 115, 2.7, 1.9),
                (s * 43, -13, 121, 0, 0),
            ],
            "fringe",
            "primary",
            (s * 0.27, -1, -0.29),
            1,
            -20 * s,
            1,
        )
        if loose > 0.18:
            self.add(
                side + "Curl",
                [
                    (p + s * 0.4, -42, h - 5, 1.7, 1.6),
                    (p + s * 2.4, -52.3, h - 9, 3.5, 2.4),
                    (p * 0.8 + s * 7.2, -55.2, h - 15, 5.9, 4.2),
                    (p * 0.6 + s * 12, -55.6, h - 16, 5.1, 3.65),
                    (p * 0.3 + s * (c + 3.6), -56, h - 8, 4.2, 3.2),
                    (s * (c + 2.4), -55, 89 + 0.51 * (h - 85), 2.1, 1.51),
                    (s * (c + 0.25), -54, 97, 1.24, 0.82),
                    (s * (c - 3.2), -54, tip, 0, 0),
                ],
                "fringe",
                "secondary",
                (0, -1, -0.45),
                1,
                -9 * s,
                1.17,
            )
            self.add(
                side + "Taper",
                [
                    (p + s * 6, -45, 69, 1.3, 1.3),
                    (s * 16, -55, 76, 2.7, 2.0),
                    (s * (c + 5.3), -54, 90, 1.35, 1.0),
                    (s * (c + 7.1), -53, 99, 0.94, 0.64),
                    (s * (c + 12.9), -48, tip + 2.7, 0, 0),
                ],
                "fringe",
                "secondary",
                (0, -1, 0),
                1,
                s * 4,
                0.89,
            )
        self.add(
            side + "Root",
            [
                (p, -36, h - 23, 3.3, 2.8),
                (p + s * 14, -46, h - 17, 10.5, 5.1),
                (p + s * 13, -49, h - 11, 8.1, 3.5),
                (p + s * 6, -49.8, h - 6.7, 5.1, 1.9),
                (p, -50.8, h - 1.7, 0, 0),
            ],
            "fringe",
            "secondary",
            (0, -1, 0),
            1,
            s * 8,
            0.51,
        )

    def veil(self):
        """Open a translucent-looking fringe with real negative space.

        The stems follow a common comb direction. At light densities the
        remaining tapered pairs can be much narrower than an eyelash.
        """
        p = self.part
        density = self.weight
        for j in range(-5, 6):
            s = -1 if j < 0 else 1
            r = abs(j) / 5
            u = j / 5
            wave = sin(j * 4.84 + 1.3)
            end = 111.0 + 3.1 * wave - 6.0 * r + (self.cfg["bangs"] - 1.0) * 31
            taper = (0.05 + density * 0.92) * (1 - 0.26 * abs(wave))
            xx = u * 27
            bend = sin(0.95 * j + 0.37)
            tip = xx + 1.47 * wave - 3.0 * bend + 1.1 * s
            keys = [
                [p + u * 1.5, -32, 57, 1.3, 1.4],
                [p + 7 * u, -45, 60, 3.7, 2.6],
                [p * 0.72 + 16 * u, -52, 68, 5.1, 2.9],
                [p * 0.55 + u * 21 + 1.2 * bend, -55 + 4 * r, 78 + 1.4 * wave, 4.4 - 0.58 * r, 2.3],
                [
                    p * 0.28 + u * 23 + 1.97 * bend,
                    -55 + 5 * r,
                    84 + 2.92 * wave,
                    4.5 * taper + 0.85 * r,
                    1.82 * taper + 0.32,
                ],
                [u * 25 + 2.24 * bend, -54 + 6 * r, 96, 3.1 * taper + 0.23 * r, 1.22 * taper],
                [
                    xx + 0.68 * bend + 0.74 * wave,
                    -54 + 7 * r,
                    96 + (end - 96) * 0.67,
                    1.16 * taper,
                    0.82 * taper,
                ],
                [tip, -54 + 6 * r, end, 0, 0],
            ]
            key = "Veil" + str(j + 5)
            self.add(
                key,
                keys,
                "fringe",
                "primary" if j % 2 == 0 else "secondary",
                (s * 0.23, -1, -0.1),
                1,
                s * 16,
                1.0 + 0.09 * wave,
            )
            if self.fine > 0.24:
                for i in range(1 + int(self.fine > 0.72 and j % 3 == 1)):
                    path = np.array(keys[2:], float)
                    path[:, 0] += (1 if i else -1) * np.array([0, 1.1, 1.93, 2.16, 2.06, 1.98 + wave])
                    path[:, 1] += [0, -0.75, -1.15, -1.25, -1.18, -0.93]
                    path[:, 2] += sin(2.3 * j + i) * np.array([0, 0, 1.0, 1.9, 2.1, 2.55])
                    path[:, 3:] = np.array(
                        [[0.35, 0.24], [0.54, 0.37], [0.33, 0.29], [0.18, 0.14], [0.10, 0.095], [0, 0]]
                    ) * (0.6 + 0.44 * self.fine)
                    self.add(
                        "Silk" + str(j + 5) + str(i),
                        path,
                        "fringe",
                        "accent",
                        (0, -1, 0),
                        0,
                        4 * wave,
                        1.14,
                        parent=key,
                    )

    def sweep(self):
        """Comb the part across one brow, then behind the far temple."""
        s = 1 if self.part <= 0 else -1
        p = -max(6, abs(self.part))
        for j in range(8):
            u = j / 7
            k = sin(2.23 * j)
            end = (self.cfg["bangs"] - 1) * 34 + 107.7 + k * 1.35
            w = 0.47 + 0.54 * self.weight
            row = np.array(
                [
                    [p, -34, 57, 1.8, 1.4],
                    [p + 3 + 6 * u, -46, 62 - 8 * u, 6.3, 3.4],
                    [p + 4 + 17 * u, -51, 74 - 10 * u, 7.9 * w, 4.1],
                    [p + 5 + 24 * u, -54 - 1.8 * u, 88 - 10 * u, 6.51 * w, 3.1],
                    [p + 9 + 29 * u, -54 - 1.6 * u, 98 - 9 * u, 4.5 * w, 2.5],
                    [p + 14 + 31 * u, -53 + 9 * u, 104 - 5 * u, 2.73 * w, 1.9],
                    [p + 19.3 + 30 * u, -52 + 14 * u, end - 1 + 1.2 * u, 1.42 * w, 1.05],
                    [p + 24 + 29 * u, -50 + 25 * u, end + 2.8 * u, 0, 0],
                ],
                float,
            )
            row[:, 0] *= s
            name = "Wave" + str(j)
            self.add(
                name,
                row,
                "fringe",
                "primary" if j % 3 == 0 else "secondary",
                (s * u * 0.29, -1, -0.18),
                1,
                s * (-17 + 25 * u),
                0.97 + 0.1 * k,
            )
            if self.fine > 0.2:
                path = row[2:].copy()
                path[:, 0] -= s * np.array([0, 1.8, 2.65, 4.3, 5, 4.3])
                path[:, 1] -= np.array([0, 1.4, 2, 1.8, 1.6, 1.0])
                path[:, 2] += np.array([0, 0, 1.25, 1.65, 1.83, 2.1]) * (0.82 + 0.39 * k)
                path[:, 3:] *= 0.165
                self.add(
                    "Trace" + str(j), path, "fringe", "accent", (0, -1, 0), 0, 8 * k, 1.17, parent=name
                )
                if self.fine > 0.72 and j < 5:
                    path[:, 0] -= s * np.array([0, 1.0, 2.02, 2.74, 1.24, -0.4])
                    path[:, 1] -= np.array([0, 0.2, 0.7, 1, 0.8, 0.75])
                    path[:, 2] += np.array([0, 0, 0.57, 1.3, 1.6, 1.9])
                    path[:, 3:] *= 0.56
                    self.add(
                        "Fibre" + str(j), path, "fringe", "accent", (0, -1, 0), 0, 6 * k, 1.5, parent=name
                    )
        under = [
            (p, -35, 56, 2, 1.8),
            (p + 9, -44, 69, 8, 4),
            (p + 22, -49, 83, 12, 3.6),
            (p + 34, -45, 93, 10.9, 3.2),
            (p + 46, -35, 103, 6.8, 3.8),
            (p + 51, -18, 111, 4.3, 2.8),
            (p + 52, -9, 117, 0, 0),
        ]
        self.add(
            "Under",
            [(x * s, y, t, w, d) for x, y, t, w, d in under],
            "fringe",
            "secondary",
            (s * 0.39, -1, 0),
            1,
            s * 16,
            0.87,
        )
        for i in range(3):
            h = i * 3
            row = [
                (p, -32, 53, 2, 1.8),
                (p - 4, -43, 60, 4.5, 3.6),
                (p - 9, -48, 75, 7.2, 4.6),
                (p - 13 - h, -43 + 1.7 * i, 90, 6, 4.1),
                (-33 - h * 0.8, -31 + 4 * i, 103, 4.1, 2.4),
                (-35 - h * 0.73, -9 + 3.8 * i, 115 + i * 2, 0, 0),
            ]
            self.add(
                "Comb" + str(i),
                [(x * s, y, z, w, d) for x, y, z, w, d in row],
                "temple",
                "secondary",
                (-s * 0.41, -1, 0),
                1,
                6 * i,
                1,
            )

    def ponytail(self):
        """A high fountain turning into an inward kick. All sections use the knot chain."""
        for j in range(-5, 6):
            a = j * pi / 10
            s = 1 if j >= 0 else -1
            k = sin(j * 3.81 + 0.56)
            dx = sin(a)
            dy = cos(a)
            length = 79 + 108 * self.length + 6 * k + 3.8 * sin(1.71 * j)
            row = [
                (0, 39, 44, 1.4, 1.5),
                (12 * dx, 46 + 5 * dy, 34, 6, 5.6),
                (20 * dx, 53 + 9 * dy, 33 + 3 * k, 9, 6.7),
                (28 * dx, 61 + 15 * dy, 49 + 3 * k, 9.8, 7.6),
                (32 * dx, 67 + 19 * dy, 74, 11, 7.9),
            ]
            for v, r, w, d in [
                (0.26, 38, 10, 8.5),
                (0.52, 40, 9.5, 7.3),
                (0.73, 43, 8, 5.8),
                (0.88, 39, 4.9, 4),
                (1.0, 29, 0, 0),
            ]:
                # Allow for the thickness of the bundled strands behind
                # the ears. The last part of the tail can turn freely.
                width = self.radius(s, min(144, 74 + (length - 74) * v))
                offset = self.swing * 58 * v
                r = min(r, width - 7.5 - 0.6 * s * offset) if len(self.outline) else r
                x = dx * (r + 1.7 * k) + offset
                x -= s * (6.8 + 4.4 * k) * v**7
                y = 66 + dy * 21 + 4 * k - 21 * v**2
                row.append([x, y, 74 + (length - 74) * v, w, d])
            self.add(
                "Tail" + str(j + 5),
                row,
                "tail",
                "secondary" if j % 2 else "primary",
                (dx, dy, 0),
                1,
                12 * s,
                0.95 + k * 0.07,
            )
        for s, side in [(-1, "R"), (1, "L")]:
            self.add(
                side + "Flip",
                [
                    (s * 30, 14, 78, 2, 1),
                    (s * 39, 10, 95, 6.1, 4.6),
                    (s * 42, 12, 113, 6, 5),
                    (s * 44, 13, 128, 5, 4),
                    (s * 48, 12, 134, 2.6, 2.1),
                    (s * 53, 10, 133, 0, 0),
                ],
                "back",
                "secondary",
                (s * 0.62, -0.94, 0),
                1,
                16 * s,
                1.06,
            )

    def crown_surface(self, x, y):
        """First intersection above the actual superelliptic cranium."""
        low = np.full_like(x, 42.0)
        high = np.full_like(x, 81.0)
        for _ in range(14):
            t = (low + high) * 0.5
            r, f, b, power = self.face.head(t)
            z = (2 * y - b - f) / (b - f)
            outside = (x / r) ** 2 + abs(z) ** np.where(z < 0, 2 / power, 2.0) > 1
            low = np.where(outside, t, low)
            high = np.where(outside, high, t)
        return (low + high) * 0.5

    def comb(self):
        """From a compact spiral, spread over the temples and turn into the fall."""
        controls = []
        xy = []
        t = np.array([0, 0.11, 0.24, 0.41, 0.60, 0.76, 0.89, 0.967, 1])
        turn = np.sin(t * pi)
        for s, side in ((-1, "R"), (1, "L")):
            for j in range(7):
                # Shorten the part towards the back. Each flank leaves
                # it at its own angle. A shared turn around the whorl
                # avoids a ladder of horizontal, mirrored seams.
                a = (-1.33, -0.945, -0.508, -0.04, 0.426, 0.93, 1.393)[j] + s * 0.057
                k = sin(s * 1.7 + 2.17 * j)
                root = (-23, -12.5, -5, 1, 5.8, 10, 12)[j]
                share = ramp(root, -23, 8)
                ox = self.part * (1 - share) + self.crest * share + 0.62 * k
                oy = root + k + 1.2 * s
                dx, dy = s * cos(a), sin(a)
                x = ox * (1 - t) ** 1.4 + 41.6 * self.width * dx * t + 0.61 * self.part * (1 - share) * t
                y = oy * (1 - t) + t * (5.8 + 52.7 * dy)
                x += (dx * (1 - share) * 3.2 - dy * (1.87 + k)) * turn
                y += (dx * 3.8 + k * 1.48 - 2.8 * (1 - share)) * turn
                xy.append((x, y))
                controls.append((side + "Crest" + str(j), dx, dy, k))
        x, y = np.moveaxis(np.asarray(xy), 1, 0)
        # Solve all sides in one vectorized pass. Tilt each ribbon
        # towards its own horizon and bury the crossing ends.
        surface = self.crown_surface(x, y)
        for i, (key, dx, dy, k) in enumerate(controls):
            rise = 4.74 + 2.47 * self.lift + 0.46 * k
            z = surface[i] - rise * np.array([0.02, 0.81, 0.98, 1, 1.05, 1.05, 0.83, 0.35, -0.57])
            z[1:-1] = 0.56 * z[1:-1] + 0.22 * (z[2:] + z[:-2])
            w = np.array([1.38, 3.51, 5.26, 7.68, 9.29, 10.7, 10.47, 6.8, 0]) * (1 + 0.07 * k)
            depth = np.array([1.1, 1.45, 1.6, 1.87, 2.2, 2.44, 2.71, 2.31, 0])
            track = np.stack([x[i], y[i], z, w, depth], axis=1)
            self.add(
                key, track, "crown", "secondary", (dx * 0.50, dy * 0.54, -0.98), 1, k * 5, 1 + 0.04 * k
            )

    def mantle(self):
        """Bridge the whorl and side ridges across the parietal curve."""
        for side, s in (("L", 1), ("R", -1)):
            for j in range(3):
                k = j / 2
                sway = sin(s + 1.1 * j)
                x = self.crest
                w = self.width
                row = [
                    (x + 2 * s, 7 + 6 * k, 44, 1.5, 1.31),
                    (x * 0.72 + 10 * w * s, 8 + 16 * k, 39.61 - 2.1 * self.lift + 4 * k, 5.5, 2.6),
                    (x * 0.53 + 20 * w * s, 8 + 25 * k, 41.98 - 1.7 * self.lift + 6 * k, 8.3, 2.6),
                    (x * 0.28 + 31 * w * s, 7 + 30 * k, 48 + 7.1 * k + 0.54 * sway, 8.7, 3.2),
                    (s * (38.4 - 4 * k) * w, 6 + 31 * k, 58 + 6 * k, 8.7, 3.3),
                    (s * (42 - 5 * k) * w, 7 + 30 * k, 76 + 4 * k, 8.0, 3.5),
                    (s * (43 - 5 * k) * w, 9 + 26 * k, 90 + 4 * k, 5.2, 2.57),
                    (s * (40 - 3 * k) * w, 12 + 21 * k, 104 + 3 * k, 0, 0),
                ]
                self.add(
                    side + "Arc" + str(j),
                    row,
                    "crown",
                    "secondary",
                    (s * 0.71, k * 0.48, -0.78),
                    1,
                    s * 8,
                    0.99 + 0.05 * sway,
                )

    def wisps(self, s, side):
        """Sketch an outer arc around the ear, with air below its crest."""
        for j in range(2 if self.crop else 3):
            k = sin(j * 1.83 + 0.45 * s)
            arc = (0.69 if self.crop else 0.86) + 0.31 * k
            below = 0 if self.crop else 35 * self.length
            r = self.radius(s, 99)
            spread = self.radius(s, 138)
            xend = 31 - 3 * j if self.crop else spread - 16 + 6 * k
            row = np.array(
                [
                    (self.part * 0.78 + s * 9, -32 + 5 * j, 57, 1.3, 1.0),
                    (s * 29, -35 + 8 * j, 69 + 3 * k, 0.95, 0.74),
                    (s * (self.radius(s, 84) - 3 + 1.73 * k), -23 + 7 * j, 85 + 1.2 * k, 0.67, 0.55),
                    (s * (r + 1.54 * k), -17 + 6 * j, 100, 0.51, 0.44),
                    (s * (self.radius(s, 111) - 2.7 + 3.6 * k), -7 + 6 * j, 114 + 2 * k, 0.34, 0.32),
                    (s * (self.radius(s, 123) - 3 + 3.1 * k), 4 + 6 * j, 125 + 0.27 * below, 0.26, 0.25),
                    (s * (spread - 3 + 4.2 * k), 4 + 3 * j, 133 + 0.58 * below, 0.22, 0.17),
                    (s * (xend + 4.7), 4 + 5 * j, 138 + 0.87 * below, 0.15, 0.13),
                    (s * xend, 3 + 5 * j, 145 + below + 3.6 * k, 0, 0),
                ],
                float,
            )
            row[:, 3:] *= arc
            self.add(side + "Wisp" + str(j), row, "back", "accent", (s, -0.5, 0), 0, s * 7, 1.10 + 0.28 * k)

    def shoulder(self, s, side):
        """The front edge of a long bob turns towards the collar."""
        end = 154 + 12 * self.length
        for j in range(3):
            k = sin(j * 3.7 + 0.78 * s)
            u = j / 2
            x = self.radius(s, 131)
            row = np.array(
                [
                    (s * 31, -7 + 6 * j, 83, 1.7, 1.3),
                    (s * (self.radius(s, 101) - 12), -9 + 4 * j, 102, 4, 3.1),
                    (s * (self.radius(s, 123) - 8 - 3 * u), -6 + 4 * j, 121, 5.3, 3.2),
                    (s * (x - 13 + 2 * k), -9 + 4 * j, 140 + 2 * k, 5.6, 3.4),
                    (s * (x - 18.8 + 2 * k), -14 + 3 * j, 140 + (end - 140) * 0.45, 4.7, 2.8),
                    (s * (x - 23 + 2.2 * k), -21 + 2 * j, 140 + (end - 140) * 0.78, 3.1, 2.3),
                    (s * (x - 27 + 2.2 * k), -24 + j, 140 + (end - 140) * 0.93, 1.81, 1.32),
                    (s * (x - 33 + 3 * k), -24, end + 1.15 * k, 0, 0),
                ],
                float,
            )
            row[:, 3:] *= 0.32 if j == 0 else 0.17
            self.add(
                side + "Drape" + str(j),
                row,
                "temple",
                "secondary",
                (s * 0.67, -0.83, 0),
                1,
                10 * s,
                1.06,
                2,
            )
            if self.fine > 0.47:
                row[:, 0] += s * np.array([0, 1, 3, 3, 4, 3.6, 1.7, 2.1]) * (1 if j % 2 == 0 else -1)
                row[:, 1] -= 2.7
                row[:, 2] += np.array([0, 0, 0, 0, 1, 2, 3.5, 1.2])
                row[:, 3:] *= 0.14
                self.add(
                    side + "Drift" + str(j),
                    row,
                    "temple",
                    "accent",
                    (s * 0.67, -0.83, 0),
                    0,
                    9 * s,
                    1.28,
                    parent=side + "Drape" + str(j),
                )

    def strays(self, s, side):
        """Narrow arcs echo the body of the cut and open into spaces at the hem."""
        f = self.fine
        if f < 0.08:
            return
        if self.crop:
            for i in range(4):
                n = i / 3
                k = sin(2.7 * i + 0.6 * s)
                row = [
                    (s * 36, 10 + 8 * n, 86, 1.5, 1.25),
                    (s * (42 + 2 * n), 9 + 6 * n, 104, 3.3, 2.8),
                    (s * (43 - 3 * n), 10 + 12 * n, 119, 2.5, 1.9),
                    (s * (38 - 6 * n), 8 + 13 * n, 131 + k * 2, 1.9, 1.25),
                    (s * (32 - 7 * n), 7 + 16 * n, 137 + 7 * n, 1.26, 0.9),
                    (s * (28 - 8 * n), 4 + 14 * n, 141 + 11 * n + 1.6 * k, 0.71, 0.55),
                    (s * (28 - 9 * n + 1.3 * k), 1 + 13 * n, 146 + 10 * n + 2.6 * k, 0, 0),
                ]
                self.add(side + "Nape" + str(i), row, "back", "accent", (s, -0.5, 0), 0, s * 20, 1.06)
        if not self.crop and not self.tie and not self.long and self.length > 1.1:
            self.shoulder(s, side)
        if self.tie:
            return
        # The longer accents over the ear echo, then diverge from, the
        # blocking curves. They attach to the same deformation chain.
        if self.crop:
            return
        for i in range(int(3.6 * f)):
            if self.cfg["clips"] != "none" and s > 0:
                continue
            a = sin(2.7 * i + s * 0.75)
            k = 1 if i % 2 else -1
            end = 118 + 4 * f + 5 * a
            x = self.radius(s, 102)
            y = -21 + 1.2 * k
            row = [
                (self.part * 0.6 + s * 8, -32, 53, 0.79, 0.66),
                (s * (21 + 3 * k), -43, 66, 0.83, 0.7),
                (s * (31 + 4 * k), -43, 83 + a * 3, 0.68, 0.59),
                (s * (x - 12 + 4 * k), -36 + 5 * k, 95 + 3 * a, 0.57, 0.41),
                (s * (x - 6 + 7 * k), y - 7, 102 + 2 * a, 0.44, 0.31),
                (s * (x - 5 + 8 * k), y, 110 + 2 * a, 0.27, 0.25),
                (s * (x - 9 + 4 * k), y + 10, end, 0, 0),
            ]
            row = np.array(row, float)
            row[:, 3:] *= 0.37
            self.add(
                side + "Air" + str(i),
                row,
                "temple",
                "accent",
                (s * 0.51, -1, 0),
                0,
                -6 * s,
                1.03 + 0.16 * a,
            )
        if self.long:
            return
        end = 81 + 86 * self.length
        for i in range(int(1 + 4 * f)):
            a = sin(i * 5.4 + s * 2)
            u = (i % 3) / 2
            k = i % 2
            x = self.radius(s, 137)
            span = end - 109
            row = [
                (s * 35, 8 + 9 * u, 76, 1.1, 0.96),
                (s * (self.radius(s, 99) - 8), 5 + 7 * u, 99, 1.2, 1.15),
                (s * (self.radius(s, 112) - 4), 9, 113, 1.13, 0.97),
                (s * (x - 4 + 4 * a), 3 - 6 * u, 109 + span * 0.34, 0.87, 0.77),
                (s * (x - 2 + 5 * a), 1 - 12 * u, 109 + span * 0.57, 0.78, 0.64),
                (s * (x - 6 + 5 * a), -1 - 13 * u, 109 + span * 0.78, 0.61, 0.44),
                (s * (x - 15 + 7 * a), -2 - 15 * u, 109 + span * 0.94, 0.46, 0.31),
                (s * (x - 26 + 10 * a), -2 - 13 * u, end + 2.8 * a, 0, 0),
            ]
            row = np.array(row, float)
            row[:, 3:] *= 0.37 if self.fringe == "straight" else 0.63
            row[1:, 1] += 6.5
            row[1:, 0] -= s * 1.9
            self.add(
                side + "Lace" + str(i),
                row,
                "back",
                "accent",
                (s * 0.57, -1, 0),
                0,
                s * 24,
                1.15 + 0.15 * k,
                parent=side + "Roll0",
            )
