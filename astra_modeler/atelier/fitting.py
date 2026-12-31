# SPDX-License-Identifier: GPL-3.0-or-later
"""Stable pose boards for the same saved character. Rendering, overlays and approval stay separate."""

import json
from contextlib import contextmanager
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

from ..observe import dump, fresh
from ..scene import local_vertices, transform
from ..spec import fingerprint, number, read, vector
from . import audit, strand
from .dressing import matches
from .edits import ARM_POSES, POSES
from .frames import positioned
from .options import SHOTS
from .pose import set_pose


@contextmanager
def arm_camera(context, arm, previous=None):
    scene = context.scene
    bones = arm.data.bones
    root = bones["Chest"].tail_local.copy()
    span = 0
    for suffix in (".L", ".R"):
        span = max(
            span,
            sum(
                bones[k + suffix].length
                for k in ("Shoulder", "UpperArm", "Forearm", "Hand", "Middle.01", "Middle.02", "Middle.03")
            ),
        )
    span *= 1.114
    data = bpy.data.cameras.new("Atelier • Fitting")
    camera = bpy.data.objects.new(data.name, data)
    try:
        scene.collection.objects.link(camera)
        root.z = bones["UpperArm.R"].head_local.z + 0.055 * span
        center = arm.matrix_world @ root
        distance = arm.matrix_world.to_quaternion() @ Vector((0, -4, 0))
        camera.location = center + distance
        camera.rotation_euler = (-distance).to_track_quat("-Z", "Y").to_euler()
        data.type = "ORTHO"
        data.ortho_scale = span * 2 * max(arm.matrix_world.to_scale())
        if previous is not None:
            # Keep the original framing even after a change in reach or shoulder height.
            # Use only the native camera transform. Recheck all projection matrices.
            if not isinstance(previous, dict):
                raise ValueError("Choose an unmodified arm pose board")
            camera.location = vector(previous.get("location"))
            camera.rotation_euler = vector(previous.get("rotation"))
            data.ortho_scale = number(previous.get("scale"), 0.001, 100)
        data.clip_start = 0.005
        data.clip_end = 50
        camera["aspect"] = 1.0
        context.view_layer.update()
        yield camera
    finally:
        bpy.data.objects.remove(camera, do_unlink=True)
        if not data.users:
            bpy.data.cameras.remove(data)


@contextmanager
def setup(context, parts, only, samples):
    scene = context.scene
    render = scene.render
    values = [
        (render, "filepath"),
        (render, "use_file_extension"),
        (render, "use_sequencer"),
        (render, "use_compositing"),
        (render.image_settings, "file_format"),
        (scene.cycles, "samples"),
    ]
    if hasattr(render, "use_motion_blur"):
        values.append((render, "use_motion_blur"))
    old = [(owner, key, getattr(owner, key)) for owner, key in values]
    hidden = []
    try:
        if only:
            for pattern in only:
                if not any(matches(k, [pattern]) and not obj.hide_render for k, obj in parts.items()):
                    raise ValueError("No visible parts match " + pattern)
            for k, obj in parts.items():
                if not obj.hide_render and not matches(k, only):
                    hidden.append(obj)
                    obj.hide_render = True
        render.use_compositing = False
        render.use_sequencer = False
        render.use_file_extension = True
        render.image_settings.file_format = "PNG"
        scene.cycles.samples = samples
        if hasattr(render, "use_motion_blur"):
            render.use_motion_blur = False
        yield
    finally:
        for obj in hidden:
            obj.hide_render = False
        for owner, key, value in old:
            setattr(owner, key, value)
        context.view_layer.update()


def calibration(ctx, cam):
    render = ctx.scene.render
    deps = ctx.evaluated_depsgraph_get()
    camera = cam.evaluated_get(deps)
    if camera.data.type not in ("PERSP", "ORTHO"):
        raise ValueError("Use a perspective or orthographic camera")
    width, height = render.resolution_x, render.resolution_y
    sx, sy = render.pixel_aspect_x, render.pixel_aspect_y
    projection = camera.calc_matrix_camera(deps, x=width, y=height, scale_x=sx, scale_y=sy)
    view = camera.matrix_world.normalized().inverted()
    return dict(
        size=[width, height],
        kind=camera.data.type,
        pixel_aspect=[sx, sy],
        view=np.asarray(view).round(7).tolist(),
        projection=np.asarray(projection).round(7).tolist(),
    )


def project(cam, points):
    matrix = np.asarray(cam["projection"]) @ np.asarray(cam["view"])
    clip = points @ matrix[:, :3].T + matrix[:, 3]
    if np.any(clip[:, 3] <= 1.0e-7):
        return None
    ndc = clip[:, :2] / clip[:, 3, None]
    return (ndc * [0.5, -0.5] + 0.5) * cam["size"]


