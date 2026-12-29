# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure a real v0.9 cel file rendered with the same crops as the new rig."""

import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.atelier.measure import guide
from astra_modeler.atelier.sheets import compare
from astra_modeler.observe import dump, fresh
from astra_modeler.spec import read


def main(sheet, marks, output):
    scene = bpy.context.scene
    if not scene.get("astra_stage_v31"):
        raise ValueError("Open a v0.9.0 finished figure")
    objects = [o for o in scene.objects if o.type == "MESH"]
    head = next(o for o in objects if o.name == "Stage.Face.Head")
    crown = max((head.matrix_world @ v.co).z for v in head.data.vertices)
    base = min(
        (o.matrix_world @ v.co).z
        for o in objects
        if o.name.startswith("Stage.Boot.")
        for v in o.data.vertices
    )
    scene.cycles.samples = 8
    with fresh(output) as dest:
        result = compare(scene, sheet, guide(read(marks)), dest, crown - base, center=(0, 0, base))
        dump(dest / "comparison.json", result)
        summary = dict(
            crown=crown,
            base=base,
            pieces=len(objects),
            bones=sum(len(o.data.bones) for o in scene.objects if o.type == "ARMATURE"),
            vertices=sum(len(o.data.vertices) for o in objects),
            triangles=sum(len(o.data.loop_triangles) for o in objects),
        )
        dump(dest / "legacy.json", summary)
        print("Legacy", summary, {view: data["iou"] for view, data in result["views"].items()})


if __name__ == "__main__":
    main(*map(Path, sys.argv[sys.argv.index("--") + 1 :]))
