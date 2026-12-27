# SPDX-License-Identifier: GPL-3.0-or-later
"""Character sidebar. Controls are explicit edits, never background callbacks."""

import json
from types import SimpleNamespace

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

from ..diagnostics import evaluate
from ..forms import curve_recipe
from ..i18n import CTX, EYE, message, notice, tr
from ..motion import Changes, execute
from ..observe import dump, fresh
from ..projection import World
from ..spec import Project, fingerprint
from ..ui import blend_path, choices, new_folder, path_field
from .construct import COMPONENTS, KEY, collection_name, read_character
from .hands import NAMES, POSES, hand_options
from .materials import STYLES
from .templates import project, recipe, write_pack


class ASTRA_PG_Character(PropertyGroup):
    name: StringProperty(translation_context=CTX, name="Name", default="Character", maxlen=22)
    part: EnumProperty(translation_context=CTX, name="Build", items=choices(COMPONENTS), default="head")
    style: EnumProperty(translation_context=CTX, name="Colors", items=choices(STYLES), default="courier")
    quality: EnumProperty(
        translation_context=CTX, name="Quality", items=choices(("draft", "studio")), default="studio"
    )
    scale: FloatProperty(translation_context=CTX, name="Scale", default=1, min=0.01, max=100)
    cursor: BoolProperty(translation_context=CTX, name="At 3D cursor", default=True)
    trace_panel: BoolProperty(translation_context=CTX, name="Match drawing")
    suggest_views: BoolProperty(
        translation_context=CTX,
        name="Suggest missing views",
        description="Check other calibrated views before planning face and hand references. No images are sent or generated",
        default=True,
    )
    guide: blend_path(translation_context=CTX, name="Guide JSON", subtype="FILE_PATH")
    guarded: BoolProperty(
        translation_context=CTX,
        name="Require character checks",
        description="Restore the scene if a check fails or is inconclusive",
    )
    nose: FloatProperty(translation_context=CTX, name="Nose projection", default=1, min=0.5, max=1.5)
    eye_depth: FloatProperty(
        translation_context=CTX, name="Eye depth", default=0, min=-0.035, max=0.035, precision=3, step=0.1
    )
    lip_depth: FloatProperty(
        translation_context=CTX, name="Lip depth", default=0, min=-0.035, max=0.035, precision=3, step=0.1
    )
    chin_depth: FloatProperty(
        translation_context=CTX, name="Chin depth", default=0, min=-0.055, max=0.055, precision=3, step=0.1
    )
    jaw: FloatProperty(translation_context=CTX, name="Jaw", default=1, min=0.82, max=1.14)
    eyes: FloatProperty(translation_context=CTX, name="Eye size", default=1, min=0.78, max=1.13)
    spacing: FloatProperty(translation_context=CTX, name="Spacing", default=1, min=0.88, max=1.06)
    eye_height: FloatProperty(
        translation_context=CTX, name="Eyes Z", default=0, min=-0.033, max=0.036, precision=3
    )
    mouth_height: FloatProperty(
        translation_context=CTX, name="Mouth Z", default=0, min=-0.042, max=0.037, precision=3
    )
    openness: FloatProperty(translation_context=CTX, name="Eye opening", default=1, min=0.5, max=1.18)
    smile: FloatProperty(translation_context=CTX, name="Smile", default=0.72, min=-1, max=1)
    brow: FloatProperty(translation_context=CTX, name="Brow angle", default=0, min=-1, max=1)
    gaze: FloatVectorProperty(
        translation_context=CTX, name="Gaze X/Y", size=2, default=(0, 0), min=-1, max=1
    )
    cut: EnumProperty(translation_context=CTX, name="Hair", items=choices(("long", "bob")))
    wave: FloatProperty(translation_context=CTX, name="Wave", default=1, min=0, max=1.4)
    bangs: FloatProperty(translation_context=CTX, name="Fringe length", default=1, min=0.54, max=1.44)
    sweep: FloatProperty(
        translation_context=CTX, name="Sweep", default=0, min=-0.125, max=0.125, precision=3
    )
    tuft: BoolProperty(translation_context=CTX, name="Crown curl", default=False)
    stars: BoolProperty(translation_context=CTX, name="Star pins", default=False)
    drape: BoolProperty(
        translation_context=CTX,
        name="Clear clothing",
        default=True,
        description="Fit the hanging hair to the clothes in local depth",
    )
    pitch: FloatProperty(translation_context=CTX, name="Nod", min=-17, max=17, description="Nod in degrees")
    tilt: FloatProperty(
        translation_context=CTX, name="Tilt", min=-15, max=15, description="Head tilt in degrees"
    )
    yaw: FloatProperty(
        translation_context=CTX, name="Turn", min=-32, max=32, description="Head turn in degrees"
    )
    gap: FloatProperty(
        translation_context=CTX, name="Hair gap", default=0.026, min=0.005, max=0.15, precision=3
    )
    bow_scale: FloatProperty(translation_context=CTX, name="Bow size", default=1, min=0.74, max=1.26)
    curve: BoolProperty(translation_context=CTX, name="Use active curve")
    grooves: IntProperty(translation_context=CTX, name="Grooves", default=5, min=1, max=16)
    depth: FloatProperty(translation_context=CTX, name="Depth", default=0.56, min=0.08, max=1.5)
    width: FloatProperty(
        translation_context=CTX, name="Guide radius", default=0.065, min=0.001, max=8, precision=3
    )
    pose: EnumProperty(translation_context=CTX, name="Pose", items=choices((*POSES, "custom")))
    pose_right: EnumProperty(translation_context=CTX, name="Right", items=choices((*POSES, "custom")))
    bend: FloatVectorProperty(
        translation_context=CTX, name="Curl", size=5, min=0, max=1, default=tuple(POSES["relaxed"])
    )
    bend_right: FloatVectorProperty(
        translation_context=CTX, name="Curl", size=5, min=0, max=1, default=tuple(POSES["relaxed"])
    )
    spread: FloatProperty(translation_context=CTX, name="Finger spread", default=0.72, min=0.19, max=1.5)
    spread_right: FloatProperty(
        translation_context=CTX, name="Finger spread", default=0.72, min=0.19, max=1.5
    )
    side: EnumProperty(
        translation_context=CTX,
        name="Side",
        items=(("L", "Left", "Character's left"), ("R", "Right", "Character's right")),
    )
    folds: IntProperty(translation_context=CTX, name="Pleats", default=15, min=6, max=36)
    pleat: EnumProperty(translation_context=CTX, name="Fold", items=choices(("knife", "box", "soft")))
    length: FloatProperty(translation_context=CTX, name="Length", default=2.75, min=0.62, max=4.9)
    hem: FloatProperty(
        translation_context=CTX, name="Hem radius", default=1.396, min=0.20, max=7.5, precision=3
    )
    allowance: FloatProperty(
        translation_context=CTX, name="Lining gap", default=0.053, min=0.001, max=0.24, precision=3
    )
    sleeve: EnumProperty(translation_context=CTX, name="Sleeve", items=choices(("bishop", "fitted")))
    puff: FloatProperty(translation_context=CTX, name="Volume", default=1, min=0.45, max=1.42)
    gathers: IntProperty(translation_context=CTX, name="Gather count", default=9, min=4, max=18)
    loaded: StringProperty(options={"HIDDEN"})
    status: StringProperty(options={"HIDDEN"})
    last: blend_path(translation_context=CTX, name="Files", subtype="DIR_PATH")


