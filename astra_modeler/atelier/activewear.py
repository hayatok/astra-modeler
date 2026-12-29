# SPDX-License-Identifier: GPL-3.0-or-later
"""Close-fitting athletic variants, from the same section curves as the body."""

import numpy as np

from ..character.geometry import angles, mix, section, stack
from .body import ARM, LEG, SIDES, TORSO, foot_axis
from .geometry import bell, ramp, ribbon, stroke, tube


def runsuit(g, cage):
    skin = g.pieces["Body.Skin"]
    n = 56
    a = angles(n)
    axis = stack(np.sin(a), -np.cos(a), 0)
    heights = np.array([356, 357, 360, 371, 374, 375])
    width, front, back = section(TORSO, heights).T
    band = tube(
        np.column_stack(
            [heights, heights * 0, (back - front) / 2 - 1, width + 6.3, (back + front) / 2 + 6.2]
        ),
        n,
    )
    # A belt seats into the waist. Follow the change of slope over the
    # pelvis, with a shallow dip at the front and rolled edges at each lip.
    band[..., 0] -= np.sin(a) * np.array([0.7, 0.2, 0.4, 2.21, 3.05, 3.58])[:, None]
    band[..., 1] += np.cos(a) * np.array([0.5, 0.2, 0.0, 0.24, 1.28, 1.72])[:, None]
    band[..., 2] += np.cos(a) * 2.48 + 2.1 * bell(np.cos(a), 1, 0.22) - 1.55 * np.sin(a) ** 2
    g.rings("Shorts.Belt", "gold", np.concatenate([band, (band - axis * 4)[::-1]]), closed=True)
    for i, k in enumerate((0, -1)):
        stroke(g, "Shorts.Binding" + str(i), "lining", band[k], 1.12, closed=True)
    for i, offset in enumerate((6, 20, 36, 50)):
        step = np.arange(offset - 1, offset + 2)
        loc = band[:, step] + axis[step][None, :, :] * 1.65
        loc = loc * 0.53 + loc[:, 1:2] * 0.47
        loc[:, :, 2] += np.array([-1.3, -1, 0, 0, 1, 1.3])[:, None]
        ribbon(g, "Shorts.Guide" + str(i), "jacket", loc, loc - 3.18 * axis[step][None, :, :])
    clasp = g.child("Shorts.Clasp", at=[0, -50, 369.68])
    # Round the long runs slightly. Collinear points on the end caps can
    # triangulate into slivers after armature evaluation or GLB export.
    path = [
        [-15.42, 0, -4],
        [-15, 0, -9],
        [-10, 0, -10],
        [10, 0, -10],
        [15, 0, -9],
        [15, 0, 6],
        [13, 0, 10],
        [8.6, 0, 10.42],
        [-10, 0, 10],
        [-15, 0, 9],
        [-15.34, 0, 5],
    ]
    stroke(clasp, "Rim", "lining", path, 2.26, closed=True, steps=2)
    # A low chamfered buckle sits over the canvas, with a central tongue.
    loop = np.asarray(path, float)
    p = [
        loop * [scale, 1, scale] + [0, depth, 0]
        for scale, depth in ((0.8, 0.91), (0.87, 0.26), (0.84, -1.7), (0.72, -2.24))
    ]
    clasp.rings("Catch", "gold", p)
    stroke(
        clasp,
        "Tongue",
        "leather",
        [[-5.0, -2.1, -0.36], [6.0, -2.34, -0.45], [13.0, -1.59, -0.22]],
        0.9,
        steps=2,
    )
    # Side inserts share the same moving cross-sections as the thigh. A
    # sleeve around each leg hides the soft transition to the base fabric.
    for sign, side in SIDES:
        f = g.child("Shorts", scale=(sign, 1, 1))
        a = angles(40)[None, :]
        h = np.array([478, 483, 491, 498, 500.5, 504, 505.25])[:, None] - np.sin(a) * 4.0
        x, y, rx, ry, slope = np.moveaxis(section(LEG, h), -1, 0)
        p = stack(x + np.sin(a) * (rx + 1.7), y - np.cos(a) * (ry + 1.7), h)
        axis = stack(np.sin(a), -np.cos(a), 0.0)
        fabric = mix(g.color("tights"), g.color("gold"), np.array([0, 0, 0, 0, 1, 1, 1])[:, None])
        fabric = np.broadcast_to(fabric, p.shape)
        f.rings(
            "Hem." + side,
            "tights",
            np.concatenate([p, (p - axis * 3.2)[::-1]]),
            closed=True,
            colors=np.concatenate([fabric, fabric[::-1]]),
        )
        # Use actual branch rows to locate the inserts and inherit skinning.
        # An analytic ellipse diverges quickly from a bent leg at the hip.
        waist = [cage.pattern[len(TORSO) - 7, (sign * k) % 32] for k in range(17)]
        sample = np.array([waist] + cage.thigh[side])
        front = [4.2, 3.95, 3.53, 3.07, 2.78, 2.54, 2.46, 2.45, 2.54, 2.86, 3.28]
        # Top of the insert slides just inside the belt. Stop before the hem.
        vv = np.linspace(0.48, 9.23, 40)
        v = vv.astype(int)
        width = section(list(enumerate(front)), vv)[:, 0]
        u = np.array([-1.0, -0.88, -0.8, -0.41, 0, 0.41, 0.8, 0.88, 1.0])[None, :]
        offset = 8.0 + u * width[:, None]
        ang = (offset - 8) * np.pi * (1 / 16 + ramp(vv[:, None], 6, 7) / 48)
        normal = stack(np.cos(ang), np.sin(ang), 0.0)
        ids = offset.astype(int)
        frac = (offset - ids)[..., None]

        def interp(data):
            def row(i):
                q = i[:, None]
                return data[sample[q, ids]] * (1 - frac) + data[sample[q, ids + 1]] * frac

            a = (vv - v)[:, None, None]
            return (1.0 - a) * row(v) + a * row(v + 1)

        base = interp(skin.points) * [sign, 1, 1]
        # Shallow offsets keep the fabric seated in motion, including above
        # the shorts' raised leg band. The whole insert is one closed shell.
        height = 1.41 + 2.33 * ramp(base[..., 2], 467, 477)
        loc = base + normal * height[..., None]
        color = mix(g.color("ribbon"), g.color("gold"), abs(u) > 0.85)
        ribbon(f, "Insert." + side, "ribbon", loc, base - normal * 1.5, colors=color)
        weights = interp(cage.weights)[:, :, 2 + int(sign < 0)]
        cage.attach["Shorts.Insert." + side] = np.tile(weights.ravel(), 2)


