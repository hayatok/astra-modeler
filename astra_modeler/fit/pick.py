# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene-local Fit controls and a non-destructive, visible-surface 3D picker."""

import json
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy.types import Operator
from bpy_extras import view3d_utils as view

from ..character.construct import read_character
from ..i18n import CTX, message, tr
from ..observe import dump, fresh
from ..spec import fingerprint, read
from ..surface.stage import STAMP
from ..ui import new_folder
from .scope import FRINGE, permitted, subset

_current = None


def copy_inputs(source, target):
    """Transfer Fit settings in either direction. Assign the guide before its dependent controls."""
    for key in (
        "project",
        "guide",
        "lock",
        "corrections",
        "backend",
        "stability",
        "rounds",
        "flow",
        "shape",
        "depth",
        "preserve",
    ):
        setattr(target, key, getattr(source, key))


def name_of(scene):
    return scene.get(STAMP) or scene.astra_character.name


def config(settings):
    if not settings.guide:
        raise ValueError("Choose a Fit hair guide first")
    return read(Path(bpy.path.abspath(settings.guide)))


def selection(settings, *, validate=True):
    if not settings.available:
        return None
    keys = settings.available.split()
    result = [k for k in keys if k in FRINGE and settings.move[FRINGE.index(k)]]
    if not validate:
        return result
    data = config(settings)
    if fingerprint(data) != settings.guide_key or keys != permitted(data):
        raise ValueError("Guide changed. Reload locks before running Fit.")
    return subset(data, result)


def initialize(settings):
    guide = config(settings)
    keys = permitted(guide)
    settings.available = " ".join(keys)
    settings.guide_key = fingerprint(guide)
    settings.move = tuple(k in keys for k in FRINGE)
    settings.lock_note = "Choose locks to move. All hair in the guide remains measured."
    return keys


def ensure(settings):
    if not settings.available:
        return initialize(settings)
    data = config(settings)
    if fingerprint(data) != settings.guide_key or settings.available.split() != permitted(data):
        raise ValueError("Guide changed. Reload locks to continue.")
    return settings.available.split()


def toggle(settings, key):
    if key not in settings.available.split():
        raise ValueError("This lock is not in the guide")
    index = FRINGE.index(key)
    settings.move[index] = not settings.move[index]
    settings.lock_note = key + (" • movable" if settings.move[index] else " • held")


def displayed_objects(scene, keys):
    name = name_of(scene)
    if scene.get(STAMP):
        return {
            obj.get("astra_piece")[5:]: obj
            for obj in scene.objects
            if obj.type == "MESH" and obj.get("astra_piece") in {"Hair." + key for key in keys}
        }
    root = bpy.data.collections.get("Astra." + name)
    if not root or root not in scene.collection.children_recursive:
        return {}
    result = {}
    for key in keys:
        obj = root.all_objects.get(name + ".Hair." + key)
        if obj and obj.type == "MESH" and obj.name in scene.objects:
            result[key] = obj
    return result


def pick_ray(context, origin, direction, objects):
    """Only the first visible hit counts. Never ray through a hat or another character."""
    hit, _, _, _, obj, _ = context.scene.ray_cast(context.evaluated_depsgraph_get(), origin, direction)
    if not hit or obj is None:
        return None
    obj = obj.original
    view3d = context.space_data
    viewport = view3d if getattr(view3d, "type", None) == "VIEW_3D" else None
    for name, part in objects.items():
        if obj == part and part.visible_get(view_layer=context.view_layer, viewport=viewport):
            return name
    return None


def screen_hit(context, region, rv3d, x, y, objects):
    origin = view.region_2d_to_origin_3d(region, rv3d, (x, y))
    direction = view.region_2d_to_vector_3d(region, rv3d, (x, y))
    return pick_ray(context, origin, direction, objects)


def counts(report):
    info = {}
    for t in report["targets"]:
        if t["role"] != "fit":
            continue
        target = report["candidates"][0]["targets"][t["id"]]
        if "flow" in target:
            for name, track in target["flow"].items():
                x, y = track["delta_px"]
                info.setdefault(name, []).append(f"{t['id']}  X{x:+.1f}  Y{y:+.1f} px")
        else:
            for name, c in target.get("fringe", {}).items():
                info.setdefault(name, []).append(f"{t['id']}  Y{c['dy_px']:+.1f} px  ({c['columns']} cols)")
    return json.dumps(info, ensure_ascii=False)


