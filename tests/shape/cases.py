# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired synthetic tasks. The CLI runner only receives the inputs directory of each case."""

import random
from copy import deepcopy

SEEDS = {"pilot": 32059, "test": 807631}
LOCKS = ("Crest", "Wispy", "Parting", "LeftArc", "RightArc", "Comma")
HOLDOUT = ((-31, 7, 2), (34, -9, -5), (-12, 26, 6))


def masks(part, locks):
    if part == "hair":
        return {key: ["Hair." + key] for key in locks}
    result = {}
    for side in "RL":
        root = "Face." + side + ".Eye."
        result["iris" + side] = [root + "Iris"]
        result["open" + side] = [root + name for name in ("Iris", "Sclera", "Light*")]
    return result


def views(part, i, held):
    settings = HOLDOUT if held else [(0, 0, 0)]
    if not held and i % 2:
        settings = [*settings, (17 if i % 4 == 1 else -21, 3, -7)]
    for j, (yaw, pitch, roll) in enumerate(settings):
        scale = 400 if held else (330, 405, 375, 300)[i % 4]
        face = part == "eyes"
        yield (
            ("reserved" if held else "ref") + str(j),
            dict(
                view=dict(yaw=yaw, pitch=pitch, roll=roll),
                center=[0, -0.39, 0.02] if face else [0, -0.43, 0.32],
                width=424,
                height=216 if face else 396,
                scale=scale,
            ),
        )


def example(part, index, split):
    """Vary direction, magnitude, baseline proportions, occluders and training resolution."""
    assert part in {"eyes", "hair"} and 0 <= index < 24
    r = random.Random(SEEDS[split] + index * 151 + (0 if part == "eyes" else 70001))

    def rand(a, b):
        return round(r.uniform(a, b), 6)

    def step(a, b):
        return r.choice((-1, 1)) * rand(a, b)

    key = part + f"{index + 1:02d}"
    row = dict(
        name="Shape",
        part="head",
        style=r.choice(("dawn", "frost", "courier")),
        quality="studio" if index % 6 == 4 else "draft",
        rotate=[rand(-3, 3), rand(-4, 4), rand(-4, 4)],
        face=dict(
            eyes=rand(0.92, 1.025),
            iris=rand(0.923, 1.025),
            openness=rand(0.85, 1.01),
            lash=rand(0.80, 1.15),
            spacing=rand(0.945, 1.015),
            tilt=rand(-0.002, 0.017),
            eye_height=rand(-0.007, 0.007),
            gaze=[rand(-0.15, 0.15), rand(-0.15, 0.15)],
            jaw=rand(0.92, 1.1),
            width=rand(0.96, 1.04),
            smile=rand(0.22, 0.89),
        ),
        hair=dict(
            style=r.choice(("long", "bob")),
            part=rand(-0.029, 0.029),
            sweep=rand(-0.017, 0.03),
            bangs=rand(0.73, 0.9) if part == "eyes" else rand(0.72, 0.975),
            stars=bool(index % 2),
            wave=rand(0.6, 1.18),
            tuft=bool(index % 3),
        ),
    )
    goal = deepcopy(row)
    locks = []
    if part == "eyes":
        f = goal["face"]
        if index % 4 != 1:
            f["spacing"] += step(0.016, 0.039)
            f["eye_height"] += step(0.005, 0.014)
        if index % 4 != 0:
            f["openness"] = min(1.17, f["openness"] + step(0.135, 0.238))
            f["iris"] = max(0.79, min(1.14, f["iris"] + step(0.083, 0.156)))
            f["tilt"] += step(0.007, 0.017)
            f["eyes"] = max(0.81, min(1.12, f["eyes"] + step(0.049, 0.108)))
        for k, v in f.items():
            if isinstance(v, float):
                f[k] = round(v, 6)
    else:
        lock = LOCKS[index % 6]
        locks.append(lock)
        if (index // 3) % 2:
            locks.append(LOCKS[(index + 4) % 6])
        goal["hair"]["locks"] = {}
        for key2 in locks:
            e = {}
            if index % 4 != 1:
                e["tip"] = [step(0.02, 0.05), 0, step(0.012, 0.043)]
            if index % 4:
                e["width"] = round(1 + step(0.142, 0.245), 6)
                e["bend"] = [step(0.017, 0.032), 0, 0]
            goal["hair"]["locks"][key2] = e
    return key, row, goal, locks
