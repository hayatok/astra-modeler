# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the skinned portrait samples to their GLB after clean import."""

import hashlib
import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import roundtrip


def verify(folder):
    scene = folder / "model.blend"
    assert bpy.ops.wm.open_mainfile(filepath=str(scene.resolve()), load_ui=False, use_scripts=False) == {
        "FINISHED"
    }
    ctx = bpy.context
    rig, objects = roundtrip.audit.members(ctx.scene)
    assert rig is not None and objects["Face.Head"].data.has_custom_normals
    data = json.loads((folder / "capture.json").read_text(encoding="utf-8"))
    report = data["game"]
    result = roundtrip.compare(folder, ctx, report)
    return dict(
        name=folder.name,
        blend_sha256=hashlib.sha256(scene.read_bytes()).hexdigest(),
        glb_sha256=hashlib.sha256((folder / "model.glb").read_bytes()).hexdigest(),
        triangles=report["triangles"],
        joints=report["joints"],
        targets=report["targets"],
        max_distance_metres=result,
    )


def main(output, *folders):
    data = dict(
        blender=bpy.app.version_string,
        method="Open the saved native rig. Reimport GLB in an empty scene, check motion and compare every deformed vertex bidirectionally at frames 0, 105, 129 and 246 at 100 fps.",
        subjects=[verify(Path(folder).resolve()) for folder in folders],
    )
    Path(output).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("PORTRAIT EXPORT PASS", len(folders), flush=True)


if __name__ == "__main__":
    main(*sys.argv[sys.argv.index("--") + 1 :])
