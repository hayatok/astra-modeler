# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit runner shared by the CLI and Blender. Mutate only disposable construction scenes."""

import json
import os
from uuid import uuid4

import bpy

from ..character.construct import construct
from ..character.templates import project
from ..motion import Changes
from ..observe import dump, fresh
from ..projection import World
from ..spec import Project, digest, fingerprint, integer, read
from ..studio import options, session, verify
from . import capture, decision, progress, proposal, scope
from .backend import Backend
from .guide import Guide

EXTRA = ((-45, 35), (45, 35))
DEPTH_EXTRA = EXTRA + tuple(
    (side * yaw, pitch) for yaw, pitch in ((70, 0), (18, -15), (40, -20), (65, 20)) for side in (-1, 1)
)


def build(context, choice, folder, guide, backend, stage, *, preserve=None):
    extra = {}

    def inspect_layout(frame, spec):
        # Reuse the generated frame and the actual rig planner. No armature datablocks are created.
        from ..surface.skeleton import Skeleton

        info = dict(preserve=preserve)
        try:
            skeleton = Skeleton(frame, spec)
            info["parents"] = {k: b["parent"] for k, b in skeleton.bones.items()}
        except ValueError as exc:
            info["error"] = str(exc)
        extra["rig"] = info

    recipe = choice["row"]
    folder.mkdir()
    dump(folder / "recipe.json", dict(character=[recipe]))
    base = choice["id"] == "base"
    if stage:
        world = World(context, paint=True)
        stats, names = capture.measure(world, recipe, guide, backend, folder, base=True, stage=True)
        if getattr(guide, "audit_angles", False):
            extra["off_axis"] = capture.off_axis(world, names, recipe, guide.frames)
        inspection = None
    else:
        with session.temporary(context):
            row = {**recipe, "name": "F" + uuid4().hex[:7]}
            with Changes(context) as txn:
                _, records = construct(
                    context, txn, [row], inspect_layout=inspect_layout if preserve is not None else None
                )
                txn.commit()
            world = World(context, Project(project(row)), paint=True)
            angles = DEPTH_EXTRA if getattr(guide, "depth", False) else EXTRA
            inspection = session.inspect(context, row, records[0]["pins"], extra_angles=angles, world=world)
            if inspection["failures"]:
                inspection["failures"] = json.loads(
                    json.dumps(inspection["failures"], allow_nan=False).replace(
                        row["name"] + ".", recipe["name"] + "."
                    )
                )
            stats, names = capture.measure(
                world, row, guide, backend, folder, base=base, stage=False, pins=records[0]["pins"]
            )
        dump(folder / "inspection.json", inspection)
    dump(folder / "pieces.json", names)
    issues = decision.blocked(guide, stats, inspection)
    return dict(
        id=choice["id"],
        recipe_id=fingerprint(recipe),
        patch=choice["patch"],
        targets=stats,
        visibility=inspection["visibility"] if inspection else [],
        checks=inspection["checks"] if inspection else None,
        blocked=issues,
        eligible=False,
        reasons=[],
        files={p.name: digest(p) for p in sorted(folder.iterdir())},
        **extra,
    )


