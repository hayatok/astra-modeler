# SPDX-License-Identifier: GPL-3.0-or-later
"""Use imperfect camera calibration and the same masks for both methods. Include negative controls."""

import random
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from study import PARTS, angles, fit, prepare, score, trial

from astra_modeler.observe import dump
from astra_modeler.spec import fingerprint, read


def run(root, part, n, negative):
    code = part + ("null" if negative else "alt") + f"{n:02d}"
    result = root / (code + ".json")
    if result.exists():
        raise ValueError("Use a fresh output folder")
    row, goal, lock = trial(part, n + 18, "test")
    if negative:
        goal = deepcopy(row)
    rng = random.Random(271828 + 3457 * n + 13001 * PARTS.index(part))
    poses = angles(part, n + 18)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        prepare(folder, part, n + 18, goal, lock)
        project = read(folder / "project.json")
        errors = []
        # Keep the front locked. Independently perturb yaw, pitch and scale
        # for every oblique. The drawn masks and all held views stay fixed.
        for ref in project["references"][1:]:
            yaw, pitch, scale = [rng.uniform(-v, v) for v in (2, 1.25, 0.01)]
            ref["view"]["yaw"] += yaw
            ref["view"]["pitch"] += pitch
            ref["scale"] *= 1 + scale
            errors.append([yaw, pitch, scale])
        dump(folder / "project.json", project)
        rows = dict(base=row, truth=goal)
        methods = {}
        for mode in ("depth", "shape"):
            rows[mode], methods[mode] = fit(folder, deepcopy(row), mode)
    scores = score(part, lock, rows)
    dump(
        result,
        dict(
            part=part,
            number=n,
            negative=negative,
            source=fingerprint(row),
            goal=fingerprint(goal),
            training=poses,
            errors=errors,
            methods=methods,
            scores=scores,
            blender=bpy.app.version_string,
        ),
    )
    print(
        code,
        methods["depth"]["selected"],
        {k: round(sum(v["held"]) / 4, 4) for k, v in scores.items()},
        flush=True,
    )


if __name__ == "__main__":
    path, kind, start, stop = sys.argv[sys.argv.index("--") + 1 :]
    out = Path(path)
    out.mkdir(exist_ok=True, parents=True)
    for control in (False, True):
        for i in range(int(start), int(stop)):
            run(out, kind, i, control)
