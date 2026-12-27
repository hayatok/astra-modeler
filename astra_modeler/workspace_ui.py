# SPDX-License-Identifier: GPL-3.0-or-later
"""Project, inspection and creation tools in the Astra sidebar.

The scene keeps paths and the current small lists. No handler, network access,
background polling or model changes are needed to open a file.
"""

import copy
import json
from pathlib import Path

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    IntVectorProperty,
    PointerProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

from . import library, sheet_ui
from .diagnostics import diagnose, evaluate
from .forms import curve_recipe
from .i18n import CTX, CURVE
from .landmarks import write_landmarks
from .motion import Changes, execute
from .observe import dump, fresh
from .projection import World
from .registration import align
from .requests import analyze, retry
from .review import inspect, view_label
from .spec import Index, Project, identifier, read
from .ui import blend_path, choices, new_folder, path_field, show
from .variants import choose, preview


class ASTRA_PG_Row(PropertyGroup):
    key: StringProperty()
    title: StringProperty()
    subtitle: StringProperty()
    path: blend_path(subtype="FILE_PATH")
    prompt: StringProperty()
    names: StringProperty()
    detail: StringProperty()
    bounds: IntVectorProperty(size=4, min=0, max=16384)


class ASTRA_PG_Workspace(PropertyGroup):
    project: blend_path(translation_context=CTX, name="Project JSON", subtype="FILE_PATH")
    part: StringProperty(translation_context=CTX, name="Part ID", default="accessory")
    label: StringProperty(translation_context=CTX, name="Description")
    isolate: BoolProperty(translation_context=CTX, name="Ask for a separate part")
    priority: IntProperty(translation_context=CTX, name="Priority", default=3, min=1, max=5)
    direction: EnumProperty(
        translation_context=CTX,
        name="Request",
        items=[
            ("auto", "Find missing view", "Prioritize views by visible surface area"),
            ("view", "Assembled", "Specify a view of the full assembly"),
            ("isolated", "Part only", "Specify a view of the isolated component"),
            ("detail", "Attachment", "Include the surrounding assembly in a close-up"),
            ("construction", "Inside", "Ask how the detached part is constructed"),
        ],
    )
    azimuth: FloatProperty(translation_context=CTX, name="Yaw (degrees)", min=-180, max=180, default=180)
    pitch: FloatProperty(translation_context=CTX, name="Pitch (degrees)", min=-90, max=90)
    why: StringProperty(translation_context=CTX, name="What to clarify")
    focus: BoolProperty(translation_context=CTX, name="Inspect selected meshes")
    pixels: IntProperty(translation_context=CTX, name="Sheet size", default=256, min=96, max=768)
    proposals: IntProperty(translation_context=CTX, name="Max requests", default=4, min=0, max=12)
    depth_from: StringProperty(
        translation_context=CTX,
        name="Depth from ID",
        maxlen=63,
        description="Optional original or approved image ID. Prefer a perpendicular view to clarify depth",
    )
    recipe: blend_path(translation_context=CTX, name="Recipe JSON", subtype="FILE_PATH")
    variants: blend_path(translation_context=CTX, name="Preview folder", subtype="DIR_PATH")
    choice: StringProperty(translation_context=CTX, name="Choice ID")
    require_pass: BoolProperty(translation_context=CTX, name="Require all checks to pass")
    sheets: CollectionProperty(type=ASTRA_PG_Row)
    items: CollectionProperty(type=ASTRA_PG_Row)
    candidates: CollectionProperty(type=ASTRA_PG_Row)
    latest: blend_path(translation_context=CTX, name="Latest output", subtype="DIR_PATH")
    summary: StringProperty()
    queue: blend_path(translation_context=CTX, name="Requests JSON", subtype="FILE_PATH")
    request: StringProperty(translation_context=CTX, name="Request ID")
    reply: blend_path(translation_context=CTX, name="Image", subtype="FILE_PATH")
    ref: StringProperty(translation_context=CTX, name="Image ID", default="front")
    parent: StringProperty(translation_context=CTX, name="Sheet ID")
    use_crop: BoolProperty(translation_context=CTX, name="Use a region of the image")
    crop: IntVectorProperty(
        translation_context=CTX,
        name="X Y W H",
        size=4,
        min=0,
        max=16384,
        default=(0, 0, 512, 512),
        description="Top left X and Y, then width and height in source pixels",
    )
    refs: CollectionProperty(type=ASTRA_PG_Row)
    regions: CollectionProperty(type=ASTRA_PG_Row)
    region_path: StringProperty()
    region_sha: StringProperty()
    meta: blend_path(
        translation_context=CTX,
        name="Metadata JSON",
        subtype="FILE_PATH",
        description="Optional crop, markers and scope",
    )
    view: EnumProperty(
        translation_context=CTX,
        name="View",
        items=choices(("requested", "front", "right", "back", "left", "top", "bottom", "iso", "rear")),
    )
    notes: StringProperty(translation_context=CTX, name="Review note")
    confirm: BoolProperty(translation_context=CTX, name="I verified the view and crop")
    measure: BoolProperty(
        translation_context=CTX,
        name="Also allow alignment",
        description="Leave off for structural guidance only",
    )
    kind: EnumProperty(
        translation_context=CURVE, name="From curve", items=choices(("sweep", "strand", "seam"))
    )
    name: StringProperty(translation_context=CTX, name="New mesh", default="Astra strand")
    radius: FloatProperty(
        translation_context=CTX, name="Radius", default=0.04, min=0.000001, precision=5, subtype="DISTANCE"
    )
    delta: FloatVectorProperty(
        translation_context=CTX, name="Move", default=(0.0, 0.0, 0.05), subtype="TRANSLATION", precision=4
    )
    mode: EnumProperty(
        translation_context=CTX,
        name="Followers",
        items=choices(("surface", "rigid", "translate", "field", "mirror")),
    )
    linked: BoolProperty(translation_context=CTX, name="Use project links", default=True)


