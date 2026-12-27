# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared CLI entry points. Parsing runs under system Python as well as Blender."""

import json
from pathlib import Path


def _view_arg(value):
    if value.startswith("{"):
        return json.loads(value)
    if "," in value:
        a, b = value.split(",", 1)
        return {"yaw": float(a), "pitch": float(b)}
    return value


def _project(p, required=False):
    p.add_argument("--project", type=Path, required=required, help="Local Astra project JSON")


def _output(p):
    p.add_argument("-o", "--output", type=Path, required=True, help="New output directory")


def _save(p):
    p.add_argument("--save", type=Path, help="New .blend path. Default: leave the source unchanged")


def _source(p, optional=False):
    if optional:
        p.add_argument(
            "blend", type=Path, nargs="?", help="Local .blend. Omit for preflight or new construction"
        )
    else:
        p.add_argument("blend", type=Path, help="Local source .blend (read only)")


def _decisions(p):
    p.add_argument(
        "--reference",
        action="append",
        type=Path,
        default=[],
        help="Original PNG to compare for identity (up to two). Never sent for the appeal questions.",
    )
    p.add_argument(
        "--live", action="store_true", help="Send selected images to OpenAI Decisions. Uses API credit."
    )
    p.add_argument("--env-file", type=Path, help="Read OPENAI_API_KEY only from this file, never source it")
    p.add_argument("--max-calls", type=int, default=8, help="Hard request limit")
    p.add_argument("--threshold", type=float, default=0.55, help="Minimum confidence in both orders")


