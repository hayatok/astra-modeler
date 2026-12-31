# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path


def _output(p):
    p.add_argument("-o", "--output", type=Path, required=True, help="New output directory")


def _source(p, optional=False):
    if optional:
        p.add_argument(
            "blend", type=Path, nargs="?", help="Local .blend. Omit for preflight or new construction"
        )
    else:
        p.add_argument("blend", type=Path, help="Local source .blend (read only)")


def _workflows(commands):
    workflow = commands.add_parser("workflow", help="Coordinate part studies and recorded visual decisions")
    actions = workflow.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="Show available studies or a stage with its sources").add_argument(
        "--step"
    )
    start = actions.add_parser("start", help="Create a shared project journal")
    status = actions.add_parser("status", help="Resume with the current brief, views and allowed decisions")
    status.add_argument("--history", action="store_true")
    status.add_argument(
        "--html", type=Path, help="Save a standalone copy with all reference and review images"
    )
    add = actions.add_parser("add", help="Attach a local data-only technique to this project")
    record = actions.add_parser("record", help="Record an observed outcome and select the next step")
    inspect = actions.add_parser("inspect", help="Render the current study on a saved scene")
    locate = actions.add_parser("locate", help="Identify the mesh at an inspection pixel without rendering")
    for p in (start, status, add, record, inspect, locate):
        p.add_argument("folder", type=Path, help="Workflow directory, shared with Blender")
    for p in (inspect, record, add):
        p.add_argument("--revision", type=int, help="Reject a stale handoff if the revision has changed")
    for p in (inspect, record):
        p.add_argument("--step", required=True, help="Expected current step ID")
    start.add_argument("--goal", required=True, help="Visual target, in your own words")
    start.add_argument("--keep", required=True, help="One feature to preserve")
    start.add_argument("--reference", type=Path, help="Copy one primary PNG or JPEG into this journal")
    start.add_argument("--card", action="append", type=Path, help="Load a technique, repeatable")
    plan = start.add_mutually_exclusive_group()
    plan.add_argument("--focus", nargs="+", help="Only these parts, then an overall review")
    plan.add_argument("--plan", type=Path, help="Reusable astra-plan-1 JSON, including a held-out angle")
    start.add_argument("--holdout", help="Reserve an angle for the overall review (default reverse)")
    add.add_argument("card", type=Path)
    _source(locate)
    locate.add_argument(
        "--image", required=True, help="Recorded evidence path, e.g. 000001/current-face-full.png"
    )
    locate.add_argument(
        "--at",
        nargs=2,
        type=int,
        metavar=("X", "Y"),
        required=True,
        action="append",
        help="Original pixel, zero-based from top left, repeat up to 32 times",
    )
    _source(inspect)
    pick = inspect.add_mutually_exclusive_group()
    pick.add_argument("--method", help="Use the study from a technique attached to this stage")
    pick.add_argument("--test", help="Study preset, default depends on current stage")
    inspect.add_argument("--views", nargs="+", help="Override the study cameras")
    inspect.add_argument("--poses", nargs="+", help="Override the study poses")
    inspect.add_argument("--piece", help="For seam, isolate a garment part or pattern, e.g. Uniform.Top")
    inspect.add_argument("--lock", help="Overlay a strand ID, required for the strand study")
    inspect.add_argument("--repeat", type=int, help="Repeat an inspection revision with matched cameras")
    inspect.add_argument(
        "--edits", type=Path, help="With --repeat, apply an edit to a new copy of that source"
    )
    inspect.add_argument("--height", type=int)
    inspect.add_argument("--samples", type=int)
    record.add_argument("--choice", required=True, help="One decision ID from workflow status")
    record.add_argument("--note", required=True, help="Observation and reason for the decision")
    record.add_argument("--actor", default="agent", help="Reviewer or agent name")
    record.add_argument("--method", help="Technique ID used to reach the decision")
    record.add_argument("--change", help="Describe an actual edit so dependent approvals are revisited")
    record.add_argument(
        "--evidence", type=Path, nargs="+", help="Copy PNG or JPEG evidence from another tool"
    )
    record.add_argument("--seen", nargs="+", help="Shot IDs for external evidence, in the same order")
    record.add_argument("--select", type=int, help="Adopt a specific inspected candidate by revision")
    record.add_argument("--review", type=Path, help="Attach an Atelier technical review folder")


