# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar for read-only studies. Only Studio can apply an explicitly chosen recipe."""

import json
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

from ..i18n import CTX, message, notice, tr
from ..spec import Project, read
from ..studio import options, session
from ..surface.stage import STAMP
from ..ui import blend_path, choices, path_field
from . import pick, scope, service
from .decision import plan
from .guide import Guide
from .service import PACKAGE, local, review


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
        translation_context=CTX,
        name="OpenCV Python",
        subtype="FILE_PATH",
        description="Absolute path to a trusted local Python with numpy and opencv-python-headless",
    )

    def draw(self, context):
        self.layout.label(text_ctxt=CTX, text="Reference Fit • Optional OpenCV worker")
        path_field(self.layout, self, "fit_python")
        notice(self.layout, "Use a trusted absolute executable path. Built-in needs no setup.")


class ASTRA_PG_Fit(PropertyGroup):
    refs: StringProperty(
        translation_context=CTX,
        name="Ref IDs",
        default="face",
        description="Space-separated reference IDs for guide authoring",
    )
    editor: StringProperty(
        translation_context=CTX, name="Guide editor", subtype="DIR_PATH", options={"SKIP_SAVE"}
    )
    project: blend_path(translation_context=CTX, name="Project", subtype="FILE_PATH")
    guide: blend_path(translation_context=CTX, name="Fit guide", subtype="FILE_PATH", update=guide_changed)
    lock: blend_path(translation_context=CTX, name="Alignment lock", subtype="FILE_PATH")
    corrections: blend_path(translation_context=CTX, name="Mask edits", subtype="FILE_PATH")
    plan: blend_path(translation_context=CTX, name="Test plan", subtype="FILE_PATH")
    preserve: BoolProperty(
        translation_context=CTX,
        name="Keep generated bone hierarchy",
        default=True,
        description="In full figures, hold changes to generated bone names or parents. Does not verify movement",
    )
    shape: BoolProperty(
        translation_context=CTX,
        name="Fit contours in 3D",
        description="Project and refine paired eye shapes or selected fringe tips, widths and bends. Requires OpenCV. Each proposal is rebuilt and checked before manual review",
        update=shape_changed,
    )
    flow: BoolProperty(
        translation_context=CTX,
        name="Track fringe contours",
        update=flow_changed,
        description="Use forward/backward optical flow to suggest horizontal and vertical tip changes. Hair suggestions only",
    )
    stability: BoolProperty(
        translation_context=CTX,
        name="Check ±1 px",
        description="Require all shifts to pass for suggestions and plans in up to three required views",
    )
    rounds: IntProperty(translation_context=CTX, name="Max rounds", default=1, min=1, max=3)
    backend: EnumProperty(
        translation_context=CTX,
        name="Backend",
        items=(
            ("builtin", "Built-in", "Use Blender only"),
            ("opencv", "OpenCV", "Run a trusted Python configured in add-on preferences"),
        ),
        options={"SKIP_SAVE"},
    )
    previous: blend_path(translation_context=CTX, name="Compare with", subtype="DIR_PATH")
    pair: StringProperty(
        translation_context=CTX, name="Comparison", subtype="DIR_PATH", options={"SKIP_SAVE"}
    )
    folder: StringProperty(
        translation_context=CTX, name="Report", subtype="DIR_PATH", options={"SKIP_SAVE"}
    )
    report_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    status: StringProperty(translation_context=CTX, name="Status", options={"SKIP_SAVE"})

    available: StringProperty(options={"HIDDEN"})
    guide_key: StringProperty(options={"HIDDEN"})
    part_hint: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    has_plan: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    move: BoolVectorProperty(translation_context=CTX, name="Movable locks", size=6, default=(True,) * 6)
    lock_note: StringProperty(options={"SKIP_SAVE"})
    exported: StringProperty(
        translation_context=CTX, name="New guide", subtype="FILE_PATH", options={"SKIP_SAVE"}
    )
    marks: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    post_marks: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    columns: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    report_inputs: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    report_action: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_plan: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_study: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_study_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    detached: StringProperty(
        translation_context=CTX, name="Earlier snapshot", subtype="DIR_PATH", options={"SKIP_SAVE"}
    )
    finish_base: blend_path(
        translation_context=CTX,
        name="Earlier finish",
        subtype="DIR_PATH",
        description="Optional finished measurement or recheck folder with the same reference masks",
    )
    study: blend_path(
        translation_context=CTX,
        name="Proposal",
        subtype="DIR_PATH",
        description="Optional Fit study containing the chosen recipe",
    )
    after_finish: BoolProperty(
        translation_context=CTX,
        name="Recheck after creating stage",
        description="Measure the finished scene automatically using the same references and masks",
    )
    post: StringProperty(translation_context=CTX, name="Recheck", subtype="DIR_PATH", options={"SKIP_SAVE"})
    post_key: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    post_summary: StringProperty(options={"HIDDEN", "SKIP_SAVE"})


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
    bl_translation_context = CTX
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
            elif self.action == "transfer":
                if scene.get(STAMP):
                    raise ValueError("Use the editable scene for Studio")
                transfer(context, s)
            return {"FINISHED"}
        except Exception as exc:
            s.status = str(exc)
            self.report({"ERROR"}, message(s.status))
            return {"CANCELLED"}


