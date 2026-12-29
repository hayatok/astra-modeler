# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent orthographic renders in drawing coordinates, without changing the source."""

import bpy
import numpy as np
from mathutils import Vector

from ..images import png
from ..registration import component, contour_metrics, crop_slice, image_data, outline
from ..spec import digest, fingerprint

# Both views have an unambiguous right vector, including the rear elevation.
AXES = {"front": ((0, -1, 0), (1, 0, 0)), "side": ((1, 0, 0), (0, 1, 0)), "back": ((0, 1, 0), (-1, 0, 0))}


def mask(rgb, alpha, threshold):
    if np.mean(alpha < 0.1) > 0.06:
        result = alpha >= 0.5
    else:
        pixels = rgb.astype(np.float32)
        border = np.concatenate((pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]))
        bg = np.median(border, axis=0)
        diff = np.max(abs(pixels - bg), axis=2)
        result = component(diff >= threshold)
        # Retain nearly white fabric enclosed by the ink without filling
        # background gaps between the limbs and the costume.
        enclosed = ~component(~result)
        result |= enclosed & (diff >= max(5, threshold * 0.26))
    if not 0.015 < float(result.mean()) < 0.9:
        raise ValueError("Could not isolate the design. Check crop, transparency or background threshold")
    return result


def margin(cell):
    """Extend the scoring canvas without reading neighbouring illustrations.

    A fixed integer offset keeps pixel centres, render scale and the sampling
    lattice used by outline fitting identical across all revisions.
    """
    _, top, floor = cell["origin"]
    stride = max(1, round((floor - top) / 237))
    return max(4, round((floor - top) * 0.087 / stride) * stride)


def expanded(cell):
    x, y, w, h = cell["crop"]
    pad = margin(cell)
    return {
        "crop": [x - pad, y - pad, w + 2 * pad, h + 2 * pad],
        "origin": [v + pad for v in cell["origin"]],
    }


def touches_border(a):
    return bool(a[0].any() or a[-1].any() or a[:, 0].any() or a[:, -1].any())


def camera(scene, object, view, cell, height, center):
    w, h = cell["crop"][2:]
    mid, top, bottom = cell["origin"]
    scale = height / (bottom - top)
    away, right = [Vector(v) for v in AXES[view]]
    # Shift the target so the model's vertical axis projects to the drawing midline.
    target = Vector(center) + right * (w / 2 - mid) * scale + Vector((0, 0, (bottom - h / 2) * scale))
    object.location = target + away * height * 3
    object.rotation_euler = (-away).to_track_quat("-Z", "Y").to_euler()
    data = object.data
    data.type = "ORTHO"
    data.ortho_scale = h * scale
    data.clip_start = height * 0.001
    data.clip_end = height * 8
    scene.camera = object
    scene.render.resolution_x = w
    scene.render.resolution_y = h


