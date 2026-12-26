# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the file Blender actually opened, including any saved pose controls and materials."""

import bpy
import numpy as np

from ..character.construct import collection_name, read_character
from ..observe import dump, fresh
from ..registration import image_data
from ..scene import local_vertices, topology
from ..spec import digest, fingerprint, integer
from ..surface import expressions, stage
from . import audit, light, optics, session
from .design import SHOTS, elevated
from .records import Study


def locate(context, name, stage_name):
    found = [
        s
        for s in bpy.data.scenes
        if s.get(stage.STAMP) == name and (not stage_name or s.name == stage_name)
    ]
    if len(found) > 1 or stage_name and not found:
        raise ValueError("Choose a unique saved --stage")
    saved = found[0] if found else None
    if saved is None:
        sources = [
            s
            for s in bpy.data.scenes
            if any(c.name == collection_name(name) for c in s.collection.children_recursive)
        ]
        if len(sources) != 1:
            raise ValueError("Missing or ambiguous editable character scene")
        editable = sources[0]
    else:
        editable = bpy.data.scenes.get(saved.get("source_scene", ""))
        if editable is None:
            raise ValueError("Missing editable scene for saved stage")
    context.window.scene = editable
    return saved, editable


def check_meshes(scene, original, info):
    pieces = [o for o in scene.objects if o.type == "MESH" and o.get("astra_piece")]
    meshes = {o["astra_piece"]: o for o in pieces}
    name = info["recipe"]["name"]
    if len(meshes) != len(pieces) or {name + "." + k for k in meshes} != set(info["objects"]):
        raise ValueError("Saved stage has missing or duplicate meshes")
    failures = []
    arms = [o for o in scene.objects if o.type == "ARMATURE"]
    if len(arms) > 1:
        raise ValueError("Expected a single Astra stage rig")
    arm = arms[0] if arms else None
    for key, obj in meshes.items():
        src = original.objects[name + "." + key]
        if (
            obj.hide_render
            or not np.allclose(
                np.asarray(obj.matrix_world), np.asarray(src.matrix_world), rtol=1e-6, atol=1e-6
            )
            or not np.array_equal(local_vertices(obj.data), local_vertices(src.data))
            or any(not np.array_equal(x, y) for x, y in zip(topology(src.data), topology(obj.data)))
        ):
            failures.append(key)
        if arm and not any(
            m.type == "ARMATURE" and m.object == arm and m.show_render for m in obj.modifiers
        ):
            failures.append(key + " rig")
        data = obj.data.shape_keys
        if data and data.animation_data and any(not d.is_valid for d in data.animation_data.drivers):
            failures.append(key + " driver")
    return meshes, arm, failures


def compare_images(one, two):
    a, _ = image_data(one)
    b, _ = image_data(two)
    if a.shape != b.shape:
        raise ValueError("Reference dimensions changed")
    distance = np.abs(a.astype(np.int16) - b)
    fraction = float(np.mean(distance.max(axis=2) > 12))
    mean = float(distance.mean())
    return dict(
        mean_abs_rgb=round(mean, 6),
        fraction_over_12=round(fraction, 6),
        status="pass" if mean <= 1.5 and fraction <= 0.015 else "review",
    )


