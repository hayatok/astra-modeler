# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender smoke check. Pass the saved concert .blend after --. Works on a disposable copy."""

import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import astra_modeler as addon  # noqa: E402
from astra_modeler import api  # noqa: E402
from astra_modeler.atelier import audit  # noqa: E402
from astra_modeler.scene import local_vertices  # noqa: E402


def signed(ctx, parts, folder):
    obj = parts["Uniform.Top"]
    obj.shape_key_add(name="Basis")
    key = obj.shape_key_add(name="Cape.Swing")
    key.slider_min = -1
    key.data[0].co.x += 0.003
    glb = folder / "signed.glb"
    data = api.export(ctx.scene, glb, split_morphs=True)
    assert data["signed_morphs"] == {
        "Cape.Swing": {"positive": "Cape.Swing.Pos", "negative": "Cape.Swing.Neg"}
    }
    initial = set(bpy.data.objects)
    assert bpy.ops.import_scene.gltf(filepath=str(glb)) == {"FINISHED"}
    mesh = next(
        o.data
        for o in bpy.data.objects
        if o not in initial
        and o.type == "MESH"
        and o.data.shape_keys
        and "Cape.Swing.Pos" in o.data.shape_keys.key_blocks
    )
    blocks = mesh.shape_keys.key_blocks
    assert "Vowel.A" in blocks and "Cape.Swing" not in blocks
    values = []
    for key in ("Cape.Swing.Pos", "Cape.Swing.Neg"):
        values.append(np.array([v.co[:] for v in blocks[key].data]))
    base = np.array([v.co[:] for v in blocks[0].data])
    assert np.allclose(values[0] + values[1], 2 * base, rtol=0, atol=1.0e-6)
    assert np.isclose(np.linalg.norm(values[0] - base, axis=1).max(), 0.003, atol=1.0e-6)


def run(folder):
    source = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    bpy.ops.wm.open_mainfile(filepath=str(source), use_scripts=False)
    ctx = bpy.context
    arm, parts = audit.members(ctx.scene)
    strand = parts["Hair.RWing"]
    props = ctx.scene.astra_builder
    props.folder = str(folder)
    props.adjust_mode = "locks"
    props.lock_area = "tips"
    props.trim_length = 0.94
    bpy.ops.object.select_all(action="DESELECT")
    ctx.view_layer.objects.active = strand
    strand.select_set(True)
    before = api.hair_sections(ctx, ["RWing"])["locks"]["RWing"]
    origin = local_vertices(strand.data).copy()
    assert bpy.ops.astra.atelier(action="preview_pass") == {"FINISHED"}
    assert np.array_equal(origin, local_vertices(strand.data))
    assert bpy.ops.astra.atelier(action="apply_pass") == {"FINISHED"}
    current = api.hair_sections(ctx, ["RWing"])["locks"]["RWing"]
    assert before["root_m"] == current["root_m"] and before["length_mm"] > current["length_mm"]
    api.capture_poses(ctx, folder / "projections", trace_locks=["RWing"], render=False)
    assert ctx.view_layer.objects.active == strand and len(arm.data.bones) > 0
    signed(ctx, parts, folder)
    print("FINISHING PASS", current["length_mm"])


if __name__ == "__main__":
    addon.register()
    try:
        with tempfile.TemporaryDirectory() as folder:
            run(Path(folder))
    finally:
        addon.unregister()
