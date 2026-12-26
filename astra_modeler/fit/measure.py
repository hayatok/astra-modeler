# SPDX-License-Identifier: GPL-3.0-or-later
"""Pixel operations shared by the Blender path and the isolated OpenCV worker.

All arrays are top-down. The input arrays have the size of the measurement ROI.
A center is a pixel center in the *reference crop*, not in the sheet or the ROI.
"""

import numpy as np


def swatches(rgb, source):
    colors = [bytes.fromhex(color) for color in source.get("colors", [])]
    colors = [list(color) for color in colors] + [rgb[y, x].tolist() for x, y in source.get("samples", [])]
    mask = np.zeros(rgb.shape[:2], bool)
    pixels = rgb.astype(np.int32)
    for color in colors:
        d = pixels - np.asarray(color, np.int32)
        mask |= np.einsum("ijk,ijk->ij", d, d) <= source["radius"] ** 2
    return mask


def segment(rgb, spec, valid, backend):
    """Color sampling and optional seeded segmentation precede island filtering."""
    if "hsv" in spec:
        if not hasattr(backend, "hsv"):
            raise ValueError("HSV segmentation requires the opencv backend")
        mask = backend.hsv(rgb, spec["hsv"]) & valid
    else:
        mask = swatches(rgb, spec) & valid
    if "grabcut" in spec:
        if not hasattr(backend, "grabcut"):
            raise ValueError("Seeded GrabCut requires the opencv backend")
        mask = backend.grabcut(rgb, mask, valid, spec["grabcut"])
    if spec.get("close"):
        mask = backend.close(mask, spec["close"]) & valid
    if spec.get("largest"):
        mask = backend.largest(mask)
    return mask


def interior(valid):
    # Do not score the artificial edge of an ignore rectangle, ROI or crop.
    keep = np.zeros_like(valid)
    keep[1:-1, 1:-1] = (
        valid[1:-1, 1:-1] & valid[:-2, 1:-1] & valid[2:, 1:-1] & valid[1:-1, :-2] & valid[1:-1, 2:]
    )
    return keep


def point(mask, offset, backend):
    if not mask.any():
        return None
    return [float(c + 0.5 + shift) for c, shift in zip(backend.center(mask), offset)]


def measure(target, model, valid, spec, backend):
    inside = interior(valid)
    area = target | model
    common = target & model
    a = backend.outline(target) & inside
    b = backend.outline(model) & inside
    ca, cb = (point(m, spec["roi"][:2], backend) for m in (target, model))
    delta = np.subtract(ca, cb) if ca and cb else None
    issues = []
    limits = []
    for name, mask, edge in (("target", target, a), ("model", model, b)):
        if mask.sum() < spec["min_pixels"]:
            issues.append(name + "_too_small")
        elif not edge.any():
            issues.append(name + "_no_boundary")
        if (mask & ~inside).any():
            limits.append(name + "_clipped")
    # A truncated centroid can point in the wrong direction. Contour studies can
    # still use the interior boundary of a deliberately tight crop.
    if spec["goal"] == "center":
        issues.extend(limits)
    stats = dict(
        status="unmeasurable" if issues else "measured",
        issues=issues,
        warnings=limits,
        target_pixels=int(target.sum()),
        model_pixels=int(model.sum()),
        valid_pixels=int(valid.sum()),
        missing=int((target & ~model).sum()),
        outside=int((model & ~target).sum()),
        target_center_px=ca,
        model_center_px=cb,
        delta_px=delta.tolist() if delta is not None else None,
        iou=None,
        center_px=None,
        contour_px=None,
        p95_px=None,
        f1=None,
    )
    if not issues:
        x, y = backend.distances(a, b), backend.distances(b, a)
        p = float((y <= spec["tolerance"]).mean())
        r = float((x <= spec["tolerance"]).mean())
        stats.update(
            iou=float(common.sum() / area.sum()),
            center_px=float(np.linalg.norm(delta)),
            contour_px=float((x.mean() + y.mean()) / 2),
            p95_px=float(max(np.percentile(x, 95), np.percentile(y, 95))),
            f1=2 * p * r / (p + r) if p + r else 0.0,
        )
    return stats


def batch(specs, arrays, backend):
    """One batch per variant. Redetecting targets for a candidate is forbidden."""
    reports = {}
    masks = {}
    for i, spec in enumerate(specs):
        valid = arrays[f"valid{i}"]
        model = arrays[f"model{i}"] & valid
        key = f"target{i}"
        if key in arrays:
            target = arrays[key] & valid
        else:
            target = segment(arrays[f"rgb{i}"], spec["source"], valid, backend)
        reports[spec["id"]] = measure(target, model, valid, spec, backend)
        masks[key] = target
    return reports, masks