def issues(report):
    """One leading local discrepancy per view/target. Keep the full list in the report."""
    rows = []
    for name, t in report["candidates"][0]["targets"].items():
        if t.get("defects") and t["status"] == "measured":
            zone = t["defects"][0]
            rows.append([name, zone["kind"], zone["visible_piece"], zone["gap_px"]])
    return json.dumps(rows, ensure_ascii=False) if rows else ""


class ASTRA_OT_FitLocks(Operator):
    bl_idname = "astra.fit_locks"
    bl_translation_context = CTX
    bl_label = "Movable fringe locks"
    bl_description = "Limit the movable controls. Reference masks and scene selection stay intact"
    action: StringProperty(default="load")
    key: StringProperty()

    def execute(self, context):
        scene = context.scene
        s = scene.astra_fit
        try:
            if context.mode != "OBJECT":
                raise ValueError("Use Object Mode")
            if self.action == "clear":
                s.available = s.guide_key = s.lock_note = ""
                return {"FINISHED"}
            if self.action == "load":
                initialize(s)
                return {"FINISHED"}
            keys = ensure(s)
            if self.action in ("all", "none", "only", "from_selection"):
                if self.action == "only":
                    if self.key not in keys:
                        raise ValueError("Choose a lock from this guide")
                    use = [self.key]
                elif self.action == "from_selection":
                    use = [
                        k
                        for k, obj in displayed_objects(scene, keys).items()
                        if obj.select_get(view_layer=context.view_layer)
                    ]
                    if not use:
                        raise ValueError("Select at least one matching fringe mesh")
                else:
                    use = keys if self.action == "all" else []
                s.move = tuple(k in use for k in FRINGE)
                s.lock_note = "Movable • " + (", ".join(use) if use else "none")
            elif self.action == "toggle":
                toggle(s, self.key)
            elif self.action == "export":
                data = config(s)
                data["locks"] = selection(s)
                if any("mask" in t["source"] for t in data["targets"]):
                    raise ValueError(
                        "An external mask uses paths relative to the original guide. Keep the selection in Blender."
                    )
                dest = new_folder(scene.astra, "fit-locks")
                with fresh(dest) as folder:
                    dump(folder / "guide.json", data)
                s.exported = str(dest / "guide.json")
                s.lock_note = "New guide saved. Use original guide with existing brush edits."
            elif self.action == "source":
                if not scene.get(STAMP):
                    raise ValueError("Choose a finished stage")
                other = bpy.data.scenes.get(scene.get("source_scene", ""))
                if not other:
                    raise ValueError("Missing source scene")
                if not s.project:
                    raise ValueError("Choose a project")
                chosen = selection(s)
                before = other.astra_fit
                # Copy inputs only, keeping all prior results intact.
                copy_inputs(s, before)
                initialize(before)
                before.move = tuple(k in chosen for k in FRINGE)
                other.astra_character.name = scene[STAMP]
                context.window.scene = other
                before.lock_note = "From finished stage • " + ", ".join(chosen)
            else:
                raise ValueError("Unknown lock action")
            return {"FINISHED"}
        except Exception as exc:
            s.lock_note = str(exc)
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}


def hit_label(s, hover):
    selected = selection(s, validate=False) or []
    return (
        tr("{count} movable").format(count=len(selected))
        + "    ·    "
        + (", ".join(selected) if selected else tr("choose a lock"))
        + ("    /    Hair." + hover if hover else "")
    )


