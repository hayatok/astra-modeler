# SPDX-License-Identifier: GPL-3.0-or-later
"""An editable example ensemble. The individual head, hand and garment tools also work alone."""

import numpy as np

from ..scene import unit
from ..spec import boolean_flags, keys
from .geometry import angles, panel, param, section, stack
from .ornament import star

TORSO = [
    [6.789, 0.401, 0.306, 0.008],
    [6.918, 0.409, 0.31, 0.006],
    [7.112, 0.421, 0.334, 0.009],
    [7.295, 0.453, 0.349, -0.006],
    [7.492, 0.493, 0.412, -0.053],
    [7.677, 0.519, 0.447, -0.077],
    [7.788, 0.528, 0.425, -0.068],
    [7.891, 0.559, 0.36, -0.038],
    [8.045, 0.641, 0.306, 0.003],
    [8.131, 0.634, 0.266, 0.01],
    [8.184, 0.506, 0.235, 0.006],
    [8.223, 0.317, 0.195, 0.013],
    [8.267, 0.205, 0.170, 0],
]
OPEN = [
    [7.085, 0.224, 0.026],
    [7.119, 0.206, 0.051],
    [7.18, 0.186, 0.103],
    [7.252, 0.184, 0.121],
    [7.486, 0.239, 0.161],
    [7.726, 0.326, 0.171],
    [7.828, 0.369, 0.194],
    [7.865, 0.376, 0.137],
    [7.879, 0.373, 0.134],
    [7.942, 0.359, 0.186],
    [8.015, 0.324, 0.161],
    [8.109, 0.254, 0.118],
    [8.207, 0.188, 0.067],
    [8.239, 0.163, 0.031],
]
NECK = [
    [7.98, 0.207, 0.184, 0.017],
    [8.21, 0.181, 0.169, 0.016],
    [8.291, 0.156, 0.149, 0.013],
    [8.513, 0.145, 0.141, 0.008],
    [8.61, 0.161, 0.132, 0.015],
    [8.724, 0.194, 0.175, 0.031],
]


def blouse(g):
    g.profile("Neck", "skin", NECK, n=56)

    def warp(pts, a):
        z = pts[:, :, 2]
        t = np.exp(-((a * 0 + z - 7.587) ** 2) / 0.406) * np.maximum(np.cos(a), 0) ** 6
        q = pts.copy()
        # Fine pintucks, soft at the shoulder and gathered towards the waistband.
        q[:, :, 1] -= 0.011 * t * (0.5 + 0.5 * np.cos(a * 33 + 0.38 * np.sin(z * 10))) ** 2
        return q

    g.profile("Blouse", "shirt", TORSO, warp=warp, n=g.q(112, 168))
    z = np.linspace(6.967, 8.15, 44)
    rx, ry, cy = section(TORSO, z).T
    y = cy - ry
    for sign, name in ((1, "L"), (-1, "R")):
        path = stack(0.047 * sign, y - 0.014, z)
        g.cord("Placket." + name, "lace", path, 0.008, steps=1)
    for i, level in enumerate((7.375, 7.557, 7.746, 7.94)):
        rx, ry, cy = section(TORSO, level)
        g.oval("Pearl" + str(i + 1), "enamel", [0, cy - ry - 0.022, level], [0.023, 0.018, 0.023], n=16)
    collar(g.child("Collar"))


def collar(g):
    # A narrow split at center front opens into the neckline.
    z = np.linspace(8.128, 8.399, 17)[:, None]
    t = (z - 8.128) / 0.25
    notch = 0.031 + 0.15 * t**2
    a = notch + np.linspace(0, 1, 96)[None, :] * (2 * np.pi - 2 * notch)
    x = 0.206 - 0.022 * np.sin(np.pi * t)
    y = 0.196 - 0.025 * np.sin(np.pi * t)
    edge = z - 0.036 * t**3 * np.maximum(np.cos(a), 0) ** 13
    grid = stack(x * np.sin(a), 0.011 - y * np.cos(a), edge)
    radial = stack(np.sin(a), -np.cos(a), 0)
    panel(g, "Stand", "shirt", grid, grid - 0.025 * radial)
    # Sweep a single short arc along each of the front trims, then the top line.
    g.cord("Piping", "gold", grid[-1], 0.0063, steps=1)
    for k, side in ((0, "L"), (-1, "R")):
        p = grid[:, k, :]
        g.cord("Split." + side, "gold", p, 0.006, steps=1)
    a = angles(56)
    path = stack(0.231 * np.sin(a), -0.272 * np.cos(a), 8.153 + 0.032 * (1 - np.cos(a)))
    g.cord("Ribbon", "ribbon", path, 0.031, 0.015, axis=[0, 0, 1], closed=True, steps=1)
    g.pin("Throat", grid[-1, 0], "Stand")


