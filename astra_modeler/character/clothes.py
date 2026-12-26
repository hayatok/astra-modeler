# SPDX-License-Identifier: GPL-3.0-or-later
"""Nested pleats and swept garment sleeves with real hems and allowances."""

import numpy as np
from mathutils.bvhtree import BVHTree

from ..forms import _dense
from ..scene import unit
from ..spec import boolean_flags, integer, keys, vector
from .geometry import angles, combine, mix, param, stack, transport


class Pleats:
    def __init__(self, g, rule):
        keys(
            rule,
            (
                "length",
                "waist",
                "hem",
                "depth",
                "folds",
                "style",
                "pleat",
                "twist",
                "lift",
                "lining",
                "clearance",
                "trim",
                "lace",
                "crease_map",
            ),
            location="skirt",
        )
        boolean_flags(rule, "lining", "trim", "lace")
        self.g = g
        self.length = param(rule, "length", 2.75, 0.62, 4.9)
        self.waist = param(rule, "waist", 0.444, 0.19, 1.50)
        self.hem = param(rule, "hem", 1.396, self.waist * 1.06, self.waist * 5.0)
        self.depth = param(rule, "depth", 0.83, 0.63, 1.18)
        self.count = integer(rule.get("folds", 15), 6, 36, "folds")
        self.crease = None
        if rule.get("crease_map") is not None:
            from ..surface.pleats import wave_function

            self.crease = wave_function(rule["crease_map"], self.count)
        self.style = rule.get("style", "knife")
        if self.style not in ("knife", "box", "soft"):
            raise ValueError("Choose knife, box or soft pleats")
        self.pleat = param(rule, "pleat", 0.122, 0, 0.30)
        self.twist = np.radians(param(rule, "twist", 4, -48, 48))
        self.lift = param(rule, "lift", 0.045, 0, 0.30)
        self.lining = rule.get("lining", True)
        self.clearance = param(rule, "clearance", 0.053, 0.001, 0.24)
        self.lace = rule.get("lace", self.lining)
        self.trim = rule.get("trim", True)
        if self.lace and not self.lining:
            raise ValueError("The lace hem needs a lining")
        if self.waist * min(1, self.depth) - self.clearance - 0.18 * self.pleat < 0.052:
            raise ValueError("Reduce the pleat depth or lining clearance for this waist")
        self.a = angles(self.count * g.q(16, 28))[None, :]

    def shape(self, t, a=None):
        if a is None:
            a = self.a
        s = a + self.twist * t
        phase = a * self.count + 0.31 * np.sin(a * 3) * t + 0.10 * np.sin(2 * a + t * 3)
        if self.crease is not None:
            wave = self.crease(a + self.twist * 0.56)
        elif self.style == "knife":
            wave = np.sin(phase - 0.74 * np.sin(phase)) * 0.68 + 0.39 * np.cos(phase)
        elif self.style == "box":
            wave = np.tanh(3.9 * np.cos(phase)) * 0.89
        else:
            wave = np.cos(phase)
        drop = t**1.30
        drape = self.pleat * (0.126 + 0.84 * t) * wave
        rx = self.waist + (self.hem - self.waist) * (0.74 * t + 0.26 * (1 - (1 - t) ** 2))
        ry = rx * (self.depth + 0.028 * t)
        x = rx * np.sin(s)
        y = -ry * np.cos(s)
        radial = stack(np.sin(s), -np.cos(s), 0)
        z = -self.length * t + drop * (
            self.lift * np.sin(s * 3 + 1.0) - 0.017 * wave + 0.009 * np.sin(s * 7)
        )
        return stack(x, y, z) + radial * drape[..., None], radial, wave

    def cloth(self, key, role, t0, t1, offset, thick, steps, shade=False):
        # Exterior from hem to waist, then interior in reverse. Caps are annuli.
        ts = np.linspace(t1, t0, steps)[:, None]
        grid, ray, wave = self.shape(ts)
        shape = grid + offset * ray
        wall = np.concatenate((shape, (shape - thick * ray)[::-1]))
        paint = None
        if shade:
            fabric = self.g.color("skirt")
            paint = mix(
                fabric,
                self.g.color("lining"),
                0.63 * np.clip(-wave, 0, 1) ** 1.1 + 0.18 * np.exp(-(((1 - ts) / 0.037) ** 2)),
            )
            paint *= 1 + 0.13 * np.maximum(wave[..., None], 0)
            paint = np.concatenate((paint, paint[::-1] * 0.73))
        self.g.rings(key, role, wall, closed=True, colors=paint)
        return shape

    def draw(self):
        g = self.g
        start = self.cloth("Shell", "skirt", 0, 1, 0, 0.014, g.q(25, 48), True)
        g.pin("Waist", start[-1, 0], "Shell")
        g.pin("Hem", start[0, 0], "Shell")
        if self.trim:
            for i, (d, h) in enumerate(((0.055, 0.023), (0.115, 0.030))):
                self.cloth(
                    "Stripe" + str(i + 1),
                    "gold",
                    1 - (d + h) / self.length,
                    1 - d / self.length,
                    0.006,
                    0.009,
                    5,
                )
        if self.lining:
            offset = -self.clearance - 0.014
            inner = self.cloth("Lining", "lining", 0.004, 1, offset, 0.012, g.q(24, 47))
            # The lining is sewn into the facing above the free part of the pleats.
            self.cloth("Facing", "lining", 0.005, 0.023, -0.005, self.clearance + 0.017, 3)
            if self.lace:
                a = self.a
                scallops = self.count * 4
                w = (0.5 + 0.5 * np.cos(scallops * a)) ** 0.61
                fringe = 0.061 + 0.059 * w
                contour = inner[0]
                lip = np.linspace(0, 1, 8)[:, None, None]
                direction = stack(np.sin(a + self.twist), -np.cos(a + self.twist), 0)
                center = contour[None] + (0.006 + 0.027 * lip) * direction
                center[:, :, 2] += 0.035 - (fringe + 0.035) * lip[:, :, 0]
                wall = np.concatenate((center, (center - 0.017 * direction)[::-1]))
                g.rings("Scallop", "lace", wall, closed=True, invert=True)
                if g.quality == "studio":
                    # Small warm thread rosettes in the hem. One selectable mesh for the full trim.
                    beading = []
                    n = center.shape[1]
                    faces = [
                        (k * n + j, k * n + (j + 1) % n, (k + 1) * n + (j + 1) % n, (k + 1) * n + j)
                        for k in range(len(center) - 1)
                        for j in range(n)
                    ]
                    cloth = BVHTree.FromPolygons(center.reshape(-1, 3).tolist(), faces)
                    a = angles(scallops)
                    _, ray, _ = self.shape(np.ones_like(a), a)
                    for j, r in enumerate(ray):
                        column = j * n // scallops
                        c = center[5, column]
                        tangent = unit(np.cross([0, 0, 1], r))
                        basis = np.column_stack((tangent, -r, [0, 0, 1]))
                        for k in range(3):
                            key = f"Stud-{j}-{k}"
                            angle = k * 2 * np.pi / 3
                            along = center[5, (column + (1 if k == 0 else -1)) % n] - c
                            along[2] = 0
                            q = (
                                c
                                + 0.0178 * abs(np.cos(angle)) * unit(along)
                                + [0, 0, 0.0178 * np.sin(angle)]
                            )
                            point, normal, _, _ = cloth.find_nearest(q)
                            direction = np.asarray(normal)
                            site = np.asarray(point) + 0.0016 * direction * np.sign(direction @ r)
                            g.oval(key, "thread", site, [0.0078, 0.006, 0.010], n=8, basis=basis)
                            beading.append(key)
                    combine(g, "Embroidery", beading)