def steps(context, row, folder, guide, backend, stage, plan, suggest, rounds, allow_rig_change):
    shape_mode = getattr(guide, "shape", False)
    preserve = None
    if row.get("part") == "figure" and (plan is not None or suggest):
        preserve = not allow_rig_change
    limit = (
        len(plan["candidates"])
        if plan is not None and isinstance(plan, dict) and isinstance(plan.get("candidates"), list)
        else (rounds * (5 if shape_mode or getattr(guide, "flow", False) else 3) if suggest else 0)
    )
    progress.publish(0.08, "Measuring " + ("finished stage" if stage else "base model"))
    base_choice = dict(id="base", row=row, patch={})
    base = build(context, base_choice, folder / "base", guide, backend, stage, preserve=preserve)
    items = [base]
    parent = base
    current = row
    seen = {base["recipe_id"]}
    if plan is None and not suggest:
        return items, "measurement_only"

    def measure(choices):
        tested = []
        for choice in choices:
            scope.validate_patch(choice["patch"], getattr(guide, "selected_locks", None))
            progress.publish(0.08 + 0.80 * len(items) / (limit + 1), "Building and testing " + choice["id"])
            item = build(context, choice, folder / choice["id"], guide, backend, None, preserve=preserve)
            decision.evaluate(guide, base, parent, item)
            if shape_mode:
                item["changes"] = guide.shape_study.changes(row, choice["row"])
            items.append(item)
            tested.append((item, choice["row"]))
        return tested

    def unseen(edits):
        choices = []
        for edit in edits:
            candidate = options.proposed(row, guide.part, edit["patch"])
            key = fingerprint(candidate)
            if key not in seen:
                choices.append(dict(row=candidate, **edit))
                seen.add(key)
        return choices

    if plan is not None:
        measure(options.choices(row, guide.part, plan)[1:])
        return items, "plan_evaluated"
    for iteration in range(1, rounds + 1):
        if shape_mode:
            from .shape import alternatives, patch

            if parent["blocked"]:
                return items, "base_blocked"
            begin = 0.08 + 0.80 * (len(items) - 1) / (limit + 1)
            with progress.interval(begin, begin + 0.80 / (limit + 1), f"Shape {iteration}/{rounds}"):
                solved, details, issue = guide.shape_study.solve(current, backend, guide, parent)
            parent["shape"] = details
            if issue:
                return items, issue
            variables, step = solved

            edit = patch(current, variables, step, parent["patch"])
            edits = [dict(id=f"r{iteration}-full", patch=edit)]
            if not edits[0]["patch"]:
                return items, "no_shape_response"
        else:
            edits, issue = proposal.candidates(current, guide, parent, iteration)
        if issue:
            return items, issue
        tested = measure(unseen(edits))
        if not tested:
            return items, "repeated_recipe"
        accepted = [(item, recipe) for item, recipe in tested if item["eligible"]]
        # At most two admissible edits per round, as Studio accepts six alternatives.
        if shape_mode:
            accepted.extend(
                alternatives(
                    current, guide, parent, iteration, solved, tested, lambda edits: measure(unseen(edits))
                )
            )
        elif not accepted and preserve and any("rig_hierarchy_changed" in t["reasons"] for t, _ in tested):
            edits, _ = proposal.candidates(current, guide, parent, iteration, quarter=True)
            accepted = [(t, recipe) for t, recipe in measure(unseen(edits)) if t["eligible"]]
        if not accepted and getattr(guide, "flow", False):
            edits = proposal.individual_steps(current, guide, parent, iteration)
            accepted = [(t, recipe) for t, recipe in measure(unseen(edits)) if t["eligible"]]
        if not accepted:
            return items, "no_eligible_step"
        parent, current = max(accepted, key=lambda pair: pair[0]["comparisons"][-1]["mean_gain_units"])
    return items, "round_limit"