def jacket(g):
    levels = np.array(OPEN)[:, 0]
    z = np.r_[np.linspace(levels[:-1], levels[1:], g.q(3, 5), endpoint=False).T.ravel(), levels[-1]][
        :, None
    ]
    # An open bolero with two facing strips, cut from a common height profile.
    rx, ry, cy = np.moveaxis(section(TORSO, z), -1, 0)
    opening, width = np.moveaxis(section(OPEN, z), -1, 0)
    rx = rx + 0.042 + 0.056 * np.exp(-(((z - 7.09) / 0.066) ** 2))
    ry = ry + 0.036 + 0.052 * np.exp(-(((z - 7.09) / 0.07) ** 2))
    start = np.arcsin(opening / rx)
    a = start + np.linspace(0, 1, g.q(69, 107))[None, :] * (2 * np.pi - 2 * start)
    hem = 0.073 * np.exp(-(((z - 7.085) / 0.101) ** 2)) * (1 - np.cos(a))
    p = stack(rx * np.sin(a), cy - ry * np.cos(a), z - hem)
    radial = stack(np.sin(a), -np.cos(a), 0)
    panel(g, "Bolero", "jacket", p, p - 0.027 * radial)
    g.cord("Hem", "gold", p[0], 0.010, n=10, steps=1)
    g.cord("Upper", "jacket", p[-1], 0.015, steps=1)
    for sign, side in ((1, "L"), (-1, "R")):
        panel_frame = g.child(side, scale=[sign, 1, 1])
        t = np.linspace(0, 1, 11)[None, :]
        # Limit the extension at the tip where a lapel changes direction.
        end = np.arcsin(np.minimum(0.975, (opening + width) / rx))
        lapel_angle = start - 0.032 + (end - start + 0.032) * t
        direct = stack(np.sin(lapel_angle), -np.cos(lapel_angle), 0)
        lapel = stack(
            rx * np.sin(lapel_angle),
            cy - ry * np.cos(lapel_angle),
            z - 0.073 * np.exp(-(((z - 7.085) / 0.101) ** 2)) * (1 - np.cos(lapel_angle)),
        )
        lapel += direct * (0.024 + 0.011 * np.sin(t * np.pi))[..., None]
        panel(panel_frame, "Revers", "shirt", lapel, lapel - direct * 0.028)
        panel_frame.cord("Braid", "gold", lapel[:, 0], 0.0105, steps=1)
        panel_frame.cord("Border", "gold", lapel[:, -1], 0.0082, steps=1, fit=True)
        panel_frame.oval("Stud", "gold", lapel[10, -1], [0.014, 0.013, 0.017], n=14)
        # A curved side seam.
        side_angle = 1.271 + 0.117 * np.sin((z - 7.1) * np.pi)
        seam = stack((rx + 0.003) * np.sin(side_angle), cy - (ry + 0.003) * np.cos(side_angle), z)[:, 0]
        panel_frame.cord("Seam", "jacket", seam, 0.0064, steps=1)


