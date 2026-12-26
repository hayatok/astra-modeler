# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference studies and presentation scenes in Blender's Astra sidebar."""

from pathlib import Path

import bpy
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

from ..character.construct import collection_name, read_character
from ..character.ui import refresh
from ..diagnostics import evaluate
from ..motion import Changes, execute
from ..observe import fresh
from ..projection import World
from ..spec import Project, read
from ..ui import blend_path, choices, new_folder
from ..variants import choose, preview
from ..workspace_ui import load_project, local, queue, sheets
from . import briefs, stage, study
from .expressions import EXPRESSIONS

DEMO = Path(__file__).resolve().parents[1] / "demo" / "surface"
EXAMPLES = (
    ("pleats", "Lyra • face, sections and pleats", "Starter figure with original edge anchors"),
    ("face", "Face normal map", "A frontal camera-space normal pass"),
    ("surface", "Auxiliary images only", "Examine the effect of unanchored images"),
    ("anchored", "With original edges", "Use sparse original anchors"),
    ("scan-normal_sheet", "Check full normal sheet", "Occlusions require an isolated component"),
    ("scan-turnaround", "Check turnaround", "Compare all three silhouette views"),
    ("scan-skirt", "Skirt cross sections", "Study the isolated component"),
    ("loft", "Standalone loft", "An independent mesh with explicit stations"),
    ("courier", "Lyra • existing fitted figure", "Add the normal and crease study to the fitted character"),
)


class ASTRA_PG_Surface(PropertyGroup):
    guide: blend_path(name="Surface guide", subtype="FILE_PATH")
    example: EnumProperty(name="Example", items=EXAMPLES)
    request: EnumProperty(name="Drawing", items=choices(briefs.KINDS), default="normal")
    part: StringProperty(name="Part ID", default="face")
    ids: StringProperty(name="Source IDs", default="face", description="Comma-separated original panel IDs")
    show_request: BoolProperty(name="Request a drawing")
    style: EnumProperty(
        name="Finish",
        items=(
            ("cel", "Cel", "Two-tone material and colored outlines"),
            ("studio", "Studio", "Keep the source materials"),
        ),
    )
    stroke: FloatProperty(name="Ink width", default=1.0, min=0, max=2.4)
    light: FloatVectorProperty(
        name="Key direction", size=3, default=(-0.49, -0.69, 0.54), subtype="DIRECTION"
    )
    rig: BoolProperty(name="Pose controls", description="Full character, including hands, hair and pleats")
    motion: BoolProperty(
        name="Greeting loop", description="Add a four second motion study on the new armature"
    )
    status: StringProperty(name="Status", options={"HIDDEN"})
    last: blend_path(name="Study", subtype="DIR_PATH")
    candidate: blend_path(name="Comparison", subtype="DIR_PATH")
    pending: StringProperty(options={"HIDDEN"})
    saved_stage: StringProperty(options={"HIDDEN"})


def _activate_camera(context, camera):
    scene = context.scene
    stage._set(scene, camera, scene.render.resolution_y)
    if context.space_data and context.space_data.type == "VIEW_3D":
        space = context.space_data
        space.camera = camera
        space.overlay.show_overlays = False
        space.shading.type = "SOLID"
        space.shading.color_type = "VERTEX"
        space.shading.light = "STUDIO"
        space.shading.show_specular_highlight = False
        space.shading.show_backface_culling = True
        space.region_3d.view_perspective = "CAMERA"
        space.region_3d.view_camera_zoom = 13


