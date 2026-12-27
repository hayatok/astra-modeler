# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with a real Blender window, --enable-event-simulate, --factory-startup and an empty output directory."""

import os
import sys
import time
import traceback
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import astra_modeler
from astra_modeler.fit import pick, service
from astra_modeler.fit import ui as fit_ui
from astra_modeler.spec import read
from astra_modeler.surface.stage import STAMP

C = bpy.context
root = Path(sys.argv[sys.argv.index("--") + 1]).absolute()
root.mkdir(parents=True, exist_ok=True)
started = time.monotonic()
C.preferences.view.show_splash = False
# Make it the default expanded panel in this test profile.
fit_ui.ASTRA_PT_Fit.bl_options = set()
astra_modeler.register()
window = C.window
area = next(a for a in window.screen.areas if a.type == "VIEW_3D")
region = next(r for r in area.regions if r.type == "WINDOW")
side = next(r for r in area.regions if r.type == "UI")
space = area.spaces.active


def shot(name):
    bpy.ops.screen.screenshot(filepath=str(root / (name + ".png")))


def event(name, point):
    x, y = point
    for value in ("PRESS", "RELEASE"):
        window.event_simulate(type=name, value=value, x=x + region.x, y=y + region.y)


def visible_point(s, keys):
    # Exercise a real projected point against the evaluated scene, with occlusion.
    objects = pick.displayed_objects(C.scene, keys)
    rv = space.region_3d
    for key, obj in objects.items():
        for v in list(obj.data.vertices)[::10]:
            pos = pick.view.location_3d_to_region_2d(region, rv, obj.matrix_world @ v.co)
            if pos:
                x, y = map(round, pos)
                if (
                    140 < x < region.width - 400
                    and 145 < y < region.height - 64
                    and pick.screen_hit(C, region, rv, x, y, objects) == key
                ):
                    return key, (x, y)
    raise AssertionError("No visible hair")


def setup():
    scene = C.scene
    assert scene.get(STAMP)
    scene.astra.folder = str(root)
    inputs = Path(__file__).resolve().parents[2] / "examples/inputs"
    scene.astra_fit.project = str(inputs / "character/project.json")
    scene.astra_fit.guide = str(inputs / "fit/hair.json")
    bpy.ops.astra.fit_locks(action="load")
    s = scene.astra_fit
    keys = pick.selection(s)
    parts = pick.displayed_objects(scene, keys)
    assert set(parts) == set(keys), (keys, parts)
    center = sum((o.matrix_world @ Vector(p) for o in parts.values() for p in o.bound_box), Vector()) / (
        8 * len(parts)
    )
    space.overlay.show_overlays = False
    space.shading.type = "SOLID"
    space.shading.color_type = "VERTEX"
    space.shading.show_backface_culling = True
    space.shading.show_specular_highlight = False
    rv = space.region_3d
    rv.view_perspective = "ORTHO"
    rv.view_rotation = Quaternion((1, 0, 0), 1.57079632679)
    rv.view_location = center - Vector((0, 0, 0.08))
    rv.view_distance = max(o.dimensions.length for o in parts.values()) * 2.65
    space.show_region_ui = True
    print("NATIVE", center, rv.view_distance, dir(side)[-17:])
    return scene, s, keys


