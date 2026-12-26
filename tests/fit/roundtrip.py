# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct a known eye-spacing change from projected mesh masks in a clean scene.

blender -b --factory-startup --python-exit-code 1 -P tests/fit/roundtrip.py
"""

import json
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import astra_modeler
from astra_modeler.character.construct import construct
from astra_modeler.character.templates import recipe
from astra_modeler.fit import capture, service
from astra_modeler.fit.ui import check_transfer, transfer
from astra_modeler.images import png
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.projection import World
from astra_modeler.spec import read
from astra_modeler.studio import records, session
from astra_modeler.surface import stage

C = bpy.context


def build(row):
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()


def trial(root):
    row = recipe(name="Control", part="head", quality="draft")
    goal = dict(row, face=dict(row["face"], spacing=0.967))
    camera = dict(view="front", center=[0, 0, 0], scale=480, width=512, height=260)
    targets = []
    with session.temporary(C):
        build(goal)
        world = World(C, paint=False)
        _, ids, _ = capture.project_view(world, camera)
        ref = np.full((*ids.shape, 3), 255, np.uint8)
        for side, color, x in (("R", "255573", 45), ("L", "256769", 265)):
            match = "Face." + side + ".Eye.Iris"
            mask = ids == (world.scene.names.index("Control." + match) + 1)
            assert mask.sum() > 80
            ref[mask] = list(bytes.fromhex(color))
            targets.append(
                dict(
                    id="iris" + side,
                    ref="front",
                    match=match,
                    roi=[x, 40, 206, 155],
                    goal="center",
                    source=dict(colors=[color], radius=0),
                )
            )
        png(root / "design.png", ref)
    dump(
        root / "fit-guide.json",
        dict(format="astra-fit-1", part="eyes", adjust=["spacing"], targets=targets),
    )
    dump(
        root / "project.json",
        dict(
            references=[
                dict(
                    id="front",
                    image="design.png",
                    view="front",
                    center=camera["center"],
                    scale=camera["scale"],
                )
            ]
        ),
    )
    build(row)
    s = C.scene.astra_fit
    c = C.scene.astra_character
    c.name = "Control"
    C.scene.astra.folder = str(root / "out")
    s.project = str(root / "project.json")
    s.guide = str(root / "fit-guide.json")
    original = C.scene
    ids = stage._ids()
    s.rounds = 2
    assert bpy.ops.astra.fit(action="suggest") == {"FINISHED"}
    folder = Path(s.folder)
    report = read(folder / "fit.json")
    print(
        "FIT CHECK",
        [
            (item["id"], item["blocked"], item["reasons"], item["targets"]["irisL"]["center_px"])
            for item in report["candidates"]
        ],
    )
    assert C.scene == original and stage._ids() == ids
    assert session.source(C, c.name) == row
    assert not list(root.rglob(".astra-*"))
    selection = read(folder / "plan.json")
    # The intended spacing itself can occlude an eye on a turned head. Confirm
    # geometric recovery separately from admissibility of the rendered choice.
    solved = report["candidates"][1]
    assert abs(solved["patch"]["face"]["spacing"] - 0.967) < 0.005
    assert solved["targets"]["irisL"]["center_px"] < 0.4
    assert all(
        c["eligible"] == (c["id"] in [e["id"] for e in selection["candidates"]])
        for c in report["candidates"]
    )
    approved = selection["candidates"][-1]
    assert 0.967 - 0.005 <= approved["patch"]["face"]["spacing"] < 1
    assert set(approved["patch"]["face"]) == {"spacing"}
    assert bpy.ops.astra.fit(action="transfer") == {"FINISHED"}
    studio = C.scene.astra_studio
    assert studio.part == "eyes" and read(studio.plan) == selection
    dump(folder / "plan.json", dict(selection, source="changed"))
    try:
        transfer(C, s)
    except ValueError:
        pass
    else:
        raise AssertionError("Modified plan was accepted")
    dump(folder / "plan.json", selection)
    s.rounds = 1
    try:
        check_transfer(C)
    except ValueError:
        pass
    else:
        raise AssertionError("Changed Fit inputs were ignored at render")
    s.rounds = 2
    studio.size = 128
    studio.samples = 1
    studio.views = "quick"
    assert bpy.ops.astra.studio(action="render") == {"FINISHED"}
    assert C.scene == original and stage._ids() == ids
    assert session.source(C, c.name) == row
    study = records.Study(Path(studio.folder))
    studio.pick = approved["id"]
    assert s.sent_study_id == study.id
    old = studio.folder
    studio.folder = str(root)
    try:
        check_transfer(C, apply=True, study=study)
    except ValueError:
        pass
    else:
        raise AssertionError("Unlinked comparison was accepted")
    studio.folder = old
    s.preserve = False
    try:
        check_transfer(C, apply=True)
    except ValueError:
        pass
    else:
        raise AssertionError("Changed Fit inputs were ignored at apply")
    s.preserve = True
    assert bpy.ops.astra.studio(action="apply") == {"FINISHED"}
    assert session.source(C, c.name) == study.rows[approved["id"]]
    try:
        transfer(C, s)
    except ValueError:
        pass
    else:
        raise AssertionError("Stale Fit accepted")
    assert s.study == str(folder)
    s.after_finish = True
    assert bpy.ops.astra.surface(action="stage") == {"FINISHED"}
    saved = C.scene
    assert saved != original and saved.astra_fit.post, saved.astra_fit.status
    verified = read(Path(saved.astra_fit.post) / "recheck.json")
    assert verified["candidate"] == approved["id"] and verified["reports"]["study"] == report["id"]
    assert verified["stage"]["ink"]["count"]
    print("AUTOMATIC FINISH RECHECK", verified["candidate"], verified["status"])
    C.scene.astra.folder = str(root / "stage")
    settings = C.scene.astra_fit
    settings.project = s.project
    settings.guide = s.guide
    assert bpy.ops.astra.fit(action="measure") == {"FINISHED"}
    report2 = read(Path(settings.folder) / "fit.json")
    assert (
        report2["stage"] == saved.name and C.scene == saved and report2["candidates"][0]["checks"] is None
    )
    assert not (Path(settings.folder) / "plan.json").exists()
    # Replacing the drawing at its original path must invalidate even an open stage.
    assert not service.stale(C.scene)
    drawing = root / "design.png"
    drawing.replace(root / "design-original.png")
    drawing.write_bytes(b"changed")
    assert "design.png" in service.stale(C.scene, verify=True)
    service._observe()
    assert "design.png" in service.stale(C.scene)
    assert "design.png" in service.stale(C.scene, post=True)
    print("ASTRA FIT ROUND TRIP", json.dumps(approved))


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    astra_modeler.register()
    try:
        with tempfile.TemporaryDirectory() as temp:
            trial(Path(temp))
    finally:
        astra_modeler.unregister()
    assert not hasattr(C.scene, "astra_fit")
