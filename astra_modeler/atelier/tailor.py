# SPDX-License-Identifier: GPL-3.0-or-later
"""Fitted panels use the rib cage and arm/leg stations, including at different proportions."""

import numpy as np

from ..character.geometry import angles, mix, section, stack
from .body import ARM, LEG, SIDES, foot_axis, trunk
from .geometry import bell, ramp, ribbon, stroke, tube


def badge(g, name, at, radius, sides=4, ratio=1.0, turn=0.0, rot=0.0):
    """Faceted metal inlay with a raised central cut."""
    plate = g.child(name, at=at, rotate=(0, rot, turn))
    a = angles(2 * sides)
    r = np.where(np.arange(2 * sides) % 2, ratio, 1.0) * radius
    face = stack(np.sin(a) * r, 0.0, np.cos(a) * r)
    tip = face * 0 + [0, -0.38 * radius, 0]
    rows = [face + [0, radius * 0.16, 0], face, face * 0.74 + [0, -0.12 * radius, 0], tip]
    piece = plate.rings("Cut", "gold", rows, smooth=False)
    return piece


def tension(t, s, c):
    """A rounded ridge rolls into a narrow shadow along each tension line."""
    # Use garment space, so a line can run across panel boundaries and the
    # trim still follows it. Choose different anchor points on the two sides.
    q = abs(s)

    def fold(anchor, line, width, falloff):
        d = (t - line) / width
        envelope = bell(s, anchor, falloff)
        return envelope * (bell(d, -0.72, 1.12) - 0.52 * bell(d, 0.66, 0.79))

    a = fold(0.31, 279 - 18 * q**1.3, 3.8, 0.32)
    a += 0.85 * fold(-0.26, 284 - 21 * q**1.3, 3.1, 0.28)
    a += 0.88 * fold(0.53, 292 - 12 * s, 3.6, 0.32)
    a += 0.83 * fold(-0.57, 309 - 24 * q, 3.1, 0.33)
    a += 0.52 * fold(0.41, 310 + 28 * s, 3.4, 0.31)
    a += 0.87 * fold(-0.33, 326 - 17 * s, 3.4, 0.34)
    a += 0.42 * fold(0.12, 341 - 18 * s, 3.1, 0.4)
    a += 0.50 * fold(-0.17, 219 - 14 * s, 2.7, 0.29)
    b = 0.95 * fold(0.58, 322 - 25 * s, 3.2, 0.37) + 0.78 * fold(-0.38, 309 - 18 * s, 3.52, 0.45)
    b += 0.63 * fold(-0.19, 281 + 21 * s, 3.53, 0.31)
    return a * ramp(c, 0.31, 0.87) + b * ramp(c, -0.24, -0.85)


def front(t, a, bust, ease=0.0, wrinkles=0.0):
    p = trunk(t, a, bust)
    x, y, v = np.moveaxis(p, -1, 0)
    s, c = np.sin(a), np.cos(a)
    # A continuous yoke over the clavicle. Do not follow the sharp corner of the
    # shoulder opening where the trunk cage joins the deltoid.
    radius = section([(166, 19), (181, 25), (189, 41), (198, 55), (210, 56), (225, 54)], t)[..., 0]
    x = x + (radius * s - x) * ramp(t, 221, 188)
    pad = 2.7 + ease
    # Cloth bridges the cleavage instead of tracing both lobes.
    y = y - c * (pad + bell(t, 255, 33) * (0.95 + 6 * bust * bell(x, 0, 15)))
    # The clavicle slopes into a wider back than the armhole cut.
    # Add seam allowance here as well as along the front binding.
    y += np.maximum(-c, 0.0) * (2.3 + 8 * np.abs(s) ** 2) * bell(t, 202, 17)
    y -= 1.9 * c**3 * bell(t, 280, 19)
    y -= c * 1.54 * wrinkles * tension(t, s, c)
    return stack(x + s * pad, y, v)


