# SPDX-License-Identifier: GPL-3.0-or-later
"""Kohaku, a worked example of designing a hairstyle outside the add-on.

Run with just Python. All sections are head-local x, y (back), row (down),
half width and half thickness. The plane of the section follows the guide.
Pass --stage mass, layer or tips to see the three design decisions in order.
"""

import argparse
import json
from math import cos, pi, sin

locks, styles = {}, {}


def lock(name, zone, path, *, hand=1, rank="primary", tone=1, detail=2, turn=0, face=(0, -1, 0), bones=0):
    assert name not in locks and path[-1][-2:] == [0, 0]
    locks[name] = [[round(v, 4) for v in (x * hand, y, row, w, d)] for x, y, row, w, d in path]
    styles[name] = dict(
        zone=zone,
        rank=rank,
        turn=hand * turn,
        tone=tone,
        detail=detail,
        facing=[hand * face[0], face[1], face[2]],
        segments=bones,
    )


def mass():
    # Twin ties sit behind the temples. Sweep up from the nape, and drop a
    # distinct, slightly asymmetric S curve from each tie behind the shoulder.
    for s, tag in ((1, "L"), (-1, "R")):
        lock(
            "Pull" + tag,
            "back",
            [
                [8, 33, 125, 4, 3],
                [12, 53, 131, 13, 8],
                [20, 62, 114, 20, 9],
                [30, 59, 98, 21, 10],
                [40, 51, 79, 19, 9],
                [48, 40, 63, 11, 6],
                [57, 35, 56, 0, 0],
            ],
            hand=s,
            turn=-18,
            tone=0.93,
            face=(0.32, 1, 0),
        )
        lock(
            "Crown" + tag,
            "crown",
            [
                [2, 9, 47, 5, 3],
                [8, 4, 39, 14, 7],
                [25, 11, 42, 18, 9],
                [41, 20, 53, 18, 8],
                [51, 32, 61, 9, 6],
                [60, 39, 61, 0, 0],
            ],
            hand=s,
            turn=-19,
            face=(0, 0, -1),
        )
        lock(
            "Rake" + tag,
            "temple",
            [
                [22, -25, 106, 5, 3],
                [42, -18, 95, 15, 7],
                [48, -4, 84, 15, 7],
                [52, 13, 74, 14, 6],
                [51, 29, 64, 10, 5],
                [58, 40, 57, 0, 0],
            ],
            hand=s,
            turn=37,
            tone=0.92,
            face=(1, -0.2, 0),
        )
        lock(
            "Fall" + tag,
            "tail",
            [
                [30, 24, 72, 7, 5],
                [47, 34, 62, 12.5, 11],
                [59, 41, 56, 12, 11],
                [76, 58, 51, 17, 17],
                [94, 76, 56, 22, 21],
                [111, 92, 82, 27, 26],
                [119, 100, 121, 29, 27],
                [124, 106, 165, 32, 28],
                [139 - s * 5, 114, 208, 32, 29],
                [149 - s * 5, 123, 248, 31, 26],
                [153 - s * 9, 124, 280, 26, 22],
                [148 - s * 10, 117, 307, 21, 19],
                [131 - s * 6, 100, 331 - s * 6, 12, 12],
                [119, 87, 341 - s * 4, 6, 5],
                [107, 74, 342 - s * 2, 0, 0],
            ],
            hand=s,
            turn=-35,
            tone=0.86,
            detail=3,
            bones=4,
        )
        lock(
            "Spill" + tag,
            "temple",
            [
                [24, -22, 62, 4, 3],
                [37, -32, 75, 11, 6],
                [43, -31, 99, 8, 5.3],
                [39, -32, 125, 5.5, 4],
                [37, -42, 149, 4, 3.2],
                [43, -52, 169, 3.5, 2.7],
                [48, -59, 183 - 2 * s, 2.7, 2.4],
                [42, -62, 199 - 2 * s, 2, 1.6],
                [36, -64, 214 - 4 * s, 1.6, 1],
                [45, -61, 220 - 3 * s, 0, 0],
            ],
            hand=s,
            turn=48,
            tone=1.06,
            face=(0.4, -1, 0),
            bones=2,
        )
    # Break the symmetry with a large wave falling to the viewer's left,
    # and a small, opposing temple curl over the other eyebrow.
    lock(
        "Wave",
        "fringe",
        [
            [12, -11, 44, 5, 3],
            [5, -34, 43, 15, 7],
            [-6, -51, 57, 20, 10],
            [-17, -59, 77, 21, 9],
            [-30, -54, 94, 15, 7],
            [-47, -46, 105, 9, 5],
            [-60, -38, 107, 4, 2.5],
            [-68, -33, 101, 0, 0],
        ],
        turn=-14,
        detail=3,
        tone=1.10,
    )
    lock(
        "Fin",
        "fringe",
        [
            [13, -13, 43, 6, 4],
            [19, -33, 46, 14, 8.3],
            [28, -46, 61, 14, 8],
            [35, -46, 82, 12, 6.4],
            [40, -39, 101, 8.7, 5.5],
            [47, -33, 116, 4, 3],
            [44, -31, 129, 0, 0],
        ],
        turn=32,
        detail=3,
        tone=1.04,
        face=(0.6, -1, 0),
    )
    lock(
        "Hook",
        "fringe",
        [
            [11, -29, 46, 4, 2.1],
            [9, -48, 55, 9, 6],
            [6, -60, 75, 10.5, 6],
            [1, -62, 94, 9, 5],
            [-6, -61, 107, 5.2, 3],
            [-13, -59, 115, 0, 0],
        ],
        turn=-21,
        tone=1.08,
    )


