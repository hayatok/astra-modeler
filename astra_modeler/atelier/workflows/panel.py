# SPDX-License-Identifier: GPL-3.0-or-later
"""Manual handoff between an artist's current scene and a Codex project directory."""

import json
from pathlib import Path

import bpy
from bpy.props import EnumProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, PropertyGroup

from ...i18n import ATELIER
from ...ui import blend_path, new_folder, path_field
from . import journal
from .plan import HOLDOUTS, PARTS, SHOTS_AND_ARMS, STAGES, STUDIES


def _label(key):
    return bpy.app.translations.pgettext_iface(key, ATELIER)


def _clear(self, context):
    self.snapshot = ""


def _path(label, **kwargs):
    return blend_path(name=label, translation_context=ATELIER, options={"SKIP_SAVE"}, **kwargs)


class ASTRA_PG_Workflow(PropertyGroup):
    folder: _path("Workflow folder", subtype="DIR_PATH", update=_clear)
    goal: StringProperty(name="Goal", translation_context=ATELIER, maxlen=500)
    keep: StringProperty(name="Protect", translation_context=ATELIER, maxlen=500)
    reference: _path("Primary image", subtype="FILE_PATH")
    focus: EnumProperty(
        name="Scope",
        translation_context=ATELIER,
        items=[("full", "Full character", "")] + [(k, STAGES[k]["title"], "") for k in PARTS],
    )
    holdout: EnumProperty(
        name="Reserved angle", translation_context=ATELIER, items=[(k, k, "") for k in HOLDOUTS]
    )
    test: EnumProperty(
        name="Study",
        translation_context=ATELIER,
        items=[("auto", "Recommended", "")] + [(k, v["title"], "") for k, v in STUDIES.items()],
    )
    method: StringProperty(name="Technique ID", translation_context=ATELIER, maxlen=63)
    seen: EnumProperty(
        name="Image angle",
        translation_context=ATELIER,
        items=[("unknown", "Unspecified", "")] + [(k, k, "") for k in SHOTS_AND_ARMS],
    )
    piece: StringProperty(name="Garment part", translation_context=ATELIER, maxlen=80)
    lock: StringProperty(name="Strand ID", translation_context=ATELIER, maxlen=16)
    note: StringProperty(name="Observation", translation_context=ATELIER, maxlen=1200)
    change: StringProperty(name="Edit made", translation_context=ATELIER, maxlen=1200)
    proof: _path("Additional image", subtype="FILE_PATH")
    review: _path("Audit folder", subtype="DIR_PATH")
    card: _path("Technique JSON", subtype="FILE_PATH")
    select: IntProperty(name="Adopt revision", translation_context=ATELIER, min=0, default=0)
    snapshot: StringProperty(options={"SKIP_SAVE", "HIDDEN"})


def _read(s, data):
    s.snapshot = json.dumps(
        {
            k: data.get(k)
            for k in (
                "revision",
                "goal",
                "keep",
                "step",
                "status",
                "holdout",
                "choices",
                "reference_request",
            )
        }
        | dict(
            study=(data.get("study") or {}).get("id"),
            methods={
                c["id"]: {k: c[k] for k in ("study", "title", "steps", "avoid")}
                for c in data.get("methods", [])
            },
            proofs=sorted({i["revision"] for i in data["evidence"]}),
        ),
        ensure_ascii=False,
    )


def _file(value):
    return Path(bpy.path.abspath(value)).resolve() if value.strip() else None


