# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end sidebar test with an external figure from the source repository, arbitrary output and trusted OpenCV Python.

ASTRA_TEST_CV_PYTHON=... blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
    -P tests/fit/finished.py -- /path/to/new/output
"""

import os
import sys
from pathlib import Path

import addon_utils
import bpy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from astra_modeler.character.construct import construct
from astra_modeler.fit.pick import selection
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.spec import read
from astra_modeler.studio import session


def run(out, *, shape=False):
    out.mkdir()
    ctx = bpy.context
    src = ctx.scene
    src.astra.folder = str(out)
    c, f, a = src.astra_character, src.astra_fit, src.astra_surface
    row = read(ROOT / "examples/inputs/character/courier.json")["character"][0]
    with Changes(ctx) as txn:
        construct(ctx, txn, [row])
        txn.commit()
    c.name = row["name"]
    a.style, a.rig, a.stroke = "cel", True, 1
    op = bpy.ops.astra

    def done(status):
        assert status == {"FINISHED"}, (status, ctx.scene.astra_fit.status)

    f.project = str(ROOT / "examples/inputs/character/project.json")
    f.guide = str(ROOT / "examples/inputs/fit/hair.json")
    f.backend, f.stability, f.after_finish = "opencv", True, True
    if shape:
        f.shape = True
        done(op.fit_locks(action="all"))
        expected = ["Crest", "Parting", "Wispy"]
    else:
        f.flow = True
        done(op.fit_locks(action="only", key="Crest"))
        done(op.fit_locks(action="toggle", key="Wispy"))
        expected = ["Crest", "Wispy"]
    assert selection(f) == expected
    done(op.surface(action="stage"))
    original = ctx.scene
    assert original.astra_fit.shape == shape and original.astra_fit.flow != shape
    base = Path(original.astra_fit.post)
    before = read(base / "recheck.json")
    assert before["against"] == "recipe" and before["stage"]["rigs"]
    done(op.fit(action="baseline"))
    assert Path(f.finish_base) == base
    done(op.fit_locks(action="source"))
    assert ctx.scene == src and selection(f) == expected
    assert f.shape == shape and f.flow != shape
    done(op.fit(action="suggest"))
    folder = Path(f.folder)
    report = read(folder / "fit.json")
    assert report["selected_locks"] == selection(f) and report["solver"] == (
        "shape" if shape else "contour_flow"
    )
    assert "cv2" not in sys.modules and session.source(ctx, c.name) == row
    if shape:
        assert report["candidates"][0]["shape"]["probes"] > 0
    else:
        assert {x["method"] for x in report["candidates"][0]["targets"]["fringe"]["flow"].values()} == {
            "lucas_kanade",
            "normal",
        }
    choices = read(folder / "plan.json")["candidates"]
    assert choices and all(set(x["patch"]["hair"]["locks"]) <= set(selection(f)) for x in choices)
    done(op.fit(action="transfer"))
    studio = src.astra_studio
    studio.size, studio.samples, studio.views = 320, 4, "quick"
    done(op.studio(action="render"))
    rendered = Path(studio.folder)
    assert session.source(ctx, c.name) == row
    studio.pick = choices[0]["id"]
    done(op.studio(action="apply"))
    assert session.source(ctx, c.name) != row
    done(op.surface(action="stage"))
    assert ctx.scene not in (original, src) and original.name in bpy.data.scenes
    target = Path(ctx.scene.astra_fit.post)
    result = read(target / "recheck.json")
    assert ctx.scene.astra_fit.shape == shape
    if shape:
        assert any("width" in lock for lock in choices[0]["patch"]["hair"]["locks"].values())
    assert result["against"] == "stage" and result["candidate"] == choices[0]["id"]
    assert result["reports"]["study"] == report["id"]
    assert result["stage"]["rigs"] == before["stage"]["rigs"]
    assert len(result["angles"]) == 12 and len(before["angles"]) == 12
    measured = [a for a in result["angles"] if a["ratio"] is not None]
    assert measured and any(a["before"] is not None for a in measured)
    assert all(0 <= a["visible"] <= a["bare"] for a in measured)
    assert any(a["without_ink"] is not None for a in measured)
    assert not result["context_warnings"], result["context_warnings"]
    assert result["targets"]["fringe"]["after_gain"]["contour_px"] > 0
    assert "cv2" not in sys.modules and not list(out.glob(".astra-*"))
    print("SELECTED FINISH", selection(f), result["candidate"], result["status"], result["warnings"])
    dump(out / "paths.json", dict(base=base.name, fit=folder.name, studio=rendered.name, post=target.name))


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert addon_utils.enable("astra_modeler", default_set=True)
    try:
        bpy.context.preferences.addons["astra_modeler"].preferences.fit_python = os.environ[
            "ASTRA_TEST_CV_PYTHON"
        ]
        run(Path(sys.argv[-1]).absolute(), shape="--shape" in sys.argv)
    finally:
        addon_utils.disable("astra_modeler", default_set=True)