def bodice(g, cfg):
    bust = cfg["body"]["bust"]
    wrinkles = cfg["outfit"]["wrinkles"]

    def fitted(t, a, ease=0):
        cloth = front(t, a, bust, ease, wrinkles)
        if not under:
            # Allow the back of the yoke to cross the moving scapula. Use the
            # same pattern for the panel, its piping, darts and decorative seams.
            back = ramp(-np.cos(a), 0.12, 0.6)
            side = np.sin(a)
            extra = 4.0 * back * bell(t, 223, 15) * bell(abs(side), 0.75, 0.27)
            cloth[..., 0] += extra * side * 0.52
            cloth[..., 1] += extra
        return cloth

    trim = cfg["outfit"]["trim"]
    under = cfg["outfit"]["sleeve"] == "bolero"
    training = cfg["outfit"]["style"] == "training"
    sport = cfg["outfit"]["style"] == "sport"
    top = 191 if training else 181
    n = g.q(120, 160) if under else g.q(80, 120)
    a = angles(n)[None, :]
    s, c = np.sin(a), np.cos(a)
    upper = top + (251 - top) * np.abs(s) ** 1.7 + 3 * bell(c, 1, 0.1)
    # Keep the sloping collar and underside from cutting across long, non-planar quads.
    u = np.r_[np.linspace(0, 0.16, g.q(7, 11), endpoint=False), np.linspace(0.16, 1, g.q(37, 50))][:, None]
    stop = 371 if sport else 349 if cfg["outfit"]["style"] == "tailored" else 356
    if sport:
        upper = top + (251 - top) * np.abs(s) ** 2.15 + 3 * bell(c, 1, 0.1)
    if not training:
        # Tuck the high point of the yoke under the band. A narrow V that
        # rides on top of the collar exposed the lining in profile.
        upper = (upper + 192 + np.hypot(upper - 192, 2.3)) * 0.5
    if under:
        upper = 182.5 + 94.5 * abs(s) ** 3.45
    if not under:
        # Cut the side of the armhole lower where the upper arm meets the ribs.
        upper += 16 * abs(s) ** 8
    t = upper + u * (stop - upper)
    layer = fitted(t, a)
    if under:
        # Smooth the clavicle hollow under the stacked shirt and jacket.
        layer[..., 1] -= np.maximum(c, 0) * (
            1.8 * bell(t, 204 + abs(layer[..., 0]) * 0.07, 4)
            - 1.1 * bell(t, 210 + abs(layer[..., 0]) * 0.09, 5)
        )
    layer[..., 1] -= 1.0 * c * ramp(t, 214, 252)
    axis = stack(s, -c, 0)
    # Draw the panels into the surface and trace both boundaries with welt.
    dark = 1 - ramp(np.abs(s), 0.68, 0.74)
    ink = mix(g.color("jacket"), g.color("shirt"), dark)
    if under:
        ink = g.color("shirt")
    if training:
        ink = mix(g.color("tights"), g.color("jacket"), dark)
    if sport:
        panel = ramp(abs(s), 0.61, 0.70) * ramp(abs(s), 0.99, 0.92)
        ink = mix(g.color("shirt"), g.color("ribbon"), panel)
        fabric = 0.27 * bell(t, 243 + 14 * abs(s), 22) + 0.15 * bell(t, 217, 4) * abs(s)
        fabric += 0.16 * bell(t, 240 - 22 * s, 8) * bell(s, -0.30, 0.39) * ramp(c, 0.1, 0.8)
        fabric -= 0.23 * bell(t, 263 - 12 * abs(s), 6) * ramp(c, -0.21, -0.85)
        fabric -= 0.29 * bell(t, 282 - 18 * abs(s), 6) * abs(c)
        fabric += 0.12 * bell(t, 319 + 24 * abs(s), 4) * abs(c)
        ink = ink * (1 + fabric)[..., None]
    shade = 1 - 0.105 * bell(t, 279, 5) - 0.095 * bell(t, 322, 23) * np.abs(s) ** 2
    if trim == "uniform":
        # Shadow across the overlapped placket and folded fabric at the waist.
        shade -= 0.18 * bell(t, 263 + 12 * abs(s), 5) * np.maximum(c, 0)
        shade -= 0.1 * bell(t, 304 + 9 * abs(s), 4) * abs(s)
        shade -= 0.14 * bell(layer[..., 0], 0.0, 2.7) * np.maximum(-c, 0)
    # Pigment keeps narrow creases visible in the vertex-coloured export.
    shade += 0.36 * wrinkles * tension(t, s, c)
    shade -= 0.19 * wrinkles * ramp(c, 0.2, 0.92) * bell(t, 281 - 16 * abs(s), 4.5)
    colors = ink * shade[..., None]
    g.rings(
        "Top",
        "shirt" if not training else "jacket",
        np.concatenate([layer, (layer - (2.56 - 0.12 * ramp(t, 200, 241))[..., None] * axis)[::-1]]),
        closed=True,
        colors=np.concatenate([colors, colors[::-1] * 0.52]),
    )
    if not under:
        # The binding lies flatter along the bottom of both armholes.
        welt = 1.35 - 0.82 * abs(s[0]) ** 10
        stroke(g, "Binding", "gold" if not training else "ribbon", layer[0], welt, closed=True)
    for sign, side in SIDES:
        if under:
            t = np.linspace(276, 332, 22)
            path = fitted(t, 0.46 * sign, 1.0)
            path[:, 1] -= 0.92
            stroke(g, "Dart." + side, "dark", path, 0.67)
            continue
        angles0 = (0.732, np.pi - 0.732) if sport else (0.815, np.pi - 0.815)
        for back, ang in enumerate(angles0):
            aa = ang * sign
            start = top + (251 - top) * abs(np.sin(ang)) ** 1.7 + 3 * bell(np.cos(ang), 1, 0.1)
            if sport:
                start = top + (251 - top) * abs(np.sin(ang)) ** 2.15
            rows = np.linspace(start, 367 if sport else 333, 32)
            line = fitted(rows, aa, 1.0)
            line[:, 1] -= np.cos(ang) * ramp(rows, 214, 252)
            stroke(g, "Side" + str(back) + "." + side, "gold" if not training else "ribbon", line, 1.18)
        if trim == "uniform":
            for i, height in enumerate((251, 284, 315)):
                position = fitted(height, 0.485 * sign, 3.34)
                fixture = g.child("Button" + str(i) + "." + side, at=position, rotate=(0, 0, sign * 21))
                fixture.oval("Rim", "leather", [0, 0, 0], [5.5, 3.6, 5.4], n=12)
                fixture.oval("Stud", "gold", [0, -1, 0], [4.98, 3.68, 4.89], n=14)
                fixture.oval("Spec", "glint", [-1.2, -4.44, -1.6], [1.03, 0.5, 0.84], n=8)
        elif not training and not sport and trim != "minimal":
            t = np.linspace(217, 330, 33)
            path = fitted(t, 0.40 * sign, 1.0)
            path[:, 1] -= 0.93 * ramp(t, 214, 252)
            stroke(g, "Dart." + side, "leather", path, 0.41)
            for i, t in enumerate([292, 307, 322]):
                pos = fitted(t, 0.399 * sign, 2.3)
                g.oval("Button" + str(i) + "." + side, "gold", pos, [3.32, 2.0, 4.4], n=10)
    if training:
        return
    cup = tube(
        [
            [171, 0, 1, 20, 19],
            [173, 0, 1, 20.2, 19.2],
            [181, 0, 1, 20.4, 20.5],
            [189, 0, 1, 26, 26.2],
            [194, 0, 1, 34, 32.9],
        ],
        40,
    )
    if under:
        cup[:, :, 2] -= np.array([2.5, 1, 0, 0, -5.4])[:, None]
        cup[-1, :, :2] *= 1.117
        inside = cup - stack(np.sin(angles(40)), -np.cos(angles(40)), 0) * 3
        g.rings("Collar", "shirt", np.concatenate([cup, inside[::-1]]), closed=True)
        stroke(g, "Roll", "dark", cup[0], 0.73, closed=True)
    else:
        collar(g, cup)
    if "chest" not in cfg.get("emblem", {}).get("sites", []):
        tie(g, cfg, fitted)


