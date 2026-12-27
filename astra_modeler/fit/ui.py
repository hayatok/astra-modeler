# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar for read-only studies. Only Studio can apply an explicitly chosen recipe."""

import json
import textwrap
import time

import bpy
from bpy.props import (
    BoolProperty,
    BoolVectorProperty,
    EnumProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup

from ..spec import Project, read
from ..studio import options, session
from ..surface.stage import STAMP
from ..ui import blend_path, choices
from . import pick, scope, service
from .decision import plan
from .guide import Guide
from .service import DEMO, PACKAGE, local, review


def guide_changed(self, context):
    self.available = self.guide_key = self.lock_note = self.exported = ""
    self.flow = self.shape = False
    self.part_hint = ""
    # Peek once on explicit selection. Never open a file during panel drawing.
    # A large or incomplete file still gets the full validation when Measure runs.
    path = local(self.guide)
    if path and path.suffix.lower() == ".json":
        try:
            if path.is_file() and path.stat().st_size <= 512 * 1024:
                info = read(path)
                if info.get("format") == "astra-fit-1" and info.get("part") in options.PARTS:
                    self.part_hint = info["part"]
        except (OSError, ValueError, TypeError, RecursionError):
            pass


def shape_changed(self, context):
    if self.shape and self.flow:
        self.flow = False


def flow_changed(self, context):
    if self.flow and self.shape:
        self.shape = False


class ASTRA_Preferences(AddonPreferences):
    bl_idname = PACKAGE
    fit_python: StringProperty(
        name="OpenCV Python",
        subtype="FILE_PATH",
        description="Absolute path to a trusted local Python with numpy and opencv-python-headless",
    )

    def draw(self, context):
        self.layout.label(text="Reference Fit • Optional OpenCV worker")
        self.layout.prop(self, "fit_python")
        self.layout.label(text="Use a trusted absolute executable path. Built-in needs no setup.")


class ASTRA_PG_Fit(PropertyGroup):
    refs: StringProperty(
        name="Ref IDs", default="face", description="Space-separated reference IDs for guide authoring"
    )
    editor: StringProperty(name="Guide editor", subtype="DIR_PATH", options={"SKIP_SAVE"})
    project: blend_path(name="Project", subtype="FILE_PATH")
    guide: blend_path(name="Fit guide", subtype="FILE_PATH", update=guide_changed)
    lock: blend_path(name="Alignment lock", subtype="FILE_PATH")
    corrections: blend_path(name="Mask edits", subtype="FILE_PATH")
    plan: blend_path(name="Test plan", subtype="FILE_PATH")
    preserve: BoolProperty(
        name="Keep generated bone hierarchy",
        default=True,
        description="In full figures, hold changes to generated bone names or parents. Does not verify movement",
    )
    shape: BoolProperty(
        name="Fit contours in 3D",
        description="Project and refine paired eye shapes or selected fringe tips, widths and bends. Requires OpenCV. Each proposal is rebuilt and checked before manual review",
        update=shape_changed,
    )
    flow: BoolProperty(
        name="Track fringe contours",
        update=flow_changed,
        description="Use forward/backward optical flow to suggest horizontal and vertical tip changes. Hair suggestions only",
    )
    stability: BoolProperty(
        name="Check ±1 px",
        description="Require all shifts to pass for suggestions and plans in up to three required views",
    )
    rounds: IntProperty(name="Max rounds", default=1, min=1, max=3)
    backend: EnumProperty(
        name="Backend",
        items=(
            ("builtin", "Built-in", "Use Blender only"),
            ("opencv", "OpenCV", "Run a trusted Python configured in add-on preferences"),
        ),
        options={"SKIP_SAVE"},
    )
    previous: blend_path(name="Compare with", subtype="DIR_PATH")
    pair: StringProperty(name="Comparison", subtype="DIR_PATH", options={"SKIP_SAVE"})
    folder: StringProperty(name="Report", subtype="DIR_PATH", options={"SKIP_SAVE"})
    report_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    status: StringProperty(name="Status", options={"SKIP_SAVE"})

    available: StringProperty(options={"HIDDEN"})
    guide_key: StringProperty(options={"HIDDEN"})
    part_hint: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    has_plan: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    move: BoolVectorProperty(name="Movable locks", size=6, default=(True,) * 6)
    lock_note: StringProperty(options={"SKIP_SAVE"})
    exported: StringProperty(name="New guide", subtype="FILE_PATH", options={"SKIP_SAVE"})
    marks: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    post_marks: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    columns: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    report_inputs: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    report_action: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_plan: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_study: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_study_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    detached: StringProperty(name="Earlier snapshot", subtype="DIR_PATH", options={"SKIP_SAVE"})
    finish_base: blend_path(
        name="Earlier finish",
        subtype="DIR_PATH",
        description="Optional finished measurement or recheck folder with the same reference masks",
    )
    study: blend_path(
        name="Proposal", subtype="DIR_PATH", description="Optional Fit study containing the chosen recipe"
    )
    after_finish: BoolProperty(
        name="Recheck after creating stage",
        description="Measure the finished scene automatically using the same references and masks",
    )
    post: StringProperty(name="Recheck", subtype="DIR_PATH", options={"SKIP_SAVE"})
    post_key: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    post_summary: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    examples: BoolProperty(name="Examples", options={"SKIP_SAVE"})


def inputs(s):
    if not s.project or not s.guide:
        raise ValueError("Choose an Astra project and a Fit guide")
    return scope.configure(
        Guide(Project.load(local(s.project)), local(s.guide), local(s.lock), local(s.corrections)),
        pick.selection(s),
    )


def validated(context, s):
    if s.report_action not in ("suggest", "plan") or service.stale(context.scene, verify=True):
        raise ValueError("Fit inputs or selected locks changed. Re-run Fit before using the plan.")
    folder, report = review(s)
    solver = None
    if s.report_action == "suggest" and s.backend == "opencv":
        solver = "shape" if s.shape else "contour_flow" if s.flow else None
    if report.get("solver") != solver:
        raise ValueError("The suggestion method changed. Re-run Fit before using the plan.")
    selection = plan(report)
    if not selection:
        raise ValueError("No eligible alternatives")
    path = folder / "plan.json"
    if selection != read(path):
        raise ValueError("The plan differs from the measured alternatives")
    guide = inputs(s)
    if (
        guide.stamp != report["stamp"]
        or guide.correction_id != report["corrections"]
        or report.get("selected_locks") != getattr(guide, "selected_locks", None)
    ):
        raise ValueError("The references, masks or selected locks changed. Re-run Fit first.")
    row = session.source(context, context.scene.astra_character.name)
    options.choices(row, guide.part, selection)
    return path, selection


def transfer(context, s):
    path, selection = validated(context, s)
    studio = context.scene.astra_studio
    studio.part = selection["part"]
    studio.plan = str(path)
    studio.manual = False
    # A previous rendered comparison remains on disk, but can no longer be
    # applied as though it had been rendered from a newly transferred plan.
    studio.folder = s.sent_study = s.sent_study_id = ""
    studio.pick = "base"
    studio.status = "Render the Fit alternatives before choosing"
    s.sent_plan = str(path)
    s.sent_id = selection["id"]
    s.status = "Plan ready in Astra Studio • Parts"


def check_transfer(context, *, apply=False, study=None):
    """For plans sent by Fit, check again before comparison and manual application."""
    s = context.scene.astra_fit
    studio = context.scene.astra_studio
    linked = s.sent_plan and local(studio.plan) == local(s.sent_plan)
    if apply:
        rendered = s.sent_study and local(studio.folder) == local(s.sent_study)
        if not (rendered or linked):
            return False
        if not (rendered and linked):
            raise ValueError("Render the current Fit plan in Studio before applying")
        if study is None:
            from ..studio.records import Study

            study = Study(local(studio.folder))
        if s.sent_study_id != study.id:
            raise ValueError("The rendered comparison changed. Render the Fit plan again.")
    elif not linked:
        return False
    path, selection = validated(context, s)
    if path != local(studio.plan) or s.sent_id != selection["id"] or studio.part != selection["part"]:
        raise ValueError("Re-send the current Fit plan and render again")
    return True


class ASTRA_OT_Fit(Operator):
    bl_idname = "astra.fit"
    bl_label = "Astra Reference Fit"
    bl_description = (
        "Measure visible mesh regions or prepare a Studio comparison. Does not modify the model"
    )
    action: EnumProperty(
        items=choices(
            (
                *service.JOBS,
                "cancel",
                "pair",
                "editor",
                "folder",
                "transfer",
                "hair",
                "eyes",
                "post",
                "baseline",
                "detached",
            )
        )
    )

    def execute(self, context):
        scene = context.scene
        s = scene.astra_fit
        try:
            if self.action == "cancel":
                service.cancel()
                return {"FINISHED"}
            if context.mode != "OBJECT":
                raise ValueError("Use Object Mode")
            if self.action in service.JOBS:
                service.start(context, self.action)
            elif self.action in ("pair", "editor", "post", "detached", "folder"):
                path = review(s)[0] if self.action == "folder" else local(getattr(s, self.action))
                if not path or not (path / "index.html").is_file():
                    raise ValueError("Missing comparison folder")
                bpy.ops.wm.path_open(filepath=str(path))
            elif self.action == "baseline":
                if not s.post or not (local(s.post) / "recheck.json").is_file():
                    raise ValueError("Run a recheck first")
                s.finish_base = s.post
                source = bpy.data.scenes.get(scene.get("source_scene", ""))
                if source and source.astra_fit.project == s.project and source.astra_fit.guide == s.guide:
                    source.astra_fit.finish_base = s.post
                s.status = "Earlier finish set • run again after editing"
            elif self.action in ("hair", "eyes"):
                s.project = str(DEMO / "character/project.json")
                s.guide = str(DEMO / "fit" / (self.action + ".json"))
                s.lock = s.corrections = s.plan = s.report_id = s.folder = s.study = s.finish_base = ""
                s.part_hint = self.action
                s.status = "Loaded Lyra reference settings"
            elif self.action == "transfer":
                if scene.get(STAMP):
                    raise ValueError("Use the editable scene for Studio")
                transfer(context, s)
            return {"FINISHED"}
        except Exception as exc:
            s.status = str(exc)
            self.report({"ERROR"}, s.status)
            return {"CANCELLED"}


def wrap(ui, text):
    for line in textwrap.wrap(
        text,
        width=max(24, int(bpy.context.region.width / (7.4 * bpy.context.preferences.system.ui_scale)) - 5),
    ):
        ui.label(text=line)


def locks(ui, s, stage, fresh):
    box = ui.box()
    row = box.row(align=True)
    row.label(text="Fringe locks", icon="CURVES_DATA")
    row.operator("astra.fit_locks", text="Reload" if s.available else "Load").action = "load"
    row = box.row(align=True)
    row.operator("astra.fit_pick", text="Pick in 3D", icon="EYEDROPPER")
    row.operator("astra.fit_locks", text="Use selected").action = "from_selection"
    if s.available:
        chosen = pick.selection(s, validate=False)
        row = box.row(align=True)
        for action, label in (("all", "All"), ("none", "None"), ("clear", "Use guide")):
            row.operator("astra.fit_locks", text=label).action = action
        try:
            counts = json.loads(s.columns) if s.columns and fresh else {}
        except ValueError:
            counts = {}
        for k in s.available.split():
            if k not in scope.FRINGE:
                continue
            row = box.row(align=True)
            row.prop(s, "move", index=scope.FRINGE.index(k), text=k)
            op = row.operator("astra.fit_locks", text="Only")
            op.action, op.key = "only", k
            if k in counts:
                for message in counts[k]:
                    box.label(text="  " + message)
        if chosen:
            box.label(text=f"{len(chosen)} movable • fixed masks", icon="CHECKMARK")
            if stage:
                box.operator("astra.fit_locks", text="Edit these in source", icon="BACK").action = "source"
            else:
                box.operator("astra.fit_locks", text="Save as new guide", icon="EXPORT").action = "export"
            if s.exported:
                box.prop(s, "exported")
        else:
            box.label(text="Choose a movable lock", icon="ERROR")
    if s.lock_note:
        wrap(box, s.lock_note)


def issues(ui, s, marks):
    if not marks:
        return
    try:
        rows = json.loads(marks)
    except ValueError:
        return
    ui.label(text="Local gaps • visible surface")
    for name, kind, piece, gap in rows[:4]:
        row = ui.row(align=True)
        row.label(text=f"{name}  {kind}  {gap:.1f} px")
        row = ui.row(align=True)
        row.label(text="  " + piece)
        key = piece.removeprefix("Hair.")
        if kind == "outside" and piece.startswith("Hair.") and key in s.available.split():
            op = row.operator("astra.fit_locks", text="Only")
            op.action, op.key = "only", key


def job_panel(ui, s):
    job = service.active()
    if job:
        box = ui.box()
        box.label(text=job.scene_name + " • " + job.action, icon="TIME")
        box.progress(
            factor=job.fraction, text=f"{job.fraction:.0%}    {time.monotonic() - job.started:.0f} s"
        )
        wrap(box, job.label)
        if job.stopping is None:
            box.operator("astra.fit", text="Cancel job", icon="CANCEL").action = "cancel"
    if s.status:
        wrap(ui, s.status)
    if s.detached:
        ui.operator("astra.fit", text="Open earlier snapshot", icon="FILE_FOLDER").action = "detached"


class ASTRA_PT_Fit(Panel):
    bl_label = "Astra • Reference Fit"
    bl_category = "Astra"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        scene = context.scene
        s = scene.astra_fit
        ui = self.layout
        stage = scene.get(STAMP)
        reason = service.stale(scene)
        fresh = not reason
        job_panel(ui, s)
        if stage:
            ui.label(text=stage + " • finished stage")
        else:
            ui.prop(scene.astra_character, "name")
        ui.prop(scene.astra, "folder")
        ui.prop(s, "backend")
        free = service.active() is None
        if s.backend == "opencv":
            addon = context.preferences.addons.get(PACKAGE)
            if addon and not addon.preferences.fit_python:
                ui.prop(addon.preferences, "fit_python")
                wrap(ui, "Choose a trusted Python with OpenCV in add-on preferences.")
            row = ui.row()
            row.enabled = free
            row.operator("astra.fit", text="Test OpenCV worker", icon="CHECKMARK").action = "probe"
        box = ui.box()
        box.label(text="1   References & masks", icon="IMAGE_DATA")
        box.prop(s, "project")
        box.prop(s, "lock")
        row = box.row(align=True)
        row.prop(s, "refs")
        job = row.row(align=True)
        job.enabled = free
        job.operator("astra.fit", text="New guide").action = "author"
        if s.editor:
            box.operator("astra.fit", text="Open guide folder", icon="FILE_FOLDER").action = "editor"
        box.prop(s, "guide")
        box.prop(s, "corrections")
        hair = s.guide and (s.available or s.part_hint in ("", "hair"))
        if hair:
            locks(ui, s, stage, fresh)
        ui.label(text="2   Measure" if stage else "2   Measure & compare", icon="VIEWZOOM")
        if not stage:
            ui.prop(s, "preserve")
            if s.backend == "opencv":
                ui.prop(s, "stability")
                if s.guide and s.part_hint in ("", "eyes", "hair"):
                    ui.prop(s, "shape")
                    if s.shape:
                        if s.part_hint == "eyes":
                            wrap(ui, "Pair iris masks. Add both eye openings for size and tilt.")
                        elif s.part_hint == "hair" or s.available:
                            wrap(ui, "Selected locks only · tips, widths and bends. Depth stays fixed.")
                        else:
                            wrap(
                                ui, "Paired eyes or selected fringe locks · slower, runs in the background."
                            )
                if hair:
                    ui.prop(s, "flow", text="Track tips only")
        col = ui.column()
        col.enabled = bool(free and s.guide and s.project)
        col.operator("astra.fit", text="Measure", icon="VIEWZOOM").action = "measure"
        if not stage:
            row = col.row(align=True)
            row.prop(s, "rounds")
            row.enabled = s.part_hint in ("", "hair", "eyes")
            row.operator("astra.fit", text="Suggest").action = "suggest"
            col.prop(s, "plan")
            if s.plan:
                col.operator("astra.fit", text="Evaluate plan").action = "plan"
        if s.folder:
            box = ui.box()
            box.operator("astra.fit", text="Open report folder", icon="FILE_FOLDER").action = "folder"
            if not fresh and s.report_action != "demo":
                wrap(box, reason + " • re-run Fit")
            if not stage and s.report_action in ("plan", "suggest") and s.has_plan:
                row = box.row()
                row.enabled = fresh and free
                row.operator("astra.fit", text="Send plan to Studio", icon="FORWARD").action = "transfer"
            if fresh:
                issues(box, s, s.marks)
            box.prop(s, "previous")
            if s.previous:
                row = box.row()
                row.enabled = free
                row.operator("astra.fit", text="Compare baselines").action = "compare"
                if s.pair:
                    box.operator("astra.fit", text="Open comparison", icon="FILE_FOLDER").action = "pair"
        box = ui.box()
        box.label(text="3   Finish review", icon="RENDER_STILL")
        if not stage:
            box.prop(s, "after_finish")
        if stage or s.after_finish:
            box.prop(s, "finish_base")
            box.prop(s, "study")
            if stage:
                row = box.row()
                row.enabled = free
                row.operator("astra.fit", text="Recheck finish", icon="VIEWZOOM").action = "recheck"
                if s.post:
                    reason = service.stale(scene, post=True)
                    if reason:
                        wrap(box, reason + " • recheck finish")
                    else:
                        issues(box, s, s.post_marks)
                    if s.post_summary:
                        wrap(box, s.post_summary)
                    box.operator("astra.fit", text="Open recheck", icon="FILE_FOLDER").action = "post"
                    box.operator("astra.fit", text="Use as finish baseline").action = "baseline"
        ui.prop(s, "examples", toggle=True)
        if s.examples:
            row = ui.row(align=True)
            row.enabled = free
            for action in ("hair", "eyes"):
                row.operator("astra.fit", text="Lyra " + action.title()).action = action
            row = ui.row()
            row.enabled = free
            row.operator("astra.fit", text="Try Lyra • Temporary demo", icon="PLAY").action = "demo"


CLASSES = (ASTRA_Preferences, ASTRA_PG_Fit, *pick.CLASSES, ASTRA_OT_Fit, ASTRA_PT_Fit)


def register():
    done = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            done.append(cls)
        bpy.types.Scene.astra_fit = PointerProperty(type=ASTRA_PG_Fit)
        service.install()
    except Exception:
        if ASTRA_PG_Fit in done and hasattr(bpy.types.Scene, "astra_fit"):
            service.uninstall()
            del bpy.types.Scene.astra_fit
        for cls in reversed(done):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    service.uninstall()
    del bpy.types.Scene.astra_fit
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
