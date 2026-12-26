# SPDX-License-Identifier: GPL-3.0-or-later
"""Tapered grooved locks, directional pigment and a variable hairline."""

import numpy as np

from ..spec import boolean_flags, integer, keys, number, vector
from .geometry import angles, limit_bend, mix, param, rail, rotation, stack
from .ornament import star


def lock(
    g,
    name,
    rows,
    *,
    axis=(1, 0, 0),
    depth=0.6,
    twist=0,
    grooves=5,
    shine=0.65,
    tint=1.0,
    accent=False,
    role="hair",
    fit=True,
):
    rows = np.array(rows, dtype=float)
    key = (g.prefix + name).removeprefix("Hair.")
    edit = g.lock_edits.get(key, {})
    if edit:
        from ..studio.design import style_lock

        rows, twist, fork = style_lock(rows, twist, edit)
        if fork is not None:
            lock(
                g,
                name + "Fork",
                fork,
                axis=axis,
                depth=depth,
                grooves=3,
                shine=shine,
                tint=tint * 1.08,
                accent=True,
                role=role,
                fit=fit,
            )
    n = g.q(14, 26) if accent else g.q(28, 56)
    n = max(n, grooves * 4)
    steps = g.q(4, 7)
    width = rows[:, 3]
    thickness = rows[:, 4] if rows.shape[1] == 5 else width * depth
    path, u, v = rail(rows[:, :3], width, thickness, axis, steps, twist=twist)
    if fit:
        u, v = limit_bend(path, u, v)
    a = angles(n)[None, :]
    t = np.linspace(0, 1, len(path))[:, None]
    bend = a + 0.13 * np.sin(5 * t + a * 0.0) + 0.14 * t
    ripple = (0.56 + 0.44 * np.cos(grooves * bend * 2)) ** 4
    curvature = 1 - 0.071 * ripple * (0.74 + 0.26 * np.sin(np.pi * t))
    long = np.cos(a) * curvature
    short = np.sin(a) * curvature
    grid = path[:, None] + u[:, None] * long[..., None] + v[:, None] * short[..., None]
    base = g.color(role)
    color = mix(g.color("shadow"), base, 0.70 - 0.54 * ripple - 0.22 * abs(np.cos(a)) ** 3)
    spec = np.exp(-(((t - 0.33 - 0.055 * np.sin(a * 3)) / 0.115) ** 2))
    band = shine * (0.12 + 0.55 * spec + 0.115 * np.sin(2 * np.pi * t - 1) ** 2)
    streak = np.maximum(0.5 + 0.5 * np.cos(2 * bend * grooves + 0.9), 0) ** 4
    streak += 0.39 * np.maximum(0, np.cos(2 * bend * grooves - 0.96)) ** 9
    color = mix(color, g.color("sheen"), band * (0.21 + 0.79 * streak) * (0.70 + 0.3 * abs(np.sin(a))))
    # Narrow bands follow the sweep rather than the scene axes.
    thread = np.maximum(0, np.cos(a * (n // 3) + 0.74 * np.sin(t * 5.3 + a * 2))) ** 3
    color *= (0.936 + 0.232 * thread * shine)[..., None]
    color *= ((0.84 + 0.16 * np.sin(np.pi * t) ** 0.55) * tint)[..., None]
    g.rings(name, role, grid, colors=color, pivot=path[0])
    g.pin(name + ".Root", path[0], name)
    g.pin(name + ".Tip", path[-1], name)


def guide(g, spec):
    keys(
        spec, ("path", "axis", "depth", "twist", "grooves", "shine", "limit_bend"), ("path",), "hair guide"
    )
    boolean_flags(spec, "limit_bend")
    path = spec["path"]
    if not isinstance(path, list) or not 2 <= len(path) <= 128:
        raise ValueError("Use 2 to 128 [x,y,z,half width] rows")
    rows = []
    for i, p in enumerate(path):
        row = vector(p, 4, "lock control")
        if row[3] < 0 or (row[3] == 0 and 0 < i < len(path) - 1) or row[3] > 1.0e4:
            raise ValueError("Lock widths must be positive except at the ends")
        rows.append(row)
    if not any(p[3] for p in rows):
        raise ValueError("The guide needs width")
    axis = vector(spec["axis"]) if "axis" in spec else None
    twist = spec.get("twist", 0)
    if isinstance(twist, list):
        twist = vector(twist, len(rows), "twist")
        if max(map(abs, twist)) > 720:
            raise ValueError("Keep twist within two turns")
    else:
        number(twist, -720, 720, "twist")
    lock(
        g,
        "Strand",
        rows,
        axis=axis,
        depth=param(spec, "depth", 0.56, 0.08, 1.5),
        twist=twist,
        grooves=integer(spec.get("grooves", 5), 1, 16, "grooves"),
        shine=param(spec, "shine", 0.66, 0, 1),
        fit=spec.get("limit_bend", True),
    )


def cap(g):
    a = angles(g.q(96, 152))[None, :]
    t = np.linspace(0, 1, g.q(36, 64))[:, None]
    line = np.clip((np.cos(a) - 0.32) / 0.68, 0, 1)
    edge = -0.213 + 0.66 * line**1.10 - 0.452 * np.clip(-np.cos(a), 0, 1)
    lat = edge * (1 - t) + np.pi * 0.5 * t
    c = np.cos(lat)
    k = 1 + 0.008 * np.cos(21 * a + lat)
    grid = stack(0.444 * np.sin(a) * c * k, 0.045 - 0.531 * np.cos(a) * c * k, 0.093 + 0.666 * np.sin(lat))
    grid[-1] = [0, 0.045, 0.759]
    # A recessed boundary and pole inside the head close the hair cap.
    back = grid[0] * [0.72, 0.73, 0.85] + [0, 0.064, 0.065]
    grid = np.concatenate(([np.broadcast_to([0, 0.132, 0.205], back.shape), back], grid))
    g.rings("Cap", "shadow", grid)


def fringe(g, part, length, sweep, shine):
    def bang(name, rows, **kw):
        data = np.asarray(rows, float)
        t = np.linspace(0, 1, len(data))
        data[:, 0] += part * (1 - 0.65 * t) + sweep * t**1.4
        data[:, 2] -= (length - 1) * 0.49 * t**1.8
        lock(g, name, data, shine=shine, **kw)

    bang(
        "Crest",
        [
            [-0.103, -0.233, 0.672, 0.067],
            [-0.025, -0.353, 0.661, 0.109],
            [0.010, -0.462, 0.529, 0.137],
            [0.005, -0.497, 0.345, 0.126],
            [-0.025, -0.490, 0.176, 0.102],
            [-0.068, -0.462, 0.031, 0.050],
            [-0.127, -0.446, -0.065, 0],
        ],
        depth=0.62,
        axis=[1, 0, 0.14],
        twist=[0, -10, -9, -12, 3, 10, 19],
    )
    bang(
        "Parting",
        [
            [-0.126, -0.237, 0.653, 0.046],
            [-0.051, -0.410, 0.612, 0.085],
            [-0.083, -0.490, 0.422, 0.091],
            [-0.098, -0.499, 0.233, 0.066],
            [-0.063, -0.470, 0.048, 0.030],
            [-0.003, -0.443, -0.032, 0],
        ],
        depth=0.48,
        tint=0.90,
    )
    bang(
        "Wispy",
        [
            [-0.046, -0.283, 0.658, 0.039],
            [0.065, -0.409, 0.613, 0.068],
            [0.094, -0.463, 0.462, 0.057],
            [0.098, -0.456, 0.282, 0.044],
            [0.064, -0.437, 0.119, 0.026],
            [0.007, -0.426, -0.014, 0],
        ],
        depth=0.54,
        tint=1.10,
    )
    bang(
        "Comma",
        [
            [-0.102, -0.322, 0.650, 0.016],
            [-0.019, -0.508, 0.573, 0.034],
            [0.012, -0.582, 0.422, 0.034],
            [-0.037, -0.596, 0.292, 0.024],
            [-0.140, -0.575, 0.253, 0],
        ],
        depth=0.55,
        tint=1.31,
        grooves=3,
        accent=True,
    )
    bang(
        "LeftArc",
        [
            [-0.111, -0.183, 0.660, 0.048],
            [-0.135, -0.363, 0.605, 0.092],
            [-0.164, -0.428, 0.474, 0.083],
            [-0.223, -0.436, 0.326, 0.067],
            [-0.248, -0.404, 0.189, 0.034],
            [-0.231, -0.370, 0.077, 0],
        ],
        tint=0.97,
        depth=0.58,
    )
    bang(
        "RightArc",
        [
            [-0.070, -0.249, 0.66, 0.041],
            [0.113, -0.333, 0.604, 0.076],
            [0.183, -0.399, 0.480, 0.085],
            [0.218, -0.399, 0.325, 0.061],
            [0.229, -0.374, 0.194, 0.028],
            [0.203, -0.350, 0.078, 0],
        ],
        tint=0.91,
        depth=0.58,
    )


def temple(g, sign, shine):
    def draw(name, rows, **opts):
        lock(g, name, rows, shine=shine, **opts)

    root = -0.104 * sign
    draw(
        "Lapel",
        [
            [root, -0.224, 0.657, 0.065],
            [0.187, -0.279, 0.62, 0.11],
            [0.267, -0.374, 0.471, 0.112],
            [0.339, -0.347, 0.265, 0.101],
            [0.394, -0.308, 0.115, 0.090],
            [0.508, -0.232, 0.025, 0.047],
            [0.597, -0.133, 0.025, 0],
        ],
        axis=[0, 0, 1],
        depth=0.68,
        twist=[0, -3, 7, 3, 5, -15, -27],
    )
    draw(
        "Wave",
        [
            [root, -0.198, 0.66, 0.043],
            [0.196, -0.250, 0.67, 0.080],
            [0.339, -0.312, 0.501, 0.085],
            [0.43, -0.280, 0.272, 0.077],
            [0.52, -0.225, 0.129, 0.052],
            [0.590, -0.143, 0.109, 0.033],
            [0.628, -0.088, 0.163, 0],
        ],
        depth=0.71,
        axis=[0, 0, 1],
        tint=1.16,
    )
    # One longer loose lock breaks the symmetry of the silhouette.
    reach = 0.085 if sign < 0 else -0.038
    draw(
        "Feather",
        [
            [0.128, -0.338, 0.537, 0.029],
            [0.216, -0.402, 0.404, 0.052],
            [0.290, -0.405, 0.258, 0.050],
            [0.377, -0.390, 0.151, 0.037],
            [0.475, -0.34, 0.08, 0.025],
            [0.531 + reach * 0.57, -0.313, 0.048, 0.015],
            [0.601 + reach, -0.274, 0.056 + 0.025 * sign, 0],
        ],
        depth=0.68,
        axis=[0, 0, 1],
        twist=-11,
        tint=1.29,
        grooves=3,
        accent=True,
    )
    draw(
        "Silk",
        [
            [0.170, -0.323, 0.537, 0.051],
            [0.290, -0.326, 0.430, 0.095],
            [0.334, -0.315, 0.23, 0.064],
            [0.376, -0.308, 0.069, 0.055],
            [0.478, -0.252, -0.050, 0],
        ],
        depth=0.52,
        twist=17,
        tint=0.89,
    )
    draw(
        "Cheek",
        [
            [0.213, -0.174, 0.421, 0.055],
            [0.313, -0.219, 0.265, 0.069],
            [0.343, -0.211, 0.086, 0.046],
            [0.349, -0.208, -0.035, 0.042],
            [0.308, -0.242, -0.127, 0.025],
            [0.236, -0.285, -0.182, 0],
        ],
        depth=0.70,
        tint=0.97,
        twist=-21,
    )
    draw(
        "CheekTip",
        [
            [0.386, -0.146, 0.265, 0.036],
            [0.385, -0.154, 0.075, 0.049],
            [0.354, -0.178, -0.051, 0.036],
            [0.297, -0.245, -0.145, 0.015],
            [0.259, -0.251, -0.168, 0],
        ],
        depth=0.63,
        tint=1.23,
        grooves=3,
        accent=True,
    )


def crown(g, sign, shine):
    # Interlocking curves lead from the asymmetric part to a tucked roll behind the ear.
    for i in range(5):
        s = i / 4
        x = -0.10 * sign
        path = [
            [x, -0.19 + 0.05 * s, 0.644, 0.062],
            [0.162, -0.127 + 0.35 * s, 0.709 - 0.046 * s, 0.113],
            [0.319 + 0.060 * s, -0.061 + 0.32 * s, 0.645 - 0.205 * s, 0.118],
            [0.466 - 0.020 * s, 0.013 + 0.306 * s, 0.449 - 0.305 * s, 0.113],
            [0.493 - 0.154 * s, 0.205 + 0.241 * s, 0.300 - 0.271 * s, 0.106],
            [0.397 - 0.264 * s, 0.395 + 0.172 * s, 0.209 - 0.196 * s, 0.076],
            [0.224 - 0.196 * s, 0.532 + 0.048 * s, 0.156 - 0.195 * s, 0.039],
            [0.051 - 0.206 * s, 0.525, 0.078 - 0.240 * s, 0],
        ]
        lock(
            g,
            "Roll" + str(i + 1),
            path,
            axis=[0, 1, 0],
            depth=0.77,
            twist=[-16, -15, 4, 23, 33, 47, 35, 18],
            shine=shine,
            tint=1.06 - 0.037 * i,
        )
    lock(
        g,
        "Sweep",
        [
            [x, -0.213, 0.66, 0.05],
            [0.19, -0.21, 0.653, 0.099],
            [0.372, -0.226, 0.505, 0.136],
            [0.443, -0.155, 0.313, 0.124],
            [0.468, -0.048, 0.177, 0.096],
            [0.455, 0.120, 0.069, 0.073],
            [0.392, 0.281, -0.009, 0],
        ],
        depth=0.86,
        axis=[0, 0, 1],
        twist=[-13, -14, -5, 18, 29, 36, 40],
        shine=shine,
        tint=0.89,
    )
    lock(
        g,
        "BehindEar",
        [
            [0.301, -0.091, 0.417, 0.065],
            [0.415, -0.081, 0.205, 0.077],
            [0.407, -0.052, 0.037, 0.063],
            [0.398, 0.061, -0.139, 0.049],
            [0.465, 0.122, -0.314, 0.03],
            [0.502, 0.096, -0.463, 0],
        ],
        depth=0.66,
        axis=[1, 0, 0],
        tint=0.83,
        shine=shine,
    )
    for i in range(3):
        d = i / 2
        path = [
            [0.316, -0.044, 0.544 - 0.157 * d, 0.069],
            [0.478, -0.060, 0.431 - 0.201 * d, 0.080],
            [0.503, 0.013, 0.298 - 0.201 * d, 0.086],
            [0.464, 0.189, 0.205 - 0.197 * d, 0.076],
            [0.403, 0.319, 0.134 - 0.177 * d, 0.053],
            [0.333, 0.424, 0.106 - 0.144 * d, 0],
        ]
        lock(
            g,
            "Twine" + str(i + 1),
            path,
            axis=[0, 0, 1],
            depth=0.71,
            twist=-10 + 12 * i,
            shine=shine,
            tint=1 - 0.087 * i,
        )


def fall(g, length, wave, shine, style):
    # Layers drift backwards as they reach the shoulders. Stagger both phase and end height.
    short = style == "bob"
    ratio = min(1.0, length / 2.25)
    rhythm = 0.53 + 0.47 * ratio
    for layer, (count, y, w) in enumerate(((8, 0.363, 0.160), (7, 0.579, 0.159))):
        for j, s in enumerate(np.linspace(-1, 1, count)):
            phase = j * 1.84 + layer * 1.40
            height = length * (0.95 + 0.071 * np.cos(phase)) * (1 - 0.108 * abs(s))
            t = np.linspace(0, 1, 14)
            back = style == "bob"
            wide = (0.43 + 0.18 * np.sin(t * 2.42)) if back else (0.356 + 0.602 * np.sin(t * 2.01))
            x = s * wide + (0.032 + 0.101 * t) * wave * rhythm * np.sin(12.6 * rhythm * t + phase)
            yy = (
                y
                - 0.215 * abs(s) ** 2
                + 0.045 * np.sin(12 * rhythm * t + phase)
                + (0.152 + 0.126 * abs(s)) * (1 - np.exp(-5 * t))
            )
            z = 0.245 - (height + 0.245) * t
            ease = (
                np.minimum(1.0, t * 7.7) if not short else np.sin(np.minimum(1.0, t * 3.18) * np.pi * 0.5)
            )
            x *= 0.51 + 0.49 * ease
            yy = yy * ease + (0.255 + 0.054 * layer) * (1 - ease)
            x[-1] += np.sign(s) * 0.192 * np.cos(phase - 0.1) * wave * ratio
            z[-1] += 0.064 * wave * ratio
            width = (
                w
                * (0.69 + 0.07 * np.sin(phase) + 0.32 * np.sin(t * 3.0))
                * np.minimum(1, ((1 - t) * 3.13) ** 0.93)
            )
            if short:
                width *= 0.70 + 0.24 * ratio
            data = np.column_stack((x, yy, z, width))
            lock(
                g,
                f"Curl{layer + 1}-{j + 1:02d}",
                data,
                depth=0.78,
                twist=28 * np.sin(7 * t + phase),
                tint=(0.7 if not layer else 1) + 0.07 * np.cos(phase),
                shine=shine * 0.81,
            )
    for sign, label in [(-1, "R"), (1, "L")]:
        side = g.child(label, scale=[sign, 1, 1])
        direction = 1 if sign > 0 else -0.63
        for i in range(3):
            t = np.linspace(0, 1, 15)
            z = 0.214 - (length * (0.904 - 0.096 * i) + 0.228) * t
            xx = 0.363 + 0.73 * np.sin(2.05 * t) if style == "long" else 0.397 + 0.175 * np.sin(3 * t)
            wiggle = (0.051 + 0.125 * t) * wave * rhythm
            x = xx + 0.038 * i + wiggle * np.sin(12 * t * rhythm + direction * 0.42 + i * 2.09)
            y = 0.096 + 0.32 * t + 0.10 * np.sin(11 * t * rhythm + 0.91 * i + direction * 0.35) + 0.062 * i
            x[:2] *= [0.57, 0.84]
            y[:2] += [0.079, 0.067]
            x[-1] -= 0.147 * wave * ratio
            z[-1] += 0.074 * wave * ratio
            w = (0.089 - 0.026 * i) * (0.84 + 0.30 * np.sin(np.pi * t)) * np.minimum(1, (1 - t) * 3.33)
            lock(
                side,
                "Loop" + str(i + 1),
                np.column_stack((x, y, z, w)),
                depth=0.76,
                twist=35 * np.sin(8 * t),
                tint=1 - 0.139 * i,
                shine=shine,
            )
        path = [
            [0.371, 0.058, 0.333, 0.040],
            [0.466, 0.022, 0.152, 0.050],
            [0.511, 0.045, -0.065, 0.053],
            [0.616, 0.043, -0.273, 0.041],
            [0.683, 0.082, -0.497, 0.030],
            [0.637, 0.011, -0.64, 0.014],
            [0.548, -0.036, -0.692, 0],
        ]
        if style == "bob":
            path = np.array(path)
            path[:, 2] *= 0.77
        lock(side, "Flyaway", path, depth=0.57, tint=1.25, grooves=3, accent=True, shine=shine)
        data = np.array(
            [
                [0.344, -0.08, 0.201, 0.035],
                [0.389, -0.115, 0.058, 0.047],
                [0.399, -0.08, -0.131, 0.043],
                [0.424, -0.125, -0.383, 0.044],
                [0.327, -0.339, -0.555, 0.053],
                [0.433, -0.505, -0.756, 0.048],
                [0.456, -0.565, -0.866, 0.04],
                [0.360, -0.610, -0.971, 0.028],
                [0.361, -0.585, -1.052, 0.015],
                [0.432, -0.588, -1.064, 0],
            ]
        )
        data[4:, 0] += 0.063 * direction * np.sin(np.arange(6) * 1.56)
        if style == "bob":
            data = np.array(
                [
                    [0.328, -0.105, 0.227, 0.041],
                    [0.395, -0.107, 0.080, 0.059],
                    [0.419, -0.124, -0.094, 0.057],
                    [0.428, -0.146, -0.247, 0.052],
                    [0.381, -0.207, -0.409, 0.034],
                    [0.308, -0.254, -0.490, 0],
                ]
            )
        roll = [0, 4, 0, 15, 28, 7, -16, -24, 10, 18]
        lock(side, "Tendril", data, depth=0.66, twist=roll[: len(data)], tint=1.17, shine=shine)


def hair(g, spec):
    keys(
        spec,
        (
            "style",
            "length",
            "wave",
            "part",
            "bangs",
            "sweep",
            "shine",
            "tuft",
            "stars",
            "width",
            "guides",
            "locks",
            "star_size",
        ),
        location="hair",
    )
    boolean_flags(spec, "stars", "tuft")
    style = spec.get("style", "long")
    if style not in ("long", "bob"):
        raise ValueError("Choose long or bob hair")
    short = style == "bob"
    length = param(spec, "length", 0.91 if short else 2.70, 0.54 if short else 1.45, 1.38 if short else 4.4)
    wave = param(spec, "wave", 0.68 if short else 1, 0.0, 1.40)
    shine = param(spec, "shine", 0.68, 0, 1)
    g = g.child(scale=[param(spec, "width", 1, 0.91, 1.12), 1, 1])
    edits = spec.get("locks", {})
    if (
        not isinstance(edits, dict)
        or len(edits) > 64
        or any(not isinstance(v, dict) or not v or k.endswith("Fork") for k, v in edits.items())
    ):
        raise ValueError("Use up to 64 named lock edits")
    g.lock_edits.update(edits)
    cap(g)
    fall(g, length, wave, shine, style)
    for i, s in enumerate(np.linspace(-1, 1, 7)):
        lock(
            g,
            "Back" + str(i + 1),
            [
                [-0.10, -0.196, 0.646, 0.050],
                [0.18 * s, 0.019, 0.742 - 0.044 * s * s, 0.112],
                [0.32 * s, 0.327 - 0.126 * s * s, 0.671 - 0.085 * s * s, 0.132],
                [0.388 * s, 0.531 - 0.24 * s * s, 0.471 - 0.111 * s * s, 0.132],
                [0.38 * s, 0.60 - 0.137 * s * s, 0.199 - 0.097 * s * s, 0.111],
                [0.272 * s, 0.646 - 0.111 * s * s, 0.016, 0.095],
                [0.151 * s, 0.691 - 0.130 * s * s, -0.134, 0.065],
                [0.217 * s, 0.617, -0.316, 0],
            ],
            depth=0.78,
            tint=0.95 + 0.072 * np.sin(i * 17),
            shine=shine,
        )
    for sign, label in [(-1, "R"), (1, "L")]:
        side = g.child(label, scale=[sign, 1, 1])
        crown(side, sign, shine)
        temple(side, sign, shine)
    fringe(
        g,
        param(spec, "part", 0, -0.10, 0.10),
        param(spec, "bangs", 1, 0.54, 1.44),
        param(spec, "sweep", 0, -0.125, 0.125),
        shine,
    )
    if spec.get("tuft", True):
        lock(
            g,
            "Antenna",
            [
                [-0.102, -0.173, 0.657, 0.034],
                [-0.205, -0.115, 0.749, 0.038],
                [-0.217, -0.053, 0.904, 0.033],
                [-0.133, -0.012, 1.019, 0.024],
                [-0.017, 0.024, 1.043, 0.016],
                [0.095, 0.016, 1.004, 0.009],
                [0.14, 0.002, 0.938, 0],
            ],
            depth=0.72,
            axis=[-0.4, 0, -1],
            shine=shine,
            tint=1.16,
            grooves=3,
            accent=True,
        )
    size = param(spec, "star_size", 1, 0.64, 1.45)
    if spec.get("stars", True):
        star(g, "Star", [-0.377, -0.474, 0.439], 0.081 * size, -7, basis=rotation([-11, 0, -30]))
        star(g, "Starlet", [-0.443, -0.413, 0.323], 0.051 * size, 29, basis=rotation([-10, 0, -33]))
        g.cord("Pin", "gold", [[-0.377, -0.474, 0.439], [-0.351, -0.310, 0.436]], 0.015)
        g.cord("Pinlet", "gold", [[-0.443, -0.413, 0.323], [-0.401, -0.237, 0.326]], 0.011)
    extra = spec.get("guides", [])
    if not isinstance(extra, list) or len(extra) > 32:
        raise ValueError("Use an array of at most 32 custom locks")
    for i, h in enumerate(extra):
        guide(g.child(f"Custom{i + 1:02d}"), h)
    for key in edits:
        if g.prefix + key + ".Root" not in g.pins:
            raise ValueError("Unknown hair lock: " + key)