def collar(g, cup):
    cup[:, :, 2] += 9 * np.maximum(np.cos(angles(40)), 0) ** 24 * np.array([[1, 0.85, 0.28, 0, 0]]).T
    inside = cup - stack(np.sin(angles(40)), -np.cos(angles(40)), 0) * 3
    g.rings("Collar", "jacket", np.concatenate([cup, inside[::-1]]), closed=True)
    stroke(g, "Edge0", "gold", cup[0], 1.07, closed=True)
    for s, side in SIDES:
        x = s * np.array([4.5, 4, 3, 1.7, 1])
        path = stack(x, -np.array([18, 18.8, 19.9, 22.7, 30]), cup[:, 0, 2] - [4, 2, 0, 0, 0])
        stroke(g, "Point." + side, "gold", path, 0.92)


def tie(g, cfg, fitted):
    if cfg["outfit"]["neck"] == "plain":
        return
    for s, side in SIDES:
        t = np.linspace(198, 243, 15)[:, None]
        u = np.array([-1, -0.86, -0.78, -0.5, 0, 0.5, 0.78, 0.86, 1])[None, :]
        k = (t - 198) / 45
        q = t - u * (1 + 5 * k) - 1.1 * np.sin(k * 3)
        line = fitted(q, s * (0.08 + 0.28 * k + u * (0.07 + 0.12 * k)), 2.8)
        line[..., 1] -= 2 + 1.5 * np.cos(3 * u) + 0.055 * (q - 200)
        tint = mix(g.color("ribbon"), g.color("gold"), np.maximum(abs(u) > 0.80, k > 0.94))
        ribbon(g, "Tie." + side, "ribbon", line, line + [0, 2.8, 0], colors=tint)
    pin = g.child("Pin", at=(0, -39.2, 198))
    if cfg["outfit"]["neck"] == "sun":
        pin.oval("Bar", "gold", [0, 6, 0], [5, 9, 5], n=12)
        badge(pin, "Rays", [0, 0, 0], 18, 10, 0.46)
    pin.oval("Seat", "gold", [0, -3, 0], [8.4, 8.0, 8.4], n=16)
    pin.oval(
        "Stone", "gold" if cfg["outfit"]["neck"] == "sun" else "gem", [0, -10.5, 0], [5.5, 2.0, 5.5], n=16
    )
    pin.oval("Fire", "glint", [-2, -12.4, -2], [1, 0.34, 1.1], n=8)


