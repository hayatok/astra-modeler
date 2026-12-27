# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with system Python. Blender runs the actual operation in a fresh process."""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

PREFIX = "ASTRA_RESULT "


def arguments(argv):
    parser = argparse.ArgumentParser(
        description="Astra Modeler • model, inspect, request reference images, compare revisions"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("observe", "pick", "edit", "compare"):
        p = commands.add_parser(name)
        p.add_argument("-o", "--output", required=True, type=Path, help="New output directory")
        if name == "compare":
            p.add_argument("before", type=Path)
            p.add_argument("after", type=Path)
            continue
        p.add_argument("blend", type=Path, help="Source .blend file (never overwritten)")
        if name == "observe":
            p.add_argument("--size", type=int, default=384)
            p.add_argument("--views", nargs="+", default=["front", "right", "top", "iso"])
            p.add_argument("--objects", nargs="+", help="Visible mesh names to isolate")
            p.add_argument("--geometry", choices=["base", "evaluated"], default="evaluated")
            p.add_argument("--padding", type=float, default=1.14)
            p.add_argument(
                "--reference", type=Path, help="Lock framing and settings to another observation"
            )
            p.add_argument("--no-layers", action="store_true")
            continue
        p.add_argument("--source", required=True, type=Path, help="Observation folder with views.json")
        p.add_argument("--view", required=True)
        p.add_argument("--at", nargs=2, required=True, type=int, metavar=("X", "Y"))
        p.add_argument("--expect", help="Abort if the visible object has a different name")
        p.add_argument(
            "--mode",
            choices=["brush", "volume", "face", "island", "object"],
            default="brush",
            help="brush follows the surface, volume reaches through walls in the same object",
        )
        p.add_argument("--radius", type=float, default=0.1, help="Brush radius in world units")
        p.add_argument("--hardness", type=float, default=0.0)
        p.add_argument(
            "--max-projection", type=float, help="Opt into nearest base face, within this distance"
        )
        if name == "edit":
            p.add_argument("--save", type=Path, help="New .blend path. Omit for preview only.")
            p.add_argument(
                "--tool", required=True, choices=["move", "inflate", "smooth", "flatten", "scale", "fair"]
            )
            for param in ("delta", "factors", "pivot", "plane-normal"):
                p.add_argument("--" + param, nargs=3, type=float)
            p.add_argument("--amount", type=float)
            p.add_argument("--iterations", type=int, default=1)
            p.add_argument("--strength", type=float, default=0.5)
    spec = importlib.util.spec_from_file_location(
        "_astra_arguments", Path(__file__).resolve().with_name("commands.py")
    )
    extension = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extension)
    extension.add_commands(commands)
    return parser.parse_args(argv)


def run(args):
    # Also works after extracting the extension ZIP under a differently named folder.
    import bpy

    root = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("_astra_local", root / "__init__.py")
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = pkg
    spec.loader.exec_module(pkg)
    from _astra_local.edit import apply, pick
    from _astra_local.observe import compare, observe

    c = bpy.context
    out = args.output.resolve()
    if args.command not in ("compare", "edit", "observe", "pick"):
        from _astra_local.commands import execute_command

        return execute_command(c, args)
    if args.command == "compare":
        return compare(args.before, args.after, out)
    if not bpy.data.filepath or Path(bpy.data.filepath).resolve() != args.blend.resolve():
        raise ValueError("Blender did not open the requested input file.")
    if args.command == "observe":
        info = observe(
            c,
            out,
            views=args.views,
            size=args.size,
            objects=args.objects,
            geometry=args.geometry,
            padding=args.padding,
            reference=args.reference,
            layers=not args.no_layers,
        )
        return dict(
            output=str(out),
            sheet=str(out / "sheet.png"),
            views=list(info["frames"]),
            signature=info["signature"],
            objects=len(info["objects"]),
            warnings=info["warnings"],
        )
    sel = pick(
        c,
        args.source,
        args.view,
        args.at,
        mode=args.mode,
        radius=args.radius,
        hardness=args.hardness,
        expect=args.expect,
        max_projection=args.max_projection,
    )
    result = dict(output=str(out), selection=sel.report())
    if args.command == "pick":
        sel.preview(out)
        return result
    from _astra_local.commands import save_as, save_path

    save = save_path(args)
    result["edit"] = apply(
        c,
        sel,
        args.tool,
        delta=args.delta,
        amount=args.amount,
        factors=args.factors,
        pivot=args.pivot,
        strength=args.strength,
        iterations=args.iterations,
        plane_normal=args.plane_normal,
        output=out,
    )
    result["comparison"] = str(out / "comparison.png")
    result["saved"] = save_as(save)
    return result


def external(args):
    # The API client only runs in system Python. No bpy imports or API key in a Blender process.
    root = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("_astra_client", root / "__init__.py")
    package = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = package
    spec.loader.exec_module(package)
    from _astra_client.studio import judge, preference

    if args.command == "refine":
        from _astra_client.studio import refine

        return refine.run(args)
    if args.command == "profile":
        return preference.summary(preference.read_profile(args.path))
    if args.command == "prefer":
        return preference.run(args)
    return judge.run(args)


def main(argv):
    args = arguments(argv)
    if args.command in ("judge", "prefer", "profile", "refine"):
        try:
            print(json.dumps(external(args), ensure_ascii=False, indent=2, allow_nan=False))
            return 0
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            message = (
                str(exc)
                if isinstance(exc, (OSError, RuntimeError, ValueError))
                else "Inconsistent review data"
            )
            print("Astra: " + message, file=sys.stderr)
            return 1
    cmd = [os.environ.get("BLENDER", "blender"), "--background", "--factory-startup", "--disable-autoexec"]
    if getattr(args, "blend", None) is not None:
        if not args.blend.is_file():
            raise SystemExit(f"Missing .blend file: {args.blend}")
        cmd.append(str(args.blend.resolve()))
    cmd += [
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve()),
        "--",
        "--astra-worker",
        *argv,
    ]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OPENAI_")}
    if (args.command in ("fit", "fit-recheck") and args.backend == "opencv") or (
        args.command == "turnaround" and args.clearance
    ):
        # Do not resolve symlinks here. A venv selects packages by the path to its executable.
        env["ASTRA_FIT_PYTHON"] = os.path.abspath(sys.executable)
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except FileNotFoundError:
        raise SystemExit("Blender not found. Set BLENDER to its executable path.")
    messages = [line[len(PREFIX) :] for line in proc.stdout.splitlines() if line.startswith(PREFIX)]
    if proc.returncode or not messages:
        sys.stderr.write(proc.stdout)
        return proc.returncode or 1
    print(json.dumps(json.loads(messages[-1]), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1 :][:1] == ["--astra-worker"]:
        payload = run(arguments(sys.argv[sys.argv.index("--") + 2 :]))
        print(PREFIX + json.dumps(payload, allow_nan=False), flush=True)
    else:
        sys.exit(main(sys.argv[1:]))
