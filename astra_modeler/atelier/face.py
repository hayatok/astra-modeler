# SPDX-License-Identifier: GPL-3.0-or-later
"""Cranial planes and a curved, clipped eye and mouth aperture. All features live in 3D."""

import numpy as np

from ..character.geometry import angles, mix, rgb, section, stack
from . import facial_forms
from .geometry import bell, ramp, ribbon, stroke
from .style import Look

# Down, half width, anterior/posterior limits, exponent of frontal curvature.
PROFILE = [
    (42, 0, 7, 7, 1.0),
    (44, 16, -11, 23, 1.0),
    (50, 29, -26, 40, 1.0),
    (60, 37.5, -40, 52, 1.0),
    (74, 42, -48.5, 58, 0.94),
    (88, 42, -50, 59, 0.83),
    (102, 40, -50, 57, 0.78),
    (110, 39, -49, 54, 0.74),
    (117, 38, -48.2, 50, 0.71),
    (124, 37, -48, 43, 0.71),
    (130, 36, -48.3, 34, 0.75),
    (135, 34, -49, 25, 0.78),
    (141, 31, -49.0, 16, 0.82),
    (146, 27.7, -48.6, 4.0, 0.85),
    (151, 22.7, -46.8, -6.0, 0.88),
    (157, 14.6, -43, -18, 0.92),
    (161, 8.6, -41.8, -28, 0.95),
    (163, 5.7, -40.6, -31.1, 0.99),
    (164, 3.9, -39.5, -33.0, 1.0),
    (164.75, 1.9, -38.1, -35.2, 1.0),
    (165, 0, -37, -37, 1.0),
]
EXPRESSIONS = {
    "Blink": {"blink": 1.0},
    "Joy": {"smile": 1.0, "mouth": 1.0, "brow": -0.08, "lift": 1.0},
    "Rest": {"smile": 0.18, "mouth": 0.0},
    "Concern": {"smile": -0.73, "mouth": 0.11, "brow": -0.92},
    "Resolve": {"smile": -0.14, "mouth": 0.0, "brow": 0.97},
    "Look.L": {"gaze": 1.0},
    "Look.R": {"gaze": -1.0},
}


GAZE_SPAN = 3.54


