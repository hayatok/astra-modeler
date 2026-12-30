# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast bind-space regression for smiling, looking sideways and blinking together.

Run in Blender. Check both tessellations before rendering the six game rigs.
The full evaluated armature test remains in eyelids.py.
"""

import argparse
import json
import math
import sys
import zipfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]


def run(cfg, quality):
    from astra_modeler.atelier.face import Face
    from astra_modeler.atelier.geometry import Proportions
    from astra_modeler.character.geometry import Frame

    def parts(label):
        frame = Frame(cfg["palette"], quality)
        Face(frame.child("Face"), cfg["face"], label, style=cfg["style"]).draw(
            moving_only=label is not None
        )
        return frame.pieces

    props = Proportions(cfg["body"], cfg["sculpt"], cfg["outfit"]["sleeve"])
    rigs = {k: parts(k) for k in (None, "Joy", "Blink", "Look.L", "Look.R")}
    base = rigs[None]
    cover = [k for k in base if k == "Face.Head" or ".Eye.Lid" in k]
    eye = [k for k in base if ".Eye." in k and (".Light" in k or k.endswith(("Iris", "Sclera")))]
    assert len(cover) == 5 and len(eye) == 12
    pts = {
        (key, state): props.world(p.points, "head").astype("f")
        for state, model in rigs.items()
        for key, p in model.items()
        if key in cover + eye
    }
    triangles = []
    offset = 0
    for key in cover:
        piece = base[key]
        triangles.extend([tuple(offset + i for i in f) for f in piece.faces])
        offset += len(piece.points)
    cases = []
    for gaze in ("Look.L", "Look.R", None):
        for shut in (0.0, 0.5, 0.8, 1.0):

            def pos(key):
                rest = pts[key, None]
                combined = rest.copy()
                for target, amount in (("Joy", 1), ("Blink", shut), (gaze, 1)):
                    if target and (key, target) in pts:
                        combined += (pts[key, target] - rest) * amount
                return combined

            coords = np.concatenate([pos(k) for k in cover])
            skin = BVHTree.FromPolygons(coords.tolist(), triangles)
            errors = []
            for key in eye:
                vertices = pos(key)
                faces = base[key].faces
                shell = BVHTree.FromPolygons(vertices.tolist(), faces)
                if any(i != j and set(faces[i]).isdisjoint(faces[j]) for i, j in shell.overlap(shell)):
                    errors.append([key, "folded"])
                if 0 < shut < 1 and not key.endswith(".Iris"):
                    continue
                for yaw in (-37, 0, 37) if shut == 1 else (0,):
                    angle = math.radians(yaw)
                    direct = Vector((math.sin(angle), -math.cos(angle), 0.0))
                    visible = any(
                        skin.ray_cast(Vector(v) - direct * 1e-5, direct)[0] is None for v in vertices
                    )
                    if visible == (shut == 1):
                        errors.append([key, yaw, "uncovered" if visible else "hidden"])
            cases.append(dict(gaze=gaze or "Center", blink=shut, errors=errors))
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--recipes", type=Path, default=ROOT / "dist/Astra-0.13.1-Recipes.zip")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, str(args.root.resolve()))
    data = {"blender": bpy.app.version_string, "joy": 1.0, "subjects": {}}
    errors = []
    with zipfile.ZipFile(args.recipes) as z:
        for n in ("Wash", "Jewel", "Mio", "Sora", "Ink", "Cel"):
            cfg = json.loads(z.read(n + "/recipe.json"))
            group = data["subjects"][n] = {}
            for q in ("game", "studio"):
                cases = run(cfg, q)
                group[q] = cases
                failures = [r for r in cases if r["errors"]]
                errors.extend(failures)
                print("Face", n, q, len(cases), "cases", len(failures), "failed", failures[:2], flush=True)
        args.out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    assert not errors


if __name__ == "__main__":
    main()