def mitts(g, cage):
    skin = g.pieces["Body.Skin"]
    t = skin.points[:, 2]
    glove = (t > 393) & (cage.arms > 0.96)
    digits = cage.weights[:, 4:].reshape(len(t), 10, 3)
    exposed = digits[:, :, 1:].sum((1, 2)) > 0.13
    skin.colors[glove & ~exposed] = g.color("lining") * 1.23
    for sign, side in SIDES:
        f = g.child("Arm." + side, scale=[sign, 1, 1])
        t = np.array([382, 383, 386, 392, 405, 416, 422, 426, 430, 432, 436])[:, None]
        cx, cy, rx, ry, slope = np.moveaxis(section(ARM, t), -1, 0)
        cx += 0.22 * np.maximum(t - 418, 0)
        cy -= 0.19 * np.maximum(t - 418, 0)
        a = angles(28)[None, :]
        extra = 3.1 + 4.21 * ramp(t, 416, 434)
        wrist = stack(cx + np.sin(a) * (rx + extra), cy - np.cos(a) * (ry + extra), t - np.sin(a) * slope)
        axis = stack(np.sin(a), -np.cos(a), 0)
        color = mix(g.color("boot"), g.color("gold"), ((t >= 430) & (t < 436)))
        color = np.broadcast_to(color, wrist.shape)
        f.rings(
            "Cuff",
            "boot",
            np.concatenate([wrist, (wrist - axis * 2.6)[::-1]]),
            colors=np.concatenate([color, color[::-1]]),
            closed=True,
        )
        stroke(f, "Edge", "lining", wrist[0], 1.72, closed=True)
        stroke(f, "Welt", "lining", wrist[-1], 1.45, closed=True)
        stroke(f, "Trim", "gold", wrist[1:8, 2], 1.18)