def hair_and_face(context, parts, trace_locks):
    tracks = strand.snapshot(context, trace_locks, posed=True, centers_only=True) if trace_locks else {}
    head = parts["Face.Head"]
    with audit.surfaces_only(context, {"head": head}):
        src = head.evaluated_get(context.evaluated_depsgraph_get())
        xyz = transform(local_vertices(src.data), src.matrix_world)
    return xyz, tracks


def landmarks(arm):
    return np.asarray(
        [
            arm.matrix_world @ arm.pose.bones[name + side].tail
            for side in (".R", ".L")
            for name in ("Shoulder", "UpperArm", "Forearm", "Middle.03")
        ]
    )


def annotations(cam, head, tracks, arms):
    pts = project(cam, head)
    box = None
    if pts is not None:
        lo = np.maximum(0, pts.min(0))
        hi = np.minimum(cam["size"], pts.max(0))
        if min(hi - lo) > 4:
            box = np.concatenate((lo, hi)).round(2).tolist()
    lines = {}
    for name, line in tracks.items():
        p = project(cam, line)
        if p is not None:
            lines[name] = p.round(2).tolist()
    joints = project(cam, arms)
    return dict(face=box, locks=lines, arms=None if joints is None else joints.round(2).tolist())


def pose_health(arm, parts):
    """Unexpected arm influences are hints only. A weighted ornament can be intentional."""
    rows = []
    for name, obj in parts.items():
        if not name.startswith(("Hair.", "Face.", "Shorts.Belt", "Uniform.Top", "Skirt.")):
            continue
        group = {
            g.index: g.name
            for g in obj.vertex_groups
            if g.name.startswith(("UpperArm.", "Forearm.", "Hand.", "ElbowArc.", "ShoulderArc."))
            and g.name in arm.data.bones
        }
        if not group:
            continue
        coords = strand.checked_design(obj) if name == "Uniform.Top" else None
        suspect = set()
        maximum = 0.0
        vertices = []
        for v in obj.data.vertices:
            if coords is not None and abs(coords[v.index, 0]) > 26 and coords[v.index, 2] < 289:
                continue
            active = [g for g in v.groups if g.group in group and g.weight > 0.001]
            if active:
                suspect.update(group[g.group] for g in active)
                vertices.append(v.index)
                maximum = max(maximum, max(g.weight for g in active))
        if vertices:
            rows.append(
                dict(
                    piece=name,
                    bones=sorted(suspect),
                    vertices=len(vertices),
                    examples=vertices[:8],
                    max_weight=round(float(maximum), 5),
                )
            )
    return rows


def plate_size(context, cam, size, is_shot):
    if size:
        return size
    if not is_shot:
        return None
    aspect = float(cam.get("aspect", 1))
    return [int(round(900 * aspect)), 900]


def render_image(scene, path):
    scene.render.filepath = str(path)
    result = bpy.ops.render.render(write_still=True, scene=scene.name)
    if "FINISHED" not in result or not path.is_file():
        raise RuntimeError("Could not render " + path.name)


def compare(folder, items, against, other):
    """Pair only matching views. Do not follow file names from an external handoff."""
    if not against:
        return
    refs = {(row["pose"], row["view"]): row for row in other["items"]}
    for row in items:
        key = row["pose"], row["view"]
        prev = refs.get(key)
        if prev is None or prev.get("camera") != row["camera"] or not prev.get("image"):
            raise ValueError(
                "Pose board needs matching poses, projection, dimensions and renders: " + str(key)
            )
        path = against / row["image"]
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 100 * 1024**2:
            raise ValueError("Choose a local reference render: " + path.name)
        data = path.read_bytes()
        if (
            not data.startswith(b"\x89PNG\r\n\x1a\n")
            or [int.from_bytes(data[i : i + 4], "big") for i in (16, 20)] != row["camera"]["size"]
        ):
            raise ValueError("Reference PNG size mismatch")
        row["before"] = "before-" + path.name
        row["previous"] = {k: prev.get(k) for k in ("locks", "face", "arms")}
        (folder / row["before"]).write_bytes(data)