def bow(g):
    for sign, side in ((1, "L"), (-1, "R")):
        frame = g.child(side, scale=[sign, 1, 1])
        # A pinched silk loop with a pleat on its lit face and a shadowed lower return.
        a = angles(g.q(40, 72))[None, :]
        q = np.linspace(0, 1, g.q(21, 33))[:, None]
        r = 0.036 + 0.084 * np.sin(q * 2.04)
        x = 0.018 + 0.323 * q + 0.009 * q * np.sin(a)
        z = -0.027 * q - 0.064 * q**2.2 + r * np.sin(a)
        flap = (0.38 + 0.62 * q) * (0.015 * np.sin(a * 3 - 2.9 * q) + 0.009 * np.cos(5 * a + 2.4 * q))
        y = (
            -0.079 * q
            + 0.081 * (0.425 + 0.575 * q) * np.cos(a)
            + flap
            - 0.009 * q**3
            + 0.024 * np.sin(a) * q
        )
        y += 0.022 * q**2 * np.sin(a) ** 2
        grid = stack(x, y, z)
        color = (
            frame.color("ribbon")
            * (0.84 + 0.16 * q - 0.36 * np.maximum(-np.sin(a), 0) ** 3 + 0.074 * np.cos(3 * a + 2.4 * q))[
                ..., None
            ]
        )
        center = grid[-1].mean(0)
        last = grid[-1] - center
        tip = np.broadcast_to(center + [0.026, 0, 0], last.shape)
        rows = [center + [0.013, 0, 0] + last * 0.84, center + [0.023, 0, 0] + last * 0.51, tip]
        frame.rings(
            "Loop",
            "ribbon",
            np.concatenate((grid, rows)),
            colors=np.concatenate((color, [color[-1] * 0.90, color[-1] * 0.73, color[-1] * 0.58])),
        )
        # One continuous strip turns under itself at the hem. The underside has its own relief.
        t = np.linspace(0, 1, g.q(26, 42))[:, None]
        u = np.linspace(0, 1, g.q(24, 43))[None, :]
        theta = -1.095 + u * (2.41 + 1.44 * t**1.75)
        rx = 0.040 + 0.082 * t
        ry = 0.031 + 0.035 * t
        x = 0.035 + 0.165 * t + rx * np.sin(theta)
        roll = t**3 * (0.031 * np.sin(theta) - 0.055 * np.cos(theta))
        z = -0.012 - 0.421 * t + 0.04 * t * np.sin(theta) - 0.012 * t * t * np.cos(2 * theta) - roll
        y = (
            -0.006
            - 0.237 * np.sin(1.76 * t)
            - ry * np.cos(theta)
            + (0.0028 + 0.0062 * t) * np.sin(3.45 * theta + 2 * t)
        )
        outer = stack(x, y, z)
        # Offset along the section normal so thickness survives the rolled edge.
        tangent = np.gradient(outer, axis=1)
        d = unit(stack(-tangent[..., 1], tangent[..., 0], 0))
        inner = outer + d * (0.007 + 0.007 * t)[..., None]
        shade = 0.64 + 0.36 * t - 0.32 * np.maximum(-np.cos(theta), 0) + 0.09 * np.sin(3.45 * theta + 2 * t)
        fabric = frame.color("ribbon") * shade[..., None]
        panel(
            frame,
            "Tail",
            "ribbon",
            outer,
            inner,
            colors=np.concatenate([fabric, fabric * 0.46]).reshape(-1, 3),
        )
        frame.cord("Turn", "ribbon", (outer[-1] + inner[-1]) * 0.5, 0.0075, steps=1, fit=True)
    g.oval("Tie", "ribbon", [0, 0.050, -0.014], [0.057, 0.112, 0.062])
    g.oval("Knot", "ribbon", [0, -0.030, -0.007], [0.073, 0.069, 0.078])
    star(g, "Pin", [0, -0.096, 0.002], 0.103, -3)
    g.pin("Pin", [0, -0.096, 0.002])


def outfit(g, spec, kind):
    rule = spec.get("outfit", {})
    keys(rule, ("bow", "bow_scale", "bag", "drape", "hair_gap", "head_turn"), location="outfit")
    boolean_flags(rule, "bow", "bag", "drape")
    full = kind == "figure"
    root = g.child(at=[0, 0, 0 if full else -8.90])
    blouse(root.child("Shirt"))
    jacket(root.child("Jacket"))
    if rule.get("bow", True):
        bow(root.child("Ribbon", at=[0, -0.342, 8.118], scale=param(rule, "bow_scale", 1, 0.74, 1.26)))
    if full:
        lower(root, rule)


