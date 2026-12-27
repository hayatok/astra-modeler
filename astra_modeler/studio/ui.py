# SPDX-License-Identifier: GPL-3.0-or-later
"""The sidebar previews offline, never launches an API call, and checks the original on apply."""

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

from ..character.construct import construct
from ..character.templates import project
from ..character.ui import refresh
from ..diagnostics import evaluate
from ..i18n import CTX, message, notice
from ..motion import Changes
from ..projection import World
from ..spec import Project, fingerprint, read
from ..surface.stage import STAMP
from ..ui import blend_path, choices, new_folder, path_field
from .options import PARTS, STEPS, single
from .records import Study
from .session import create, source


class ASTRA_PG_Studio(PropertyGroup):
    part: EnumProperty(translation_context=CTX, name="Focus", items=choices(tuple(PARTS)), default="hair")
    direction: EnumProperty(
        translation_context=CTX,
        name="Proposals",
        items=(
            ("plus", "One (+)", "Single change"),
            ("minus", "One (−)", "Opposite change"),
            ("both", "Both", "Compare two directions with the original"),
            ("base", "Check only", "Inspect the original"),
        ),
    )
    strength: FloatProperty(translation_context=CTX, name="Strength", default=1, min=0.05, max=1.5)
    size: IntProperty(translation_context=CTX, name="Pixels", default=320, min=128, max=1536)
    samples: IntProperty(translation_context=CTX, name="Samples", default=4, min=1, max=128)
    views: EnumProperty(
        translation_context=CTX,
        name="Shots",
        items=(
            ("focus", "Per part", "Use the recommended views"),
            ("check", "Head audit", "Also from above, below and without hair"),
            ("quick", "Quick", "Front and both 45 degree views"),
            ("above", "High angles", "Compare front and obliques with 35 and 45 degree elevations"),
        ),
    )
    plan: blend_path(translation_context=CTX, name="Custom plan", subtype="FILE_PATH")
    manual: BoolProperty(translation_context=CTX, name="Adjust individual controls")
    lock: StringProperty(translation_context=CTX, name="Lock name", default="Crest")
    tip: FloatVectorProperty(
        translation_context=CTX, name="Tip offset", size=3, min=-0.32, max=0.32, subtype="XYZ"
    )
    loaded: StringProperty(options={"HIDDEN", "SKIP_SAVE"})
    folder: blend_path(translation_context=CTX, name="Comparison", subtype="DIR_PATH")
    pick: StringProperty(translation_context=CTX, name="Chosen ID", default="plus")
    best: blend_path(
        translation_context=CTX,
        name="Recipe JSON",
        subtype="FILE_PATH",
        description="Choose your character recipe. Studio creates a separate copy under the name above",
    )
    status: StringProperty(translation_context=CTX, name="Status", options={"SKIP_SAVE"})


# Reuse the same bounds and defaults as the agent's paired search.
SLIDERS = {
    p: [(g, k, d, lo, hi) for g, fields in groups.items() for k, d, lo, hi, _ in fields]
    for p, groups in STEPS.items()
}
SLIDERS["hair"] = [
    ("lock", "width", 1, 0.45, 1.55),
    ("lock", "taper", 1, 0.35, 1.6),
    ("lock", "roll", 0, -70, 70),
]
SLIDERS["detail"] = [("hair", "star_size", 1, 0.64, 1.45), ("outfit", "bow_scale", 1, 0.74, 1.26)]
for controls in SLIDERS.values():
    for group, key, default, lo, hi in controls:
        ASTRA_PG_Studio.__annotations__[key] = FloatProperty(
            translation_context=CTX,
            name=key.replace("_", " ").title(),
            default=float(default),
            min=float(lo),
            max=float(hi),
            precision=3,
        )


def fields(s, row):
    for group, key, default, _, _ in SLIDERS[s.part]:
        if group == "outfit" and (
            row.get("part") != "figure" or not row.get("outfit", {}).get("bow", True)
        ):
            continue
        if key == "star_size" and not row.get("hair", {}).get("stars", True):
            continue
        data = (
            row.get("hair", {}).get("locks", {}).get(s.lock, {}) if group == "lock" else row.get(group, {})
        )
        yield group, key, data.get(key, default)