def run(context, args, out):
    ref = Study(args.study) if args.study else None
    if ref and args.id not in ref.items:
        raise ValueError("Unknown study ID")
    size = ref.size if ref else integer(args.size, 128, 1536, "size")
    samples = integer(ref.meta["samples"] if ref else args.samples, 1, 128, "samples")
    views = args.views or (ref.views if ref else ["front", "left", "right", "full"])
    if (
        len(set(views)) != len(views)
        or not set(views) <= (set(ref.views) if ref else set(SHOTS))
        or not set(views) <= set(SHOTS)
    ):
        raise ValueError("Choose distinct views from the study")
    saved, editable = locate(context, args.name, args.stage)
    row = session.source(context, args.name)
    _, source = read_character(context, args.name)
    if ref and fingerprint(row) != ref.items[args.id]["recipe_id"]:
        raise ValueError("The reopened recipe differs from the chosen study")
    groups = args.audit or []
    extra = (
        [(yaw, pitch) for _, _, bare, yaw, pitch in audit.angles("face", row) if not bare]
        if "face" in groups
        else []
    )
    extra = list(dict.fromkeys([*extra, *elevated(views)]))
    checks = session.inspect(context, row, source["pins"], extra_angles=extra)
    scene = saved or stage.make(context, args.name, samples=samples)[0]
    context.window.scene = scene
    context.view_layer.update()
    meshes, arm, failures = check_meshes(scene, editable, source)
    motion = bool(arm and arm.animation_data and arm.animation_data.action)
    audit.check_groups(groups, arm, motion)
    frames = args.frames or []
    poses = args.expressions or []
    if frames and (not motion or any(not scene.frame_start <= f <= scene.frame_end for f in frames)):
        raise ValueError("Choose frames in the saved animation")
    if poses and (not arm or motion):
        raise ValueError("Use --expressions on a saved static rig")
    if len(frames) > 12 or len(set(frames)) != len(frames) or len(set(poses)) != len(poses):
        raise ValueError("Choose up to twelve distinct frames or unique expressions")
    if motion:
        scene.frame_set(scene.frame_start)
    elif arm:
        expressions.set_values(arm, {})
    context.view_layer.update()
    scene.cycles.samples = samples
    scene.render.use_persistent_data = True
    # A verification camera leaves the framing of the production cameras intact.
    camera = bpy.data.objects.new("Astra • Verify", bpy.data.cameras.new("Astra • Verify"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    scene.camera = camera
    report = dict(
        format="astra-verify-1",
        file=digest(args.blend),
        recipe=fingerprint(row),
        stage="reopened" if saved else "from_reopened_meshes",
        meshes=len(meshes),
        rig=bool(arm),
        motion=motion,
        checks=checks["checks"],
        mismatches=failures,
        views={},
        expressions={},
        frames={},
        reference=ref.id if ref else None,
    )
    bad = bool(failures) or not checks["checks"] or set(checks["checks"].values()) != {"pass"}
    with fresh(out) as folder:
        dump(folder / "inspection.json", checks)

        def render(shot, prefix="", framing=None, hide_hair=False):
            bare = hide_hair or shot.startswith("bare")
            for name, obj in meshes.items():
                if name.startswith("Hair."):
                    obj.hide_render = bare
            light.show_contact(scene, 0 if bare else row.get("art", {}).get("contact", 0))
            if framing is None:
                optics.aim(scene, camera, row, shot, size)
            else:
                optics.place(scene, camera, *framing, size)
            context.view_layer.update()
            file = folder / (prefix + shot + ".png")
            scene.render.filepath = str(file)
            if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                raise RuntimeError("Verification render failed")
            return file

        for shot in views:
            file = render(shot)
            result = dict(image=file.name, sha256=digest(file))
            if ref:
                result["match"] = compare_images(file, ref.folder / args.id / file.name)
                if result["match"]["status"] != "pass":
                    bad = True
            report["views"][shot] = result
        report["audit"], failed = audit.capture(context, groups, row, meshes, arm, render)
        audit.annotate(report["audit"], checks["visibility"])
        bad = bad or failed
        for pose in poses:
            expressions.set_values(arm, {pose: 1.0})
            context.view_layer.update()
            activated, expected = audit.active(meshes, pose, 1.0)
            if not activated or activated != expected:
                bad = True
            file = render("front", pose + "-")
            report["expressions"][pose] = dict(
                active=activated, expected=expected, image=file.name, sha256=digest(file)
            )
        for f in frames:
            scene.frame_set(f)
            file = render("full", f"frame-{f}-")
            report["frames"][str(f)] = dict(
                image=file.name, sha256=digest(file), blink=round(float(arm.get("Blink", 0)), 4)
            )
        report["status"] = "review" if bad else "pass"
        dump(folder / "verification.json", report)
        audit.sheet(folder, report)
    if args.require_pass and bad:
        raise ValueError("Reopened model needs review. See " + str(out / "verification.json"))
    return dict(
        report=str(out / "verification.json"),
        index=str(out / "index.html"),
        audit={k: len(v) for k, v in report["audit"].items()},
        status=report["status"],
        stage=report["stage"],
        meshes=len(meshes),
        views=list(report["views"]),
    )
