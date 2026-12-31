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


class AgentParser(argparse.ArgumentParser):
    """Keep errors machine-readable even before a command is selected."""

    def error(self, message):
        issue = dict(code="invalid_arguments", command=self.prog, message=message)
        self.exit(2, json.dumps(dict(ok=False, error=issue)) + "\n")


def arguments(argv):
    parser = AgentParser(description="Astra Modeler • plan hair, construct, compare and animate characters")
    commands = parser.add_subparsers(dest="command", required=True)
    spec = importlib.util.spec_from_file_location(
        "_astra_arguments", Path(__file__).resolve().with_name("commands.py")
    )
    extension = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extension)
    extension.add_commands(commands)
    return parser.parse_args(argv)


def _package():
    # Also works after extracting the extension ZIP under a differently named folder.
    root = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("_astra_local", root / "__init__.py")
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = pkg
    spec.loader.exec_module(pkg)


def run(args):
    _package()
    if args.command == "opinion":
        from _astra_local.atelier.ballot import check

        return check(args.folder, args.ballot)

    import bpy
    from _astra_local.commands import execute_command

    return execute_command(bpy.context, args)


ERROR = "ASTRA_ERROR "
EXPECTED = (OSError, ValueError, KeyError, TypeError, OverflowError, RuntimeError)


def failure(exc):
    return dict(ok=False, error=getattr(exc, "issue", dict(code="invalid_input", message=str(exc))))


def main(argv):
    args = arguments(argv)
    try:
        if args.command == "opinion":
            result = run(args)
        else:
            _package()
            if args.command == "workflow":
                from _astra_local.atelier.workflows.workflow_cli import run as workflow

                result = workflow(args)
            elif args.command == "revise":
                from _astra_local.atelier.pack_edit import run as revise

                result = revise(args)
            else:
                from _astra_local.atelier.preflight import check

                result = check(args)
        if args.command in ("opinion", "doctor", "revise") or (
            args.command == "workflow" and args.action not in ("inspect", "locate")
        ):
            print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
            return 0
    except EXPECTED as exc:
        print(json.dumps(failure(exc), allow_nan=False), file=sys.stderr)
        return 2
    cmd = [os.environ.get("BLENDER", "blender"), "--background", "--factory-startup", "--disable-autoexec"]
    if getattr(args, "blend", None) is not None:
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
    except OSError as exc:
        print(
            json.dumps(
                dict(
                    ok=False,
                    error=dict(
                        code="blender_launch", message=f"{exc}. Set BLENDER to its executable path."
                    ),
                )
            ),
            file=sys.stderr,
        )
        return 2
    errors = [line[len(ERROR) :] for line in proc.stdout.splitlines() if line.startswith(ERROR)]
    if errors:
        print(errors[-1], file=sys.stderr)
        return proc.returncode or 1
    messages = [line[len(PREFIX) :] for line in proc.stdout.splitlines() if line.startswith(PREFIX)]
    if proc.returncode or not messages:
        print(
            json.dumps(dict(ok=False, error=dict(code="blender_process", message=proc.stdout[-2400:]))),
            file=sys.stderr,
        )
        return proc.returncode or 1
    print(json.dumps(json.loads(messages[-1]), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1 :][:1] == ["--astra-worker"]:
        try:
            payload = run(arguments(sys.argv[sys.argv.index("--") + 2 :]))
        except EXPECTED as exc:
            print(ERROR + json.dumps(failure(exc), allow_nan=False), flush=True)
            raise
        print(PREFIX + json.dumps(payload, allow_nan=False), flush=True)
    else:
        sys.exit(main(sys.argv[1:]))
