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
        description="Astra Modeler • plan hair, construct, compare and animate characters"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    spec = importlib.util.spec_from_file_location(
        "_astra_arguments", Path(__file__).resolve().with_name("commands.py")
    )
    extension = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extension)
    extension.add_commands(commands)
    return parser.parse_args(argv)


def run(args):
    # Also works after extracting the extension ZIP under a differently named folder.
    root = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("_astra_local", root / "__init__.py")
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = pkg
    spec.loader.exec_module(pkg)
    if args.command == "opinion":
        from _astra_local.atelier.ballot import check

        return check(args.folder, args.ballot)

    import bpy
    from _astra_local.commands import execute_command

    return execute_command(bpy.context, args)


def main(argv):
    args = arguments(argv)
    if args.command == "opinion":
        try:
            print(json.dumps(run(args), ensure_ascii=False, indent=2, allow_nan=False))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SystemExit(str(exc)) from exc
        return 0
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
