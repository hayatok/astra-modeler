# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate calibrated references and user-selected measurement regions before building geometry."""

import re
from copy import deepcopy
from pathlib import Path

import numpy as np

from ..projection import Camera, basis
from ..registration import crop_slice, image_data, reference_key
from ..spec import (
    Project,
    boolean_flags,
    digest,
    fingerprint,
    identifier,
    integer,
    keys,
    number,
    read,
    unique,
)
from ..studio.options import PARTS
from .polygon import trace
from .scope import DEFAULT, FRINGE


def choices(values, limit, name):
    if not isinstance(values, list) or not 1 <= len(values) <= limit:
        raise ValueError(f"Specify 1 to {limit} {name}")
    return values


def rectangle(box, width, height, minimum=1):
    if not isinstance(box, list) or len(box) != 4:
        raise ValueError("A rectangle needs [x, y, width, height] in the reference crop")
    x, y, w, h = box
    integer(x, 0, width - 1, "x")
    integer(y, 0, height - 1, "y")
    integer(w, minimum, width - x, "width")
    integer(h, minimum, height - y, "height")
    return np.s_[y : y + h, x : x + w]


def seeds(points, roi, valid):
    x0, y0, w, h = roi
    result = []
    for point in choices(points, 64, "sample pixels"):
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError("Enter sample pixels as [x,y] in crop coordinates")
        x = integer(point[0], x0, x0 + w - 1, "sample x") - x0
        y = integer(point[1], y0, y0 + h - 1, "sample y") - y0
        if not valid[y, x]:
            raise ValueError("Sample lies in an ignored region")
        result.append([x, y])
    return result


def color_source(raw, roi, valid):
    spec = deepcopy(raw)
    keys(
        spec,
        ("samples", "colors", "radius", "close", "largest", "grabcut", "hsv"),
        location="reference colors",
    )
    if "hsv" in spec:
        if any(key in spec for key in ("samples", "colors", "radius")):
            raise ValueError("Choose HSV ranges or sRGB swatches")
        for bounds in choices(spec["hsv"], 16, "HSV ranges"):
            if not isinstance(bounds, list) or len(bounds) != 2:
                raise ValueError("Specify an inclusive [low, high] pair for HSV")
            lower = [0, 0, 0]
            for triple in bounds:
                if not isinstance(triple, list) or len(triple) != 3:
                    raise ValueError("Use a 3-channel HSV value")
                for value, lo, hi in zip(triple, lower, (179, 255, 255)):
                    integer(value, lo, hi, "HSV channel")
                lower = triple
    elif "samples" not in spec and "colors" not in spec:
        raise ValueError("Give reference colors, sample pixels or HSV ranges")
    else:
        integer(spec.get("radius"), 0, 441, "color radius")
    if "samples" in spec:
        spec["samples"] = seeds(spec["samples"], roi, valid)
    if "colors" in spec:
        for s in choices(spec["colors"], 32, "RGB colors"):
            if not isinstance(s, str) or not re.fullmatch("[0-9A-Fa-f]{6}", s):
                raise ValueError("Use six hex digits per sRGB color, e.g. EC8182")
    integer(spec.get("close", 0), 0, 6, "closing radius")
    boolean_flags(spec, "largest")
    if "grabcut" in spec:
        g = spec["grabcut"]
        keys(g, ("foreground", "background", "iterations"), ("foreground", "background"), "GrabCut")
        g["iterations"] = integer(g.get("iterations", 3), 1, 5, "iterations")
        for key in ("foreground", "background"):
            g[key] = seeds(g[key], roi, valid)
            if len(set(map(tuple, g[key]))) < 5:
                raise ValueError("GrabCut needs at least five distinct hard seeds of each class")
        if set(map(tuple, g["foreground"])) & set(map(tuple, g["background"])):
            raise ValueError("Conflicting GrabCut seeds")
    return spec