# Settings and JSON defaults need not have the same floating point precision. Record a UI
# baseline on load and patch only the controls the artist has actually changed.
def options(s):
    fields = COMPONENTS[s.part]
    values = {}
    if "face" in fields:
        values["face"] = dict(
            nose=s.nose,
            eye_depth=s.eye_depth,
            lip_depth=s.lip_depth,
            chin_depth=s.chin_depth,
            jaw=s.jaw,
            eyes=s.eyes,
            spacing=s.spacing,
            eye_height=s.eye_height,
            mouth_height=s.mouth_height,
            openness=s.openness,
            smile=s.smile,
            brow=s.brow,
            gaze=list(s.gaze),
        )
    if "hair" in fields:
        values["hair"] = dict(
            style=s.cut, bangs=s.bangs, wave=s.wave, sweep=s.sweep, tuft=s.tuft, stars=s.stars
        )
    if "skirt" in fields:
        values["skirt"] = dict(
            folds=s.folds, style=s.pleat, length=s.length, hem=s.hem, clearance=s.allowance
        )
    if "outfit" in fields:
        values["outfit"] = dict(
            drape=s.drape, hair_gap=s.gap, bow_scale=s.bow_scale, head_turn=[s.pitch, s.tilt, s.yaw]
        )
    if "sleeve" in fields:
        values["sleeve"] = dict(style=s.sleeve, puff=s.puff, gathers=s.gathers)
    if "lock" in fields:
        values["lock"] = dict(grooves=s.grooves, depth=s.depth)

    def pose(name, bend, spread):
        return dict(curl=list(bend), spread=spread) if name == "custom" else dict(pose=name, spread=spread)

    if "hand" in fields:
        values["hand"] = dict(side=s.side, **pose(s.pose, s.bend, s.spread))
    if "hands" in fields:
        values["hands"] = dict(
            L=pose(s.pose, s.bend, s.spread), R=pose(s.pose_right, s.bend_right, s.spread_right)
        )

    # RNA stores single precision. Round UI-only input to a useful editing precision.
    def normalize(val):
        if isinstance(val, float):
            return round(val, 6)
        if isinstance(val, dict):
            return {k: normalize(v) for k, v in val.items()}
        if isinstance(val, list):
            return [normalize(v) for v in val]
        return val

    return normalize(values)