def costume(g, spec, kind):
    if kind in ("figure", "skirt"):
        f = g.child("Skirt", at=[0, 0, 6.765 if kind == "figure" else 0])
        Pleats(f, spec.get("skirt", {})).draw()
    if kind in ("figure", "sleeve"):
        sleeves(g, spec.get("sleeve", {}), kind == "figure", spec.get("hands", {}))
    if kind in ("figure", "portrait"):
        from .outfit import outfit

        outfit(g, spec, kind)


def _path_eval(controls, values):
    dense = _dense(controls, 20)
    lengths = np.r_[0, np.cumsum(np.linalg.norm(np.diff(dense, axis=0), axis=1))]
    if np.min(np.diff(lengths)) < 1.0e-6:
        raise ValueError("Use separate sleeve guide points")
    return stack(*(np.interp(values, lengths / lengths[-1], q) for q in dense.T))


def _sleeve(g, rule, controls):
    from .geometry import limit_bend, section

    puff = param(rule, "puff", 1, 0.45, 1.42)
    gathers = integer(rule.get("gathers", 9), 4, 18, "gathers")
    scale = param(rule, "radius", 1, 0.45, 1.8)
    twist = param(rule, "twist", 12, -46, 46)
    style = rule.get("style", "bishop")
    if style not in ("bishop", "fitted"):
        raise ValueError("Sleeve style must be bishop or fitted")
    slim = style == "fitted"
    n = g.q(48, 84)
    a = angles(n)[None, :]
    samples = np.unique(
        np.r_[
            np.linspace(0, 0.846, g.q(49, 91)),
            0.002,
            0.006,
            0.012,
            0.025,
            0.043,
            0.309,
            0.317,
            0.324,
            0.334,
            0.359,
            0.801,
            0.839,
        ]
    )
    rows = [
        (0, 0, 0),
        (0.012, 0.119, 0),
        (0.04, 0.184, 0.005),
        (0.089, 0.222, 0.007),
        (0.17, 0.211, 0.012),
        (0.236, 0.22, 0.020),
        (0.282, 0.257, 0.029),
        (0.304, 0.239, 0.032),
        (0.322, 0.186, 0.026),
        (0.333, 0.161, 0.014),
        (0.348, 0.172, 0.009),
        (0.443, 0.177, 0.010),
        (0.522, 0.186, 0.016),
        (0.626, 0.235, 0.021),
        (0.704, 0.301, 0.031),
        (0.759, 0.324, 0.042),
        (0.782, 0.292, 0.042),
        (0.818, 0.213, 0.036),
        (0.838, 0.155, 0.017),
        (0.85, 0.14, 0.006),
    ]
    if slim:
        rows = [(t, 0 if r == 0 else min(r, 0.194 - 0.058 * t), s * 0.37) for t, r, s in rows]
    r, ripple = section(rows, samples).T
    p = _path_eval(controls, samples)
    u, v = transport(p, None, twist=twist * samples)
    t = samples[:, None]
    radius = scale * (r + (puff - 1) * np.maximum(0, r - 0.147))
    u, v = limit_bend(p, u * radius[:, None], v * radius[:, None])
    pattern = gathers * a + 0.51 * np.sin(t * 7 + 3 * a) + 0.30 * np.cos(a * 4 - 13 * t)
    crease = np.cos(pattern) * 0.86 - 0.16 * np.sin(2 * pattern)
    flutes = 1 + np.divide(
        crease * ripple[:, None] * scale * puff,
        radius[:, None],
        out=np.zeros_like(crease),
        where=radius[:, None] > 0,
    )
    grid = p[:, None] + flutes[..., None] * (
        u[:, None] * np.cos(a)[..., None] + v[:, None] * np.sin(a)[..., None]
    )
    color = mix(
        g.color("jacket"), g.color("lining"), 0.21 * np.maximum(-crease, 0) * ripple[:, None] / 0.04
    )
    g.rings("Cloth", "jacket", grid, colors=color)
    g.pin("Shoulder", p[0], "Cloth")
    # The folded cuff follows the actual axis of the guide approaching the wrist.
    end = np.asarray(controls[-1])
    d = unit(end - _path_eval(controls, np.array([0.831]))[0])
    across = np.cross(d, [0, -1, 0])
    if np.linalg.norm(across) < 0.10:
        across = np.cross(d, [1, 0, 0])
    across = unit(across)
    along = np.cross(d, across)
    radial = np.cos(a)[..., None] * across + np.sin(a)[..., None] * along

    def turned(key, role, steps, offset=0):
        stats = np.asarray(steps)
        tt = 0.831 + 0.169 * stats[:, 0]
        centers = end + (tt - 1)[:, None] * (np.linalg.norm(end - p[-1]) / 0.154) * d
        radius = (stats[:, 1] + offset)[:, None, None] * scale
        g.rings(key, role, centers[:, None] + radial * radius, closed=True)

    turned(
        "Cuff",
        "shirt",
        [
            (0, 0.17),
            (0.041, 0.181),
            (0.118, 0.179),
            (0.38, 0.164),
            (0.79, 0.162),
            (0.92, 0.169),
            (1, 0.171),
            (1.01, 0.152),
            (0.972, 0.114),
            (0.91, 0.072),
            (0.82, 0.077),
            (0.54, 0.126),
            (0.19, 0.132),
            (0.0, 0.146),
        ],
    )
    for i, (z, r) in enumerate(((0.055, 0.18), (0.927, 0.169))):
        turned(
            "Edging" + str(i + 1),
            "gold",
            [
                (z - 0.027, r - 0.001),
                (z - 0.023, r + 0.004),
                (z + 0.027, r + 0.004),
                (z + 0.029, r - 0.001),
                (z, r - 0.005),
            ],
        )
    # Fasteners on the dorsal side. The radial basis above follows the guide even if it is rotated.
    radial_dir = unit(-0.55 * across - 0.84 * along)
    for i, k in enumerate((0.298, 0.682)):
        origin = end + d * ((k - 1) * np.linalg.norm(end - p[-1]) * 0.169 / 0.154)
        center = origin + radial_dir * scale * 0.165
        g.oval("Stud" + str(i + 1), "gold", center, np.array([0.034, 0.034, 0.037]) * scale, n=18)
    g.pin("Wrist", end, "Cuff")