def add_commands(commands):
    proof = commands.add_parser(
        "verify", help="Reopen a saved .blend and inspect the actual meshes and presentation"
    )
    _source(proof)
    _output(proof)
    proof.add_argument("--name")
    proof.add_argument(
        "--study", type=Path, help="Compare neutral renders with the selected study candidate"
    )
    proof.add_argument("--id", default="base")
    proof.add_argument("--stage", help="Specific saved stage name, when several stages exist")
    proof.add_argument("--views", nargs="+")
    proof.add_argument("--frames", type=int, nargs="+", help="Check saved motion at these frames")
    proof.add_argument(
        "--expressions",
        choices=("Blink", "Bright", "Worried", "Serious", "Look.L", "Look.R"),
        nargs="+",
        help="Exercise a saved static rig",
    )
    proof.add_argument(
        "--audit",
        nargs="+",
        choices=("face", "turn", "details", "blink"),
        help="Extra local inspection sheets from the reopened file, outside the scored views",
    )
    proof.add_argument("--size", type=int, default=320)
    proof.add_argument("--samples", type=int, default=4)
    proof.add_argument(
        "--require-pass",
        action="store_true",
        help="Return failure after writing evidence if any check needs review",
    )
    loop = commands.add_parser(
        "refine", help="Make a sequence of reversible studies and save the best verified recipe"
    )
    _output(loop)
    _save(loop)
    _decisions(loop)
    loop.set_defaults(max_calls=12)
    loop.add_argument("--recipe", required=True, type=Path)
    loop.add_argument("--profile", type=Path, help="Local profile.json of actual votes")
    loop.add_argument(
        "--parts",
        nargs="+",
        choices=("eyes", "face", "hair", "body", "costume", "detail", "finish"),
        required=True,
    )
    loop.add_argument("--first-plan", type=Path, help="Use explicit candidates for the first step only")
    loop.add_argument("--direction", choices=("auto", "plus", "minus", "both"), default="auto")
    loop.add_argument("--rounds", type=int, default=1)
    loop.add_argument("--strength", type=float, default=1.0)
    loop.add_argument("--size", type=int, default=320)
    loop.add_argument("--samples", type=int, default=4)
    profile = commands.add_parser(
        "profile", help="Inspect a local human feedback profile without sending it anywhere"
    )
    profile.add_argument("path", type=Path)
    pref = commands.add_parser("prefer", help="Record one actual human vote and export the chosen recipe")
    pref.add_argument("study", type=Path)
    _output(pref)
    pref.add_argument("--profile", type=Path, help="Earlier profile.json. Never edited in place")
    pref.add_argument("--ballot", type=Path, help="Ballot downloaded from the local comparison page")
    pref.add_argument("--id", help="Manually identify the alternative instead of passing a ballot")
    pref.add_argument(
        "--choice",
        choices=("original", "alternative", "tie", "uncertain"),
        help="Human label for base versus the chosen ID",
    )
    pref.add_argument("--evaluation", type=Path, help="Matching evaluation.json for agreement testing")
    pref.add_argument(
        "--holdout", action="store_true", help="Exclude this vote from personalization and selection"
    )
    judge = commands.add_parser("judge", help="Plan a blind comparison. No network without --live.")
    judge.add_argument("study", type=Path)
    _output(judge)
    _decisions(judge)
    judge.add_argument(
        "--detail",
        nargs=5,
        metavar=("VIEW", "X", "Y", "W", "H"),
        help="Review only one matched local region. No automatic acceptance.",
    )
    judge.add_argument("--ids", nargs="+", help="Specific alternatives to compare to base")
    judge.add_argument("--views", nargs="+", help="Select presentation frames")
    judge.add_argument("--expect", help="Optional plan ID to lock the submission to a dry run")
    turn = commands.add_parser(
        "turnaround", help="Draw calibrated rotation sheets or a blank drawing layout"
    )
    _source(turn, optional=True)
    _output(turn)
    turn.add_argument("--name", help="Editable character in the input file")
    turn.add_argument("--recipe", type=Path, help="Single Astra character recipe")
    turn.add_argument("--stage", help="Name of a finished Astra scene")
    turn.add_argument(
        "--clearance",
        nargs="+",
        metavar="LOCK",
        help="Try moving named locks in depth to uncover irises in the requested views. Requires OpenCV.",
    )
    turn.add_argument(
        "--include-collection", help="Include visible meshes from this extra collection in the input file"
    )
    turn.add_argument(
        "--blank", action="store_true", help="Start a new design on a blank head or full-body layout"
    )
    turn.add_argument("--region", choices=("head", "whole"), default="head")
    turn.add_argument("--size", type=int, default=512, help="Pixels per square frame, 128 to 1024")
    turn.add_argument("--span", type=float, help="Frame width in unscaled character units")
    turn.add_argument("--pitch", type=float, default=0, help="Camera elevation in degrees")
    turn.add_argument("--samples", type=int, choices=(1, 2), default=1, help="Samples per axis")
    poses = turn.add_mutually_exclusive_group()
    poses.add_argument("--preset", choices=("sheet", "arc", "orbit", "spin"), default="sheet")
    poses.add_argument("--yaws", type=int, nargs="+", help="2 to 24 unique signed yaw angles in degrees")
    pair = commands.add_parser("fit-compare", help="Compare two measured baselines with identical targets")
    _output(pair)
    pair.add_argument("before", type=Path, help="First Reference Fit directory")
    pair.add_argument("after", type=Path, help="Second Reference Fit directory")

    author = commands.add_parser(
        "fit-guide", help="Prepare an offline editor for measurement regions and sample pixels"
    )
    _project(author, required=True)
    _output(author)
    author.add_argument("--refs", required=True, nargs="+", help="Reference IDs to include in the editor")
    author.add_argument("--lock", type=Path, help="Reuse cameras from align's alignment.json")

    post = commands.add_parser(
        "fit-recheck",
        help="Reopen a finished stage, isolate ink, compare against the recipe and a prior finish",
    )
    _source(post)
    _output(post)
    _project(post, required=True)
    post.add_argument("--name")
    post.add_argument("--stage", help="Astra stage name. Required if there are several")
    post.add_argument("--guide", type=Path, required=True)
    post.add_argument("--lock", type=Path)
    post.add_argument("--corrections", type=Path)
    post.add_argument("--backend", choices=("builtin", "opencv"), default="builtin")
    post.add_argument(
        "--baseline", type=Path, help="Previous fit-recheck or fit --stage directory using this guide"
    )
    post.add_argument(
        "--study",
        type=Path,
        help="Optional original Fit proposal directory, matched by recipe and projection",
    )

    fit = commands.add_parser(
        "fit", help="Compare visible pieces to calibrated reference masks in a locked frame"
    )
    _source(fit, optional=True)
    _project(fit, required=True)
    _output(fit)
    fit.add_argument("--recipe", type=Path, help="One complete character instead of a .blend")
    fit.add_argument("--name", help="Editable character name in the .blend")
    fit.add_argument(
        "--locks",
        nargs="+",
        help="Move only these fringe locks from the guide. Does not change reference masks.",
    )
    fit.add_argument("--stage", help="Measure this saved Astra stage as-is (read only)")
    fit.add_argument("--guide", type=Path, required=True, help="Local astra-fit-1 JSON")
    fit.add_argument("--lock", type=Path, help="Reuse cameras from align's alignment.json")
    fit.add_argument("--corrections", type=Path, help="Mask corrections downloaded from a Fit report")
    geometry = fit.add_mutually_exclusive_group()
    geometry.add_argument(
        "--depth",
        action="store_true",
        help="Fit face, eye or fringe depth using distinct calibrated views (OpenCV + --suggest)",
    )
    geometry.add_argument(
        "--shape",
        action="store_true",
        help="Estimate 3D eye shape or fringe shape from mask contours (OpenCV + --suggest)",
    )
    geometry.add_argument(
        "--flow",
        action="store_true",
        help="Track visible fringe contours across reference views for X/Z tip proposals (OpenCV + --suggest)",
    )
    fit.add_argument("--backend", choices=("builtin", "opencv"), default="builtin")
    fit.add_argument(
        "--stability",
        action="store_true",
        help="Require every one-pixel registration shift to pass (OpenCV)",
    )
    fit.add_argument(
        "--allow-rig-change",
        action="store_true",
        help="Permit generated bone additions, removals or reparenting in a full figure study",
    )
    action = fit.add_mutually_exclusive_group()
    action.add_argument(
        "--suggest", action="store_true", help="Try bounded eye, face profile or fringe edits"
    )
    action.add_argument("--plan", type=Path, help="Measure explicit Studio alternatives")
    fit.add_argument("--rounds", type=int, default=1, help="1 to 3 proposal rounds with --suggest")

    studio = commands.add_parser(
        "studio", help="Compare localized variations with locked cameras and lighting"
    )
    _source(studio, optional=True)
    _output(studio)
    studio.add_argument("--recipe", type=Path, help="One complete character recipe instead of a .blend")
    studio.add_argument("--name")
    studio.add_argument(
        "--part", choices=("eyes", "face", "hair", "body", "costume", "detail", "finish"), required=True
    )
    studio.add_argument("--plan", type=Path, help="Explicit per-part alternatives (JSON)")
    studio.add_argument("--strength", type=float, default=1)
    studio.add_argument("--direction", choices=("both", "plus", "minus", "base"), default="both")
    studio.add_argument("--views", nargs="+")
    studio.add_argument("--size", type=int, default=384)
    studio.add_argument("--samples", type=int, default=6)
    maker = commands.add_parser("character", help="Write an editable character recipe, checks and variants")
    _source(maker, optional=True)
    _output(maker)
    maker.add_argument("--name", help="Assembly name. With a blend, export its construction recipe")
    maker.add_argument(
        "--part",
        choices=("figure", "portrait", "head", "face", "hair", "lock", "hand", "hands", "skirt", "sleeve"),
    )
    maker.add_argument("--style", choices=("courier", "dawn", "frost"))
    maker.add_argument("--quality", choices=("draft", "studio"))
    maker.add_argument("--origin", type=float, nargs=3)
    maker.add_argument("--scale", type=float)
    fingers = commands.add_parser("fingertips", help="Fit a hand pose to partial 3D fingertip coordinates")
    _source(fingers)
    _output(fingers)
    fingers.add_argument("--name")
    fingers.add_argument("--guide", type=Path, required=True)
    study = commands.add_parser(
        "surface", help="Fit a normal map or measure calibrated orthographic sections"
    )
    _source(study, optional=True)
    _output(study)
    _project(study, required=True)
    study.add_argument("--guide", required=True, type=Path, help="Registration and fit settings in JSON")
    stage = commands.add_parser(
        "finish", help="Make a separate cel or studio scene with optional pose controls"
    )
    _source(stage)
    _output(stage)
    _save(stage)
    stage.add_argument("--name")
    stage.add_argument("--style", default="cel", choices=("cel", "studio"))
    stage.add_argument(
        "--rig", action="store_true", help="Add an armature and facial shape keys on the stage copy"
    )
    stage.add_argument(
        "--motion", action="store_true", help="Bind a four second FK greeting loop. Implies --rig"
    )
    stage.add_argument("--stroke", type=float, default=1, help="Contour multiplier, 0 disables contours")
    stage.add_argument(
        "--light", nargs=3, type=float, default=[-0.49, -0.69, 0.54], metavar=("X", "Y", "Z")
    )
    stage.add_argument("--height", type=int, default=1280, help="Height of each rendered view")
    stage.add_argument("--samples", type=int, default=16)
    stage.add_argument(
        "--shots", nargs="+", choices=("front", "turn", "side", "back", "portrait", "profile"), default=[]
    )
    trace = commands.add_parser("trace", help="Place image marks and preview a face or hand adjustment")
    _source(trace)
    _output(trace)
    _project(trace, required=True)
    trace.add_argument("--name")
    trace.add_argument("--ids", nargs="+", help="Original or approved calibrated reference IDs")
    trace.add_argument("--guide", type=Path, help="Target pixels from board.html, or a hand-written guide")
    trace.add_argument(
        "--suggest-views",
        action="store_true",
        help="With --guide, check existing angles and plan complementary views of unresolved face or hand marks",
    )
    descriptions = {
        "inventory": "List visible meshes, collections, materials and groups",
        "diagnose": "Inspect intersections, detachment, occlusion and topology",
        "align": "Overlay drawings and report contour and landmark differences",
        "review": "Make detailed part sheets with geometry checks and agent requests",
        "build": "Make new meshes from a JSON recipe. Omit the .blend to start empty",
        "transform": "Apply linked edits from a JSON recipe",
        "variants": "Preview independent alternatives without changing the input scene",
        "choose": "Replay one preview and verify its geometry before saving",
    }
    for name, text in descriptions.items():
        p = commands.add_parser(name, help=text, description=text)
        _output(p)
        _source(p, optional=(name == "build"))
        if name != "choose":
            _project(p, required=name == "align")
        if name in ("review", "diagnose"):
            p.add_argument("--objects", nargs="+", help="Focus the inspection on named parts or @groups")
        if name == "review":
            p.add_argument("--size", type=int, default=256)
            p.add_argument("--no-requests", action="store_true")
        if name == "diagnose":
            p.add_argument(
                "--checks-only", action="store_true", help="Skip the complete scene pair and topology scans"
            )
            p.add_argument("--max-pairs", type=int, default=30000)
        if name == "align":
            p.add_argument("--ids", nargs="+", help="Accepted reference IDs")
            p.add_argument("--lock", type=Path, help="Previous alignment.json. Reuse its cameras")
        if name in ("build", "transform", "variants"):
            p.add_argument("--recipe", type=Path, required=True)
        if name in ("build", "transform", "choose"):
            _save(p)
            p.add_argument(
                "--require-pass", action="store_true", help="Reject unless all configured checks pass"
            )
        if name == "choose":
            p.add_argument("--source", type=Path, required=True, help="Preview folder with variants.json")
            p.add_argument("--id", required=True, help="Candidate ID, or original")
    ref = commands.add_parser("reference", help="Ask the agent for views, register images and review them")
    refs = ref.add_subparsers(dest="operation", required=True)
    draft = refs.add_parser("blueprint", help="Request aligned drawings or camera-space normal maps")
    _project(draft, required=True)
    _output(draft)
    draft.add_argument("--part", help="One project part, e.g. face. Omit for the entire character")
    draft.add_argument("--pair-view", type=_view_arg, help="face_pair yaw,pitch (default 45,0)")
    draft.add_argument("--ids", nargs="+", help="Source IDs. Choose one for a single map")
    draft.add_argument(
        "--kind",
        choices=("normal", "normal_sheet", "face_pair", "turnaround", "without_accessory", "base_layer"),
        required=True,
    )
    regions = refs.add_parser(
        "regions", help="Propose panel bounds on a reference sheet without importing it"
    )
    regions.add_argument("image", type=Path)
    _output(regions)
    for key in ("init", "add", "panel", "accept", "reject", "check", "analyze", "retry", "pack"):
        p = refs.add_parser(key)
        _output(p)
        _project(p, required=key != "init")
        if key == "check":
            p.add_argument("--pairs", type=Path, help="Check paired landmarks without approving a panel")
        if key == "pack":
            p.add_argument("--queue", type=Path, required=True, help="Path to requests.json")
            p.add_argument(
                "--request", required=True, help="ID for a local ZIP with original images and a brief"
            )
        if key == "retry":
            p.add_argument("id", help="Rejected or off-angle reply image ID")
            _source(p, optional=True)
            p.add_argument("--feedback", help="Correction to request. Defaults to the review note")
        if key == "analyze":
            _source(p, optional=True)
            p.add_argument("--parts", nargs="+", help="Part IDs, without @")
            p.add_argument(
                "--depth-from", help="Request a complementary direction for depth from a primary image ID"
            )
            p.add_argument("--limit", type=int)
            p.add_argument("--samples", type=int)
        if key in ("init", "add"):
            p.add_argument("image", type=Path)
            p.add_argument("--id")
            if key == "init":
                p.add_argument("--subject")
            else:
                p.add_argument("--queue", type=Path, help="Path to requests.json")
                p.add_argument("--request", help="Request ID to answer. Implies generated, pending")
                p.add_argument(
                    "--origin", choices=("original", "approved", "generated"), default="original"
                )
        if key == "panel":
            p.add_argument("source", help="Existing generated sheet ID")
            p.add_argument("--id", required=True, help="New panel ID")
        if key in ("accept", "reject"):
            p.add_argument("id")
            p.add_argument("--notes")
            if key == "accept":
                p.add_argument("--confirm-camera", action="store_true")
        if key in ("init", "add", "accept", "panel"):
            p.add_argument(
                "--view",
                type=_view_arg,
                required=key == "panel",
                help="front, back, right, etc. or yaw,pitch in degrees",
            )
            p.add_argument(
                "--metadata",
                type=Path,
                required=key == "panel",
                help="JSON with crop, scope, markers, threshold or features",
            )