def refresh(s, row):
    spec = row.get("part", "head")
    s.name, s.part, s.quality, s.style, s.scale = (
        row["name"],
        spec,
        row.get("quality", "studio"),
        row.get("style", "courier"),
        row.get("scale", 1),
    )
    s.curve = False
    defaults = recipe(s.name, s.part)
    f = {**defaults.get("face", {}), **row.get("face", {})}
    for key in ("jaw", "eyes", "spacing", "smile", "gaze", "openness", "brow"):
        if key in f:
            setattr(s, key, f[key])
    s.nose = f.get("nose", 1)
    for key in ("eye_depth", "lip_depth", "chin_depth"):
        setattr(s, key, f.get(key, 0))
    s.eye_height = f.get("eye_height", 0)
    s.mouth_height = f.get("mouth_height", 0)
    h = row.get("hair", {})
    s.cut = h.get("style", "long")
    s.tuft = h.get("tuft", True)
    s.stars = h.get("stars", True)
    s.wave = h.get("wave", 0.68 if s.cut == "bob" else 1.0)
    s.bangs = h.get("bangs", 1.0)
    s.sweep = h.get("sweep", 0)
    outfit = row.get("outfit", {})
    s.drape = outfit.get("drape", True)
    s.pitch, s.tilt, s.yaw = outfit.get("head_turn", [0, 0, 0])
    s.gap = outfit.get("hair_gap", 0.026)
    s.bow_scale = outfit.get("bow_scale", 1)
    skirt = row.get("skirt", {})
    s.pleat = skirt.get("style", "knife")
    s.folds = skirt.get("folds", 15)
    s.hem = skirt.get("hem", 1.396)
    s.length = skirt.get("length", 2.75)
    s.allowance = skirt.get("clearance", 0.053)
    sleeve = row.get("sleeve", {})
    s.sleeve = sleeve.get("style", "bishop")
    s.puff = sleeve.get("puff", 1)
    s.gathers = sleeve.get("gathers", 9)
    hand = row.get("hand", row.get("hands", {}))
    s.side = hand.get("side", "L")
    for side, suffix in (("L", ""), ("R", "_right")):
        controls = hand_options(hand, side)
        name = controls.get("pose", "relaxed")
        curl = controls.get("curl", POSES[name])
        setattr(s, "pose" + suffix, name if curl == POSES[name] else "custom")
        setattr(s, "bend" + suffix, curl)
        setattr(s, "spread" + suffix, controls.get("spread", 0.72))
    s.depth = row.get("lock", {}).get("depth", 0.56)
    s.grooves = row.get("lock", {}).get("grooves", 5)
    s.loaded = json.dumps(dict(signature=fingerprint(row), settings=options(s)), ensure_ascii=False)