def shorts(g, cage):
    # The fitted unitard is painted on the same cage to prevent islands at
    # the groin during animation. Model the waist and actual hems on top.
    skin = g.pieces["Body.Skin"]
    skin.colors = skin.colors.copy()
    x, y, t = skin.points.T
    tailored = cage.cfg["outfit"]["style"] == "tailored"
    layer = (t > 338) & (t < (473 if tailored else 495)) & (cage.arms < 0.3)
    shade = 0.86 + 0.16 * bell(t[layer], 488, 14)
    shade -= 0.22 * bell(t[layer], 453 - np.abs(x[layer]) * 0.37, 6)
    skin.colors[layer] = g.color("tights") * shade[:, None]
    if cage.cfg["outfit"]["style"] == "sport":
        from .activewear import runsuit

        runsuit(g, cage)
        return
    belt = tube(
        [
            [329, 0, -4, 47, 38.2],
            [333, 0, -4, 48, 40],
            [347, 0, -3, 53, 42],
            [357, 0, -3, 57, 45],
            [365, 0, -3, 62, 46],
        ],
        48,
    )
    axis = stack(np.sin(angles(48)), -np.cos(angles(48)), 0)
    if tailored:
        # The belt must clear the trouser waistband as the hip opens.
        belt += axis * np.array([1.2, 1.0, 1.4, 3.1, 2.8])[:, None, None]
    buckle = cage.cfg["outfit"]["trim"] == "uniform" or tailored
    g.rings(
        "Shorts.Belt",
        "lining" if buckle else "jacket",
        np.concatenate([belt, (belt - axis * 2.65)[::-1]]),
        closed=True,
    )
    if buckle:
        for i in (1, 3):
            stroke(g, "Shorts.Binding" + str(i), "ink", belt[i], 1.05, closed=True)
        a = angles(40)

        def rounded(u):
            return np.sign(u) * np.abs(u) ** 0.32

        x, z = rounded(np.sin(a)), rounded(np.cos(a))
        rows = [
            [16, 10, -44],
            [16, 10, -48],
            [15, 9, -49],
            [12.4, 6.6, -49],
            [11.8, 6.0, -48],
            [11.8, 6.0, -44],
        ]
        grid = [stack(x * w, d - 0.12 * z * h, 345 + z * h) for w, h, d in rows]
        g.rings("Shorts.Buckle", "gold", grid, closed=True)
        stroke(
            g, "Shorts.Prong", "gold", [[14, -48, 344], [8, -48.83, 345], [3, -48.3, 345]], 1.27, steps=2
        )
    if tailored:
        from .bolero import trousers

        trousers(g, cage, belt)
        return
    for s, side in SIDES:
        edge = tube(
            [
                [482, 44.7, 6, 42.2, 49.8],
                [490, 44.9, 6, 41.8, 49.5],
                [499, 45, 6, 41.1, 48.7],
                [501, 45, 6, 40.4, 48.1],
            ],
            32,
        )
        axis = stack(np.sin(angles(32)), -np.cos(angles(32)), 0)
        band = np.concatenate([edge, (edge - 4 * axis)[::-1]])
        g.rings("Shorts.Hem." + side, "tights", band * [s, 1, 1], closed=True)


