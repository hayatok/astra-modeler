# SPDX-License-Identifier: GPL-3.0-or-later
"""Unmeshed sweep templates. Each control is [x, depth, row, half width, half depth]."""

import numpy as np

from .geometry import bell, ramp

# An editable path consists of (lateral, depth, row, half width, thickness).
# Construction and highlights use the same moving section; no camera deformation.
FRONT = {
    "Sweep": [
        [3, -26, 51, 5, 3],
        [-12, -46, 55, 15, 7],
        [-25, -53, 73, 14, 8],
        [-39, -49, 93, 11, 6],
        [-56, -38, 106, 5, 3.4],
        [-74, -29, 104, 0, 0],
    ],
    "Center": [
        [4, -33, 53, 4, 3],
        [-3, -50, 62, 11, 6],
        [-6, -59, 85, 12, 7],
        [-5, -61, 102, 8, 4.8],
        [-8, -58, 116, 4.3, 2.4],
        [-11, -53, 124, 0, 0],
    ],
    "Arc": [
        [3, -35, 55, 3.2, 1.4],
        [6, -53, 67, 5.5, 2.6],
        [6, -58, 91, 3.6, 2.5],
        [3, -59, 107, 2, 1.3],
        [-5, -53, 120, 0, 0],
    ],
    "Part": [
        [3, -31, 53, 4, 2],
        [14, -43, 55, 13, 7],
        [25, -46, 69, 12.3, 6.4],
        [34, -44, 92, 9, 5],
        [49, -37, 108, 5, 3],
        [61, -24, 110, 0, 0],
    ],
    "Temple": [
        [5, -31, 61, 4, 2],
        [16, -43, 66, 10, 6],
        [24, -46, 76, 6.0, 5.5],
        [31, -45, 93, 3, 2],
        [37, -40, 104, 0, 0],
    ],
    "Quill": [
        [-15, -41, 61, 3, 2],
        [-19, -58, 79, 6.7, 4.5],
        [-25, -59, 96, 5.0, 2.7],
        [-35, -52, 109, 2.6, 1.9],
        [-48, -46, 120, 0, 0],
    ],
    "Swoop": [
        [5, -23, 49, 2, 2],
        [-9, -39, 57, 5.8, 2.6],
        [-26, -50, 78, 7, 5.2],
        [-41, -50, 93, 4.9, 3.6],
        [-61, -41, 98, 2.3, 1.2],
        [-66, -28, 89, 0, 0],
    ],
    "Wisp": [
        [-1, -42, 58, 1.5, 1.4],
        [-10, -61, 79, 3.0, 2.5],
        [-14, -65, 103, 1.8, 1.4],
        [-22, -55, 111, 0, 0],
    ],
}
SIDE = {
    "Corner": [
        [17, -31, 60, 5, 4],
        [33, -34, 78, 13, 6],
        [42, -24, 100, 10, 6.3],
        [37, -31, 122, 4, 2.4],
        [32, -32, 133, 2.8, 2.1],
        [22, -39, 137, 0, 0],
    ],
    "Flick": [[26, -26, 78, 7, 6], [42, -23, 103, 4, 3], [43, -25, 119, 2.5, 2.1], [37, -22, 132, 0, 0]],
    "Tendril": [
        [36, -8, 98, 3, 3],
        [41, -12, 119, 4.1, 3.9],
        [37, -23, 143, 3.0, 2.7],
        [34, -37, 169, 2.4, 2.2],
        [41, -43, 192, 1.91, 1.65],
        [36, -48, 204, 1.45, 1.13],
        [26, -50, 202, 0, 0],
    ],
    "Nape": [[42, 5, 94, 6, 5], [42, 9, 118, 5, 4], [37, 14, 138, 3, 2.1], [38, 11, 150, 0, 0]],
}


