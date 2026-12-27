# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender sidebar and image editor tool. All edits use the same API as the CLI."""

import json
import math
import uuid
from pathlib import Path

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

from .edit import MODES, TOOLS, apply, pick
from .i18n import CTX, MESH_TOOL, SELECTION, message
from .observe import compare, manifest, observe
from .scene import DEFAULT_VIEWS


def blend_path(**kwargs):
    """Support // paths on both sides of Blender's file-path property change."""
    options = kwargs.pop("options", {"ANIMATABLE"})
    if "is_path_supports_blend_relative" in bpy.types.StringProperty.bl_rna.properties:
        options = options | {"PATH_SUPPORTS_BLEND_RELATIVE"}
    return StringProperty(options=options, **kwargs)


def path_field(layout, settings, key):
    """Keep the field name readable next to Blender's file chooser button."""
    line = layout.column(align=True)
    line.use_property_split = True
    line.use_property_decorate = False
    line.prop(settings, key)


def choices(keys):
    return [(k, k.capitalize(), "") for k in keys]


class ASTRA_PG_Settings(PropertyGroup):
    folder: blend_path(translation_context=CTX, name="Output", subtype="DIR_PATH", default="//AstraViews/")
    size: IntProperty(translation_context=CTX, name="Pixels", min=64, max=2048, default=384)
    geometry: EnumProperty(translation_context=CTX, name="Mesh", items=choices(("evaluated", "base")))
    selected: BoolProperty(translation_context=CTX, name="Selected meshes only")
    view: EnumProperty(translation_context=CTX, name="View", items=choices(DEFAULT_VIEWS))
    source: blend_path(translation_context=CTX, name="Observation", subtype="DIR_PATH", options={"HIDDEN"})
    baseline: StringProperty(options={"HIDDEN"})
    last: StringProperty(options={"HIDDEN"})
    token: StringProperty(options={"HIDDEN"})
    preview_image: StringProperty(options={"HIDDEN"})
    summary: StringProperty(options={"HIDDEN"})
    x: IntProperty(translation_context=CTX, name="X", min=0)
    y: IntProperty(translation_context=CTX, name="Y", min=0)
    mode: EnumProperty(translation_context=SELECTION, name="Selection", items=choices(MODES))
    radius: FloatProperty(
        translation_context=CTX, name="Radius", min=0.000001, default=0.25, precision=4, subtype="DISTANCE"
    )
    hardness: FloatProperty(
        translation_context=CTX, name="Hardness", min=0.0, max=1.0, default=0.0, subtype="FACTOR"
    )
    project: FloatProperty(
        translation_context=CTX,
        name="Project max",
        min=0.0,
        default=0.0,
        precision=4,
        subtype="DISTANCE",
        description="Opt into nearest-face projection for changed topology. Zero blocks it",
    )
    tool: EnumProperty(translation_context=MESH_TOOL, name="Tool", items=choices(TOOLS))
    delta: FloatVectorProperty(
        translation_context=CTX,
        name="World delta",
        default=(0.0, 0.0, 0.05),
        subtype="TRANSLATION",
        precision=4,
    )
    factors: FloatVectorProperty(
        translation_context=CTX, name="Factors", min=0.0001, default=(1.0, 1.0, 1.0), subtype="XYZ"
    )
    amount: FloatProperty(
        translation_context=CTX, name="Amount", default=0.05, precision=4, subtype="DISTANCE"
    )
    strength: FloatProperty(
        translation_context=CTX, name="Strength", min=0.001, max=1.0, default=0.5, subtype="FACTOR"
    )
    iterations: IntProperty(translation_context=CTX, name="Iterations", default=3, min=1, max=100)


def new_folder(s, name):
    folder = bpy.path.abspath(s.folder) if s.folder else ""
    if not bpy.data.is_saved and (s.folder.startswith("//") or not folder):
        folder = str(Path(bpy.app.tempdir) / "AstraViews")
    if not folder:
        raise ValueError("Set an output directory.")
    return Path(folder).resolve() / (name + "-" + uuid.uuid4().hex[:10])