def layer():
    # Split the arcs into the inward curl, the long outer wave and the back
    # drop. They start together but change depth order twice as they turn.
    for s, tag in ((1, "L"), (-1, "R")):

        def relief(name, zone, points, **style):
            lock(name + tag, zone, points, hand=s, rank="secondary", **style)

        # Seams rising from the nape converge behind each ear, not at the top.
        for i in range(3):
            depth = (0, 19, 33)[i]
            relief(
                "Comb" + str(i),
                "back",
                [
                    [1.5, 54 - 0.46 * depth, 66 + 1.8 * depth, 3, 2.2],
                    [6, 59 + 0.62 * depth - 0.016 * depth**2, 64 + 2 * depth, 9, 6.8],
                    [20, 58 + 0.65 * depth - 0.016 * depth**2, 61 + 1.8 * depth, 14, 7.5],
                    [33, 51 + 0.5 * depth - 0.015 * depth**2, 58 + 1.30 * depth, 14.5, 7.7],
                    [45, 41, 58 + depth * 0.56, 12, 6],
                    [56, 36, 57, 0, 0],
                ],
                turn=-34 + 14 * i,
                tone=1.01 - i * 0.07,
                face=(0.41, 1, -0.22),
            )
        relief(
            "Part",
            "crown",
            [
                [3, 5, 49, 4, 3],
                [6, 27, 40, 11, 6],
                [17, 40, 45, 15, 8],
                [34, 42, 51, 15, 6],
                [46, 36, 58, 11, 6],
                [62, 39, 58, 0, 0],
            ],
            face=(0, 0.56, -1),
            turn=-26,
            tone=1.08,
        )
        relief(
            "Lift",
            "crown",
            [
                [9, -19, 49, 6, 3],
                [21, -21, 43, 13, 7],
                [36, -15, 50, 13, 7],
                [46, 0, 58, 14, 7],
                [51, 15, 62, 11, 6],
                [57, 37, 60, 0, 0],
            ],
            face=(0.44, -0.60, -1),
            turn=26,
            tone=1.16,
        )
        relief(
            "Temple",
            "temple",
            [
                [26, -32, 84, 5, 4],
                [44, -27, 79, 12, 6],
                [49, -14, 73, 10, 6],
                [51, 2, 71, 10.6, 6],
                [51, 18, 64, 9, 4],
                [56, 38, 58, 0, 0],
            ],
            face=(1, -0.5, -0.4),
            turn=32,
            tone=1.03,
        )
        # The lightest, front-facing band crosses the dark inner layer.
        relief(
            "Surge",
            "tail",
            [
                [49, 35, 60, 5, 3.7],
                [69, 46, 47, 11, 8],
                [86, 57, 46, 19, 12],
                [102, 69, 66, 22, 14],
                [107, 78, 105, 21, 14],
                [108, 81, 142, 19, 12],
                [118, 85, 173, 19, 13],
                [143 - s * 7, 91, 212, 18, 14],
                [164 - s * 7, 101, 245, 15.5, 12],
                [174 - s * 7, 106, 282, 12, 10],
                [168 - s * 6, 112, 313, 8.5, 7.7],
                [162 - s * 6, 102, 337, 5.7, 6],
                [163 - s * 4, 89, 360 - s * 5, 4, 4.1],
                [170 - s * 3, 85, 376 - s * 6, 2.2, 2],
                [179 - s * 3, 92, 381 - s * 6, 0, 0],
            ],
            turn=32,
            tone=1.22,
            detail=3,
            bones=4,
        )
        relief(
            "Fountain",
            "tail",
            [
                [50, 35, 60, 5, 3.7],
                [66, 45, 46, 11, 8],
                [83, 57, 38, 14, 11.6],
                [103, 72, 45, 18, 14],
                [121, 82, 67, 17, 12],
                [132, 88, 105, 19, 14],
                [139, 93, 141, 18, 13],
                [143, 101, 165, 16, 12],
                [152 - s * 2, 113, 187, 15, 11],
                [165, 136, 215, 10, 9],
                [170, 150, 237, 4.8, 5],
                [162, 158, 263, 0, 0],
            ],
            turn=-30,
            tone=1.12,
            detail=2,
            bones=3,
        )
        relief(
            "Undertow",
            "tail",
            [
                [46, 33, 62, 5, 4],
                [71, 62, 57, 11, 11],
                [83, 81, 71, 12, 10],
                [89, 91, 99, 12, 10],
                [95, 102, 132, 13, 9],
                [99, 111, 171, 15, 11],
                [108 - 3 * s, 116, 204, 17, 13],
                [121 - 3 * s, 111, 236, 13.5, 11],
                [128 - 2 * s, 105, 268, 10, 9],
                [126, 96, 294, 8.6, 7],
                [118, 90, 308 + s * 5, 4.4, 4],
                [100, 82, 317 + s * 5, 0, 0],
            ],
            turn=-56,
            tone=0.76,
            face=(-0.47, -1, 0.22),
            bones=4,
        )
        relief(
            "Rapids",
            "tail",
            [
                [55, 39, 58, 4, 3],
                [74, 70, 46, 13, 10],
                [95, 95, 49, 20, 14],
                [110, 114, 77, 19, 14],
                [115, 124, 128, 17, 11],
                [114, 135, 166, 21, 14.5],
                [119 - s * 4, 134, 196, 18, 13.4],
                [138 - s * 3, 139, 231, 19, 14],
                [153 - s * 6, 145, 263, 20.5, 15],
                [155 - s * 7, 145, 296, 16, 11],
                [146 - s * 7, 133, 329, 13, 10.6],
                [140 - s * 5, 111, 365 - 3 * s, 8.9, 8],
                [146 - s * 5, 100, 388 - 4 * s, 4.3, 4],
                [164 - s * 4, 119, 404 - 5 * s, 0, 0],
            ],
            turn=53,
            tone=1.13,
            face=(0.23, 1, -0.1),
            bones=4,
            detail=3,
        )
        relief(
            "Cascade",
            "tail",
            [
                [63, 44, 58, 4, 3],
                [87, 77, 46, 11, 10],
                [115, 103, 64, 14, 11],
                [128, 120, 85, 13, 10],
                [136, 126, 124, 16, 10],
                [144, 131, 156, 14, 11],
                [159, 135, 191, 12, 9],
                [175 - s * 3, 135, 214, 9, 7.7],
                [188 - s * 3, 130, 240, 5.1, 4],
                [189 - s * 3, 121, 256, 3, 2],
                [179 - s * 3, 114, 272, 0, 0],
            ],
            turn=48,
            tone=0.98,
            face=(0.34, 1, -0.26),
            bones=2,
        )
        # A three-quarter turn around a tilted tie. Leave both ends inside.
        for j in (-1, 0, 1):
            band = []
            for i in range(17):
                angle = (i / 8 - 0.77) * pi
                shift = j * 4.2 + (i / 16 - 0.5) * 1.25
                x = 53 + shift
                r = (15.4 - 0.9 * j + 0.8 * j**2) * (0.54 if i in (0, 16) else 1)
                u, v = r * cos(angle), r * sin(angle)
                band.append(
                    [
                        x + 0.34 * v - 0.50 * u,
                        37 + 0.61 * shift + 0.86 * u + 0.21 * v,
                        59 - 0.45 * shift + 0.91 * v,
                        3 if i < 16 else 0,
                        2.65 if i < 16 else 0,
                    ]
                )
            relief(
                "Bind" + str(j + 1),
                "tail",
                band,
                face=(1, 0.6, -0.46),
                detail=0,
                tone=1.59 if j == 0 else 0.74,
            )
    lock(
        "Petal",
        "fringe",
        [
            [5, -22, 46, 3, 2],
            [-12, -42, 49, 12, 7],
            [-30, -51, 66, 13, 7],
            [-43, -51, 83, 11, 6],
            [-52, -48, 95, 6, 4],
            [-61, -40, 97, 3, 2],
            [-66, -36, 92, 0, 0],
        ],
        rank="secondary",
        tone=1.15,
        turn=30,
    )
    lock(
        "Break",
        "fringe",
        [
            [8, -27, 48, 5, 3],
            [1, -42, 50, 9, 5],
            [-11, -59, 68, 10, 5],
            [-18, -65, 86, 9, 5.5],
            [-32, -63, 100, 7.6, 4.6],
            [-45, -54, 110, 5.2, 3.5],
            [-59, -47, 111, 2.6, 2.1],
            [-68, -40, 105, 0, 0],
        ],
        rank="secondary",
        turn=-30,
        tone=1.16,
    )
    lock(
        "Quill",
        "fringe",
        [
            [9, -33, 45, 3, 2],
            [14, -47, 53, 7, 5],
            [17, -54, 65, 8, 5],
            [22, -56, 79, 6, 3],
            [33, -50, 95, 5, 3],
            [41, -44, 104, 0, 0],
        ],
        rank="secondary",
        turn=31,
        tone=1.14,
    )


