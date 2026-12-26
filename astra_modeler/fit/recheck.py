# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen a stage in isolation. Check the actual evaluated meshes, ink and source recipe."""

import os
from contextlib import contextmanager

import bpy

from ..observe import dump, fresh
from ..spec import digest, fingerprint, read
from ..studio import session as studio
from ..studio import verify
from ..studio.records import local
from . import compare, outcome, progress, session, viewer
from .backend import Backend
from .guide import Guide


def ink_modifiers(scene):
    return [
        (o, m)
        for o in scene.objects
        if o.type == "MESH" and o.get("astra_piece")
        for m in o.modifiers
        if m.type == "SOLIDIFY"
        and m.name == "Astra • Ink"
        and m.show_viewport
        and m.use_flip_normals
        and not m.use_rim
    ]


def stage_info(context):
    scene = context.scene

    def matrix(value):
        return [round(float(v), 6) or 0.0 for row in value for v in row]

    rigs = []
    pose = []
    different = []
    count = 0
    for ob in sorted(scene.objects, key=lambda o: o.name):
        if ob.type == "ARMATURE":
            parents = {b.name: b.parent.name if b.parent else None for b in ob.data.bones}
            rigs.append(dict(count=len(parents), parents=fingerprint(parents)))
            pose.append(
                dict(
                    matrix=matrix(ob.matrix_world),
                    bones={b.name: matrix(b.matrix_basis) for b in ob.pose.bones},
                    controls={
                        k: round(float(v), 6)
                        for k, v in ob.items()
                        if isinstance(v, (int, float))
                        and k in {"Blink", "Bright", "Serious", "Worried", "Look.L", "Look.R"}
                    },
                )
            )
        if ob.type == "MESH":
            visible = ob.visible_get(view_layer=context.view_layer)
            count += int(visible)
            if visible == ob.hide_render or any(
                mod.show_viewport != mod.show_render for mod in ob.modifiers
            ):
                different.append(ob.get("astra_piece", ob.name))
    ink = ink_modifiers(scene)
    widths = {ob["astra_piece"]: round(mod.thickness, 8) for ob, mod in ink}
    return dict(
        scene=scene.name,
        frame=scene.frame_current,
        subframe=scene.frame_subframe,
        style=scene.get("style", "unknown"),
        layer=context.view_layer.name,
        pose=fingerprint(pose),
        rigs=rigs,
        visible_meshes=count,
        ink=dict(count=len(ink), widths=fingerprint(widths), weight=scene.get("astra_ink_weight")),
        render_differences=different,
    )


@contextmanager
def without_ink(context, mods):
    try:
        for _, m in mods:
            m.show_viewport = False
        context.view_layer.update()
        yield
    finally:
        for _, m in mods:
            m.show_viewport = True
        context.view_layer.update()


def validated_record(path, expected):
    data = read(local(path, "recheck.json"))
    if data.get("format") != "astra-fit-recheck-1" or data.get("id") != fingerprint(
        {k: v for k, v in data.items() if k != "id"}
    ):
        raise ValueError("Earlier recheck was changed")
    if data["reports"]["finished"] != expected["id"] or data["source"] != expected["source"]:
        raise ValueError("Earlier finished report was replaced")
    return data


def previous(folder, current):
    if not folder:
        return None, None, None, None
    detailed = (folder / "recheck.json").is_file()
    path = folder / "finished" if detailed else folder
    old = compare.baseline(path)
    if not old.get("stage"):
        raise ValueError("Use a previous finished stage, not an editable measurement")
    compare.compatible(old, current)
    if old["stage_frame"] != current["stage_frame"]:
        raise ValueError("Stage frames differ. Reopen at the same frame.")
    if not detailed:
        return path, old, None, None
    receipt = validated_record(folder, old)
    original = compare.baseline(folder / "recipe")
    if (
        original["id"] != receipt["reports"]["recipe"]
        or original["source"] != old["source"]
        or original["stage"]
    ):
        raise ValueError("Earlier recipe report was replaced")
    compare.compatible(original, current)
    return path, old, original, receipt["stage"]


def intended(row, study, recipe):
    """Use a proposal as evidence only when the opened source really is that variant."""
    if not study:
        return None, None, None
    original = compare.baseline(study)
    if original["stage"]:
        raise ValueError("The proposal input must be a recipe measurement")
    compare.compatible(original, recipe)
    matches = [c for c in original["candidates"] if c["recipe_id"] == fingerprint(row)]
    if len(matches) != 1:
        raise ValueError("No unique proposal matches this stage source")
    picked = matches[0]
    for target in recipe["targets"]:
        key = target["id"] + ".model.png"
        if picked["files"][key] != recipe["candidates"][0]["files"][key]:
            raise ValueError("The rebuilt candidate differs from the recorded projection")
    parents = picked.get("rig", {}).get("parents")
    rig = dict(count=len(parents), parents=fingerprint(parents)) if parents else None
    return original, picked, rig