def new_recipe(context, s):
    at = list(context.scene.cursor.location) if s.cursor else [0, 0, 0]
    spec = recipe(s.name, s.part, s.style, s.quality, at, round(s.scale, 6))
    for k, v in options(s).items():
        spec[k] = {**spec[k], **v}
    if s.part in ("lock", "sleeve") and s.curve:
        obj = context.active_object
        shape = curve_recipe(obj, "Guide", s.width, "strand" if s.part == "lock" else "sweep")
        if shape.get("closed"):
            raise ValueError("Use an open guide")
        spec["origin"] = [0, 0, 0]
        spec["scale"] = 1
        spec[s.part]["path"] = shape["path"] if s.part == "lock" else [v[:3] for v in shape["path"]]
        if s.part == "lock":
            spec["lock"].pop("twist", None)
    return spec


def revision(context, s):
    _, stored = read_character(context, s.name)
    old = stored["recipe"]
    saved = json.loads(s.loaded)
    if fingerprint(old) != saved["signature"]:
        raise ValueError("Recipe changed. Reload the assembly first.")
    row = dict(name=s.name, update=True)
    for group, fields in options(s).items():
        delta = {k: v for k, v in fields.items() if v != saved["settings"][group].get(k)}
        if not delta:
            continue
        if group == "hair" and "style" in delta:
            delta["length"] = 0.91 if s.cut == "bob" else 2.70
        if group == "hand" and "pose" in delta:
            delta["curl"] = POSES[s.pose]
        if group == "hands":
            for side, desired in delta.items():
                previous = saved["settings"][group][side]
                delta[side] = {k: v for k, v in desired.items() if previous.get(k) != v}
                if "pose" in delta[side]:
                    delta[side]["curl"] = POSES[delta[side]["pose"]]
        row[group] = delta
    if len(row) == 2:
        raise ValueError("Change a control before applying")
    return row


def _inspect(context, row):
    return evaluate(World(context, Project(project(row)), paint=False))


class ASTRA_OT_Character(Operator):
    bl_idname = "astra.character"
    bl_translation_context = CTX
    bl_label = "Character tools"
    bl_description = "Read a shape, build a new assembly or change only its specified features"
    bl_options = {"UNDO"}
    action: EnumProperty(
        items=choices(
            (
                "create",
                "load",
                "new",
                "update",
                "export",
                "inspect",
                "select",
                "tints",
                "board",
                "trace",
            )
        )
    )

    def execute(self, context):
        s = context.scene.astra_character
        w = context.scene.astra_workspace
        try:
            if context.mode != "OBJECT":
                raise ValueError("Switch to Object Mode")
            if self.action == "tints":
                if not context.space_data or context.space_data.type != "VIEW_3D":
                    raise ValueError("Use the 3D viewport")
                shade = context.space_data.shading
                active = shade.type == "SOLID" and shade.color_type == "VERTEX"
                shade.type = "SOLID"
                shade.color_type = "MATERIAL" if active else "VERTEX"
                return {"FINISHED"}
            if self.action == "new":
                s.loaded = ""
                n = 1
                while collection_name("Character" + str(n)) in bpy.data.collections:
                    n += 1
                s.name = "Character" + str(n)
                s.status = "New assembly"
                return {"FINISHED"}
            if self.action == "load":
                obj = context.active_object
                name = obj.get(KEY) if obj and obj.get(KEY) else s.name
                _, data = read_character(context, name)
                refresh(s, data["recipe"])
                s.status = "Loaded " + name
                return {"FINISHED"}
            if self.action in ("board", "trace"):
                from ..workspace_ui import load_project, local, queue
                from .trace import run

                if not s.loaded:
                    raise ValueError("Load a saved character first")
                p = load_project(w, required=True)
                guide = local(s.guide) if self.action == "trace" else None
                out = new_folder(context.scene.astra, "character-" + self.action)
                info = run(
                    context,
                    SimpleNamespace(
                        name=s.name, ids=None, guide=guide, suggest_views=bool(guide and s.suggest_views)
                    ),
                    p,
                    out,
                )
                s.last = str(out)
                if info["proposed"]:
                    w.recipe = info["variants"]
                    w.choice = "traced"
                    w.variants = ""
                    bad = [k for k, v in info["checks"].items() if v != "pass"]
                    if info.get("conflicts"):
                        bad.append("conflicting views in board.html")
                    s.status = (
                        ("Check " + ", ".join(bad)) if bad else "Use Preview variants in Astra Studio"
                    )
                else:
                    s.status = "Open board.html in output" if not guide else "No change proposed"
                if "queue" in info:
                    n = queue(w, out / "requests.json")
                    s.status += f" / {n} image requests" if n else " / See trace.json"
                self.report({"INFO"}, message(s.status))
                return {"FINISHED"}
            if self.action in ("select", "export", "inspect"):
                data = None
                if s.loaded:
                    root, data = read_character(context, s.name)
                    row = data["recipe"]
                elif self.action != "export":
                    raise ValueError("Load a character first")
                else:
                    row = new_recipe(context, s)
                if self.action == "select":
                    visible = [
                        obj
                        for obj in root.all_objects
                        if obj.visible_get(view_layer=context.view_layer)
                        and obj.get(KEY) == s.name
                        and not obj.hide_select
                    ]
                    if not visible:
                        raise ValueError("No selectable character meshes")
                    for obj in context.selected_objects:
                        obj.select_set(False)
                    for obj in visible:
                        obj.select_set(True)
                    context.view_layer.objects.active = visible[0]
                    s.status = f"{len(visible)} meshes selected"
                    return {"FINISHED"}
                out = new_folder(context.scene.astra, "character-" + self.action)
                if self.action == "export":
                    paths = write_pack(
                        row, out, data["pins"] if data else None, data.get("owners") if data else None
                    )
                    w.project = paths["project"]
                    w.recipe = paths["variants"] if data else paths["recipe"]
                    s.status = "Saved construction recipe" if data else "Saved starter recipe"
                else:
                    checks = _inspect(context, row)
                    with fresh(out) as folder:
                        dump(folder / "checks.json", checks)
                    bad = [key for key, v in checks.items() if v["status"] != "pass"]
                    s.status = "Check " + ", ".join(bad) if bad else f"All {len(checks)} checks passed"
                s.last = str(out)
            else:
                updating = self.action == "update"
                if bool(s.loaded) != updating:
                    raise ValueError("Load for editing, or start a new assembly")
                row = revision(context, s) if updating else new_recipe(context, s)
                with Changes(context) as txn:
                    result = execute(context, txn, Project(), dict(character=[row]), ".")
                    receipt = result["character"][0]
                    if s.guarded:
                        checks = _inspect(context, receipt["recipe"])
                        issues = [k for k, r in checks.items() if r["status"] != "pass"]
                        if issues:
                            raise ValueError("Checks did not pass: " + ", ".join(issues))
                    refresh(s, receipt["recipe"])
                    txn.commit()
                n = len(receipt["updated"]) if updating else receipt["objects"]
                s.status = f"{n} meshes " + ("updated" if updating else "created")
                if receipt["settings_only"]:
                    s.status = "Settings saved. Meshes unchanged."
            self.report({"INFO"}, message(s.status))
            return {"FINISHED"}
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}