def pleats(g, options):
    n = options["folds"]
    k = g.q(6, 9)
    a = angles(n * k)[None, :]
    phase = np.cos(n * a)
    pleat = 1 - np.maximum(-phase, 0) ** 5
    s, c = np.sin(a), np.cos(a)
    t = np.array(
        [
            0,
            0.10,
            0.19,
            0.29,
            0.40,
            0.52,
            0.64,
            0.76,
            0.812,
            0.844,
            0.853,
            0.889,
            0.90,
            0.942,
            0.949,
            0.988,
            1.0,
        ]
    )[:, None]
    fall = 115 * options["length"]
    z = 354 + fall * t + 5 * t * np.cos(2 * a) + t**3 * (1.34 * np.sin(a * 3) + 2.2 * pleat)
    # Grade at the high hip and seat independently of the hem. When a skirt
    # gets longer its waist-to-hip section must not scale down with it.
    station = [354, 366, 374, 393, 410, 430, 450, 485, 535, 600]
    hip = np.interp(z, station, [56, 63, 69, 80.5, 86.0, 89.5, 91, 94, 98, 102])
    seat = np.interp(z, station, [44, 47, 50, 56, 62, 66, 68, 74, 82, 96])

    def envelope(line, minimum):
        return 0.5 * (line + minimum + np.hypot(line - minimum, 3.0))

    x = envelope(54 + 54 * options["flare"] * t**0.90, hip) + 3.5 * t * pleat
    y = envelope(44 + 49 * options["flare"] * t**0.86, seat) + 4.2 * t * pleat
    offset = -2.1 + 5.1 * ramp(z, 356, 399)
    # An overlapping knife fold has a narrow dark return, not a sine wave.
    crease = (0.13 + 1.15 * t**0.8) * np.maximum(-phase, 0) ** 1.5
    skew = 0.022 * np.sin(n * a) * t
    grid = stack((x - crease * 2) * np.sin(a + skew), offset - (y - crease * 1.9) * np.cos(a + skew), z)
    base = mix(g.color("skirt"), g.color("lining"), 1 - pleat)
    stripe = mix(base, g.color("gold"), ((t >= 0.844) & (t < 0.949)).astype(float))
    cloth = mix(stripe, g.color("ribbon"), ((t >= 0.853) & (t < 0.90)).astype(float))
    cloth *= ((0.88 + 0.14 * t - 0.25 * crease) * (1 - 0.055 * phase))[..., None]
    inner = grid - stack(s, -c, 0) * 1.9
    g.rings(
        "Skirt.Knife",
        "skirt",
        np.concatenate([grid, inner[::-1]]),
        closed=True,
        colors=np.concatenate([cloth, cloth[::-1] * 0.38]),
    )
    stroke(g, "Skirt.Edge", "lining", grid[-1], 1.1, closed=True, n=5)
    if options["trim"] == "uniform":
        # A second hem with its folds offset half a pleat, tucked under the first.
        drop = np.array([-28, -12, -4, 8, 14, 16])[:, None]
        offset = 0.42 * np.pi / n
        a1 = a + offset
        # A short underskirt clears both thighs even where its pleats
        # fall between the ridges of the outer fabric.
        rad = 0.922 + 0.023 * np.cos(n * a1) + 0.0010 * drop
        axis = stack(np.sin(a1), -np.cos(a1), 0)
        lining = stack(rad * x[-1] * np.sin(a1), 3 - rad * y[-1] * np.cos(a1), z[-1] + drop)
        g.rings(
            "Skirt.Lining", "lining", np.concatenate([lining, (lining - 1.7 * axis)[::-1]]), closed=True
        )
        stroke(g, "Skirt.Lip", "ink", lining[-1], 0.94, closed=True)
    return grid


