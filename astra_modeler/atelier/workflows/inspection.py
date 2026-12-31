# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture real, matched before/after evidence. A study never approves or saves the source."""

from contextlib import ExitStack
from pathlib import Path

import numpy as np

from ...observe import dump
from ...spec import digest, fingerprint, integer, read
from .. import audit, fitting, strand
from ..frames import positioned
from ..pose import relax, set_pose
from . import journal
from .plan import EDIT_SECTIONS, FINGER_POSES, HALF_POSES, MODES, settings
from .variants import EXPRESSIONS, projection, variant


def _strand(context, key):
    snap = strand.snapshot(context, [key], posed=True)["locks"][key]
    measures = [{k: round(r[k], 4) for k in ("s", "width_mm", "thickness_mm")} for r in snap["sections"]]
    # A local minimum followed by growth is a place to look. The terminal pole
    # has zero width by design. No global taper target, score or automatic repair.
    valleys = []
    for i, row in enumerate(measures[1:-1], 1):
        width = row["width_mm"]
        if width < measures[i - 1]["width_mm"] and width < measures[i + 1]["width_mm"]:
            valleys.append(row["s"])
    return dict(
        lock=key,
        rank=snap["rank"],
        zone=snap["zone"],
        parent=snap.get("parent"),
        length_mm=round(snap["length_mm"], 3),
        profile=measures,
        width_minima=valleys,
    )


def _pose(context, arm, name):
    if name in HALF_POSES:
        set_pose(arm, *HALF_POSES[name])
    elif name in FINGER_POSES:
        set_pose(arm, "stand")
        if name == "fingers_relaxed":
            relax(arm, 1.0)
    elif name != "current":
        set_pose(arm, name)
    context.view_layer.update()


def _framing(context, arm, parts, poses, baseline):
    """Use one orthographic volume across every pose and keep it for later edits."""
    from mathutils import Vector

    bounds = []
    for pose in poses:
        with audit.restore_pose(context, arm):
            _pose(context, arm, pose)
            graph = context.evaluated_depsgraph_get()
            for obj in parts.values():
                if obj.hide_render:
                    continue
                src = obj.evaluated_get(graph)
                matrix = src.matrix_world
                bounds.extend(tuple(matrix @ Vector(p)) for p in src.bound_box)
    if not bounds:
        raise ValueError("No visible parts to frame")
    lo, hi = np.min(bounds, axis=0), np.max(bounds, axis=0)
    center = (hi + lo) * 0.5
    scale = float(np.max((hi - lo)[[0, 2]]) * 1.10)
    if baseline:
        center = np.asarray(baseline["framing"]["center"])
        scale = baseline["framing"]["scale"]
    if not 0.001 <= scale <= 100 or center.shape != (3,) or not np.isfinite(center).all():
        raise ValueError("Invalid model or camera bounds")
    offset = np.maximum(hi - center, center - lo)
    return dict(center=center.tolist(), scale=scale, fits=bool(np.max(offset[[0, 2]]) <= scale / 2))


def _cameras(context, arm, views, stack, framing):
    result = {}
    for tag in views:
        if tag == "wide":
            from math import pi

            x, y, z = framing["center"]
            cam = stack.enter_context(fitting.arm_camera(context, arm))
            cam.location = (x, y - 25, z)
            cam.rotation_euler = (pi / 2, 0, 0)
            cam.data.ortho_scale = framing["scale"]
            context.view_layer.update()
        elif tag == "leg_side":
            from mathutils import Vector

            cam = stack.enter_context(fitting.arm_camera(context, arm))
            bone = arm.data.bones["Shin.L"]
            basis = arm.matrix_world.to_quaternion()
            pivot = bone.head_local.lerp(bone.tail_local, 0.21)
            direction = basis @ Vector((4, 0, 0))
            cam.location = arm.matrix_world @ pivot + direction
            cam.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
            cam.data.ortho_scale = (
                arm.matrix_world.to_3x3() @ (bone.tail_local - bone.head_local)
            ).length * 1.39
            cam["aspect"] = 0.76
            context.view_layer.update()
        elif tag == "arms" or tag in ("shoulder_R", "shoulder_L"):
            cam = stack.enter_context(fitting.arm_camera(context, arm))
            if tag != "arms":
                # The reference is a rest pivot. Tracking the moving sleeve would
                # hide changes in shoulder height between the two poses.
                bone = arm.data.bones["UpperArm." + tag[-1]]
                origin = arm.matrix_world @ bone.head_local
                length = (arm.matrix_world.to_3x3() @ (bone.tail_local - bone.head_local)).length
                basis = arm.matrix_world.to_quaternion()
                from mathutils import Vector

                cam.location = origin + basis @ Vector((0, -4, -0.13 * length))
                cam.data.ortho_scale = length * 1.65
                context.view_layer.update()
        else:
            options = [o for o in context.scene.objects if o.type == "CAMERA" and o.get("shot") == tag]
            if len(options) != 1:
                raise ValueError("One Atelier camera required for " + tag)
            cam = options[0]
        result[tag] = cam
    return result


