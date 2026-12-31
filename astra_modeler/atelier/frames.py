# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect posed geometry through a saved Blender camera, independent of shot presets."""

import hashlib
import json
from contextlib import contextmanager
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

from ..observe import dump, fresh
from ..spec import InputError, fingerprint, integer, keys, read, vector
from .audit import members, read_stage, surfaces_only
from .pick import geometry, intersection


@contextmanager
def positioned(context, camera, frame, size):
    scene = context.scene
    render = scene.render
    original = scene.frame_current, scene.frame_subframe, scene.camera
    attrs = ("resolution_x", "resolution_y", "resolution_percentage")
    prior = {attr: getattr(render, attr) for attr in attrs}
    try:
        if frame is not None:
            scene.frame_set(integer(frame, -1048574, 1048574, "frame"), subframe=0.0)
        elif scene.frame_subframe:
            raise ValueError("Choose an integer frame without a subframe offset")
        if render.use_border or render.use_multiview:
            raise ValueError("Capture an uncropped single camera view")
        if size is None:
            size = [int(getattr(render, k) * render.resolution_percentage // 100) for k in attrs[:2]]
        if not isinstance(size, (list, tuple)) or len(size) != 2:
            raise ValueError("Supply pixel width and height")
        for n in size:
            integer(n, 8, 8192, "capture size")
        render.resolution_x, render.resolution_y = size
        render.resolution_percentage = 100
        if isinstance(camera, str):
            camera = scene.objects.get(camera)
        elif camera is None:
            camera = scene.camera
        if camera is None or camera.type != "CAMERA" or scene.objects.get(camera.name) != camera:
            raise ValueError("Choose an existing camera object in this scene")
        scene.camera = camera
        context.view_layer.update()
        yield camera
    finally:
        if original[:2] != (scene.frame_current, scene.frame_subframe):
            scene.frame_set(original[0], subframe=original[1])
        scene.camera = original[2]
        for k, v in prior.items():
            setattr(render, k, v)
        context.view_layer.update()


def snapshot(context, camera, *, build):
    scene = context.scene
    render = scene.render
    width, height = render.resolution_x, render.resolution_y
    sx, sy = render.pixel_aspect_x, render.pixel_aspect_y
    _, parts = members(scene)
    digest = hashlib.sha256()
    with surfaces_only(context, parts):
        deps = context.evaluated_depsgraph_get()
        cam = camera.evaluated_get(deps)
        if cam.data.type not in ("ORTHO", "PERSP"):
            raise ValueError("Use a perspective or orthographic camera")
        projection = cam.calc_matrix_camera(deps, x=width, y=height, scale_x=sx, scale_y=sy)
        view = cam.matrix_world.normalized().inverted()
        record = dict(
            format="astra-frame-1",
            camera=camera.name,
            frame=scene.frame_current,
            kind=cam.data.type,
            size=[width, height],
            pixel_aspect=[sx, sy],
            projection=np.asarray(projection).tolist(),
            view=np.asarray(view).tolist(),
            recipe_id=fingerprint(read_stage(scene)["settings"]),
        )
        mesh = geometry(context, parts, state=digest, build=build)
    record["geometry_id"] = digest.hexdigest()
    record["capture_id"] = fingerprint(record)
    return record, mesh


def record(context, *, camera=None, frame=None, size=None):
    with positioned(context, camera, frame, size) as cam:
        return snapshot(context, cam, build=False)[0]


def ray(data, xy):
    width, height = data["size"]
    x, y = vector(xy, 2, "pixel coordinate")
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError("Point outside the recorded frame")
    inv = np.linalg.inv(np.asarray(data["projection"]) @ data["view"])

    # Top-left pixel indices -> NDC at each pixel centre -> near and far world positions.
    def world(z):
        q = inv @ [2 * (x + 0.5) / width - 1, 1 - 2 * (y + 0.5) / height, z, 1]
        if abs(q[3]) < 1e-10:
            raise ValueError("Camera clipping range is too large for a reliable pick")
        return Vector(q[:3] / q[3])

    origin = world(-1)
    vector_to_far = world(1) - origin
    return origin, vector_to_far.normalized(), vector_to_far.length


def neighbourhood(mesh, data, xy):
    """Flag thin strands or silhouettes without replacing the user's precise central hit."""
    tree, _, _, _, owners = mesh
    width, height = data["size"]
    counts = {}
    x, y = xy
    for j in (-1, 0, 1):
        for i in (-1, 0, 1):
            if 0 <= x + i < width and 0 <= y + j < height:
                _, _, index, _ = tree.ray_cast(*ray(data, [x + i, y + j]))
                label = owners[index] if index is not None else "background"
                counts[label] = counts.get(label, 0) + 1
    return counts


def select(context, info, job):
    keys(job, ("format", "pins"), ("format", "pins"), "frame picks")
    pins = job["pins"]
    if job["format"] != "astra-pins-2" or not isinstance(pins, list) or not 1 <= len(pins) <= 32:
        raise ValueError("Use astra-pins-2 with 1 to 32 recorded pixels")
    output = []
    last = None
    mesh = None
    for cell in pins:
        keys(cell, ("at", "capture", "expect"), ("at", "capture"), "recorded pixel")
        data = cell["capture"]
        if (
            not isinstance(data, dict)
            or data.get("format") != "astra-frame-1"
            or not isinstance(data.get("camera"), str)
        ):
            raise ValueError("Include the full recorded frame object")
        if last != data:
            with positioned(context, data["camera"], data["frame"], data["size"]) as cam:
                live, mesh = snapshot(context, cam, build=True)
            if data != live:
                raise InputError(
                    "stale_frame",
                    "The camera, recipe or evaluated geometry changed. Record this frame again.",
                    frame=live["frame"],
                    camera=live["camera"],
                    changed=sorted(k for k in live if live[k] != data.get(k)),
                )
            last = live
        origin, axis, distance = ray(last, cell["at"])
        hit = intersection(mesh, cell, origin, axis, info, distance)
        nearby = neighbourhood(mesh, last, cell["at"])
        hit.update(camera=last["camera"], frame=last["frame"], nearby=nearby, boundary=len(nearby) > 1)
        output.append(hit)
    return dict(
        format="astra-selection-2",
        recipe_id=fingerprint(info["settings"]),
        selected=output,
        new_layers=0,
        note="Inspection of evaluated Atelier meshes with line shells disabled. Depth starts at the near plane.",
    )


def run_frames(context, args):
    from .pick import propose

    scene = context.scene
    out = args.output.resolve()
    with fresh(out) as folder:
        if args.command == "pick":
            selected, proposal = propose(context, read_stage(scene), read(args.pins))
            if proposal:
                raise ValueError("Use atelier for sculpt proposals")
            dump(folder / "selection.json", selected)
            return dict(
                output=str(out),
                selection="selection.json",
                selected=[
                    {
                        k: hit[k]
                        for k in ("piece", "lock", "frame", "camera", "design_point", "nearby", "boundary")
                        if k in hit
                    }
                    for hit in selected["selected"]
                ],
            )

        records = []
        if args.render:
            scene.cycles.samples = args.samples
            scene.render.use_sequencer = False
            scene.render.use_compositing = False
            scene.render.image_settings.file_format = "PNG"
            scene.render.use_file_extension = True
            if hasattr(scene.render, "use_motion_blur"):
                scene.render.use_motion_blur = False
        for frame in args.frames or [None]:
            with positioned(context, args.camera, frame, args.size) as cam:
                data, _ = snapshot(context, cam, build=False)
                row = dict(capture=data)
                if args.render:
                    row["image"] = f"frame-{data['frame']:06d}.png"
                    path = folder / row["image"]
                    scene.render.filepath = str(path)
                    result = bpy.ops.render.render(write_still=True, scene=scene.name)
                    if "FINISHED" not in result or not path.is_file():
                        raise RuntimeError("Could not render frame " + str(frame))
                records.append(row)
        dump(folder / "frames.json", dict(format="astra-frames-1", frames=records))
        if args.render:
            text = Path(__file__).with_name("pins.html").read_text(encoding="utf-8")
            raw = json.dumps(records, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
            (folder / "index.html").write_text(text.replace("__RECORDS__", raw), encoding="utf-8")
        return dict(
            output=str(out),
            manifest="frames.json",
            frames=[r["capture"]["frame"] for r in records],
            editor="index.html" if args.render else None,
        )