def local(path):
    if not path.strip():
        raise ValueError("Select a local file or folder")
    return Path(bpy.path.abspath(path)).expanduser().resolve()


def load_project(s, required=False):
    return Project.load(local(s.project)) if required or s.project else Project()


def selected(context):
    names = ["=" + o.name for o in context.selected_objects if o.type == "MESH"]
    if not names:
        raise ValueError("Select at least one mesh")
    return sorted(names)


def row(items, name, title, path=None, subtitle="", names=()):
    item = items.add()
    item.key = name
    item.title = title
    item.subtitle = subtitle
    if path is not None:
        item.path = str(path)
    if names:
        item.names = json.dumps(list(names), ensure_ascii=False)
    return item


def queue(s, path):
    data = read(path)
    if data.get("format") != "astra-requests-1":
        raise ValueError("Open requests.json from an Astra review or analysis")
    s.items.clear()
    s.queue = str(path)
    s.request = ""
    for r in data["reference_requests"]:
        p = path.parent / r["guide"] if r.get("guide") else None
        if p and (p.resolve().parent != path.parent.resolve() or p.suffix.lower() != ".png"):
            raise ValueError("Request guides must be local PNG files")
        entry = row(
            s.items, r["id"], r["target"], p, f"P{r['priority']} / {r['kind']} / {view_label(r['view'])}"
        )
        entry.prompt = r["suggested_prompt"]
    return len(s.items)


def sheets(s, out, entries):
    s.latest = str(out)
    s.sheets.clear()
    for key, title, file, names in entries:
        row(s.sheets, key, title, out / file if file else None, names=names)


def failures(report):
    checks = report.get("checks", {})
    return (
        f"{sum(v['status'] == 'pass' for v in checks.values())}/{len(checks)} pass"
        if checks
        else "No rules"
    )