def _bones(arm, camera, test):
    if test not in {
        "balance",
        "leg_form",
        "shift",
        "seam",
        "reach",
        "body",
        "palm",
        "shoulder",
        "contact",
        "sleeve",
        "motion",
        "legs",
    }:
        return None
    segments = {}
    for b in arm.pose.bones:
        group = b.name.split(".")[0]
        if group in {"Thumb", "Index", "Middle", "Ring", "Little"}:
            if test != "palm":
                continue
        elif group not in {
            "Hips",
            "Spine",
            "Chest",
            "Neck",
            "Shoulder",
            "UpperArm",
            "Forearm",
            "Hand",
            "Thigh",
            "Shin",
            "Foot",
        }:
            continue
        points = np.asarray([arm.matrix_world @ end for end in (b.head, b.tail)])
        pair = fitting.project(camera, points)
        if pair is not None and not (np.any(pair.max(0) < 0) or np.any(pair.min(0) > camera["size"])):
            segments[b.name] = pair.round(2).tolist()
    return segments or None


def _render(context, dest, entry, arm, parts, info, height, samples, baseline):
    config = entry["study"]
    key = config["lock"]
    seen = {}
    selection = set()
    if entry["step"] == "clothing" or config["test"] == "seam":
        from fnmatch import fnmatchcase

        attached = strand.attachments(info)
        registry = info.get("extensions", {}).get("garments", {})
        pieces = {}
        for name, obj in parts.items():
            if obj.hide_render or name.startswith(
                ("Body.", "Face.", "Hand.", "Hair.", "Emblem.hair.", "Emblem.Hair.")
            ):
                continue
            if name in attached or registry.get(name, {}).get("anchor", "").startswith("Hair."):
                continue
            pieces[name] = len(obj.data.loops) - 2 * len(obj.data.polygons)
        entry["garments"] = dict(base_triangles=pieces)
        if pattern := config.get("piece"):
            selection = {k for k in pieces if fnmatchcase(k, pattern)}
            if not selection:
                raise ValueError(
                    "No visible garment matched " + pattern + ". Try " + ", ".join(sorted(pieces)[:6])
                )
            if baseline and sorted(selection) != baseline["garments"].get("selected"):
                raise ValueError("The selection changed. Inspect the new parts separately.")
            entry["garments"]["selected"] = sorted(selection)
    with ExitStack() as stack:
        stack.enter_context(fitting.setup(context, parts, None, samples))
        if "wide" in config["views"]:
            entry["framing"] = _framing(context, arm, parts, config["poses"], baseline)
        cameras = _cameras(context, arm, config["views"], stack, entry.get("framing"))
        for pose in config["poses"]:
            with audit.restore_pose(context, arm):
                _pose(context, arm, pose)
                head, tracks = fitting.hair_and_face(context, parts, [key] if key else None)
                if key:
                    entry.setdefault("measurements", {})[pose] = _strand(context, key)
                joints = fitting.landmarks(arm)
                for view, cam in cameras.items():
                    size = [round(height * float(cam.get("aspect", 1))), height]
                    for mode in config["modes"]:
                        with ExitStack() as scene:
                            actual = scene.enter_context(projection(context, mode, cam, head))
                            camera = scene.enter_context(positioned(context, actual, None, size))
                            changes = scene.enter_context(
                                variant(context, arm, parts, info, mode, key, selection)
                            )
                            calibration = fitting.calibration(context, camera)
                            projection_id = fingerprint(calibration)
                            token = (view, mode if mode in ("near", "far") else "fixed")
                            if seen.setdefault(token, projection_id) != projection_id:
                                raise ValueError("The camera moved. Select fixed Atelier cameras.")
                            entry.setdefault("cameras", {})[projection_id] = calibration
                            image = dest / f"{pose}-{view}-{mode}.png"
                            fitting.render_image(context.scene, image)
                            if not np.allclose(fitting.landmarks(arm), joints, atol=1e-5, rtol=0) or (
                                fitting.calibration(context, camera) != calibration
                            ):
                                raise ValueError("The pose or camera is animated. Use capture --frames.")
                            if mode in EXPRESSIONS and any(
                                abs(arm[k] - v) > 0.001 for k, v in EXPRESSIONS[mode].items()
                            ):
                                raise ValueError(
                                    "Animation overrides the study expression. Inspect a still scene."
                                )
                            line = fitting.annotations(calibration, head, tracks, joints)["locks"]
                            entry["images"].append(
                                journal.picture(
                                    image,
                                    label=MODES[mode],
                                    view=view,
                                    mode=mode,
                                    pose=pose,
                                    projection=projection_id,
                                    trace=line.get(key),
                                    skeleton=_bones(arm, calibration, config["test"]),
                                    changes=changes,
                                    source=entry["source"].get("sha256"),
                                )
                            )