def compare(scene, drawing, layout, folder, height, *, center=(0, 0, 0)):
    """Set scale from skull to support plane once. Never refit by visible bounds."""
    rgb, alpha = image_data(drawing)
    h, w = alpha.shape
    results = {}
    detail = None
    render = scene.render
    image = render.image_settings
    props = (
        "resolution_x",
        "resolution_y",
        "resolution_percentage",
        "film_transparent",
        "filepath",
        "pixel_aspect_x",
        "pixel_aspect_y",
        "use_border",
        "use_file_extension",
    )
    stash = {k: getattr(render, k) for k in props}
    original = scene.camera, image.file_format, image.color_mode
    data = bpy.data.cameras.new("Atelier alignment")
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    try:
        render.film_transparent = True
        render.pixel_aspect_x = render.pixel_aspect_y = 1.0
        render.use_border = False
        render.use_file_extension = True
        render.resolution_percentage = 100
        image.file_format = "PNG"
        image.color_mode = "RGBA"
        for view, cell in layout["views"].items():
            rows, cols = crop_slice(cell, (w, h))
            ref = rgb[rows, cols]
            refmask = mask(ref, alpha[rows, cols], layout["threshold"])
            reference_edge = touches_border(refmask)
            pad = margin(cell)
            enlarged = expanded(cell)
            refmask = np.pad(refmask, pad)
            ref = np.pad(ref, ((pad, pad), (pad, pad), (0, 0)), constant_values=255)
            png(folder / (view + "-drawing.png"), ref)
            camera(scene, obj, view, enlarged, height, center)
            file = folder / (view + "-aligned.png")
            render.filepath = str(file)
            if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                raise RuntimeError("Could not render " + view)
            _, a = image_data(file)
            character = a >= 0.5
            if character.shape != refmask.shape or not character.any():
                raise ValueError("Empty aligned model or incompatible pixel dimensions")
            overlap = refmask & character
            union = refmask | character
            overlay = np.full(ref.shape, [250, 249, 245], dtype=np.uint8)
            overlay[overlap] = [50, 61, 77]
            overlay[refmask & ~character] = [224, 96, 68]
            overlay[character & ~refmask] = [20, 162, 156]
            png(folder / (view + "-delta.png"), overlay)
            _, top, bottom = enlarged["origin"]
            bands = {}
            for label, lo, hi in [
                ("head", -0.12, 0.15),
                ("torso", 0.15, 0.38),
                ("hips", 0.38, 0.56),
                ("legs", 0.56, 1.08),
            ]:
                block = slice(max(0, round(top + lo * (bottom - top))), round(top + hi * (bottom - top)))
                if union[block].any():
                    bands[label] = round(float(overlap[block].sum() / union[block].sum()), 5)
            results[view] = dict(
                registration=fingerprint(
                    dict(
                        crop=cell["crop"], origin=cell["origin"], threshold=layout["threshold"], padding=pad
                    )
                ),
                aligned_sha256=digest(file),
                iou=float(overlap.sum() / union.sum()),
                bands=bands,
                contour=contour_metrics(
                    outline(refmask), outline(character), max(1.0, 0.004 * (bottom - top))
                ),
                cropped=touches_border(character),
                reference_at_edge=reference_edge,
                padding_px=pad,
                model_outside_crop_px=int(character.sum() - character[pad:-pad, pad:-pad].sum()),
                reference_pixels=int(refmask.sum()),
                model_pixels=int(character.sum()),
                origin=cell["origin"],
                canvas_origin=enlarged["origin"],
            )
        if "portrait" in layout:
            from . import audit, portrait

            cell = layout["portrait"]
            rows, cols = crop_slice(cell, (w, h))
            png(folder / "closeup-drawing.png", rgb[rows, cols])
            cfg = audit.read_stage(scene)["settings"]
            arm, _ = audit.members(scene)
            saved = {k: arm[k] for k in ("Look.L", "Look.R")}
            look = cell.get("gaze", saved["Look.L"] - saved["Look.R"])
            if look == "fit":
                _, stats = portrait.solve(cfg, {**cell, "adjust": []}, apply=True)
                look = stats["gaze"]["active"]
            detail = portrait.closeup(scene, obj, cell, cfg, look)
            file = folder / "closeup-aligned.png"
            render.filepath = str(file)
            try:
                if "gaze" in cell:
                    arm["Look.L"], arm["Look.R"] = max(look, 0.0), max(-look, 0.0)
                    arm.update_tag()
                if "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name):
                    raise RuntimeError("Could not render the portrait")
            finally:
                if "gaze" in cell:
                    for k, v in saved.items():
                        arm[k] = v
                    arm.update_tag()
                    bpy.context.view_layer.update()
            if not (image_data(file)[1] > 0.5).any():
                raise ValueError("Empty portrait. Check the face crop and projection")
            detail["aligned_sha256"] = digest(file)
    finally:
        scene.camera, image.file_format, image.color_mode = original
        for k, value in stash.items():
            setattr(render, k, value)
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.cameras.remove(data)
    return dict(
        input_sha256=digest(drawing),
        views=results,
        **({"portrait": detail} if detail else {}),
        unit="drawing pixels",
        note="Full silhouette on a padded canvas. Origin is in source crop pixels. Height bands include hair and clothing. Check flagged edges.",
    )
