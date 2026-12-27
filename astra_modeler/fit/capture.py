# SPDX-License-Identifier: GPL-3.0-or-later
"""Orthographic first-surface ownership; no inverse inference from rendered colors."""

from fnmatch import fnmatchcase

import numpy as np

from ..images import png
from ..projection import Camera
from .proposal import IRISES, fringe


def project_view(world, camera):
    geom = world.scene
    if len(geom.names) > 0xFFFFFF:
        raise ValueError("Too many mesh objects in this scene")
    cam = Camera(**camera, distance=world.distance(camera["center"]))
    rgb, owner, _ = geom.render(cam)
    return cam, owner + 1, rgb


def iris_visibility(world, face, camera, labels, names, iris):
    """Use the calibrated view to distinguish an iris cut off by other objects from a small iris."""
    index = names.index(iris)
    mesh = world.scene.names[index - 1]
    x, y, z, w = camera.rect(world.surface(mesh).points)
    if x >= z or y >= w:
        return dict(bare=0, visible=0, ratio=None, blocked={})
    pixels = np.mgrid[x:z, y:w].reshape(2, -1).T
    hits, _ = camera.rays(face.tree, pixels=pixels)
    seen = pixels[(hits >= 0) & (face.owners(hits) == face.names.index(mesh))]
    ids = labels[seen[:, 1], seen[:, 0]]
    bare = len(ids)
    visible = int(np.count_nonzero(ids == index))
    return dict(
        bare=bare,
        visible=visible,
        ratio=visible / bare if bare else None,
        blocked=owners(ids[ids != index], names),
    )


def require_visibility(item, record, minimum):
    item["iris_visibility"] = record
    if record["ratio"] is None or record["ratio"] < minimum:
        item["issues"].append("iris_occluded")
        item["status"] = "unmeasurable"
        for key in ("iou", "center_px", "contour_px", "p95_px", "f1", "delta_px"):
            item[key] = None


def encode(values):
    return np.stack([values, values >> 8, values >> 16], axis=-1).astype(np.uint8)


def select(names, patterns):
    flags = np.zeros(len(names), bool)
    for pattern in patterns:
        found = [i for i, name in enumerate(names) if i and fnmatchcase(name, pattern)]
        if not found:
            raise ValueError("No visible mesh matches " + pattern)
        flags[found] = True
    return flags


def owners(ids, names):
    values, counts = np.unique(ids, return_counts=True)
    top = sorted(zip(counts.tolist(), values.tolist()), reverse=True)
    return {names[i] if i else "(background)": count for count, i in top[:8]}


def bw(path, mask):
    png(path, np.repeat((mask.astype(np.uint8) * 255)[:, :, None], 3, axis=2))


def difference(rgb, valid, mask, model):
    common = mask & model
    pixels = rgb.mean(axis=2, keepdims=True) * 0.54 + 55.0
    base = pixels * np.ones(3)
    base[~valid] = [38, 41, 54]
    base[common] = base[common] * 0.37 + np.array([100, 226, 188]) * 0.63
    base[mask & ~model] = [255, 178, 62]
    base[model & ~mask] = [84, 133, 255]
    return np.uint8(base)


def measure(world, row, guide, backend, folder, *, base, stage, pins=None):
    if stage:
        names = [""] + [world.all[n].get("astra_piece") or n for n in world.scene.names]
    else:
        names = [""] + [n.removeprefix(row["name"] + ".") for n in world.scene.names]
    if len(set(names)) != len(names) or any(not isinstance(n, str) for n in names):
        raise ValueError("Ambiguous piece names in this scene")
    models = {}
    crops = {}
    visibility = {}
    face = None
    labels = {}
    for ref, frame in guide.frames.items():
        cam, values, rgb = project_view(world, frame["camera"])
        png(folder / (ref + ".preview.png"), rgb)
        if base:
            png(folder / (ref + ".crop.png"), guide.views[ref]["rgb"])
        png(folder / (ref + ".ids.png"), encode(values))
        for t in guide.targets:
            if t["ref"] == ref:
                key = t["id"]
                crops[key] = values[guide.region(t)].copy()
                models[key] = select(names, t["match"])[crops[key]] & guide.valid[key]
                if (
                    (t["goal"] == "center" or getattr(guide, "shape", False) and guide.part == "eyes")
                    and len(t["match"]) == 1
                    and t["match"][0] in IRISES
                ):
                    if face is None:
                        face = world.group(
                            n for n, local in zip(world.scene.names, names[1:]) if local.startswith("Face.")
                        )
                    visibility[key] = iris_visibility(world, face, cam, values, names, t["match"][0])
                if (
                    (
                        getattr(guide, "flow", False)
                        or getattr(guide, "shape", False)
                        and guide.part == "hair"
                    )
                    and not getattr(guide, "depth", False)
                    and t["role"] == "fit"
                    and t["goal"] == "contour"
                ):
                    labels[key] = tip_labels(cam, t["roi"], guide.locks, crops[key], names, pins)
    stats = guide.evaluate(models, backend, labels=labels)
    for t in guide.targets:
        key = t["id"]
        owner, mask, model = crops[key], guide.masks[key], models[key]
        item = stats[key]
        for zone in item.get("defects", []):
            x, y = zone["at"]
            zone["visible_piece"] = names[owner[y, x]] or "(background)"
        if "flow" in item:
            item["flow"] = {guide.locks[int(k) - 1]: v for k, v in item["flow"].items()}
        if key in visibility:
            require_visibility(item, visibility[key], guide.limits["iris_visible"])
        item["outside_owners"] = owners(owner[model & ~mask], names)
        item["missing_owners"] = owners(owner[mask & ~model], names)
        if (
            not stage
            and guide.part == "hair"
            and t["role"] == "fit"
            and t["goal"] == "contour"
            and not item["issues"]
        ):
            item["fringe"] = fringe(row, guide, t, model, owner, names)
        rgb = guide.views[t["ref"]]["rgb"][guide.region(t)]
        valid = guide.valid[key]
        if base:
            bw(folder / (key + ".mask.png"), mask)
            bw(folder / (key + ".valid.png"), valid)
            png(folder / (key + ".ref.png"), rgb)
        bw(folder / (key + ".model.png"), model)
        png(folder / (key + ".diff.png"), difference(rgb, valid, mask, model))
    if (
        base
        and not stage
        and getattr(guide, "shape", False)
        and all(stats[t["id"]]["status"] == "measured" for t in guide.targets if t["role"] != "report")
    ):
        from .shape import Study

        guide.shape_study = Study(world, row, guide, models)
    return stats, names