def tips():
    for s, tag in ((1, "L"), (-1, "R")):

        def edge(name, zone, points, **style):
            lock(name + tag, zone, points, hand=s, rank="accent", **style)

        # Light follows a few locks from the crown. Vary the parting on each
        # side, preserving space for the crossing fringe and the ear.
        edge(
            "Swirl",
            "crown",
            [
                [8 * s, -32, 53, 4, 3],
                [5 * s, -25, 42, 10, 6],
                [4, -8, 36, 11, 5],
                [12, 8, 33, 9, 5.6],
                [24, 23, 40, 9, 5],
                [39, 39, 51, 8, 4],
                [50, 37, 62, 0, 0],
            ],
            face=(0, -0.6, -1),
            turn=57,
            tone=1.02,
        )
        edge(
            "Nape",
            "back",
            [
                [0.8, 29, 114, 4, 2],
                [3, 44, 137, 9, 5],
                [10, 52, 142, 14, 7],
                [23, 55, 129, 16, 8],
                [34, 55, 110, 14, 7],
                [43, 45, 89, 13, 7],
                [49, 39, 69, 8, 4],
                [54, 34, 58, 0, 0],
            ],
            face=(0.36, 1, 0.25),
            turn=36,
            tone=0.89,
        )
        edge(
            "Ear",
            "temple",
            [
                [31, -2, 118, 3, 2],
                [44, 0, 113, 8, 6],
                [51.5, 4, 106, 10, 6],
                [54, 15, 98, 12, 6],
                [53, 26, 84, 12, 6],
                [50, 32, 69, 7, 4],
                [55, 36, 57, 0, 0],
            ],
            face=(1, -0.3, 0),
            turn=21,
            tone=1.10,
        )
        edge(
            "Sweep",
            "back",
            [
                [21, 14, 115, 6, 4],
                [32, 24, 132, 10, 6],
                [39, 33, 121, 14, 7],
                [47, 35, 110, 14, 8],
                [51, 38, 93, 14, 7],
                [50, 39, 76, 9, 6],
                [53, 36, 59, 0, 0],
            ],
            face=(1, 0.50, 0.46),
            turn=46,
            tone=0.92,
        )
        edge(
            "Seed",
            "back",
            [
                [7, 24, 129, 2, 1.5],
                [12, 41, 147, 6.7, 4.5],
                [22, 41, 140, 9.3, 5.7],
                [34, 39, 128, 11, 6.3],
                [41, 43, 111, 9, 6.4],
                [48, 40, 89, 6.6, 4.3],
                [51, 36, 68, 0, 0],
            ],
            tone=0.99,
            turn=-18,
            face=(0.44, 1, 0.69),
        )
        edge(
            "Wisp",
            "temple",
            [
                [35, 16, 120, 1.7, 1.2],
                [39, 17, 110, 4.4, 3],
                [45, 17, 108, 5.8, 3.2],
                [48, 14, 100, 5.6, 3.0],
                [49, 6, 90, 5.2, 2.8],
                [48, -2, 74, 0, 0],
            ],
            tone=1.06,
            turn=42,
            face=(1, 0, 0),
        )
        edge(
            "Whip",
            "temple",
            [
                [42, -28, 81, 1.3, 1],
                [46, -31, 98, 3.3, 2],
                [51, -34, 110 - 2 * s, 3.0, 2],
                [50, -38, 125 - 2 * s, 2.2, 1.6],
                [44, -43, 135 - 2 * s, 0, 0],
            ],
            turn=-14,
            tone=1.18,
            detail=1,
        )
        edge(
            "Orbit",
            "tail",
            [
                [53, 38, 57, 1, 0.8],
                [66, 46, 39, 2.7, 2.4],
                [81, 60, 23 + 2 * s, 3.1, 2.1],
                [101, 78, 19 + 2 * s, 2.95, 2.0],
                [118, 97, 28, 2, 1.6],
                [131, 115, 47, 1.75, 1.1],
                [135, 120, 71, 1.1, 0.8],
                [129, 115, 93, 0, 0],
            ],
            tone=1.18,
            turn=-34,
            detail=1,
        )
        edge(
            "Halo",
            "tail",
            [
                [72, 59, 50, 1.1, 0.9],
                [96, 68, 45, 4.2, 3.3],
                [124, 89, 56, 5.2, 4],
                [148, 124, 79, 4.5, 3.3],
                [158, 143, 99, 3.2, 2.5],
                [160 - s * 3, 154, 124, 2.3, 1.8],
                [153 - s * 4, 152, 142, 1.3, 1],
                [141, 138, 157 - s * 6, 0, 0],
            ],
            tone=1.0,
            turn=-69,
            detail=1,
            bones=2,
        )
        edge(
            "Veil",
            "tail",
            [
                [94, 72, 72, 3, 2.2],
                [98, 73, 100, 6.8, 6],
                [95, 71, 130, 6, 5],
                [86 - s * 2, 73, 159, 5.3, 4.5],
                [85 - s * 3, 75, 184 - 4 * s, 3.6, 3],
                [95 - s * 2, 80, 203 - 3 * s, 2.9, 2],
                [116, 84, 217 - 2 * s, 0, 0],
            ],
            turn=27,
            tone=0.97,
            detail=2,
            face=(-0.67, -1, 0.2),
            bones=2,
        )
        edge(
            "Flash",
            "tail",
            [
                [77, 57, 44, 1, 0.7],
                [103, 61, 54, 2.7, 1.7],
                [118, 64, 79, 4.6, 2.9],
                [125, 68, 108, 5.5, 3.7],
                [137, 74, 142, 5.6, 3.1],
                [147, 86, 170, 4.6, 3],
                [152, 96, 194, 2.1, 1.6],
                [153, 103, 210, 0, 0],
            ],
            turn=-16,
            tone=1.60,
            detail=2,
            bones=2,
        )
        edge(
            "Wake",
            "tail",
            [
                [124, 86, 176, 3, 1.8],
                [144, 90, 200, 5.1, 4.2],
                [170 - s * 4, 88, 225 - s * 7, 6.7, 4.2],
                [188 - s * 5, 97, 257 - s * 7, 5.3, 4],
                [189 - s * 5, 117, 288 - s * 7, 4.5, 3.3],
                [182 - s * 4, 135, 317 - s * 6, 3.8, 3],
                [174 - s * 4, 131, 337 - s * 4, 2.1, 1.8],
                [161 - s * 4, 120, 346 - s * 4, 0, 0],
            ],
            turn=-42,
            tone=1.19,
            detail=1,
            bones=3,
        )
        edge(
            "Pulse",
            "tail",
            [
                [116, 128, 165, 2, 1.8],
                [119, 152, 192, 5.4, 3.9],
                [124, 154, 223, 5, 3],
                [139, 155, 251, 4, 3],
                [151, 156, 271, 2.1, 1.6],
                [166, 147, 293, 0, 0],
            ],
            face=(-0.44, 1, 0.1),
            tone=1.49,
            turn=22,
            detail=1,
        )
    lock(
        "Arc",
        "fringe",
        [
            [10, -37, 56, 1.1, 0.7],
            [13, -54.5, 64, 3.9, 2.6],
            [11, -64.5, 85, 3.6, 2.1],
            [7, -65, 102.2, 2, 1.5],
            [-2, -60, 118.4, 0, 0],
        ],
        rank="accent",
        turn=-42,
        tone=1.43,
        detail=1,
    )
    lock(
        "Skip",
        "fringe",
        [
            [-24, -60, 79, 1.5, 1],
            [-38, -60, 86, 3.6, 2.6],
            [-51, -55, 91, 4.7, 3.2],
            [-64, -51, 92, 4.1, 2.8],
            [-69, -46, 86, 2.4, 2],
            [-67, -40, 78, 0, 0],
        ],
        rank="accent",
        turn=45,
        tone=1.22,
        detail=1,
    )
    lock(
        "Side",
        "fringe",
        [
            [11, -32, 52, 1.2, 0.8],
            [20, -48, 48, 3.6, 2.5],
            [32, -50, 58, 3.1, 2.1],
            [39, -46, 79, 2.2, 1.5],
            [39, -40, 98, 0, 0],
        ],
        rank="accent",
        tone=1.02,
        detail=1,
    )