def part_snapshot(context, s, project, out):
    p = Project(copy.deepcopy(project.data), project.root)
    key = identifier(s.part)
    if key in p.parts:
        raise ValueError("Use a new part ID")
    objects = selected(context)
    Index(context, p).resolve(objects)
    p.data["parts"][key] = dict(
        objects=objects, label=s.label.strip() or key, isolate=s.isolate, priority=s.priority
    )
    if s.direction != "auto":
        part = p.data["parts"][key]
        part["isolate"] = s.direction in {"isolated", "construction"}
        part["request"] = dict(
            kind=s.direction,
            view=dict(yaw=s.azimuth, pitch=s.pitch),
            reason=s.why.strip() or f"Inspect {part['label']} in this view.",
        )
        if s.why.strip():
            part["description"] = s.why.strip()
    parts = p.data.get("coverage", {}).get("parts")
    if isinstance(parts, list) and key not in parts:
        parts.append(key)
    return library.snapshot(p, out)


def _inspection(context, s, action, out):
    p = load_project(s, action == "align")
    focus = selected(context) if s.focus and action in {"review", "audit"} else None
    world = None if action in ("preflight", "retry") else World(context, p)
    entries = []
    if action == "variants":
        path = local(s.recipe)
        report = preview(context, p, read(path), path.parent, out)
        s.variants = str(out)
        s.candidates.clear()
        s.choice = ""
        for r in report["candidates"]:
            note = failures(r)
            if r["warnings"]:
                note += " / check framing"
            candidate = row(s.candidates, r["id"], r["id"], out / r["images"][0], note)
            peak = r.get("changes", {}).get("largest_follower_change")
            if peak and peak["shape_error"]["fraction_of_diagonal"] >= 0.001:
                fraction = peak["shape_error"]["fraction_of_diagonal"]
                candidate.detail = f"Shape Δ {fraction:.1%}  {peak['object']}"
                if peak["object"] in context.view_layer.objects:
                    candidate.names = json.dumps([peak["object"]], ensure_ascii=False)
        entries = [("variants", "Compare candidates", "variants.png", [])]
        summary = f"{len(s.candidates) - 1} alternatives"
    else:
        with fresh(out) as folder:
            if action == "audit":
                report = diagnose(world, folder, focus=world.resolve(focus) if focus else None)
                dump(folder / "diagnostics.json", report)
                scan = report["scan"]
                if scan["isolated"]:
                    entries.append(
                        ("isolated", f"{len(scan['isolated'])} without crossings", None, scan["isolated"])
                    )
                for key, v in report["checks"].items():
                    names = set(v.get("objects", []))
                    names.update(v.get("by_object", {}))
                    if v["kind"] == "center":
                        names.update(v["a"] + v["b"])
                    for item in v.get("details", []):
                        for k in ("a", "b"):
                            if k in item:
                                names.add(item[k])
                        names.update(item.get("objects", []))
                    if v.get("blocking_layers"):
                        names.update(x["object"] for x in v["blocking_layers"]["objects"])
                    entries.append(
                        (key, key + " / " + v["status"], v.get("evidence") or v.get("image"), names)
                    )
                summary = f"{failures(report)} / {scan['crossing_pairs']} contacts"
                if not scan["complete"]:
                    summary = "Partial scan / " + summary
            elif action == "review":
                report = inspect(world, folder, focus=focus, size=s.pixels)
                entries = [("index", "All parts", "index.png", [])]
                for key, v in report["parts"].items():
                    entries.append((key, v["label"], v["sheet"], v["objects"]))
                summary = f"{len(report['parts'])} parts / {failures(report)}"
            elif action == "align":
                report = align(world, folder)
                dump(folder / "alignment.json", report)
                marks = write_landmarks(report, folder)
                for k, v in report.items():
                    desc = f"{k} / IoU {v['iou']:.3f}"
                    if v["warnings"]:
                        desc += " / !"
                    entries.append((k, desc, v["image"], []))
                summary = "1 comparison" if len(report) == 1 else f"{len(report)} comparisons"
                if marks:
                    summary += f" / {sum(m['status'] == 'resolved' for m in marks)}/{len(marks)} in 3D"
            elif action in {"requests", "preflight", "retry"}:
                report = (
                    retry(p, s.ref, out=folder, feedback=s.notes)
                    if action == "retry"
                    else analyze(
                        p, world, out=folder, limit=s.proposals, depth_from=s.depth_from.strip() or None
                    )
                )
                if (folder / "request-views.png").exists():
                    entries.append(("views", "Requested views", "request-views.png", []))
                summary = f"{len(report['reference_requests'])} requests / {len(report['pending'])} pending"
                depths = [x["depth"] for x in report["coverage"].values() if "depth" in x]
                if depths and not report["reference_requests"] and not report["pending"]:
                    states = sorted({x["status"] for x in depths})
                    if len(states) == 1 and states[0] != "suggested":
                        summary = "Depth / " + states[0].replace("_", " ")
            else:
                raise ValueError("Unknown inspection")
        if (out / "requests.json").is_file():
            queue(s, out / "requests.json")
    sheets(s, out, entries)
    return summary