def rounded(g, key, role, center, size, radius, n=5, steps=None):
    """A rounded rectangle extruded through a radius on its rim."""
    x, y, z = np.asarray(size) / 2
    r = min(radius, x * 0.91, y * 0.91, z * 0.91)
    a = angles(n * 4) + np.pi / (n * 4)
    rows = []
    for lift, shrink in [
        (-z, 0.88 * r),
        (-z + 0.28 * r, 0.28 * r),
        (-z + r, 0),
        (z - r, 0),
        (z - 0.28 * r, 0.28 * r),
        (z, 0.88 * r),
    ]:
        xx = (x - r) * np.sign(np.cos(a)) + (r - shrink) * np.cos(a)
        yy = (y - r) * np.sign(np.sin(a)) + (r - shrink) * np.sin(a)
        rows.append(stack(xx, yy, lift) + center)
    g.rings(key, role, rows, pivot=center)


def belt(g):
    a = angles(100)[None, :]
    for key, role, r, r2, z, w in (
        ("Corset", "skirt", 0.449, 0.361, 6.971, 0.259),
        ("Strap", "dark", 0.464, 0.390, 6.871, 0.213),
        ("TrimTop", "leather", 0.470, 0.394, 6.972, 0.021),
        ("TrimBottom", "leather", 0.470, 0.394, 6.771, 0.020),
    ):
        profile = np.array(
            [
                [-0.50, -0.005],
                [-0.46, 0.001],
                [0.46, 0.001],
                [0.50, -0.005],
                [0.493, -0.027],
                [0.45, -0.037],
                [-0.45, -0.037],
                [-0.493, -0.027],
            ]
        )
        dz, offset = profile[:, :, None].transpose(1, 0, 2)
        p = stack((r + offset) * np.sin(a), -(r2 + offset) * np.cos(a), z + dz * w)
        g.rings(key, role, p, closed=True)
    for sign, k in ((1, "L"), (-1, "R")):
        g.cord(
            "Mount." + k, "leather", [[sign * 0.128, -0.420, 6.871], [sign * 0.128, -0.346, 6.871]], 0.023
        )
        tab = g.child(k, at=[sign * 0.254, -0.331, 6.871], rotate=[0, 0, sign * 27])
        rounded(tab, "Keeper", "leather", [0, 0, 0], [0.064, 0.067, 0.252], 0.013)
        for j, z in enumerate((-0.088, 0.088)):
            tab.oval("Rivet" + str(j), "gold", [0, -0.034, z], [0.011, 0.007, 0.011], n=10)
    path = []
    for i, (x, z) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for a in np.linspace(i * np.pi / 2, (i + 1) * np.pi / 2, 7):
            path.append([x * 0.099 + 0.031 * np.cos(a), -0.419, 6.87 + z * 0.092 + 0.031 * np.sin(a)])
    g.cord("Frame", "gold", path, 0.020, 0.016, axis=[0, -1, 0], closed=True, steps=1)
    g.cord(
        "Prong", "gold", [[-0.144, -0.429, 6.868], [-0.099, -0.441, 6.868], [-0.043, -0.432, 6.868]], 0.012
    )
    for i, x in enumerate((-0.059, 0.048, 0.165)):
        g.oval(
            "Eyelet" + str(i + 1), "leather", [x, -0.396 + x * x * 0.88, 6.868], [0.012, 0.006, 0.013], n=12
        )
    g.pin("Buckle", [0, -0.419, 6.87], "Frame")


def pouch(g):
    rounded(g, "Case", "leather", [0, 0, 0], [0.43, 0.167, 0.45], 0.032)
    x = np.linspace(-1, 1, 33)[None, :]
    t = np.linspace(0, 1, 13)[:, None]
    grid = stack(
        0.216 * x,
        -0.075 - 0.047 * np.sin(t * 2.14) + 0.010 * x * x,
        0.229 - t * (0.270 - 0.098 * np.abs(x) ** 1.22),
    )
    panel(g, "Flap", "boot", grid, grid + [0, 0.029, 0])
    g.cord("Edge", "dark", grid[-1], 0.008, steps=1)
    g.cord("Seam", "thread", grid[-2] + [0, -0.001, 0], 0.0027, steps=1)
    for k, s in enumerate((-1, 1)):
        g.cord(
            "Welt" + str(k),
            "dark",
            [[s * 0.196, -0.082, -0.18], [s * 0.202, -0.077, -0.01], [s * 0.202, -0.082, 0.191]],
            0.007,
        )
        rounded(g, "Loop" + str(k), "dark", [s * 0.104, 0.064, 0.159], [0.058, 0.09, 0.301], 0.015)
    rounded(g, "Tongue", "dark", [0, -0.090, -0.104], [0.071, 0.026, 0.212], 0.010)
    g.oval("Clasp", "gold", [0, -0.118, 0.033], [0.033, 0.018, 0.033], n=20)
    g.pin("Clasp", [0, -0.118, 0.033])


