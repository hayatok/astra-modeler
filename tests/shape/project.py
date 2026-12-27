# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender only. Make input guides, or observe a selected result from independent cameras."""
# ruff: noqa: E402

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from cases import example, masks, views

from astra_modeler.character.construct import construct
from astra_modeler.fit.capture import bw, select
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.projection import Camera, World
from astra_modeler.studio import session

C = bpy.context


def scene(row, part, locks, index, held):
    data = {}
    with session.temporary(C):
        with Changes(C) as txn:
            construct(C, txn, [row])
            txn.commit()
        world = World(C, paint=False)
        names = [""] + [n.removeprefix(row["name"] + ".") for n in world.scene.names]
        for ref, record in views(part, index, held):
            cam = Camera(**record, distance=world.distance(record["center"]))
            tris, _ = cam.rays(world.scene.tree)
            visible = np.where(tris < 0, 0, world.scene.owners(tris) + 1)
            for name, patterns in masks(part, locks).items():
                data[ref + name] = select(names, patterns)[visible]
    return data


def drawings(root, part, index, split):
    key, row, goal, locks = example(part, index, split)
    case = root / key
    folder = case / "input"
    folder.mkdir(parents=True)
    dump(folder / "recipe.json", dict(character=[row]))
    # No reference 3D assets or hold-out views are supplied in the solver's input.
    raw = scene(goal, part, locks, index, False)
    refs = []
    targets = []
    for ref, record in views(part, index, False):
        file = ref + ".png"
        combined = np.zeros((record["height"], record["width"]), bool)
        for piece, patterns in masks(part, locks).items():
            label = ref + piece
            name = label + ".png"
            roi = [0, 0, record["width"], record["height"]]
            if part == "eyes":
                x = record["width"] // 2
                roi = [0 if piece.endswith("R") else x - 21, 0, x + 21, record["height"]]
            bw(folder / name, raw[label])
            combined |= raw[label]
            targets.append(
                dict(
                    id=label,
                    ref=ref,
                    source=dict(mask=name),
                    match=patterns,
                    roi=roi,
                    goal="center" if piece.startswith("iris") else "contour",
                )
            )
        bw(folder / file, combined)
        refs.append(
            dict(id=ref, image=file, view=record["view"], center=record["center"], scale=record["scale"])
        )
    dump(folder / "project.json", dict(references=refs))
    spec = dict(format="astra-fit-1", part=part, targets=targets)
    if locks:
        spec["locks"] = locks
    dump(folder / "guide.json", spec)
    print("READY", key, flush=True)


def reserved(root, part, index, split, labels):
    key, row, goal, locks = example(part, index, split)
    case = root / key
    cache = {}
    for label in ("goal", "base", *labels):
        selected = {"goal": goal, "base": row}.get(label)
        if selected is None:
            selected = json.loads((case / label / "selection.json").read_text(encoding="utf-8"))["row"]
        record = json.dumps(selected, sort_keys=True)
        if record not in cache:
            cache[record] = scene(selected, part, locks, index, True)
        np.savez_compressed(case / (label + ".npz"), **cache[record])
    print("HELD", key, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("split", choices=("test", "pilot"))
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--reserved", nargs="+")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for index in range(args.start, args.count):
        for part in ("eyes", "hair"):
            if args.reserved:
                reserved(args.root, part, index, args.split, args.reserved)
            else:
                drawings(args.root, part, index, args.split)
