# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent viewing directions for the optional geometry-only hair tool."""

import random
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from study import geometry

from astra_modeler.character.templates import recipe
from astra_modeler.fit import clearance
from astra_modeler.observe import dump
from astra_modeler.spec import fingerprint, read
from astra_modeler.studio import optics, options

LOCKS = ("LeftArc", "RightArc", "R.Lapel", "L.Lapel", "R.Feather", "L.Feather", "R.Wave", "L.Wave")
TEST = [(s * y, p) for s in (-1, 1) for y, p in ((88, -5), (76, 14), (69, -13), (54, 16), (34, -8))]


def make(n):
    rng = random.Random(94761 + 8467 * n)
    row = recipe(
        "Trial",
        part="head",
        style=rng.choice(("frost", "courier", "dawn")),
        quality="studio" if n % 7 == 4 else "draft",
        scale=rng.uniform(0.85, 1.2),
    )
    row["rotate"] = [rng.uniform(-10, 10), rng.uniform(-8, 8), rng.uniform(-30, 30)]
    row["face"].update(
        eyes=rng.uniform(0.92, 1.03),
        spacing=rng.uniform(0.94, 1.04),
        jaw=rng.uniform(0.95, 1.04),
        openness=rng.uniform(0.82, 1.02),
    )
    hair = row["hair"]
    hair.update(
        style=rng.choice(("bob", "long")),
        bangs=rng.uniform(0.68, 1.04),
        wave=rng.uniform(0.6, 1.15),
        sweep=rng.uniform(-0.025, 0.03),
    )
    # Five ordinary hairstyles. Otherwise vary the layering at both temples.
    if n % 4:
        hair["locks"] = {
            name: dict(
                tip=[0, rng.uniform(-0.073, 0.03), rng.uniform(-0.03, 0.017)],
                bend=[0, rng.uniform(-0.037, 0.018), 0],
            )
            for name in LOCKS
        }
    return row


def held(row):
    with geometry(row) as world:
        data = optics.visibility(world, row, size=672, yaws=(), extra=TEST)
    return [
        dict(yaw=v["yaw"], pitch=v["pitch"], ratio=v["ratio"], bare=v["bare"])
        for v in data
        if v["side"] == ("L" if v["yaw"] > 0 else "R")
    ]


def main():
    path, start, stop = sys.argv[sys.argv.index("--") + 1 :]
    root = Path(path).resolve()
    root.mkdir(parents=True, exist_ok=True)
    args = SimpleNamespace(
        stage=None,
        preset="arc",
        size=160,
        yaws=None,
        clearance=list(LOCKS),
        span=None,
        pitch=0,
        region="head",
        samples=1,
        include_collection=None,
    )
    for n in range(int(start), int(stop)):
        now = time.monotonic()
        path = root / f"view{n:02d}.json"
        if path.exists():
            raise ValueError("Use a fresh study range")
        row = make(n)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "result"
            clearance.study(bpy.context, row, args, folder)
            result = read(folder / "clearance.json")
            if result.get("option"):
                choice = options.choices(row, "hair", read(folder / "plan.json"))[1]
                altered = choice["row"]
                assert fingerprint(altered) == read(folder / "option/turnaround.json")["source"]
            else:
                altered = row
        first = held(row)
        last = held(altered) if row != altered else first
        assert len(first) == len(last) == len(TEST)
        assert all(q["bare"] >= 24 and q["ratio"] is not None for q in first + last)
        outcome = dict(
            case=n,
            source=fingerprint(row),
            after=fingerprint(altered),
            result=result["stop"],
            reasons=[z["reasons"] for z in result["attempts"]],
            before=first,
            candidate=last,
            blender=bpy.app.version_string,
        )
        if row != altered:
            test = result["attempts"][-1]
            outcome.update(front_iou=test["front_iou"], front_contour=test["front_contour"])
        dump(path, outcome)

        def mean(m):
            return round(sum(a["ratio"] for a in m) / len(m), 4)

        print(
            path.stem, round(time.monotonic() - now, 1), result["stop"], mean(first), mean(last), flush=True
        )


if __name__ == "__main__":
    main()