class Face:
    def __init__(self, g, params, state=None, *, style=None):
        self.look = Look(style)
        self.g = g
        self.p = {**params, **EXPRESSIONS.get(state, {})}
        self.blink = self.p.get("blink", 0.0)
        self.joy = self.p.get("lift", 0.0)
        self.row = self.p["eye_level"]
        self.tip = 131.8 + self.p["nose_level"]
        self.chin = 165.0 + self.p["chin_length"]
        self.profile = np.array(PROFILE, dtype=float)
        self.profile[:, 0] += (self.chin - 165) * ramp(self.profile[:, 0], 146, 165)
        self.iris_row = 117.4 + self.row + self.p["iris_level"]
        self.lips_row = self.p["mouth_level"]
        self.center = 19.5 * self.p["spacing"]
        self.half = min(10.95 * self.p["eyes"], 34.0 * self.p["width"] - self.center)
        self.slant = 1.16 + self.p["tilt"]
        self.lidheight = 11.6864 * self.p["opening"]
        self.iris_x = self.center - self.p["iris_inset"]
        # Keep a measured upper rim separate from lash thickness. Within very
        # narrow openings the pupil stays between the moving lids.
        u = (self.iris_x - self.center) / self.half
        upper, lower = self.bounds(u, 0.0)
        self.iris_row = float(np.clip(self.iris_row, upper + 0.49, lower - 0.49))

    def head(self, t):
        r, f, b, power = np.moveaxis(section(self.profile, t), -1, 0)
        r = r * self.p["width"] * (1 + (self.p["jaw"] - 1) * ramp(t, 125, 153))
        # Cheek breadth peaks below the outer eye and blends out before
        # reaching the mouth. Upper sockets and chin remain independent.
        r *= 1 + (self.p["cheeks"] - 1) * 0.54 * bell(t, 135, 10)
        f = f - self.p["chin"] * ramp(t, 149, 162)
        b = b - self.p["chin"] * ramp(t, 149, 162)
        r *= 1 + (self.p["chin_round"] - 1) * ramp(t, 150, self.chin - 1)
        # Smooth the underside to a rounded chin rather than a flat seam
        # at the pole. Width and depth converge to the same tip.
        d = np.clip((self.chin - t) / 0.25, 0, 1)
        gain = np.sqrt(d) - d
        r += gain * 1.9 * self.p["chin_round"] * self.p["jaw"] * self.p["width"]
        f -= gain * 1.1
        b += gain * 1.8
        # Broad planes under the orbits keep the far eye legible in a turn
        # without billboarding or camera-dependent geometry.
        power *= 1 + (self.p["face_plane"] - 1) * bell(t, 118, 23)
        return r, f, b, power

    def relief(self, x, t):
        ax = np.abs(x)
        bridge = 2.94 * self.p["nose_bridge"] * bell(t, self.tip - 5.8, 10.5) * bell(x, 0, 4.0)
        tip = 6.05 * bell(t, self.tip, 4.5) * bell(x, 0, 3.88)
        ala = 1.3 * bell(t, self.tip + 2.1, 2.4) * bell(ax, 3.0, 2.7)
        sockets = 1.7 * bell(t, 116 + self.row, 8.7) * bell(ax, self.center, 12)
        cheeks = 1.51 * self.p["cheeks"] ** 3 * bell(t, 129.5 + self.row * 0.5, 10.0) * bell(ax, 20, 12.0)
        lip = 1.16 * bell(t, 145 + self.lips_row, 2.05) * bell(x, 0, 7.6) + 0.83 * bell(
            t, 151.0 + self.lips_row, 2.1
        ) * bell(x, 0, 6.0)
        return sockets - cheeks - self.p["nose"] * (tip + bridge + ala) - lip

    def surface(self, x, t):
        r, f, b, power = self.head(t)
        c = np.sqrt(np.clip(1 - (x / np.maximum(0.001, r)) ** 2, 0, 1))
        return (b + f) * 0.5 - (b - f) * 0.5 * c**power + self.relief(x, t) * ramp(c, 0.03, 0.40)

    def face_y(self, x, t):
        return self.surface(x, t) + facial_forms.cheek(self, x, t)

    def skull(self):
        # Densify only the front half for the bridge and lip curve.
        g = self.g
        n = g.q(74, 112)
        front = np.linspace(-np.pi / 2, np.pi / 2, n + 1)
        a = np.r_[front, np.linspace(np.pi / 2, 3 * np.pi / 2, g.q(21, 36))[1:-1]][None, :]
        x, y, v, c = facial_forms.skull_rows(self, a, n)
        p = stack(x, y, v)
        p[[0, -1]] = p[[0, -1], :1]
        col = self.skin(x, v, c)
        g.rings("Head", "skin", p, colors=col)
        g.pin("Chin", [0, -37 - self.p["chin"], self.chin], "Head")
        g.pin("Nose", [0, self.surface(0, self.tip), self.tip], "Head")

    def skin(self, x, v, c):
        g = self.g
        ax = np.abs(x)
        hue = (
            0.48 * bell(ax, 22, 12.4) * bell(v, 129.0 + self.row * 0.5, 6.9) * self.p["blush"]
            + 0.155 * bell(ax, 18, 13) * bell(v, 110 + self.row, 4.1)
            + 0.045 * bell(v, self.tip, 4) * bell(x, 0, 4.0)
            + 0.12 * bell(v, 147 + self.lips_row, 5) * bell(x, 0, 9.0)
            + 0.11 * bell(v, 102, 13) * bell(ax, 30, 12.0)
        )
        col = mix(
            g.color("skin"),
            g.color("rose"),
            hue * ramp(c, 0.04, 0.55) * self.look.blend(ink=0.08, cel=0.045, wash=0.78, jewel=1.13),
        )
        light = bell(x, 0, 30) * bell(v, 130, 31) * ramp(c, 0.07, 0.90)
        light *= np.clip(np.mean(g.color("skin")) * 1.47, 0, 1)
        col = mix(
            col, rgb("FFF4DE"), 0.20 * light * self.look.blend(ink=0.0, cel=0.04, wash=0.28, jewel=0.48)
        )
        if self.look.jewel or self.look.wash:
            # Diffuse pigment around the orbit belongs to the skin. The
            # sharp lash itself moves with the eyelid, including blinks.
            u = (ax - self.center) / self.half
            top, low = self.bounds(u, 0)
            weight = (0.86 * self.look.jewel + 0.55 * self.look.wash) * ramp(c, 0.06, 0.53)
            corner = bell(u, 0.88, 0.41) * bell(v, 118 + self.row, 4.83)
            lid = bell(v, top - 1.11, 3.65) * bell(u, 0.3, 0.94)
            line = bell(v, low + 0.49, 1.79) * bell(u, 0.48, 0.90)
            shade = mix(g.color("lip"), g.color("brow"), 0.59)
            col = mix(col, shade, weight * (0.59 * lid + 0.29 * corner + 0.28 * line))
        return col

    def ear(self, g):
        # Make the lobule, helical rim and the recessed concha from the
        # same shell. A second ridge follows the inner wall into the bowl.
        x = 36.3 * self.p["width"]
        f = g.child("Ear", at=[x, -1.0, 126], rotate=[6, -3, 54])
        a = angles(g.q(26, 38))[None, :]
        r, z, tone = np.array(
            [
                (0, 5.6, 0.20),
                (0.57, 4.3, 0.13),
                (0.87, 1.9, 0.05),
                (0.99, -0.83, 0.03),
                (1.0, -2.26, 0.03),
                (0.93, -4.50, 0.05),
                (0.842, -5.95, 0.03),
                (0.771, -6.45, 0.035),
                (0.701, -6.19, 0.055),
                (0.645, -5.44, 0.33),
                (0.60, -4.93, 0.74),
                (0.55, -4.51, 0.79),
                (0.49, -4.54, 0.52),
                (0.4, -4.43, 0.54),
                (0.31, -4.26, 0.68),
                (0.18, -4.01, 0.86),
                (0, -3.8, 0.98),
            ]
        ).T[:, :, None]
        s, c = np.sin(a), np.cos(a)
        lobe = ramp(c, -0.15, -0.86)
        rim = ramp(r, 0.62, 0.97)
        side = 1.1 + r * (8.45 * s * (0.96 + 0.155 * c) + 1.93 * c) - 0.56 * lobe * r
        row = -r * (11.6 * c + 0.65 * s + 0.28 * c * c)
        y = z - 1.17 * s * r + 1.27 * rim * lobe - 0.93 * r * (1.0 - rim) * lobe
        shadow = mix(g.color("rose"), g.color("brow"), 0.52)
        colour = mix(g.color("skin"), shadow, tone * (1.0 - 0.62 * lobe))
        if self.look.jewel:
            colour = mix(colour, g.color("lip"), self.look.jewel * (0.31 * tone + 0.063))
            colour = mix(
                colour, rgb("FFF0D7"), 0.54 * self.look.jewel * bell(r, 0.763, 0.05) * bell(s, 0.4, 0.65)
            )
        if self.look.ink or self.look.cel:
            colour = mix(
                colour, g.color("ink"), bell(r, 0.60, 0.043) * (0.78 * self.look.ink + 0.53 * self.look.cel)
            )
        f.rings("Shell", "skin", stack(side, y, row), colors=colour)
        fold = [
            [0.3, -4.64, -4.6],
            [2.35, -4.9, -5.12],
            [4.03, -5.45, -4.10],
            [4.1, -5.45, -2.13],
            [2.88, -5.23, -0.77],
            [2.34, -4.80, 2.10],
            [0.42, -4.64, 4.0],
        ]
        f.cord(
            "Fold",
            "skin",
            fold,
            [0.0, 0.59, 0.94, 1.05, 0.84, 0.61, 0.0],
            depth=[0.0, 1.12, 1.57, 1.45, 1.19, 0.76, 0.0],
            axis=[1, 0, 0],
            steps=3,
            n=7,
            colors=mix(g.color("skin"), g.color("rose"), 0.21),
        )

    def bounds(self, u, blink=None):
        k = np.clip(u, -1, 1)
        w = np.maximum(0.000001, 1 - k * k)
        m = 118.0 + self.row - k * self.slant
        balance = self.p["lid_balance"]

        def arch(power, peak):
            # Match the quarter-span station exactly, then ease the last
            # part of the curve into a finite tangent at each canthus.
            bulge = (0.75**power - 0.75) / 0.1875
            return w * (1 + bulge * k * k) * (1 + peak * k)

        upper = m - self.lidheight * balance * arch(0.77 * self.p["lid_curve"], self.p["lid_peak"])
        lower = m + self.lidheight * (1 - balance) * arch(
            0.75 * self.p["lower_curve"], self.p["lower_peak"]
        )
        shut = 0.32 * upper + 0.68 * lower
        b = self.blink if blink is None else blink
        return (1 - b) * upper + b * (shut - 0.07), (1 - b) * lower + b * (shut + 0.07)

    def eye_y(self, x, t):
        return facial_forms.cornea(self, x, t)

    def aperture(self, g):
        n = g.q(20, 32)
        u = -np.cos(np.linspace(0.041, np.pi - 0.041, n))[:, None]
        x = self.center + self.half * u
        upper, lower = self.bounds(u, 0.0)
        v = np.linspace(0, 1, g.q(10, 15))[None, :]
        t = upper + (lower - upper) * v
        back = self.blink * 0.87
        p = stack(x, self.eye_y(x, t) + back, t)
        hue = 0.88 * bell(v, 0.035, 0.28) + 0.26 * np.abs(u) ** 5 + 0.12 * (1 - v)
        color = mix(g.color("sclera"), rgb("9A7F92"), hue * self.look.blend(ink=0.065, cel=0.59, wash=0.67))
        if self.look.wash or self.look.jewel:
            weight = self.look.wash * 0.76 + self.look.jewel
            color = mix(color, g.color("skin"), weight * 0.22)
            color = mix(color, g.color("brow"), weight * (0.50 * bell(v, 0.015, 0.34) + 0.31 * abs(u) ** 3))
            color = mix(
                color, g.color("glint"), weight * 0.26 * bell(v, 0.68, 0.26) * bell(abs(u), 0.63, 0.27)
            )
        thickness = 2.0 + 4.25 * np.maximum(0, 1 - u * u) * (4 * v * (1 - v))
        ribbon(g, "Sclera", "sclera", p, p + stack(0, thickness, 0), color)
        self.iris(g)
        self.lids(g)

    def lids(self, g):
        # A pair of curved lids wraps over a fixed-size iris. The Blink
        # target only changes depth on the eyeball, so an independent
        # gaze morph can never invert a column of the iris.
        u = -np.cos(np.linspace(0, np.pi, g.q(29, 39)))[:, None] * 1.043
        x = self.center + self.half * u
        w = np.clip(1 - u * u, 0, 1)
        v = np.linspace(0, 1, g.q(8, 12))[None, :]
        opened = self.bounds(u, 0)
        shut = self.bounds(u, 1)
        for i, (key, s) in enumerate((("LidTop", 1), ("LidBottom", -1))):
            edge = (1 - self.blink) * opened[i] + self.blink * shut[i]
            anchor = opened[i] - s * ((1.25 if i == 0 else 0.68) + 0.42 * w)
            t = anchor * (1 - v) + (edge + s * (0.10 + 0.13 * self.blink)) * v
            # The fold at the fixed boundary sinks into the facial surface.
            proud = 0.71 * np.sin(v * 1.62) ** 0.84 - 0.31 * (1 - v) ** 3
            proud = proud - 1.22 * ramp(abs(u), 0.996, 1.043)
            # The margin wraps into the rim of the socket at each
            # canthus. A rolled inner edge is proud of the cornea.
            shift = (0.81 * u * u - 0.04) * v**1.35
            roll = (0.25 if i == 0 else 0.10) * np.sin(v * np.pi)
            proud = proud - shift + roll - 0.72 * (1 - v) - (0.22 if i == 1 else 0.0) * w
            seated = 0.16 + 0.91 * w**0.62 - (1 - v) * 1.12
            proud = proud * (1 - self.blink) + seated * self.blink
            p = stack(x, self.face_y(x, t) - proud, t)
            # Borrow the head's paint at the seam. Vertex colours are
            # static in glTF, so sample an intermediate position.
            row = anchor * (1 - v) + (0.52 * opened[i] + 0.48 * shut[i]) * v
            radius = self.head(row)[0]
            cosine = np.sqrt(np.maximum(0, 1 - (x / radius) ** 2))
            tint = self.skin(x, row, cosine)
            tint = mix(
                tint,
                g.color("rose"),
                (
                    0.18 + 0.37 * self.look.jewel + 0.16 * self.look.wash
                    if i == 0
                    else 0.046 + 0.24 * self.look.jewel + 0.1 * self.look.wash
                )
                * v**1.88
                * self.look.blend(ink=0.06, cel=0.04, wash=0.64),
            )
            ribbon(g, key, "skin", p, p + [0, 1.2, 0], tint)

    @property
    def iris_radius(self):
        return min(5.75 * self.p["iris"], self.half - 0.65)

    @property
    def iris_height(self):
        return self.iris_radius * self.p["iris_aspect"]

    def iris_grid(self, cx, columns, rows):
        """Clip the curved iris for both the eye mesh and the design-stage camera."""
        rx = self.iris_radius
        ry = self.iris_height
        x0 = max(cx - rx, self.center - self.half + 0.22)
        x1 = min(cx + rx, self.center + self.half - 0.22)
        # Clip the iris to the aperture in the actual curved surface. A
        # constant vertex order is retained across gaze and blink shape keys.
        q = np.linspace(0, 1, columns)[:, None]
        x = x0 + (x1 - x0) * (0.00013 + 0.99974 * q)
        u = (x - cx) / rx
        v = np.linspace(0, 1, rows)[None, :]
        extent = ry * np.sqrt(np.maximum(0.0001, 1 - u * u))
        upper, lower = self.bounds((x - self.center) / self.half, 0.0)
        low = np.maximum(upper, self.iris_row - extent)
        high = np.maximum(low + 0.013, np.minimum(lower, self.iris_row + extent))
        t = low + (high - low) * v
        return x, t, u, v

    def highlight(self, cx, sign):
        rx = self.iris_radius
        size = self.p["glint_size"] * rx / 5.75
        room = self.half - 1.12 * size - 0.38
        x = self.center + np.clip(cx + sign * self.p["glint_x"] * rx - self.center, -room, room)
        lo, hi = self.bounds((x - self.center) / self.half, 0)
        row = self.iris_row + self.p["glint_y"] * self.iris_height
        return x, np.clip(row, lo + 0.74 * 1.17 * size, hi - 0.68 * 1.17 * size)

    def iris(self, g):
        s = 1.0 if ".L." in g.prefix else -1.0
        gaze = s * self.p.get("gaze", 0.0)
        cx = self.iris_x + gaze * GAZE_SPAN
        rx = self.iris_radius
        ry = self.iris_height
        x, t, u, v = self.iris_grid(cx, g.q(23, 36), g.q(18, 29))
        z = (t - self.iris_row) / ry
        radius = np.sqrt(u * u + z * z)
        col = mix(g.color("iris_top"), g.color("iris"), ramp(z, -0.33, 0.42))
        col = mix(col, g.color("iris_light"), 0.81 * bell(z, 0.68, 0.32) * bell(u, 0, 0.68))
        light = 0.29 * bell(radius, 0.69, 0.16) * (0.35 + 0.65 * np.cos(21 * np.arctan2(z, u)))
        col = mix(col, g.color("iris_light"), light * ramp(z, -0.54, 0.26))
        col = mix(col, g.color("iris_top"), ramp(radius, 0.78, 0.96) * 0.93)
        pupil = (
            np.sqrt((u / 0.277) ** 2 + ((z + 0.018) / (0.277 * self.p["pupil_aspect"])) ** 2)
            / self.p["pupil_size"]
        )
        col = mix(col, mix(g.color("pupil"), g.color("ink"), 0.41), 1 - ramp(pupil, 0.815, 1.06))
        col = mix(
            col,
            mix(g.color("ink"), rgb("22213B"), 0.24),
            (0.54 - 0.23 * bell(u, 0, 0.30)) * (1 - ramp(z, -0.32, -0.05)),
        )
        col = mix(col, g.color("ink"), 0.22 * bell(v, 0, 0.21))
        y = self.eye_y(x, t) - 0.34 + self.blink * 0.87
        p = stack(x, y, t)
        ribbon(g, "Iris", "iris", p, p + [0, 1.1, 0], col)
        g.pin("Center", [cx, float(self.eye_y(cx, self.iris_row) - 0.34), self.iris_row], "Iris")
        for k, (dx, dz, w, h, color) in enumerate(
            [
                (self.p["glint_x"] * s, self.p["glint_y"], 1.12, 1.17, "glint"),
                (0.69 * s, 0.21, 0.49, 0.25, "glint"),
                (-0.65 * s, 0.29, 0.34, 0.24, "glint"),
                (0.08 * s, 0.61, 0.29, 0.24, "iris_light"),
            ]
        ):
            gain = self.p["glint_size"] * rx / 5.75
            if not k and self.look.cel:
                # A single readable white pool instead of separate glints.
                gain *= 1 + 0.135 * self.look.cel
            if k:
                # Keep a small, valid cap even at zero lustre. Move unused
                # secondary reflections under the curved cornea below.
                gain *= max(
                    0.22,
                    self.look.blend(
                        cel=0.22, ink=0.25, wash=0.62, jewel=1.06, control=self.look.eye_lustre
                    ),
                )
            if k == 0:
                gain *= 1 - 0.23 * self.look.wash - 0.09 * self.look.ink
            if k:
                gain *= 1 + 0.75 * self.look.wash
            w, h = w * gain, h * gain
            room = self.half - w - 0.38
            if k and gaze and (self.look.ink or self.look.cel):
                # A recessed cap at the taper of a narrow eye can cross
                # the lid when looking all the way to the side. Keep it
                # within the central corneal arc, behind the visible iris.
                room = min(room, self.half * (1 - 0.43 * abs(gaze) * (self.look.ink + self.look.cel)))
            xx = self.center + np.clip(cx + dx * rx - self.center, -room, room)
            lo, hi = self.bounds((xx - self.center) / self.half, 0.0)
            zz = np.clip(self.iris_row + dz * ry, lo + 0.74 * h, hi - 0.68 * h)
            if k == 0:
                xx, zz = self.highlight(cx, s)
            a = angles(g.q(16, 24) if self.look.jewel else g.q(14, 20))[None, :]
            r = np.array([0.0, 1.0, 0.87, 0.0])[:, None]
            if self.look.jewel:
                # Four long tips and short curved flanks. Bend the entire
                # cap to the eye, including its occluded back and the pole.
                star = (abs(np.cos(a)) ** 0.68 + abs(np.sin(a)) ** 0.68) ** (-1 / 0.68)
                r = r * (1 + self.look.jewel * (star * (1.37 if k == 0 else 1.1) - 1))
            if self.look.wash:
                r = r * (1.0 + self.look.wash * (0.084 * np.sin(a * 3) + 0.061 * np.cos(a * 4)))
            x = xx + w * r * np.cos(a)
            t = zz + h * r * np.sin(a)
            y = self.eye_y(x, t) + np.array([0.2, -0.44, -0.56, -0.66])[:, None] + self.blink * 0.87
            if k:
                y += 0.64 * (
                    1
                    - np.clip(self.look.blend(cel=0, ink=0, wash=0.72, control=self.look.eye_lustre), 0, 1)
                )
            g.rings("Light" + str(k), color, stack(x, y, t))

    def brow_x(self, u):
        mid = self.center + self.p["brow_offset"]
        span = min(self.half * self.p["brow_span"], 0.97 * mid, 36.5 * self.p["width"] - mid)
        return mid + span * u

    def brow_row(self, u):
        return (
            103.0
            + self.row
            + self.p["brow_level"]
            - 1.65 * self.joy
            - 1.21 * u
            + 2.39 * self.p["brow_arch"] * u * u
            - self.p["brow"] * u * 3.1
            + 0.7 * self.p["brow"]
            # The inner tip may turn up while the body of the brow stays
            # almost horizontal. Keep this art direction out of the 3-point fit.
            - self.p["brow_hook"] * np.clip((-u - 0.38) / 0.62, 0, 1) ** 2 * (1 - self.joy)
        )

    def lash_height(self, u):
        arc = np.maximum(0, 1.0 - u * u)
        return (
            (1 - self.blink * 0.34)
            * self.p["lash"]
            * arc**0.26
            * (2.02 + 0.95 * u)
            * self.look.blend(cel=1.07, wash=1.25, jewel=1.18, ink=1.12)
        )

    def wing_tip(self):
        outer = self.center + self.half
        t = self.bounds(1.0)[0] - self.p["wing_lift"]
        # Distal fibres are free of the skin but anchored at the canthus.
        return outer + 5.35 * self.p["wing"], t

    def wing_depth(self, x, t):
        limit = self.center + self.half * 0.94
        return self.face_y(np.minimum(x, limit), t) - 1.31 + 0.24 * np.maximum(x - limit, 0)

    def lashes(self, g):
        params = self.p
        look = self.look
        color = mix(g.color("ink"), g.color("brow"), 0.10 * look.blend(cel=0.0, ink=0.02, wash=1.9))
        for k in ["Upper", "Lower", "Fold", "Brow"]:
            n = g.q(24, 38)
            u = (
                np.sin(np.linspace(-np.pi / 2, np.pi / 2, n))
                if k in ("Upper", "Lower")
                else np.linspace(-1, 1, n)
            )
            x = self.center + u * self.half
            a, b = self.bounds(u)
            if k == "Upper":
                width = 0.5 * self.lash_height(u)
                t = a - width + 0.16
                role = "ink"
            elif k == "Lower":
                t = b + 0.01
                width = (1.0 - u * u) ** 0.31 * (0.145 + 0.082 * u)
                width *= look.blend(cel=1.5, ink=1.19, wash=0.84, jewel=1.32)
                role = "mouth"
            elif k == "Fold":
                t = a - self.lash_height(u) - 1.36 - 0.18 * u
                width = (1.0 - u * u) ** 0.93 * 0.158 * look.blend(cel=0.45, ink=0.86, wash=1.4)
                role = "brow"
            else:
                x = self.brow_x(u)
                t = self.brow_row(u)
                width = (1 - u * u) ** 0.56 * (0.85 - 0.36 * u) * params["brow_weight"]
                role = "brow"
            y = self.face_y(x, t) - (1.04 if k == "Upper" else 0.9 if k == "Lower" else 0.49)
            if k in ("Upper", "Lower", "Fold"):
                y -= (
                    self.blink
                    * (0.36 if k == "Upper" else 0.34 if k == "Lower" else 0.73)
                    * np.maximum(0.0, 1 - u**2) ** 0.36
                )
            if k in ("Upper", "Lower"):
                y += (0.83 if k == "Upper" else 0.73) * u * u - 0.046
            path = stack(x, y, t)
            shade = (
                color
                if role == "ink"
                else mix(g.color(role), g.color("skin"), 0.19 if k != "Brow" else 0.021)
            )
            if k == "Brow":
                # A thin highlight through the middle keeps a broad, light
                # brow from reading as the same hard stroke as the lashes.
                band = np.asarray([0.31, 0.20, 0.04, 0.05, 0.49, 0.13, 0.07, 0.21])[None, :]
                shade = mix(shade, g.color("ink"), band + 0.07 * (0.5 - u[:, None]))
            if k == "Lower":
                shade = mix(
                    g.color("brow"), g.color("skin"), (0.11 + 0.48 * ramp(u, -0.22, -0.92))[:, None]
                )
                shade = mix(
                    shade, g.color("ink"), look.blend(start=0, cel=0.95, ink=0.93, jewel=0.4, wash=0.09)
                )
            if k == "Fold":
                shade = mix(shade, g.color("skin"), 0.88 * look.cel + 0.14 * look.wash)
                shade = mix(shade, g.color("ink"), 0.95 * look.ink)
            if k == "Brow":
                shade = mix(shade, g.color("ink"), look.ink * 0.50)
                # Darken the contour of the brow and keep the softer fill
                # inside. Its edges travel with the brow expression.
                rim = np.array([1, 0.02, 0, 0.02, 1, 0.02, 0, 0.02])[None, :]
                shade = mix(shade, g.color("ink"), rim * (0.93 * look.cel + 0.38 * look.jewel))
                if look.wash:
                    shade = mix(shade, g.color("skin"), 0.14 * look.wash)
                if look.ink:
                    seam = abs(np.cos(32 * u[:, None] + np.arange(8)[None, :] * 0.81)) ** 8
                    shade = mix(shade, g.color("skin"), 0.22 * look.ink * look.texture * seam)
            if k == "Upper" and (look.wash or look.jewel):
                ridge = np.asarray([0, 0.02, 0.27, 0.96, 0.21, 0.02, 0.22, 0.9])[None, :]
                glint = bell(u[:, None], -0.3, 0.24) + 0.47 * bell(u[:, None], 0.51, 0.12)
                shade = mix(shade, g.color("skin"), 0.071 * look.wash)
                shade = mix(shade, g.color("ink"), 0.7 * look.jewel)
                shade = mix(
                    shade, rgb("B4A7EC"), ridge * (0.05 + 0.22 * glint) * (0.65 * look.wash + look.jewel)
                )
                shade = mix(shade, g.color("lip"), ramp(u[:, None], -0.52, -1.0) * 0.36 * look.jewel)
            if k in ("Lower", "Fold") and look.jewel:
                shade = mix(shade, g.color("brow"), 0.63 * look.jewel)
                shade = mix(shade, g.color("lip"), 0.12 * look.jewel)
            if k in ("Lower", "Fold") and look.wash:
                shade = mix(shade, g.color("brow"), 0.36 * look.wash)
            # Flatten the stroke in depth while the visible line tapers at the corners.
            g.cord(k, role, path, width, width * 0.65, axis=[0, 0, 1], steps=1, n=8, colors=shade)
        if look.jewel or look.wash:
            # A crease parallel to the upper lash, with a narrow rim on
            # the exposed lower lid. Reuse the evaluated lid curve for
            # each morph. Avoid tracking an independent line by hand.
            for i, (start, end) in enumerate(((-0.69, 0.34), (0.14, 0.88), (-0.72, -0.23))):
                q = np.linspace(0, 1, 18)
                u = start + (end - start) * q
                x = self.center + self.half * u
                a, b = self.bounds(u)
                t = (a - self.lash_height(u) - 0.45) if i == 0 else b + 0.28
                d = self.face_y(x, t) - 0.88 - self.blink * 0.22 * np.maximum(0, 1 - u**2) ** 0.36
                path = stack(x, d, t)
                w = np.sin(np.pi * q) ** 0.86 * (0.156 if i == 0 else 0.114)
                w[[0, -1]] = 0
                light = mix(g.color("skin"), g.color("glint"), look.wash * 0.35 + look.jewel * 0.94)
                g.cord(
                    "Gleam" + str(i), "glint", path, w, w * 0.65, steps=1, n=5, axis=[0, 0, 1], colors=light
                )
        # Extra ink at the tail is a separate tapered stroke, so the
        # visible white aperture and the fitted outer corner stay intact.
        if look.jewel or look.ink or look.wash:
            for i, origin in enumerate(
                (-0.65, -0.53, -0.36, -0.17, -0.02, 0.13, 0.24, 0.41, 0.53, 0.65, 0.75, 0.85)
            ):
                x = self.center + self.half * origin
                length = 1.21 + 0.47 * np.sin(3.91 * i) + 0.73 * (1 + origin)
                length *= 1 + 0.23 * look.jewel
                base = self.bounds(origin)[0] - 0.48 * self.lash_height(origin)
                q = np.linspace(0, 1, 8)
                xx = x + q * (1.78 + 2.14 * origin + 0.37 * np.sin(4.35 * i))
                t = base - length * q**1.86 - self.lash_height(origin) * 0.15 * q
                t += self.blink * length * 1.31 * q**1.26
                root = 0.96 + 0.44 * self.blink - 0.59 * origin * origin
                depth = 0.78 + 0.42 * origin - 0.22 * self.blink
                path = stack(xx, self.wing_depth(xx, t) + 1.31 - root - depth * np.sin(q * 1.76), t)
                radius = (
                    (0.121 + 0.053 * origin)
                    * (1 + 0.77 * look.jewel + 0.66 * look.wash + 0.23 * look.ink)
                    * (1 - q**1.1)
                    * max(0.28, look.amount)
                    * (1 - 0.55 * self.blink)
                )
                g.cord("Feather" + str(i), "ink", path, radius, steps=1, n=5)
        # A continuous outer sweep starts on the upper lid, turns at the
        # corner, then releases in the tangent plane rather than wrapping
        # behind the ear. A high arc and a drooping corner remain distinct.
        tip_x, tip_t = self.wing_tip()
        s = np.linspace(0.0, 1.0, 14)
        for i, (u, reach, lift, weight) in enumerate(
            (
                (0.76, 1.0, 0.0, 1.04),
                (0.70, 0.45, 1.27, 0.62),
                (0.48, 0.36, 2.72, 0.41),
                (0.07, 0.21, 2.83, 0.19),
            )
        ):
            start = self.center + self.half * u
            row = self.bounds(u)[0] - 0.42 * self.lash_height(u)
            end_x = tip_x if i == 0 else start + self.half * reach * params["wing"] ** 0.54
            end_t = tip_t if i == 0 else row - lift - params["wing_lift"] * 0.34
            if i > 0:
                end_x += look.jewel * (1.11 - 0.20 * i) + look.wash * 0.42
                end_t -= (1.1 * look.jewel + 0.48 * look.wash) * (1.18 if i == 1 else 0.67)
            x = start + (end_x - start) * s
            t = (
                row
                + (end_t - row) * s
                + np.sin(np.pi * s) * ((0.48 if i == 0 else 0.74) + 0.48 * look.jewel)
            )
            t -= self.blink * s**2 * 0.89
            y = self.wing_depth(x, t)
            y -= self.blink * 0.39 * (1 - s)
            w = (1 - s) ** 0.89 * (0.83 + 0.53 * np.sin(s * np.pi)) * weight * params["lash"]
            emphasis = look.blend(cel=1.5 if i < 3 else 0.58, ink=0.76, wash=1.17, jewel=1.48)
            w *= (1 - 0.45 * self.blink) * emphasis
            tint = g.color("ink")
            if look.wash or look.jewel:
                ridge = np.array([0.01, 0.06, 0.31, 0.73, 0.53, 0.08, 0.02])[None, :]
                tint = mix(tint, g.color("brow"), ridge * look.jewel * bell(s[:, None], 0.5, 0.28))
                tint = mix(tint, g.color("skin"), 0.092 * look.wash)
            g.cord(
                "Wing" + str(i),
                "ink",
                stack(x, y, t),
                w,
                0.49 * w,
                axis=[0, 0, 1],
                steps=1,
                n=7,
                colors=tint,
            )
        tail = (
            [-0.32, -0.16, 0.03, 0.19, 0.33, 0.45, 0.56, 0.72, 0.84, 0.91]
            if look.wash or look.jewel or look.ink
            else [0.16, 0.38, 0.56, 0.73, 0.85]
        )
        for i, u in enumerate(tail):
            x = self.center + self.half * u
            t = self.bounds(u)[1]
            q = np.linspace(0, 1, 5)
            xs = x + (0.43 + 1.61 * u + 0.26 * np.sin(2.8 * i)) * q**1.24
            spread = (0.79 + 0.34 * u + 0.28 * np.sin(3.5 * i)) * (
                1 + 0.45 * look.jewel + 0.36 * look.ink + 0.56 * look.wash
            )
            ts = t + spread * q**0.79 - 0.12
            stroke(
                g,
                "Silk" + str(i),
                "brow",
                stack(
                    xs,
                    self.face_y(xs, ts)
                    - 0.84
                    + 0.62 * u * u
                    - self.blink * 0.29 * (1 - q)
                    - 0.59 * q**0.65,
                    ts,
                ),
                (0.103 + 0.036 * u)
                * (1 - q**1.5)
                * (1 - self.blink * 0.75)
                * look.blend(cel=0.71, ink=1.32, wash=1.25, jewel=1.55),
            )

    def makeup(self, g):
        for i in range(7):
            x = 16.6 + 1.94 * i
            xs = x + np.linspace(0.71, -0.71, 5)
            t = 129.6 + self.row * 0.70 - i * 0.16 + np.linspace(-1.4, 1.4, 5)
            path = stack(xs, self.face_y(xs, t) - 0.19, t)
            g.cord(
                "Flush" + str(i),
                "rose",
                path,
                [0, 0.068, 0.082, 0.063, 0],
                depth=[0, 0.29, 0.41, 0.31, 0],
                axis=[1, 0, 0],
                steps=1,
                n=5,
                colors=mix(
                    g.color("skin"),
                    g.color("rose"),
                    self.p["blush"] * 0.46 * self.look.blend(cel=0, ink=0, wash=0.60, jewel=1.04),
                ),
            )
        x, t = 24.0, 126.3 + self.row * 0.7
        g.oval("Spark", "glint", [x, self.face_y(x, t) - 0.26, t], [0.24, 0.22, 0.20], n=8)

    def mouth_curve(self, x):
        """Corners, upper edge and aperture in head space, shared with the fitter."""
        smile = self.p["smile"]
        opening = self.p["mouth"]
        wide = (7.56 + 1.15 * opening + 0.48 * max(0.0, smile)) * self.p["mouth_width"]
        gap = 1 - x * x
        # Keep the lip centre fixed as the corners rise. The bow joins
        # the corners without changing their measured position.
        lift = 2.42 * smile - 1.60 * opening + 1.14 * self.joy
        bow = gap * (1 - bell(x, 0, 0.165)) * self.p["lip_bow"] * (1 - opening)
        lo = 146.1 + self.lips_row - 3.0 * opening - lift * x**2 - bow
        capacity = max(4.2, min(12.5, self.chin - 146.1 - self.lips_row - 1.0))
        h = 0.15 * gap**0.62 + opening * capacity * gap ** self.p["mouth_shape"]
        return x * wide, lo, h

    def lips(self):
        g = self.g.child("Lip")
        opening = self.p["mouth"]
        look = self.look
        x = np.linspace(-0.985, 0.985, g.q(33, 47))[:, None]
        xx, lo, h = self.mouth_curve(x)
        v = np.array([0, 0.05, 0.064, 0.17, 0.186, 0.29, 0.32, 0.46, 0.68, 0.88, 0.97, 1.0])[None, :]
        # Row stations follow the arcs of the teeth and tongue. All
        # expression targets reuse this topology and the same pigment.
        t = lo + h * v * (1 + (1.0 - v) * x**2 * (0.72 + 0.38 * bell(v, 0.40, 0.17)))
        enamel = ramp(abs(x), 0.83, 0.76) * ramp(v, 0.05, 0.064) * ramp(v, 0.186, 0.17)
        tongue = ramp(abs(x), 0.90, 0.71) * ramp(v, 0.29, 0.32)
        color = mix(rgb("672B29"), rgb("FF8872"), tongue * (0.72 + 0.28 * v))
        color = mix(color, rgb("FFF8EE"), enamel)
        if look.cel:
            # A slim dark crescent between the teeth and tongue reads
            # clearly even in a thumbnail. Follow the enamel and jaw arc
            # through the Joy morph. Keep the original aperture and keys.
            rear = mix(g.color("ink"), g.color("mouth"), 0.58)
            rose = mix(rgb("D6605D"), g.color("lip"), 0.35)
            cross = ramp(abs(x), 0.87, 0.61) * ramp(v, 0.33, 0.47)
            fill = mix(rear, rose, cross)
            color = mix(color, mix(fill, rgb("FFFAF5"), enamel), look.cel)
        color = mix(color, g.color("mouth"), ramp(v, 0.97, 1) * 0.77)
        if look.ink:
            paper = mix(rgb("151515"), rgb("FFFFFF"), enamel)
            paper = mix(paper, rgb("999999"), tongue * 0.73)
            color = mix(color, paper, look.ink)
        y = facial_forms.oral(self, g, x, xx, t, v, color)
        # Feather two rounded volumes into the cheek surface. The band
        # lies below the lip line and follows the mouth through all morphs.
        q = np.linspace(0.0, 1.0, 6)[None, :]
        inner = (1 - np.abs(x) ** 1.62) ** 0.78
        for label, edge, amount, tone in (
            ("Cupid", lo, -1.14 - 0.29 * bell(abs(x), 0.26, 0.14), 0.72),
            ("Vermilion", lo + h, 2.68, 0.93),
        ):
            amount *= look.blend(cel=1.04, ink=1.38, wash=1.36, jewel=1.44)
            row = edge + amount * inner * q * (1 - 0.61 * opening)
            proud = facial_forms.lip_roll(x, q, label)
            panel = stack(xx, self.face_y(xx, row) - proud, row)
            shade = tone * self.p["lip_tint"] * ramp(q, 0.95, 0.30) * ramp(abs(x), 0.96, 0.38)
            light = mix(g.color("skin"), rgb("FFF4DE"), 0.102)
            solid = tone * self.p["lip_tint"] * ramp(q, 1, 0.82) * ramp(abs(x), 0.99, 0.75)
            painted = look.cel + 0.54 * look.jewel + 0.43 * look.wash + 0.66 * look.ink
            shade = shade * (1 - painted) + solid * painted
            shade *= look.blend(ink=0.36, wash=1.06, jewel=1.22, control=look.lip_colour)
            light = mix(light, g.color("skin"), look.cel)
            tint = mix(light, g.color("lip"), shade)
            if look.jewel:
                tint = mix(
                    tint, rgb("FFD8C0"), look.jewel * 0.32 * bell(q, 0.41, 0.24) * bell(x, -0.45, 0.22)
                )
            ribbon(g, label, "lip", panel, panel + [0, 0.9, 0], tint)
        path = stack(xx[:, 0], y[:, 0] - 0.25, lo[:, 0])
        u = x[:, 0]
        w = (0.18 + 0.198 * bell(abs(u), 0.92, 0.11) - 0.043 * bell(u, -0.17, 0.20)) * (1 - u * u) ** 0.23
        w *= look.blend(cel=1.16, ink=1.38, wash=0.84, jewel=1.05)
        tone = mix(g.color("mouth"), g.color("ink"), ramp(abs(u), 0.43, 0.95) * 0.6)
        line = mix(tone, g.color("skin"), 0.18 * bell(u, -0.06, 0.16))
        g.cord("Line", "mouth", path, w, colors=line[:, None, :], steps=1, n=8)
        # Frame the open smile with a tapered inner contour. Keep it just
        # behind the upper ink when closed, including expression morphs.
        bottom = (lo + h)[:, 0]
        rim = stack(xx[:, 0], self.face_y(xx[:, 0], bottom) - 0.83, bottom)
        width = (0.054 + 0.128 * opening) * (1 - u * u) ** 0.32 * (0.66 + 0.66 * abs(u))
        g.cord("Lower", "mouth", rim, width, colors=tone[:, None, :], steps=1, n=6)
        # A cast wedge grazes the skin below the volume of the lower lip.
        # It follows the morph curve, with clearance from the chin tip.
        if look.amount:
            x = np.linspace(-1, 1, 17)
            _, mid, depth = self.mouth_curve(0.0)
            row = (
                mid
                + depth
                + look.blend(cel=3.74, ink=4.41, wash=4.34, jewel=4.79, start=3.9) * (1 - 0.63 * opening)
            )
            clearance = np.clip(self.chin - row - 1.21, 0.0, 1.0)
            row = np.minimum(self.chin - 1.22, row) - (0.43 * x**2)
            span = look.blend(cel=1.93, ink=3.64, wash=2.34, jewel=2.86, start=2.7)
            xx = x * span
            path = stack(xx, self.face_y(xx, row) - 0.21, row)
            w = (1 - x**2) ** 0.74 * look.blend(cel=0.30, ink=0.22, wash=0.26, jewel=0.36, start=0.33)
            shadow = look.blend(cel=0.51, ink=0.81, wash=0.15, jewel=0.17, start=0) * min(
                1, look.lip_colour
            )
            tint = mix(g.color("skin"), g.color("mouth"), shadow)
            path[:, 1] += (1 - clearance) * 0.93
            g.cord("Below", "mouth", path, w, w * 0.58, colors=tint, steps=1, n=6, axis=[0, 0, 1])
        # A single asymmetric edge light follows the lower lip.
        _, mid, depth = self.mouth_curve(0.0)
        x = np.linspace(-2.2, 1.1, 11)
        q = mid + depth + (1.23 - 0.052 * x * x) * (1 - 0.45 * opening)
        shine = look.blend(cel=0.0, ink=0.0, wash=0.87, jewel=1.35)
        path = stack(x, self.face_y(x, q) - 1.32 + 1.63 * max(0, 1 - shine), q)
        stroke(g, "Shine", "glint", path, 0.148 * max(0.36, shine) * bell(x, -0.7, 1.14))

    def draw(self, moving_only=False):
        self.skull()
        if not moving_only:
            graphic = self.look.cel * min(1, self.look.bridge_ink)
            # A tapered angular bridge wrapping the relief. Keep the same
            # seven stations as the small nose dot for continuous blending.
            x = np.linspace(-0.16, 0.32, 7) * (1 - graphic) + graphic * np.array(
                [-1.2, -1.0, -0.93, -1.05, -1.45, -0.81, -0.24]
            )
            offset = np.linspace(-0.39, 1.66, 7)
            line = np.array([-11.3, -8.6, -5.4, -3.7, -1.91, -0.32, 1.92])
            t = self.tip + offset * (1 - graphic) + line * graphic
            self.g.cord(
                "Nose",
                "brow",
                stack(x, self.face_y(x, t) - 0.19, t),
                np.array([0.0, 0.13, 0.25, 0.22, 0.174, 0.115, 0]) * (1 + 1.67 * graphic),
                steps=1,
                n=6,
                colors=mix(
                    self.g.color("skin"),
                    mix(self.g.color("dark"), self.g.color("ink"), graphic),
                    0.85
                    * self.look.blend(
                        cel=1.22, ink=0.18, wash=0.57, jewel=0.92, control=self.look.bridge_ink
                    ),
                ),
            )
            x = np.linspace(-0.54, -0.22, 6) - self.look.jewel * 0.62
            t = self.tip + np.linspace(-4.6, -1.41, 6) - self.look.jewel * np.linspace(6.8, 1.16, 6)
            stroke(
                self.g,
                "NoseLight",
                "glint",
                stack(
                    x,
                    self.face_y(x, t)
                    - 0.30
                    + self.look.blend(start=0, cel=1.36, ink=1.36, wash=0.23, jewel=-0.01),
                    t,
                ),
                np.array([0.0, 0.31, 0.61, 0.72, 0.55, 0.0])
                * (1 + 0.49 * self.look.jewel - 0.72 * self.look.wash)
                / self.p["nose_bridge"] ** 0.55,
            )
        for side, s in (("L", 1), ("R", -1)):
            g = self.g.child(side, scale=(s, 1, 1))
            if not moving_only:
                self.ear(g)
            self.makeup(g)
            self.aperture(g.child("Eye"))
            self.lashes(g.child("Eye"))
        self.lips()
        if self.joy:
            facial_forms.smile(self)
