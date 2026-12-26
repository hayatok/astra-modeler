# SPDX-License-Identifier: GPL-3.0-or-later
"""Reversible branches. Every alternative starts with the same verified scene."""

import copy
import hashlib
import json
from pathlib import Path

import numpy as np

from .diagnostics import evaluate
from .images import png
from .landmarks import write_landmarks
from .motion import Changes, execute
from .observe import dump, fresh
from .panels import board, fit_rgb
from .projection import Camera, World
from .registration import align
from .review import locked_cameras, view_label
from .spec import Project, fingerprint, identifier, integer, keys, number, read, unique


def signature(world):
    """Stable across transaction restores. Includes material previews and topology."""
    h = hashlib.sha256()

    def add(array):
        b = np.ascontiguousarray(array)
        h.update(str((b.shape, b.dtype.str)).encode() + b"\0")
        h.update(memoryview(b).cast("B"))

    for item in world.scene.items:
        h.update(item.name.encode() + b"\0")
        o = world.all[item.name]
        add(np.array(o.matrix_world, dtype=np.float32))
        add(item.points.astype(np.float32))
        add(item.tris)
        if item.normals is not None:
            add(item.normals)
        if item.colors is not None:
            add(item.colors)
        h.update(json.dumps([s.name for s in o.material_slots]).encode())
        # Blender 5 can start with a node tree even for a newly created material.
        # Preserve invalidation by viewport properties independently of the node preview.
        for slot in o.material_slots:
            mat = slot.material
            if mat:
                add(np.array([*mat.diffuse_color, mat.metallic, mat.roughness], dtype=np.float32))
    return h.hexdigest()


def _character_state(context):
    from .character.construct import KEY

    return fingerprint(
        {
            g.name: g[KEY]
            for g in context.scene.collection.children_recursive
            if KEY in g and isinstance(g[KEY], str)
        }
    )


def _recipe(row, root):
    rec = copy.deepcopy(row)
    del rec["id"]
    for step in rec.get("steps", []):
        if "pick" in step:
            pick = step["pick"]
            pick["source"] = str((Path(root) / pick["source"]).resolve())
    return rec


def _cameras(config, baseline, size):
    """Associate framing warnings and isolation with the part in each detail view."""
    if not isinstance(config.get("context", True), bool):
        raise ValueError("context must be true or false")
    if "frames" in config:
        if set(config) & {"views", "padding", "size"}:
            raise ValueError("Use explicit frames or views with automatic framing")
        data = config["frames"]
        if not isinstance(data, list) or not 1 <= len(data) <= 8:
            raise ValueError("Choose one to eight viewing directions")
        required = ("view", "center", "scale", "width", "height", "distance")
        frames = []
        for item in data:
            keys(item, (*required, "focus", "context"), required, "frame")
            if not isinstance(item.get("context", True), bool):
                raise ValueError("Frame context must be true or false")
            camera = Camera(**{k: item[k] for k in required})
            if camera.width != camera.height:
                raise ValueError("Use square cameras for variant sheets")
            frames.append((camera, {k: item[k] for k in ("focus", "context") if k in item}))
        return frames
    views = config.get("views", ["front", "iso", "right"])
    if not isinstance(views, list) or not 1 <= len(views) <= 8:
        raise ValueError("Choose one to eight viewing directions")
    pts = (
        baseline.group(baseline.resolve(config["focus"])).points
        if "focus" in config
        else baseline.scene.points
    )
    padding = number(config.get("padding", 1.24), 1.0, 10.0)
    return [(cam, {}) for cam in locked_cameras(pts, views, size, padding, baseline.span * 2)]


