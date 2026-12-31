# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply a named finishing pass to the bind meshes without rebuilding a user's scene."""

import json
from copy import deepcopy

import numpy as np

from ..scene import array, local_vertices, transform
from ..spec import InputError
from . import audit, edits, strand
from .stage import STAMP


class Piece:
    def __init__(self, state, name, meta=None):
        obj = self.obj = state.parts[name]
        self.name = name
        self.design = strand.checked_design(obj, meta)
        self.matrix = state.arm.matrix_world.inverted() @ obj.matrix_world
        self.original = transform(local_vertices(obj.data), self.matrix)
        self.xyz = self.original.copy()
        self.state = state
        self.original_groups = None
        self.groups = None

    def weights(self):
        if self.groups is None:
            names = {
                group.index: group.name
                for group in self.obj.vertex_groups
                if group.name in self.state.deform
            }
            self.original_groups = tuple(
                {
                    names[w.group]: float(w.weight)
                    for w in vertex.groups
                    if w.group in names and w.weight > 0
                }
                for vertex in self.obj.data.vertices
            )
            self.groups = list(self.original_groups)
        return self.groups

    def changes(self):
        if not np.isfinite(self.xyz).all():
            raise ValueError("Nonfinite displacement on " + self.name)
        distances = np.linalg.norm(self.xyz - self.original, axis=1)
        weights = {}
        if self.groups is not None:
            for i, (before, after) in enumerate(zip(self.original_groups, self.groups)):
                if before is after or all(
                    abs(before.get(k, 0) - after.get(k, 0)) < 1e-7 for k in set(after) | set(before)
                ):
                    continue
                if (
                    not abs(sum(after.values()) - 1) < 1e-5
                    or len(after) > 4
                    or not set(after) <= self.state.deform
                ):
                    raise ValueError("Invalid skin weights on " + self.name)
                weights[i] = after
        moved = int(np.count_nonzero(distances > 1e-8))
        if not moved and not weights:
            return None
        if (
            self.obj.data.users != 1
            or self.obj.library
            or self.obj.data.library
            or not self.obj.is_editable
        ):
            raise ValueError(self.name + ": make the piece local and single-user before editing")
        delta = (self.xyz - self.original) @ np.asarray(self.matrix.inverted(), float)[:3, :3].T
        return (
            dict(vertices=moved, weights=len(weights), max_mm=round(float(distances.max() * 1000), 5)),
            delta,
            weights,
        )

    def set_groups(self, rows):
        obj = self.obj
        groups = {g.name: g for g in obj.vertex_groups if g.name in self.state.deform}
        for i, weights in rows.items():
            old = [obj.vertex_groups[w.group] for w in obj.data.vertices[i].groups]
            for group in old:
                if group.name in groups and group.name not in weights:
                    group.remove([i])
            for bone, value in weights.items():
                if bone not in groups:
                    groups[bone] = obj.vertex_groups.new(name=bone)
                groups[bone].add([i], float(value), "REPLACE")

    def commit(self, delta, weights, undo):
        mesh = self.obj.data
        if np.max(abs(delta)) > 1.0e-10:
            # Every relative key receives the same offset. Preserve all pre-existing deltas.
            blocks = [mesh.vertices]
            if mesh.shape_keys:
                blocks.extend(k.data for k in mesh.shape_keys.key_blocks)
            saved = [array(block, "co", 3) for block in blocks]

            def set_points(shift):
                for block, co in zip(blocks, saved):
                    block.foreach_set("co", np.ascontiguousarray(co + shift, dtype=np.float32).ravel())
                if mesh.shape_keys:
                    mesh.shape_keys.update_tag()
                mesh.update()

            undo.append(lambda: set_points(0))
            set_points(delta)
        if weights:
            names = set(self.obj.vertex_groups.keys())

            def restore():
                self.set_groups({i: self.original_groups[i] for i in weights})
                for group in tuple(self.obj.vertex_groups):
                    if group.name not in names:
                        self.obj.vertex_groups.remove(group)

            undo.append(restore)
            self.set_groups(weights)
            mesh.update()


class Buffer:
    def __init__(self, context, info):
        if context.mode != "OBJECT":
            raise ValueError("Use Object Mode to adjust Atelier parts")
        self.info = info
        self.arm, self.parts = audit.members(context.scene)
        self.deform = {b.name for b in self.arm.data.bones if b.use_deform}
        self.cache = {}
        self.context = context
        self.poses = {}
        self.carriers = {}
        self.table = None

    def get(self, name):
        if name not in self.parts:
            raise ValueError("Missing part: " + name)
        if name not in self.cache:
            meta = None
            if self.table and name.startswith("Hair."):
                meta = self.table.get(name.split(".")[1], {}).get("parts", {}).get(name)
            self.cache[name] = Piece(self, name, meta)
        return self.cache[name]


