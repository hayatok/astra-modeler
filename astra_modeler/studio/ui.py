# SPDX-License-Identifier: GPL-3.0-or-later
"""The sidebar previews offline, never launches an API call, and checks the original on apply."""

from pathlib import Path

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

from ..character.construct import construct
from ..character.templates import project
from ..character.ui import refresh
from ..diagnostics import evaluate
from ..motion import Changes
from ..projection import World
from ..spec import Project, fingerprint, read
from ..surface.stage import STAMP
from ..ui import choices, new_folder
from .options import PARTS, single
from .records import Study
from .session import create, source


class ASTRA_PG_Studio(PropertyGroup):
    part: EnumProperty(name="Focus", items=choices(tuple(PARTS)), default="hair")
    direction: EnumProperty(
        name="Proposals",
        items=(
            ("plus", "One (+)", "Single change"),
            ("minus", "One (−)", "Opposite change"),
            ("both", "Both", "Compare two directions with the original"),
            ("base", "Check only", "Inspect the original"),
        ),
    )
    strength: FloatProperty(name="Strength", default=1, min=0.05, max=1.5)
    size: IntProperty(name="Pixels", default=320, min=128, max=1536)
    samples: IntProperty(name="Samples", default=4, min=1, max=128)
    views: EnumProperty(
        name="Shots",
        items=(
            ("focus", "Per part", "Use the recommended views"),
            ("check", "Head audit", "Also from above, below and without hair"),
            ("quick", "Quick", "Front and both 45 degree views"),
        ),
    )
    plan: StringProperty(name="Custom plan", subtype="FILE_PATH")
    folder: StringProperty(name="Comparison", subtype="DIR_PATH")
    pick: StringProperty(name="Chosen ID", default="plus")
    best: StringProperty(name="Best recipe", subtype="FILE_PATH")
    status: StringProperty(name="Status", options={"SKIP_SAVE"})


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
    bl_label = "Astra Studio"
    bl_options = {"UNDO"}
    action: EnumProperty(items=choices(("render", "apply", "folder", "import_best")))

    def execute(self, context):
        scene = context.scene
        s = scene.astra_studio
        c = scene.astra_character
        try:
            if context.mode != "OBJECT" or scene.get(STAMP):
                raise ValueError("Use the editable scene in Object Mode")
            if self.action == "render":
                row = source(context, c.name)
                plan = read(bpy.path.abspath(s.plan)) if s.plan else None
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
                s.pick = next(iter(list(Study(out).items)[1:]), "base")
                s.status = "Open index.html in the comparison folder"
            elif self.action == "import_best":
                row = single(read(bpy.path.abspath(s.best)))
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
                    row = apply(context, study, s.pick, c.name)
                    refresh(c, row)
                    s.status = "Applied • " + s.pick + " • recreate stage"
                elif self.action == "folder":
                    bpy.ops.wm.path_open(filepath=str(path))
            return {"FINISHED"}
        except Exception as exc:
            s.status = str(exc)
            self.report({"ERROR"}, s.status)
            return {"CANCELLED"}


class ASTRA_PT_Studio(Panel):
    bl_label = "Astra Studio"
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
        ui.prop(s, "plan")
        if not s.plan:
            ui.prop(s, "direction")
            if s.direction != "base":
                ui.prop(s, "strength")
        ui.prop(s, "views")
        row = ui.row(align=True)
        row.prop(s, "size")
        row.prop(s, "samples")
        ui.label(text="Local render • may take several minutes")
        ui.operator("astra.studio", text="Render comparison", icon="RENDER_STILL").action = "render"
        box = ui.box()
        box.prop(s, "folder")
        box.operator("astra.studio", text="Show review folder", icon="FILE_FOLDER").action = "folder"
        box.prop(s, "pick")
        box.operator("astra.studio", text="Apply checked choice", icon="CHECKMARK").action = "apply"
        box = ui.box()
        box.label(text="Import under an unused name")
        box.prop(s, "best")
        box.operator("astra.studio", text="Build separate copy", icon="ADD").action = "import_best"
        if s.status:
            ui.label(text=s.status)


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
