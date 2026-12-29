# SPDX-License-Identifier: GPL-3.0-or-later
"""A second design after seeing the Sora comparison. Keep the original trial intact."""

import math


def through(t, values):
    step = t * (len(values) - 1)
    i = min(len(values) - 2, int(step))
    d = step - i
    return values[i] + (values[i + 1] - values[i]) * d


def alter(recipe, plan):
    # Change the axis common to each set of three strands. Keep their
    # original phase offsets. Ties and tips follow the new path on rebuilding.
    for tag, side in (("L", 1), ("R", -1)):
        keys = ["Weave" + tag + str(i) for i in range(3)]
        paths = [plan["clumps"][key]["path"] for key in keys]
        rows = list(zip(*paths, strict=True))
        for key in keys:
            recipe["locks"][key] = []
        for i, row in enumerate(rows):
            t = i / (len(rows) - 1)
            x0, y0, z0 = (sum(p[k] for p in row) / 3 for k in range(3))
            xc = side * through(t, [28, 33, 47, 60, 66, 73, 80, 87, 92]) + 1.85 * math.sin(5 * t) * t
            yc = through(t, [39, 53, 67, 77, 87, 93, 94, 96, 103])
            zc = 107 + 399 * t
            w = through(t, [0.81, 0.75, 0.79, 0.93, 1, 1.06, 1.12, 1.18, 1.12])
            depth = through(t, [0.88, 0.93, 1.0, 1.11, 1.15, 1.20, 1.17, 1.14, 1.08])
            for name, (x, y, z, a, b) in zip(keys, row, strict=True):
                p = [xc + w * (x - x0), yc + depth * (y - y0), zc + z - z0, w * a, depth * b]
                recipe["locks"][name].append([round(v, 5) for v in p])
    recipe["hair"].update(volume=1.02, lift=0.48, ombre=0.81, shine=1.12)
    return recipe


def refine(recipe):
    recipe["outfit"].update(boot=0.865, length=1.281, flare=1.173)
    recipe["body"].update(arms=1.007, waist=0.95, reach=1.115, grip=0.075, spread=1.01)

    def offset(where, delta, radius):
        return dict(at=where, delta=delta, scope="body", radius=radius, mirror=True)

    recipe["sculpt"] = [
        offset([67, -83, 968], [0, 10, 0], 79),
        offset([67, 19, 921], [0, -5, 0], 62),
        offset([15, 91, 510], [0, -6, 0], 72),
    ]
    return recipe