class ASTRA_OT_FitPick(Operator):
    bl_idname = "astra.fit_pick"
    bl_translation_context = CTX
    bl_label = "Pick hair in 3D"
    bl_description = "Click the visible fringe to toggle. M cycles the guide and measured map, Tab changes target, Enter confirms, Esc restores"
    bl_options = {"BLOCKING"}
    _handle = None
    _tint = None
    _text_only = False
    _hover = None
    _running = False

    def invoke(self, context, event):
        global _current
        try:
            if _current is not None:
                raise ValueError("Finish the current picker first")
            if (
                context.mode != "OBJECT"
                or context.area is None
                or context.area.type != "VIEW_3D"
                or context.space_data.region_quadviews
            ):
                raise ValueError("Use one 3D View in Object Mode")
            s = context.scene.astra_fit
            self._before = (s.available, s.guide_key, tuple(s.move), s.lock_note)
            keys = permitted(config(s))
            if not context.scene.get(STAMP):
                read_character(context, name_of(context.scene))
            objects = displayed_objects(context.scene, keys)
            if not objects:
                raise ValueError("These locks are not present on the current character")
            self._area = context.area
            self._region = next(r for r in self._area.regions if r.type == "WINDOW")
            self._window = context.window
            self._scene = context.scene
            self._rv3d = context.space_data.region_3d
            self._settings = s
            self._objects = objects
            ensure(s)
            from . import inset

            try:
                self._map = inset.prepare(context.scene)
            except Exception as exc:
                self._map = None
                self.report({"WARNING"}, "Picker without map • " + message(str(exc)))
            self._running = True
            self._handle = bpy.types.SpaceView3D.draw_handler_add(
                self.draw_status, (), "WINDOW", "POST_PIXEL"
            )
            self._tint = bpy.types.SpaceView3D.draw_handler_add(self.draw_locks, (), "WINDOW", "POST_VIEW")
            self._window.cursor_modal_set("CROSSHAIR")
            self._area.header_text_set(
                tr("Astra Fit   •   Click strand to toggle   |   Enter to confirm   |   Esc to restore")
            )
            self._area.tag_redraw()
            _current = self
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}
        except Exception as exc:
            if self._running:
                self.end(False)
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}

    def draw_locks(self):
        """Tint evaluated surfaces only where they pass the viewport's existing depth test."""
        if not self.in_view() or self._text_only:
            return
        import gpu
        import numpy as np
        from gpu_extras.batch import batch_for_shader

        state = gpu.state
        original = state.blend_get(), state.depth_test_get(), state.depth_mask_get()
        try:
            state.blend_set("ALPHA")
            state.depth_test_set("LESS_EQUAL")
            state.depth_mask_set(False)
            shader = gpu.shader.from_builtin("UNIFORM_COLOR")
            graph = bpy.context.evaluated_depsgraph_get()
            for key, part in self._objects.items():
                active = self._settings.move[FRINGE.index(key)]
                hover = self._hover == key
                if not (active or hover) or not self.visible(part):
                    continue
                obj = part.evaluated_get(graph)
                mesh = obj.data
                if not mesh.loop_triangles:
                    continue
                vertices = np.empty((len(mesh.vertices), 3), np.float32)
                indices = np.empty((len(mesh.loop_triangles), 3), np.int32)
                mesh.vertices.foreach_get("co", vertices.ravel())
                mesh.loop_triangles.foreach_get("vertices", indices.ravel())
                color = (1.0, 0.54, 0.09, 0.53) if hover else (0.03, 0.9, 0.69, 0.37)
                batch = batch_for_shader(shader, "TRIS", {"pos": vertices}, indices=indices)
                with gpu.matrix.push_pop():
                    gpu.matrix.multiply_matrix(obj.matrix_world)
                    shader.bind()
                    shader.uniform_float("color", color)
                    batch.draw(shader)
        except (AttributeError, ReferenceError, TypeError, RuntimeError, ValueError) as exc:
            # Unsupported graphics backends retain the same text and picking behavior.
            self._text_only = True
            print("Astra Fit • viewport tint unavailable:", exc)
        finally:
            state.blend_set(original[0])
            state.depth_test_set(original[1])
            state.depth_mask_set(original[2])

    def in_view(self):
        return self._running and bpy.context.area == self._area and bpy.context.region == self._region

    @staticmethod
    def visible(part):
        return part.visible_get(view_layer=bpy.context.view_layer, viewport=bpy.context.space_data)

    def draw_status(self):
        if not self.in_view():
            return
        import blf

        def label(text, x, y, color, size=14):
            blf.size(0, size)
            blf.enable(0, blf.SHADOW)
            blf.shadow(0, 5, 0, 0, 0, 1)
            blf.shadow_offset(0, 1, -1)
            blf.color(0, *color, 1)
            blf.position(0, x, y, 0)
            blf.draw(0, tr(text))
            blf.disable(0, blf.SHADOW)

        s = self._settings
        label(hit_label(s, self._hover), 25, 62, (0.96, 1, 0.97), 17)
        label(
            "Toggle with left click     /     Enter  Confirm     /     Esc  Cancel", 25, 36, (0.85, 0.94, 1)
        )
        # One stable legend, away from the model. Never draw labels over the eyes.
        y = self._region.height - 90
        for key, obj in self._objects.items():
            if not self.visible(obj):
                continue
            active = s.move[FRINGE.index(key)]
            color = (
                (1, 0.8, 0.32) if key == self._hover else (0.38, 1, 0.77) if active else (0.93, 0.91, 0.91)
            )
            if y > 92:
                label(("+ " if active else "–  ") + key, 80, y, color, 16)
            y -= 23
        if self._map:
            try:
                self._map.draw(label, self._region.width, y - 12)
            except (AttributeError, ReferenceError, TypeError, RuntimeError, ValueError) as exc:
                self._map = None
                print("Astra Fit • map unavailable:", exc)

    def modal(self, context, event):
        if not self._running:
            return {"CANCELLED"}
        try:
            if context.window != self._window or context.scene != self._scene or context.mode != "OBJECT":
                return self.end(False)
            if event.type in {"ESC", "RIGHTMOUSE", "WINDOW_DEACTIVATE"}:
                return self.end(False)
            if self._map and event.type in {"TAB", "M"} and event.value == "PRESS":
                self._map.switch(event.type)
                self._hover = None
                self._area.tag_redraw()
                return {"RUNNING_MODAL"}
            if event.type in {"RET", "NUMPAD_ENTER", "SPACE"} and event.value == "PRESS":
                if not selection(self._settings, validate=False):
                    self.report({"WARNING"}, tr("Select at least one lock or press Esc"))
                    return {"RUNNING_MODAL"}
                selection(self._settings)
                return self.end(True)
            if event.type in {
                "MIDDLEMOUSE",
                "WHEELUPMOUSE",
                "WHEELDOWNMOUSE",
                "TRACKPADPAN",
                "TRACKPADZOOM",
                "NDOF_MOTION",
            }:
                return {"PASS_THROUGH"}
            if event.type == "MOUSEMOVE" or event.type == "LEFTMOUSE" and event.value == "PRESS":
                region = self._region
                x, y = event.mouse_x - region.x, event.mouse_y - region.y
                self._hover = (
                    screen_hit(context, region, self._rv3d, x, y, self._objects)
                    if 0 <= x < region.width
                    and 0 <= y < region.height
                    and not (self._map and self._map.covers(x, y))
                    else None
                )
                if event.type == "LEFTMOUSE" and self._hover:
                    toggle(self._settings, self._hover)
                self._area.tag_redraw()
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.report({"WARNING"}, message(str(exc)))
            return self.end(False)

    def cancel(self, context):
        self.end(False)

    def end(self, commit):
        global _current
        if not self._running:
            return {"CANCELLED"}
        self._running = False
        self._map = None
        _current = None
        if self._handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, "WINDOW")
            self._handle = None
        if self._tint is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._tint, "WINDOW")
            self._tint = None
        try:
            self._window.cursor_modal_restore()
            self._area.header_text_set(None)
            self._area.tag_redraw()
        except (ReferenceError, RuntimeError):
            pass
        try:
            s = self._settings
            if commit:
                s.lock_note = "Movable • " + ", ".join(selection(s, validate=False))
            else:
                s.available, s.guide_key, s.move, s.lock_note = self._before
        except ReferenceError:
            pass
        return {"FINISHED"} if commit else {"CANCELLED"}


def stop():
    if _current is not None:
        _current.end(False)


CLASSES = (ASTRA_OT_FitLocks, ASTRA_OT_FitPick)
