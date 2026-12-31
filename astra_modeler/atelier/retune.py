# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply a phoneme change to existing keys, leaving authored offsets, rig and clothes intact."""

import json

import numpy as np

from ..character.geometry import Frame
from ..commands import save_as
from ..observe import dump, fresh
from ..scene import array
from ..spec import InputError
from . import audit
from .brush import ATTRIBUTE
from .face import Face
from .geometry import Proportions
from .pack_edit import VOICE, _edits
from .preflight import register
from .stage import STAMP


def _face(cfg, controls):
    frame = Frame(cfg["palette"], cfg["quality"])
    Face(frame.child("Face"), {**cfg["face"], **controls}, style=cfg["style"]).draw(moving_only=True)
    return frame.pieces


def _movements(parts, label, start, end, neutral, space):
    for piece, p in start.items():
        q = end[piece]
        if p.points.shape != q.points.shape:
            raise ValueError(f"{label}: topology changed for {piece}. Generate a fresh draft.")
        if np.max(np.abs(p.points - q.points)) < 1.0e-8:
            continue
        obj = parts.get(piece)
        mesh = obj.data if obj else None
        keys = mesh.shape_keys if mesh else None
        shape = keys.key_blocks.get(label) if keys else None
        attr = mesh.attributes.get(ATTRIBUTE) if mesh else None
        if (
            not shape
            or not attr
            or attr.domain != "POINT"
            or mesh.users != 1
            or mesh.library
            or not keys.use_relative
            or shape.relative_key != keys.reference_key
            or len(shape.data) != len(p.points)
            or len(attr.data) != len(p.points)
            or not np.array_equal(array(attr.data, "vector", 3), neutral[piece].points.astype(np.float32))
        ):
            raise InputError(
                "retune_topology",
                f"{piece}: {label} needs matching original vertex order and an existing relative key. Use atelier for structural changes.",
                piece=piece,
                expression=label,
            )
        # Subtract two generated targets, never a target and the artist's current
        # Basis. This retains manual key adjustments even on the edited mouth.
        delta = space.world(q.points, "head") - space.world(p.points, "head")
        coords = array(shape.data, "co", 3)
        target = np.ascontiguousarray(coords + delta, dtype=np.float32)
        if not np.isfinite(target).all():
            raise ValueError(f"{label}: nonfinite target on {piece}")
        yield piece, shape, coords, target


def apply(context, registry, name, expressions):
    if context.mode != "OBJECT" or not expressions:
        raise ValueError("Select Object Mode and specify at least one mouth expression")
    scene = context.scene
    info = audit.read_stage(scene)
    arm, parts = audit.members(scene)
    if issues := audit.registered_issues(arm, parts, info):
        raise InputError("invalid_rig", "Repair the registered parts or drivers first", issues=issues)
    cfg = info["settings"]
    meta = info.get("extensions", {})
    channels = meta.get("expressions", {})
    for label, edits in expressions.items():
        if channels.get(label, {}).get("extension") != name:
            raise ValueError(f"{name}: choose an existing expression in this pack ({label})")
        if not edits or set(edits) - set(VOICE):
            raise ValueError("For a local mouth change choose " + ", ".join(VOICE))
    updated, recipe = registry.revise(cfg, name, expressions=expressions)
    pack = updated.pack(name)
    neutral = _face(cfg, {})
    space = Proportions(cfg["body"], cfg["sculpt"], cfg["outfit"]["sleeve"])
    operations, changed = [], {}
    original = registry.pack(name)["expressions"]
    for label in expressions:
        old = channels[label]["controls"]
        if original.get(label) != old:
            raise ValueError(f"{name}.{label}: controls in the saved scene do not match the pack")
        new = pack["expressions"][label]
        if old == new:
            continue
        start, end = _face(cfg, old), _face(cfg, new)
        ops = list(_movements(parts, label, start, end, neutral, space))
        if not ops or all(
            np.allclose(neutral[k].points, part.points, rtol=0, atol=1e-8) for k, part in end.items()
        ):
            raise ValueError(f"{label}: the edit would not move any vertices")
        changed[label] = dict(before=old, after=new, pieces=[op[0] for op in ops])
        operations.extend(ops)
        channels[label]["controls"] = new
    if not operations:
        raise ValueError("The requested mouth values are already applied")
    info["settings"] = recipe
    meta["requires"] = recipe["extensions"]
    previous = scene[STAMP]
    try:
        for _, key, _, target in operations:
            key.data.foreach_set("co", target.ravel())
            key.id_data.update_tag()
        scene[STAMP] = json.dumps(info, allow_nan=False)
        context.view_layer.update()
    except Exception:
        scene[STAMP] = previous
        for _, key, coords, _ in operations:
            key.data.foreach_set("co", coords.ravel())
            key.id_data.update_tag()
        context.view_layer.update()
        raise
    return updated, recipe, changed


def run(context, args):
    with fresh(args.output) as folder:
        registry = register(args.extension)
        old_refs = audit.read_stage(context.scene)["settings"].get("extensions", [])
        if len(old_refs) != len(registry.registered):
            registry.select({"extensions": old_refs})
            raise ValueError("Only supply the packs used in this model")
        updated, recipe, changed = apply(
            context, registry, args.pack, _edits(args.expression, "expressions")
        )
        refs = updated.save(recipe, folder / "extensions")
        # Background mode can preserve a disabled add-on's serialized draft as ID properties.
        draft = context.scene.get("astra_builder")
        if hasattr(draft, "get") and draft.get("saved"):
            stored = json.loads(draft["saved"])
            if stored.get("extensions") == old_refs:
                stored["extensions"] = refs
                draft["saved"] = json.dumps(stored, allow_nan=False)
                draft["pack_file"] = ""
        dump(folder / "recipe.json", recipe)
        dump(folder / "changes.json", changed)
        save_as(folder / "model.blend")
        if args.glb:
            from .game import export
            from .playback import write

            report = export(context.scene, folder / "model.glb", split_morphs=args.split_morphs)
            report["preview"] = write(folder / "model.glb")
            dump(folder / "export.json", report)
    return dict(
        output=str(args.output.resolve()),
        model="model.blend",
        extensions=refs,
        glb="model.glb" if args.glb else None,
        preview="model.html#mouth=" + next(iter(changed)) if args.glb else None,
        changed=changed,
        rebuilt=False,
        audit="not_run",
        visual="pending",
    )
