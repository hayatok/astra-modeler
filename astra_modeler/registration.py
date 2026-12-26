# SPDX-License-Identifier: GPL-3.0-or-later
"""Orthographic registration and non-destructive 2D discrepancy maps.
Pixels in a crop are local to its top left corner. Fitting and testing markers are separate.
"""

import os

import bpy
import numpy as np
from mathutils.kdtree import KDTree

from .images import png
from .panels import arrows, board
from .projection import Camera, basis, to_srgb
from .spec import digest, fingerprint, identifier, integer, keys, number, vector


def image_data(path):
    if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
        raise ValueError(f"Use a still PNG, JPG, WebP, BMP or TIFF: {path.name}")
    if os.stat(path).st_size > 100 * 1024**2:
        raise ValueError("Reference file is larger than 100 MiB")
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        w, h = image.size
        if min(w, h) < 8 or max(w, h) > 16384 or w * h > 24_000_000:
            raise ValueError(f"Unsupported reference size {w} x {h}. Provide a smaller crop.")
        pixels = np.empty(w * h * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgba = pixels.reshape(h, w, 4)[::-1]
        alpha = rgba[:, :, 3].copy()
        color = rgba[:, :, :3]
        if image.alpha_mode == "PREMUL":
            color = color / np.maximum(1e-10, alpha[..., None])
        # Byte-backed photos expose normalized sRGB via foreach_get. Float buffers are linear.
        srgb = to_srgb(color) if image.is_float else color
        rgb = srgb * alpha[:, :, None] + 1 - alpha[:, :, None]
        return np.uint8(np.clip(np.rint(rgb * 255), 0, 255)), alpha
    finally:
        bpy.data.images.remove(image)


def component(mask, *, first_pixel=False):
    """Largest 4-connected component by union of horizontal spans."""
    changes = np.diff(np.pad(mask.astype(np.int8), ((0, 0), (1, 1))), axis=1)
    y, x = np.nonzero(changes == 1)
    _, end = np.nonzero(changes == -1)
    if len(y) == 0:
        return np.zeros_like(mask)
    if len(y) > 600000:
        raise ValueError("Too many reference components. Provide a clean binary mask.")
    parent = list(range(len(y)))

    def find(k):
        while k != parent[k]:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    start = np.cumsum([0] + np.bincount(y, minlength=mask.shape[0]).tolist())
    for r in range(1, len(start) - 1):
        i, j = int(start[r - 1]), int(start[r])
        while i < start[r] and j < start[r + 1]:
            if x[i] < end[j] and x[j] < end[i]:
                parent[find(j)] = find(i)
            if end[i] < end[j]:
                i += 1
            else:
                j += 1
    groups = np.array([find(i) for i in range(len(parent))])
    counts = np.bincount(groups, weights=end - x)
    # Align retains its original span-root tie break. Fit agrees with SAUF's
    # first foreground pixel even when two spans merge below another island.
    label = groups[(counts[groups] == counts.max()).argmax()] if first_pixel else counts.argmax()
    out = np.zeros_like(mask)
    for i in np.flatnonzero(groups == label):
        out[y[i], x[i] : end[i]] = True
    return out


def crop_slice(ref, size):
    w, h = size
    a, b, c, d = ref.get("crop", [0, 0, w, h])
    integer(a, 0, w - 1, "crop x")
    integer(b, 0, h - 1, "crop y")
    integer(c, 8, min(4096, w - a), "crop width")
    integer(d, 8, min(4096, h - b), "crop height")
    if c * d > 6000000:
        raise ValueError("Use a crop below 6 MP")
    return slice(b, b + d), slice(a, a + c)


def reference_arrays(project, ref):
    source = project.asset(ref)
    rgb, alpha = image_data(source)
    crop = crop_slice(ref, rgb.shape[1::-1])
    if "mask" in ref:
        stencil, opaque = image_data(project.asset(ref, "mask"))
        if stencil.shape == rgb.shape:
            stencil, opaque = stencil[crop], opaque[crop]
        if stencil.shape != rgb[crop].shape:
            raise ValueError("Mask dimensions must match the input or its crop")
        mask = (stencil[:, :, 0] >= 128) & (opaque >= 0.5)
    else:
        mode = ref.get("background", "auto")
        region, opacity = rgb[crop], alpha[crop]
        if mode == "alpha" or (mode == "auto" and opacity.min() < 0.5):
            mask = opacity >= 0.5
        elif mode == "auto" or mode == "white":
            mask = region.min(axis=2) < number(ref.get("threshold", 240), 0, 255, "white threshold")
        elif mode == "black":
            mask = region.max(axis=2) > number(ref.get("threshold", 16), 0, 255, "black threshold")
        elif isinstance(mode, list):
            bg = np.array(vector(mode, name="background"), float)
            mask = np.linalg.norm(region.astype(float) - bg, axis=2) > number(
                ref.get("threshold", 20), 0, 441
            )
        else:
            raise ValueError("background must be auto, white, black, alpha or RGB bytes")
    mode = ref.get("components", "all" if "mask" in ref else "largest")
    if mode == "largest":
        mask = component(mask)
    elif mode != "all":
        raise ValueError("components must be all or largest")
    if not mask.any():
        raise ValueError(f"{ref['id']}: mask is empty. Check crop, background and threshold.")
    return rgb[crop].copy(), mask


def marker(world, record):
    keys(record, ("point", "object", "vertex", "pixel", "label"), ("pixel",), "marker")
    if ("point" in record) == ("object" in record):
        raise ValueError("Specify either point or object per marker")
    px = np.asarray(vector(record["pixel"], 2, "pixel"))
    if "point" in record:
        return np.asarray(vector(record["point"])), px
    key = world.one(record["object"]).name
    obj = world.surface(key)
    if "vertex" in record:
        v = obj.points[integer(record["vertex"], 0, len(obj.points) - 1, "vertex")]
    else:
        v = obj.bounds.mean(axis=0)
    return v, px


def calibrate(world, ref, mask, geom):
    height, width = mask.shape
    view = ref.get("view", "front")
    axes = basis(view)
    scale = ref.get("scale")
    center = ref.get("center")
    anchors = ref.get("anchors", [])
    fit = ref.get("fit", "anchors" if anchors else "fixed" if scale is not None else "bounds")
    error = None
    if fit == "anchors":
        if center is not None or scale is not None or len(anchors) < 2:
            raise ValueError("Calibrate with at least two anchors, no center or scale.")
        pairs = [marker(world, a) for a in anchors]
        xyz = np.stack([p[0] for p in pairs])
        xy = np.stack([p[1] for p in pairs])
        uv = (xyz - xyz.mean(0)) @ axes[:2].T * [1, -1]
        power = float((uv * uv).sum())
        if power < 1e-12:
            raise ValueError("Anchors must be distinct in projection")
        scale = number(float((uv * (xy - xy.mean(0))).sum() / power), 1e-8, 1e9, "fitted scale")
        center = xyz.mean(0) - ((xy.mean(0) - [width / 2, height / 2]) / [scale, -scale]) @ axes[:2]
        error = float(np.sqrt(np.mean(np.sum((xy - xy.mean(0) - scale * uv) ** 2, axis=1))))
    elif fit == "bounds":
        if center is not None or scale is not None or anchors:
            raise ValueError("Bounds fitting computes center and scale. Remove fixed settings.")
        rows, cols = np.nonzero(mask)
        size = [np.ptp(cols) + 1, np.ptp(rows) + 1]
        origin = ([cols.min(), rows.min()] + np.asarray(size) * 0.5) - [width / 2, height / 2]
        p = geom.points @ axes.T
        low, high = p.min(0), p.max(0)
        scale = np.min(size / np.maximum(high[:2] - low[:2], 1e-9))
        center = (low + high) * 0.5 @ axes - (origin / [scale, -scale]) @ axes[:2]
    elif fit != "fixed" or center is None or scale is None or anchors:
        raise ValueError("Provide center and scale together, anchors, or fit='bounds'.")
    camera = Camera(view, center, scale, width, height, world.distance(center))
    return camera, dict(method=fit, anchor_rms_px=error)


def outline(mask):
    a = np.pad(mask, 1)
    return mask & ~(a[1:-1, :-2] & a[1:-1, 2:] & a[:-2, 1:-1] & a[2:, 1:-1])


def _dist(a, b):
    src = np.argwhere(a)
    dst = np.argwhere(b)
    if not len(src) or not len(dst):
        return None
    tree = KDTree(len(dst))
    for i, (r, c) in enumerate(dst.tolist()):
        tree.insert((c, r, 0), i)
    tree.balance()
    return np.fromiter((tree.find((c, r, 0))[2] for r, c in src.tolist()), float, len(src))


def contour_metrics(a, b, tolerance):
    x, y = _dist(a, b), _dist(b, a)
    if x is None or y is None:
        return dict(mean_distance_px=None, precision=0.0, recall=0.0, f1=0.0, tolerance_px=tolerance)
    p = float((y <= tolerance).mean())
    r = float((x <= tolerance).mean())
    return dict(
        mean_distance_px=float((x.mean() + y.mean()) / 2),
        precision=p,
        recall=r,
        f1=(2 * p * r / (p + r)) if p + r else 0.0,
        tolerance_px=tolerance,
    )


def edges(rgb):
    gray = rgb.astype(np.float32) @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    for _ in range(4):
        t = np.pad(gray, 1, mode="edge")
        gray = (t[1:-1, 1:-1] * 4 + t[:-2, 1:-1] + t[2:, 1:-1] + t[1:-1, :-2] + t[1:-1, 2:]) / 8
    dy, dx = np.gradient(gray)
    g = np.hypot(dx, dy)
    p = np.pad(g, 1)
    xdominant = np.abs(dx) >= np.abs(dy)
    return (g > 8) & np.where(
        xdominant, (g > p[1:-1, :-2]) & (g >= p[1:-1, 2:]), (g > p[:-2, 1:-1]) & (g >= p[2:, 1:-1])
    )


def reference_key(project, ref):
    """Bind reference pixels and calibration to a reusable camera lock."""
    evidence = {
        k: v
        for k, v in ref.items()
        if k not in {"image", "mask", "sha256", "mask_sha256", "notes", "description", "dimensions"}
    }
    for key in ["image", "mask"]:
        if key in ref:
            evidence[key] = ref.get("sha256" if key == "image" else "mask_sha256") or digest(
                project.asset(ref, key)
            )
    return fingerprint(evidence)


def compare_image(world, ref, folder=None, locked=None):
    name = identifier(ref["id"])
    if world.project.status(ref) != "accepted" or ref.get("purpose") == "structure":
        raise ValueError(f"{name}: pending or rejected reference is excluded")
    rgb, mask = reference_arrays(world.project, ref)
    ref_key = reference_key(world.project, ref)
    scope = world.project.scope(ref)
    names = world.resolve(["@" + p for p in scope]) if scope else world.scene.names
    geo = world.group(names) if scope else world.scene
    if locked:
        if "camera" in locked:
            if locked.get("reference_key") != ref_key:
                raise ValueError(
                    f"{name}: reference, scope or calibration changed. Create a new alignment."
                )
            locked = locked["camera"]
        cam = Camera(**locked)
        if not np.allclose(cam.axes, basis(ref.get("view", "front")), atol=1e-9):
            raise ValueError(f"{name}: view differs from locked alignment")
        if (cam.height, cam.width) != mask.shape:
            raise ValueError("Locked camera and reference shapes differ")
        cal = dict(method="locked", anchor_rms_px=None)
    else:
        cam, cal = calibrate(world, ref, mask, geo)
    preview, owner, _ = geo.render(cam)
    visible = owner >= 0
    union = mask | visible
    overlap = mask & visible
    target, pred = outline(mask), outline(visible)
    tol = number(ref.get("tolerance", 4), 0, 200, "tolerance")
    result = dict(
        id=name,
        reference_key=ref_key,
        trust=ref.get("trust", "original"),
        camera=cam.record(),
        calibration=cal,
        iou=float(overlap.sum() / union.sum()),
        missing=int((mask & ~visible).sum()),
        outside=int((visible & ~mask).sum()),
        contour=contour_metrics(target, pred, tol),
        markers=[],
        warnings=[],
    )
    if cal["method"] == "bounds":
        result["warnings"].append(
            "Bounds fit uses the model and reference. Lock this frame when comparing revisions."
        )
    if result["trust"] == "generated":
        result["warnings"].append(
            "Inferred supporting reference. Treat measurements as agreement with the proposal only."
        )
    if cal["anchor_rms_px"] is not None and cal["anchor_rms_px"] > tol:
        result["warnings"].append("Anchors do not agree at the chosen view and scale.")
    if mask.mean() > 0.98:
        result["warnings"].append("Mask covers nearly all pixels. Check background or use a mask.")
    for v, label in [(mask, "Input"), (visible, "Model")]:
        if v[[0, -1]].any() or v[:, [0, -1]].any():
            result["warnings"].append(f"{label} touches crop border. Only compare in-frame pixels.")
    pairs = []
    for marker_spec in ref.get("landmarks", []):
        point, goal = marker(world, marker_spec)
        subject = world.one(marker_spec["object"]).name if "object" in marker_spec else None
        fallback = subject or "point " + ",".join(map(str, point))
        if "vertex" in marker_spec:
            fallback += f"[{marker_spec['vertex']}]"
        text = marker_spec.get("label", fallback)
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Use a non-empty landmark label")
        at = cam.project(point)
        delta = goal - at
        pairs.append((at, goal))
        result["markers"].append(
            dict(
                label=text,
                point=point.tolist(),
                object=subject,
                vertex=marker_spec.get("vertex"),
                projected=at.tolist(),
                target=goal.tolist(),
                delta_px=delta.tolist(),
                error_px=float(np.linalg.norm(delta)),
                world_delta_in_plane=cam.delta(delta).tolist(),
            )
        )
    if ref.get("edges"):
        region = ref["edges"]
        area = crop_slice({"crop": region}, rgb.shape[1::-1]) if isinstance(region, list) else np.s_[:, :]
        result["edges"] = contour_metrics(edges(rgb[area]), edges(preview[area]), tol)
    if folder:
        prefix = name + "."
        ink = (rgb.astype(float) * 0.5 + preview * 0.5).round().astype(np.uint8)
        ink[target] = [250, 104, 43]
        ink[pred] = [29, 83, 217]
        ink[target & pred] = [28, 168, 130]
        arrows(ink, pairs)
        mismatch = np.full_like(rgb, [247, 246, 244])
        mismatch[overlap] = (preview[overlap] * 0.6 + np.array([92, 90, 95])).clip(0, 255)
        mismatch[mask & ~visible] = [241, 120, 45]
        mismatch[visible & ~mask] = [50, 76, 218]
        items = [("SOURCE", rgb), ("MODEL", preview), ("CONTOURS", ink), ("AREAS", mismatch)]
        for key, img in items[1:]:
            png(folder / (prefix + key.lower() + ".png"), img)
        aspect = cam.width / cam.height
        width = max(160, min(540, int(840 * aspect)))
        overview = board(items, 4, width, aspect=max(aspect, 0.18))
        png(folder / (prefix + "match.png"), overview)
        result["image"] = prefix + "match.png"
    return result


def align(world, folder=None, ids=None, locked=None):
    records = {}
    for ref in world.project.refs:
        if ids and ref["id"] not in ids:
            continue
        if not world.project.measurable(ref):
            continue
        records[ref["id"]] = compare_image(world, ref, folder, locked.get(ref["id"]) if locked else None)
    if ids and set(ids) - records.keys():
        raise ValueError(
            f"Missing, unconfirmed or unaccepted references: {sorted(set(ids) - records.keys())}"
        )
    if not records:
        raise ValueError("Register at least one accepted reference with a usable camera")
    return records
