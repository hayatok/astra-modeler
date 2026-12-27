# SPDX-License-Identifier: GPL-3.0-or-later
"""A continuous cranial surface with inset almond-shaped eye shells and curved line work."""

import numpy as np
from mathutils.bvhtree import BVHTree

from ..forms import _join_rings
from ..spec import boolean_flags, keys, vector
from .geometry import angles, mix, param, section, stack

# z, horizontal radius, front depth, occipital depth, roundness of the front half
PROFILE = [
    (-0.432, 0, 0.274, -0.274, 0.9),
    (-0.429, 0.025, 0.302, -0.244, 0.87),
    (-0.415, 0.056, 0.327, -0.194, 0.85),
    (-0.383, 0.122, 0.350, -0.109, 0.80),
    (-0.338, 0.192, 0.369, -0.030, 0.75),
    (-0.276, 0.252, 0.395, 0.084, 0.71),
    (-0.20, 0.298, 0.399, 0.296, 0.68),
    (-0.116, 0.328, 0.4, 0.409, 0.68),
    (-0.04, 0.346, 0.389, 0.459, 0.68),
    (0.045, 0.355, 0.386, 0.492, 0.74),
    (0.139, 0.368, 0.398, 0.509, 0.81),
    (0.275, 0.379, 0.402, 0.502, 0.88),
    (0.38, 0.358, 0.381, 0.452, 0.97),
    (0.47, 0.304, 0.324, 0.382, 1),
    (0.546, 0.22, 0.23, 0.281, 1),
    (0.59, 0.133, 0.115, 0.176, 1),
    (0.61, 0.066, 0.048, 0.105, 1),
    (0.616, 0, -0.028, 0.028, 1),
]


def bell(x, z, a, b, w, h):
    return np.exp(-(((x - a) / w) ** 2) - ((z - b) / h) ** 2)