def locks(ui, s, stage, fresh):
    box = ui.box()
    row = box.row(align=True)
    row.label(text_ctxt=CTX, text="Fringe locks", icon="CURVES_DATA")
    row.operator("astra.fit_locks", text_ctxt=CTX, text="Reload" if s.available else "Load").action = "load"
    row = box.row(align=True)
    row.operator("astra.fit_pick", text_ctxt=CTX, text="Pick in 3D", icon="EYEDROPPER")
    row.operator("astra.fit_locks", text_ctxt=CTX, text="Use selected").action = "from_selection"
    if s.available:
        chosen = pick.selection(s, validate=False)
        row = box.row(align=True)
        for action, label in (("all", "All"), ("none", "None"), ("clear", "Use guide")):
            row.operator("astra.fit_locks", text_ctxt=CTX, text=label).action = action
        try:
            counts = json.loads(s.columns) if s.columns and fresh else {}
        except ValueError:
            counts = {}
        for k in s.available.split():
            if k not in scope.FRINGE:
                continue
            row = box.row(align=True)
            row.prop(s, "move", index=scope.FRINGE.index(k), translate=False, text=k)
            op = row.operator("astra.fit_locks", text_ctxt=CTX, text="Only")
            op.action, op.key = "only", k
            if k in counts:
                for detail in counts[k]:
                    box.label(translate=False, text="  " + detail)
        if chosen:
            box.label(
                translate=False,
                text=tr("{count} movable • fixed masks").format(count=len(chosen)),
                icon="CHECKMARK",
            )
            if stage:
                box.operator(
                    "astra.fit_locks", text_ctxt=CTX, text="Edit these in source", icon="BACK"
                ).action = "source"
            else:
                box.operator(
                    "astra.fit_locks", text_ctxt=CTX, text="Save as new guide", icon="EXPORT"
                ).action = "export"
            if s.exported:
                path_field(box, s, "exported")
        else:
            box.label(text_ctxt=CTX, text="Choose a movable lock", icon="ERROR")
    if s.lock_note:
        notice(box, s.lock_note)


def issues(ui, s, marks):
    if not marks:
        return
    try:
        rows = json.loads(marks)
    except ValueError:
        return
    ui.label(text_ctxt=CTX, text="Local gaps • visible surface")
    for name, kind, piece, gap in rows[:4]:
        row = ui.row(align=True)
        row.label(translate=False, text=f"{name}  {tr(kind)}  {gap:.1f} px")
        row = ui.row(align=True)
        row.label(translate=False, text="  " + piece)
        key = piece.removeprefix("Hair.")
        if kind == "outside" and piece.startswith("Hair.") and key in s.available.split():
            op = row.operator("astra.fit_locks", text_ctxt=CTX, text="Only")
            op.action, op.key = "only", key


def job_panel(ui, s):
    job = service.active()
    if job:
        box = ui.box()
        box.label(translate=False, text=job.scene_name + " • " + tr(job.action), icon="TIME")
        box.progress(
            factor=job.fraction, text=f"{job.fraction:.0%}    {time.monotonic() - job.started:.0f} s"
        )
        notice(box, job.label)
        if job.stopping is None:
            box.operator("astra.fit", text_ctxt=CTX, text="Cancel job", icon="CANCEL").action = "cancel"
    if s.status:
        notice(ui, s.status)
    if s.detached:
        ui.operator(
            "astra.fit", text_ctxt=CTX, text="Open earlier snapshot", icon="FILE_FOLDER"
        ).action = "detached"