def _study(context, s, w):
    p = load_project(w, True)
    guide = read(local(s.guide))
    name = guide.get("name", "Lyra")
    existing = collection_name(name) in bpy.data.collections
    out = new_folder(context.scene.astra, "surface")
    info = study.run(context, p, guide, out, existing=existing)
    s.last = str(out)
    s.pending = s.candidate = ""
    entries = []
    for f in sorted(out.glob("*.png")):
        entries.append((f.stem, f.stem, f.name, []))
    if "queue" in info:
        queue(w, out / "requests.json")
    if info.get("proposed"):
        bad = [k for k, v in info.get("checks", {}).items() if v != "pass"]
        if "variants" in info:
            comp = new_folder(context.scene.astra, "study-preview")
            preview(context, Project.load(out / "project.json"), read(out / "variants.json"), out, comp)
            s.candidate = str(comp)
            s.pending = "choose"
            entries.insert(0, ("variants", "Compare surfaces", str(comp / "variants.png"), []))
        else:
            s.pending = "build"
        s.status = ("Check " + ", ".join(bad)) if bad else "Candidate ready • source untouched"
        if "normal_angle_deg" in info:
            a, b = info["normal_angle_deg"]
            s.status += f" / {a:.2f}° → {b:.2f}°"
    elif info["blocked"]:
        s.status = "Check occlusion and the reference queue"
    else:
        s.status = "Study complete • no change proposed"
    sheets(w, out, entries)


def _apply(context, s):
    if not s.pending:
        raise ValueError("Run a study first")
    root = local(s.last)
    project = Project.load(root / "project.json")
    with Changes(context) as txn:
        if s.pending == "choose":
            source = local(s.candidate)
            result = choose(context, source, "surface", txn)["changes"]
            project = Project(read(source / "variants.json")["project"], source)
        elif s.pending == "build":
            result = execute(context, txn, project, read(root / "recipe.json"), root)
        else:
            raise ValueError("Unknown study operation")
        if result.get("character"):
            checked = evaluate(World(context, project, paint=False))
            if not checked or any(r["status"] != "pass" for r in checked.values()):
                raise ValueError("Review the character checks before accepting this study")
            refresh(context.scene.astra_character, result["character"][0]["recipe"])
        txn.commit()
    s.pending = ""
    s.status = "Surface applied • Undo available"


class ASTRA_OT_Surface(Operator):
    bl_idname = "astra.surface"
    bl_label = "Astra Surface"
    bl_options = {"UNDO"}
    action: StringProperty(default="study")
    target: StringProperty()

    def execute(self, context):
        scene = context.scene
        s = scene.astra_surface
        w = scene.astra_workspace
        c = scene.astra_character
        try:
            if context.mode != "OBJECT":
                raise ValueError("Switch to Object Mode")
            if self.action == "sample":
                w.project = str(DEMO / "project.json")
                s.guide = str(DEMO / (s.example + ".json"))
                s.pending = s.candidate = s.last = ""
                s.status = "Lyra example loaded • Run study"
            elif self.action == "request":
                ids = [key.strip() for key in s.ids.split(",") if key.strip()]
                part = s.part.strip() or None
                out = new_folder(scene.astra, "blueprint")
                with fresh(out) as folder:
                    result = briefs.plan(load_project(w, True), folder, s.request, part, ids or None)
                queue(w, out / "requests.json")
                w.latest = str(out)
                s.status = "Image request • " + result["coverage"][part or "_all"]["status"]
            elif self.action == "study":
                _study(context, s, w)
            elif self.action == "apply":
                _apply(context, s)
            elif self.action == "stage":
                name = c.name
                read_character(context, name)
                destination, info = stage.make(
                    context, name, s.style, s.stroke, s.rig, list(s.light), motion=s.rig and s.motion
                )
                s.saved_stage = destination.name
                _activate_camera(context, destination.camera)
                try:
                    from ..fit.service import after_stage

                    after_stage(context, scene, destination)
                except Exception as exc:
                    destination.astra_fit.status = "Recheck skipped • " + str(exc)
                    self.report({"WARNING"}, destination.astra_fit.status)
                self.report({"INFO"}, "Created " + info["scene"])
                return {"FINISHED"}
            elif self.action == "camera":
                camera = next(
                    o for o in scene.objects if o.type == "CAMERA" and o.get("shot") == self.target
                )
                _activate_camera(context, camera)
                return {"FINISHED"}
            elif self.action in ("original", "return"):
                key = scene.get("source_scene") if self.action == "original" else s.saved_stage
                other = bpy.data.scenes.get(key or "")
                if not other:
                    raise ValueError("Use Blender’s scene selector to find the renamed scene")
                context.window.scene = other
                if other.get(stage.STAMP) and other.camera:
                    _activate_camera(context, other.camera)
                elif context.space_data and context.space_data.type == "VIEW_3D":
                    context.space_data.overlay.show_overlays = True
                    context.space_data.shading.show_backface_culling = False
                    context.space_data.region_3d.view_perspective = "PERSP"
                return {"FINISHED"}
            else:
                raise ValueError("Unsupported Astra surface action")
            self.report({"INFO"}, s.status)
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


