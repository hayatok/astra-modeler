# SPDX-License-Identifier: GPL-3.0-or-later
"""Author Mei's twin knots in head-local coordinates. No Blender or add-on dependency.

python examples/atelier/author_hair.py > mei.json
Each record is a 3D stroke, from root to tip, with half width and half depth.
"""

import json
import math

locks, styles = {}, {}


def lock(name, zone, rank, knots, *, side=1, turn=0, detail=1, tone=1.0, facing=(0, -1, 0), segments=0):
    assert name not in locks and len(knots) > 2
    locks[name] = [[round(v, 4) for v in (side * x, y, z, w, d)] for x, y, z, w, d in knots]
    styles[name] = dict(
        zone=zone,
        rank=rank,
        detail=detail,
        turn=turn * side,
        tone=tone,
        facing=[side * facing[0], facing[1], facing[2]],
        segments=segments,
    )


for s, tag in ((1, "L"), (-1, "R")):
    # Gather from the nape past the ears, then wind around a pair of staggered knots.
    for j in range(4):
        a = 0.22 + j * 0.36
        x, y = math.sin(a), math.cos(a)
        lock(
            "Comb" + tag + str(j),
            "back",
            "primary" if j == 1 else "secondary",
            [
                [21 * x, 7 + 35 * y, 125, 2.4, 1.7],
                [30 * x, 6 + 48 * y, 140 - j * 8, 10, 5.5],
                [36 * x + 7, 8 + 56 * y, 117 - j * 5, 14, 8.3],
                [40 * x + 9, 11 + 51 * y, 95 - j * 4, 15, 7.7],
                [35 + 8 * x, 35 + 11 * y, 67, 14, 8],
                [50, 27, 44, 5, 3],
                [59, 26, 34, 0, 0],
            ],
            side=s,
            turn=23 - 7 * j,
            tone=0.89 + j * 0.04,
            facing=(x, y, 0),
        )
    for j in range(2):
        lock(
            "Nape" + tag + str(j),
            "back",
            "secondary" if j else "primary",
            [
                [2, 37 + 4 * j, 75 + 34 * j, 3, 2],
                [3, 62 - 15 * j, 94 + 36 * j, 9, 5],
                [9 + 8 * j, 68 - 13 * j, 103 + 27 * j, 12, 6],
                [21 + 6 * j, 64 - j * 7, 96 + j * 22, 12, 7],
                [33 + 6 * j, 54, 84 + 15 * j, 13.7, 6.5],
                [43, 40, 67 + 7 * j, 11, 6.4],
                [51, 27, 54, 0, 0],
            ],
            side=s,
            turn=31 - 16 * j,
            tone=0.99 - j * 0.09,
            facing=(0.2, 1, -0.1),
        )
    for j in range(3):
        lock(
            "Crest" + tag + str(j),
            "crown",
            "secondary",
            [
                [2, 4, 40, 4, 3],
                [9, -13 + j * 17, 33 + j * 1.5, 13, 7.5],
                [22, -19 + j * 17, 37, 16, 8],
                [36, -6 + j * 14, 44, 13.4, 7.8],
                [45, 11 + j * 9, 58, 11, 6],
                [56, 26, 58, 0, 0],
            ],
            side=s,
            turn=-26 + 14 * j,
            detail=2,
            tone=1.04 - j * 0.08,
            facing=(0, 0, -1),
        )

    # One inner mass and three separate, offset rings. The wraps pass around
    # the back of each knot so the selected silhouette survives a full orbit.
    def coil(i, angle, r, w, d):
        return [51 + math.cos(angle) * r, 20 + 6 * i, 44 + s * 4 + math.sin(angle) * r, w, d]

    lock(
        "Core" + tag,
        "tail",
        "primary",
        [
            [36, 16, 58, 6, 5],
            [46, 20, 51, 17, 15],
            [54, 25, 43 + s * 4, 27, 28],
            [63, 30, 35 + s * 4, 20, 22],
            [71, 34, 32, 7, 6],
            [73, 36, 30, 0, 0],
        ],
        side=s,
        turn=-14,
        tone=0.87,
        facing=(0, -0.9, -0.1),
    )
    for j in range(3):
        path = []
        for i in range(15):
            t = i / 14
            a = (1.01 - j * 0.62 + 1.94 * t) * math.pi
            r = (16.0 + j * 1.8) * (0.6 + 0.45 * math.sin(t * math.pi) ** 0.6)
            part = coil(j, a, r, 12.4, 8.7)
            part[1] += 30 * (t - 0.58)
            part[3] *= 0.82 + 0.31 * math.cos(2 * a + j)
            if i == 0:
                part[3:] = [5, 3]
            if i == 13:
                part[3:] = [5.4, 4.6]
            if i == 14:
                part[3:] = [0, 0]
            path.append(part)
        lock(
            "Roll" + tag + str(j),
            "tail",
            "primary" if j == 0 else "secondary",
            path,
            side=s,
            turn=26 - j * 15,
            detail=1,
            tone=(1.14, 0.82, 1.03)[j],
        )
    lock(
        "Fly" + tag,
        "tail",
        "accent",
        [
            [59, 16, 29, 1.9, 1.4],
            [76, 9, 22, 2.1, 1.4],
            [87, 17, 37, 1.6, 1.1],
            [82, 26, 51, 1, 0.6],
            [68, 33, 56, 0, 0],
        ],
        side=s,
        turn=36,
        detail=0,
    )
    lock(
        "Knot" + tag,
        "temple",
        "primary",
        [
            [8, 2, 41, 5, 4],
            [22, -16, 45, 15, 9],
            [41, -17, 59, 14, 8],
            [52, -6, 86, 13, 6.9],
            [51, -8, 109, 7, 4.7],
            [44, -14, 137, 0, 0],
        ],
        side=s,
        detail=2,
        turn=42,
        facing=(0.9, -0.5, -0.1),
    )
    lock(
        "Ringlet" + tag,
        "temple",
        "primary",
        [
            [23, -22, 62, 7, 5],
            [38, -33, 76, 9, 6.5],
            [43, -32, 107, 7.8, 6],
            [39, -35, 132, 6.9, 4],
            [46, -41, 150, 5.2, 3],
            [56, -48, 157, 4, 2.4],
            [59, -53, 169 + s * 5, 3.6, 2.5],
            [50, -59, 182 + s * 5, 1.8, 1.4],
            [42, -62, 179 + s * 5, 0, 0],
        ],
        side=s,
        detail=2,
        turn=42,
        tone=1.21,
        facing=(0.42, -1, 0),
        segments=3,
    )
    lock(
        "Curl" + tag,
        "temple",
        "accent",
        [
            [44, -32, 96, 1.1, 0.7],
            [43, -40, 128, 1.8, 1],
            [52, -46, 143, 1.8, 1.2],
            [64, -52, 155, 1, 0.6],
            [66, -58, 166, 0, 0],
        ],
        side=s,
        detail=0,
        tone=1.11,
    )
    lock(
        "Feather" + tag,
        "fringe",
        "secondary",
        [
            [7, -21, 43, 4, 3],
            [22, -40, 55, 12, 9],
            [35, -43, 73, 11.4, 6],
            [49, -38, 92, 8.3, 4.7],
            [58, -26, 100, 3.9, 2.8],
            [61, -13, 94, 0, 0],
        ],
        side=s,
        detail=2,
        turn=16,
        tone=0.96,
        facing=(0.5, -1, -0.2),
    )

