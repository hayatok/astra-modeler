# SPDX-License-Identifier: GPL-3.0-or-later
"""Entrypoint for a local, isolated Blender process launched by the sidebar."""

import importlib.util
import os
import sys
from pathlib import Path


def work():
    import bpy

    if not bpy.app.background:
        raise RuntimeError("Use a separate background Blender")
    location = Path(__file__).resolve().parents[1] / "__init__.py"
    spec = importlib.util.spec_from_file_location("_astra_job", location)
    pkg = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = pkg
    spec.loader.exec_module(pkg)
    from _astra_job.agent import arguments
    from _astra_job.commands import execute_command
    from _astra_job.fit import progress
    from _astra_job.fit.task import ACTIONS, atomic
    from _astra_job.spec import read

    path = Path(sys.argv[sys.argv.index("--") + 1])
    workdir = path.parent

    def notify(fraction, label):
        atomic(workdir / "progress.json", dict(fraction=fraction, label=label))

    try:
        notify(0.01, "Reading job inputs")
        argv = read(path)["arguments"]
        if argv[0] not in ACTIONS:
            raise ValueError("Unsupported task")
        if not bpy.app.binary_path:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            snapshot = workdir / "snapshot.blend"
            if snapshot.is_file():
                bpy.ops.wm.open_mainfile(filepath=str(snapshot), load_ui=False, use_scripts=False)
        with progress.reporting(notify):
            if argv[0] == "probe":
                from _astra_job.fit.backend import Backend

                notify(0.35, "Checking OpenCV environment")
                result = Backend(argv[1], os.environ.get("ASTRA_FIT_PYTHON")).probe()
            else:
                args = arguments([*argv, "-o", str(workdir / "result")])
                result = execute_command(bpy.context, args)
            notify(0.99, "Finishing")
            atomic(workdir / "done.json", result)
    except BaseException as exc:
        atomic(workdir / "failure.json", dict(message=(str(exc) or type(exc).__name__)[:800]))
        raise


if __name__ == "__main__":
    work()