def token(s):
    return json.dumps([s.source, s.view, s.x, s.y, s.mode, s.radius, s.hardness, s.project])


def current(context, s):
    return pick(
        context,
        s.source,
        s.view,
        (s.x, s.y),
        mode=s.mode,
        radius=s.radius,
        hardness=s.hardness,
        max_projection=s.project or None,
    )


def show(context, path, *, fit_sidebar=False):
    image = bpy.data.images.load(str(path), check_existing=True)
    area = context.area
    if area.type != "IMAGE_EDITOR":
        area.type = "IMAGE_EDITOR"
    space = area.spaces.active
    space.mode = "VIEW"
    space.image = image
    space.show_region_ui = True
    win = next((r for r in area.regions if r.type == "WINDOW"), None)
    if win:
        with context.temp_override(area=area, region=win):
            if bpy.ops.image.view_all.poll():
                bpy.ops.image.view_all(fit_view=True)
            if fit_sidebar and getattr(context.preferences.system, "use_region_overlap", True):
                bar = next((r for r in area.regions if r.type == "UI"), None)
                w, h = image.size
                if w and h and win.width > 80 and win.height > 80:
                    sidebar = (
                        bar.width if bar and bar.width > 1 else 280 * context.preferences.system.ui_scale
                    )
                    sidebar = min(sidebar, win.width * 0.65)
                    ratio = min((win.width - sidebar - 40) / w, (win.height - 32) / h)
                    if ratio > 0 and bpy.ops.image.view_zoom_ratio.poll() and bpy.ops.image.view_pan.poll():
                        bpy.ops.image.view_zoom_ratio(ratio=ratio)
                        bpy.ops.image.view_pan(offset=(0.5 * sidebar / ratio, 0))
    area.tag_redraw()


class ASTRA_OT_capture(Operator):
    bl_idname = "astra.capture"
    bl_translation_context = CTX
    bl_label = "Capture 4 views"
    bl_description = "Make a new baseline without changing your camera, lights or render settings"

    def execute(self, context):
        s = context.scene.astra
        try:
            out = new_folder(s, "views")
            names = [o.name for o in context.selected_objects if o.type == "MESH"] if s.selected else None
            info = observe(context, out, size=s.size, geometry=s.geometry, objects=names)
            s.source = s.baseline = str(out)
            s.x = s.y = s.size // 2
            s.token = s.last = s.summary = ""
            self.report({"INFO"}, f"{len(info['objects'])} meshes • {out}")
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


class ASTRA_OT_show(Operator):
    bl_idname = "astra.show"
    bl_translation_context = CTX
    bl_label = "Open view"
    kind: StringProperty(default="view")

    def execute(self, context):
        s = context.scene.astra
        try:
            if self.kind == "3d":
                context.area.type = "VIEW_3D"
            elif self.kind == "pick":
                show(context, Path(s.preview_image))
            elif self.kind == "diff":
                show(context, Path(s.last) / "comparison.png")
            else:
                name = s.view if self.kind == "view" else "sheet"
                show(context, Path(s.source) / (name + ".png"))
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


def preview(context, s):
    sel = current(context, s)
    path = new_folder(s, "pick")
    report = sel.preview(path)
    s.preview_image = str(path / "selection.png")
    s.token = token(s)
    s.summary = "{}  /  {} vertices{}".format(
        report["object"], report["selected"], "  (projected)" if report["projected"] else ""
    )
    if context.area and context.area.type == "IMAGE_EDITOR":
        show(context, path / "selection.png")
    return s.summary


class ASTRA_OT_pick(Operator):
    bl_idname = "astra.pick"
    bl_translation_context = CTX
    bl_label = "Preview selection"
    bl_description = "Review a selection at X,Y (top-left of the individual view)"

    def execute(self, context):
        try:
            self.report({"INFO"}, preview(context, context.scene.astra))
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