# The part sits right of centre in the front view. A short inner lock and
# two large opposing sweeps produce a different contour above each eye.
lock(
    "Swell",
    "fringe",
    "primary",
    [
        [8, -14, 39, 6, 3],
        [0, -36, 45, 15, 7],
        [-7, -55, 62, 19, 10],
        [-16, -62, 80, 16, 8],
        [-27, -57, 93, 9.5, 6],
        [-43, -54, 102, 4.5, 3],
        [-53, -52, 100, 0, 0],
    ],
    detail=3,
    turn=-13,
    tone=1.06,
)
lock(
    "Shell",
    "fringe",
    "primary",
    [
        [7, -16, 38, 6, 3],
        [17, -39, 47, 14, 7],
        [25, -51, 68, 15, 8],
        [30, -52, 87, 10, 6.4],
        [29, -52, 100, 4.3, 3.2],
        [25, -52, 107, 0, 0],
    ],
    detail=3,
    turn=24,
)
lock(
    "Sickle",
    "fringe",
    "primary",
    [
        [10, -29, 48, 6, 4],
        [12, -55, 64, 10, 6],
        [9, -63, 78, 11, 7],
        [4, -65, 95, 8, 4.4],
        [-4, -63, 107, 3.7, 2.4],
        [-9, -60, 108, 0, 0],
    ],
    detail=2,
    turn=-28,
    tone=1.21,
)
lock(
    "Tick",
    "fringe",
    "accent",
    [[5, -63, 81, 2, 1], [9, -66, 95, 2.1, 1.6], [6, -60, 106, 1, 0.8], [1, -55, 109, 0, 0]],
    detail=0,
)
lock(
    "Arch",
    "fringe",
    "secondary",
    [
        [8, -12, 38, 3.4, 2.1],
        [-9, -35, 43, 9.5, 6],
        [-21, -49, 64, 11.4, 6.5],
        [-36, -50, 84, 9.2, 5.3],
        [-45, -47, 89, 7.3, 4],
        [-58, -40, 89, 0, 0],
    ],
    detail=2,
    turn=28,
)
lock(
    "Blaze",
    "fringe",
    "accent",
    [[-14, -63, 70, 2, 1.5], [-25, -66, 91, 2.8, 1.2], [-30, -62, 104, 1.3, 0.8], [-32, -54, 109, 0, 0]],
    detail=0,
)
lock(
    "Sprig",
    "crown",
    "accent",
    [
        [12, -23, 39, 1.6, 1.3],
        [0, -18, 23, 2.8, 1.9],
        [-14, -8, 15, 2.6, 1.4],
        [-25, 1, 18, 1.5, 0.92],
        [-26, 8, 27, 0, 0],
    ],
    turn=-22,
)
model = dict(
    format="astra-atelier-1",
    name="Mei",
    quality="game",
    hair=dict(
        style="free", part=0.42, whorl=-0.16, volume=1.0, shine=1.12, length=0.65, ombre=0.42, clips="none"
    ),
    body=dict(
        height=1.61,
        head=1.105,
        waist=1.04,
        legs=0.94,
        hips=1.04,
        shoulders=0.98,
        arms=1.12,
        bust=0.65,
        stance=1.1,
        definition=0.68,
    ),
    face=dict(
        eyes=1.07,
        opening=1.19,
        jaw=1.12,
        tilt=0.36,
        smile=0.92,
        mouth=0.48,
        iris=1.11,
        lid_curve=0.86,
        eye_level=0.86,
        cheeks=0.96,
        mouth_width=0.94,
        mouth_level=0.5,
        pupil_size=1.07,
    ),
    outfit=dict(style="sport", shoes="runner", sleeve="glove"),
    palette=dict(
        skin="FFCAAB",
        hair="285E78",
        sheen="A3FFFC",
        shadow="142444",
        brow="203956",
        jacket="19364D",
        shirt="344278",
        ribbon="F77C3A",
        iris="BC3A32",
        iris_light="FFD271",
        iris_top="701B36",
        boot="233048",
        tights="121D39",
        lining="6FE2C6",
        leather="2CD1B4",
        gem="85E6CC",
        gold="F9DB76",
        enamel="FFC765",
    ),
    locks=locks,
    lock_style=styles,
)
if __name__ == "__main__":
    print(json.dumps(model, indent=2))