def trainers(g, opts):
    """Flat ankle shoe with a rounded toe box, heel counter and separate instep straps."""
    n = g.q(38, 54)
    a = angles(n)
    axis = stack(np.sin(a), -np.cos(a), 0)
    top = 902 - 59 * opts["boot"]
    sy, rx, ry = section(LEG, top)[1:4]
    upper = tube(
        [
            [top - 5, 67, sy, rx + 7, ry + 6.5],
            [top - 2, 67, sy, rx + 9, ry + 8],
            [top + 7, 67, sy, rx + 8.5, ry + 8.5],
            [top + 13, 67, sy, rx + 7, ry + 7.5],
            [873, 67, 6.6, 21.8, 25.5],
            [887, 67, 6.7, 21.2, 25.2],
            [897, 67, 6, 21, 25.4],
            [903, 67, 5, 21.5, 26],
            [915, 67, 0.6, 22.0, 32],
            [925, 67, -10, 22.5, 42],
            [938, 67, -21, 23, 54],
            [950, 67, -29, 24, 63],
            [958, 67, -33, 26, 67],
            [965, 67, -33, 26.6, 67.5],
            [977, 67, -33, 27, 67],
        ],
        n,
        2,
    )
    sole = tube(
        [
            [963, 67, -33, 26.5, 68],
            [966, 67, -33, 28, 69],
            [972, 67, -33, 29, 69.8],
            [982, 67, -33, 29.5, 70],
            [986, 67, -33, 29, 69.5],
            [988, 67, -33, 28, 68.6],
        ],
        n,
    )

    def last(p):
        x, y, t = np.moveaxis(p, -1, 0)
        width = 1 - 0.17 * ramp(y, -54, 13) * ramp(t, 912, 961)
        lift = 6.7 * ramp(-y, 75, 100) + 4.3 * ramp(y, 22, 36)
        arch = 3.2 * ramp(y, -41, -23) * ramp(y, 1, -18) * ramp(t, 967, 984)
        return foot_axis(stack(67 + (x - 67) * width, y, t - lift - arch))

    shoe = last(upper)
    tread = last(sole)
    for sign, side in SIDES:
        f = g.child("Boot." + side, scale=(sign, 1, 1))
        f.rings("Upper", "boot", shoe)
        f.rings("Sole", "sole", tread)
        stroke(f, "Piping", "lining", tread[1], 1.22, closed=True)
        stroke(f, "Lip", "lining", shoe[1], 1.77, closed=True)
        stroke(f, "Grip", "dark", tread[-2], 1.19, closed=True)
        # Two closures overlap the throat of the shoe.
        cuff = upper[[8, 9, 10, 11]].copy()
        cuff += axis * np.array([1.2, 3.4, 3.6, 1.3])[:, None, None]
        cuff[:, :, 2] = np.array([872, 874, 888, 890])[:, None] - np.sin(a) * 3
        f.rings("Ankle", "gold", last(np.concatenate([cuff, (cuff - axis * 4)[::-1]])), closed=True)
        strap = last(upper[16:20] + axis * 2.54)
        sel = np.arange(-n // 5, n // 5 + 1)
        ribbon(f, "Strap", "gold", strap[:, sel], last(upper[16:20] - axis * 0.8)[:, sel])
        rim = last(upper[22:26] + axis * 0.86)
        ribbon(f, "Guard", "jacket", rim[:, sel], last(upper[22:26] - axis * 2.3)[:, sel])
        stroke(f, "Toe", "gold", rim[0, sel], 1.01)
        stroke(f, "Top", "lining", shoe[2:21, 3], 1.8)
        stroke(f, "Back", "lining", shoe[3:25, n // 2], 1.58)