def _execute(context, action, choice):
    s = context.window_manager.astra_workflow
    folder = _file(s.folder)
    if action == "start":
        # Selecting a parent directory for a new run must never replace a previous run.
        if not folder or folder.exists():
            folder = new_folder(s if folder else context.scene.astra_builder, "workflow")
        data = journal.start(
            folder,
            goal=s.goal,
            keep=s.keep,
            reference=_file(s.reference),
            holdout=s.holdout,
            focus=None if s.focus == "full" else [s.focus],
        )
        s.folder = str(folder)
    elif not folder:
        raise ValueError(_label("Choose a workflow folder"))
    elif action == "load":
        data = journal.status(folder)
    elif action == "open":
        if not (folder / "index.html").is_file():
            raise ValueError(_label("Choose a workflow folder"))
        bpy.ops.wm.path_open(filepath=str(folder))
        return
    else:
        if not s.snapshot:
            raise ValueError(_label("Load progress"))
        snap = json.loads(s.snapshot)
        step, rev = snap["step"], snap["revision"]
        if action == "use":
            s.test = "auto"
            s.method = choice
            return
        if action == "inspect":
            from .inspection import inspect

            active = snap["methods"].get(s.method) if s.test == "auto" else None
            study = s.test if s.test != "auto" else active["study"] if active else snap["study"]
            data = inspect(
                context,
                folder,
                step=step,
                revision=rev,
                test=s.test if s.test != "auto" else None,
                method=s.method.strip() if s.test == "auto" and s.method else None,
                lock=(s.lock.strip() or None)
                if study in ("strand", "layers", "gloss", "parting")
                else None,
                piece=(s.piece.strip() or None) if study == "seam" else None,
            )
        elif action == "record":
            proof = _file(s.proof)
            data = journal.record(
                folder,
                step=step,
                choice=choice,
                note=s.note,
                change=s.change.strip() or None,
                actor="Blender",
                evidence=[proof] if proof else None,
                revision=rev,
                method=s.method.strip() if s.test == "auto" and s.method else None,
                seen=[s.seen] if proof and s.seen != "unknown" else None,
                select=s.select or None if choice == "accept" else None,
                review=_file(s.review) if step == "delivery" else None,
            )
        elif action == "add":
            path = _file(s.card)
            if not path:
                raise ValueError(_label("Choose a technique JSON"))
            data = journal.add(folder, path, revision=rev)
        elif action == "copy":
            live = journal.status(folder)
            context.window_manager.clipboard = (
                f"制作ノート {folder / 'next.json'} を読んで、workflow status で進捗を確認してください。"
                f"更新番号 {live['revision']}。保存した元シーンを残し、同じ画角と原画を見比べてから判断を記録してください。"
            )
            return
        else:
            raise ValueError("Unknown workflow action")
    _read(s, data)
    if action in ("record", "load", "start"):
        s.test = "auto"
        s.note = s.change = s.proof = s.review = s.piece = s.lock = s.method = ""
        s.seen = "unknown"
        s.select = 0