def cuffs(g, cfg, cloth=None):
    for s, side in SIDES:
        glove = cfg["outfit"]["sleeve"] == "glove"
        heights = (
            [347, 350, 354, 359, 375, 392, 405, 410, 420, 431, 435]
            if glove
            else [409, 411, 415, 425, 432, 435]
        )
        t = np.array(heights)[:, None]
        cx, cy, rx, ry, slope = np.moveaxis(section(ARM, t), -1, 0)
        cx += 0.19 * np.maximum(t - 418, 0)
        cy -= 0.26 * np.maximum(t - 418, 0)
        a = angles(24)[None, :]
        axis = stack(np.sin(a) * s, -np.cos(a), 0)
        p = stack(
            s * (cx + np.sin(a) * (rx + 4.1 + 2.6 * ramp(t, 417, 434))),
            cy - np.cos(a) * (ry + 4.3 + 2.7 * ramp(t, 417, 434)),
            t - np.sin(a) * slope,
        )
        f = g.child("Arm." + side)
        if cloth is not None:
            cloth[f"Arm.{side}.Cuff"] = p
        f.rings("Cuff", "jacket", np.concatenate([p, (p - axis * 2.8)[::-1]]), closed=True)
        stroke(f, "Rim", "gold", p[0], 1.64, closed=True)
        stroke(f, "Hem", "lining", p[-1], 1.1, closed=True)
        badge(f, "Stud", [s * 136, -22.8, 420.5], 6.1, 4, 0.44, rot=s * -18)


def make(g, cfg, cage, *, cloth=None):
    bodice(g.child("Uniform"), cfg)
    shorts(g, cage)
    opts = cfg["outfit"]
    if opts["shoes"] == "runner":
        from .activewear import trainers

        trainers(g, opts)
    else:
        shoes(g, opts, cfg.get("emblem", {}).get("sites", []))
    if opts["style"] == "pleated":
        skirt = pleats(g, opts)
        if opts["sash"] != "none":
            from .drapery import sash

            sash(g, opts, skirt)
    if opts["sleeve"] == "bolero":
        from .bolero import jacket

        jacket(g, cage)
        return
    if opts["sleeve"] == "puff":
        blouson(g, cfg)
    if opts["style"] == "sport":
        if opts["sleeve"] == "glove":
            from .activewear import mitts

            mitts(g, cage)
    elif opts["style"] != "training":
        cuffs(g, cfg, cloth)


