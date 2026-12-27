# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender sidebar → child Blender → optional OpenCV → explicit Studio approval."""

import os
import sys
import tempfile
from pathlib import Path

import addon_utils
import bpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from occlusion import LOCKS, make
from study import prepare, trial

from astra_modeler.character.construct import construct
from astra_modeler.fit import pick, service
from astra_modeler.fit.ui import check_transfer
from astra_modeler.motion import Changes
from astra_modeler.observe import dump
from astra_modeler.spec import digest, fingerprint, read
from astra_modeler.studio import session

C = bpy.context


def build(row, root):
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()
    C.scene.astra_character.name = row["name"]
    C.scene.astra.folder = str(root / "out")
    return C.scene.astra_fit


def run(action):
    assert bpy.ops.astra.fit(action=action) == {"FINISHED"}
    assert service.active() is None and "cv2" not in sys.modules


def reject(*, apply=False):
    try:
        check_transfer(C, apply=apply)
    except ValueError:
        return
    raise AssertionError("A stale plan was accepted")


def masks(root):
    folder = root / "depth"
    folder.mkdir()
    row, goal, lock = trial("face", 0, "test")
    prepare(folder, "face", 0, goal, lock)
    raw = read(folder / "guide.json")
    raw["targets"][0]["role"] = "guard"
    raw["targets"][-1]["role"] = "report"
    dump(folder / "guide.json", raw)
    s = build(row, folder)
    s.project = str(folder / "project.json")
    s.guide = str(folder / "guide.json")
    s.backend = "opencv"
    s.stability = True
    s.shape = True
    s.depth = True
    assert s.depth and not s.flow and not s.shape and s.part_hint == "face"
    s.flow = True
    assert s.flow and not s.depth
    s.depth = True
    original = C.scene
    with session.temporary(C):
        dst = C.scene.astra_fit
        pick.copy_inputs(s, dst)
        assert dst.depth and not (dst.flow or dst.shape)
    run("suggest")
    report = read(Path(s.folder) / "fit.json")
    assert original == C.scene and s.has_plan and not s.detached, s.status
    assert report["solver"] == "depth" and report["depth"]["angled"] == ["cam1m0"]
    assert len(report["depth"]["pairs"]) == 1
    for choice in report["candidates"][1:]:
        if choice["eligible"]:
            stats = choice["stability"]
            assert stats["total"] == stats["passes"] == 81 and "shifts" not in choice["targets"]["cam2m0"]
            assert set(choice["patch"]["face"]) <= {"nose", "lip_depth", "chin_depth"}
    run("transfer")
    assert check_transfer(C) and not s.sent_turn
    s.depth = False
    reject()
    s.depth = True
    assert check_transfer(C)
    assert session.source(C, row["name"]) == row
    print("TURN DEPTH PASS", flush=True)


def hair(root):
    row = make(1)
    folder = root / "hair"
    s = build(row, folder)
    s.turn_preset = "arc"
    s.turn_size = 160
    for ob in C.scene.objects:
        ob.select_set(ob.name.removeprefix(row["name"] + ".Hair.") in LOCKS)
    selected = set(C.selected_objects)
    run("angle_locks")
    assert set(s.turn_locks.split()) == set(LOCKS)
    s.turn_check = True
    s.backend = "builtin"  # The opt-in hair tool uses the configured external Python independently.
    s.turn_smooth = True
    run("turnaround")
    assert selected == set(C.selected_objects) and session.source(C, row["name"]) == row
    path = Path(s.turn_folder)
    assert not s.detached and s.turn_ready, s.status
    data = read(path / "turnaround.json")
    assert len(data["frames"]) == 5 and s.turn_id == data["id"]
    report = read(path / "clearance.json")
    assert report["stop"] == "proposal" and report["backend"]["opencv"]
    alt = read(path / "option/turnaround.json")
    for a, b in zip(data["frames"], alt["frames"]):
        assert a["camera"] == b["camera"]
        assert a["sha256"] == digest(path / (a["id"] + ".png"))
    run("angle_plan")
    studio = C.scene.astra_studio
    assert s.sent_turn and studio.part == "hair" and not studio.manual and check_transfer(C)
    s.turn_locks = "Crest"
    reject()
    run("angle_locks")
    assert check_transfer(C)
    for file, key in (
        ("option/turnaround.json", "region"),
        ("clearance.json", "stop"),
        ("turnaround.json", "size"),
        ("plan.json", "report"),
    ):
        p = path / file
        initial = p.read_bytes()
        dump(p, {**read(p), key: "changed"})
        reject()
        p.write_bytes(initial)
        assert check_transfer(C)
    studio.size = 128
    studio.samples = 1
    studio.views = "quick"
    assert bpy.ops.astra.studio(action="render") == {"FINISHED"}
    assert session.source(C, row["name"]) == row
    assert check_transfer(C, apply=True)
    s.turn_pitch = 14
    reject(apply=True)
    s.turn_pitch = 0
    studio.pick = "clear"
    assert bpy.ops.astra.studio(action="apply") == {"FINISHED"}
    assert fingerprint(session.source(C, row["name"])) == alt["source"]
    assert not s.study
    reject()
    print("TURN CLEARANCE PASS", flush=True)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert addon_utils.enable("astra_modeler", default_set=True)
    try:
        C.preferences.addons["astra_modeler"].preferences.fit_python = os.environ["ASTRA_TEST_CV_PYTHON"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(sys.argv[sys.argv.index("--") + 1]).resolve() if "--" in sys.argv else Path(tmp)
            root.mkdir(parents=True, exist_ok=True)
            for case in (masks, hair):
                with session.temporary(C):
                    case(root)
            assert not list(root.rglob(".astra-*"))
    finally:
        addon_utils.disable("astra_modeler", default_set=True)
