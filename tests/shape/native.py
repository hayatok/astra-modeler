# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise a cleanly installed extension in Blender's live event loop.

Use an isolated Blender profile with the extension already enabled. Requires a trusted external
interpreter in ASTRA_TEST_CV_PYTHON, an empty new output directory and a new Blender scene.
"""
# ruff: noqa: E402

import os
import shutil
import sys
import time
import traceback
from pathlib import Path

import addon_utils
import bpy
from bl_ext.user_default import astra_modeler as ext
from bl_ext.user_default.astra_modeler import ui
from bl_ext.user_default.astra_modeler.character import ui as character_ui
from bl_ext.user_default.astra_modeler.character.construct import construct
from bl_ext.user_default.astra_modeler.fit import service
from bl_ext.user_default.astra_modeler.fit import ui as fit_ui
from bl_ext.user_default.astra_modeler.motion import Changes
from bl_ext.user_default.astra_modeler.spec import read
from bl_ext.user_default.astra_modeler.studio import session
from bl_ext.user_default.astra_modeler.studio import ui as studio_ui
from bl_ext.user_default.astra_modeler.surface import ui as surface_ui
from mathutils import Quaternion, Vector

C = bpy.context
PKG = ext.__name__
root = Path(sys.argv[sys.argv.index("--") + 1]).absolute()
root.mkdir(parents=True)
assert addon_utils.check(PKG) == (True, True)
assert PKG == service.PACKAGE
C.preferences.view.show_splash = False
addon_utils.disable(PKG, default_set=False)
for panel in (
    ui.ASTRA_PT_View,
    character_ui.ASTRA_PT_Character,
    surface_ui.ASTRA_PT_Surface,
    studio_ui.ASTRA_PT_Studio,
):
    panel.bl_options = {"DEFAULT_CLOSED"}
fit_ui.ASTRA_PT_Fit.bl_options = set()
assert addon_utils.enable(PKG, default_set=False)
C.preferences.addons[PKG].preferences.fit_python = os.environ["ASTRA_TEST_CV_PYTHON"]
window = C.window
area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
side = next(r for r in area.regions if r.type == "UI")
region = next(r for r in area.regions if r.type == "WINDOW")
space = area.spaces.active
start = time.monotonic()


def prepare():
    scene = C.scene
    assert not bpy.data.filepath and not scene.astra_fit.project
    for obj in list(scene.objects):
        if obj.type == "MESH":
            obj.hide_set(True)
    src = Path(__file__).resolve().parents[2] / "examples/fit/lyra-eye-contours.json"
    shutil.copyfile(src, root / "guide.json")
    shutil.copytree(src.parents[1] / "inputs/character", root / "character")
    row = read(root / "character" / "courier.json")["character"][0]
    with Changes(C) as txn:
        construct(C, txn, [row])
        txn.commit()
    scene.astra_character.name = row["name"]
    scene.astra.folder = str(root / "jobs")
    s = scene.astra_fit
    s.project = str(root / "character" / "project.json")
    s.guide = str(root / "guide.json")
    s.backend = "opencv"
    s.shape = s.stability = True
    assert s.shape and not s.flow and s.part_hint == "eyes"
    space.overlay.show_overlays = False
    space.shading.type = "SOLID"
    space.shading.color_type = "VERTEX"
    space.shading.show_backface_culling = True
    space.shading.show_specular_highlight = False
    rv = space.region_3d
    rv.view_perspective = "ORTHO"
    rv.view_rotation = Quaternion((1, 0, 0), 1.57079632679)
    rv.view_location = Vector((0.22, 0, 8.91))
    rv.view_distance = 2.85
    space.show_region_ui = True
    return scene, row


def snap(name):
    assert bpy.ops.screen.screenshot(filepath=str(root / (name + ".png"))) == {"FINISHED"}


def exercise():
    scene, row = prepare()
    s = scene.astra_fit
    op = bpy.ops.astra.fit
    yield 1.5
    if hasattr(side, "active_panel_category"):
        side.active_panel_category = "Astra"
    yield 1.0
    snap("ready")
    assert op(action="suggest") == {"FINISHED"}
    first = service.active()
    assert first and first.process.poll() is None
    yield 0.35
    assert op(action="cancel") == {"FINISHED"}
    while service.active():
        yield 0.15
    assert not first.root.exists() and not first.out.exists()
    assert "Cancelled" in s.status and not s.folder
    assert op(action="suggest") == {"FINISHED"}
    task = service.active()
    n = 0
    phases = []
    while service.active():
        assert service.active() == task
        n += 1
        if not phases or phases[-1] != task.label:
            phases.append(task.label)
            print("STEP", n, round(task.fraction, 3), task.label, flush=True)
        if task.fraction > 0.1 and not (root / "working.png").exists():
            snap("working")
        yield 0.25
    assert n > 3 and len(phases) >= 3 and not task.root.exists()
    assert s.has_plan and Path(s.folder) == task.out, s.status
    report = read(task.out / "fit.json")
    assert report["solver"] == "shape" and report["stability_px"] == 1
    assert report["backend"]["name"] == "opencv"
    assert "cv2" not in sys.modules
    assert session.source(C, row["name"]) == row
    assert [e["id"] for e in report["candidates"] if e["eligible"]]
    assert not service.stale(scene, verify=True)
    s.shape = False
    assert service.stale(scene, verify=True)
    s.shape = True
    assert not service.stale(scene, verify=True)
    yield 0.7
    snap("review")
    assert op(action="transfer") == {"FINISHED"}
    assert Path(scene.astra_studio.plan) == task.out / "plan.json"
    assert session.source(C, row["name"]) == row and not list((root / "jobs").glob(".astra-*"))
    print("ASYNC SHAPE PASS", bpy.app.version_string, n, len(phases), report["backend"], flush=True)
    # The viewing-angle job must keep a previously approved Studio plan intact.
    studio_plan = scene.astra_studio.plan
    s.turn_size = 146
    s.turn_preset = "orbit"
    s.turn_pitch = 11
    assert op(action="turnaround") == {"FINISHED"}
    orbit = service.active()
    assert orbit and orbit.process.poll() is None
    ticks = 0
    while service.active():
        assert service.active() == orbit
        ticks += 1
        yield 0.1
    assert ticks > 1 and Path(s.turn_folder) == orbit.out and not orbit.root.exists(), s.status
    board = read(orbit.out / "turnaround.json")
    assert board["id"] == s.turn_id and len(board["frames"]) == 8
    assert board["frames"][0]["pitch"] == 11 and not s.turn_ready
    s.turn_blank = True
    assert op(action="turnaround") == {"FINISHED"}
    layout = service.active()
    assert layout and layout.process.poll() is None
    s.turn_pitch = 0
    while service.active():
        yield 0.1
    assert Path(s.detached) == layout.out and Path(s.turn_folder) == orbit.out
    assert read(layout.out / "turnaround.json")["source"] is None
    assert not layout.root.exists() and s.turn_id == board["id"]
    assert op(action="turnaround") == {"FINISHED"}
    cancelled = service.active()
    assert cancelled and op(action="cancel") == {"FINISHED"}
    while service.active():
        yield 0.1
    assert not cancelled.root.exists() and not cancelled.out.exists()
    assert Path(s.turn_folder) == orbit.out and s.turn_id == board["id"]
    assert scene.astra_studio.plan == studio_plan and s.has_plan and "cv2" not in sys.modules
    assert session.source(C, row["name"]) == row and not list((root / "jobs").glob(".astra-*"))
    print("ASYNC TURNAROUND PASS", bpy.app.version_string, ticks, flush=True)


actions = exercise()


def step():
    try:
        if time.monotonic() - start > 1000:
            raise TimeoutError()
        with C.temp_override(window=window, area=area, region=region):
            return next(actions)
    except StopIteration:
        addon_utils.disable(PKG, default_set=False)
        bpy.ops.wm.quit_blender()
    except BaseException:
        traceback.print_exc()
        service.reset()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(step, first_interval=1)