class ASTRA_PT_Fit(Panel):
    bl_translation_context = CTX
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
            ui.label(translate=False, text=tr("{stage} • finished stage").format(stage=stage))
        else:
            ui.prop(scene.astra_character, "name")
        path_field(ui, scene.astra, "folder")
        ui.prop(s, "backend")
        free = service.active() is None
        if s.backend == "opencv":
            addon = context.preferences.addons.get(PACKAGE)
            if addon and not addon.preferences.fit_python:
                path_field(ui, addon.preferences, "fit_python")
                notice(ui, "Choose a trusted Python with OpenCV in add-on preferences.")
            row = ui.row()
            row.enabled = free
            row.operator(
                "astra.fit", text_ctxt=CTX, text="Test OpenCV worker", icon="CHECKMARK"
            ).action = "probe"
        box = ui.box()
        box.label(text_ctxt=CTX, text="1   References & masks", icon="IMAGE_DATA")
        path_field(box, s, "project")
        path_field(box, s, "lock")
        row = box.row(align=True)
        row.prop(s, "refs")
        job = row.row(align=True)
        job.enabled = free
        job.operator("astra.fit", text_ctxt=CTX, text="New guide").action = "author"
        if s.editor:
            box.operator(
                "astra.fit", text_ctxt=CTX, text="Open guide folder", icon="FILE_FOLDER"
            ).action = "editor"
        path_field(box, s, "guide")
        path_field(box, s, "corrections")
        hair = s.guide and (s.available or s.part_hint in ("", "hair"))
        if hair:
            locks(ui, s, stage, fresh)
        ui.label(text_ctxt=CTX, text="2   Measure" if stage else "2   Measure & compare", icon="VIEWZOOM")
        if not stage:
            ui.prop(s, "preserve")
            if s.backend == "opencv":
                ui.prop(s, "stability")
                if s.guide and s.part_hint in ("", "eyes", "hair"):
                    ui.prop(s, "shape")
                    if s.shape:
                        if s.part_hint == "eyes":
                            notice(ui, "Pair iris masks. Add both eye openings for size and tilt.")
                        elif s.part_hint == "hair" or s.available:
                            notice(ui, "Selected locks only · tips, widths and bends. Depth stays fixed.")
                        else:
                            notice(
                                ui, "Paired eyes or selected fringe locks · slower, runs in the background."
                            )
                if hair:
                    ui.prop(s, "flow", text_ctxt=CTX, text="Track tips only")
        col = ui.column()
        col.enabled = bool(free and s.guide and s.project)
        col.operator("astra.fit", text_ctxt=CTX, text="Measure", icon="VIEWZOOM").action = "measure"
        if not stage:
            row = col.row(align=True)
            row.prop(s, "rounds")
            row.enabled = s.part_hint in ("", "hair", "eyes")
            row.operator("astra.fit", text_ctxt=CTX, text="Suggest").action = "suggest"
            path_field(col, s, "plan")
            if s.plan:
                col.operator("astra.fit", text_ctxt=CTX, text="Evaluate plan").action = "plan"
        if s.folder:
            box = ui.box()
            box.operator(
                "astra.fit", text_ctxt=CTX, text="Open report folder", icon="FILE_FOLDER"
            ).action = "folder"
            if not fresh:
                notice(box, tr("{reason} • re-run Fit").format(reason=message(reason)))
            if not stage and s.report_action in ("plan", "suggest") and s.has_plan:
                row = box.row()
                row.enabled = fresh and free
                row.operator(
                    "astra.fit", text_ctxt=CTX, text="Send plan to Studio", icon="FORWARD"
                ).action = "transfer"
            if fresh:
                issues(box, s, s.marks)
            path_field(box, s, "previous")
            if s.previous:
                row = box.row()
                row.enabled = free
                row.operator("astra.fit", text_ctxt=CTX, text="Compare baselines").action = "compare"
                if s.pair:
                    box.operator(
                        "astra.fit", text_ctxt=CTX, text="Open comparison", icon="FILE_FOLDER"
                    ).action = "pair"
        box = ui.box()
        box.label(text_ctxt=CTX, text="3   Finish review", icon="RENDER_STILL")
        if not stage:
            box.prop(s, "after_finish")
        if stage or s.after_finish:
            path_field(box, s, "finish_base")
            path_field(box, s, "study")
            if stage:
                row = box.row()
                row.enabled = free
                row.operator(
                    "astra.fit", text_ctxt=CTX, text="Recheck finish", icon="VIEWZOOM"
                ).action = "recheck"
                if s.post:
                    reason = service.stale(scene, post=True)
                    if reason:
                        notice(box, tr("{reason} • recheck finish").format(reason=message(reason)))
                    else:
                        issues(box, s, s.post_marks)
                    if s.post_summary:
                        notice(box, s.post_summary)
                    box.operator(
                        "astra.fit", text_ctxt=CTX, text="Open recheck", icon="FILE_FOLDER"
                    ).action = "post"
                    box.operator(
                        "astra.fit", text_ctxt=CTX, text="Use as finish baseline"
                    ).action = "baseline"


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
