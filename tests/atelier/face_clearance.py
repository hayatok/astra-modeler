# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression for the resting lip pads crossing an interpolating smile.

Use the matched control (same geometry as the shade candidate). Sample
the outer smile grid at twenty Joy levels before the head-space warp.
The separate sections test covers actual rigs with all lip components.
"""

import argparse
import json
import sys
import zipfile
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]


def test(cfg, quality):
    from astra_modeler.atelier.face import Face
    from astra_modeler.character.geometry import Frame

    def state(label):
        f = Frame(cfg["palette"], quality)
        Face(f.child("Face"), cfg["face"], label, style=cfg["style"]).draw(moving_only=label is not None)
        return f.pieces

    bind, target = state(None), state("Joy")
    head = bind["Face.Head"]
    delta = target.get("Face.Head", head).points - head.points
    row = "Face.Lip.Smile"
    count = len(bind[row].points) // 2
    src = bind[row].points[:count]
    dst = target[row].points[:count]
    assert src.shape == dst.shape and count == {"game": 33, "studio": 47}[quality] * 12
    result = []
    for index in range(1, 21):
        amount = index / 20
        tree = BVHTree.FromPolygons((head.points + delta * amount).tolist(), head.faces)
        excess = []
        for x, y, t in src + amount * (dst - src):
            hit = tree.ray_cast((x, -100, t), (0, 1, 0))[0]
            if hit is None:
                raise ValueError("Smile left the projected head")
            excess.append(y - hit[1])
        result.append(
            dict(
                joy=amount, crossings=sum(int(d > 0) for d in excess), nearest=round(float(-max(excess)), 6)
            )
        )
    return {"columns": count // 12, "samples_per_level": count, "levels": result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(args.root.resolve()))
    import astra_modeler

    assert Path(astra_modeler.__file__).resolve().parent == args.root.resolve() / "astra_modeler"
    report = {"blender": bpy.app.version_string, "unit": "head-space design units", "subjects": {}}
    total = 0
    with zipfile.ZipFile(ROOT / "dist/Astra-0.13.1-Recipes.zip") as z:
        for name in ("Mio", "Sora", "Ink", "Cel", "Wash", "Jewel"):
            cfg = json.loads(z.read(name + "/recipe.json"))
            data = {level: test(cfg, level) for level in ("game", "studio")}
            count = sum(s["crossings"] for obj in data.values() for s in obj["levels"])
            print(name, count, flush=True)
            total += count
            report["subjects"][name] = data
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    assert total > 0 if args.baseline else total == 0


if __name__ == "__main__":
    main()