def _button(ui, action, label, icon="NONE"):
    b = ui.operator("astra.surface", text=label, icon=icon)
    b.action = action
    return b


class ASTRA_PT_Surface(Panel):
    bl_label = "Astra Surface"
    bl_category = "Astra"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_order = 1

    def draw(self, context):
        ui = self.layout
        scene = context.scene
        s = scene.astra_surface
        c = scene.astra_character
        if scene.get(stage.STAMP):
            _button(ui, "original", "Back to editable scene", "LOOP_BACK")
            ui.label(text="Camera • F12 renders the final colors")
            grid = ui.grid_flow(columns=2, align=True)
            for obj in scene.objects:
                if obj.type == "CAMERA" and obj.get("shot"):
                    _button(grid, "camera", obj["shot"].title(), "CAMERA_DATA").target = obj["shot"]
            arm = next((o for o in scene.objects if o.get("astra_rig")), None)
            if arm:
                if arm.animation_data and arm.animation_data.action:
                    ui.label(text="Keyed controls • Space to play", icon="PLAY")
                row = ui.box()
                for name in EXPRESSIONS:
                    if name in arm:
                        row.prop(arm, '["' + name + '"]', text=name, slider=True)
            return
        if context.mode != "OBJECT":
            ui.label(text="Switch to Object Mode", icon="INFO")
            return
        ui.prop(scene.astra_workspace, "project")
        ui.prop(s, "show_request", toggle=True)
        if s.show_request:
            block = ui.box()
            for key in ("request", "part", "ids"):
                block.prop(s, key)
            _button(block, "request", "Prepare request", "IMAGE_DATA")
        box = ui.box()
        box.label(text="Normals and sections")
        box.prop(s, "example")
        _button(box, "sample", "Load example inputs", "FILE_FOLDER")
        box.prop(s, "guide")
        _button(box, "study", "Run study", "VIEWZOOM")
        if s.pending:
            if s.candidate:
                box.prop(s, "candidate")
            _button(box, "apply", "Apply candidate", "CHECKMARK")
        if s.status:
            box.label(text=s.status)
        if s.last:
            box.prop(s, "last")
        box = ui.box()
        box.label(text="Separate presentation scene")
        box.prop(c, "name")
        box.prop(s, "style", expand=True)
        if s.style == "cel":
            box.prop(s, "stroke")
            box.prop(s, "light")
        box.prop(s, "rig")
        if s.rig:
            box.prop(s, "motion")
        _button(box, "stage", "Make stage", "SCENE_DATA")
        if s.saved_stage:
            _button(box, "return", "Go to stage", "FORWARD")


CLASSES = (ASTRA_PG_Surface, ASTRA_OT_Surface, ASTRA_PT_Surface)


def register():
    done = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            done.append(cls)
        bpy.types.Scene.astra_surface = PointerProperty(type=ASTRA_PG_Surface)
    except Exception:
        for cls in reversed(done):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    del bpy.types.Scene.astra_surface
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