class Sculpt:
    def __init__(self, frame, params):
        keys(
            params,
            (
                "iris",
                "pupil",
                "glint",
                "lash",
                "nose_tint",
                "jaw",
                "nose",
                "eye_depth",
                "lip_depth",
                "chin_depth",
                "eyes",
                "spacing",
                "tilt",
                "smile",
                "brow",
                "blush",
                "gaze",
                "earrings",
                "width",
                "openness",
                "lip",
                "mouth_height",
                "eye_height",
                "look",
                "normal_fit",
            ),
            location="face",
        )
        boolean_flags(params, "earrings")
        self.g = frame
        self.normal_fit = None
        if params.get("normal_fit") is not None:
            from ..surface.field import field

            self.normal_fit = field(params["normal_fit"])
        self.iris = param(params, "iris", 1, 0.78, 1.15)
        self.pupil = param(params, "pupil", 1, 0.72, 1.21)
        self.glint = param(params, "glint", 1, 0.44, 1.44)
        self.lash = param(params, "lash", 1, 0.60, 1.36)
        self.nose_tint = param(params, "nose_tint", 1, 0, 1.2)
        self.jaw = param(params, "jaw", 1, 0.82, 1.14)
        self.width = param(params, "width", 1, 0.90, 1.12)
        self.nose = param(params, "nose", 1, 0.5, 1.5)
        # Signed offsets in head units, positive towards the front. The same
        # field drives the skull, eye shells, lips, surface details and pins.
        self.eye_depth = param(params, "eye_depth", 0, -0.035, 0.035)
        self.lip_depth = param(params, "lip_depth", 0, -0.035, 0.035)
        self.chin_depth = param(params, "chin_depth", 0, -0.055, 0.055)
        self.size = param(params, "eyes", 1, 0.78, 1.13)
        self.openness = param(params, "openness", 1, 0.5, 1.18)
        self.space = param(params, "spacing", 1, 0.88, 1.06)
        self.tilt = param(params, "tilt", 0.012, -0.025, 0.036)
        self.smile = param(params, "smile", 0.72, -1, 1)
        self.brow = param(params, "brow", 0, -1, 1)
        self.blush = param(params, "blush", 0.67, 0, 1)
        self.lip = param(params, "lip", 1, 0.75, 1.23)
        self.gaze = vector(params.get("gaze", [0, 0]), 2, "gaze")
        if max(map(abs, self.gaze)) > 1:
            raise ValueError("Use normalized gaze components from -1 to 1")
        self.earrings = params.get("earrings", True)
        self.look = params.get("look", "star")
        if self.look not in ("star", "clear"):
            raise ValueError("Choose star or clear eyes")
        self.ex = 0.191 * self.space * self.width
        self.ez = 0.016 + param(params, "eye_height", 0, -0.033, 0.036)
        self.rx = 0.104 * self.size * self.width
        self.rz = 0.0545 * self.size * self.openness
        self.lip_z = -0.257 + param(params, "mouth_height", 0, -0.042, 0.037)
        self.lip_width = 0.087 * self.width * self.lip

    def dims(self, z):
        r, d, b, p = np.moveaxis(section(PROFILE, z), -1, 0)
        rx = r * self.width * (1 + (self.jaw - 1) * np.exp(-(((z + 0.30) / 0.152) ** 2)))
        cy = (b - d) * 0.5
        if self.chin_depth:
            # Displace a whole section at the pole. A front-only relief there
            # would pinch the chin and detach its landmark from the mesh.
            t = np.clip((-z - 0.25) / 0.182, 0.0, 1.0)
            cy -= self.chin_depth * t * t * (3 - 2 * t)
        return rx, cy, (b + d) * 0.5, p

    def height(self, x):
        u = x / self.lip_width
        return (
            self.lip_z
            + 0.022 * self.smile * u**2
            + 0.0015 * np.sin(u * np.pi)
            + 0.002 * np.cos(2 * np.pi * u) * np.exp(-u * u * 7)
        )

    def relief(self, x, z):
        u = abs(x) / self.width
        # Bridge, rounded nose tip, nostril wings, cheekbones and recessed eye sockets.
        amount = 0.036 * bell(x, z, 0, -0.084, 0.037, 0.113) + 0.037 * bell(x, z, 0, -0.148, 0.034, 0.038)
        amount += 0.009 * bell(x, z, 0, -0.153, 0.062, 0.018)
        amount *= self.nose
        if self.eye_depth:
            amount += self.eye_depth * bell(u, z, self.ex / self.width, self.ez, 0.149, 0.117)
        if self.lip_depth:
            amount += self.lip_depth * bell(x, z, 0, self.lip_z, 0.165, 0.075)
        amount += 0.018 * bell(u, z, 0.224, -0.106, 0.100, 0.079)
        amount -= 0.018 * bell(u, z, self.ex / self.width, 0.027, 0.105, 0.078)
        amount += 0.009 * bell(u, z, 0.18, 0.141, 0.13, 0.054)
        amount += 0.010 * bell(x, z, 0, -0.238, 0.065, 0.054)
        lip = z - self.height(x)
        amount += 0.011 * bell(x, lip, 0, -0.017, 0.055, 0.011) + 0.007 * bell(
            x, lip, 0, 0.010, 0.047, 0.008
        )
        amount -= 0.003 * bell(x, lip, 0, 0, 0.065, 0.006)
        amount -= 0.005 * bell(u, lip, self.lip_width, 0, 0.014, 0.018)
        return amount

    def surface(self, x, z):
        rx, cy, ry, p = self.dims(z)
        c = np.sqrt(np.maximum(0, 1 - (x / np.maximum(0.0001, rx)) ** 2))
        y = cy - ry * c**p - self.relief(x, z) * c**2
        if self.normal_fit is not None:
            y = y - self.normal_fit(x, z, c)
        return y

    def tint(self, pts):
        g = self.g
        x, y, z = pts.T
        u = abs(x) / self.width
        f = np.clip(-y * 6, 0, 1)
        base = g.color("skin")
        color = mix(
            base,
            g.color("rose"),
            f
            * self.blush
            * (
                0.58 * bell(u, z, 0.207, -0.095, 0.095, 0.062)
                + 0.17 * bell(u, z, 0.192, -0.067, 0.107, 0.093)
                + 0.51 * self.nose_tint * bell(x, z, 0, -0.153, 0.039, 0.042)
                + 0.13 * bell(u, z, 0, -0.171, 0.053, 0.014)
            ),
        )
        color = mix(
            color,
            g.color("lip"),
            f
            * (
                0.21 * bell(u, z, self.ex, 0.07, 0.106, 0.066)
                + 0.24 * bell(u, z, 0.265, 0.046, 0.073, 0.069)
                + 0.25 * self.nose_tint * bell(x, z, 0, -0.172, 0.033, 0.016)
            ),
        )
        lip = z - self.height(x)
        color = mix(
            color,
            g.color("lip"),
            f
            * (0.92 * bell(x, lip, 0, -0.009, 0.070, 0.020) + 0.31 * bell(x, lip, 0, 0.007, 0.052, 0.008)),
        )
        return color

    def skull(self):
        g = self.g
        values = np.array([r[0] for r in PROFILE])
        z = np.r_[np.linspace(values[:-1], values[1:], g.q(5, 10), endpoint=False).T.ravel(), values[-1]][
            :, None
        ]
        a = angles(g.q(112, 216))[None, :]
        rx, cy, ry, p = self.dims(z)
        x = rx * np.sin(a)
        c = np.cos(a)
        y = cy - ry * np.where(c > 0, np.maximum(c, 0) ** p, c)
        y -= self.relief(x, z) * np.maximum(c, 0) ** 2
        if self.normal_fit is not None:
            y -= self.normal_fit(x, z, c)
        grid = stack(x, y, z)
        grid[0] = [0, -0.274 - self.chin_depth, PROFILE[0][0]]
        grid[-1] = [0, 0.028, PROFILE[-1][0]]
        g.rings("Head", "skin", grid, colors=self.tint)
        points, faces = _join_rings(grid[(z[:, 0] >= -0.20) & (z[:, 0] <= 0)], False, False)
        self.cheeks = BVHTree.FromPolygons(points.tolist(), faces)
        if g.quality == "draft":
            points, faces = _join_rings(grid[(z[:, 0] >= -0.36) & (z[:, 0] <= -0.16)], False, False)
            self.lower_face = BVHTree.FromPolygons(points.tolist(), faces)

    def line(self, g, name, role, x, z, width, depth=None, offset=0.002, y=None):
        x, z = np.broadcast_arrays(x, z)
        if y is None:
            y = self.surface(x, z)
        path = stack(x, np.asarray(y) - offset, z)
        # A projection of the vertical into the section plane keeps each stroke on the sculpture.
        g.cord(name, role, path, width, depth, axis=[0, 0, 1], n=g.q(6, 10), steps=1)

    def cheek(self, g):
        def skin_y(x, z):
            return self.cheeks.ray_cast((x, -1.0, z), (0, 1, 0))[0][1]

        if self.blush > 0:
            for i in range(5):
                x = 0.167 + i * 0.022
                z = -0.091 + 0.006 * np.sin(i * 0.8)
                t = np.linspace(-1, 1, 9)
                w = (
                    np.array([0, 0.44, 0.82, 0.93, 0.99, 0.9, 0.75, 0.44, 0])
                    * 0.00114
                    * max(0.32, self.blush)
                )
                px = x + t * 0.005
                pz = z + t * (0.012 + 0.004 * (i % 2))
                y = [skin_y(a, b) for a, b in zip(px, pz)]
                self.line(g, "Blush" + str(i + 1), "rose", px, pz, w, offset=0.00011, y=y)
        x = 0.252
        z = -0.081
        g.oval("Dew", "glint", [x, skin_y(x, z) - 0.00045, z], [0.00225, 0.0015, 0.0041], n=10)

    def lips(self):
        g = self.g
        t = np.linspace(-1, 1, g.q(29, 57))
        x = t * self.lip_width
        z = self.height(x)
        w = 0.0038 * (1 - 0.27 * t * t) * np.minimum(1, np.sqrt(np.maximum(0, (1 - abs(t)) * 18)))
        self.line(g, "Mouth", "mouth", x, z, w, offset=0.0017)
        # Sample the actual low-poly skin. The analytic lip can sit above a draft triangle.
        lx = 0.019 + t * 0.013
        lz = self.lip_z - 0.019 + t * 0.001
        surface = None
        if g.quality == "draft":
            surface = [self.lower_face.ray_cast((a, -1.0, b), (0, 1, 0))[0][1] for a, b in zip(lx, lz)]
        self.line(
            g, "LipLight", "glint", lx, lz, 0.00185 * (1 - t**2), offset=g.q(0.00057, 0.0011), y=surface
        )
        self.line(
            g,
            "Nose",
            "lip",
            np.full_like(t, 0.001) + 0.001 * t,
            -0.166 + t * 0.008,
            0.002 * (1 - t**2),
            offset=0.001,
        )
        # At a steep profile the analytic nose may protrude past a coarse
        # triangle. Seat the glint on the built skin, not in front of it.
        nose = self.cheeks.ray_cast((0, -1.0, -0.138), (0, 1, 0))[0]
        g.oval("NoseLight", "glint", [0, nose[1] - 0.0005, -0.138], [0.003, 0.001, 0.0054], n=10)

    def iris_center(self, side):
        return (
            self.ex - 0.003 * self.width + side * self.gaze[0] * self.rx * 0.39,
            self.ez + 0.006 + self.gaze[1] * self.rz * 0.35,
        )

    def marks(self):
        """Construction points used by both the mesh builder and the drawing solver."""
        g = self.g
        g.pin("Chin", [0, -0.274 - self.chin_depth, PROFILE[0][0]], "Head")
        xz = [[0, -0.148], [0, self.height(0)]]
        pins = [("Nose", "Nose"), ("Lip", "Mouth")]
        for sign, side in ((1, "L"), (-1, "R")):
            x = sign * self.lip_width
            xz.append([x, self.height(x)])
            pins.append(("Smile" + side, "Mouth"))
            rx, cy, _, _ = self.dims(-0.276)
            g.pin("Jaw" + side, [sign * rx, cy, -0.276], "Head")
            prefix = side + ".Eye."
            for label, u in (("Inner", -1), ("Outer", 1)):
                xz.append([sign * (self.ex + self.rx * u), self.ez + self.tilt * u])
                pins.append((prefix + label, prefix + "Sclera"))
            lower, upper = self.bounds(0.0)
            for label, z in (
                ("Upper", upper),
                ("Lower", lower),
                ("Brow", self.ez + 0.151 + self.brow * 0.017),
            ):
                xz.append([sign * self.ex, z])
                pins.append((prefix + label, prefix + label))
            cx, cz = self.iris_center(sign)
            g.pin(prefix + "Iris", [sign * cx, self.dome(cx, cz) - 0.00235, cz])
        ys = self.surface(*np.array(xz).T)
        for (name, owner), (x, z), y in zip(pins, xz, ys):
            g.pin(name, [x, y, z], owner)

    def bounds(self, u):
        mid = self.ez + self.tilt * u
        d = np.maximum(0, 1 - u * u)
        # Slightly higher at the outer third. The white has a flatter lower arc.
        return mid - self.rz * d**0.55, mid + self.rz * 1.13 * d**0.64 * (1 + 0.19 * u)

    def dome(self, x, z):
        u = (x - self.ex) / self.rx
        v = (z - self.ez - self.tilt * u) / self.rz
        top = (1 + 0.19 * u) * 1.13
        h = (np.maximum(v, 0) / top) ** (1 / 0.64) + np.maximum(-v, 0) ** (1 / 0.55)
        return self.surface(x, z) - 0.0018 - 0.025 * self.size * (1 - u * u - h)

    def lens(self, g, name, role, x, z, offset, colors):
        y = self.dome(x, z) - offset
        grid = stack(x, y, z)
        # The edge is joined to an inset back, so every eye part is an editable closed shell.
        ring = grid[0]
        back = ring + [0, 0.038, 0]
        pole = np.broadcast_to(back.mean(0), back.shape)
        shape = np.concatenate(([pole, back], grid))
        if colors is not None:
            colors = np.concatenate(([colors[0], colors[0]], colors))
        g.rings(name, role, shape, colors=colors)

    def eye(self, g, side):
        g = g.child("Eye")
        a = angles(g.q(64, 104))[None, :]
        r = np.linspace(1, 0, g.q(10, 18))[:, None]
        u = r * np.cos(a)
        s = r * np.sin(a)
        x = self.ex + self.rx * u
        # Transform the unit disk so the outline agrees exactly with the eyelids.
        z = (
            self.ez
            + self.tilt * u
            + self.rz
            * s
            * np.where(
                s >= 0,
                1.13 * (1 + 0.19 * u) * np.maximum(0, 1 - u * u) ** 0.14,
                np.maximum(0, 1 - u * u) ** 0.05,
            )
        )
        white = mix(g.color("sclera"), g.color("lip"), 0.18 * r**6 + 0.10 * np.maximum(s, 0))
        # The folded lid casts a soft local shadow even when drawn in a neutral viewport.
        shade = 0.38 * np.clip((s + 0.26 + 0.33 * u * u) * 1.24, 0, 1) ** 1.75
        white = mix(white, g.color("brow"), shade)
        self.lens(g, "Sclera", "sclera", x, z, 0, white)
        cx, cz = self.iris_center(side)
        radius = 0.0595 * self.size * self.iris
        a = angles(g.q(72, 144))[None, :]
        r = np.linspace(1, 0, g.q(26, 43))[:, None]
        u = r * np.cos(a)
        v = r * np.sin(a)
        x = cx + radius * u
        z = cz + radius * 1.065 * v
        deep = g.color("iris_top")
        color = mix(deep, g.color("iris"), np.clip(0.278 - 1.17 * v, 0, 1) ** 1.4)
        rays = 0.12 * np.sin(24 * a + 3 * r) + 0.11 * np.cos(47 * a + 2 * r) + 0.07 * np.sin(34 * a)
        color *= 1 + (rays * np.exp(-(((r - 0.76) / 0.20) ** 2)))[..., None]
        color = mix(
            color,
            g.color("iris_light"),
            0.60
            * np.exp(-(((r - 0.79) / 0.097) ** 2))
            * np.maximum(-v, 0) ** 1.75
            * (0.75 + 0.23 * np.cos(12 * a)),
        )
        color = mix(color, g.color("pupil"), 0.91 * np.clip((r - 0.82) / 0.155, 0, 1) ** 1.35)
        pupil = np.sqrt((u * 1.31) ** 2 + (v - 0.095) ** 2)
        color = mix(color, g.color("pupil"), np.clip((0.577 * self.pupil - pupil) * 16, 0, 1))
        if self.look == "star":
            color = mix(
                color,
                g.color("iris_light"),
                0.46 * np.exp(-(((r - 0.615) / 0.066) ** 2)) * np.clip(-v, 0, 1),
            )
            # A ring of short, tapered flecks lives in the iris color attribute.
            # Their varying lengths keep a close-up readable without extra floating shells.
            streaks = np.clip((np.cos(a * 19 + 0.45 * np.cos(a * 7)) + 0.03) * 1.67, 0, 1) ** 2
            span = 0.070 + 0.055 * np.cos(a * 8) ** 2
            rim = np.exp(-(((r - 0.705 - 0.03 * np.cos(3 * a)) / span) ** 2))
            level = streaks * rim * (0.35 + 0.60 * np.cos(4 * a) ** 2) * np.clip(-1.4 * v + 0.165, 0, 1)
            color = mix(color, g.color("iris_light"), 0.72 * level)
            for tx, tz, w, h, value in (
                (0.24, -0.60, 0.068, 0.104, 0.87),
                (-0.41, -0.47, 0.065, 0.092, 0.79),
                (0.37, -0.44, 0.040, 0.056, 0.66),
                (-0.71, 0.14, 0.048, 0.068, 0.41),
                (-0.09, -0.16, 0.082, 0.121, 0.43),
                (0.58, 0.26, 0.049, 0.083, 0.61),
            ):
                diamond = np.maximum(0, 1.0 - np.abs(side * u - tx) / w - np.abs(v - tz) / h)
                color = mix(color, g.color("glint"), value * np.minimum(1, 2 * diamond))
        self.lens(g, "Iris", "iris", x, z, 0.00235, color)
        for i, (dx, dz, size) in enumerate(
            ((0.32, 0.43, 0.18), (-0.52, -0.27, 0.067), (0.52, -0.40, 0.048), (-0.20, 0.36, 0.041))
        ):
            px = cx + side * dx * radius
            pz = cz + dz * radius
            # Keep highlights under the upper eyelid when the eye is narrowed.
            low, top = self.bounds((px - self.ex) / self.rx)
            rr = radius * size * self.glint * min(1.0, self.openness + 0.2)
            pz = np.clip(pz, low + rr * 1.3, top - rr * 1.25)
            py = self.dome(px, pz) - 0.003
            # Keep the front highlight fixed while extending tiny glints into the iris.
            depth = max(0.0013, rr * 0.77)
            py += depth - rr * 0.77
            g.oval("Light" + str(i + 1), "glint", [px, py, pz], [rr * 0.95, depth, rr * 1.12], n=14)
        self.lids(g)

    def lids(self, g):
        a = np.linspace(np.pi - 0.055, 0.01, g.q(32, 60))
        u = np.cos(a)
        x = self.ex + self.rx * u
        lower, upper = self.bounds(u)
        w = (0.0071 + 0.0103 * (u + 1) / 2) * np.minimum(1, np.sin(a) ** 0.6 * 2.8)
        w[0] = 0.0003
        w[-1] = 0.003
        w *= self.lash
        self.line(g, "Upper", "ink", x, upper + 0.34 * w, w, w * 0.90, offset=0.0028)
        self.line(
            g,
            "Lower",
            "brow",
            x,
            lower - 0.0008,
            0.0022 * (1.1 + u) * (0.44 + 0.58 * np.sin(a)),
            offset=0.0014,
        )
        t = np.linspace(0, 1, 17)
        for i, (u0, dx, dz, s) in enumerate(
            ((0.59, 0.068, 0.023, 0.015), (0.41, 0.058, 0.033, 0.0085), (0.18, 0.040, 0.031, 0.0043))
        ):
            _, z = self.bounds(u0)
            x0 = self.ex + u0 * self.rx
            x = x0 + dx * t * (self.size * self.width)
            zz = z + 0.004 + dz * t**2 + 0.002 * np.sin(4 * t)
            w = self.lash * s * (1 - t**1.65) * (0.95 + 0.04 * np.sin(4 * t))
            self.line(g, "Lash" + str(i + 1), "ink", x, zz, w, 0.72 * w, offset=0.003)
        for i, u0 in enumerate((0.39, 0.60, 0.76)):
            z, _ = self.bounds(u0)
            x = self.ex + u0 * self.rx
            w = (1 - t) * 0.0022
            self.line(g, "Tip" + str(i + 1), "brow", x + 0.008 * t, z - 0.010 * t, w, offset=0.0015)
        u = np.linspace(-0.88, 0.75, 30)
        _, z = self.bounds(u)
        self.line(
            g,
            "Fold",
            "lip",
            self.ex + u * self.rx,
            z + 0.025 + 0.005 * u,
            np.sin(np.linspace(0, np.pi, 30)) * 0.0023,
            offset=0.001,
        )
        t = np.linspace(-1, 1, g.q(24, 40))
        x = self.ex + self.rx * t * 0.94
        z = self.ez + 0.133 + 0.018 * (1 - t**2) + 0.016 * t + self.brow * (0.017 - 0.032 * t)
        w = 0.0106 * np.maximum(0, 1 - t**2) ** 0.67 * (1 - 0.36 * t)
        self.line(g, "Brow", "brow", x, z, w, w * 0.46)

    def ear(self, g):
        g = g.child("Ear", at=[0.336, -0.010, -0.109], scale=[self.width, 1, 1])
        g.oval(
            "Shell",
            "skin",
            [0, 0, 0],
            [0.070, 0.057, 0.116],
            rotate=[0, 8, 0],
            colors=lambda p: mix(
                g.color("skin"), g.color("rose"), 0.34 * bell(p[:, 0], p[:, 2], 0.031, 0.015, 0.042, 0.096)
            ),
        )
        a = np.linspace(-1.68, 2.04, 29)
        p = stack(0.021 + 0.032 * np.cos(a), -0.040 - 0.010 * np.sin(a), 0.070 * np.sin(a))
        w = 0.011 * np.sin(np.linspace(0, np.pi, len(a))) ** 0.54
        g.cord("Helix", "skin", p, w, steps=1)
        if self.earrings:
            from .ornament import earring

            earring(g)

    def draw(self):
        self.marks()
        self.skull()
        self.lips()
        for sign, label in ((1, "L"), (-1, "R")):
            side = self.g.child(label, scale=[sign, 1, 1])
            self.ear(side)
            self.cheek(side)
            self.eye(side, sign)


def face(frame, spec):
    Sculpt(frame, spec).draw()
