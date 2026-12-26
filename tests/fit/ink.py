# SPDX-License-Identifier: GPL-3.0-or-later
"""Study whether an apparent improvement survives the thickness of a cel outline.

Run from the repository root, with ASTRA_TEST_CV_PYTHON pointing to the OpenCV venv:
blender -b --factory-startup --disable-autoexec model.blend --python-exit-code 1 \
  -P tests/fit/ink.py -- Lyra PROJECT GUIDE NEW_OUTPUT_FOLDER
This experiment only changes the in-memory evaluation of a separate Blender process.
"""

import json
import os
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.fit.backend import Backend
from astra_modeler.fit.guide import Guide
from astra_modeler.fit.session import create
from astra_modeler.observe import dump, fresh
from astra_modeler.registration import image_data
from astra_modeler.spec import Project, digest, fingerprint, read
from astra_modeler.studio import session, verify

SCALES = (1.0, 0.0, 0.5, 1.5, 2.0)
TOLERANCES = (1, 2, 3, 4, 5)


def binary(folder, target, kind):
    pixels, _ = image_data(folder / (target + "." + kind + ".png"))
    return pixels[:, :, 0] > 127


def inspect(folder, backend, guide, reference):
    """Replay each saved mask at five tolerances, without changing the primary metric."""
    report = read(folder / "fit.json")
    base = report["candidates"][0]
    stats = {}
    src = folder / "base"
    for t in guide.targets:
        if t["goal"] != "contour":
            continue
        key = t["id"]
        mask = binary(src, key, "mask")
        valid = binary(src, key, "valid")
        model = binary(src, key, "model")
        if key not in reference:
            reference[key] = (mask, valid, model)
        m, v, original = reference[key]
        assert np.array_equal(m, mask) and np.array_equal(v, valid)
        templates = [dict(t, id="t" + str(n), tolerance=n) for n in TOLERANCES]
        arrays = {}
        for i in range(len(templates)):
            arrays.update({f"target{i}": mask, f"valid{i}": valid, f"model{i}": model})
        values, _ = backend.run(templates, arrays)
        entry = base["targets"][key]
        if entry["status"] != "measured":
            raise ValueError("Choose a measurable contour region")
        f1 = [values[t["id"]]["f1"] for t in templates]
        if t["tolerance"] in TOLERANCES:
            assert abs(f1[TOLERANCES.index(t["tolerance"])] - entry["f1"]) < 1e-6
        stats[key] = dict(
            mask_sha256=base["files"][key + ".model.png"],
            changed_pixels=int((model != original).sum()),
            iou=entry["iou"],
            contour_px=entry["contour_px"],
            p95_px=entry["p95_px"],
            f1=f1,
        )
    if not stats:
        raise ValueError("This study needs at least one contour target")
    return dict(fit=report["id"], targets=stats)


def run(subject, project, path, output):
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("Open a saved stage in a separate background Blender process")
    original = digest(bpy.data.filepath)
    ctx = bpy.context
    stage, _ = verify.locate(ctx, subject, "Astra • " + subject + " • Cel")
    row = session.source(ctx, subject)
    ctx.window.scene = stage
    mods = []
    for obj in stage.objects:
        if obj.type != "MESH" or not obj.get("astra_piece"):
            continue
        m = obj.modifiers.get("Astra • Ink")
        if m and m.type == "SOLIDIFY" and m.show_viewport and m.use_flip_normals and not m.use_rim:
            mods.append((m, m.thickness))
    if not mods:
        raise ValueError("No visible Astra outline modifiers")
    backend = Backend("opencv", os.environ["ASTRA_TEST_CV_PYTHON"])
    guide = Guide(Project.load(Path(project).resolve()), Path(path).resolve())
    info = dict(
        file=original,
        name=subject,
        recipe=fingerprint(row),
        frame=stage.frame_current,
        modifiers=len(mods),
        tolerances_px=list(TOLERANCES),
        runs=[],
    )
    reference = {}
    with fresh(output) as directory:
        try:
            for scale in SCALES:
                for m, value in mods:
                    m.show_viewport = bool(scale)
                    m.thickness = value * scale if scale else value
                ctx.view_layer.update()
                folder = directory / f"line-{scale:.1f}"
                create(ctx, row, folder, guide, backend, stage=stage.name)
                data = inspect(folder, backend, guide, reference)
                info["runs"].append(dict(scale=scale, **data))
        finally:
            for m, value in mods:
                m.show_viewport = True
                m.thickness = value
            ctx.view_layer.update()
        assert all(m.show_viewport and m.thickness == v for m, v in mods)
        assert digest(bpy.data.filepath) == original
        info.update(backend=backend.info, blender=bpy.app.version_string)
        info["id"] = fingerprint(info)
        dump(directory / "ink.json", info)
    print("ASTRA INK", json.dumps(dict(name=subject, sha256=original, id=info["id"])))


if __name__ == "__main__":
    run(*sys.argv[sys.argv.index("--") + 1 :])
