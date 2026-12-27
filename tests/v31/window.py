# SPDX-License-Identifier: GPL-3.0-or-later
"""Extension UI, stage switching and Blender undo in an empty dedicated test profile."""

import json
import os
import subprocess
import sys
import traceback
from importlib import import_module
from pathlib import Path

import bpy

folder = Path(sys.argv[-1]).resolve()
folder.mkdir(exist_ok=False, parents=True)
win = bpy.context.window_manager.windows[0]
area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
steps = []


def assert_ok(label, result):
    assert result == {"FINISHED"}, (label, result)
    steps.append(label)
    print("STEP", label, flush=True)


def select_guide(scene, name):
    folder = Path(__file__).resolve().parents[2] / "examples/inputs/surface"
    scene.astra_workspace.project = str(folder / "project.json")
    scene.astra_surface.guide = str(folder / (name + ".json"))


def run(label, target=""):
    assert_ok(
        label + (" / " + target if target else ""),
        bpy.ops.astra.surface("EXEC_DEFAULT", True, action=label, target=target),
    )


def snap(name):
    if os.getenv("ASTRA_TEST_SCREEN") == "yes" and os.getenv("DISPLAY") == ":96":
        subprocess.run(["import", "-window", "root", str(folder / (name + ".png"))], check=True, timeout=12)


def tab():
    space = area.spaces.active
    space.show_region_ui = True
    region = next(r for r in area.regions if r.type == "UI")
    if hasattr(region, "active_panel_category"):
        try:
            region.active_panel_category = "Astra"
        except (AttributeError, RuntimeError):
            pass
    area.tag_redraw()


def scenario():
    c = bpy.context
    for action in ("PRESS", "RELEASE"):
        win.event_simulate(type="ESC", value=action, x=area.x + 35, y=area.y + 98)
    yield 0.45
    modules = [i.module for i in c.preferences.addons if i.module.endswith(".astra_modeler")]
    assert len(modules) == 1
    char = import_module(modules[0] + ".character.construct")
    print("INSTALLED", char.__file__, flush=True)
    assert hasattr(c.scene, "astra_surface")
    c.scene.astra.folder = str(folder / "reports")
    tab()
    yield 0.46
    tab()
    yield 0.3
    src = c.scene.name
    surf = c.scene.astra_surface
    w = c.scene.astra_workspace
    bpy.ops.ed.undo_push(message="Surface sample")
    select_guide(c.scene, "pleats")
    assert Path(surf.guide).name == "pleats.json"
    run("request")
    assert not w.items and Path(w.queue).exists()
    surf.request = "without_accessory"
    surf.part = "bag"
    surf.ids = "front,side"
    run("request")
    assert len(w.items) == 1
    select_guide(c.scene, "scan-normal_sheet")
    run("study")
    assert "occlusion" in surf.status and not surf.pending
    assert not w.items
    select_guide(c.scene, "pleats")
    run("study")
    assert surf.pending == "build" and "Lyra.Face.Head" not in bpy.data.objects
    path = Path(surf.last)
    info = json.loads((path / "report.json").read_text())
    assert info["sections"]["skirt"]["creases"]["measured"] > 8
    assert len(info["proposed_checks"]) == 14
    run("apply")
    assert char.read_character(c, "Lyra")[1]["recipe"]["face"]["normal_fit"]
    yield 0.28
    assert_ok("Undo assembly", bpy.ops.ed.undo())
    yield 0.31
    assert "Lyra.Face.Head" not in bpy.data.objects
    assert_ok("Redo assembly", bpy.ops.ed.redo())
    yield 0.35
    assert char.read_character(c, "Lyra")[1]["recipe"]["skirt"]["folds"] == 14
    surf = c.scene.astra_surface
    select_guide(c.scene, "face")
    run("study")
    assert surf.pending == "choose" and (Path(surf.candidate) / "variants.png").is_file()
    assert bpy.data.objects["Lyra.Face.Head"].data.users == 1
    run("apply")
    yield 0.27
    snap("study")
    surf = c.scene.astra_surface
    surf.rig = True
    surf.motion = True
    run("stage")
    yield 0.9
    stage = c.scene.name
    assert c.scene.get("astra_stage_v31") == "Lyra" and c.scene.name != src
    rig = next(ob for ob in c.scene.objects if ob.type == "ARMATURE")
    assert len(rig.pose.bones) >= 60
    assert c.scene.frame_current == 43
    run("camera", "portrait")
    yield 0.57
    assert c.scene.camera["shot"] == "portrait"
    tab()
    yield 0.33
    snap("portrait")
    c.scene.frame_set(60)
    run("camera", "turn")
    yield 0.64
    snap("stage")
    run("original")
    yield 0.42
    assert c.scene.name == src and "Cube" in c.scene.objects and c.scene.astra_character.loaded
    run("return")
    yield 0.4
    assert c.scene.name == stage
    run("original")
    yield 0.3
    assert c.scene.name == src
    (folder / "checked.json").write_text(
        json.dumps(dict(steps=steps, blender=bpy.app.version_string), indent=2)
    )
    (folder / "passed.txt").write_text("OK")
    print("SURFACE UI PASS", len(steps), flush=True)


scenario_steps = scenario()


def next_step():
    try:
        region = next(r for r in area.regions if r.type == "WINDOW")
        with bpy.context.temp_override(window=win, area=area, region=region):
            return next(scenario_steps)
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(next_step, first_interval=1.1)
