# SPDX-License-Identifier: GPL-3.0-or-later
"""Open the packaged .blend files alone, with no installed add-on or sibling files.

Run only on trusted, locally built or verified Astra example ZIPs in a
--factory-startup --disable-autoexec Blender. Do not extract arbitrary ZIPs.
"""

import json
import sys
import tempfile
import zipfile
from pathlib import Path

import bpy


def rig(scene, controls):
    avatar = [o for o in scene.objects if o.get("atelier_rig")]
    assert len(avatar) == 1
    arm = avatar[0]
    assert arm.type == "ARMATURE" and len(arm.data.bones) == controls["joints"]
    assert len(bpy.data.shape_keys) > 0
    targets = controls["targets"]
    assert len(targets) == 7
    for i, key in enumerate(targets, 1):
        arm[key] = i / 8
    arm.update_tag()
    bpy.context.view_layer.update()
    driven = set()
    for shape in bpy.data.shape_keys:
        assert shape.animation_data is not None
        for fcurve in shape.animation_data.drivers:
            assert fcurve.driver.type == "AVERAGE"
            assert fcurve.is_valid and len(fcurve.driver.variables) == 1
            assert fcurve.driver.variables[0].targets[0].id == arm
        for block in list(shape.key_blocks)[1:]:
            assert block.name in targets and abs(block.value - arm[block.name]) < 1e-6
            driven.add(block.name)
    assert driven == set(targets)
    brush = bpy.data.images["Astra • Brush"]
    assert brush.packed_file and tuple(brush.size) == (1024, 1024) and brush.has_data


def curves(scene, design):
    paths = {o["astra_path"]: o for o in scene.objects if "astra_path" in o}
    assert paths
    if design is not None:
        assert set(paths) == set(design["clumps"])
    for curve in paths.values():
        assert curve.type == "CURVE" and curve.data.dimensions == "3D"
        assert len(curve.data.splines) == 1
        assert len(curve.data.splines[0].bezier_points) >= 3
    guide = next(iter(paths.values()))
    point = guide.data.splines[0].bezier_points[1]
    before = point.co.copy()
    point.co.x += 0.005
    bpy.context.view_layer.update()
    assert (point.co - before).length > 0.004


def inspect(archive, key):
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / "単独で編集.blend"
        copy.write_bytes(archive.read(key))
        assert bpy.ops.wm.open_mainfile(filepath=str(copy), load_ui=False, use_scripts=False) == {
            "FINISHED"
        }
        assert len(bpy.data.scenes) == 1 and not bpy.data.libraries and not bpy.data.texts
        assert not any(bpy.utils.blend_paths(absolute=False, packed=False))
        scene = bpy.context.scene
        prefix, filename = key.rsplit("/", 1) if "/" in key else ("", key)
        root = prefix + "/" if prefix else ""
        cfg = json.loads(archive.read(root + "recipe.json"))
        field = "astra_atelier" if filename == "model.blend" else "astra_hair_drawing"
        data = json.loads(scene[field])
        assert data["settings"] == cfg
        ref = root + "hair.json"
        hair = json.loads(archive.read(ref)) if ref in archive.namelist() else None
        if hair:
            assert data.get("plan_id", data.get("hair_plan_id")) == hair["plan_id"]
        if field == "astra_atelier":
            rig(scene, json.loads(archive.read(root + "export.json")))
        else:
            curves(scene, hair)
        print("PORTABLE", key, cfg["name"], flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    sources = sys.argv[sys.argv.index("--") + 1 :]
    assert sources
    for name in sources:
        with zipfile.ZipFile(name) as z:
            scenes = [key for key in z.namelist() if key.endswith(".blend")]
            assert len(scenes) >= 2
            for key in scenes:
                inspect(z, key)
            print("STANDALONE BLEND PASS", name, len(scenes), bpy.app.version_string)