def waterfall(p, j, cfg):
    """Shape the generated fan before applying scalp, rhythm and user edits."""
    rate = cfg["waves"]
    # Work in falling length so a tiny fan still passes over the shoulder.
    x, y, t, w, d = p.T
    u = np.clip((t - 87) / (t[-1] - 87), 0, 1)
    layer = (j - 7) / 7
    bias = np.sin(2.62 * j + 0.6)
    spread = layer * (1.15 - 0.15 * layer * layer)
    # Lead a few broad locks and let their neighbours separate at the tip.
    bias2 = np.sin(2.04 * j - 0.65)
    bank = np.sin(1.46 * j + 0.31)
    growth = rate * ramp(u, 0.08, 0.405) * ramp(t, 108, 188)
    # A larger swell at the shoulder and two changes of bend with the ends
    # turning in leaves ribbons of clear space against the overlying curls.
    arc = 11.3 * u + 0.57 * layer + 0.68 * bank - 1.38
    bend = np.sin(arc) * 13.3 + 0.84 * bank * np.cos(7.0 * u) * 6.7
    fall = 94 + 9.8 * bell(u, 0.51, 0.175) - 14 * bell(u, 0.96, 0.21)
    flow = spread * fall + bend + cfg["swing"] * 30 * u * u + 2.9 * bias * np.sin(u * 7.5)
    flow += (30.6 * bias2 - 10.2) * ramp(u, 0.74, 1) ** 1.28
    x += growth * (flow - x) * 0.89
    # Distinct planes over the nape, never a closed shell.
    relief = 81 + 8.1 * np.cos(11.2 * u - 1.38 + 0.23 * layer) + 4.75 * bias + 10.0 * bell(u, 0.36, 0.13)
    relief += 12.5 * ramp(t, 295, 381)
    y += growth * (relief - y) * 0.73
    t += growth * u**2 * (bias2 * 21.6 + 8.2 * bank - 10.2)
    w *= 1 - growth * (0.33 + 0.18 * bias + 0.04 * np.sin(11 * u + j * 2))
    d *= 1 - growth * (0.53 + 0.18 * bias)