class ASTRA_OT_click(Operator):
    bl_idname = "astra.click"
    bl_translation_context = CTX
    bl_label = "Pick in image"
    bl_description = "Click on the single view to select a surface. Esc cancels"

    def invoke(self, context, event):
        s = context.scene.astra
        try:
            self._n = manifest(s.source)["frames"][s.view]["size"]
            show(context, Path(s.source) / (s.view + ".png"))
            self._region = next(r for r in context.area.regions if r.type == "WINDOW")
            context.window_manager.modal_handler_add(self)
            context.window.cursor_modal_set("CROSSHAIR")
            context.area.header_text_set("Astra  •  Pick a mesh pixel  /  Esc cancels")
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"RUNNING_MODAL"}

    def cancel(self, context):
        context.window.cursor_modal_restore()
        if context.area:
            context.area.header_text_set(None)

    def modal(self, context, event):
        if event.type in {"RIGHTMOUSE", "ESC", "WINDOW_DEACTIVATE"}:
            self.cancel(context)
            return {"CANCELLED"}
        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            self.cancel(context)
            try:
                s = context.scene.astra
                r = self._region
                u, v = r.view2d.region_to_view(event.mouse_x - r.x, event.mouse_y - r.y)
                x, y = math.floor(u * self._n), self._n - 1 - math.floor(v * self._n)
                if not (0 <= x < self._n and 0 <= y < self._n):
                    raise ValueError("Click inside the image.")
                s.x, s.y = x, y
                self.report({"INFO"}, preview(context, s))
            except Exception as exc:
                self.report({"ERROR"}, message(str(exc)))
                return {"CANCELLED"}
            return {"FINISHED"}
        return {"RUNNING_MODAL"}


class ASTRA_OT_transfer(Operator):
    bl_idname = "astra.transfer"
    bl_translation_context = CTX
    bl_label = "Select in Edit Mode"
    bl_description = "Select the previewed vertices for manual modeling. Does not move the mesh"
    bl_options = {"UNDO"}

    def execute(self, context):
        s = context.scene.astra
        try:
            if token(s) != s.token:
                raise ValueError("Preview the current selection first.")
            sel = current(context, s)
            obj = sel.part.obj
            if (
                obj.library
                or obj.data.library
                or obj.override_library
                or obj.hide_select
                or obj.data.users > 1
            ):
                raise ValueError("Select a local, selectable single-user mesh.")
            if context.area and context.area.type != "VIEW_3D":
                context.area.type = "VIEW_3D"
            bpy.ops.object.select_all(action="DESELECT")
            context.view_layer.objects.active = obj
            obj.select_set(True)
            context.tool_settings.mesh_select_mode = (True, False, False)
            import numpy as np

            for seq in (obj.data.edges, obj.data.polygons):
                seq.foreach_set("select", np.zeros(len(seq), dtype=bool))
            obj.data.vertices.foreach_set("select", np.ascontiguousarray(sel.weights > 0.0))
            obj.data.update()
            bpy.ops.object.mode_set(mode="EDIT")
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


class ASTRA_OT_apply(Operator):
    bl_idname = "astra.apply"
    bl_translation_context = CTX
    bl_label = "Apply and compare"
    bl_description = "Edit mesh vertices in Object Mode. Use Blender Undo to revert"
    bl_options = {"UNDO"}

    def execute(self, context):
        s = context.scene.astra
        try:
            if token(s) != s.token:
                raise ValueError("Preview the current selection first.")
            out = new_folder(s, "edit")
            result = apply(
                context,
                current(context, s),
                s.tool,
                output=out,
                delta=list(s.delta),
                factors=list(s.factors),
                amount=s.amount,
                strength=s.strength,
                iterations=s.iterations,
            )
            s.source, s.last = str(out / "after"), str(out)
            s.token = s.summary = ""
            self.report({"INFO"}, f"{result['moved']} vertices moved")
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