def load_view(project, ref, lock):
    name = ref["id"]
    if not project.measurable(ref) or ref.get("trust") == "generated" or ref.get("isolated"):
        raise ValueError(f"{name}: use an accepted original or approved non-isolated measurement reference")
    path = project.asset(ref)
    if "mask" in ref:
        project.asset(ref, "mask")
    rgb, _ = image_data(path)
    size = rgb.shape[1::-1]
    if "dimensions" in ref and ref["dimensions"] != list(size):
        raise ValueError(f"{name}: changed reference dimensions")
    crop = crop_slice(ref, size)
    image = rgb[crop].copy()
    h, w = image.shape[:2]
    key = reference_key(project, ref)
    view = ref.get("view", "front")
    if lock is not None:
        record = lock.get(name)
        if not isinstance(record, dict) or record.get("reference_key") != key:
            raise ValueError(f"{name}: missing or stale alignment lock")
        cam = Camera(**record["camera"])
        if (cam.width, cam.height) != (w, h) or not np.allclose(cam.axes, basis(view), rtol=0, atol=1e-9):
            raise ValueError(f"{name}: locked view or dimensions changed")
    else:
        if (
            ref.get("fit", "fixed") != "fixed"
            or not {"center", "scale"} <= ref.keys()
            or ref.get("anchors")
        ):
            raise ValueError(f"{name}: set center and scale or supply alignment.json with --lock")
        cam = Camera(view, ref["center"], number(ref["scale"], 1e-9, 1.0e9, "camera scale"), w, h, 1.0)
    # Orthographic rays start beyond each scene's bounds; changes to depth do not affect framing.
    camera = cam.record()
    camera.pop("distance")
    info = dict(
        image_sha256=digest(path),
        reference_key=key,
        camera=camera,
        crop=ref.get("crop", [0, 0, w, h]),
        calibration="locked" if lock is not None else "fixed",
    )
    return dict(info=info, rgb=image, size=size, crop=crop)


def annotated_mask(project, spec, view, roi):
    keys(spec, ("mask", "sha256"), ("mask",), "manual mask")
    path = project.asset(dict(id="manual", image=spec["mask"], sha256=spec.get("sha256")))
    if path.suffix.lower() != ".png":
        raise ValueError("Use a binary PNG for a manual mask")
    rgb, alpha = image_data(path)
    if rgb.shape[1::-1] == view["size"]:
        rgb, alpha = rgb[view["crop"]], alpha[view["crop"]]
    if rgb.shape != view["rgb"].shape:
        raise ValueError("Mask PNG must match the sheet or the reference crop")
    return (rgb[roi][:, :, 0] >= 128) & (alpha[roi] >= 0.5), digest(path)


def manual_runs(runs, shape):
    if not isinstance(runs, list) or len(runs) % 2 or len(runs) > 500000:
        raise ValueError("Invalid correction spans")
    result = np.zeros(shape, dtype=bool)
    end = 0
    for start, n in zip(runs[::2], runs[1::2]):
        integer(start, end, result.size - 1, "span start")
        end = start + integer(n, 1, result.size - start, "span length")
        result.flat[start:end] = True
    return result