class Patterns:
    """The planner implements place(). Pattern selection never constructs geometry."""

    def fringe(self):
        short = self.cfg["style"] == "crop"
        for sign, side in ((1, "L"), (-1, "R")):
            for i, key in enumerate(("Corner", "Flick", "Tendril", "Nape")):
                if short and key == "Tendril":
                    continue
                path = np.array(SIDE[key], float)
                path[:, 0] *= sign
                if sign < 0:
                    path[:, 0] -= np.linspace(0, 5.0, len(path))
                    if key == "Tendril":
                        path[-3:, 0] += [4.0, 7.0, 4.0]
                        path[-1, 2] -= 5
                self.place(
                    side + key, path, (sign * 0.52, -1, 0), detail=int(i != 1), turn=17 * sign, palette=0.9
                )
            if not short:
                self.place(
                    side + "Stray",
                    [
                        [36 * sign, -14, 113, 1.1, 1.1],
                        [42 * sign, -11, 133, 1.28, 1.22],
                        [36 * sign, -21, 157, 0.95, 0.91],
                        [31 * sign, -35, 178, 0.57, 0.5],
                        [33 * sign, -39, 191, 0, 0],
                    ],
                    detail=1,
                    turn=2,
                )
            for j, params in enumerate(
                [
                    [
                        [4, -6, 45, 6, 3],
                        [22, -24, 49, 12, 6],
                        [40, -23, 65, 16, 6],
                        [48, 2, 85, 17, 6],
                        [42, 31, 90, 14, 5],
                        [26, 55, 79, 8, 4],
                        [13, 65, 59, 0, 0],
                    ],
                    [
                        [41, -13, 75, 7, 3],
                        [45, 16, 96, 13, 5],
                        [40, 36, 108, 11, 6],
                        [30, 56, 103, 9, 5],
                        [16, 64, 85, 4, 3],
                        [4, 59, 67, 0, 0],
                    ],
                    [
                        [32, 7, 116, 7, 4],
                        [37, 25, 126, 11, 5],
                        [29, 45, 124, 11, 5],
                        [17, 55, 111, 9, 5],
                        [8, 61, 87, 0, 0],
                    ],
                    [[30, 21, 123, 5, 4], [29, 36, 135, 8, 4], [17, 48, 133, 8, 4], [4, 59, 112, 0, 0]],
                ]
            ):
                p = np.array(params, float)
                p[:, 0] *= sign
                self.place(
                    side + "Comb" + str(j),
                    p,
                    (sign, 0.0, -0.15),
                    detail=1,
                    turn=21 * sign,
                    palette=0.96 - j * 0.088,
                )
        for k, rows in FRONT.items():
            p = np.array(rows, float)
            p[:, 2] += (p[:, 2] - 50) * (self.cfg["bangs"] - 1)
            self.place(
                k, p, detail=3 if k in ("Sweep", "Center", "Part") else 1, turn=19 if k == "Part" else -6
            )
        self.place(
            "Flick",
            [
                [-31, -37, 88, 3, 3],
                [-48, -41, 106, 4, 3.2],
                [-66, -28, 126, 2.6, 2.0],
                [-73, -17, 145, 1.8, 1.5],
                [-67, -13, 153, 1, 1],
                [-62, -15, 150, 0, 0],
            ],
            turn=-21,
        )

    def tail(self):
        sweep = self.cfg["swing"]
        curves = [
            [
                [0, 38, 49, 13, 13],
                [18, 57, 25, 17, 17],
                [42, 76, 30, 23, 21],
                [61, 88, 67, 26, 23],
                [83, 80, 111, 28, 20],
                [79, 71, 149, 20, 19],
                [94, 81, 194, 16, 12],
                [127, 95, 215, 9, 8],
                [129, 112, 237, 4, 4],
                [106, 108, 247, 0, 0],
            ],
            [
                [1, 35, 40, 12, 10],
                [23, 54, 18, 16, 14],
                [50, 72, 47, 20, 19],
                [79, 105, 82, 18, 18],
                [92, 115, 112, 20, 19],
                [76, 104, 140, 20, 15],
                [73, 99, 164, 15, 11],
                [112, 108, 206, 12, 9],
                [139, 122, 202, 6, 4],
                [139, 123, 183, 0, 0],
            ],
            [
                [7, 45, 54, 10, 8],
                [32, 60, 64, 14, 11],
                [59, 69, 98, 16, 13],
                [61, 74, 136, 14, 14],
                [50, 67, 170, 10, 9],
                [67, 72, 202, 0, 0],
            ],
            [
                [-2, 45, 43, 15, 14],
                [23, 65, 48, 19, 18],
                [39, 89, 91, 22, 18],
                [39, 107, 136, 14, 12],
                [46, 106, 178, 11, 8],
                [74, 97, 209, 9, 7],
                [117, 95, 232, 6, 4],
                [112, 102, 264, 3, 3],
                [93, 92, 272, 0, 0],
            ],
            [
                [10, 46, 42, 8, 7],
                [26, 62, 54, 11, 9],
                [41, 74, 78, 15, 12],
                [54, 68, 120, 11, 11],
                [77, 57, 139, 8, 8],
                [100, 64, 132, 6, 5],
                [103, 71, 109, 0, 0],
            ],
            [
                [8, 52, 29, 6, 6],
                [25, 77, 23, 14, 12],
                [55, 87, 39, 13, 11],
                [73, 91, 63, 11, 10],
                [95, 93, 73, 6, 5],
                [109, 91, 60, 0, 0],
            ],
            [
                [17, 52, 23, 5, 6],
                [38, 80, 20, 11, 9],
                [62, 98, 54, 10, 7],
                [94, 118, 81, 6, 5],
                [124, 145, 101, 4, 4],
                [135, 152, 122, 3, 3],
                [120, 141, 134, 0, 0],
            ],
            [
                [36, 68, 47, 9, 7],
                [70, 75, 79, 13, 10],
                [77, 67, 113, 10, 8],
                [61, 64, 144, 7, 6],
                [54, 60, 160, 4, 3.5],
                [62, 57, 171, 0, 0],
            ],
            [
                [41, 68, 36, 9, 6],
                [62, 66, 65, 11, 7],
                [74, 64, 95, 8, 5],
                [69, 70, 124, 4.3, 4],
                [56, 68, 146, 2, 2],
                [68, 72, 160, 0, 0],
            ],
            [
                [82, 73, 138, 8, 6],
                [92, 72, 160, 11, 7],
                [117, 78, 188, 7, 6],
                [133, 94, 187, 5, 4],
                [141, 103, 174, 0, 0],
            ],
            [
                [79, 76, 173, 6, 6],
                [100, 78, 211, 10, 7],
                [135, 110, 224, 9, 6],
                [148, 124, 239, 5, 5],
                [137, 116, 251, 0, 0],
            ],
            [
                [-6, 35, 39, 2, 2],
                [-14, 46, 16, 2.2, 2],
                [1, 64, 10, 2, 1.8],
                [23, 75, 18, 1.7, 1.6],
                [44, 81, 33, 0, 0],
            ],
            [
                [36, 102, 122, 6, 6],
                [57, 96, 154, 12, 8],
                [76, 102, 181, 10, 10],
                [83, 105, 207, 9, 6],
                [93, 107, 240, 4, 4],
                [77, 104, 253, 2, 2],
                [68, 97, 245, 0, 0],
            ],
        ]
        # The back presents a second face of the ponytail. These outer
        # locks loop over the crest of the gathered hair, follow the large
        # masses around the first bend, then release at different lengths.
        curves.extend(
            [
                [
                    [10, 53, 26, 5, 4],
                    [27, 73, 14, 9, 6],
                    [43, 89, 27, 11, 7],
                    [48, 103, 54, 13, 9],
                    [44, 108, 91, 12, 9],
                    [48, 125, 123, 10, 8],
                    [66, 136, 140, 8, 6],
                    [84, 137, 140, 4, 3],
                    [97, 123, 127, 0, 0],
                ],
                [
                    [34, 78, 31, 4, 4],
                    [46, 101, 40, 7, 6],
                    [57, 114, 69, 10, 7],
                    [57, 122, 101, 9, 7],
                    [44, 125, 132, 7, 5],
                    [47, 120, 168, 3, 3],
                    [73, 114, 178, 0, 0],
                ],
                [
                    [55, 90, 47, 6, 5],
                    [67, 108, 61, 9, 6],
                    [91, 130, 84, 9, 6],
                    [97, 135, 110, 11, 7],
                    [88, 131, 136, 10, 6],
                    [86, 130, 158, 8, 6],
                    [96, 134, 179, 5, 3],
                    [111, 142, 184, 2.5, 2.1],
                    [121, 147, 175, 0, 0],
                ],
                [
                    [28, 88, 96, 7, 4],
                    [27, 111, 131, 11, 9],
                    [41, 122, 164, 11, 8],
                    [79, 114, 187, 10, 6],
                    [99, 117, 212, 8, 4],
                    [103, 118, 238, 3, 3],
                    [88, 108, 250, 0, 0],
                ],
            ]
        )
        for i, path in enumerate(curves):
            p = np.array(path, float)
            # Keep root and outer mass while winding the tail to either side.
            x, y, t = p[:, :3].T.copy()
            # Mirror the whole trajectory. Interpolating through a factor
            # of zero would flatten every curl into the sagittal plane.
            sign = -1 if sweep < 0 else 1
            p[:, 0] = sign * (x * abs(sweep) + 0.76 * (1 - abs(sweep)) * (x - 75 * ramp(t, 24, 124)))
            p[:, 1] = y + 18 * (1 - abs(sweep)) * ramp(t, 70, 130)
            p[:, 2] += np.maximum(t - 69, 0) * (self.cfg["length"] - 1)
            self.place(
                "Tail" + str(i),
                p,
                (sign * (0.35 if i % 2 else -0.12), -1.0 if i < 13 else 1.0, -0.23),
                detail=3 if i in (0, 1, 5, 13, 15) else 1,
                turn=sign * (17, -32, 43, 5)[i % 4],
                palette=(1.0, 0.84, 0.94)[i % 3],
            )

    def loose(self):
        style = self.cfg["style"]
        if style == "crop":
            return
        length = (86 if style == "bob" else 251) * self.cfg["length"]
        swing = self.cfg["swing"]
        for j, a in enumerate(np.linspace(-1.90, 1.90, 15)):
            side = np.sin(a)
            back = np.cos(a)
            h = length * (1.0 - 0.095 * side**2 + 0.065 * np.sin(j * 3.7))
            path = []
            for i, (z, r, w) in enumerate(
                [
                    (0, 56, 13),
                    (0.17, 59, 15),
                    (0.39, 63, 15),
                    (0.56, 66, 14),
                    (0.72, 66, 12),
                    (0.87, 61, 8),
                    (0.96, 56, 4.3),
                    (1, 51, 0),
                ]
            ):
                t = 87 + h * z
                x = r * side + z * 8 * np.sin(8 * z + j * 0.8) + swing * 35 * z * z
                y = 10 + back * r + 6 * side * z
                if style == "bob":
                    x = (
                        side * (r + (3 if j % 2 else -2) - 2 * ramp(z, 0.69, 1))
                        + z * 3 * np.sin(j + 8 * z)
                        + swing * 16 * z * z
                    )
                    y -= 11 * z * z
                    y -= back * 3 * ramp(z, 0.65, 1)
                    # A long bob needs a break over the shoulder. The
                    # face-framing pieces turn forwards, the nape flares back.
                    turn = ramp(t, 136, 185) * ramp(self.cfg["length"], 1.03, 1.16)
                    if j in (0, 1, 13, 14):
                        y += (min(-50.0 - 3.0 * np.sin(j), y) - y) * turn
                    else:
                        y += (max(65.0 + 4.0 * np.cos(j), y) - y) * turn
                if style == "flow":
                    # Pull the sides behind the shoulder before falling.
                    # Keep the turn close to the nape even on long designs.
                    y += (40 - 9 * back) * ramp(t, 112, 205)
                    y = max(y, (72 + 4.5 * np.sin(j * 2.76)) * ramp(t, 104, 183))
                    y += 14 * ramp(t, 299, 408)
                    if self.jacket:
                        y += 23.5 * ramp(t, 127, 186) * ramp(t, 318, 235) * ramp(abs(side), 0.35, 0.94)
                    # A shared swell over the shoulder with smaller,
                    # out-of-phase curls as the clumps separate below.
                    waves = self.cfg["waves"]
                    phase = 0.96 * np.sin(j * 2.47) + 0.45 * j
                    arc = z * 13.2 + phase
                    grow = ramp(z, 0.1, 0.38)
                    swell = ramp(z, 0.12, 0.45) * ramp(z, 1.2, 0.74)
                    x += waves * (
                        side * 37 * swell + grow * (16.9 * np.sin(arc) + 5.4 * np.sin(6.11 * z + j))
                    )
                    y += waves * (grow * 9.5 * np.cos(arc) + swell * (4.7 + 2.4 * back))
                    w *= 1 + waves * grow * (0.53 + 0.14 * np.sin(j * 2.9))
                    if waves and i >= 2:
                        # Keep enough control along the S-curve, especially
                        # in the transition from the shoulder to the back.
                        if i > 2:
                            x0, y0, t0, w0, d0 = path[-1]
                            prev = [0.39, 0.56, 0.72, 0.87, 0.96][i - 3]
                            delta = np.sin(0.5 * (z + prev) * 13.2 + phase) * (1 - np.cos(6.6 * (z - prev)))
                            path.append(
                                [
                                    0.5 * (x0 + x) + waves * 15 * delta,
                                    0.5 * (y0 + y),
                                    0.5 * (t0 + t),
                                    0.5 * (w + w0),
                                    0.5 * (w * 0.58 + d0),
                                ]
                            )
                    if i == 2 and t > 195:
                        x0, y0, z0, _, _ = path[-1]
                        path.append(
                            [0.68 * x0 + 0.32 * x, 0.81 * y + 0.19 * y0, max(z0 + 11, 179), 15, 9.48]
                        )
                path.append([x, y, t, w, w * (0.43 if style == "bob" else 0.64)])
            # Start under the parting so the rear silhouette is one envelope.
            path = [
                [4 * side, 6 + 7 * back, 39, 3.4, 2.4],
                [side * 22, 7 + back * 28, 42, 7.6, 4.4],
                [side * 43, 9 + back * 46, 60, 12, 6.4],
            ] + path
            if style == "flow" and self.cfg["waves"]:
                path = np.asarray(path, dtype=float)
                waterfall(path, j, self.cfg)
            self.place(
                "Fan" + str(j),
                path,
                (side, back, 0),
                detail=2 if j % 2 else 1,
                turn=29 * side,
                palette=0.97,
            )

    def parting(self, s, j, k):
        # A pair of sweeping sections rise from a common part, roll over
        # the brow and flick out just above the far end of the eyelash.
        # Outer sections start progressively deeper on the scalp.
        lift = self.cfg["lift"]
        drop = 93 + 8 * k + 40 * (self.cfg["bangs"] - 1)
        lean = 1.68 * s * np.sin(j * 2.34 + 0.57)
        span = j * 1.07
        side = np.tanh(-self.cfg["part"] * 3) * s
        p = np.array(
            [
                [0.15 + j, -26 + j * 6, 53 - 1.16 * j, 3.2, 2.5],
                [1.82 + 2.85 * j, -35 + 4 * j, 44 - 3.2 * lift + lean, 5.8, 4.25],
                [5.32 + j * 5.65, -45 + 4 * j, 39 - 6 * lift + 0.67 * j * j + lean, 8.6, 5.4],
                [8.7 + j * 7.55, -57 + j * 5.1, 50 + 1.35 * j + lean, 9.66, 5.8],
                [12.4 + j * 8.2, -61 + j * 5.37, 66 + lean, 10.74 - j, 6.14],
                [19.8 + j * 7.2, -60 + j * 5.11, 70 + (drop - 70) * 0.52, 8.7, 4.0],
                [34 + j * 4.23, -54 + 4.9 * j, drop, 5.13, 2.54],
                [49 + j * 1.34, -44 + 5.6 * j, drop + 1 + (5 if j % 2 else -3), 0, 0],
            ],
            float,
        )
        # The fuller side crosses a little of the part. Avoid a mirror
        # copy: there is one uninterrupted highlight crossing that arc.
        p[2:6, 0] -= side * (1.62 - 0.33 * span)
        p[2:6, 1] += (-2.55 * side + np.sin(6.1 * k) * 1.18) * (1.0 - 0.195 * span)
        if j == 0:
            p[-2:, 2] += [3.45 + 1.3 * s, 7 + 6.42 * side]
            p[-2:, 1] -= [1.51, 1.80]
        elif j == 1:
            p[-1, 0] += 5.31
            p[-2:, 2] -= [2.3, 6.54]
        elif j == 2:
            p[-1, 0] += 8.26
            p[-2:, 2] -= [4.5, 12.6]
        else:
            p[-2:, 1] += [2.53, 5.82]
        p[:, 0] = s * p[:, 0] + np.linspace(2.7, 1.25, len(p))
        p[:, 1] += 1.36 * np.sin(j * 2.36 - s)
        p[:, 2] += s * np.linspace(0, 2.8, len(p)) * np.cos(j * 2.34)
        return p

    def parted(self):
        straight = self.cfg["fringe"] == "straight"
        short = self.cfg["style"] == "crop"
        for s, label in ((-1, "R"), (1, "L")):
            # Curvature follows the cranial profile. Let the lateral sections
            # fall behind the cheeks, leaving both outer lashes unobstructed.
            for j in range(5):
                k = (j + 0.5) / 5
                u = 1 - k * k
                x = 44 * k
                fall = (58 if straight else 51 + 15 * k) * self.cfg["bangs"] + 45
                move = 0.0 if straight else (11 + 8 * (1 - k)) * u
                locks = [
                    [1 + 5 * k, 3 - 11 * u, 39, 3.5, 2.8],
                    [x * 0.48, -23 - 10 * u, 44 + 3 * k, 7.9, 5.3],
                    [x * 0.81 + move * 0.34, -32 - 20 * u, 56 + 4 * k, 8.35, 6.2],
                    [x + move * 0.53, -35 - 26 * u, 68 + 5 * k, 8.0, 6.5],
                    [x + move * 0.74 - 1.6, -35 - 27 * u, 68 + (fall - 68) * 0.47, 7.0, 4.1],
                    [x + move * 0.82 - 1.24, -36 - 24 * u, fall - 7.3, 6.42, 2.9],
                    [x + move * 0.91 + 1.35, -35 - 23 * u, fall - 2.5, 4.6, 1.94],
                    [
                        x + (7 if j % 2 else 5.1) + move,
                        -34 - 22 * u,
                        fall + (5 if not straight or j == 0 else 1.0),
                        0,
                        0,
                    ],
                ]
                if straight:
                    bias = (5, 2, -1, -3, 3)[j] * s
                    for i in range(2, len(locks)):
                        t = (i - 2) / 5
                        locks[i][0] = x * (0.78 + 0.22 * np.sin(1.72 * t + 0.13)) + bias * t**2
                        locks[i][1] = (
                            (-35.0 - 23.0 * u)
                            - (3.5 * np.sin(3.16 * t + 0.14) - 1.9) * u
                            + np.array([7.0, 2.0, 0.0, 0.0, 0.0, 0.0])[i - 2]
                        )
                    locks[-1][0] += -2.75 if j < 3 else 3.62
                    locks[-1][1] += 2.0
                    locks[-1][2] += [-2, 0, -2, -1.5, 1.5][j]
                    locks[-2][2] = min(locks[-1][2] - 2.9, fall - 3.0)
                    locks[-2][3] = 4.2
                    locks[-2][4] = 1.9
                p = np.array(locks, dtype=float)
                p[:, 0] = s * p[:, 0] + np.array([2.1, 1.65, 1.0, 0.47, 0.73, 0.26, 0.62, 1.7])
                p[:, 1] += s * (j % 2) * 1.03
                p[:, 2] += np.sin(j * 2.28 + s * 0.32) * np.linspace(0, 2.76, len(p))
                if not straight:
                    p = self.parting(s, j, k)
                self.place(
                    "Bang" + label + str(j),
                    p,
                    (s * k * 0.81, -1, 0),
                    detail=3 if j in (1, 3) else 2,
                    turn=s * (k * 36 - 24),
                )
            for i, points in enumerate(
                (
                    [
                        [2, 1, 38, 4, 2],
                        [21, -18, 43, 7, 4],
                        [36, -32, 59, 11, 6],
                        [42, -36, 82, 11, 6],
                        [44, -34, 104, 9, 6],
                        [41, -31, 128, 6, 3],
                        [33, -33, 145, 0, 0],
                    ],
                    [
                        [3, 2, 39, 4, 3],
                        [25, -11, 45, 10, 6],
                        [41, -20, 64, 13, 8],
                        [51, -20, 89, 13, 7],
                        [58, -15, 118, 14, 6],
                        [57, -13, 141, 10, 4.3],
                        [45, -17, 160, 0, 0],
                    ],
                    [
                        [9, 2, 44, 3, 3],
                        [25, -5, 44, 11, 5],
                        [41, 0, 56, 15, 7],
                        [52, 2, 79, 16, 9],
                        [58, 0, 97, 14, 7],
                        [61, -1, 124, 15, 7],
                        [57, -6, 148, 8, 4],
                        [49, -14, 162, 0, 0],
                    ],
                    [
                        [32, -19, 62, 1.2, 0.61],
                        [49, -26, 86, 1.54, 0.84],
                        [63, -28, 118, 1.4, 0.83],
                        [67, -24, 132, 0.9, 0.62],
                        [61, -23, 139, 0, 0],
                    ],
                )
            ):
                p = np.array(points, float)
                p[:, 0] *= s
                if i == 0 and s > 0 and self.cfg["clips"] == "bar":
                    p[2:, 0] += [2, 4, 3, 2, 0.5]
                    p[2:, 1] += [2, 4, 12, 9, 4]
                k = 0.61 if short else self.cfg["length"] if self.cfg["style"] == "bob" else 1.0
                p[:, 2] += np.maximum(0, p[:, 2] - 91) * (k - 1)
                if self.cfg["style"] in ("bob", "flow"):
                    # Keep the cheek accents forward of a moving shoulder.
                    # The deeper fringe curves return to the face on the way down.
                    ground = p[:, 2]
                    hold = ramp(ground, 123, 184)
                    if self.cfg["style"] == "bob":
                        hold *= ramp(self.cfg["length"], 1.03, 1.155)
                    p[:, 1] += (np.minimum(-48.0, p[:, 1]) - p[:, 1]) * hold
                    if i > 0 and self.cfg["style"] == "bob":
                        p[:, 2] -= 0.52 * np.maximum(ground - 153, 0)
                if self.cfg["style"] == "braids" and i == 0:
                    # A slim S-bend follows the cheek and frees the jaw.
                    p[2:, 0] += s * np.array([1.7, 2.85, 0.28, -1.84, 1.35])
                    p[2:, 1] += [-1.0, -1.75, -3, -2, -1.0]
                    p[-2:, 2] += [-2, 1.9]
                    p[-4:, 3] *= [0.91, 0.90, 0.85, 1]
                if self.cfg["style"] == "braids" and i > 0:
                    # Turn the cheek locks back towards the braid roots.
                    h = np.clip((p[:, 2] - 69) / 76, 0, 1)
                    p[:, 1] += h * (25 - i * 3)
                    p[:, 0] -= s * h * (7.2 + i)
                    p[:, 2] -= h * (17 + i)
                    p[:, 3:5] *= 1 - 0.27 * h[:, None]
                if self.cfg["style"] == "flow" and i in (0, 1):
                    p[-2:, 2] += [16, 42]
                    p[-2:, 1] -= [13, 25]
                self.place(
                    label + "Tendril" if i == 0 else "Temple" + label + str(i),
                    p,
                    (s * 0.73, -1.0, -0.2),
                    detail=[2, 3, 2, 0][i],
                    turn=[-15, 31, 22, 13][i] * s,
                )