def tip_labels(cam, roi, locks, owner, names, pins):
    """A tip control cannot translate its root. Track visible pixels near its projected tip."""
    # The last 15% is near rigid for the smoothstep tip displacement. Normal
    # constraints can use the distal quarter, where influence is still >84%
    # on a straight lock. Both are projected support estimates, not skin weights.
    result = np.zeros((2, *owner.shape), np.uint8)
    for i, lock in enumerate(locks):
        name = "Hair." + lock
        if name not in names:
            continue
        root, tip = cam.project([pins[name + ".Root"], pins[name + ".Tip"]])
        span = np.linalg.norm(tip - root)
        y, x = np.nonzero(owner == names.index(name))
        d = np.hypot(x + 0.5 + roi[0] - tip[0], y + 0.5 + roi[1] - tip[1])
        for layer, reach in zip(result, (0.15, 0.25)):
            radius = reach * span
            if radius >= 3:
                close = d <= radius
                layer[y[close], x[close]] = i + 1
    return result


# Directions outside the standard inspection grid. Skip any used by this guide.
AUDIT_ANGLES = ((-42, 22), (42, 22), (-55, -12), (55, -12), (-32, 41), (32, 41))


def off_axis(world, names, row, frames, size=512):
    """Measure occlusion on an immutable pose. Never feed these views into the search."""
    from ..character.geometry import rotation
    from ..projection import basis
    from ..studio.optics import axes

    meshes = dict(zip(names[1:], world.scene.names))
    eyes = [world.surface(meshes[key]).points.mean(axis=0) for key in IRISES if key in meshes]
    if not eyes:
        return []
    face = world.group(n for piece, n in meshes.items() if piece.startswith("Face."))
    center = np.mean(eyes, axis=0)
    _, span, base = axes(row, "front")
    calibrated = [basis(f["camera"]["view"])[2] for f in frames.values()]
    result = []
    for yaw, pitch in AUDIT_ANGLES:
        x, y, z = (base @ rotation([0, 0, yaw]) @ rotation([-pitch, 0, 0])).T
        if any(np.dot(-y, axis) >= np.cos(np.deg2rad(5)) for axis in calibrated):
            continue
        cam = Camera("front", center, size / span, size, size, world.distance(center))
        cam.axes = np.array([x, z, -y])
        for key, side in zip(IRISES, ("L", "R")):
            sample = dict(yaw=yaw, pitch=pitch, side=side, bare=0, visible=0, ratio=None, blocked={})
            result.append(sample)
            if key not in meshes:
                continue
            mesh = meshes[key]
            x0, y0, x1, y1 = cam.rect(world.surface(mesh).points)
            if x0 >= x1 or y0 >= y1:
                continue
            pixels = np.mgrid[x0:x1, y0:y1].reshape(2, -1).T
            hit, _ = cam.rays(face.tree, pixels=pixels)
            p = pixels[(hit >= 0) & (face.owners(hit) == face.names.index(mesh))]
            if not len(p):
                continue
            hit, _ = cam.rays(world.scene.tree, pixels=p)
            seen = np.where(hit >= 0, world.scene.owners(hit) + 1, 0)
            hidden = seen[seen != names.index(key)]
            visible = len(p) - len(hidden)
            sample.update(
                bare=len(p),
                visible=visible,
                ratio=round(visible / len(p), 6) if len(p) >= 24 else None,
                blocked=owners(hidden, names),
            )
    return result