def _snap(world, folder, config, record, frames, locked):
    label = record["id"]
    dest = folder / label
    dest.mkdir()
    record["signature"] = signature(world)
    groups = {}
    tiles = []
    record["images"] = []
    record["warnings"] = []
    for i, (camera, options) in enumerate(frames):
        focus = options.get("focus", config.get("focus"))
        group = world.scene
        if focus is not None:
            names = tuple(world.resolve(focus))
            if names not in groups:
                groups[names] = world.group(names)
            group = groups[names]
        context = options.get("context", config.get("context", True))
        view_source = world.scene if context else group
        projected = camera.project(group.points)
        if np.any(projected < 0) or np.any(projected > [camera.width, camera.height]):
            record["warnings"].append(
                {"view": i + 1, "reason": "Part outside shared frame. Increase padding."}
            )
        image = view_source.render(camera, style=config.get("style", "paint"))[0]
        if np.all(image == [247, 248, 250]):
            record["warnings"].append({"view": i + 1, "reason": "Empty view"})
        path = dest / f"view-{i + 1}.png"
        png(path, image)
        record["images"].append(path.relative_to(folder).as_posix())
        name = label + " / " + view_label(camera.view)
        if not context:
            name += " solo"
        tiles.append((name, fit_rgb(image, 400, 400)))
    if config.get("checks", True):
        record["checks"] = evaluate(world)
    if config.get("align"):
        ids = config["align"] if isinstance(config["align"], list) else None
        record["references"] = align(world, folder=dest, ids=ids, locked=locked)
        record["landmarks_3d"] = write_landmarks(record["references"], dest)
    dump(dest / "record.json", record)
    return tiles


def preview(context, project, config, root, output):
    keys(
        config,
        (
            "variants",
            "focus",
            "views",
            "frames",
            "size",
            "padding",
            "context",
            "style",
            "align",
            "checks",
            "label",
        ),
        ("variants",),
        "variants",
    )
    rows = config["variants"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 8:
        raise ValueError("Provide one to eight candidates")
    unique([{"id": "original"}, *rows])
    n = integer(config.get("size", 320), 96, 1024, "size")
    original_state = _character_state(context)
    with fresh(output) as folder:
        baseline = World(context, project)
        frames = _cameras(config, baseline, n)
        original = dict(id="original", recipe=None)
        tiles = _snap(baseline, folder, config, original, frames, None)
        locked = original.get("references", {})
        results = [original]
        del baseline
        for row in rows:
            spec = _recipe(row, root)
            with Changes(context) as txn:
                changes = execute(context, txn, project, spec, root)
                result = dict(id=row["id"], recipe=spec, changes=changes)
                tiles.extend(_snap(World(context, project), folder, config, result, frames, locked))
                results.append(result)
        if (
            signature(World(context, project)) != original["signature"]
            or _character_state(context) != original_state
        ):
            raise RuntimeError("The scene changed while previewing. Do not choose from these results.")
        cols = len(frames)
        if len(results) <= 5 and cols <= 5:
            tiles = [tiles[j * cols + i] for i in range(cols) for j in range(len(results))]
            cols = len(results)
        png(folder / "variants.png", board(tiles, cols, min(n, 400)))
        manifest = dict(
            format="astra-variants-1",
            frames=[{**c.record(), **options} for c, options in frames],
            project=project.data,
            candidates=results,
            character_state=original_state,
        )
        manifest["fingerprint"] = fingerprint(manifest)
        dump(folder / "variants.json", manifest)
    return manifest


def choose(context, source, key, txn):
    """Re-execute just one branch. A mismatch rolls the transaction back."""
    folder = Path(source)
    data = read(folder / "variants.json")
    if data.get("format") != "astra-variants-1" or data.pop("fingerprint", None) != fingerprint(data):
        raise ValueError("Modified or incompatible variants. Preview again.")
    project = Project(data["project"], folder)
    if "character_state" in data and data["character_state"] != _character_state(context):
        raise ValueError("Stale variants: character controls changed. Preview again.")
    current = signature(World(context, project))
    if current != data["candidates"][0]["signature"]:
        raise ValueError("Stale variants: scene changed. Preview again.")
    item = next((r for r in data["candidates"] if r["id"] == identifier(key)), None)
    if not item:
        raise ValueError(f"No variant named {key}")
    changes = (
        execute(context, txn, project, item["recipe"], folder)
        if item["recipe"]
        else dict(steps=[], created=[])
    )
    result = signature(World(context, project))
    if result != item["signature"]:
        raise ValueError("Replayed geometry differs from preview. Restoring original.")
    return dict(choice=key, before=current, after=result, changes=changes)


def edit_report(context, project, recipe, root, folder, txn, verify=False):
    changes = execute(context, txn, project, recipe, root)
    world = World(context, project)
    report = dict(changes=changes, signature=signature(world), checks=evaluate(world))
    if verify and not report["checks"]:
        raise ValueError("--require-pass needs at least one project check")
    if verify and any(v["status"] != "pass" for v in report["checks"].values()):
        raise ValueError("One or more required checks failed or were inconclusive. Original retained.")
    dump(folder / "result.json", report)
    return report
