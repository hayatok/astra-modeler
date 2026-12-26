# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the saved .blend in a new process. Check actual weights, geometry, controls and driver playback."""

import os
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.getenv("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.observe import dump, fresh
from astra_modeler.scene import local_vertices, transform
from astra_modeler.surface import expressions, stage


def points(context, obj):
    current = obj.evaluated_get(context.evaluated_depsgraph_get())
    return transform(local_vertices(current.data), current.matrix_world)


def check(context, folder, shots):
    scene = context.scene
    assert scene.get(stage.STAMP)
    source = bpy.data.scenes[scene["source_scene"]]
    name = scene[stage.STAMP]
    meshes = {o["astra_piece"]: o for o in scene.objects if o.type == "MESH" and "astra_piece" in o}
    assert len(meshes) and len(meshes) == len(
        [o for o in source.objects if o.name.startswith(name + ".") and o.type == "MESH"]
    )
    cams = {o["shot"]: o.name for o in scene.objects if o.type == "CAMERA"}
    arm = next(o for o in scene.objects if o.type == "ARMATURE")
    active = scene.frame_current
    animation = arm.animation_data and arm.animation_data.action
    if animation:
        scene.frame_set(1)
    modifiers = []
    used = set()
    maxerr = 0.0
    count = 0
    maxlinks = 0
    for k, o in meshes.items():
        src = source.objects[name + "." + k]
        assert (
            src.data != o.data and not src.modifiers and not src.data.shape_keys and not src.vertex_groups
        )
        assert np.array_equal(local_vertices(src.data), local_vertices(o.data)), k
        assert o.modifiers[0].object == arm and o.modifiers[0].type == "ARMATURE"
        for m in o.modifiers[1:]:
            assert m.type == "SOLIDIFY"
            modifiers.append(m)
            m.show_viewport = False
        weights = np.array([sum(g.weight for g in v.groups) for v in o.data.vertices])
        maxerr = max(maxerr, float(abs(weights - 1).max()))
        maxlinks = max(maxlinks, max(len(v.groups) for v in o.data.vertices))
        count += len(weights)
        used.update(v.name for v in o.vertex_groups)
    assert maxerr < 1e-6
    assert used and used <= set(arm.data.bones.keys())
    context.view_layer.update()
    maxbase = 0.0
    for k, o in meshes.items():
        p = points(context, o)
        source_points = transform(local_vertices(o.data), o.matrix_world)
        maxbase = max(maxbase, float(np.max(np.abs(p - source_points))))
    assert maxbase < 0.0001, maxbase
    report = dict(
        name=name,
        scene=scene.name,
        meshes=len(meshes),
        bones=len(arm.data.bones),
        weighted_bones=len(used),
        vertices=count,
        max_weight_error=maxerr,
        max_links=maxlinks,
        max_rest_error=maxbase,
        strokes=len(modifiers),
    )
    if animation:
        report["action"] = animation.name
        span = scene.frame_end + 1
        sample_keys = [
            "Hand.L.Skin",
            "Hand.L.Nail.Index",
            "Hair.Curl1-01",
            "Skirt.Shell",
            "Face.L.Eye.Upper",
            "Face.Mouth",
            "Boot.L.Upper",
        ]
        sample_keys = [k for k in sample_keys if k in meshes]

        def coords():
            return {k: points(context, meshes[k]) for k in sample_keys}

        start = coords()
        stages = {}
        for number in (15, 32, 43, 58, 79, span):
            scene.frame_set(number)
            now = coords()
            stages[str(number)] = {
                k: float(np.max(np.linalg.norm(start[k] - now[k], axis=1))) for k in sample_keys
            }
        report["movement"] = stages
        assert max(stages[str(span)].values()) < 0.0001
        assert stages["43"]["Hand.L.Skin"] > 1
        scene.frame_set(active)
    else:
        cycles = {}
        for name, params in expressions.EXPRESSIONS.items():
            expressions.set_values(arm, {name: 1.0})
            context.view_layer.update()
            changed = 0
            for k, o in meshes.items():
                keys = o.data.shape_keys
                if not keys or name not in keys.key_blocks:
                    continue
                assert abs(keys.key_blocks[name].value - 1.0) < 1.0e-5, (
                    name,
                    k,
                    keys.key_blocks[name].value,
                )
                if (
                    np.max(abs(points(context, o) - transform(local_vertices(o.data), o.matrix_world)))
                    > 1e-6
                ):
                    changed += 1
            assert changed, (name, "no deformed expression")
            cycles[name] = changed
        report["expression_meshes"] = cycles
        expressions.set_values(arm, {})
    for m in modifiers:
        m.show_viewport = True
    if shots:
        for suffix, exp in (
            ("Blink", {"Blink": 1.0, "Bright": 0.8}),
            ("Look", {"Worried": 0.95, "Look.R": 0.9}),
        ):
            if animation:
                break
            expressions.set_values(arm, exp)
            context.view_layer.update()
            scene.cycles.samples = 12
            stage.render(scene, dict(cameras=cams), ["portrait"], folder, 632)
            (folder / "portrait.png").rename(folder / (suffix + ".png"))
    dump(folder / "checks.json", report)
    print("STAGE PASS", report["vertices"], report["bones"], maxerr, maxbase, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    bpy.ops.wm.open_mainfile(filepath=str(Path(args[0]).resolve()), use_scripts=False, load_ui=False)
    with fresh(Path(args[1])) as folder:
        check(bpy.context, folder, "--shots" in args)