def sync(s, row):
    for _, key, value in fields(s, row):
        setattr(s, key, value)
    if s.part == "hair":
        s.tip = row.get("hair", {}).get("locks", {}).get(s.lock, {}).get("tip", [0, 0, 0])
    s.loaded = fingerprint([row, s.part, s.lock])


def controls_plan(s, row):
    if fingerprint([row, s.part, s.lock]) != s.loaded:
        raise ValueError("Load current values for this character and focus first")
    patch = {}
    for group, key, value in fields(s, row):
        v = round(getattr(s, key), 6)
        if abs(v - value) > 1e-6:
            patch.setdefault(group, {})[key] = v
    if s.part == "hair":
        edits = patch.pop("lock", {})
        tip = [round(v, 6) for v in s.tip]
        default = row.get("hair", {}).get("locks", {}).get(s.lock, {}).get("tip", [0, 0, 0])
        if any(abs(a - b) > 1e-6 for a, b in zip(default, tip)):
            edits["tip"] = tip
        if edits:
            patch = {"hair": {"locks": {s.lock: edits}}}
    if not patch:
        raise ValueError("Move at least one available slider before previewing")
    return dict(candidates=[dict(id="custom", patch=patch)])


def apply(context, study, key, name):
    base = source(context, name)
    if fingerprint(base) != study.meta["source"]:
        raise ValueError("Character changed since preview")
    if key == "base" or key not in study.items:
        raise ValueError("Choose an alternative ID from this comparison")
    if not study.items[key]["passed"]:
        raise ValueError("Candidate failed its recorded checks")
    row = study.rows[key]
    patch = {k: v for k, v in row.items() if base.get(k) != v}
    with Changes(context) as txn:
        construct(context, txn, [dict(name=name, update=True, **patch)])
        checks = evaluate(World(context, Project(project(row)), paint=False))
        if not checks or any(v["status"] != "pass" for v in checks.values()):
            raise ValueError("Revision failed the current scene checks")
        if fingerprint(source(context, name)) != fingerprint(row):
            raise ValueError("Revision does not match preview")
        txn.commit()
    return row


class ASTRA_OT_Studio(Operator):
    bl_idname = "astra.studio"
    bl_translation_context = CTX
    bl_label = "Astra Studio"
    bl_options = {"UNDO"}
    action: EnumProperty(items=choices(("render", "apply", "folder", "import_best", "load")))

    def execute(self, context):
        scene = context.scene
        s = scene.astra_studio
        c = scene.astra_character
        try:
            if context.mode != "OBJECT" or scene.get(STAMP):
                raise ValueError("Use the editable scene in Object Mode")
            if self.action == "load":
                sync(s, source(context, c.name))
                s.status = "Edit a control and preview the change"
            elif self.action == "render":
                from ..fit.ui import check_transfer

                linked = check_transfer(context)
                row = source(context, c.name)
                plan = (
                    read(bpy.path.abspath(s.plan))
                    if s.plan
                    else controls_plan(s, row)
                    if s.manual
                    else None
                )
                out = new_folder(scene.astra, "studio-" + s.part)
                views = {
                    "focus": None,
                    "check": [
                        "front",
                        "left",
                        "right",
                        "high_l",
                        "high_r",
                        "low_l",
                        "low_r",
                        "profile",
                        "bare",
                        "bare_l",
                        "bare_r",
                        "full",
                    ],
                    "quick": ["front", "left", "right"],
                    "above": ["front", "left", "right", "full", "upper_l", "upper_r", "steep_l", "steep_r"],
                }[s.views]
                create(
                    context,
                    row,
                    out,
                    part=s.part,
                    plan=plan,
                    strength=1 if plan else s.strength,
                    views=views,
                    size=s.size,
                    samples=s.samples,
                    direction="both" if plan else s.direction,
                )
                s.folder = str(out)
                study = Study(out)
                scene.astra_fit.sent_study = str(out) if linked else ""
                scene.astra_fit.sent_study_id = study.id if linked else ""
                s.pick = next(iter(list(study.items)[1:]), "base")
                s.status = "Open index.html in the comparison folder"
            elif self.action == "import_best":
                if not s.best.strip():
                    raise ValueError("Select a character recipe before building a copy")
                path = Path(bpy.path.abspath(s.best))
                if not path.is_file():
                    raise ValueError("The selected character recipe is unavailable")
                row = single(read(path))
                if not c.name.strip():
                    raise ValueError("Set an unused character name")
                row = {**row, "name": c.name}
                with Changes(context) as txn:
                    construct(context, txn, [row])
                    checks = evaluate(World(context, Project(project(row)), paint=False))
                    if not checks or any(v["status"] != "pass" for v in checks.values()):
                        raise ValueError("The new character failed checks")
                    txn.commit()
                refresh(c, row)
                s.status = "Imported a new editable character"
            else:
                path = Path(bpy.path.abspath(s.folder))
                study = Study(path)
                if self.action == "apply":
                    from ..fit.ui import check_transfer

                    linked = check_transfer(context, apply=True, study=study)
                    row = apply(context, study, s.pick, c.name)
                    if linked:
                        scene.astra_fit.study = "" if scene.astra_fit.sent_turn else scene.astra_fit.folder
                    refresh(c, row)
                    s.status = "Applied • " + s.pick + " • recreate stage"
                elif self.action == "folder":
                    bpy.ops.wm.path_open(filepath=str(path))
            return {"FINISHED"}
        except Exception as exc:
            s.status = str(exc)
            self.report({"ERROR"}, message(s.status))
            return {"CANCELLED"}