def trial():
    scene, s, keys = setup()
    yield 0.9
    if hasattr(side, "active_panel_category"):
        side.active_panel_category = "Astra"
    yield 0.6
    picked, point = visible_point(s, keys)
    selected = set(C.selected_objects)
    print("PICK", point, picked)
    assert bpy.ops.astra.fit_pick("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    yield 0.25
    panel = pick._current._map
    assert panel and panel.rect and panel.mode == 0 and not panel.cards[0].measured
    event("LEFTMOUSE", point)
    yield 0.6
    print("AFTER", pick.selection(s))
    shot("toggle")
    assert set(pick.selection(s)) == set(keys) - {picked}
    event("ESC", point)
    yield 0.3
    assert pick.selection(s) == keys and set(C.selected_objects) == selected
    bpy.ops.astra.fit_locks(action="none")
    assert bpy.ops.astra.fit_pick("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    yield 0.2
    event("LEFTMOUSE", point)
    yield 0.6
    shot("click")
    event("RET", point)
    yield 0.35
    assert pick.selection(s) == [picked] and set(C.selected_objects) == selected
    bpy.ops.astra.fit_locks(action="export")
    assert read(s.exported)["locks"] == [picked]
    out = Path(s.exported)
    original = (bpy.data.filepath, scene.camera, scene.frame_current, len(bpy.data.scenes))
    assert bpy.ops.astra.fit(action="measure") == {"FINISHED"}
    task = service.active()
    assert task and task.process.poll() is None
    yield 0.3
    assert bpy.ops.astra.fit(action="cancel") == {"FINISHED"}
    while service.active():
        yield 0.1
    assert not task.root.exists() and not task.out.exists()
    assert out.is_file() and "Cancelled" in s.status
    assert bpy.ops.astra.fit(action="measure") == {"FINISHED"}
    task = service.active()
    bpy.ops.astra.fit_locks(action="all")
    while service.active():
        yield 0.2
    assert Path(s.detached) == task.out and not s.folder, s.status
    assert read(task.out / "fit.json")["selected_locks"] == [picked]
    assert bpy.ops.astra.fit(action="recheck") == {"FINISHED"}
    task = service.active()
    n = 0
    phases = []
    while service.active():
        n += 1
        if not phases or task.label != phases[-1]:
            phases.append(task.label)
            print("STAGE", round(task.fraction, 3), task.label, flush=True)
        if task.fraction > 0.1 and not (root / "running.png").exists():
            shot("running")
        yield 0.21
    print("TIMER", n, s.status)
    assert len(phases) >= 3 and n >= 4
    assert Path(s.post) == task.out, s.status
    assert read(task.out / "recheck.json")["stage"]["scene"] == scene.name
    assert original == (bpy.data.filepath, scene.camera, scene.frame_current, len(bpy.data.scenes))
    assert not list(root.glob(".astra-*"))
    assert C.scene == scene and set(C.selected_objects) == selected
    assert bpy.ops.astra.fit_pick("INVOKE_DEFAULT") == {"RUNNING_MODAL"}
    yield 0.6
    panel = pick._current._map
    assert panel and panel.mode == 1 and panel.rect and panel.cards[0].measured
    shot("difference")
    x, y, w, h = panel.rect
    event("LEFTMOUSE", (x + w // 2, y + h // 2))
    yield 0.25
    assert pick.selection(s) == keys
    event("M", point)
    yield 0.25
    assert panel.mode == 2 and not panel.rect
    event("M", point)
    yield 0.25
    assert panel.mode == 0 and panel.rect
    event("TAB", point)
    yield 0.25
    assert panel.index == 1 % len(panel.cards)
    shot("guide")
    event("ESC", point)
    yield 0.25
    assert pick._current is None and pick.selection(s) == keys
    bpy.ops.astra.fit(action="baseline")
    assert s.finish_base == s.post
    yield 0.35
    shot("result")
    bpy.ops.astra.fit_locks(action="source")
    src = C.scene
    assert src != scene
    assert pick.selection(src.astra_fit) == keys
    parts = pick.displayed_objects(src, keys)
    assert set(parts) == set(keys)
    for obj in C.selected_objects:
        obj.select_set(False)
    parts[picked].select_set(True)
    bpy.ops.astra.fit_locks(action="from_selection")
    assert pick.selection(src.astra_fit) == [picked]
    src.astra.folder = str(root)
    bpy.ops.astra.fit(action="measure")
    task = service.active()
    assert task
    yield 0.4
    service.reset()
    assert not service.active() and not task.out.exists() and not task.root.exists()
    print("ASTRA FIT NATIVE OK")


actions = trial()


def step():
    try:
        if time.monotonic() - started > 200:
            raise TimeoutError()
        with C.temp_override(window=window, area=area, region=region):
            return next(actions)
    except StopIteration:
        pass
    except BaseException:
        traceback.print_exc()
        if service.active():
            service.reset()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
    astra_modeler.unregister()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(step, first_interval=1)