LEG = [
    (1.232, 0.126, 0.145, -0.018, 0.762),
    (1.527, 0.148, 0.165, 0.018, 0.765),
    (1.822, 0.164, 0.18, 0.067, 0.759),
    (2.222, 0.181, 0.205, 0.107, 0.731),
    (2.541, 0.217, 0.25, 0.101, 0.678),
    (2.782, 0.237, 0.249, 0.074, 0.644),
    (3.017, 0.227, 0.234, 0.021, 0.592),
    (3.281, 0.229, 0.22, -0.048, 0.541),
    (3.474, 0.247, 0.249, -0.081, 0.514),
    (3.637, 0.264, 0.27, -0.039, 0.489),
    (3.933, 0.278, 0.294, -0.008, 0.459),
    (4.364, 0.309, 0.317, 0.044, 0.416),
    (4.851, 0.345, 0.366, 0.058, 0.368),
    (5.444, 0.338, 0.35, 0.070, 0.335),
    (5.864, 0.315, 0.332, 0.067, 0.295),
    (6.262, 0.241, 0.293, 0.058, 0.214),
]
BOOT = [
    (0.133, 0.214, 0.493, -0.195),
    (0.220, 0.223, 0.49, -0.193),
    (0.286, 0.213, 0.472, -0.173),
    (0.356, 0.198, 0.415, -0.118),
    (0.463, 0.179, 0.309, -0.024),
    (0.570, 0.165, 0.241, 0.041),
    (0.713, 0.166, 0.192, 0.044),
    (0.804, 0.177, 0.193, 0.035),
    (0.859, 0.183, 0.196, 0.023),
    (1.015, 0.174, 0.192, 0.013),
    (1.196, 0.178, 0.211, 0.001),
    (1.381, 0.19, 0.217, 0.006),
    (1.469, 0.197, 0.229, 0.017),
]