def finish(recipe):
    # Larger forearm, a softer leg axis, and a shorter, stiffer pleat.
    # Shape the toe and the two panels separately from the moving skeleton.
    recipe["outfit"].update(length=1.235, flare=1.036, shoes="runner")
    recipe["body"].update(
        arms=1.056,
        grip=0.16,
        knees=1.092,
        thighs=1.125,
        reach=1.085,
        stance=1.151,
        spread=0.988,
        upper_offset=2.58,
    )
    recipe["palette"].update(leather="FFF1CF", gold="FFD182")
    recipe["face"].update(mouth_width=1.24, lash=1.21, tilt=1.33, brow_level=-0.2)
    recipe["hair"].update(tuck="both", shine=1.085)

    def brush(at, delta, radius, scope="body"):
        return dict(at=at, delta=delta, radius=radius, scope=scope, mirror=True)

    recipe["sculpt"] = [
        brush([33, 25, 128], [-3, -4.5, -1], 46, "head"),
        brush([15, 46, 145], [0, -8, -1.5], 47, "head"),
        brush([16, 53, 117], [0, -3, 1], 45, "head"),
        brush([2, -63, 83], [0, -3, 0], 44, "head"),
        brush([21, -50, 483], [0, 2, 1.5], 61),
        brush([7, -91, 507], [0, 11.5, 2.5], 77),
        brush([7, 89, 502], [0, -11.8, 2.5], 73),
        brush([69, -99, 975], [0, 14.8, 0.0], 86),
        brush([68, 21, 914], [0, -5.5, 0], 71),
        brush([47, -11, 652], [2.8, 0, -2.0], 89),
        brush([99, 12, 330], [-3.2, -2.5, 0], 63),
        brush([141, -8, 407], [-2, 0, 0.2], 49),
    ]
    return recipe