def capture(
    context,
    output,
    *,
    poses=ARM_POSES,
    views=None,
    camera=None,
    size=None,
    trace_locks=None,
    only=None,
    samples=4,
    render=True,
    against=None,
):
    from contextlib import ExitStack

    from ..spec import integer
    from .edits import lock, names, part

    integer(samples, 1, 256, "samples")
    poses = list(poses)
    if (
        context.mode != "OBJECT"
        or not poses
        or len(set(poses)) != len(poses)
        or set(poses) - set((*POSES, "current"))
    ):
        raise ValueError("Use Object Mode and distinct Atelier poses")
    if camera and views:
        raise ValueError("Choose shot IDs or one custom camera")
    if against and not render:
        raise ValueError("Use render=True for comparison")
    if only:
        names(list(only), "pieces", lambda k: part(k, pattern=True))
    if trace_locks:
        names(list(trace_locks), "locks", lock)
        if len(trace_locks) > 12:
            raise ValueError("Use up to twelve lock IDs")
    scene = context.scene
    info = audit.read_stage(scene)
    arm, parts = audit.members(scene)
    if views and (len(set(views)) != len(views) or set(views) - set((*SHOTS, "arms"))):
        raise ValueError("Use distinct Atelier shot IDs")
    views = list(views or (["custom"] if camera else ["arms"]))
    if len(views) * len(poses) > 120:
        raise ValueError("Choose up to 120 photographs")
    records = []
    book = dict(
        format="astra-fitting-1",
        name=info["name"],
        frame=scene.frame_current,
        recipe_id=fingerprint(info["settings"]),
        items=records,
        poses=poses,
        views=views,
        only=only or [],
        trace_locks=trace_locks or [],
        review=dict(arm_influences=pose_health(arm, parts)),
        visual="pending",
        audit="not_run",
    )
    if against:
        against = Path(against)
        other = read(against / "fitting.json")
        if (
            not isinstance(other, dict)
            or other.get("format") != "astra-fitting-1"
            or not isinstance(other.get("items"), list)
        ):
            raise ValueError("Choose a saved fitting board")
        book["previous_only"] = other.get("only", [])
        book["previous_recipe_id"] = other.get("recipe_id")
    else:
        other = {}
    output = Path(output)
    with fresh(output) as folder, ExitStack() as stack:
        cameras = {}
        for tag in views:
            if tag == "arms":
                cam = stack.enter_context(arm_camera(context, arm, other.get("arm_camera")))
                cameras[tag] = cam
                book["arm_camera"] = dict(
                    location=list(cam.location),
                    rotation=list(cam.rotation_euler),
                    scale=cam.data.ortho_scale,
                )
            elif tag == "custom":
                cameras[tag] = camera
            else:
                matches = [o for o in scene.objects if o.type == "CAMERA" and o.get("shot") == tag]
                if len(matches) != 1:
                    raise ValueError("One camera required for " + tag)
                cameras[tag] = matches[0]
        stack.enter_context(setup(context, parts, only, samples))
        calibrations = {}
        for pose in poses:
            with audit.restore_pose(context, arm):
                if pose != "current":
                    set_pose(arm, pose)
                    context.view_layer.update()
                head, tracks = hair_and_face(context, parts, trace_locks)
                arms = landmarks(arm)
                for tag, cam in cameras.items():
                    size_px = plate_size(context, cam, size, tag != "custom")
                    with positioned(context, cam, None, size_px) as selected:
                        lens = calibration(context, selected)
                        if calibrations.setdefault(tag, lens) != lens:
                            raise ValueError(f"{tag}: camera follows the pose. Use a fixed camera.")
                        row = dict(
                            pose=pose,
                            view=tag,
                            name=selected.name,
                            camera=lens,
                            projection_id=fingerprint(lens),
                            **annotations(lens, head, tracks, arms),
                        )
                        if render:
                            row["image"] = f"{pose}-{tag}.png"
                            render_image(scene, folder / row["image"])
                            if (
                                not np.allclose(landmarks(arm), arms, atol=1e-5, rtol=0)
                                or calibration(context, selected) != lens
                            ):
                                raise ValueError(
                                    "Animation overrides this preset. Use --frames on the animated scene or a still rig."
                                )
                        records.append(row)
        compare(folder, records, against, other)
        dump(folder / "fitting.json", book)
        if render:
            html = Path(__file__).with_name("fitting.html").read_text(encoding="utf8")
            data = json.dumps(book, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
            (folder / "index.html").write_text(html.replace("__FITTING__", data), encoding="utf8")
    return dict(
        output=str(output.resolve()),
        manifest="fitting.json",
        poses=poses,
        views=views,
        review=book["review"],
        board="index.html" if render else None,
        visual="pending",
        audit="not_run",
    )


def run(ctx, args):
    poses = ["current"] if args.poses is None else args.poses or ARM_POSES
    return capture(
        ctx,
        args.output,
        poses=poses,
        views=args.views,
        camera=args.camera,
        size=args.size,
        trace_locks=args.trace_locks,
        only=args.only,
        samples=args.samples,
        render=args.render,
        against=args.against,
    )
