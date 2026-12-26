# SPDX-License-Identifier: GPL-3.0-or-later
"""Mesh-only orthographic observations, aligned comparisons and pixel caches."""

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from mathutils import Vector

from .images import BG, png, sheet
from .scene import DEFAULT_VIEWS, VIEWS, Snapshot, barycentric, unit

FORMAT = "astra-1"
PALETTE = np.array(
    [
        (70, 175, 210),
        (239, 145, 82),
        (123, 196, 141),
        (186, 146, 223),
        (240, 209, 119),
        (224, 116, 150),
        (100, 127, 202),
        (118, 215, 198),
    ]
)


@contextmanager
def fresh(path):
    dest = Path(path).expanduser().resolve()
    if dest.exists():
        raise FileExistsError(f"Choose a new output folder: {dest}")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix=".astra-", dir=dest.parent) as tmp:
        yield Path(tmp)
        if dest.exists():
            raise FileExistsError(dest)
        os.rename(tmp, dest)


def dump(path, info):
    Path(path).write_text(
        json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


def manifest(folder):
    data = json.loads((Path(folder) / "views.json").read_text(encoding="utf-8"))
    if data.get("format") != FORMAT or not data.get("frames") or set(data["frames"]) - VIEWS.keys():
        raise ValueError("Incompatible observation. Capture again.")
    return data


def raster(snap, f):
    """One primary ray through each pixel center, no display/GPU dependency."""
    n = f["size"]
    step = f["width"] / n
    eye = Vector(f["eye"])
    origin = Vector(f["center"]) + eye * f["distance"]
    row = [origin + Vector(f["right"]) * ((x + 0.5 - n / 2) * step) for x in range(n)]
    direction = -eye
    cast = snap.tree.ray_cast
    tri = np.full((n, n), -1, dtype=np.int32)
    depth = np.zeros((n, n), dtype=np.float32)
    for y in range(n):
        shift = Vector(f["up"]) * ((n / 2 - 0.5 - y) * step)
        for x, col in enumerate(row):
            _, _, index, d = cast(col + shift, direction)
            if index is not None:
                tri[y, x], depth[y, x] = index, d
    rgb = np.full((n, n, 3), BG, np.uint8)
    normal = np.zeros_like(rgb)
    y, x = np.nonzero(tri >= 0)
    axes = np.array([f["right"], f["up"], f["eye"]]).T
    key = unit(np.array([-0.48, 0.70, 0.54]))
    half = unit(key + [0.0, 0.0, 1.0])
    # Bound temporary arrays for large views.
    for start in range(0, len(y), 100000):
        i, j = y[start : start + 100000], x[start : start + 100000]
        indices = tri[i, j]
        w = barycentric(snap, f, j, i, depth[i, j], indices)
        normals = unit(np.einsum("ij,ijk->ik", w, snap.normals[indices])) @ axes
        normal[i, j] = ((normals + 1) * 127.5).round().clip(0, 255)
        # Matcap-like clay lighting. Reverse side faces receive a subdued cool tone.
        side = np.where(normals[:, 2:3] < 0.0, -1.0, 1.0)
        ns = normals * side
        diffuse = np.maximum((ns @ key) * 0.82 + 0.18, 0.0)
        rim = (1.0 - ns[:, 2].clip(0.0, 1.0)) ** 3
        spec = np.maximum(ns @ half, 0.0) ** 34
        light = 0.37 + 0.53 * diffuse + 0.14 * rim + 0.18 * spec + 0.06 * ns[:, 1]
        color = light[:, None] * [226.0, 235.0, 245.0]
        color += rim[:, None] * [8.0, 18.0, 27.0]
        color *= np.where(side > 0, 1.0, 0.81)
        rgb[i, j] = color.round().clip(0, 255)
    return rgb, normal, tri, depth


def observe(
    context,
    output,
    *,
    views=DEFAULT_VIEWS,
    size=384,
    geometry="evaluated",
    objects=None,
    padding=1.14,
    reference=None,
    layers=True,
):
    """Reference locks the camera rig, object filter, layers and geometry mode."""
    ref = manifest(reference) if reference else None
    if ref:
        geometry, objects, layers = ref["geometry"], ref["filter"], ref["layers"]
    with fresh(output) as folder:
        snap = Snapshot(context, geometry, objects)
        frames = ref["frames"] if ref else snap.frames(views, size, padding)
        info = dict(
            format=FORMAT,
            signature=snap.signature,
            geometry=geometry,
            filter=objects,
            frames=frames,
            layers=layers,
            warnings=snap.warnings,
            objects=[
                dict(
                    name=p.obj.name,
                    triangles=p.stop - p.start,
                    exact=p.exact,
                    color=PALETTE[i % len(PALETTE)].tolist(),
                )
                for i, p in enumerate(snap.parts)
            ],
        )
        tiles = []
        for view, f in frames.items():
            rgb, normal, tri, depth = raster(snap, f)
            png(folder / f"{view}.png", rgb)
            tiles.append((view, rgb))
            mask = tri >= 0
            delta = snap.points - f["center"]
            bounds = np.max(np.abs(delta @ np.array([f["right"], f["up"]]).T))
            behind = (delta @ np.asarray(f["eye"])).max() >= f["distance"]
            if (
                bounds > f["width"] / 2
                or behind
                or mask[0].any()
                or mask[-1].any()
                or mask[:, 0].any()
                or mask[:, -1].any()
                or not mask.any()
            ):
                info["warnings"].append(f"{view}: mesh at frame boundary or out of frame")
            if layers:
                parts = np.full_like(rgb, BG)
                parts[mask] = PALETTE[snap.part_ids[tri[mask]] % len(PALETTE)]
                png(folder / f"{view}.parts.png", parts)
                png(folder / f"{view}.normals.png", normal)
                png(folder / f"{view}.mask.png", np.repeat(mask[..., None], 3, axis=2) * np.uint8(255))
            np.savez_compressed(folder / f"{view}.npz", rgb=rgb, normal=normal, tri=tri, depth=depth)
        png(folder / "sheet.png", sheet(tiles, 2 if len(tiles) <= 4 else 3))
        dump(folder / "views.json", info)
    return info


def compare(before, after, output):
    with fresh(output) as folder:
        return write_comparison(before, after, folder)


def write_comparison(before, after, folder):
    left, right = manifest(before), manifest(after)
    for key in ("frames", "geometry", "filter"):
        if left[key] != right[key]:
            raise ValueError(f"Mismatched {key}. Use observe(..., reference=before).")
    report = dict(
        before=left["signature"],
        after=right["signature"],
        views={},
        warnings=left["warnings"] + right["warnings"],
    )
    tiles = []
    for name, frame in left["frames"].items():
        with (
            np.load(Path(before) / f"{name}.npz", allow_pickle=False) as a,
            np.load(Path(after) / f"{name}.npz", allow_pickle=False) as b,
        ):
            A, B = a["rgb"], b["rgb"]
            ma, mb = a["tri"] >= 0, b["tri"] >= 0
            common, union = ma & mb, ma | mb
            depth = np.abs(a["depth"] - b["depth"]) / frame["width"]
            norm = np.max(np.abs(a["normal"].astype(float) - b["normal"]), axis=2)
            signal = np.maximum(depth * 30.0, norm / 52.0).clip(0, 1)
            changed = common & ((depth > 1e-5) | (norm > 1))
            heat = (B.astype(float) * 0.27 + np.array([8.0, 11.0, 16.0])).clip(0, 255)
            strength = 0.35 + 0.65 * signal[changed, None]
            heat[changed] = (1.0 - strength) * heat[changed] + strength * [255, 190, 69]
            heat[ma & ~mb] = [255, 93, 114]
            heat[mb & ~ma] = [70, 235, 201]
            heat = heat.astype(np.uint8)
            png(folder / f"{name}.diff.png", heat)
            tiles.extend([(f"{name} / before", A), (f"{name} / after", B), (f"{name} / change", heat)])
            report["views"][name] = dict(
                silhouette_iou=float(common.sum() / max(int(union.sum()), 1)),
                added_pixels=int((mb & ~ma).sum()),
                removed_pixels=int((ma & ~mb).sum()),
                changed_surface_pixels=int(changed.sum()),
                max_depth_delta=float(depth[common].max(initial=0.0) * frame["width"]),
            )
    png(folder / "comparison.png", sheet(tiles, 3, 384))
    dump(folder / "comparison.json", report)
    return report
