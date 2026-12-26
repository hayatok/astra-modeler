# SPDX-License-Identifier: GPL-3.0-or-later
"""Read region coordinates from the Image Editor. Only the pending form is updated."""

from pathlib import Path

import bpy
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator

from .library import inspect_sheet
from .registration import crop_slice
from .spec import digest
from .ui import show


def _path(s):
    if not s.reply.strip():
        raise ValueError("Choose an input image first")
    return Path(bpy.path.abspath(s.reply)).expanduser().resolve()


def reset(s):
    s.use_crop = False
    s.region_sha = s.region_path = ""
    s.regions.clear()


def region_from_points(first, last, size):
    """Map unit view coordinates to integer source-image edges, in either drag direction."""
    w, h = size

    def edge(uv):
        x, y = uv
        return min(w, max(0, round(w * x))), min(h, max(0, round(h * (1 - y))))

    a, b = edge(first), edge(last)
    x, y = min(a[0], b[0]), min(a[1], b[1])
    return [x, y, abs(a[0] - b[0]), abs(a[1] - b[1])]


def check_source(s, path):
    if s.region_sha and digest(path) != s.region_sha:
        raise ValueError("The region belongs to another image. Open the current sheet again.")


def _display(context, s):
    path = _path(s)
    check_source(s, path)
    if not context.area or context.area.type != "IMAGE_EDITOR":
        raise ValueError("Open the input with View sheet first")
    img = context.area.spaces.active.image
    if (
        not img
        or img.source != "FILE"
        or img.is_dirty
        or img.packed_file
        or Path(bpy.path.abspath(img.filepath, library=img.library)).resolve() != path
        or s.reply != s.region_path
    ):
        raise ValueError("Use View sheet to display the same unedited local file")
    return img


def _select(s, box, size):
    crop_slice({"crop": box}, size)
    s.crop = box
    s.use_crop = True
    s.confirm = s.measure = False
    s.summary = "Region " + ", ".join(str(v) for v in box) + " / verify view"


class ASTRA_OT_regions(Operator):
    bl_idname = "astra.regions"
    bl_label = "Reference sheet"
    bl_description = "Inspect panel suggestions or fill a region. Leaves the image and project untouched"
    action: StringProperty(default="open")
    index: IntProperty(min=0)

    def execute(self, context):
        s = context.scene.astra_workspace
        try:
            if self.action == "open":
                path = _path(s)
                result = inspect_sheet(path)
                show(context, path, fit_sidebar=True)
                img = context.area.spaces.active.image
                if img.is_dirty or img.packed_file:
                    raise ValueError("This image has unsaved or packed changes. Use a separate local file.")
                # check_existing may reuse a bitmap cached before a replacement on disk.
                img.reload()
                if list(img.size) != result["dimensions"] or digest(path) != result["sha256"]:
                    raise ValueError("Image changed during loading")
                if s.region_sha and s.region_sha != result["sha256"]:
                    s.use_crop = False
                s.regions.clear()
                s.region_path = s.reply
                s.region_sha = result["sha256"]
                for i, box in enumerate(result["suggested_crops"], 1):
                    item = s.regions.add()
                    item.key = str(i)
                    item.bounds = box
                s.summary = f"{len(s.regions)} suggested regions / drag for custom"
            elif self.action == "suggest":
                img = _display(context, s)
                box = list(s.regions[self.index].bounds)
                _select(s, box, img.size)
            else:
                raise ValueError("Select open or suggest")
            self.report({"INFO"}, s.summary)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


# Only active during a gesture, and only in its originating image editor.
_active = []


def _border(op):
    if op._first is None or bpy.context.area != op._area or bpy.context.region != op._region:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader

    v2d = op._region.view2d
    x0, y0 = v2d.view_to_region(*op._first, clip=False)
    x1, y1 = v2d.view_to_region(*op._last, clip=False)
    points = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(shader, "LINE_STRIP", {"pos": points})
    old = gpu.state.line_width_get()
    try:
        shader.bind()
        for width, color in [(4, (0.015, 0.06, 0.09, 1)), (2, (0.22, 1, 0.79, 1))]:
            gpu.state.line_width_set(width)
            shader.uniform_float("color", color)
            batch.draw(shader)
    finally:
        gpu.state.line_width_set(old)


def clear_handlers():
    for handle in _active[:]:
        bpy.types.SpaceImageEditor.draw_handler_remove(handle, "WINDOW")
        _active.remove(handle)


class ASTRA_OT_drag_region(Operator):
    bl_idname = "astra.drag_region"
    bl_label = "Drag region"
    bl_description = "Draw a rectangle around a single view. Esc cancels. Does not edit the image"

    def invoke(self, context, event):
        try:
            s = context.scene.astra_workspace
            img = _display(context, s)
            self._size = list(img.size)
            self._area = context.area
            self._region = next(r for r in self._area.regions if r.type == "WINDOW")
            self._first = self._last = None
            self._handle = bpy.types.SpaceImageEditor.draw_handler_add(
                _border, (self,), "WINDOW", "POST_PIXEL"
            )
            _active.append(self._handle)
            context.window_manager.modal_handler_add(self)
            context.window.cursor_modal_set("CROSSHAIR")
            self._area.header_text_set("Astra   •   Drag around one view   /   Esc cancels")
        except Exception as exc:
            if getattr(self, "_handle", None) is not None:
                self.cancel(context)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        if self._handle in _active:
            bpy.types.SpaceImageEditor.draw_handler_remove(self._handle, "WINDOW")
            _active.remove(self._handle)
        context.window.cursor_modal_restore()
        try:
            self._area.header_text_set(None)
            self._area.tag_redraw()
        except ReferenceError:
            pass

    def modal(self, context, event):
        try:
            if (
                event.type in {"ESC", "RIGHTMOUSE", "WINDOW_DEACTIVATE"}
                or context.area != self._area
                or context.area.type != "IMAGE_EDITOR"
                or self._handle not in _active
            ):
                self.cancel(context)
                return {"CANCELLED"}
            if event.type not in ("LEFTMOUSE", "MOUSEMOVE"):
                return {"RUNNING_MODAL"}
            r = self._region
            point = r.view2d.region_to_view(event.mouse_x - r.x, event.mouse_y - r.y)
            if event.type == "LEFTMOUSE" and event.value == "PRESS":
                self._first = point
            if self._first is not None:
                self._last = point
                region = region_from_points(self._first, self._last, self._size)
                self._area.header_text_set(
                    "Astra   •   X %i   Y %i   W %i   H %i   /   Esc cancels" % tuple(region)
                )
                self._area.tag_redraw()
                if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                    s = context.scene.astra_workspace
                    if list(_display(context, s).size) != self._size:
                        raise ValueError("Image dimensions changed")
                    _select(s, region, self._size)
                    self.cancel(context)
                    self.report({"INFO"}, s.summary)
                    return {"FINISHED"}
            return {"RUNNING_MODAL"}
        except Exception as exc:
            self.cancel(context)
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
