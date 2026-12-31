# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared CLI restrictions and names, independent of Blender."""

from ..spec import integer

EXPRESSIONS = {
    "Blink": {"blink": 1.0},
    "Joy": {"smile": 1.0, "mouth": 1.0, "brow": -0.08, "lift": 1.0},
    "Rest": {"smile": 0.18, "mouth": 0.0},
    "Concern": {"smile": -0.73, "mouth": 0.11, "brow": -0.92},
    "Resolve": {"smile": -0.14, "mouth": 0.0, "brow": 0.97},
    "Look.L": {"gaze": 1.0},
    "Look.R": {"gaze": -1.0},
}


# Yaw, elevation, target row, vertical extent, width/height
SHOTS = {
    "front": (0, 0, 494, 1054, 0.573),
    "turn": (34, 0, 494, 1054, 0.573),
    "other": (-37, 0, 494, 1054, 0.573),
    "side": (90, 0, 494, 1054, 0.573),
    "back": (180, 0, 494, 1054, 0.573),
    "face": (0, 0, 113, 247, 1.0),
    "portrait": (-19, 2, 128, 281, 1.0),
    "quarter": (35, 0, 109, 242, 1.0),
    "reverse": (-35, 0, 109, 242, 1.0),
    "profile": (90, 0, 109, 242, 1.0),
    "opposite": (-90, 0, 109, 242, 1.0),
    "high": (38, 32, 111, 269, 1.0),
    "crown": (0, 78, 103, 253, 1.0),
    "nape": (180, 0, 162, 348, 1.0),
    "low": (-39, -22, 122, 238, 1.0),
    "chest": (0, 0, 262, 240, 1.0),
    "knees": (20, 0, 634, 283, 1.0),
    "boot": (48, 2, 897, 263, 1.0),
    "hand": (21, 3, 441, 190, 1.0),
}


DEFAULT = ("front", "turn", "side", "back", "portrait")


def validate(args):
    if args.edits and (args.blend or args.plan_hair or args.study_face):
        raise ValueError("Use --edits with a new build or adjust for an existing model")
    if args.ballot and (
        not args.guide or not args.drawing or args.study_face or args.plan_hair or args.no_render
    ):
        raise ValueError("--ballot needs a rendered character, --guide and --drawing")
    if args.blend and args.extension:
        raise ValueError(
            "Saved scenes already contain their extensions. Register packs only for new builds."
        )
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
        or args.require_clean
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
        or args.require_clean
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
    if set(views) - SHOTS.keys() or len(set(views)) != len(views):
        raise ValueError("Choose distinct views: " + ", ".join(SHOTS))
    if args.against and args.no_render:
        raise ValueError("Enable rendering for a matched comparison")
    if args.views and args.no_render:
        raise ValueError("Choose views or --no-render")
    return [] if args.no_render else list(views)


def status(errors, review):
    """Geometry checks cannot confer visual approval, even when both lists are empty."""
    return dict(
        overall="failed" if errors else "needs_review" if review else "visual_pending",
        technical="failed" if errors else "passed",
        review="required" if review else "clear",
        visual="pending",
        error_count=len(errors),
        review_count=len(review),
    )


def expression_mix(settings, labels):
    from ..spec import number

    if not isinstance(settings, dict) or settings.keys() - set(labels):
        raise ValueError("Choose an Atelier expression: " + ", ".join(labels))
    values = {k: number(settings.get(k, 0), 0, 1, k) for k in labels}
    for group in (("Rest", "Joy", "Resolve", "Concern", *labels[len(EXPRESSIONS) :]), ("Look.L", "Look.R")):
        if sum(values[k] for k in group) > 1.00001:
            raise ValueError("Do not mix conflicting expressions above 100%")
    return values


def weights_from_args(items):
    result = {}
    for item in items or []:
        name, _, value = item.partition("=")
        if not name or name in result or not value:
            raise ValueError("Supply each expression once as CHANNEL=AMOUNT")
        result[name] = float(value)
    return result