def run_pass(context, info, passes, *, preview=False):
    from .contour import refine
    from .dressing import fit
    from .shoulder import redistribute
    from .trim import groom

    state = Buffer(context, info)
    state.attachments = strand.attachments(info, previous=-len(passes))
    report = dict(
        format="astra-changes-1",
        preview=preview,
        passes=[],
        parts={},
        space="armature_bind_m",
        audit="not_run",
        visual="pending",
    )
    for plan in passes:
        # Starting a second pass on a saved file uses its current surface.
        # Replaying all passes during construction must use the same baseline.
        state.carriers.clear()
        supports = {row["source"] for row in plan["layers"]}
        state.bases = {name: p.xyz.copy() for name, p in state.cache.items() if name in supports}
        group = dict(id=plan["id"], hair=[], layers=[])
        for key, fun in (
            ("face", refine),
            ("body", refine),
            ("hair", groom),
            ("joints", redistribute),
            ("layers", fit),
        ):
            for i, rule in enumerate(plan.get(key, [])):
                try:
                    group.setdefault(key, []).append(fun(state, rule))
                except (ValueError, KeyError, IndexError) as exc:
                    raise InputError(
                        "invalid_adjustment", f"{plan['id']} {key}[{i}]: {exc}", group=key, index=i
                    ) from exc
        report["passes"].append(group)
    operations = []
    for name, part in state.cache.items():
        action = part.changes()
        if action is None:
            continue
        report["parts"][name], delta, weights = action
        operations.append((part, delta, weights))
        garment = info.get("extensions", {}).get("garments", {}).get(name)
        if weights and garment is not None:
            garment["bones"] = sorted(set(garment["bones"]).union(*weights.values()))
    report["moved_vertices"] = sum(item["vertices"] for item in report["parts"].values())
    report["reweighted_vertices"] = sum(item["weights"] for item in report["parts"].values())
    if not operations:
        report["note"] = "No matching vertices changed"
    if preview:
        return report
    if state.table:
        info["strand_index"] = state.table
    scene = context.scene
    previous = scene[STAMP]
    draft = scene.get("astra_builder")
    stored = draft.get("saved") if hasattr(draft, "get") else None
    updated = None
    if stored:
        old = json.loads(stored)
        if old.get("name") == info["settings"]["name"]:
            old["adjustments"] = info["settings"]["adjustments"]
            updated = json.dumps(old, allow_nan=False)
    metadata = json.dumps(info, allow_nan=False)
    undo = []
    try:
        for part, delta, weights in operations:
            part.commit(delta, weights, undo)
        scene[STAMP] = metadata
        if updated:
            draft["saved"] = updated
        context.view_layer.update()
    except Exception:
        scene[STAMP] = previous
        if updated:
            draft["saved"] = stored
        for restore in reversed(undo):
            restore()
        context.view_layer.update()
        raise
    return report


def apply(context, plan, *, preview=False):
    if type(preview) is not bool:
        raise ValueError("preview must be boolean")
    info = deepcopy(audit.read_stage(context.scene))
    cfg = info["settings"]
    cfg["adjustments"] = edits.sequence([*cfg.get("adjustments", []), plan])
    return run_pass(context, info, cfg["adjustments"][-1:], preview=preview)


def run(context, args):
    from ..commands import save_as
    from ..observe import dump, fresh
    from ..spec import read
    from .preflight import register

    with fresh(args.output) as folder:
        result = dict(output=str(args.output.resolve()), rebuilt=False)
        if args.sections is not None:
            data = strand.snapshot(context, args.sections or None, posed=args.posed)
            dump(folder / "sections.json", data)
            return dict(**result, sections="sections.json", locks=list(data["locks"]), posed=args.posed)
        scene = context.scene
        cfg = audit.read_stage(scene)["settings"]
        packs = register(args.extension)
        if args.extension:
            chosen = packs.select(cfg)
            if len(chosen) != len(packs.registered):
                raise ValueError("Only supply the packs used in this model")
        plan = read(args.edits)
        report = apply(context, plan, preview=args.preview)
        dump(folder / "edits.json", plan)
        dump(folder / "changes.json", report)
        result.update(
            preview=args.preview,
            changes="changes.json",
            pieces=len(report["parts"]),
            moved=report["moved_vertices"],
            reweighted=report["reweighted_vertices"],
            audit="not_run",
            visual="pending",
        )
        if not args.preview:
            recipe = audit.read_stage(scene)["settings"]
            dump(folder / "recipe.json", recipe)
            if args.extension:
                result["extensions"] = packs.save(recipe, folder / "extensions")
            elif recipe.get("extensions"):
                result["required_for_rebuild"] = recipe["extensions"]
            save_as(folder / "model.blend")
            result["model"] = "model.blend"
            if args.glb:
                from .game import export
                from .playback import write

                data = export(scene, folder / "model.glb", split_morphs=args.split_morphs)
                data["preview"] = write(folder / "model.glb")
                dump(folder / "export.json", data)
                result["game"] = data
        return result
