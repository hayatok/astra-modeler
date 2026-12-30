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


def add_commands(commands):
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
    atelier.add_argument("--pose", choices=("stand", "present", "wave", "bend"))
    atelier.add_argument("--pose-amount", type=float, help="Mix the selected pose between 0 and 1")
    atelier.add_argument(
        "--expression",
        action="append",
        metavar="CHANNEL=AMOUNT",
        help="Blink, Joy, Rest, Concern, Resolve, Look.L or Look.R",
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

    if args.output.is_symlink():
        raise ValueError("Use a new output directory")
    if args.blend and (not bpy.data.filepath or Path(bpy.data.filepath).resolve() != args.blend.resolve()):
        raise ValueError("Blender did not load the requested source.")
    return run(context, args, args.output.resolve())
