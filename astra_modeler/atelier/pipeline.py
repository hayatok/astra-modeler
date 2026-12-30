# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from a disposable background Blender, never as an in-place scene reset."""

from pathlib import Path

import bpy

from ..commands import save_as
from ..observe import dump, fresh
from ..spec import integer, read
from ..surface.stage import render
from . import audit, measure, stage
from .pose import expression, set_pose
from .settings import resolve

DEFAULT = ("front", "turn", "side", "back", "portrait")


def validate(args):
    if args.fit_hair and (not args.guide or not args.drawing or args.blend or args.study_face):
        raise ValueError("Use --fit-hair with a new design, --guide and --drawing")
    if args.blend and (args.style or args.style_strength is not None):
        raise ValueError("Use style controls on a new draft, not a saved scene")
    if args.style == "auto" and not (args.guide and args.drawing):
        raise ValueError("--style auto needs --guide and --drawing")
    if args.trace_brows and not args.trace_face:
        raise ValueError("Use --trace-brows with --trace-face")

    if (args.study_face or args.face_parts) and not (args.fit and args.guide):
        raise ValueError("Use --study-face and --face-parts with --guide and --fit")
    if args.face_parts and args.fit_outline:
        raise ValueError("Use --face-parts separately from body outline fitting")
    if args.study_face and (
        args.blend
        or args.glb
        or args.plan_hair
        or args.views
        or args.no_render
        or args.pins
        or args.hair_svg
        or args.expression
        or args.pose
        or args.against
        or args.require_pass
        or args.fit_outline
        or args.paint_svg
        or args.emblem_svg
        or (args.drawing and not args.trace_face and not args.fit_hair and args.style != "auto")
    ):
        raise ValueError("Use --study-face with a recipe, measurements and optional line sampling only")
    if args.trace_face and not (args.fit and args.drawing and args.guide):
        raise ValueError("Use --trace-face with --guide, --drawing and --fit")
    if args.plan_hair and (
        args.no_render
        or args.pins
        or args.views
        or args.glb
        or args.motion
        or args.expression
        or args.pose
        or (args.drawing and not args.trace_face and not args.fit_hair and args.style != "auto")
        or args.against
        or (args.blend and args.guide)
        or args.require_pass
        or args.shading != "cel"
    ):
        raise ValueError(
            "Use --plan-hair with an edited hair.blend, or with a recipe and optional fit. It produces no mesh."
        )
    integer(args.height, 192, 4096, "render height")
    integer(args.samples, 1, 256, "samples")
    if args.fit_outline and (args.blend or not args.drawing or args.plan_hair):
        raise ValueError("Use --fit-outline for a new model after hair planning with --guide and --drawing")
    if not args.emblem_svg and (args.mount or args.emblem_size is not None):
        raise ValueError("Supply --emblem-svg for --mount and --emblem-size")
    if args.blend and (args.recipe or args.fit or args.hair_svg or args.emblem_svg or args.paint_svg):
        raise ValueError("Choose a saved Atelier scene or build from a recipe")
    if (args.fit or args.drawing) and not args.guide:
        raise ValueError("Provide --guide for fit or drawing comparison")
    if args.pose_amount is not None and not args.pose:
        raise ValueError("Choose --pose before using --pose-amount")
    if args.drawing and (args.no_render or args.pose not in (None, "stand")):
        raise ValueError("Use a standing pose and enabled rendering for alignment")
    if not args.glb and (args.motion or args.shading != "cel"):
        raise ValueError("Select --glb for game options")
    views = args.views or DEFAULT
    if set(views) - stage.SHOTS.keys() or len(set(views)) != len(views):
        raise ValueError("Choose distinct views: " + ", ".join(stage.SHOTS))
    if args.against and args.no_render:
        raise ValueError("Enable rendering for a matched comparison")
    if args.views and args.no_render:
        raise ValueError("Choose views or --no-render")
    return [] if args.no_render else list(views)