def create(
    context,
    row,
    out,
    guide,
    backend,
    *,
    stage=None,
    plan=None,
    suggest=False,
    rounds=1,
    allow_rig_change=False,
):
    from .viewer import write

    integer(rounds, 1, 3, "rounds")
    if backend.info["name"] == "builtin" and any(
        t["id"] not in guide.masks and {"grabcut", "hsv"}.intersection(t.get("source", {}))
        for t in guide.targets
    ):
        raise ValueError(
            "HSV and GrabCut require the opencv backend or a corrected mask for each such target"
        )
    if not suggest and rounds != 1 or suggest and plan is not None:
        raise ValueError("Use --rounds with --suggest only. Give a plan or request suggestions.")
    if allow_rig_change and not suggest and plan is None:
        raise ValueError("Use --allow-rig-change only for proposal or plan studies")
    if backend.stability:
        if not suggest and plan is None:
            raise ValueError("Use --stability with --plan or --suggest")
    if stage and (plan is not None or suggest):
        raise ValueError("A saved stage can only be measured. Use an editable recipe to try changes.")
    if getattr(guide, "depth", False):
        from .depth import configure

        if not suggest or not guide.shape or backend.info["name"] != "opencv" or stage:
            raise ValueError("Depth fitting requires --backend opencv --suggest on an editable character")
        configure(row, guide)
    elif suggest and guide.part not in ("hair", "eyes"):
        raise ValueError("Use a Studio plan for parts other than hair or eyes")
    if (plan is not None or suggest) and all(t["role"] != "fit" for t in guide.targets):
        raise ValueError("At least one fit target must participate in selection")
    with fresh(out) as folder:
        items, stop = steps(
            context, row, folder, guide, backend, stage, plan, suggest, rounds, allow_rig_change
        )
        progress.publish(0.91, "Checking eligible changes")
        report = dict(
            format="astra-fit-report-1",
            part=guide.part,
            source=fingerprint(row),
            stage=stage,
            stage_frame=context.scene.frame_current if stage else None,
            backend=backend.info,
            blender=bpy.app.version_string,
            mode="suggest" if suggest else "plan" if plan is not None else "measure",
            guide=guide.config,
            stamp=guide.stamp,
            corrections=guide.correction_id,
            edited=guide.edited,
            frames=guide.frames,
            limits=guide.limits,
            targets=guide.targets,
            candidates=items,
            stop=stop,
        )
        if getattr(guide, "selected_locks", None) is not None:
            report["selected_locks"] = guide.selected_locks
        if getattr(guide, "flow", False):
            report["solver"] = "contour_flow"
        if getattr(guide, "shape", False):
            report["solver"] = "shape"
        if getattr(guide, "depth", False):
            report["solver"] = "depth"
            report["depth"] = guide.depth_info
        if backend.stability:
            report["stability_px"] = 1
        report["id"] = fingerprint(report)
        dump(folder / "fit.json", report)
        selection = decision.plan(report)
        if selection:
            # Exercise the same schema and source checks the Studio consumer will use.
            options.choices(row, guide.part, selection)
            dump(folder / "plan.json", selection)
        progress.publish(0.96, "Writing offline comparison")
        write(folder, report)
    return dict(
        review=str(out / "index.html"),
        report=str(out / "fit.json"),
        id=report["id"],
        plan=str(out / "plan.json") if selection else None,
        backend=backend.info,
        stop=stop,
        blocked=items[0]["blocked"],
        eligible=[c["id"] for c in items if c["eligible"]],
    )


def run(context, args, project, out):
    if bool(args.recipe) == bool(args.blend) or args.recipe and args.stage:
        raise ValueError("Choose a .blend or a --recipe. Saved stages need a .blend.")
    progress.publish(0.03, "Checking references")
    guide = scope.configure(
        Guide(project, args.guide, args.lock, args.corrections), getattr(args, "locks", None)
    )
    guide.flow = getattr(args, "flow", False)
    guide.depth = getattr(args, "depth", False)
    guide.shape = getattr(args, "shape", False) or guide.depth
    if (
        args.suggest
        and not guide.shape
        and any(k not in ("spacing", "eye_height", "gaze") for k in guide.adjust)
    ):
        raise ValueError("Use --shape to adjust an eye contour")
    if guide.shape:
        if guide.flow or args.backend != "opencv" or not args.suggest or args.stage:
            raise ValueError("Shape fitting requires --backend opencv --suggest on an editable character")
        from .shape import controls

        if not guide.depth:
            controls(guide)
    if guide.flow and (guide.part != "hair" or args.backend != "opencv" or not args.suggest or args.stage):
        raise ValueError(
            "Contour flow requires a hair guide with --backend opencv --suggest on an editable character"
        )
    backend = Backend(args.backend, os.environ.get("ASTRA_FIT_PYTHON"), stability=args.stability)
    if args.recipe:
        row = options.single(read(args.recipe))
    else:
        saved, _ = verify.locate(context, args.name, args.stage)
        row = session.source(context, args.name)
        if args.stage:
            context.window.scene = saved
    return create(
        context,
        row,
        out,
        guide,
        backend,
        stage=args.stage,
        plan=read(args.plan) if args.plan else None,
        suggest=args.suggest,
        rounds=args.rounds,
        allow_rig_change=args.allow_rig_change,
    )