class ASTRA_OT_Workflow(Operator):
    bl_idname = "astra.workflow"
    bl_label = "Agent workflow"
    bl_translation_context = ATELIER
    action: StringProperty(options={"SKIP_SAVE"})
    choice: StringProperty(options={"SKIP_SAVE"})

    def execute(self, context):
        try:
            _execute(context, self.action, self.choice)
        except (ValueError, RuntimeError, OSError, TypeError, IndexError, KeyError, OverflowError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        if self.action == "copy":
            self.report({"INFO"}, _label("Handoff copied"))
        return {"FINISHED"}


def _button(layout, action, label, icon="NONE", choice=""):
    op = layout.operator("astra.workflow", text_ctxt=ATELIER, text=label, icon=icon)
    op.action = action
    op.choice = choice


def _lines(layout, message):
    # Japanese copy is useful even when the OS cannot select a Japanese locale.
    width = max(13, int(bpy.context.region.width / (15 * bpy.context.preferences.system.ui_scale)))
    for line in message.splitlines():
        for pos in range(0, len(line), width):
            layout.label(text=line[pos : pos + width], translate=False)


def draw(layout, context, built):
    head, box = layout.panel("astra_agent_workflow", default_closed=True)
    head.label(text="Agent workflow", text_ctxt=ATELIER, icon="COMMUNITY")
    if not box:
        return
    s = context.window_manager.astra_workflow
    path_field(box, s, "folder")
    top = box.row(align=True)
    _button(top, "load", "Load progress", "FILE_REFRESH")
    if s.snapshot:
        _button(top, "open", "View files", "FILE_FOLDER")
    header, create = box.panel("astra_flow_create", default_closed=True)
    header.label(text="New workflow", text_ctxt=ATELIER)
    if create:
        create.prop(s, "goal")
        create.prop(s, "keep")
        create.prop(s, "focus")
        create.prop(s, "holdout")
        path_field(create, s, "reference")
        _button(create, "start", "Start in new folder", "ADD")
    if not s.snapshot:
        return
    info = json.loads(s.snapshot)  # No file access from draw.
    step = info["step"]
    box.label(
        text=f"R{info['revision']:02d}  ·  " + (STAGES[step]["title"] if step else "完了"), translate=False
    )
    _lines(box, "守る特徴　" + info["keep"])
    _button(box, "copy", "Copy handoff for Codex", "COPYDOWN")
    if not step:
        return
    if info.get("reference_request"):
        _lines(box, info["reference_request"]["brief"])
    else:
        _lines(box, STAGES[step]["check"])
        heading, methods = box.panel("astra_flow_methods", default_closed=True)
        heading.label(text="Choose a technique", text_ctxt=ATELIER)
        if methods:
            _button(methods, "use", "Recommended", "LOOP_BACK", "")
            for key, tech in info["methods"].items():
                _button(methods, "use", tech["title"], "BOOKMARKS", key)
        active = info["methods"].get(s.method) if s.test == "auto" else None
        if active:
            _lines(box, active["title"])
            for index, task in enumerate(active["steps"], 1):
                _lines(box, f"{index}. {task}")
            _lines(box, "注意　" + active["avoid"])
        if built:
            box.prop(s, "test")
            study = s.test if s.test != "auto" else active["study"] if active else info["study"]
            box.label(text=STUDIES[study]["title"], translate=False)
            if study in ("strand", "layers", "gloss", "parting"):
                box.prop(s, "lock")
            if study == "seam":
                box.prop(s, "piece")
            _button(box, "inspect", "Capture current study", "RENDER_STILL")
    if info["proofs"]:
        box.label(text="画像　" + ", ".join("R" + str(i) for i in info["proofs"]), translate=False)
        if len(info["proofs"]) > 1:
            box.prop(s, "select")
    heading, pane = box.panel("astra_flow_decision", default_closed=True)
    heading.label(text="Record decision", text_ctxt=ATELIER)
    if pane:
        pane.prop(s, "note")
        if step not in ("impression", "delivery"):
            pane.prop(s, "change")
        path_field(pane, s, "proof")
        if step == "impression" and s.proof:
            pane.prop(s, "seen")
        if step == "delivery":
            path_field(pane, s, "review")
        col = pane.column(align=True)
        col.enabled = bool(s.note.strip())
        for key, label in info["choices"].items():
            _button(col, "record", label, "CHECKMARK" if key == "accept" else "FORWARD", key)
    header, add = box.panel("astra_flow_tools", default_closed=True)
    header.label(text="Project techniques", text_ctxt=ATELIER)
    if add:
        path_field(add, s, "card")
        _button(add, "add", "Add technique", "ADD")


def register():
    bpy.utils.register_class(ASTRA_PG_Workflow)
    bpy.utils.register_class(ASTRA_OT_Workflow)
    bpy.types.WindowManager.astra_workflow = PointerProperty(type=ASTRA_PG_Workflow, options={"SKIP_SAVE"})


def unregister():
    del bpy.types.WindowManager.astra_workflow
    bpy.utils.unregister_class(ASTRA_OT_Workflow)
    bpy.utils.unregister_class(ASTRA_PG_Workflow)