def shoes(g, opts, sites=()):
    # The sole is an arched last. Its two supports, toe tread and heel, share
    # the same floor even when the shaft height changes.
    top = 899.0 - 65 * opts["boot"]
    rows = np.array(
        [
            [top - 6, 67, 7.0, 21, 22.5],
            [top + 10, 67, 7.0, 20, 22.8],
            [875, 67, 6, 19, 22],
            [886, 67, 6.7, 18.1, 21.4],
            [893, 67, 5, 19.6, 23],
            [900, 67, 4.5, 17.6, 22.8],
            [908, 67, 4, 19, 25],
            [917, 67, 2, 19.4, 28.6],
            [928, 67, -5, 20, 36],
            [936, 67, -14, 20.1, 44.5],
            [945, 67, -22, 20.4, 51.1],
            [951, 67, -26, 21.3, 55.4],
            [958, 67, -28, 22.7, 57.1],
            [970, 67, -28.5, 23.6, 57.8],
            [979, 67, -28.5, 24, 58],
        ]
    )
    if opts["boot"] > 1.7:
        levels = [t for t, *_ in LEG if top + 16 < t < 870]
        rows = np.insert(rows, 2, [[t, 67, 7, 18, 20] for t in levels], axis=0)
    shaft = rows[:, 0] < 875
    rows[shaft, 1:] = section(LEG, rows[shaft, 0])[:, :4] + [0, 0, 5, 5]
    n = g.q(32, 48)
    a = angles(n)

    def last(grid):
        x, y, t = np.moveaxis(grid, -1, 0)
        lift = 31 * ramp(y, -39, 14) * ramp(t, 925, 978)
        width = 1 - 0.20 * ramp(y, -51, 7) * ramp(t, 905, 958)
        toe = 1.9 * ramp(-y, 68, 84) * ramp(t, 959, 983)
        return foot_axis(stack(67 + (x - 67) * width, y, t - lift - toe))

    upper = last(tube(rows, n, 2))
    outsole = tube(
        [
            [976, 67, -28.5, 24.1, 58],
            [978, 67, -28.5, 25, 58.8],
            [984, 67, -28.5, 25, 58.8],
            [988, 67, -28.2, 24.1, 58],
        ],
        n,
    )
    sole = last(outsole)
    heel = foot_axis(
        tube(
            [
                [942, 67, 12, 16, 16],
                [951, 67, 12, 16, 14],
                [976, 67, 13, 12, 11],
                [985, 67, 13, 11.5, 11],
                [988, 67, 13, 11.5, 11.1],
            ],
            16,
        )
    )
    turnover = tube(
        [
            [top - 5, 67, 7, 25, 25],
            [top - 1, 67, 7, 26, 26.5],
            [top + 19, 67, 7, 25.6, 27],
            [top + 33, 67, 7, 29.6, 31],
        ],
        n,
    )
    turnover[:, :, 0] += rows[0, 1] - 67
    turnover[:, :, 1] += rows[0, 2] - 7
    turnover[:, :, 0] += np.sin(a) * (rows[0, 3] - 19)
    turnover[:, :, 1] -= np.cos(a) * (rows[0, 4] - 22)
    cut = np.maximum(np.cos(a), 0) ** 12
    turnover[:, :, 2] -= np.array([0.75, 1.5, 10, 17])[:, None] * cut
    if opts["boot"] > 1.7:
        # A split top and a second scalloped line above the shin.
        turnover[:, :, 2] += (11 * cut - 5 * np.sin(a) ** 2)[None, :] * np.array([1, 0.94, 0.37, 0.15])[
            :, None
        ]
        turnover[:, :, 0] += section(LEG, turnover[:, :, 2])[..., 0] - rows[0, 1]
    turnover = foot_axis(turnover)
    axis = stack(np.sin(a), -np.cos(a), 0)
    for sign, side in SIDES:
        f = g.child("Boot." + side, scale=[sign, 1, 1])
        f.rings("Upper", "boot", upper)
        f.rings("Heel", "leather" if opts["trim"] == "uniform" else "gold", heel)
        f.rings("Sole", "sole", sole)
        f.rings("Welt", "gold", np.concatenate([sole[:3] + axis * 0.68, sole[1:2] - axis * 2]), closed=True)
        f.rings("Fold", "leather", np.concatenate([turnover, (turnover - 3 * axis)[::-1]]), closed=True)
        stroke(f, "CuffEdge", "gold", turnover[-1], 1.85, closed=True)
        stroke(f, "Lip", "shirt", turnover[0], 0.96, closed=True)
        for i in [-2, 2]:
            f.oval("Button" + str(i), "gold", turnover[-1, i] + [0, -1, -6], [2.2, 1.7, 2.7], n=8)
        if opts["boot"] > 1.7:
            stroke(f, "Spine", "gold", upper[2:-1, n // 2], 0.86)
            stroke(f, "Piping", "lining", upper[1:-3, 0], 0.73)
        if opts["style"] == "tailored" or "boot." + side in sites:
            continue
        row = upper[-19]
        if opts["trim"] != "piping":
            if opts["trim"] == "uniform":
                badge(f, "Star", row[0] + [0, -2.6, 0], 12.7, 5, 0.45, rot=36)
            continue
        f.rings(
            "Strap",
            "gold",
            np.array(
                [
                    row + [0, 0, -3],
                    row + axis * 1.9 + [0, 0, -2],
                    row + axis * 1.9 + [0, 0, 2],
                    row + [0, 0, 3],
                    row - axis * 1.9,
                ]
            ),
            closed=True,
        )
        stroke(f, "Vamp", "gold", upper[5:-1, 0], 0.83)
        badge(f, "Compass", row[0] + [0, -3, 0], 13.0, 4, 0.43, rot=0.0)
        badge(f, "Jewel", row[0] + [0, -7, 0], 7.3, 4, 0.87, rot=0.0)


def blouson(g, cfg):
    """Gather on two short cuffs. Inflate folds outward, clear of the chest."""
    t = np.array([242, 244, 247, 249, 253, 258, 265, 272, 279, 285, 289, 292, 294, 297, 301, 303])[:, None]
    a = angles(g.q(56, 80))[None, :]
    x, y, rx, ry, slope = np.moveaxis(section(ARM, t), -1, 0)
    u = (t - 242.0) / 61.0
    sn, cs = np.sin(a), np.cos(a)
    bloom = np.array([0, 0, 0, 1, 6, 10, 13, 15, 15.4, 13.8, 11, 7.6, 2, 0, 0, 0.0])[:, None]
    creases = 9 * a + 0.8 * np.sin(2 * np.pi * u) + 0.42 * np.cos(2 * a)
    folds = np.sin(creases) + 0.29 * np.cos(2 * creases - 0.76)
    extra = bloom * (1 + folds * (0.117 + 0.077 * bell(u, 0.79, 0.13)))
    edge = (t <= 248) | (t >= 296)
    bias = bell(t, 259, 25) * np.maximum(0, sn) ** 3 * (1.8 + 2.0 * cfg["body"]["definition"])
    px = x + sn * (rx + 4.8 + extra * 0.78) + bias + extra * 0.51
    # A puff sleeve gathers toward the outside. On the inward quadrant
    # reserve space for the bodice instead of inflating into the rib cage.
    gusset = ramp(-sn, 0.45, 0.98)
    px += (4.9 + 1.65 * ramp(t, 248, 264)) * gusset * bell(t, 257, 25)
    py = y - cs * (ry + 5.4 + extra)
    level = t + slope * sn + bloom * (0.12 * cs + 0.07 * np.cos(2 * a))
    col = mix(g.color("shirt"), g.color("jacket"), edge)
    shade = 0.93 + 0.12 * folds - 0.09 * bell(t, 293, 2.5) - 0.10 * bell(t, 251, 4)
    col = col * shade[..., None]
    for s, k in SIDES:
        arm = g.child("Arm." + k)
        p = stack(s * px, py, level)
        # Taper the folded facing at the narrowest point of the gathered seam.
        thickness = 1.54 - 0.73 * gusset * bell(t, 244, 8)
        inner = p - stack(s * sn, -cs, 0) * thickness[..., None]
        arm.rings(
            "Blouse",
            "shirt",
            np.concatenate((p, inner[::-1])),
            colors=np.concatenate((col, 0.69 * col[::-1])),
            closed=True,
        )
        for i, index in enumerate((0, 2, -3, -1)):
            # Flatten and set the inner edge of the braid into the seam. A
            # raised circular bead here digs into the chest when the arm rests.
            tuck = gusset[0] if i < 2 else np.zeros_like(gusset[0])
            route = p[index].copy()
            route[:, 0] += s * 0.28 * tuck
            stroke(
                arm,
                "Lace" + str(i),
                "gold" if i in (0, 3) else "ribbon",
                route,
                1.05 - 0.68 * tuck,
                closed=True,
            )