class Guide:
    """Bind every mask to its exact source pixels, crop, measurement definition and camera."""

    def __init__(self, project, path, lock=None, corrections=None):
        config = read(path)
        self.config = config
        fields = ("format", "part", "targets")
        keys(config, (*fields, "locks", "limits", "adjust", "frames"), fields, "fit guide")
        self.part = config["part"]
        if config["format"] != "astra-fit-1" or not isinstance(self.part, str) or self.part not in PARTS:
            raise ValueError("Use astra-fit-1 with a Studio part")
        limits = config.get("limits", {})
        keys(
            limits,
            ("slack_px", "gain_px", "iou_loss", "visibility_loss", "iris_visible"),
            location="fit limits",
        )
        self.limits = dict(
            slack_px=number(limits.get("slack_px", 0.35), 0, 5, "slack_px"),
            gain_px=number(limits.get("gain_px", 0.15), 0.001, 5, "gain_px"),
            iou_loss=number(limits.get("iou_loss", 0.01), 0, 0.1, "iou_loss"),
            iris_visible=number(limits.get("iris_visible", 0.75), 0.5, 1, "iris_visible"),
            visibility_loss=number(limits.get("visibility_loss", 0.05), 0, 0.25, "visibility_loss"),
        )
        available = ("spacing", "eye_height", "gaze", "iris", "openness", "eyes", "tilt")
        self.adjust = choices(
            config.get("adjust", ["spacing", "eye_height"]), len(available), "eye controls"
        )
        if (
            ("adjust" in config and self.part != "eyes")
            or any(k not in available for k in self.adjust)
            or len(set(self.adjust)) != len(self.adjust)
        ):
            raise ValueError("Choose distinct eye controls from " + ", ".join(available))
        self.locks = choices(config.get("locks", list(DEFAULT)), len(FRINGE), "fringe locks")
        if (
            ("locks" in config and self.part != "hair")
            or any(n not in FRINGE for n in self.locks)
            or len(set(self.locks)) != len(self.locks)
        ):
            raise ValueError("Use distinct supported fringe locks for hair")
        targets = choices(config["targets"], 24, "targets")
        for item in targets:
            required = ("id", "ref", "match", "source")
            keys(
                item,
                (*required, "goal", "roi", "ignore", "role", "tolerance", "min_pixels"),
                required,
                "target",
            )
        unique(targets)
        self.views = {}
        self.targets = []
        self.valid = {}
        self.masks = {}
        table = {r["id"]: r for r in project.refs}
        align = read(lock) if lock else None
        local = Project(root=Path(path).resolve().parent)
        count = 0
        for item in targets:
            key = identifier(item["ref"])
            if key not in table:
                raise ValueError(f"Unknown reference {key}")
            if key not in self.views:
                self.views[key] = load_view(project, table[key], align)
                if (
                    len(self.views) > 8
                    or sum(v["rgb"].shape[0] * v["rgb"].shape[1] for v in self.views.values()) > 6000000
                ):
                    raise ValueError("Select up to 8 views totaling at most 6 MP")
            view = self.views[key]
            h, w = view["rgb"].shape[:2]
            box = item.get("roi", [0, 0, w, h])
            roi = rectangle(box, w, h, 8)
            valid = np.ones((h, w), bool)
            ignore = item.get("ignore", [])
            if not isinstance(ignore, list) or len(ignore) > 64:
                raise ValueError("Use up to 64 ignore rectangles")
            for region in ignore:
                valid[rectangle(region, w, h)] = False
            valid = valid[roi].copy()
            count += valid.size
            if count > 8000000:
                raise ValueError("Limit the combined measurement regions to 8 MP")
            if valid.sum() < 8:
                raise ValueError("Too few valid measurement pixels")
            selectors = item["match"]
            if isinstance(selectors, str):
                selectors = [selectors]
            for value in choices(selectors, 32, "piece patterns"):
                if not isinstance(value, str) or not value or len(value) > 96 or value[0] in "*?":
                    raise ValueError("Use local Astra names, e.g. Hair.* or Face.L.Eye.Iris")
            target = dict(
                id=item["id"],
                ref=key,
                match=selectors,
                roi=box,
                goal=item.get("goal", "contour"),
                role=item.get("role", "fit"),
                tolerance=number(item.get("tolerance", 2), 0, 200, "tolerance"),
                min_pixels=integer(item.get("min_pixels", 8), 2, valid.size, "min_pixels"),
            )
            if target["goal"] not in ("center", "contour") or target["role"] not in (
                "fit",
                "guard",
                "report",
            ):
                raise ValueError("Use center or contour, and fit, guard or report")
            source = item["source"]
            if isinstance(source, dict) and "mask" in source:
                self.masks[item["id"]], target["mask_sha256"] = annotated_mask(local, source, view, roi)
            elif isinstance(source, dict) and "polygon" in source:
                keys(source, ("polygon",), location="traced contour")
                mask = trace(seeds(source["polygon"], box, valid), valid.shape) & valid
                if mask.sum() < target["min_pixels"]:
                    raise ValueError("The traced contour is too small for this target")
                self.masks[item["id"]] = mask
            else:
                target["source"] = color_source(source, box, valid)
            self.valid[item["id"]] = valid
            self.targets.append(target)
        self.frames = {k: v["info"] for k, v in self.views.items()}
        if "frames" in config and config["frames"] != {k: fingerprint(v) for k, v in self.frames.items()}:
            raise ValueError("The guide was drawn on different reference images, crops or cameras")
        self.stamp = fingerprint([self.frames, config, self.targets])
        self.correction_id = None
        self.edited = []
        if corrections:
            data = read(corrections)
            keys(data, ("format", "stamp", "masks"), ("format", "stamp", "masks"), "corrections")
            if data["format"] != "astra-fit-masks-1" or data["stamp"] != self.stamp:
                raise ValueError("Corrections are stale. Check the source images, guide and cameras.")
            for name, runs in keys(data["masks"], self.valid, location="mask names").items():
                self.masks[name] = manual_runs(runs, self.valid[name].shape)
            self.correction_id = fingerprint(data)
            self.edited = sorted(data["masks"])

    def region(self, target):
        x, y, w, h = target["roi"]
        return np.s_[y : y + h, x : x + w]

    def evaluate(self, models, backend, *, labels=None):
        arrays = {}
        for i, t in enumerate(self.targets):
            name = t["id"]
            arrays[f"valid{i}"] = self.valid[name]
            arrays[f"model{i}"] = models[name]
            if labels and name in labels:
                arrays[f"locks{i}"] = labels[name]
                arrays[f"scale{i}"] = self.frames[t["ref"]]["camera"]["scale"]
            if name in self.masks:
                arrays[f"target{i}"] = self.masks[name]
            else:
                arrays[f"rgb{i}"] = self.views[t["ref"]]["rgb"][self.region(t)]
        reports, masks = backend.run(self.targets, arrays)
        for i, t in enumerate(self.targets):
            name = t["id"]
            mask = masks[f"target{i}"]
            if mask.shape != self.valid[name].shape or mask.dtype != np.bool_:
                raise ValueError("Invalid target mask")
            if name in self.masks and not np.array_equal(mask, self.masks[name] & self.valid[name]):
                raise ValueError("Target mask changed between candidates")
            self.masks[name] = mask
        return reports