def inputs(args):
    layout = measure.guide(read(args.guide)) if args.guide else None
    fitted = None
    if args.blend:
        return None, layout, fitted
    settings = resolve(read(args.recipe) if args.recipe else {})
    if args.paint_svg:
        from . import pigment

        settings = resolve({**settings, "paint": pigment.read(args.paint_svg)})
    if args.emblem_svg:
        from . import insignia

        previous = settings.get("emblem", {})
        settings["emblem"] = insignia.read(
            args.emblem_svg,
            args.mount or previous.get("sites", ["chest"]),
            previous.get("scale", 1) if args.emblem_size is None else args.emblem_size,
        )
    if layout:
        if args.trace_face:
            from .trace import augment

            layout, trace = augment(layout, args.drawing, brows=args.trace_brows)
        active = (
            measure.face_only(layout, args.face_parts) if args.study_face or args.face_parts else layout
        )
        settings, fitted = measure.solve(settings, active, apply=args.fit)
        if args.face_parts and not fitted["portrait"]["adjusted"]:
            raise ValueError("No usable marks for the requested portrait controls")
        if args.trace_face:
            fitted["portrait"]["tracing"] = trace
        layout = measure.registered(layout, fitted)
    if args.style == "auto":
        from .style import read_reference

        result = read_reference(args.drawing, layout)
        settings["style"].update(result["suggested"])
        fitted["portrait"]["style"] = result
    elif args.style:
        settings["style"]["preset"] = args.style
    if args.style_strength is not None:
        settings["style"]["strength"] = args.style_strength
    if args.fit_hair:
        from .hairfit import fit as fit_hair

        settings, report = fit_hair(settings, layout, args.drawing)
        fitted["portrait"]["hair"] = report
    return resolve(settings), layout, fitted


def select(context, args, settings):
    if args.blend:
        scene = context.scene
        info = audit.read_stage(scene)
        # Resolve renamed cameras by their stable shot property.
        info["cameras"] = {
            o["shot"]: o.name for o in scene.objects if o.type == "CAMERA" and o.get("shot") in stage.SHOTS
        }
        if not scene.camera or "aspect" not in scene.camera:
            scene.camera = next(
                (
                    o
                    for o in scene.objects
                    if o.type == "CAMERA" and "aspect" in o and o.get("shot") in stage.SHOTS
                ),
                None,
            )
        scene.cycles.samples = args.samples
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.use_border = False
        scene.render.use_sequencer = False
        scene.render.use_compositing = False
        scene.render.pixel_aspect_x = scene.render.pixel_aspect_y = 1.0
    else:
        if bpy.data.filepath or not bpy.app.background:
            raise ValueError("Start the CLI in a clean background Blender process")
        initial = context.scene
        scene, info = stage.make(context, settings, height=args.height, samples=args.samples)
        bpy.data.scenes.remove(initial)
        bpy.data.orphans_purge(do_recursive=True)
        stage.arrange(context, scene)
    arm, _ = audit.members(scene)
    if args.pose:
        set_pose(arm, args.pose, 1.0 if args.pose_amount is None else args.pose_amount)
    if args.expression:
        weights = {}
        for item in args.expression:
            name, _, value = item.partition("=")
            if name in weights or not value:
                raise ValueError("Supply each expression once as CHANNEL=AMOUNT")
            weights[name] = float(value)
        expression(arm, weights)
    context.view_layer.update()
    return scene, info


