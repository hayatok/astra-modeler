# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic depth recovery benchmark. This developer test is not distributed with the add-on."""

import argparse
import os
import random
import sys
import tempfile
import time
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.character.construct import construct
from astra_modeler.character.templates import recipe
from astra_modeler.fit import session
from astra_modeler.fit.backend import Backend, Native
from astra_modeler.fit.capture import bw, select
from astra_modeler.fit.guide import Guide
from astra_modeler.fit.measure import measure
from astra_modeler.fit.turn import camera_view, local_basis
from astra_modeler.images import png
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.projection import Camera, World
from astra_modeler.spec import Project, fingerprint, read
from astra_modeler.studio.session import temporary

PARTS = ("face", "eyes", "hair")
LOCKS = ("Crest", "Parting", "Wispy", "LeftArc", "RightArc", "Comma")
HELD = ((-71, 7, -2), (68, -11, 0), (32, 18, 4), (-26, -17, 1))
SEEDS = {"pilot": 527443, "test": 981769}
C = bpy.context


def trial(part, number, split):
    rng = random.Random(SEEDS[split] + PARTS.index(part) * 73751 + number * 341)

    def value(a, b):
        return round(rng.uniform(a, b), 6)

    def delta(a, b):
        return rng.choice((-1, 1)) * value(a, b)

    kind = "head" if part == "hair" or number % 3 == 2 else "face"
    source = recipe(
        "Origin",
        kind,
        rng.choice(("dawn", "frost", "courier")),
        "studio" if number % 6 == 4 else "draft",
        [value(-1, 1) for _ in range(3)],
        value(0.8, 1.5),
    )
    source["rotate"] = [value(-12, 12), value(-13, 13), value(-40, 40)]
    source["face"].update(
        eyes=value(0.93, 1.03),
        iris=value(0.91, 1.055),
        jaw=value(0.915, 1.09),
        openness=value(0.85, 1.01),
        smile=value(0.22, 0.92),
        width=value(0.956, 1.047),
        spacing=value(0.94, 1.015),
        eye_height=value(-0.007, 0.007),
    )
    if kind == "head":
        source["hair"].update(
            style=rng.choice(("long", "bob")),
            wave=value(0.65, 1.12),
            bangs=value(0.74, 0.954),
            part=value(-0.02, 0.021),
            sweep=value(-0.01, 0.018),
        )
    truth = deepcopy(source)
    lock = LOCKS[number % len(LOCKS)]
    if part == "face":
        truth["face"].update(
            nose=round(1 + delta(0.19, 0.39), 6),
            lip_depth=delta(0.013, 0.027),
            chin_depth=delta(0.021, 0.047),
        )
    elif part == "eyes":
        truth["face"]["eye_depth"] = delta(0.016, 0.029)
    else:
        truth["hair"]["locks"] = {
            lock: dict(tip=[0, delta(0.024, 0.048), 0], bend=[0, delta(0.012, 0.035), 0])
        }
    return source, truth, lock


def angles(part, n):
    yaw = (90, 80, 87) if part == "face" else (46, 54, 42)
    side = (-1) ** n
    train = [(0, 0, 0), (side * yaw[n % 3], n % 7 - 3, n % 9 - 4)]
    if n % 4 in (0, 3):
        train.append((-side * (65 if part == "face" else 39), 6, 3))
    if n % 6 == 3:
        train.append((side * (73 if part == "face" else 58), -8, 4))
    return train


def masks(part, lock, yaw):
    if part == "eyes":
        return [["Face." + s + ".Eye.Iris"] for s in ("LR" if not yaw else "L" if yaw > 0 else "R")]
    return [["Hair." + lock] if part == "hair" else ["Face.*"]]


@contextmanager
def geometry(row):
    with temporary(C):
        with Changes(C) as txn:
            construct(C, txn, [row])
            txn.commit()
        yield World(C, paint=True)


def capture(world, row, part, lock, angle, pixels, color):
    yaw, pitch, roll = angle
    axes = local_basis(row)
    view = camera_view(yaw, pitch, axes)
    view["roll"] += roll
    center = {"eyes": [0, -0.345, 0.015], "face": [0, -0.25, -0.195], "hair": [0, -0.40, 0.293]}[part]
    center = np.array(row["origin"]) + row["scale"] * (axes @ center)
    w, h = {"face": (316, 264), "eyes": (318, 162), "hair": (344, 326)}[part]
    cam = Camera(view, center, pixels / row["scale"], w, h, world.distance(center))
    geom = world.scene
    if color:
        rgb, owner, _ = geom.render(cam)
    else:
        hit, _ = cam.rays(geom.tree, rect=cam.rect(geom.points))
        owner = np.where(hit >= 0, geom.owners(hit), -1)
        rgb = None
    names = [""] + [name.partition(".")[2] for name in geom.names]
    return cam, rgb, [(match, select(names, match)[owner + 1]) for match in masks(part, lock, yaw)]