def sleeves(g, rule, full, hands):
    keys(rule, ("path", "style", "puff", "gathers", "radius", "twist"), location="sleeve")
    if full and "path" in rule:
        raise ValueError("Use a standalone sleeve for custom paths")
    if full:
        from .hands import wrist

        controls = [
            [0.578, 0.022, 8.214],
            [0.68, 0.020, 8.035],
            [0.723, -0.008, 7.726],
            [0.758, -0.024, 7.409],
            [0.81, -0.038, 7.112],
            [0.933, -0.023, 6.677],
            [1.094, -0.017, 6.21],
            wrist(1),
        ]
        for sign, side in ((1, "L"), (-1, "R")):
            end = wrist(1, hands.get(side, {}).get("wrist", hands.get("wrist")))
            difference = np.asarray(end) - controls[-1]
            path = (
                np.asarray(controls)
                + np.array([0.0, 0.0, 0.0, 0.025, 0.12, 0.31, 0.64, 1.0])[:, None] * difference
            )
            _sleeve(g.child("Sleeve." + side, scale=[sign, 1, 1]), rule, path)
    else:
        path = rule.get("path", [[0, 0, 0], [0.137, 0, -0.773], [0.403, 0, -1.72], [0.664, 0, -2.45]])
        if not isinstance(path, list) or not 2 <= len(path) <= 40:
            raise ValueError("Use 2 to 40 sleeve guide points")
        _sleeve(g.child("Sleeve"), rule, [vector(p) for p in path])