def run(context, args, out):
    from . import game, pick, review, sheets

    views = validate(args)
    settings, layout, fit = inputs(args)
    with fresh(out) as folder:
        if args.fit_hair:
            dump(folder / "hair-fit.json", fit["portrait"]["hair"])
        if args.style == "auto":
            dump(folder / "style.json", {**fit["portrait"]["style"], "applied": settings["style"]})
        if fit and "portrait" in fit and (not args.drawing or args.plan_hair or args.study_face):
            from .portrait import save_study

            save_study(folder, layout, fit)
            if args.study_face:
                dump(folder / "recipe.json", settings)
                dump(folder / "guide.json", layout)
                dump(folder / "fit.json", fit)
                study = fit["portrait"]
                return dict(
                    output=str(out),
                    generated_mesh=False,
                    guide="guide.json",
                    editor="face-guide.html",
                    recipe="recipe.json",
                    fit="fit.json",
                    trace="trace.json" if args.trace_face else None,
                    before_px=study["before"]["rms_px"],
                    proposal_px=study["proposal"]["rms_px"],
                    holdout_px=study["proposal"]["holdout_rms_px"],
                    adjusted=study["adjusted"],
                    sampled=len(layout["portrait"].get("sampled", [])),
                )
        if args.hair_svg:
            from . import groom

            settings, report = groom.apply(settings, args.hair_svg)
            dump(folder / "strand-edits.json", report)
        if args.plan_hair:
            from . import guides
            from .diagram import write

            if args.blend:
                settings = guides.read(context.scene)
            else:
                if bpy.data.filepath or not bpy.app.background:
                    raise ValueError("Use a clean Blender process to save a new hair drawing")
                initial = context.scene
                guides.make(context, settings)
                bpy.data.scenes.remove(initial)
                bpy.data.orphans_purge(do_recursive=True)
                save_as(folder / "hair.blend")
            plan = write(folder, settings, planning=True)
            if layout:
                dump(folder / "guide.json", layout)
                dump(folder / "fit.json", fit)
            return dict(
                output=str(Path(out)),
                plan_id=plan["plan_id"],
                counts=plan["counts"],
                design="index.html",
                sheet="hair.svg",
                editable_paths="strands.svg",
                plan="hair.json",
                handoff="handoff.json",
                guide_blend=None if args.blend else "hair.blend",
                fringe_option="fringe-option.json" if (folder / "fringe-option.json").exists() else None,
                generated_mesh=False,
                hair_fit="hair-fit.json" if args.fit_hair else None,
                outline_report="hair-distance.json" if (folder / "hair-distance.json").is_file() else None,
            )
        contour = None
        if args.fit_outline:
            from .outline import refine

            settings, contour = refine(settings, layout, args.drawing)
            dump(folder / "outline.json", contour)
        scene, info = select(context, args, settings)
        snapshot = pick.capture(scene)
        if args.blend and layout and args.drawing:
            if not snapshot["can_move"]:
                raise ValueError("Use a standing, aligned model or explicitly request --pose stand")
        report = audit.inspect(context)
        if args.require_pass and not report["passed"]:
            raise ValueError("Atelier integrity checks failed: " + ", ".join(report["errors"]))
        dump(folder / "audit.json", report)
        dump(folder / "recipe.json", info["settings"])
        dump(folder / "locks.json", info["locks"])
        if args.pins:
            selection, proposal = pick.propose(context, info, read(args.pins))
            dump(folder / "selection.json", selection)
            if proposal:
                dump(folder / "proposal.json", proposal)
        if layout:
            dump(folder / "guide.json", layout)
        if fit:
            dump(folder / "fit.json", fit)
        if not args.blend:
            save_as(folder / "model.blend")
        if views:
            missing = set(views) - info["cameras"].keys()
            if missing:
                raise ValueError("Missing cameras in source: " + ", ".join(sorted(missing)))
            render(scene, info, views, folder, args.height)
        comparison = None
        if args.drawing:
            comparison = sheets.compare(
                scene, args.drawing, layout, folder, info["settings"]["body"]["height"]
            )
            if "portrait" in comparison:
                from .portrait import save_study

                frozen = measure.frozen(layout, comparison)
                dump(folder / "guide.json", frozen)
                save_study(folder, frozen, fit, rendered=comparison["portrait"])
            dump(folder / "comparison.json", comparison)
        glb = None
        if args.glb:
            glb = game.export(scene, folder / "model.glb", shading=args.shading, motion=args.motion)
        review.publish(
            folder,
            info,
            views,
            report,
            comparison,
            glb,
            source=args.blend is not None,
            against=args.against,
            capture=snapshot,
            height=args.height,
            scene=scene,
        )
        result = dict(
            output=str(Path(out)),
            source_review=bool(args.blend),
            views=views,
            passed=report["passed"],
            errors=report["errors"],
            review=report["review"],
            mesh_count=report["meshes"],
            triangles=report["triangles"],
            bones=report["rig"]["bones"],
            handoff="handoff.json",
        )
        if comparison and "portrait" in comparison:
            result["impression"] = "impression.html"
        if args.style == "auto":
            result["style"] = "style.json"
        if args.against:
            result["revision"] = "revision.json"
        if fit and "before" in fit:
            result["fit"] = dict(
                applied=args.fit,
                before=fit["before"]["rms_per_1000"],
                proposal=fit["proposal"]["rms_per_1000"],
            )
        if fit and "portrait" in fit:
            r = fit["portrait"]
            result["portrait"] = dict(
                applied=r["applied"], before_px=r["before"]["rms_px"], proposal_px=r["proposal"]["rms_px"]
            )
        if args.pins:
            result["selected"] = [i["piece"] for i in selection["selected"]]
            result["proposed_layers"] = selection["new_layers"]
        if glb:
            result["game"] = glb
        if contour:
            result["outline"] = {"applied": contour["applied"], "report": "outline.json"}
        if comparison:
            result["iou"] = {k: v["iou"] for k, v in comparison["views"].items()}
    return result
