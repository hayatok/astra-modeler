# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect the exported animation through the importer, including time between keys."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier import audit, joints
from astra_modeler.scene import array, local_vertices, transform


def link(skin, cloud):
    # One exported point per body vertex suffices for the welded surface.
    # Duplicates at texture seams are checked separately against the same index.
    tree = KDTree(len(cloud))
    for i, point in enumerate(cloud):
        tree.insert(point, i)
    tree.balance()
    pairs = [tree.find(p) for p in skin]
    assert max(pair[2] for pair in pairs) < 0.000015
    ids = np.asarray([pair[1] for pair in pairs])
    assert len(set(ids)) == len(skin)
    copies = [(i, j) for i, p in enumerate(skin) for _, j, _ in tree.find_range(p, 0.000002) if j != ids[i]]
    return ids, np.array(copies, dtype=np.int32).reshape((-1, 2))


def inspect(folder):
    bpy.ops.wm.open_mainfile(
        filepath=str((folder / "model.blend").resolve()), use_scripts=False, load_ui=False
    )
    ctx = bpy.context
    _, parts = audit.members(ctx.scene)
    skin = parts["Body.Skin"]
    surface = skin.data
    rest = transform(local_vertices(surface), skin.matrix_world)
    sections = joints.read(surface)
    assert set(sections) == set(joints.SIZES)
    triangles = array(surface.loop_triangles, "vertices", 3, np.int32).tolist()
    faces = [set(f) for f in triangles]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = ctx.scene
    scene.render.fps = 100
    scene.render.fps_base = 1.0
    path = folder / "model.glb"
    bpy.ops.import_scene.gltf(filepath=str(path.resolve()), merge_vertices=False)
    (obj,) = [o for o in scene.objects if o.type == "MESH" and o.find_armature()]
    assert all(not m.use_deform_preserve_volume for m in obj.modifiers if m.type == "ARMATURE")
    states = {}
    hits = []
    gap = 0.0
    # 100 samples per second, including all fifteen keys and the loop boundary.
    for tick in range(321):
        scene.frame_set(tick)
        obj_eval = obj.evaluated_get(ctx.evaluated_depsgraph_get())
        xyz = transform(local_vertices(obj_eval.data), obj_eval.matrix_world)
        if tick == 0:
            ids, twins = link(rest, xyz)
        points = xyz[ids]
        assert np.isfinite(points).all()
        if len(twins):
            d = points[twins[:, 0]] - xyz[twins[:, 1]]
            gap = max(gap, float(np.max(np.linalg.norm(d, axis=1))))
        states[tick] = joints.measure(rest, points, sections)
        tree = BVHTree.FromPolygons(points.tolist(), triangles, all_triangles=True)
        pairs = [(a, b) for a, b in tree.overlap(tree) if a < b and faces[a].isdisjoint(faces[b])]
        if pairs:
            hits.append((tick, len(pairs), rest[triangles[pairs[0][0]]].mean(0).round(4).tolist()))
        if tick % 80 == 0:
            print(folder.parent.name, tick, len(hits), states[tick], round(gap, 7), flush=True)
    return dict(
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        vertices=len(rest),
        triangles=len(triangles),
        extra_uv_vertices=len(twins),
        largest_seam_gap_m=gap,
        sections=states,
        self_contacts=hits,
    )


def main(target, *args):
    data = dict(blender=bpy.app.version_string, fps=100, characters={})
    with Path(target).open("x", encoding="utf-8") as f:
        for source in map(Path, args):
            record = inspect(source)
            data["characters"][source.parent.name] = record
        json.dump(data, f, allow_nan=False)
        f.write("\n")
    assert args
    for item in data["characters"].values():
        assert not item["self_contacts"], item["self_contacts"][:2]
        assert item["largest_seam_gap_m"] < 0.00001
        assert all(0.8 <= v <= 1.25 for row in item["sections"].values() for v in row.values())
    print("ATELIER CLIP PASS", len(args))


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
