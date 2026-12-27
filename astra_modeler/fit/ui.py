# SPDX-License-Identifier: GPL-3.0-or-later
"""Sidebar for read-only studies. Only Studio can apply an explicitly chosen recipe."""

import json
import time

import bpy
from bpy.props import (
    BoolProperty,
    BoolVectorProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import AddonPreferences, Operator, Panel, PropertyGroup

from ..i18n import CTX, message, notice, tr
from ..spec import Project, fingerprint, read
from ..studio import options, session
from ..surface.stage import STAMP
from ..ui import blend_path, choices, path_field
from . import pick, scope, service
from .decision import plan
from .guide import Guide
from .service import PACKAGE, local, review


def guide_changed(self, context):
    self.available = self.guide_key = self.lock_note = self.exported = ""
    self.flow = self.shape = self.depth = False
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
    if self.shape:
        self.flow = self.depth = False


def flow_changed(self, context):
    if self.flow:
        self.shape = self.depth = False


def depth_changed(self, context):
    if self.depth:
        self.flow = self.shape = False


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
    turn_check: BoolProperty(
        translation_context=CTX,
        name="Check hair over the eyes",
        description="Use OpenCV to test hair depth on selected locks without changing the character",
    )
    turn_locks: StringProperty(
        translation_context=CTX,
        name="Locks to test",
        description="Choose up to eight fringe, temple or custom locks. Separate names with spaces",
    )
    turn_id: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    turn_key: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    sent_turn: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    turn_ready: BoolProperty(options={"HIDDEN", "SKIP_SAVE"})
    turn_blank: BoolProperty(translation_context=CTX, name="Start without a model")
    turn_preset: EnumProperty(
        translation_context=CTX,
        name="Camera angles",
        items=(
            ("sheet", "Six views", "Front, both obliques, both profiles and back"),
            ("arc", "Front arc · 5", "Both profiles with three views between them"),
            ("orbit", "Orbit · 8", "One view every 45 degrees"),
            ("spin", "Orbit · 24", "One view every 15 degrees"),
        ),
    )
    turn_region: EnumProperty(
        translation_context=CTX,
        name="Framing",
        items=(
            ("head", "Around the head", "Rotate around the posed head"),
            ("whole", "Whole model", "Keep the entire assembly in view"),
        ),
    )
    turn_size: IntProperty(translation_context=CTX, name="Pixels per view", min=128, max=1024, default=512)
    turn_pitch: IntProperty(translation_context=CTX, name="Elevation (°)", min=-55, max=55, default=0)
    turn_span: FloatProperty(
        translation_context=CTX,
        name="Frame width",
        min=0,
        max=50,
        default=0,
        precision=2,
        description="Use zero for automatic framing or enter 0.5 to 50 in unscaled character units",
    )
    turn_smooth: BoolProperty(translation_context=CTX, name="Smooth edges (slower)")
    turn_extra: PointerProperty(
        translation_context=CTX,
        name="Extra meshes",
        type=bpy.types.Collection,
        description="Include visible accessories from one additional collection",
    )
    turn_folder: StringProperty(
        translation_context=CTX, name="Angle sheet folder", subtype="DIR_PATH", options={"SKIP_SAVE"}
    )
    depth: BoolProperty(
        translation_context=CTX,
        name="Fit depth from multiple views",
        description="Fit nose, lips and chin, eye depth or the depth of selected locks using OpenCV",
        update=depth_changed,
    )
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
        description="Require all shifts to pass for suggestions and plans in up to eight required views",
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
        solver = "depth" if s.depth else "shape" if s.shape else "contour_flow" if s.flow else None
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


def validated_turn(context, s):
    """Bind the reviewed alternative to the original scene, lock set and both camera sheets."""
    scene = context.scene
    if not s.turn_folder or not s.turn_ready or scene.get(STAMP):
        raise ValueError("Create a hair proposal on the editable character first")
    if not s.turn_key or s.turn_key != service.form(scene, "turnaround"):
        raise ValueError("The angle sheet inputs changed. Recreate the angle sheet")
    folder = local(s.turn_folder)
    path = folder / "plan.json"
    proposal = read(path)
    message = "The hair proposal changed. Recreate the angle sheet"

    def bound(filename, key):
        data = read(folder / filename)
        if (
            not key
            or not isinstance(data, dict)
            or data.get("id") != key
            or fingerprint({k: v for k, v in data.items() if k != "id"}) != key
        ):
            raise ValueError(message)
        return data

    info = bound("turnaround.json", s.turn_id)
    report = bound("clearance.json", info.get("clearance"))
    option = bound("option/turnaround.json", report.get("option"))
    if (
        report.get("stop") != "proposal"
        or not report.get("attempts")
        or not isinstance(proposal, dict)
        or proposal.get("report") != report["id"]
        or proposal.get("format") != "astra-clearance-plan-1"
        or proposal.get("candidates") != [dict(id="clear", patch=report["attempts"][-1]["patch"])]
    ):
        raise ValueError(message)
    row = session.source(context, pick.name_of(scene))
    trial = options.choices(row, "hair", proposal)[1]["row"]
    if (
        info["source"] != report["source"]
        or report["source"] != fingerprint(row)
        or option["source"] != fingerprint(trial)
    ):
        raise ValueError(message)
    return path, proposal


def transfer(context, s, *, turn=False):
    path, selection = validated_turn(context, s) if turn else validated(context, s)
    s.sent_turn = turn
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
    path, selection = validated_turn(context, s) if s.sent_turn else validated(context, s)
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
                "turn_folder",
                "angle_locks",
                "angle_plan",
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
            elif self.action in ("pair", "editor", "post", "detached", "folder", "turn_folder"):
                path = review(s)[0] if self.action == "folder" else local(getattr(s, self.action))
                if not path or not (path / "index.html").is_file():
                    raise ValueError("Missing comparison folder")
                bpy.ops.wm.path_open(filepath=str(path))
            elif self.action == "angle_locks":
                from ..character.construct import read_character
                from .clearance import selection

                name = pick.name_of(scene)
                _, meta = read_character(context, name)
                prefix = name + ".Hair."
                locks = sorted(
                    {
                        o.name.removeprefix(prefix).removesuffix("Fork")
                        for o in context.selected_objects
                        if o.name.startswith(prefix) and o.name in meta["objects"]
                    }
                )
                s.turn_locks = " ".join(selection(meta["recipe"], locks)[0])
            elif self.action == "angle_plan":
                transfer(context, s, turn=True)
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


def turn_field(layout, settings, key):
    # A split property row clips long translated labels in the default sidebar.
    column = layout.column(align=True)
    column.label(text=tr(settings.bl_rna.properties[key].name), translate=False)
    column.prop(settings, key, text="")


class ASTRA_PT_Turnaround(Panel):
    bl_translation_context = CTX
    bl_label = "Astra • Turnaround"
    bl_category = "Astra"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        scene = context.scene
        s = scene.astra_fit
        ui = self.layout
        job_panel(ui, s)
        ui.prop(s, "turn_blank")
        if s.turn_blank:
            ui.prop(s, "turn_region")
            notice(ui, "Use the blank grid and prompt to plan your design before modeling.")
        else:
            if scene.get(STAMP):
                ui.label(
                    translate=False, text=tr("{stage} • finished stage").format(stage=scene.get(STAMP))
                )
            else:
                ui.prop(scene.astra_character, "name")
            ui.prop(s, "turn_region")
            if not scene.get(STAMP):
                ui.prop(s, "turn_check")
            if s.turn_check and not scene.get(STAMP):
                turn_field(ui, s, "turn_locks")
                ui.operator(
                    "astra.fit", text_ctxt=CTX, text="Use selected hair locks", icon="RESTRICT_SELECT_OFF"
                ).action = "angle_locks"
                notice(
                    ui,
                    "Astra will test the selected hair in depth. Use a head view without extra collections.",
                )
                addon = context.preferences.addons.get(PACKAGE)
                if addon and not addon.preferences.fit_python:
                    path_field(ui, addon.preferences, "fit_python")
            else:
                turn_field(ui, s, "turn_extra")
        turn_field(ui, s, "turn_preset")
        ui.prop(s, "turn_size")
        ui.prop(s, "turn_pitch")
        ui.prop(s, "turn_span")
        if not s.turn_blank:
            ui.prop(s, "turn_smooth")
        path_field(ui, scene.astra, "folder")
        can_run = True
        if s.turn_check and not scene.get(STAMP) and not s.turn_blank:
            if s.turn_region != "head" or abs(s.turn_pitch) > 35 or not s.turn_locks.strip():
                notice(
                    ui, "Choose hair locks, head framing and an elevation within 35 degrees.", icon="ERROR"
                )
                can_run = False
        if 0 < s.turn_span < 0.5:
            notice(ui, "Set the frame width to zero or at least 0.5.", icon="ERROR")
            can_run = False
        if s.turn_preset == "spin" and s.turn_size > 724:
            notice(ui, "For 24 views use 724 pixels or fewer per side.", icon="ERROR")
            can_run = False
        row = ui.row()
        row.enabled = service.active() is None and can_run
        row.operator(
            "astra.fit", text_ctxt=CTX, text="Create angle sheet", icon="RENDERLAYERS"
        ).action = "turnaround"
        if s.turn_folder:
            ui.operator(
                "astra.fit", text_ctxt=CTX, text="Open angle sheet folder", icon="FILE_FOLDER"
            ).action = "turn_folder"
            if s.turn_ready and not scene.get(STAMP):
                button = ui.row()
                matches = s.turn_key == service.form(scene, "turnaround")
                button.enabled = service.active() is None and matches
                if not matches:
                    notice(ui, "The angle sheet inputs changed. Recreate the angle sheet", icon="INFO")
                button.operator(
                    "astra.fit", text_ctxt=CTX, text="Send hair proposal to Studio", icon="FORWARD"
                ).action = "angle_plan"
        notice(
            ui, "Open index.html to inspect views. Keep generated art separate from measurement references."
        )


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
                if s.guide and s.part_hint in ("", "face", "eyes", "hair"):
                    ui.prop(s, "depth")
                    if s.depth:
                        if s.part_hint == "face":
                            notice(
                                ui, "Use the same facial outline in a front view and a 55° to 105° view."
                            )
                        else:
                            notice(ui, "Mark the same eye or lock in a front view and a 35° to 105° view.")
                        notice(
                            ui, "The angled view must be a fitting target. Keep the front view as a check."
                        )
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
            row.enabled = s.part_hint in ("", "hair", "eyes") or (
                s.part_hint == "face" and s.backend == "opencv" and s.depth
            )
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


CLASSES = (ASTRA_Preferences, ASTRA_PG_Fit, *pick.CLASSES, ASTRA_OT_Fit, ASTRA_PT_Turnaround, ASTRA_PT_Fit)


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