def _button(layout, action, text, icon="NONE"):
    layout.operator("astra.character", text_ctxt=CTX, text=text, icon=icon).action = action


class ASTRA_PT_Character(Panel):
    bl_translation_context = CTX
    bl_label = "Astra Character"
    bl_category = "Astra"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_order = 0

    def draw(self, context):
        s = context.scene.astra_character
        ui = self.layout
        if context.mode != "OBJECT":
            ui.label(text_ctxt=CTX, text="Switch to Object Mode", icon="INFO")
            return
        fields = COMPONENTS[s.part]
        edit = bool(s.loaded)
        line = ui.column(align=True)
        _button(line, "load", "Load selected", "EYEDROPPER")
        if edit:
            _button(line, "new", "New", "ADD")
        if edit:
            ui.label(
                translate=False,
                text=s.name + " / " + tr(s.part.capitalize()) + " / " + tr(s.quality.capitalize()),
                icon="MESH_DATA",
            )
            shade = context.space_data.shading
            color_view = shade.type == "SOLID" and shade.color_type == "VERTEX"
            _button(ui, "tints", "Solid • Materials" if color_view else "Solid • Vertex colors", "COLOR")
        else:
            ui.prop(s, "name")
            ui.prop(s, "part")
            ui.prop(s, "quality")
            ui.prop(s, "style")
            if s.part in ("sleeve", "lock"):
                ui.prop(s, "curve")
            if s.curve and s.part in ("sleeve", "lock"):
                if s.part == "lock":
                    ui.prop(s, "width")
            else:
                ui.prop(s, "cursor")
                ui.prop(s, "scale")
        if "face" in fields:
            b = ui.box()
            b.label(text_ctxt=CTX, text="Face")
            line = b.row(align=True)
            line.prop(s, "jaw")
            line.prop(s, "eyes")
            line = b.row(align=True)
            line.prop(s, "spacing")
            line.prop(s, "openness", text_ctxt=EYE, text="Open")
            line = b.row(align=True)
            line.prop(s, "eye_height")
            line.prop(s, "mouth_height")
            b.prop(s, "gaze")
            b.label(text_ctxt=CTX, text="Profile · larger values move forward")
            line = b.row(align=True)
            line.prop(s, "eye_depth")
            line.prop(s, "nose")
            line = b.row(align=True)
            line.prop(s, "lip_depth")
            line.prop(s, "chin_depth")
            line = b.row(align=True)
            line.prop(s, "smile")
            line.prop(s, "brow", text_ctxt=CTX, text="Brow")
            if "outfit" in fields:
                b.prop(s, "yaw", slider=True)
                line = b.row(align=True)
                line.prop(s, "pitch")
                line.prop(s, "tilt")
        if "hair" in fields:
            b = ui.box()
            b.prop(s, "cut")
            b.prop(s, "wave", slider=True)
            b.prop(s, "bangs", slider=True)
            b.prop(s, "sweep", slider=True)
            if not edit:
                line = b.row(align=True)
                line.prop(s, "tuft")
                line.prop(s, "stars")
            if "outfit" in fields:
                b.prop(s, "drape")
                if s.drape:
                    b.prop(s, "gap")
                b.prop(s, "bow_scale")
        if "lock" in fields:
            ui.prop(s, "grooves")
            ui.prop(s, "depth")
        if "hands" in fields or "hand" in fields:
            b = ui.box()
            b.label(text_ctxt=CTX, text="Hands")
            if "hand" in fields and not edit:
                b.prop(s, "side", expand=True)
            for suffix in ("", "_right") if "hands" in fields else ("",):
                b.prop(
                    s,
                    "pose" + suffix,
                    text_ctxt=CTX,
                    text="Pose" if "hand" in fields else "Right" if suffix else "Left",
                )
                if getattr(s, "pose" + suffix) == "custom":
                    for index, title in enumerate(NAMES):
                        b.prop(s, "bend" + suffix, index=index, text_ctxt=CTX, text=title, slider=True)
                b.prop(s, "spread" + suffix)
        if "sleeve" in fields:
            b = ui.box()
            b.prop(s, "sleeve")
            line = b.row(align=True)
            line.prop(s, "puff")
            line.prop(s, "gathers", text_ctxt=CTX, text="Folds")
        if "skirt" in fields:
            b = ui.box()
            b.label(text_ctxt=CTX, text="Skirt")
            line = b.row(align=True)
            line.prop(s, "pleat", text="")
            line.prop(s, "folds")
            b.prop(s, "length")
            b.prop(s, "hem")
            b.prop(s, "allowance")
        ui.prop(s, "guarded")
        if edit:
            _button(ui, "update", "Apply changed controls", "FILE_REFRESH")
            line = ui.row(align=True)
            _button(line, "select", "Select", "RESTRICT_SELECT_OFF")
            _button(line, "inspect", "Check", "VIEWZOOM")
        else:
            _button(ui, "create", "Create meshes", "ADD")
        _button(ui, "export", "Export saved recipe" if edit else "Export starter", "EXPORT")
        if edit and any(field in fields for field in ("face", "hand", "hands")):
            b = ui.box()
            b.prop(s, "trace_panel", icon="TRIA_DOWN" if s.trace_panel else "TRIA_RIGHT", emboss=False)
            if s.trace_panel:
                path_field(b, context.scene.astra_workspace, "project")
                _button(b, "board", "Export landmark board", "IMAGE_DATA")
                path_field(b, s, "guide")
                b.prop(s, "suggest_views")
                _button(b, "trace", "Fit marked points", "TRACKER")
        if s.status:
            notice(ui, s.status, icon="INFO")
        if s.last:
            path_field(ui, s, "last")


CLASSES = (ASTRA_PG_Character, ASTRA_OT_Character, ASTRA_PT_Character)


def register():
    done = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            done.append(cls)
        bpy.types.Scene.astra_character = PointerProperty(type=ASTRA_PG_Character)
    except Exception:
        for cls in reversed(done):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    del bpy.types.Scene.astra_character
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
