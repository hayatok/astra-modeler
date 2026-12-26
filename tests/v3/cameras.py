# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure a model with the fixed cameras from the earlier illustration exercise."""

import hashlib
import json
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blank" / "public"))
from studio import VIEWS, studio


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def main(src, out, views):
    src = Path(src).resolve()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows = {}
    for key in views or ("front", "side", "portrait"):
        bpy.ops.wm.open_mainfile(filepath=str(src), load_ui=False, use_scripts=False)
        scene = studio(key, 1024, 12)
        scene.render.use_compositing = False
        scene.render.use_sequencer = False
        target = out / (key + ".png")
        scene.render.filepath = str(target)
        bpy.ops.render.render(write_still=True)
        rows[key] = dict(
            blend=sha(src),
            camera=sha(ROOT / "blank" / "public" / "studio.py"),
            height=1024,
            samples=12,
            seed=124,
            bpy=bpy.app.version_string,
            view=VIEWS[key],
            png=sha(target),
        )
        (out / "renders.json").write_text(json.dumps(rows, indent=2) + "\n")
        print("FRAME", key, flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    main(*args[:2], args[2:])