def inspect(
    context,
    folder,
    *,
    step,
    revision=None,
    source=None,
    height=None,
    samples=None,
    repeat=None,
    edits=None,
    method=None,
    **options,
):
    state = journal.active(folder, step, revision)
    if context.mode != "OBJECT":
        raise ValueError("Use Object Mode")
    baseline = None
    if repeat is not None:
        if method is not None or any(v is not None for v in (height, samples, *options.values())):
            raise ValueError("A repeated study inherits its technique and all shooting conditions")
        baseline = journal.baseline(state, repeat)
        method = baseline.get("method")
        options = {k: baseline["study"][k] for k in ("test", "poses", "views", "lock")}
        options["piece"] = baseline["study"].get("piece")
        height = next(iter(baseline["cameras"].values()))["size"][1]
        samples = baseline["samples"]
    elif method is not None:
        if options.get("test") is not None:
            raise ValueError("A technique includes its study")
        options["test"] = journal.technique(state, method)["study"]
    height = integer(448 if height is None else height, 128, 2048, "height")
    samples = integer(3 if samples is None else samples, 1, 128, "samples")
    config = settings(state["plan"], step, **options)
    info = audit.read_stage(context.scene)
    arm, parts = audit.members(context.scene)
    origin = dict(
        name=info["name"],
        frame=context.scene.frame_current,
        subframe=context.scene.frame_subframe,
        recipe_id=fingerprint(info["settings"]),
    )
    if source:
        origin.update(file=Path(source).name, sha256=digest(source))
    else:
        origin["live_scene"] = True
    with journal.append(
        folder,
        state,
        "inspect",
        study=config,
        source=origin,
        samples=samples,
        baseline=repeat,
        method=method,
    ) as (dest, entry):
        if edits is not None:
            from ...commands import save_as
            from ..adjust import apply

            if not source or not baseline or origin["sha256"] != baseline["source"].get("sha256"):
                raise ValueError("Use the exact saved .blend from the baseline inspection")
            spec = read(edits)
            from ..edits import scoped

            scoped(spec, EDIT_SECTIONS.get(step))
            report = apply(context, spec)
            if not report["parts"]:
                raise ValueError("No vertices or weights changed. Choose a different proposal.")
            info = audit.read_stage(context.scene)
            dump(dest / "edits.json", spec)
            dump(dest / "changes.json", report)
            dump(dest / "recipe.json", info["settings"])
            save_as(dest / "model.blend")
            entry["edit"] = dict(
                id=spec["id"],
                parts=sorted(report["parts"]),
                moved=report["moved_vertices"],
                reweighted=report["reweighted_vertices"],
                original=origin["sha256"],
            )
            origin.update(
                file="model.blend",
                sha256=digest(dest / "model.blend"),
                recipe_id=fingerprint(info["settings"]),
            )
        _render(context, dest, entry, arm, parts, info, height, samples, baseline)
        if baseline and [i["projection"] for i in entry["images"]] != [
            i["projection"] for i in baseline["images"]
        ]:
            raise ValueError(
                "Different cameras. Inspect separately instead of presenting a matched comparison."
            )
    output = journal.status(folder)
    if "garments" in entry:
        output["garments"] = entry["garments"]
    if entry.get("edit"):
        output["candidate"] = dict(**entry["edit"], model=f"{entry['revision']:06d}/model.blend")
    if "measurements" in entry:
        output["measurements"] = entry["measurements"]
    return output


def locate(context, entry, image, points):
    """Use the recorded projection, reproduced pose and visibility, without mutating the journal."""
    from .. import frames, pick

    if context.mode != "OBJECT":
        raise ValueError("Use Object Mode")
    scene = context.scene
    info = audit.read_stage(scene)
    arm, parts = audit.members(scene)
    camera = entry["cameras"][image["projection"]]
    result = []
    with ExitStack() as stack:
        stack.callback(scene.frame_set, scene.frame_current, subframe=scene.frame_subframe)
        scene.frame_set(entry["source"]["frame"], subframe=entry["source"].get("subframe", 0))
        stack.enter_context(audit.restore_pose(context, arm))
        _pose(context, arm, image["pose"])
        selected = entry.get("garments", {}).get("selected", [])
        stack.enter_context(
            variant(context, arm, parts, info, image["mode"], entry["study"]["lock"], selected)
        )
        stack.enter_context(audit.surfaces_only(context, parts))
        mesh = pick.geometry(context, parts)
        for xy in points:
            nearby = frames.neighbourhood(mesh, camera, xy)
            origin, ray, distance = frames.ray(camera, xy)
            if mesh[0].ray_cast(origin, ray, distance)[2] is None:
                hit = dict(piece=None, pin=dict(at=xy))
            else:
                hit = pick.intersection(mesh, {"at": xy}, origin, ray, info, distance)
                if hit.get("lock"):
                    record = strand.lookup(info)[hit["lock"]]
                    hit.update(
                        zone=record["zone"],
                        rank=record["rank"],
                        parent=record.get("follow", record.get("parent")),
                    )
            hit["neighbourhood"] = nearby
            hit["boundary"] = len(nearby) > 1
            result.append(hit)
    return dict(
        revision=entry["revision"],
        image=image["file"],
        view=image["view"],
        mode=image["mode"],
        pose=image["pose"],
        size=camera["size"],
        hits=result,
        note="Evaluated surfaces, excluding outline shells. Inspect adjacent pixels near fine edges.",
    )