def run(context, args, project, out):
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("Recheck a saved stage in an isolated Blender process")
    progress.publish(0.02, "Opening stage and checking the calibration")
    source = digest(bpy.data.filepath)
    saved, _ = verify.locate(context, args.name, args.stage)
    if not saved:
        raise ValueError("No finished Astra stage was found")
    row = studio.source(context, args.name)
    guide = Guide(project, args.guide, args.lock, args.corrections)
    backend = Backend(args.backend, os.environ.get("ASTRA_FIT_PYTHON"))
    with fresh(out) as root:
        with progress.interval(0.04, 0.34, "Recipe"):
            session.create(context, row, root / "recipe", guide, backend)
        recipe = compare.baseline(root / "recipe")
        study, chosen, expected = intended(row, args.study, recipe)
        context.window.scene = saved
        context.view_layer.update()
        info = stage_info(context)
        placement = fingerprint(
            [
                row.get("origin", [0, 0, 0]),
                row.get("rotate", [0, 0, 0]),
                row.get("scale", 1),
                row.get("outfit", {}).get("head_turn", [0, 0, 0]),
            ]
        )
        guide.audit_angles = True
        with progress.interval(0.34, 0.64, "Finish"):
            session.create(context, row, root / "finished", guide, backend, stage=saved.name)
        finished = compare.baseline(root / "finished")
        compare.compatible(recipe, finished)
        earlier, baseline, original, prior = previous(args.baseline, finished)
        if study and baseline and study["source"] != baseline["source"]:
            raise ValueError("The stage baseline and the proposal baseline must use the same recipe")
        modifiers = ink_modifiers(saved)
        if modifiers:
            with progress.interval(0.64, 0.93, "Ink off"), without_ink(context, modifiers):
                session.create(context, row, root / "without-ink", guide, backend, stage=saved.name)
            unlined = compare.baseline(root / "without-ink")
            compare.compatible(unlined, finished)
        else:
            unlined = finished
        progress.publish(0.94, "Checking rig, pose, outline and changes")
        if stage_info(context) != info or digest(bpy.data.filepath) != source:
            raise RuntimeError("Input stage changed during the measurement")
        info["source_transform"] = placement
        flags = outcome.context_flags(info, prior, expected)
        if baseline and not prior:
            flags.append("baseline_context_unknown")
        if baseline and baseline["backend"] != finished["backend"]:
            flags.append("backend_changed")
        if chosen and chosen["id"] != "base" and not chosen["eligible"]:
            flags.append("proposal_held")
        if recipe["candidates"][0]["blocked"]:
            flags.append("recipe_failed")

        def stats(data):
            return data["candidates"][0]["targets"] if data else None

        summary = outcome.evaluate(
            guide.targets,
            guide.limits,
            stats(recipe),
            stats(finished),
            stats(unlined),
            previous=stats(baseline),
            original=stats(original or study) if baseline else None,
        )
        reports = dict(
            recipe=recipe["id"],
            finished=finished["id"],
            without_ink=unlined["id"],
            baseline=baseline["id"] if baseline else None,
            original=original["id"] if original else None,
            study=study["id"] if study else None,
        )
        angles = outcome.compare_angles(
            finished["candidates"][0].get("off_axis", []),
            unlined["candidates"][0].get("off_axis", []),
            baseline["candidates"][0].get("off_axis", []) if baseline else [],
            guide.limits["visibility_loss"],
        )
        record = outcome.outcome(
            dict(
                format="astra-fit-recheck-1",
                source=fingerprint(row),
                file=source,
                stage=info,
                baseline_stage=prior,
                backend=backend.info,
                stamp=guide.stamp,
                reports=reports,
                against="stage" if baseline else "recipe",
                candidate=chosen["id"] if chosen else None,
                context_warnings=flags,
                angles=angles,
                targets=summary,
            )
        )
        dump(root / "recheck.json", record)
        pair = compare.pair(baseline or recipe, finished)
        pair["recheck"] = record
        pair["id"] = fingerprint(pair)
        dump(root / "pair.json", pair)
        viewer.write(root, pair, roots=[(earlier or root / "recipe") / "base", root / "finished/base"])
    return dict(
        id=record["id"],
        prediction=record["candidate"],
        status=record["status"],
        warnings=record["warnings"],
        angle_checks=[len(angles), sum(bool(a["issues"]) for a in angles)] if angles else [],
        report=str(out / "recheck.json"),
        review=str(out / "index.html"),
        finished=str(out / "finished"),
        backend=backend.info,
    )
