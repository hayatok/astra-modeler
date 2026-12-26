# SPDX-License-Identifier: GPL-3.0-or-later
"""Recover a known lateral edit from two new projections, without changing the original."""

import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path

import addon_utils
import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.character.construct import construct
from astra_modeler.character.templates import recipe
from astra_modeler.fit import capture, pick
from astra_modeler.fit.ui import transfer
from astra_modeler.images import png
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.projection import World
from astra_modeler.spec import read
from astra_modeler.studio import session

C = bpy.context


def build(row):
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()


def trial(root, dx, partner=None):
    root.mkdir(parents=True, exist_ok=True)
    row = recipe(name="Scout", part="head", quality="draft")
    if dx > 0:
        # The short fringe clears both eyes even at steep side angles.
        row["hair"]["bangs"] = 0.78
    final = deepcopy(row)
    final["hair"]["locks"] = {"Crest": {"tip": [dx, 0, 0.012]}}
    if partner:
        final["hair"]["locks"][partner] = {"tip": [0.025, 0, 0.02]}
    refs, targets = [], []
    with session.temporary(C):
        build(final)
        world = World(C, paint=False)
        for key, view in [("straight", "front"), ("angled", dict(yaw=26, pitch=3, roll=8))]:
            camera = dict(view=view, center=[0, 0, 0.27], scale=380, width=432, height=402)
            _, ids, _ = capture.project_view(world, camera)
            ref = np.full((*ids.shape, 3), 255, np.uint8)
            for lock, color in zip(final["hair"]["locks"], ("304050", "706040")):
                mask = ids == world.scene.names.index("Scout.Hair." + lock) + 1
                assert mask.sum() > 100
                ref[mask] = list(bytes.fromhex(color))
                targets.append(
                    dict(
                        id=key if lock == "Crest" else key + lock,
                        ref=key,
                        match="Hair." + lock,
                        goal="contour",
                        source=dict(colors=[color], radius=0),
                    )
                )
            png(root / (key + ".png"), ref)
            refs.append(
                dict(id=key, image=key + ".png", view=view, center=camera["center"], scale=camera["scale"])
            )
    dump(root / "project.json", dict(references=refs))
    dump(root / "hair.json", dict(format="astra-fit-1", part="hair", targets=targets))
    build(row)
    C.scene.astra_character.name = "Scout"
    C.scene.astra.folder = str(root / "out")
    s = C.scene.astra_fit
    s.project, s.guide = str(root / "project.json"), str(root / "hair.json")
    s.backend = "opencv"
    s.flow = True
    s.stability = True
    assert bpy.ops.astra.fit_locks(action="only", key="Crest") == {"FINISHED"}
    if partner:
        pick.toggle(s, partner)
    assert pick.selection(s) == list(final["hair"]["locks"])
    assert bpy.ops.astra.fit(action="suggest") == {"FINISHED"}
    data = read(Path(s.folder) / "fit.json")
    assert data["selected_locks"] == list(final["hair"]["locks"]) and data["solver"] == "contour_flow"
    for c in data["candidates"]:
        print(
            "FLOW",
            c["id"],
            c["patch"],
            c["reasons"],
            [(k, t["contour_px"], t.get("flow")) for k, t in c["targets"].items()],
            flush=True,
        )
    base = data["candidates"][0]
    for key in base["targets"]:
        assert base["targets"][key]["defects"]
    accepted = [c for c in data["candidates"] if c["eligible"]]
    full = data["candidates"][1]
    offset = full["patch"]["hair"]["locks"]["Crest"]["tip"]
    assert abs(offset[0] - dx) < 0.007 and offset[1] == 0 and abs(offset[2] - 0.012) < 0.006
    if partner:
        assert len(data["candidates"]) == 5
        assert all(not c["eligible"] for c in data["candidates"][1:3])
        assert len(accepted) == 1 and set(accepted[0]["patch"]["hair"]["locks"]) == {partner}
        assert session.source(C, "Scout") == row
        print("ASTRA FIT FLOW PARTIAL", s.folder)
        return
    if dx < 0:
        assert not accepted and "checks_failed" in full["blocked"]
        assert all(full["targets"][k]["contour_px"] < 0.4 for k in base["targets"])
        assert not (Path(s.folder) / "plan.json").exists()
        print("ASTRA FIT FLOW VETO", s.folder)
        return
    assert accepted
    best = accepted[0]
    assert best["stability"]["passes"] == 81
    tip = best["patch"]["hair"]["locks"]["Crest"]["tip"]
    assert 0.01 < tip[0] <= 0.06 and tip[1] == 0
    assert all(best["targets"][k]["contour_px"] < base["targets"][k]["contour_px"] for k in base["targets"])
    assert set(best["patch"]["hair"]["locks"]) == {"Crest"}
    assert session.source(C, "Scout") == row
    transfer(C, s)
    assert bpy.ops.astra.fit_locks(action="only", key="Wispy") == {"FINISHED"}
    try:
        transfer(C, s)
    except ValueError:
        pass
    else:
        raise AssertionError("Different lock accepted")
    print("ASTRA FIT FLOW PASSED", s.folder)
    assert "cv2" not in sys.modules


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert addon_utils.enable("astra_modeler", default_set=True)
    try:
        C.preferences.addons["astra_modeler"].preferences.fit_python = os.environ["ASTRA_TEST_CV_PYTHON"]
        with tempfile.TemporaryDirectory() as temp:
            out = Path(sys.argv[sys.argv.index("--") + 1]).absolute() if "--" in sys.argv else Path(temp)
            for dx in (0.032, -0.04):
                with session.temporary(C):
                    trial(out / ("positive" if dx > 0 else "negative"), dx)
            with session.temporary(C):
                trial(out / "mixed", -0.04, "Wispy")
    finally:
        addon_utils.disable("astra_modeler", default_set=True)
