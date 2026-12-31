# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline Blender test of the public API and saved extension contract.

By default load examples/v15, build twice and open the exported GLB.
Optional -- folder points at an existing Codex 'atelier --glb' output for cross-checking.
"""

import json
import struct
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from preflight import full

import astra_modeler
from astra_modeler import api
from astra_modeler.atelier import audit, measure, pose, ui
from astra_modeler.atelier.hair import Layout
from astra_modeler.atelier.options import EXPRESSIONS
from astra_modeler.atelier.settings import resolve
from astra_modeler.scene import array, local_vertices, transform
from astra_modeler.spec import InputError, read

SAMPLE = ROOT / "examples/v15"
CTX = bpy.context
VOWELS = {"Vowel." + k for k in "AIUEO"}
TARGETS = set(EXPRESSIONS) | VOWELS


def compare_guards(cfg):
    seed = deepcopy(cfg)
    seed["face"].update(mouth_width=0.84, mouth_level=1.6)
    g = measure.guide(read(SAMPLE / "guide.json"))
    rejected, r = measure.solve(seed, g, apply=True)
    assert rejected == seed and not r["applied"] and not r["body_applied"]
    study = r["portrait"]
    assert study["protection"]["blocked"] and study["protection"]["proposal"]["outside"] == ["outer.R"]
    assert study["proposal"]["rms_px"] < study["before"]["rms_px"]
    accepted, c = measure.solve(seed, measure.face_only(g, ["lips"]), apply=True)
    focus = c["portrait"]
    assert c["applied"] and not focus["protection"]["blocked"]
    delta = {k for k, v in accepted["face"].items() if v != seed["face"][k]}
    assert "mouth_width" in delta and delta <= set(focus["adjusted"])
    assert focus["protection"]["proposal"] == focus["protection"]["before"]
    return dict(
        before_px=study["before"]["rms_px"],
        all_px=study["proposal"]["rms_px"],
        blocked=study["protection"]["proposal"]["outside"],
        lips_px=focus["proposal"]["rms_px"],
        limit_px=1.2,
        right_px=[p["proposal"]["per_mark"]["outer.R"] for p in (study, focus)],
    )


def world(part):
    CTX.view_layer.update()
    ev = part.evaluated_get(CTX.evaluated_depsgraph_get())
    return transform(local_vertices(ev.data), ev.matrix_world)


def follower(arm, parts):
    obj = parts["Hair.Ripple"]
    groups = {g.name for g in obj.vertex_groups}
    assert groups == {"Head", "Lock.Fall7.01", "Lock.Fall7.02", "Lock.Fall7.03"}, groups
    assert not any("Ripple" in b.name for b in arm.data.bones)
    with audit.surfaces_only(CTX, parts), audit.restore_pose(CTX, arm):
        before = {k: world(parts["Hair." + k]) for k in ("Ripple", "Fall7", "Fall2")}
        pose.set_pose(arm, "stand", overrides={"Lock.Fall7.01": (0, 0, 12)})
        mm = {
            k: round(float(np.linalg.norm(world(parts["Hair." + k]) - v, axis=1).max() * 1000), 5)
            for k, v in before.items()
        }
        assert min(mm["Ripple"], mm["Fall7"]) > 1 and mm["Fall2"] < 0.001, mm
    return mm


def moves(arm, parts):
    missing = []
    for key in sorted(VOWELS):
        mix = {key: 0.85, "Blink": 0.45, "Look.L": 0.25}
        api.pose(CTX, mix)
        face = parts["Face.Lip.Smile"].data.shape_keys
        if abs(face.key_blocks[key].value - 0.85) > 0.00001:
            missing.append(key)
        assert all(abs(arm[name] - mix.get(name, 0)) < 1e-5 for name in TARGETS)
    api.pose(CTX, {})
    assert not missing, missing
    bad = dict(parts)
    bad.pop("Costume.Braid.R")
    assert "Costume.Braid.R.missing" in audit.registered_issues(arm, bad, audit.read_stage(CTX.scene))
    keys = parts["Face.Lip.Smile"].data.shape_keys
    drv = next(d for d in keys.animation_data.drivers if "Vowel.A" in d.data_path)
    drv.mute = True
    try:
        assert "Vowel.A.driver" in audit.registered_issues(arm, parts, audit.read_stage(CTX.scene))
    finally:
        drv.mute = False


def pixels(scene, arm, parts):
    obj = parts["Hair.Ripple"]
    center = sum((Vector(p) for p in obj.bound_box), Vector()) / 8
    cam = bpy.data.objects.new("Tracking", bpy.data.cameras.new("Tracking"))
    scene.collection.objects.link(cam)
    cam.data.shift_x = -0.06
    cam.data.shift_y = 0.04
    cam.data.lens = 66
    cam.data.ortho_scale = 0.44
    for frame, x in ((1, 0.1), (9, 0.35)):
        axis = Vector((x, 1, 0.12)).normalized()
        cam.location = center + 0.8 * axis
        cam.rotation_euler = (-axis).to_track_quat("-Z", "Y").to_euler()
        for prop in ("location", "rotation_euler"):
            cam.keyframe_insert(data_path=prop, frame=frame)
    scene.frame_set(1)
    render = scene.render
    initial = (render.resolution_x, render.resolution_y, render.resolution_percentage, scene.camera)
    line = [m for o in parts.values() for m in o.modifiers if m.name == "Atelier • Line"]
    saved = [m.show_viewport for m in line]
    assert any(saved)

    def pick(data, xy):
        return api.pick(CTX, dict(format="astra-pins-2", pins=[dict(capture=data, at=xy)]))["selected"][0]

    kinds = []
    for kind, aspect in [("PERSP", 1.0), ("ORTHO", 1.15)]:
        cam.data.type = kind
        render.pixel_aspect_y = aspect
        shot = api.capture_frame(CTX, camera=cam, frame=1, size=[540, 480])
        # An approved rendered pixel in the narrow copper line. The adjacent
        # ortho pixel at x=316 is a different overlapping strand.
        x, y = 315, 248
        selected = pick(shot, [x, y])
        assert selected["lock"] == "Ripple", (kind, selected["piece"])
        assert selected["camera"] == cam.name
        assert sum(selected["nearby"].values()) == 9 and "Hair.Ripple" in selected["nearby"]
        old_size = render.resolution_x, render.resolution_y
        render.resolution_x, render.resolution_y = 540, 480
        try:
            u, v, _ = world_to_camera_view(scene, cam, Vector(selected["world_point_m"]))
            assert abs(540 * u - (x + 0.5)) < 0.01 and abs(480 * (1 - v) - (y + 0.5)) < 0.01
        finally:
            render.resolution_x, render.resolution_y = old_size
        another = api.capture_frame(CTX, camera=cam.name, frame=9, size=[540, 480])
        assert another["view"] != shot["view"]
        cam.data.shift_y += 0.06
        try:
            pick(another, [x, y])
        except InputError as e:
            assert e.issue["code"] == "stale_frame" and "projection" in e.issue["changed"]
        else:
            raise AssertionError("Accepted a changed camera")
        cam.data.shift_y = 0.04
        kinds.append(kind)
    render.pixel_aspect_y = 1.0
    assert scene.frame_current == 1 and initial == (
        render.resolution_x,
        render.resolution_y,
        render.resolution_percentage,
        scene.camera,
    )
    assert saved == [m.show_viewport for m in line]
    return kinds


def import_glb(path, meta):
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + length])
    extras = doc["meshes"][0]["extras"]
    assert set(extras["targetNames"]) == TARGETS and extras["astraExtensions"] == meta
    assert set(meta["garments"]) <= {s[0] for s in extras["astraRanges"]}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.import_scene.gltf(filepath=str(path), merge_vertices=False) == {"FINISHED"}
    (mesh,) = [o for o in CTX.scene.objects if o.type == "MESH" and o.find_armature()]
    arm = mesh.find_armature()
    keys = mesh.data.shape_keys.key_blocks
    assert {k.name for k in list(keys)[1:]} == TARGETS
    base = array(keys[0].data, "co", 3)
    shifts = []
    for name in sorted(VOWELS):
        offsets = array(keys[name].data, "co", 3) - base
        assert np.max(abs(offsets)) > 0.0001
        assert all(np.max(abs(other - offsets)) > 0.0001 for other in shifts)
        shifts.append(offsets)
    ranges = {k: (start, count) for k, start, count in extras["astraRanges"]}

    def groups(k):
        first, n = ranges[k]
        return {
            mesh.vertex_groups[g.group].name
            for v in mesh.data.vertices[first : first + n]
            for g in v.groups
            if g.weight > 0
        }

    for key, entry in meta["garments"].items():
        assert groups(key) == set(entry["bones"])
    assert "Lock.Fall7.03" in groups("Hair.Ripple")
    return dict(
        joints=len(arm.data.bones),
        vertices=len(mesh.data.vertices),
        triangles=len(mesh.data.polygons),
        targets=sorted(TARGETS),
        distinct_vowels=len(shifts),
    )


def test(folder):
    design = resolve(read(SAMPLE / "singer.json"))
    report = dict(blender=bpy.app.version_string, fit=compare_guards(design))
    b = Layout(resolve(full())).description()["budget"]
    assert b["total_locks"] == 160 and b["total_hair_bones"] == 80 and b["used"]["followers"] == 140
    report["capacity"] = b["used"]
    with tempfile.TemporaryDirectory() as base:
        out = Path(base).resolve()
        existing = folder is not None
        if not existing:
            folder = out
        registry = api.Registry()
        ref = registry.load(SAMPLE / "concert.json")
        assert [ref] == design["extensions"]
        if existing:
            assert read(folder / "recipe.json") == design
            assert read(folder / "audit.json")["status"] == read(folder / "handoff.json")["status"]
            assert read(folder / "extensions/concert.json") == read(SAMPLE / "concert.json")
        else:
            stage, _ = api.build(CTX, design, registry=registry)
            assert bpy.ops.wm.save_as_mainfile(filepath=str(folder / "model.blend"), compress=True) == {
                "FINISHED"
            }
            api.export(stage, folder / "model.glb")
        bpy.ops.wm.open_mainfile(filepath=str(folder / "model.blend"), load_ui=False, use_scripts=False)
        source = CTX.scene
        _, first = audit.members(source)
        astra_modeler.register()
        try:
            draft = source.astra_builder
            draft.file = str(SAMPLE / "singer.json")
            draft.pack_file = str(SAMPLE / "concert.json")
            draft.folder = str(out)
            for task in ("load", "pack_register", "save", "build"):
                assert bpy.ops.astra.atelier(action=task) == {"FINISHED"}
            scene = CTX.scene
            assert scene != source and ui._registry.registered == [ref]
            saved = Path(draft.file)
            assert saved.parent.parent == out and read(saved)["extensions"] == [ref]
            assert read(saved.parent / "extensions/concert.json") == read(SAMPLE / "concert.json")
            arm, parts = audit.members(scene)
            assert set(first) == set(parts)
            assert all(
                np.allclose(local_vertices(first[k].data), local_vertices(o.data), rtol=0, atol=1e-6)
                for k, o in parts.items()
            )
            info = audit.read_stage(scene)
            assert info["extensions"]["requires"] == [ref]
            checks = api.inspect(CTX)
            assert checks["passed"] and not checks["review"], [checks["errors"], checks["review"]]
            assert len(info["extensions"]["garments"]) == 4
            assert all(
                len(p["garment_mounts"]) == 4 and not p["separated"] for p in checks["poses"].values()
            )
            budget = info["hair_budget"]
            assert budget["total_hair_bones"] == info["rig"]["groups"]["Hair"] == 57
            assert budget["used"] == dict(paths=1, extra_bones=0, followers=1)
            report.update(
                meshes=len(parts),
                poses=list(checks["poses"]),
                status=checks["status"],
                mounts=len(info["extensions"]["garments"]),
                hair_bones=budget["total_hair_bones"],
                locks=budget["total_locks"],
                movement_mm=follower(arm, parts),
            )
            moves(arm, parts)
            report["picks"] = pixels(scene, arm, parts)
        finally:
            astra_modeler.unregister()
        report["reimport"] = import_glb(folder / "model.glb", info["extensions"])
        print("EXTENSIONS PASS", json.dumps(report), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    test(Path(args[0]).resolve() if args else None)