class ASTRA_OT_inspect(Operator):
    bl_idname = "astra.inspect"
    bl_translation_context = CTX
    bl_label = "Inspect or preview"
    bl_description = "Write a local report. Preview restores the scene after each candidate"
    action: StringProperty(default="review")

    def execute(self, context):
        s = context.scene.astra_workspace
        try:
            if self.action not in (
                "review",
                "audit",
                "align",
                "requests",
                "preflight",
                "retry",
                "variants",
            ):
                raise ValueError("Choose a known inspection")
            out = new_folder(context.scene.astra, self.action)
            s.summary = _inspection(context, s, self.action, out)
            self.report({"INFO"}, s.summary + " / " + str(out))
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class ASTRA_OT_library(Operator):
    bl_idname = "astra.library"
    bl_translation_context = CTX
    bl_label = "Reference library"
    bl_description = "Create a new project snapshot. Images are copied locally, never uploaded"
    action: StringProperty(default="init")

    def execute(self, context):
        s = context.scene.astra_workspace
        try:
            p = Project() if self.action == "init" else load_project(s, self.action != "part")
            out = new_folder(context.scene.astra, "references")
            meta = (
                read(local(s.meta))
                if s.meta and self.action in ("init", "add", "accept", "reply", "panel")
                else {}
            )
            if meta.get("mask"):
                meta["mask"] = str(local(s.meta).parent / meta["mask"])
            if s.use_crop and self.action in ("init", "add", "accept", "reply", "panel"):
                if "crop" in meta:
                    raise ValueError("Set the crop either in the panel or metadata")
                if self.action in ("accept", "panel"):
                    ref_id = s.ref if self.action == "accept" else s.parent
                    target = next((r for r in p.refs if r["id"] == ref_id), None)
                    if target is None:
                        raise ValueError("Check the image or sheet ID")
                    sheet_ui.check_source(s, p.asset(target))
                else:
                    sheet_ui.check_source(s, local(s.reply))
                meta["crop"] = list(s.crop)
            view = None if s.view == "requested" else s.view
            if self.action == "part":
                result = part_snapshot(context, s, p, out)
            elif self.action == "panel":
                result = library.panel(p, out, s.parent, name=s.ref, view=view, metadata=meta)
            elif self.action in ("init", "add", "reply"):
                reply = self.action == "reply"
                if reply and not s.request:
                    raise ValueError("Use a prompt or enter a request ID first")
                result = library.register(
                    p,
                    out,
                    local(s.reply),
                    name=s.ref,
                    metadata=meta,
                    view=None if reply else view,
                    request=s.request if reply else None,
                    queue=local(s.queue) if reply else None,
                )
            elif self.action in ("accept", "reject"):
                yes = self.action == "accept"
                if yes:
                    meta["purpose"] = "measurement" if s.measure else "structure"
                    if s.measure and not s.confirm:
                        raise ValueError("Confirm view and crop before allowing alignment")
                result = library.decide(
                    p,
                    out,
                    s.ref,
                    yes,
                    metadata=meta,
                    notes=s.notes,
                    view=view if yes else None,
                    confirm_camera=s.confirm and yes,
                )
            else:
                raise ValueError("Unknown library action")
            s.project = result["project"]
            s.latest = str(out)
            show_references(s)
            s.confirm = s.measure = False
            sheet_ui.reset(s)
            s.meta = ""
            s.view = "requested"
            if self.action in ("init", "part"):
                s.items.clear()
                s.queue = s.request = ""
                if self.action == "init":
                    s.depth_from = ""
            if self.action in ("reply", "add", "init"):
                s.reply = ""
            if self.action in ("reply", "accept", "reject"):
                s.request = ""
            s.summary = f"{len(result['valid'])} accepted / {len(result['pending'])} pending"
            if result["conflicts"]:
                s.summary += " / conflict"
            if result["warnings"]:
                s.summary += " / see consistency.json"
            self.report({"INFO"}, s.summary)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


