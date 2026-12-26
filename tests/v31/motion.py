# SPDX-License-Identifier: GPL-3.0-or-later
"""Deformed meshes in Blender, without the decorative ink pass."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.character.drape import SURFACES
from astra_modeler.observe import dump
from astra_modeler.scene import array, local_vertices, transform


def check(scene, objects, t):
    scene.frame_set(t)
    graph = bpy.context.evaluated_depsgraph_get()
    p = {}
    trees = {}
    bounds = {}
    for k, obj in objects.items():
        ev = obj.evaluated_get(graph)
        pts = transform(local_vertices(ev.data), ev.matrix_world)
        if not np.isfinite(pts).all():
            raise ValueError("Nonfinite vertices")
        p[k] = pts
        bounds[k] = (pts.min(0), pts.max(0))

    def test(a, b):
        if np.any(bounds[a][1] < bounds[b][0]) or np.any(bounds[b][1] < bounds[a][0]):
            return 0
        for k in (a, b):
            if k in trees:
                continue
            me = objects[k].evaluated_get(graph).data
            me.calc_loop_triangles()
            f = array(me.loop_triangles, "vertices", 3, np.int32)
            trees[k] = BVHTree.FromPolygons(p[k].tolist(), f.tolist(), all_triangles=True)
        return len(trees[a].overlap(trees[b]))

    pairs = []
    for a in objects:
        if a.startswith("Hair."):
            for b in objects:
                if b.startswith((*SURFACES, "Hand.")) and b != "Shirt.Neck":
                    pairs.append((a, b))
    for a in objects:
        if a.startswith(("Hand.L.Skin", "Hand.R.Skin")):
            for b in objects:
                if b.startswith(("Skirt.", "Jacket.", "Belt.", "Bag.", "Tights.", "Face.Head")):
                    pairs.append((a, b))
    for a, b in [
        ("Skirt.Shell", "Skirt.Lining"),
        ("Skirt.Lining", "Tights.L"),
        ("Skirt.Lining", "Tights.R"),
        ("Skirt.Lining", "Tights.Hip"),
        ("Skirt.Shell", "Tights.L"),
        ("Skirt.Shell", "Tights.R"),
        ("Skirt.Shell", "Tights.Hip"),
    ]:
        pairs.append((a, b))
    hits = {a + " / " + b: v for a, b in pairs if (v := test(a, b))}
    cam = scene.camera
    box = np.vstack(
        [np.min([x[0] for x in bounds.values()], 0), np.max([x[1] for x in bounds.values()], 0)]
    )
    center = np.vstack([p[k].mean(0) for k in ["Hand.L.Nail.Index", "Hand.L.Nail.Middle", "Hand.L.Skin"]])
    mat = np.array(cam.matrix_world.inverted())
    corners = transform(np.vstack(list(p.values())), mat)
    clip = np.maximum(
        abs(corners[:, 0]) / (scene.render.resolution_x / scene.render.resolution_y), abs(corners[:, 1])
    ) / (cam.data.ortho_scale * 0.5)
    return dict(
        t=t,
        hits=hits,
        pairs=len(pairs),
        max_frame=float(clip.max()),
        bounds=box.tolist(),
        finger=center.tolist(),
    )


def main(path, out, step=8):
    bpy.ops.wm.open_mainfile(filepath=str(Path(path).resolve()), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    objects = {o["astra_piece"]: o for o in scene.objects if o.type == "MESH" and "astra_piece" in o}
    assert objects and len(objects) == sum(o.type == "MESH" and "astra_piece" in o for o in scene.objects)
    for obj in objects.values():
        for m in obj.modifiers:
            if m.type == "SOLIDIFY":
                m.show_viewport = False
    frames = {}
    for t in sorted(set(range(1, 98, int(step))) | {12, 26, 32, 38, 43, 45, 52, 60, 73, 82, 97}):
        r = check(scene, objects, t)
        frames[str(t)] = r
        print("POSE", t, len(r["hits"]), round(r["max_frame"], 4), list(r["hits"])[:2], flush=True)
    dump(Path(out), frames)


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