def add_commands(commands):
    _workflows(commands)
    capture = commands.add_parser("capture", help="Record pixel projection for saved animation frames")
    pick = commands.add_parser(
        "pick", help="Inspect recorded pixels on a saved model, without rendering or rebuilding"
    )
    for parser in (capture, pick):
        _source(parser)
        _output(parser)
    capture.add_argument(
        "--poses",
        nargs="*",
        metavar="POSE",
        help="Fit the arms in four poses, or name poses, e.g. current arms_up",
    )
    capture.add_argument(
        "--views", nargs="+", help="Atelier shot IDs, including arms for a wide upper-body view"
    )
    capture.add_argument(
        "--trace-locks", nargs="+", metavar="LOCK", help="Overlay the same strands on each camera"
    )
    capture.add_argument(
        "--only", nargs="+", metavar="PART", help="Isolate named components, e.g. Body.Skin Arm.?.Blouse"
    )
    capture.add_argument(
        "--against", type=Path, help="Compare a matching pose board from a previous capture"
    )
    capture.add_argument("--frames", type=int, nargs="+", help="Timeline frames. Default: current frame")
    capture.add_argument(
        "--camera", help="Exact camera object name. Default: active scene camera per frame"
    )
    capture.add_argument(
        "--size", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"), help="Pixel size override"
    )
    capture.add_argument(
        "--render", action="store_true", help="Save raw PNGs and a clickable local pin editor"
    )
    capture.add_argument("--samples", type=int, default=8)
    pick.add_argument(
        "--pins", required=True, type=Path, help="astra-pins-2 or inspection-only astra-pins-1"
    )
    adjust = commands.add_parser("adjust", help="Finish a saved character or read actual strand sections")
    _source(adjust)
    _output(adjust)
    group = adjust.add_mutually_exclusive_group(required=True)
    group.add_argument("--edits", type=Path, help="One astra-adjust-1 pass")
    group.add_argument(
        "--sections", nargs="*", metavar="LOCK", help="Read actual bind sections, all or named locks"
    )
    adjust.add_argument("--posed", action="store_true", help="Read evaluated sections at the saved frame")
    adjust.add_argument(
        "--preview", action="store_true", help="Report the planned changes without saving a scene"
    )
    adjust.add_argument("--glb", action="store_true", help="Export the adjusted character as GLB")
    doctor = commands.add_parser("doctor", help="Check local inputs and budgets without launching Blender")
    _source(doctor, optional=True)
    doctor.add_argument(
        "-o", "--output", type=Path, help="Check that this output is available, without creating it"
    )
    doctor.add_argument("--recipe", type=Path)
    doctor.add_argument("--guide", type=Path)
    revise = commands.add_parser("revise", help="Prepare a new pack and recipe without running Blender")
    _output(revise)
    revise.add_argument("--recipe", type=Path, required=True)
    revise.add_argument("--guide", type=Path)
    revise.add_argument("--pack", default="stage", help="ID to create or update (default: stage)")
    revise.add_argument("--vowels", action="store_true", help="Add missing Japanese singing vowels")
    revise.add_argument("--cuffs", action="store_true", help="Add matching left and right cuff trim")
    revise.add_argument(
        "--adopt", action="store_true", help="Accept an explicitly edited version of this pack"
    )
    revise.add_argument(
        "--expression",
        nargs="+",
        action="append",
        metavar=("NAME", "CONTROL=VALUE"),
        help="Set a named expression, e.g. Vowel.A mouth=0.9 smile=0.5",
    )
    revise.add_argument(
        "--garment",
        nargs="+",
        action="append",
        metavar=("NAME", "FIELD=VALUE"),
        help="Update one garment, e.g. Braid.R radius=1.1 role=gold",
    )
    retune = commands.add_parser("retune", help="Edit existing mouth keys in a copy of a finished scene")
    _source(retune)
    _output(retune)
    retune.add_argument("--pack", default="stage", help="Pack ID for the existing expressions")
    retune.add_argument(
        "--expression",
        nargs="+",
        action="append",
        required=True,
        metavar=("NAME", "CONTROL=VALUE"),
        help="E.g. Vowel.A mouth=0.93 smile=0.4",
    )
    retune.add_argument(
        "--glb", action="store_true", help="Export the edited model as a static GLB as well"
    )
    opinion = commands.add_parser(
        "opinion", help="Check a completed offline visual ballot and reveal versions"
    )
    opinion.add_argument("folder", type=Path, help="Atelier review directory")
    opinion.add_argument("ballot", type=Path, help="Rated copy of blind/ballot.json")
    atelier = commands.add_parser(
        "atelier", help="Build or inspect a rigged anime character, with optional drawing alignment"
    )
    _source(atelier, optional=True)
    _output(atelier)
    atelier.add_argument(
        "--plan-hair", action="store_true", help="Design the hairstyle in four SVG views before meshing"
    )
    atelier.add_argument(
        "--hair-svg", type=Path, help="Import paired hair curves from strands.svg or add named XYZ paths"
    )
    atelier.add_argument(
        "--paint-svg", type=Path, help="Tint named pieces or paint local UV charts from an SVG"
    )
    atelier.add_argument("--emblem-svg", type=Path, help="Closed SVG paths for a bevelled metal emblem")
    atelier.add_argument(
        "--mount",
        nargs="+",
        choices=("chest", "hair.L", "hair.R", "boot.L", "boot.R"),
        help="Emblem sites. Default: chest",
    )
    atelier.add_argument("--emblem-size", type=float, help="Relative emblem width, 0.45 to 1.24")
    atelier.add_argument(
        "--style",
        choices=("auto", "standard", "cel", "wash", "ink", "jewel"),
        help="Drawing treatment in the new model. Auto uses only the marked front portrait.",
    )
    atelier.add_argument(
        "--style-strength", type=float, help="Blend treatment into original materials and strokes (0 to 1)."
    )
    atelier.add_argument("--recipe", type=Path, help="Atelier JSON. Omit to generate the default design")
    atelier.add_argument(
        "--pins", type=Path, help="Render pixel targets, optionally propose replayable sculpt layers"
    )
    atelier.add_argument("--guide", type=Path, help="View crops and construction marks in pixels")
    atelier.add_argument(
        "--fit-hair",
        action="store_true",
        help="Derive a hair outline from a front portrait. Requires --guide and --drawing.",
    )
    atelier.add_argument("--drawing", type=Path, help="Local sheet for aligned renders. Requires --guide")
    atelier.add_argument(
        "--against",
        type=Path,
        help="Compare to an earlier review folder with matched cameras or reference crops",
    )
    atelier.add_argument("--fit", action="store_true", help="Apply the guide proposal to a new character")
    atelier.add_argument(
        "--study-face",
        action="store_true",
        help="Fit only the portrait and save an editable study without generating a mesh. Requires --guide and --fit.",
    )
    atelier.add_argument(
        "--face-parts",
        nargs="+",
        choices=("contour", "eyelids", "irises", "eyebrows", "lips"),
        help="Only adjust these unlocked portrait regions during --fit. Leaves body controls alone.",
    )
    atelier.add_argument(
        "--trace-face",
        action="store_true",
        help="Sample local eye strokes from --drawing during --fit. Keep annotated points.",
    )
    atelier.add_argument(
        "--trace-brows",
        action="store_true",
        help="Include brow thickness with --trace-face when both brows are unobstructed.",
    )
    atelier.add_argument(
        "--fit-outline",
        action="store_true",
        help="Adjust body dimensions against front and side silhouettes. Requires --drawing and --guide.",
    )
    atelier.add_argument(
        "--pose",
        choices=("stand", "present", "wave", "bend", "arms_down", "arms_level", "arms_up", "hand_mouth"),
    )
    atelier.add_argument("--edits", type=Path, help="Finish a new build with one astra-adjust-1 pass")
    atelier.add_argument(
        "--ballot", action="store_true", help="Also prepare a blind face comparison for a marked reference"
    )
    atelier.add_argument("--pose-amount", type=float, help="Mix the selected pose between 0 and 1")
    atelier.add_argument(
        "--expression",
        action="append",
        metavar="CHANNEL=AMOUNT",
        help="Blink, Joy, Rest, Concern, Resolve, Look.L, Look.R or a registered expression",
    )
    atelier.add_argument(
        "--views", nargs="+", help="Distinct shot IDs including front turn side back portrait"
    )
    atelier.add_argument("--height", type=int, default=900)
    atelier.add_argument("--samples", type=int, default=8)
    atelier.add_argument(
        "--no-render", action="store_true", help="Skip previews, keep audit and editable output"
    )
    atelier.add_argument(
        "--glb", action="store_true", help="Also save model.glb with its skeleton and morphs"
    )
    atelier.add_argument("--shading", choices=("cel", "pigment"), default="cel", help="glTF vertex shading")
    atelier.add_argument("--motion", action="store_true", help="Include a short Wave clip in the GLB")
    atelier.add_argument(
        "--require-clean",
        action="store_true",
        help="Reject technical errors and review warnings. Visual review remains pending.",
    )
    for parser in (atelier, adjust, retune):
        parser.add_argument(
            "--split-morphs",
            action="store_true",
            help="Encode signed garment morphs as positive/negative GLB pairs",
        )
    for parser in (doctor, atelier, revise, retune, adjust):
        parser.add_argument(
            "--extension",
            type=Path,
            action="append",
            metavar="PACK.json",
            help="Explicitly register a trusted JSON pack. Repeat for multiple packs.",
        )
    atelier.add_argument("--require-pass", action="store_true", help="Reject topology or skinning errors")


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


def execute_command(context, args):
    import bpy

    from .atelier.pipeline import run

    if args.command == "workflow":
        from .atelier.workflows.workflow_cli import run as workflow

        if not bpy.data.filepath or Path(bpy.data.filepath).resolve() != args.blend.resolve():
            raise ValueError("Blender did not load the requested source.")
        return workflow(args, context)
    if args.output.is_symlink():
        raise ValueError("Use a new output directory")
    if args.blend and (not bpy.data.filepath or Path(bpy.data.filepath).resolve() != args.blend.resolve()):
        raise ValueError("Blender did not load the requested source.")
    if args.command == "adjust":
        from .atelier.adjust import run as adjust

        return adjust(context, args)
    if args.command == "capture" and (
        args.poses is not None or args.views or args.trace_locks or args.only or args.against
    ):
        from .atelier.fitting import run as fit

        return fit(context, args)
    if args.command == "retune":
        from .atelier.retune import run as retune

        return retune(context, args)
    if args.command in ("pick", "capture"):
        from .atelier.frames import run_frames

        return run_frames(context, args)
    return run(context, args, args.output.resolve())