def quick_step(context, s):
    driver = context.active_object
    if not driver or driver.type != "MESH" or not driver.select_get():
        raise ValueError("Select a mesh as active driver")
    items = selected(context)
    key = "=" + driver.name
    items.remove(key)
    step = dict(targets=key, move=list(s.delta), links=s.linked)
    if items:
        step["followers"] = [dict(targets=items, mode=s.mode)]
    return dict(steps=[step])


class ASTRA_OT_model(Operator):
    bl_idname = "astra.model"
    bl_translation_context = CTX
    bl_label = "Edit Astra model"
    bl_description = "Modify local editable meshes together. Use Undo to restore them"
    bl_options = {"UNDO"}
    action: StringProperty(default="recipe")

    def execute(self, context):
        s = context.scene.astra_workspace
        try:
            p = load_project(s) if self.action != "choose" else None
            with Changes(context) as txn:
                root = Path(".")
                if self.action == "choose":
                    path = local(s.variants)
                    result = choose(context, path, s.choice, txn)
                    edits = result["changes"]
                    p = Project(read(path / "variants.json")["project"], path)
                else:
                    if self.action == "recipe":
                        path = local(s.recipe)
                        root = path.parent
                        recipe = read(path)
                    elif self.action == "move":
                        recipe = quick_step(context, s)
                    elif self.action == "curve":
                        recipe = dict(
                            shapes=[curve_recipe(context.active_object, s.name, s.radius, s.kind)]
                        )
                    else:
                        raise ValueError("Unknown model action")
                    edits = execute(context, txn, p, recipe, root)
                if s.require_pass:
                    checks = evaluate(World(context, p))
                    if not checks:
                        raise ValueError("Configure at least one project check to require a pass")
                    failed = [k for k, r in checks.items() if r["status"] != "pass"]
                    if failed:
                        raise ValueError("Checks did not pass: " + ", ".join(failed))
                txn.commit()
            moved = sum(step["total"] for step in edits["steps"])
            s.summary = f"{len(edits['created'])} new meshes / {moved} vertex edits"
            updated = sum(len(row["updated"]) for row in edits.get("character", []))
            if updated:
                s.summary += f" / {updated} character parts updated"
            if self.action == "choose":
                s.choice = ""
                s.candidates.clear()
            self.report({"INFO"}, s.summary)
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


def show_references(s):
    p = load_project(s, True)
    s.refs.clear()
    for r in p.refs:
        label = f"{r['id']} / {view_label(r.get('view', 'front'))}"
        state = p.status(r)
        kind = r.get("trust", "original")
        q = row(s.refs, r["id"], label, p.asset(r), state + " / " + kind)
        q.names = json.dumps(
            dict(crop=r.get("crop"), view=r.get("view", "front"), generated=kind == "generated")
        )