def prepare(folder, part, number, goal, lock):
    refs, targets = [], []
    views = angles(part, number)
    with geometry(goal) as world:
        for i, view in enumerate(views):
            k = "cam" + str(i)
            cam, rgb, shapes = capture(
                world, goal, part, lock, view, (290, 330, 315, 350)[number % 4], True
            )
            png(folder / (k + ".png"), rgb)
            refs.append(
                dict(id=k, image=k + ".png", view=cam.view, center=cam.center.tolist(), scale=cam.scale)
            )
            for j, (match, mask) in enumerate(shapes):
                key = k + "m" + str(j)
                # A small common registration error per view on one third of the trials.
                if number % 3 == 1:
                    mask = np.roll(mask, 1 if (number + i) % 2 else -1, axis=1)
                    mask[:, 0 if (number + i) % 2 else -1] = False
                bw(folder / (key + ".png"), mask)
                targets.append(
                    dict(id=key, ref=k, goal="contour", match=match, source={"mask": key + ".png"})
                )
    guide = dict(format="astra-fit-1", part=part, targets=targets)
    if part == "hair":
        guide["locks"] = [lock]
    dump(folder / "guide.json", guide)
    dump(folder / "project.json", dict(references=refs))


def fit(folder, source, mode):
    config = read(folder / "guide.json")
    if mode != "depth" and config["part"] == "face":
        return source, dict(selected=None, stop="no_profile_solver")
    if mode == "shape" and config["part"] == "eyes":
        # A monocular side mask may veto the paired shape solver, but cannot drive it.
        for target in config["targets"]:
            if target["ref"] != "cam0":
                target["role"] = "guard"
    if mode == "front":
        config["targets"] = [t for t in config["targets"] if t["ref"] == "cam0"]
    dump(folder / (mode + ".json"), config)
    guide = Guide(Project(read(folder / "project.json"), root=folder), folder / (mode + ".json"))
    guide.shape = True
    guide.depth = mode == "depth"
    backend = Backend("opencv", os.environ["ASTRA_TEST_CV_PYTHON"], stability=True)
    out = folder / mode
    session.create(C, source, out, guide, backend, suggest=True)
    report = read(out / "fit.json")
    candidates = [c for c in report["candidates"] if c["eligible"]]
    choice = max(candidates, key=lambda c: c["comparisons"][-1]["mean_gain_units"], default=None)
    row = read(out / choice["id"] / "recipe.json")["character"][0] if choice else source
    return row, dict(
        selected=choice["id"] if choice else None,
        stop=report["stop"],
        shifts=choice["stability"]["total"] if choice else None,
        reasons=[c["blocked"] + c["reasons"] for c in report["candidates"]],
        patch=choice["patch"] if choice else None,
        backend=report["backend"],
    )


def score(part, lock, rows):
    """Only run after candidate selection. Native KD-tree distances, no worker or proposal inputs."""
    cache = {}
    observations = {}
    for label, row in rows.items():
        key = fingerprint(row)
        if key not in cache:
            cache[key] = []
            with geometry(row) as world:
                for view in (*HELD, (0, 0, 0)):
                    _, _, shapes = capture(world, row, part, lock, view, 330, False)
                    cache[key].append([m for _, m in shapes])
        observations[label] = cache[key]
    truth = observations.pop("truth")
    spec = dict(roi=[0, 0], goal="contour", min_pixels=1, tolerance=1)
    result = {}
    for label, frames in observations.items():
        scores = []
        for models, targets in zip(frames, truth):
            distances = []
            for actual, desired in zip(models, targets):
                data = measure(desired, actual, np.ones_like(actual), spec, Native)
                d = data["contour_px"]
                if d is None:
                    d = 0.0 if not (desired | actual).any() else 24.0
                distances.append(d)
            scores.append(round(float(np.mean(distances)), 6))
        result[label] = dict(held=scores[:-1], front=scores[-1])
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("part", choices=PARTS)
    p.add_argument("--split", choices=SEEDS, default="test")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=18)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.folder.mkdir(parents=True, exist_ok=True)
    part = args.part
    for n in range(args.start, args.start + args.count):
        path = args.folder / (part + f"{n:02d}.json")
        if path.exists():
            raise ValueError("Choose a fresh trial range")
        start = time.monotonic()
        base, truth, lock = trial(part, n, args.split)
        rows = dict(base=base, truth=truth)
        methods = {}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            prepare(folder, part, n, truth, lock)
            for mode in ("depth", "front"):
                rows[mode], methods[mode] = fit(folder, deepcopy(base), mode)
        scores = score(part, lock, rows)
        dump(
            path,
            dict(
                part=part,
                number=n,
                split=args.split,
                source=fingerprint(base),
                goal=fingerprint(truth),
                training=angles(part, n),
                methods=methods,
                scores=scores,
                blender=bpy.app.version_string,
            ),
        )
        print(
            path.stem,
            round(time.monotonic() - start, 1),
            methods["depth"]["selected"],
            {k: round(float(np.mean(v["held"])), 3) for k, v in scores.items()},
            flush=True,
        )


if __name__ == "__main__":
    main()