def save_path(args):
    if not getattr(args, "save", None):
        return None
    p = args.save.resolve()
    out = args.output.resolve()
    if (
        p.suffix.lower() != ".blend"
        or p.exists()
        or args.save.is_symlink()
        or p == out
        or out in p.parents
        or p in out.parents
    ):
        raise ValueError("Use a new .blend file for --save, outside the output directory")
    return p


def save_as(p):
    import bpy

    if p is None:
        return None
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists() or p.is_symlink():
        raise FileExistsError(p)
    ok = bpy.ops.wm.save_as_mainfile(
        filepath=str(p), copy=True, relative_remap=True, check_existing=True, compress=True
    )
    if "FINISHED" not in ok or not p.is_file():
        raise RuntimeError(f"Could not save a model copy at {p}")
    return str(p)


def _reference(args, project, world, out):
    from .library import consistency, decide, pack, panel, regions, register
    from .observe import dump, fresh
    from .requests import analyze, retry
    from .spec import read

    op = args.operation
    if op == "blueprint":
        from .surface.briefs import plan

        with fresh(out) as folder:
            record = plan(project, folder, args.kind, args.part, args.ids, args.pair_view)
        return dict(queue=str(out / "requests.json"), **record)
    if op == "regions":
        return regions(args.image.resolve(), out)
    meta = read(args.metadata) if getattr(args, "metadata", None) else {}
    if "mask" in meta:
        meta["mask"] = str(args.metadata.resolve().parent / meta["mask"])
    if op == "retry":
        with fresh(out) as folder:
            record = retry(project, args.id, world=world, out=folder, feedback=args.feedback)
        return dict(queue=str(out / "requests.json"), **record)
    if op == "pack":
        return pack(project, out, args.queue, args.request)
    if op == "analyze":
        with fresh(out) as folder:
            record = analyze(
                project,
                world,
                out=folder,
                only=args.parts,
                limit=args.limit,
                samples=args.samples,
                depth_from=args.depth_from,
            )
        return dict(queue=str(out / "requests.json"), **record)
    if op == "check":
        with fresh(out) as folder:
            record = consistency(project)
            if args.pairs:
                from .studio.refs import assess

                record["pairs"] = assess(project, read(args.pairs))
            dump(folder / "consistency.json", record)
        return record
    if op == "init" and args.subject:
        project.data["subject"] = args.subject
    if op == "panel":
        return panel(project, out, args.source, name=args.id, view=args.view, metadata=meta)
    if op in ("init", "add"):
        return register(
            project,
            out,
            args.image,
            name=args.id,
            view=args.view,
            metadata=meta,
            request=getattr(args, "request", None),
            queue=getattr(args, "queue", None),
            origin=getattr(args, "origin", "original"),
        )
    return decide(
        project,
        out,
        args.id,
        op == "accept",
        view=getattr(args, "view", None),
        notes=args.notes,
        confirm_camera=getattr(args, "confirm_camera", False),
        metadata=meta,
    )