class ASTRA_OT_result(Operator):
    bl_idname = "astra.result"
    bl_translation_context = CTX
    bl_label = "Use result"
    bl_description = "Show a sheet, select reported meshes, or copy a prompt for the agent"
    action: StringProperty(default="open")
    group: StringProperty(default="sheets")
    index: IntProperty(min=0)

    def execute(self, context):
        s = context.scene.astra_workspace
        try:
            if self.action == "references":
                show_references(s)
                return {"FINISHED"}
            if self.action == "queue":
                count = queue(s, local(s.queue))
                s.summary = f"{count} requests"
                return {"FINISHED"}
            if self.group not in ("sheets", "items", "candidates", "refs"):
                raise ValueError("Unknown entry group")
            item = getattr(s, self.group)[self.index]
            if self.action == "open":
                if not context.area:
                    raise ValueError("Open from the 3D View or Image Editor")
                show(context, local(item.path), fit_sidebar=True)
            elif self.action == "pack" and self.group == "items":
                out = new_folder(context.scene.astra, "brief")
                r = library.pack(load_project(s), out, local(s.queue), item.key)
                s.latest = str(out)
                context.window_manager.clipboard = r["archive"]
                s.request = s.ref = item.key
                sheet_ui.reset(s)
                s.view = "requested"
                s.notes = ""
                s.summary = f"ZIP path copied / {r['original_files']} original files"
                self.report({"INFO"}, s.summary + " / " + r["archive"])
            elif self.action == "copy":
                if not item.prompt:
                    raise ValueError("No prompt to copy")
                context.window_manager.clipboard = item.prompt
                s.request = s.ref = item.key
                sheet_ui.reset(s)
                s.view = "requested"
                s.notes = ""
                s.summary = "Prompt copied / " + item.key
            elif self.action == "pick":
                s.choice = item.key
            elif self.action == "review" and self.group == "refs":
                info = json.loads(item.names)
                s.ref = item.key
                s.reply = item.path
                if info["generated"]:
                    s.parent = item.key
                s.view = "requested"
                sheet_ui.reset(s)
                if info.get("crop"):
                    s.crop = info["crop"]
                s.confirm = s.measure = False
                s.notes = s.meta = ""
            elif self.action == "select":
                names = json.loads(item.names)
                index = Index(context)
                objs = [index.all[k] for k in names]
                if not objs or any(o.hide_select for o in objs):
                    raise ValueError("Check mesh visibility and selection locks")
                for o in context.selected_objects:
                    o.select_set(False)
                for o in objs:
                    o.select_set(True)
                context.view_layer.objects.active = objs[0]
            else:
                raise ValueError("Unknown result action")
        except Exception as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


def button(layout, op, action, label, icon="NONE"):
    obj = layout.operator("astra." + op, text_ctxt=CTX, text=label, icon=icon)
    obj.action = action
    return obj


def entry(layout, action, group, i, label, icon):
    obj = button(layout, "result", action, label, icon)
    obj.group = group
    obj.index = i


class WorkspacePanel:
    bl_translation_context = CTX
    bl_label = "Astra Studio"
    bl_category = "Astra"
    bl_region_type = "UI"
    bl_order = 1

    def draw(self, context):
        s = context.scene.astra_workspace
        lay = self.layout
        if context.area.type == "IMAGE_EDITOR":
            lay.operator("astra.show", text_ctxt=CTX, text="Return to 3D", icon="VIEW3D").kind = "3d"
        if context.mode != "OBJECT":
            lay.label(text_ctxt=CTX, text="Switch to Object Mode", icon="INFO")
            return
        path_field(lay, s, "project")
        path_field(lay, context.scene.astra, "folder")
        box = lay.box()
        box.prop(s, "focus")
        box.prop(s, "pixels")
        line = box.row(align=True)
        button(line, "inspect", "review", "Parts", "IMAGE_DATA")
        button(line, "inspect", "audit", "Checks", "VIEWZOOM")
        button(box, "inspect", "align", "Reference overlay", "IMAGE_REFERENCE")
        if s.summary:
            lay.label(translate=False, text=s.summary, icon="INFO")
        if s.latest:
            path_field(lay, s, "latest")
        for i, q in enumerate(s.sheets):
            line = lay.row(align=True)
            if q.path:
                entry(line, "open", "sheets", i, q.title, "IMAGE_DATA")
            else:
                line.label(text_ctxt=CTX, text=q.title)
            if q.names:
                entry(line, "select", "sheets", i, "", "RESTRICT_SELECT_OFF")