def footwear(g):
    # A rounded toe and broad heel share an instep, narrowing to the fitted shaft.
    def last(p, a):
        t = np.clip((0.72 - p[:, :, 2]) / 0.42, 0, 1)
        pts = p.copy()
        pts[:, :, 0] *= 1 - t * (0.105 * np.tanh(2 * (p[:, :, 1] + 0.169)) - 0.03)
        pts[:, :, 2] += 0.045 * t * np.exp(-(((p[:, :, 1] + 0.22) / 0.24) ** 2))
        return pts

    g.profile("Upper", "boot", BOOT, n=g.q(48, 68), warp=last)
    g.profile(
        "Outsole",
        "sole",
        [
            (0.006, 0.218, 0.493, -0.198),
            (0.062, 0.230, 0.502, -0.198),
            (0.136, 0.231, 0.505, -0.194),
            (0.160, 0.222, 0.498, -0.197),
        ],
        n=58,
        warp=last,
        steps=2,
    )
    g.profile(
        "Welt",
        "dark",
        [(0.144, 0.228, 0.504, -0.196), (0.154, 0.235, 0.509, -0.196), (0.178, 0.228, 0.499, -0.195)],
        warp=last,
        steps=3,
    )
    rounded(g, "Heel", "sole", [0, 0.124, 0.061], [0.344, 0.339, 0.122], 0.039)
    # Turnover cuff in two layers with a stitch line at the folded edge.
    a = angles(64)[None, :]
    rows = np.array(
        [
            (1.348, 0.24),
            (1.369, 0.254),
            (1.411, 0.250),
            (1.563, 0.233),
            (1.62, 0.225),
            (1.631, 0.211),
            (1.625, 0.183),
            (1.56, 0.169),
            (1.40, 0.169),
            (1.351, 0.197),
        ]
    )
    z, r = rows[:, :, None].transpose(1, 0, 2)
    k = np.maximum(np.cos(a), 0) ** 25
    grid = stack(
        r * np.sin(a), 0.012 - (r + 0.017) * np.cos(a), z + 0.077 * k * np.maximum(0, 1 - (z - 1.34) / 0.21)
    )
    g.rings("Turnover", "leather", grid, closed=True)
    g.cord("Seam", "dark", grid[1], 0.009, closed=True, steps=1)
    g.cord("Stitch", "thread", grid[2], 0.003, closed=True, steps=1)

    def boot_point(x, z):
        r, d, y = section(BOOT, z)
        return np.array([x, y - d * np.sqrt(1 - (x / r) ** 2) - 0.010, z])

    for sign, side in ((1, "L"), (-1, "R")):
        # Two quarter seams follow the warped last, including its slight instep lift.
        t = np.linspace(0, 1, 41)
        levels = 0.515 - 0.35 * t + 0.043 * np.sin(t * np.pi * 2)
        rx, ry, cy = section(BOOT, levels).T
        angle = sign * (2.28 - 1.14 * t - 0.24 * np.sin(t * np.pi))
        panel_line = stack((rx + 0.003) * np.sin(angle), cy - (ry + 0.003) * np.cos(angle), levels)
        pts = last(panel_line[:, None], angle)[:, 0]
        g.cord("Guard." + side, "dark", pts, 0.0075, steps=1)
        p = [boot_point(sign * 0.112, z) for z in np.linspace(0.418, 1.393, 42)]
        g.cord("Brogue." + side, "leather", p, 0.010, steps=1)
        for j, z in enumerate(np.linspace(0.514, 1.272, 7)):
            q = boot_point(sign * 0.089, z)
            a = angles(14)
            path = q + stack(0.022 * np.cos(a), 0.006, 0.022 * np.sin(a))
            g.cord("Grommet." + side + str(j + 1), "gold", path, 0.0063, closed=True, steps=1, n=6)
            if j < 6:
                p = [
                    boot_point(sign * (1 - 2 * t) * 0.089, z + 0.1263 * t)
                    - [0, 0.021 + 0.010 * np.sin(t * np.pi) * sign, 0]
                    for t in np.linspace(0, 1, 9)
                ]
                g.cord("Lace." + side + str(j + 1), "leather", p, 0.011, n=8, steps=1)
        p = boot_point(0.0, 1.312)
        a = angles(44)
        major = 0.117 * (1 - np.cos(a))
        minor = 0.039 * np.sin(a)
        path = p + stack(
            sign * (0.012 + 0.74 * major + minor * 0.673),
            -0.034 - 0.022 * np.sin(a),
            -0.673 * major + 0.74 * minor,
        )
        g.cord("Tie." + side, "dark", path, 0.012, fit=True, steps=1, closed=True)
        path = p + np.array(
            [
                [0.01 * sign, -0.046, -0.011],
                [0.064 * sign, -0.070, -0.099],
                [0.101 * sign, -0.073, -0.266],
                [0.095 * sign, -0.072, -0.344],
            ]
        )
        g.cord("Tail." + side, "leather", path, 0.011)
        g.cord("Aglet." + side, "gold", [path[-1], path[-1] - [0.004 * sign, -0.005, 0.054]], 0.012)
    g.oval("Knot", "leather", [0, -0.231, 1.314], [0.039, 0.044, 0.035], n=16)
    g.pin("Toe", [0, -0.70, 0.148], "Upper")


def lower(g, rule):
    belt(g.child("Belt"))
    if rule.get("bag", True):
        pouch(g.child("Bag", at=[0.497, -0.431, 6.515], rotate=[-11, -8, 29]))
    g.profile(
        "Tights.Hip",
        "tights",
        [
            (5.788, 0.392, 0.262, 0.057),
            (6.228, 0.443, 0.306, 0.053),
            (6.611, 0.368, 0.25, 0.018),
            (6.929, 0.333, 0.263, 0.002),
        ],
    )
    for sign, name in ((1, "L"), (-1, "R")):
        frame = g.child(scale=[sign, 1, 1])
        frame.profile("Tights." + name, "tights", LEG, n=56)
        footwear(frame.child("Boot." + name, at=[0.764, 0, 0], rotate=[0, 0, 12]))