def execute_command(context, args):
    import bpy

    from .diagnostics import diagnose
    from .images import png
    from .landmarks import write_landmarks
    from .motion import Changes
    from .observe import dump, fresh
    from .projection import Camera, World
    from .registration import align
    from .review import inspect
    from .spec import Index, Project, read
    from .variants import choose, edit_report, preview

    name = args.command
    out = args.output.resolve()
    if args.output.is_symlink():
        raise ValueError("Use a new output directory")
    src = getattr(args, "blend", None)
    if src and (not bpy.data.filepath or Path(bpy.data.filepath).resolve() != src.resolve()):
        raise ValueError("Blender did not load the requested source.")
    if hasattr(args, "name") and args.name is None:
        if src:
            from .character.construct import KEY

            names = [
                collection.name.removeprefix("Astra.")
                for collection in bpy.data.collections
                if not collection.library and KEY in collection and collection.name.startswith("Astra.")
            ]
            if len(names) != 1:
                raise ValueError("Specify --name to select one editable Astra character in the file")
            args.name = names[0]
        else:
            args.name = "Character"
    project = Project.load(getattr(args, "project", None))
    result = {"output": str(out)}
    if name == "verify":
        from .studio.verify import run as verify

        result.update(verify(context, args, out))
        return result
    if name == "turnaround":
        from .fit.turn import run

        result.update(run(context, args, out))
        return result
    if name == "fit-compare":
        from .fit.compare import compare

        result.update(compare(args.before, args.after, out))
        return result
    if name == "fit-guide":
        from .fit.author import create as author

        result.update(author(project, out, args.refs, args.lock))
        return result
    if name == "fit-recheck":
        from .fit.recheck import run

        result.update(run(context, args, project, out))
        return result
    if name == "fit":
        from .fit.session import run

        result.update(run(context, args, project, out))
        return result
    if name == "studio":
        from .studio.session import run

        result.update(run(context, args, out))
        return result
    if name == "finish":
        from .surface.stage import run

        result.update(run(context, args, out))
        return result
    if name == "surface":
        from .surface.study import run

        if not src:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        result.update(run(bpy.context, project, read(args.guide), out, existing=bool(src)))
        return result
    if name == "trace":
        from .character.trace import run

        result.update(run(context, args, project, out))
        return result
    if name == "fingertips":
        from .character.fingertips import run

        result.update(run(context, args, out))
        return result
    if name == "character":
        from .character.templates import run

        result.update(run(context, args, out))
        return result
    if name == "reference":
        result.update(_reference(args, project, World(context, project) if src else None, out))
        return result
    if name in ("build", "transform", "variants"):
        recipe = read(args.recipe)
        root = args.recipe.resolve().parent
    if name == "build" and not src:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        context = bpy.context
    if name == "variants":
        data = preview(context, project, recipe, root, out)
        result.update(
            sheet=str(out / "variants.png"),
            manifest=str(out / "variants.json"),
            alternatives=[
                dict(
                    id=r["id"],
                    warnings=r["warnings"],
                    largest_follower_change=r.get("changes", {}).get("largest_follower_change"),
                    checks={k: v["status"] for k, v in r.get("checks", {}).items()},
                )
                for r in data["candidates"]
            ],
        )
        return result
    if name in ("choose", "build", "transform"):
        save = save_path(args)
        with Changes(context) as txn, fresh(out) as folder:
            if name == "choose":
                record = choose(context, args.source, args.id, txn)
                if args.require_pass:
                    from .diagnostics import evaluate

                    plan = Project(read(args.source / "variants.json")["project"], args.source)
                    checked = evaluate(World(context, plan))
                    if not checked:
                        raise ValueError("--require-pass needs at least one check in the preview project")
                    if any(v["status"] != "pass" for v in checked.values()):
                        raise ValueError("Selected branch fails one or more required checks")
                    record["checks"] = checked
                dump(folder / "result.json", record)
            else:
                record = edit_report(context, project, recipe, root, folder, txn, args.require_pass)
                if name == "build":
                    world = World(context, project)
                    group = world.scene
                    cam = Camera.fit(group.points, "iso", 512, distance=world.span * 2)
                    png(folder / "model.png", group.render(cam)[0])
                    result["preview"] = str(out / "model.png")
            result["saved"] = save_as(save)
            result["record"] = str(out / "result.json")
            result["created"] = len(record["changes"]["created"])
            result["steps"] = len(record["changes"]["steps"])
            if record["changes"].get("character"):
                result["updated"] = sum(len(r["updated"]) for r in record["changes"]["character"])
            result["largest_follower_change"] = record["changes"].get("largest_follower_change")
            result["checks"] = {k: v["status"] for k, v in record.get("checks", {}).items()}
            if name == "choose":
                result.update(choice=args.id, signature=record["after"])
            else:
                result.update(signature=record["signature"])
        return result
    with fresh(out) as folder:
        if name == "inventory":
            report = Index(context, project).inventory()
            result.update(mesh_count=report["count"], inventory=str(out / "inventory.json"))
            dump(folder / "inventory.json", report)
            return result
        world = World(context, project)
        if name == "align":
            lock = None
            if args.lock:
                lock = read(args.lock)
                if not args.ids:
                    args.ids = list(lock)
                if set(args.ids) - set(lock):
                    raise ValueError("Missing lock camera for a selected reference")
            data = align(world, folder, args.ids, lock)
            dump(folder / "alignment.json", data)
            result["landmarks_3d"] = write_landmarks(data, folder)
            result.update(report=str(out / "alignment.json"), references=data)
            return result
        focus = world.resolve(args.objects) if args.objects else None
        if name == "diagnose":
            flag = not args.checks_only
            if not flag and not project.data["checks"]:
                raise ValueError("--checks-only requires configured project checks")
            report = diagnose(
                world, folder, automatic=flag, focus=focus, max_pairs=args.max_pairs, health=flag
            )
            dump(folder / "diagnostics.json", report)
            result.update(
                report=str(out / "diagnostics.json"), failed=report["failed"], uncertain=report["uncertain"]
            )
            if flag:
                scan = report["scan"]
                result.update(
                    isolated=scan["isolated"],
                    complete=scan["complete"],
                    crossing_pairs=scan["crossing_pairs"],
                )
            return result
        if name == "review":
            report = inspect(
                world,
                folder,
                focus=["=" + n for n in focus] if focus else None,
                size=args.size,
                include_requests=not args.no_requests,
            )
            result.update(
                index=str(out / "index.png"),
                report=str(out / "review.json"),
                parts={k: v["sheet"] for k, v in report["parts"].items()},
                checks={k: v["status"] for k, v in report["checks"].items()},
                reference_requests=report.get("reference_requests", []),
            )
            if "coverage" in report:
                result["queue"] = str(out / "requests.json")
            return result
    raise ValueError(f"Unknown command {name}")