def design(stage):
    mass()
    if stage in ("layer", "tips"):
        layer()
    if stage == "tips":
        tips()
    return dict(
        format="astra-atelier-1",
        name="Kohaku",
        quality="game",
        body=dict(
            height=1.72,
            head=0.988,
            shoulders=1.03,
            waist=1.025,
            chest=1.09,
            hips=1.10,
            thighs=1.12,
            definition=0.79,
            legs=1.02,
            arms=1.11,
            grip=0.12,
            stance=1.18,
            spread=1.17,
            bust=0.98,
        ),
        face=dict(
            width=1.032,
            cheeks=1.08,
            jaw=1.019,
            chin=0.4,
            eyes=1.06,
            spacing=1.02,
            opening=0.94,
            eye_level=-1.4,
            iris=1.03,
            lash=1.24,
            lid_curve=1.12,
            pupil_size=1.06,
            tilt=1.28,
            blush=0.9,
            nose=0.96,
            brow=0.47,
            brow_level=-0.4,
            brow_arch=1.24,
            smile=0.98,
            mouth=0.035,
            mouth_level=0.37,
            mouth_width=1.16,
        ),
        hair=dict(
            style="free",
            clips="none",
            ribbon="none",
            part=0.57,
            whorl=0.11,
            rhythm=0.94,
            volume=1.0,
            shine=1.03,
            ombre=0.26,
        ),
        outfit=dict(
            style="pleated",
            sash="none",
            neck="plain",
            trim="minimal",
            shoes="heel",
            sleeve="bare",
            boot=0.82,
            folds=16,
            length=1.49,
            flare=1.02,
            wrinkles=1.05,
        ),
        palette=dict(
            hair="C85036",
            shadow="6E2024",
            sheen="FFA64C",
            brow="713532",
            skin="FFD1AF",
            rose="FF837A",
            iris="148992",
            iris_light="97F5DE",
            iris_top="12384C",
            jacket="145361",
            shirt="FFF1DE",
            ribbon="183E4D",
            skirt="294653",
            gold="F9C469",
            boot="246068",
            leather="FBE8CA",
            sole="292A39",
            lining="141E33",
            dark="142335",
            gem="21B3B1",
            enamel="FFC857",
            tights="102037",
        ),
        locks=locks,
        lock_style=styles,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("mass", "layer", "tips"), default="tips")
    print(json.dumps(design(parser.parse_args().stage), indent=2))
