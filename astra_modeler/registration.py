# SPDX-License-Identifier: GPL-3.0-or-later
import os

import bpy
import numpy as np
from mathutils.kdtree import KDTree

from .projection import to_srgb
from .spec import integer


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
