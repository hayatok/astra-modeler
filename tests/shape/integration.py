# SPDX-License-Identifier: GPL-3.0-or-later
"""Run both proposal modes from Blender operators, including transfer and stale-input guards."""
# ruff: noqa: E402

import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
from project import drawings

from astra_modeler.character.construct import construct
from astra_modeler.fit import pick, service
from astra_modeler.fit.ui import transfer, validated
from astra_modeler.motion import Changes
from astra_modeler.spec import read
from astra_modeler.studio import session

C = bpy.context


def expect_stale(s):
    try:
        validated(C, s)
    except ValueError:
        return
    raise AssertionError("Accepted a study after the method or lock selection changed")


def exercise(root, part, index):
    drawings(root, part, index, "pilot")
    folder = root / f"{part}{index + 1:02}"
    source = folder / "input"
    row = read(source / "recipe.json")["character"][0]
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()
    C.scene.astra_character.name = row["name"]
    C.scene.astra.folder = str(folder / "reports")
    s = C.scene.astra_fit
    s.project = str(source / "project.json")
    s.guide = str(source / "not-yet-created.json")
    assert not s.part_hint
    s.guide = str(source / "recipe.json")
    assert not s.part_hint
    invalid = folder / "unfinished.json"
    invalid.write_text("{", encoding="utf-8")
    s.guide = str(invalid)
    assert not s.part_hint
    s.guide = str(source / "guide.json")
    assert s.part_hint == part
    s.backend = "opencv"
    s.stability = True
    s.shape = True
    s.flow = True
    assert not s.shape
    s.shape = True
    assert not s.flow
    if part == "hair":
        assert bpy.ops.astra.fit_locks(action="only", key="Wispy") == {"FINISHED"}
        assert pick.selection(s) == ["Wispy"]
    before = service.form(C.scene, "suggest")
    assert bpy.ops.astra.fit(action="suggest") == {"FINISHED"}
    assert s.folder and s.has_plan, s.status
    folder = Path(s.folder)
    report = read(folder / "fit.json")
    assert report["solver"] == "shape" and report["stability_px"] == 1
    assert service.form(C.scene, "suggest") == before
    assert report["candidates"][0]["shape"]["probes"] > 0
    eligible = [i for i in report["candidates"] if i["eligible"]]
    assert 1 <= len(eligible) <= 2
    for entry in eligible:
        assert not entry["blocked"] and not entry["reasons"] and entry["changes"]
        assert set(entry["checks"].values()) == {"pass"}
        assert entry["stability"]["passes"] == entry["stability"]["total"] == (81 if part == "hair" else 9)
        if part == "hair":
            assert set(entry["patch"]["hair"]["locks"]) == {"Wispy"}
            assert all(c["lock"] == "Wispy" and c["axis"] != 1 for c in entry["changes"])
        else:
            assert "gaze" not in entry["patch"]["face"]
    best = max(eligible, key=lambda t: t["comparisons"][0]["mean_gain_units"])
    if part == "hair":
        assert "width" in best["patch"]["hair"]["locks"]["Wispy"]
    else:
        assert "iris" in best["patch"]["face"] and "eyes" in best["patch"]["face"]
    assert session.source(C, row["name"]) == row
    path, plan = validated(C, s)
    assert plan["report"] == report["id"] and len(plan["candidates"]) == len(eligible)
    transfer(C, s)
    assert Path(C.scene.astra_studio.plan) == path
    s.shape = False
    expect_stale(s)
    s.shape = True
    assert session.source(C, row["name"]) == row
    s.guide = ""
    assert not s.shape and not s.flow
    expect_stale(s)
    print("SHAPE INTEGRATION", part, folder, flush=True)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert addon_utils.enable("astra_modeler", default_set=True)
    try:
        C.preferences.addons["astra_modeler"].preferences.fit_python = os.environ["ASTRA_TEST_CV_PYTHON"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(sys.argv[sys.argv.index("--") + 1]).resolve() if "--" in sys.argv else Path(tmp)
            for part, index in (("eyes", 2), ("hair", 1)):
                with session.temporary(C):
                    exercise(root, part, index)
    finally:
        addon_utils.disable("astra_modeler", default_set=True)