class ASTRA_OT_compare(Operator):
    bl_idname = "astra.compare"
    bl_translation_context = CTX
    bl_label = "Compare to baseline"
    bl_description = "Recapture current geometry at the first camera settings, including manual edits"

    def execute(self, context):
        s = context.scene.astra
        try:
            new, out = new_folder(s, "views"), new_folder(s, "diff")
            observe(context, new, reference=s.baseline)
            compare(s.baseline, new, out)
            s.source, s.last = str(new), str(out)
            s.token = s.summary = ""
        except Exception as exc:
            self.report({"ERROR"}, message(str(exc)))
            return {"CANCELLED"}
        return {"FINISHED"}


class AstraPanel:
    bl_translation_context = CTX
    bl_label = "Astra Modeler"
    bl_category = "Astra"
    bl_region_type = "UI"

    def draw(self, context):
        s = context.scene.astra
        layout = self.layout
        if context.mode != "OBJECT":
            layout.label(text_ctxt=CTX, text="Switch to Object Mode", icon="INFO")
            return
        box = layout.box()
        path_field(box, s, "folder")
        if not bpy.data.is_saved and s.folder.startswith("//"):
            box.label(text_ctxt=CTX, text="Unsaved file uses temp folder", icon="INFO")
        box.prop(s, "geometry")
        box.prop(s, "size")
        box.prop(s, "selected")
        box.operator("astra.capture", icon="RENDER_STILL")
        if context.area.type == "IMAGE_EDITOR":
            layout.operator("astra.show", text_ctxt=CTX, text="Return to 3D", icon="VIEW3D").kind = "3d"
        if not s.source:
            return
        box = layout.box()
        box.prop(s, "view")
        row = box.row(align=True)
        row.operator("astra.show", text_ctxt=CTX, text="Single view").kind = "view"
        row.operator("astra.show", text_ctxt=CTX, text="All views").kind = "sheet"
        box.prop(s, "mode")
        if s.mode == "volume":
            box.label(text_ctxt=CTX, text="Reaches through walls", icon="ERROR")
        if s.mode in ("brush", "volume"):
            box.prop(s, "radius")
            box.prop(s, "hardness")
        box.prop(s, "project")
        if context.area.type == "IMAGE_EDITOR":
            box.operator("astra.click", icon="EYEDROPPER")
        row = box.row(align=True)
        row.prop(s, "x")
        row.prop(s, "y")
        box.operator("astra.pick", icon="RESTRICT_SELECT_OFF")
        if s.token == token(s):
            box.label(translate=False, text=s.summary, icon="MESH_DATA")
            box.operator(
                "astra.show", text_ctxt=CTX, text="Show selection", icon="IMAGE_DATA"
            ).kind = "pick"
            box.operator("astra.transfer", icon="EDITMODE_HLT")
            box = layout.box()
            box.prop(s, "tool")
            for prop in dict(
                move=["delta"],
                scale=["factors"],
                inflate=["amount"],
                smooth=["iterations", "strength"],
                flatten=["strength"],
                fair=["strength"],
            )[s.tool]:
                box.prop(s, prop)
            box.operator("astra.apply", icon="CHECKMARK")
        layout.operator("astra.compare")
        if s.last:
            layout.operator(
                "astra.show", text_ctxt=CTX, text="Show comparison", icon="IMAGE_DATA"
            ).kind = "diff"


class ASTRA_PT_View(AstraPanel, Panel):
    bl_space_type = "VIEW_3D"


class ASTRA_PT_Image(AstraPanel, Panel):
    bl_space_type = "IMAGE_EDITOR"


CLASSES = (
    ASTRA_PG_Settings,
    ASTRA_OT_capture,
    ASTRA_OT_show,
    ASTRA_OT_pick,
    ASTRA_OT_click,
    ASTRA_OT_transfer,
    ASTRA_OT_apply,
    ASTRA_OT_compare,
    ASTRA_PT_View,
    ASTRA_PT_Image,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.astra = PointerProperty(type=ASTRA_PG_Settings)


def unregister():
    del bpy.types.Scene.astra
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