class RequestPanel:
    bl_translation_context = CTX
    bl_label = "Reference requests"
    bl_category = "Astra"
    bl_region_type = "UI"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        s = context.scene.astra_workspace
        lay = self.layout
        b = lay.box()
        b.label(text_ctxt=CTX, text="Describe selected meshes", icon="MESH_DATA")
        b.prop(s, "part")
        b.prop(s, "label")
        b.prop(s, "direction")
        if s.direction == "auto":
            b.prop(s, "isolate")
        else:
            b.prop(s, "azimuth")
            b.prop(s, "pitch")
            b.prop(s, "why")
        b.prop(s, "priority")
        button(b, "library", "part", "Register selected part", "ADD")
        b = lay.box()
        b.prop(s, "proposals")
        b.prop(s, "depth_from")
        line = b.row(align=True)
        button(line, "inspect", "preflight", "Preflight")
        button(line, "inspect", "requests", "Analyze 3D")
        line = b.row(align=True)
        line.prop(s, "queue", text="")
        button(line, "result", "queue", "", "FILE_REFRESH")
        for i, q in enumerate(s.items):
            box = b.box()
            box.label(text_ctxt=CTX, text=q.title)
            box.label(translate=False, text=q.subtitle)
            line = box.row(align=True)
            entry(line, "copy", "items", i, "Use prompt", "COPYDOWN")
            if q.path:
                entry(line, "open", "items", i, "Guide", "IMAGE_DATA")
            entry(box, "pack", "items", i, "Pack ZIP with originals", "PACKAGE")
        b = lay.box()
        line = b.row(align=True)
        line.label(text_ctxt=CTX, text="Registered images", icon="FILE_IMAGE")
        button(line, "result", "references", "", "FILE_REFRESH")
        for i, r in enumerate(s.refs):
            line = b.row(align=True)
            entry(line, "review", "refs", i, r.title, "CHECKMARK" if s.ref == r.key else "NONE")
            entry(line, "open", "refs", i, "", "IMAGE_DATA")
            b.label(translate=False, text=r.subtitle)
        b = lay.box()
        b.label(text_ctxt=CTX, text="Import local files", icon="FILE_IMAGE")
        path_field(b, s, "reply")
        line = b.row(align=True)
        button(line, "regions", "open", "View sheet", "IMAGE_DATA")
        if s.region_path and s.region_path == s.reply and context.area.type == "IMAGE_EDITOR":
            line.operator("astra.drag_region", text_ctxt=CTX, text="Drag region", icon="SELECT_SET")
            if s.regions:
                b.label(text_ctxt=CTX, text="Suggested regions / verify view")
                for base in range(0, len(s.regions), 6):
                    line = b.row(align=True)
                    for i in range(base, min(base + 6, len(s.regions))):
                        op = button(line, "regions", "suggest", str(i + 1), "NONE")
                        op.index = i
        b.prop(s, "ref")
        path_field(b, s, "meta")
        b.prop(s, "view")
        b.prop(s, "use_crop")
        if s.use_crop:
            line = b.row(align=True)
            line.prop(s, "crop", index=0, text_ctxt=CTX, text="X")
            line.prop(s, "crop", index=1, text_ctxt=CTX, text="Y")
            line = b.row(align=True)
            line.prop(s, "crop", index=2, text_ctxt=CTX, text="W")
            line.prop(s, "crop", index=3, text_ctxt=CTX, text="H")
        line = b.row(align=True)
        button(line, "library", "init", "Start project")
        button(line, "library", "add", "Add original")
        b.prop(s, "request")
        button(b, "library", "reply", "Register generated reply", "IMPORT")
        b.prop(s, "parent")
        button(b, "library", "panel", "Add panel from sheet", "IMAGE_DATA")
        b = lay.box()
        b.label(text_ctxt=CTX, text="Review by image ID", icon="VIEWZOOM")
        b.prop(s, "ref")
        b.prop(s, "notes")
        b.prop(s, "confirm")
        b.prop(s, "measure")
        line = b.row(align=True)
        button(line, "library", "accept", "Accept", "CHECKMARK")
        button(line, "library", "reject", "Reject", "X")
        button(b, "inspect", "retry", "Retry with review note", "FILE_REFRESH")