def loose_ends(recipe, plan):
    # Force a pause between the two large parted locks. Pull a thin, uneven
    # tendril across the temple and release it past the outside edge of the ear.
    locks = recipe["locks"]
    styles = recipe["lock_style"]
    for side, tag in ((1, "L"), (-1, "R")):

        def add(label, rows, zone="fringe", rank="accent", tone=1.04, turn=18, detail=1):
            key = label + tag
            locks[key] = [[x * side, y, z, w, d] for x, y, z, w, d in rows]
            styles[key] = dict(
                zone=zone,
                rank=rank,
                tone=tone,
                detail=detail,
                turn=turn * side,
                facing=[0.31 * side, -1, -0.07],
            )

        for j in range(2):
            key = "Bang" + tag + str(j)
            path = plan["clumps"][key]["path"]
            for i, point in enumerate(path):
                point[0] += side * [0, 1, 3.5, 5.3, 5, 2.5, 0, 0][i] * (1 if j == 0 else 0.69)
                point[3] *= [1, 0.86, 0.82, 0.88, 0.94, 1.12, 1.3, 1][i]
                point[2] += [0, 0, 1, 0, -1.4, -2, -1.8, 1][i]
            locks[key] = path
        add(
            "Lilt",
            [
                [3, -27, 51, 1, 0.8],
                [1.6, -51, 48, 1.6, 1.2],
                [4.8, -61, 57, 1.84, 1.47],
                [6.8, -62, 74, 1.30, 1],
                [5.9, -64, 87 + side * 3, 0.82, 0.72],
                [6.7, -63, 96 + side * 5, 0.47, 0.35],
                [(10.4 if side > 0 else 11.2), -59, 104.5 + side * 6.5, 0, 0],
            ],
            tone=1.14,
            turn=-24,
        )
        add(
            "Swoop",
            [
                [3, -23, 47, 1, 1],
                [1, -41, 42, 2.8, 2.3],
                [3.5, -55, 39, 3.78, 2.5],
                [10, -62, 46, 3, 2.65],
                [15, -67, 61 + side, 2.54, 1.96],
                [19, -68, 76 + side, 1.53, 1.40],
                [27, -65, 91 + side * 2, 0.94, 0.89],
                [38, -60, 98 + side * 3, 0, 0],
            ],
            turn=36,
            tone=1.11,
            detail=1,
        )
        add(
            "Wing",
            [
                [10, -30, 41, 3, 2],
                [26, -49, 53, 6, 4],
                [32, -55, 73 + side, 8, 4.3],
                [40, -56, 91 + side, 7, 4.3],
                [51, -51, 99 + side * 2, 4.7, 3],
                [58, -44, 98 + side * 2, 2.5, 1.8],
                [59, -36, 89 + side * 2, 0, 0],
            ],
            rank="secondary",
            tone=1.135,
            turn=-23,
            detail=2,
        )
        add(
            "Gust",
            [
                [24, -29, 64, 1, 1],
                [39, -50, 80, 1.75, 1.2],
                [50, -50, 90 + side * 3, 1.32, 0.9],
                [56, -44, 103 + side * 3, 1.21, 0.8],
                [53, -36, 115 + side * 2, 0.91, 0.69],
                [48, -29, 119, 0, 0],
            ],
            tone=1.22,
            turn=17,
        )
        add(
            "Flip",
            [
                [38, -28, 81, 3, 2],
                [45, -35, 99, 4.6, 3.7],
                [51, -32, 116, 4.8, 3],
                [53, -28, 127, 3, 2.5],
                [49, -29, 135 + side * 4, 1.3, 1.1],
                [36, -35, 139 + side * 4, 0, 0],
            ],
            zone="temple",
            tone=0.98,
            turn=-45,
            detail=2,
        )
        add(
            "Stray",
            [
                [25, -25, 56, 2, 1],
                [39, -40, 79, 3.8, 2.2],
                [41, -43, 103, 2.6, 1.8],
                [38, -37, 119 + side, 1.8, 1.35],
                [34, -39, 128 + side * 2, 0.87, 0.66],
                [28, -41, 131 + side * 3, 0, 0],
            ],
            zone="temple",
            tone=1.08,
            turn=26,
            detail=1,
        )
        key = tag + "Tendril"
        old = plan["clumps"][key]["path"]
        locks[key] = old[:4] + [
            [42.4 * side, -35, 102, 7.8, 5.3],
            [43 * side, -30, 123, 5.6, 3.6],
            [43.2 * side, -29, 139 + 2 * side, 4.2, 3],
            [39.6 * side, -30, 153 + 4 * side, 2.4, 1.6],
            [28 * side, -32, 159 + 5 * side, 0, 0],
        ]
        # Fan the end below each binding. Keep the first two rows exactly on the tie.
        for j in range(3):
            key = "Weave" + tag + "End" + str(j)
            points = plan["clumps"][key]["path"]
            for i, point in enumerate(points):
                point[0] += side * [0, 0, 2, 5, 11, 8][i]
                point[1] += [0, 0, 1, 2, 2, 0][i]
                point[2] += [0, 0, 2, 5, 11, 14][i]
                point[3] *= [1, 1, 1.15, 1.26, 1.22, 1][i]
                point[4] *= [1, 1, 1.1, 1.22, 1.14, 1][i]
            locks[key] = points
    return recipe


def expression(recipe, fitted):
    # Keep the rounded jaw of the original. Small wedges seen with the head
    # tilted are poor estimates of the full cheek in the straight-on view.
    amounts = {
        "cheeks": 0.22,
        "chin": 0.21,
        "brow_level": 0.86,
        "mouth_width": 1.0,
        "tilt": 0.82,
        "spacing": 0.66,
        "eyes": 0.61,
        "opening": 0.65,
    }
    face = recipe["face"]
    for item, source in face.items():
        face[item] = round(source + amounts.get(item, 0.53) * (fitted["face"][item] - source), 6)
    recipe["palette"].update(
        iris="B95107", iris_light="FFBD27", iris_top="4B2223", sheen="95A0ED", hair="3A3977"
    )
    face.update(
        smile=0.92,
        lash=1.30,
        blush=0.94,
        pupil_size=1.15,
        tilt=0.41,
        cheeks=1.054,
        jaw=1.028,
        eyes=1.015,
        iris=1.075,
        opening=1.022,
        mouth_width=1.046,
        mouth=0.042,
    )
    return recipe