class ASTRA_PT_Studio(Panel):
    bl_translation_context = CTX
    bl_label = "Astra Studio • Parts"
    bl_category = "Astra"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return not context.scene.get(STAMP)

    def draw(self, context):
        ui = self.layout
        scene = context.scene
        s = scene.astra_studio
        ui.prop(scene.astra_character, "name")
        ui.prop(s, "part")
        path_field(ui, s, "plan")
        if not s.plan:
            ui.prop(s, "manual")
        if not s.plan and s.manual:
            box = ui.box()
            if s.part == "hair":
                box.prop(s, "lock")
            box.operator(
                "astra.studio", text_ctxt=CTX, text="Load current values", icon="FILE_REFRESH"
            ).action = "load"
            for _, key, *_ in SLIDERS[s.part]:
                box.prop(s, key)
            if s.part == "hair":
                box.prop(s, "tip")
        elif not s.plan:
            ui.prop(s, "direction")
            if s.direction != "base":
                ui.prop(s, "strength")
        ui.prop(s, "views")
        row = ui.row(align=True)
        row.prop(s, "size")
        row.prop(s, "samples")
        ui.label(text_ctxt=CTX, text="Local render • may take several minutes")
        ui.operator(
            "astra.studio", text_ctxt=CTX, text="Render comparison", icon="RENDER_STILL"
        ).action = "render"
        box = ui.box()
        path_field(box, s, "folder")
        box.operator(
            "astra.studio", text_ctxt=CTX, text="Show review folder", icon="FILE_FOLDER"
        ).action = "folder"
        box.prop(s, "pick")
        box.operator(
            "astra.studio", text_ctxt=CTX, text="Apply checked choice", icon="CHECKMARK"
        ).action = "apply"
        box = ui.box()
        box.label(text_ctxt=CTX, text="Import under an unused name")
        path_field(box, s, "best")
        row = box.row()
        row.enabled = bool(s.best.strip() and scene.astra_character.name.strip())
        row.operator(
            "astra.studio", text_ctxt=CTX, text="Build separate copy", icon="ADD"
        ).action = "import_best"
        if s.status:
            notice(ui, s.status)


CLASSES = (ASTRA_PG_Studio, ASTRA_OT_Studio, ASTRA_PT_Studio)


def register():
    done = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            done.append(cls)
        bpy.types.Scene.astra_studio = PointerProperty(type=ASTRA_PG_Studio)
    except Exception:
        for cls in reversed(done):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    del bpy.types.Scene.astra_studio
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