class ModelPanel:
    bl_translation_context = CTX
    bl_label = "Shapes, links and candidates"
    bl_category = "Astra"
    bl_region_type = "UI"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        s = context.scene.astra_workspace
        lay = self.layout
        lay.prop(s, "require_pass")
        b = lay.box()
        b.prop(s, "kind")
        b.prop(s, "name")
        b.prop(s, "radius")
        button(b, "model", "curve", "Build from active curve", "CURVE_DATA")
        b = lay.box()
        b.label(text_ctxt=CTX, text="Active mesh drives selection")
        b.prop(s, "linked")
        b.prop(s, "mode")
        b.prop(s, "delta")
        button(b, "model", "move", "Move linked meshes", "ORIENTATION_GLOBAL")
        b = lay.box()
        path_field(b, s, "recipe")
        line = b.row(align=True)
        button(line, "model", "recipe", "Apply recipe")
        button(line, "inspect", "variants", "Preview variants")
        path_field(b, s, "variants")
        for i, q in enumerate(s.candidates):
            line = b.row(align=True)
            entry(line, "pick", "candidates", i, q.title, "CHECKMARK" if q.key == s.choice else "NONE")
            entry(line, "open", "candidates", i, "", "IMAGE_DATA")
            b.label(translate=False, text=q.subtitle)
            if q.detail:
                if q.names:
                    entry(b, "select", "candidates", i, q.detail, "RESTRICT_SELECT_OFF")
                else:
                    b.label(translate=False, text=q.detail)
        b.prop(s, "choice")
        button(b, "model", "choose", "Apply verified choice", "CHECKMARK")


class ASTRA_PT_Workspace(WorkspacePanel, Panel):
    bl_space_type = "VIEW_3D"


class ASTRA_PT_WorkspaceImage(WorkspacePanel, Panel):
    bl_space_type = "IMAGE_EDITOR"


class ASTRA_PT_Requests(RequestPanel, Panel):
    bl_space_type = "VIEW_3D"


class ASTRA_PT_RequestsImage(RequestPanel, Panel):
    bl_space_type = "IMAGE_EDITOR"


class ASTRA_PT_Model(ModelPanel, Panel):
    bl_space_type = "VIEW_3D"


CLASSES = (
    ASTRA_PG_Row,
    ASTRA_PG_Workspace,
    sheet_ui.ASTRA_OT_regions,
    sheet_ui.ASTRA_OT_drag_region,
    ASTRA_OT_inspect,
    ASTRA_OT_library,
    ASTRA_OT_model,
    ASTRA_OT_result,
    ASTRA_PT_Workspace,
    ASTRA_PT_WorkspaceImage,
    ASTRA_PT_Requests,
    ASTRA_PT_RequestsImage,
    ASTRA_PT_Model,
)


def register():
    done = []
    try:
        for cls in CLASSES:
            bpy.utils.register_class(cls)
            done.append(cls)
        bpy.types.Scene.astra_workspace = PointerProperty(type=ASTRA_PG_Workspace)
    except Exception:
        for cls in reversed(done):
            bpy.utils.unregister_class(cls)
        raise


def unregister():
    sheet_ui.clear_handlers()
    del bpy.types.Scene.astra_workspace
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
