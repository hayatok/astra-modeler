# SPDX-License-Identifier: GPL-3.0-or-later
"""Design inputs are a working copy. Build always opens a separate scene."""

import json
from pathlib import Path

import bpy
import numpy as np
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

from ..api import Registry
from ..character.geometry import rgb
from ..i18n import ATELIER
from ..observe import dump, fresh
from ..projection import to_srgb
from ..spec import read
from ..surface.stage import _set
from ..ui import blend_path, choices, new_folder, path_field
from . import audit, contour, game, guides, measure, stage
from .edits import ARM_POSES, BODY_AREAS, HAIR_AREAS
from .edits import FORMAT as ADJUST_FORMAT
from .insignia import SITES
from .options import EXPRESSIONS
from .pack_edit import VOICE
from .pose import POSES, channels, expression, set_pose
from .settings import CHOICES, FEATURES, LIMITS, resolve

# Registry contents never become file paths that Blender follows when opening a scene.
_registry = Registry()


@bpy.app.handlers.persistent
def _clear_registry(_):
    global _registry
    _registry = Registry()


def _register_pack(s, cfg, planning):
    pack = read(Path(bpy.path.abspath(s.pack_file)))
    ref = Registry().register(pack)
    refs = cfg.setdefault("extensions", [])
    existing = next((r for r in refs if r["id"] == ref["id"]), None)
    if existing:
        if any(ref[k] != v for k, v in existing.items()):
            raise ValueError("Use the requested version and digest of " + ref["id"])
        existing.update(ref)
    elif planning:
        raise ValueError("Attach a new extension in the draft before creating guide curves")
    else:
        refs.append(ref)
    cfg = resolve(cfg)
    if ref not in _registry.registered:
        _registry.register(pack)
    if not planning:
        restore(s, cfg)
    s.pack_id = ref["id"]
    return ref["id"] + " " + ref["version"]


def _voice_edits(s):
    return {s.voice_name: {key: round(getattr(s, "voice_" + key), 6) for key in VOICE}}


def _live_voice(context, s):
    global _registry
    from ..api import retune

    cfg = draft(s)
    if cfg.get("extensions") != audit.read_stage(context.scene)["settings"].get("extensions"):
        raise ValueError(tr("Load this design"))
    updated, revised, _ = retune(context, registry=_registry, name=s.pack_id, expressions=_voice_edits(s))
    # The current model and the editable draft can differ. Synchronize only the pack references.
    cfg["extensions"] = revised["extensions"]
    s.saved = json.dumps(cfg, allow_nan=False)
    _registry = updated
    s.pack_file = ""
    return s.voice_name + " · " + tr("Mouth key updated")


def _edit_pack(s, task):
    global _registry
    cfg = draft(s)
    name = s.pack_id
    if task == "voice_load":
        voices = _registry.pack(name).get("expressions", {})
        if s.voice_name not in voices:
            raise ValueError(f"{name}: choose one of {', '.join(voices)}")
        for field in VOICE:
            setattr(s, "voice_" + field, voices[s.voice_name].get(field, cfg["face"][field]))
        return s.voice_name
    kwargs = {}
    if task == "voice_save":
        kwargs["expressions"] = _voice_edits(s)
    elif task == "pack_cuffs":
        kwargs["cuffs"] = True
        kwargs["garments"] = {
            "Braid." + side: dict(position=round(s.trim_position, 6), radius=round(s.trim_radius, 6))
            for side in ("R", "L")
        }
    elif task == "pack_vowels":
        kwargs["vowels"] = True
    updated, revised = _registry.revise(cfg, name, **kwargs)
    restore(s, revised)
    _registry = updated
    s.pack_file = ""
    ref = next(r for r in revised["extensions"] if r["id"] == name)
    return name + " " + ref["version"] + " · " + tr("Draft updated")


SWATCHES = (
    "skin",
    "nail",
    "rose",
    "lip",
    "iris",
    "iris_top",
    "pupil",
    "glint",
    "mouth",
    "iris_light",
    "brow",
    "ink",
    "hair",
    "sheen",
    "shadow",
    "shirt",
    "jacket",
    "lining",
    "tights",
    "skirt",
    "ribbon",
    "gold",
    "enamel",
    "leather",
    "boot",
    "sole",
)
SECTIONS = ("body", "face", "style", "hair", "outfit", "palette", "finish", "files")
SUBJECTS = ("full", "upper", "lower")
BLEND = {
    "upper": ("shoulders", "slope_offset", "chest", "bust", "arms", "reach", "elbow", "spread", "grip"),
    "lower": ("thighs", "knees", "calves", "stance", "knee_offset"),
    "full": (
        "height",
        "head",
        "torso",
        "waist",
        "hips",
        "depth",
        "legs",
        "definition",
        "upper_offset",
        "hip_offset",
    ),
}


def label(k):
    return k.replace("_", " ").capitalize()


def tr(k):
    return bpy.app.translations.pgettext_iface(k, ATELIER)


def enum(name, keys):
    return EnumProperty(name=name, translation_context=ATELIER, items=choices(keys))


class ASTRA_PG_Atelier(PropertyGroup):
    design: StringProperty(
        translation_context=ATELIER, name="Character name", default="Character", maxlen=22
    )
    quality: enum("Detail", ("game", "studio"))
    section: enum("Design", SECTIONS)
    region: enum("Region", SUBJECTS)
    feature: enum("Facial region", FEATURES)
    read_brows: BoolProperty(name="Sample brow thickness", translation_context=ATELIER, default=False)
    fit_region: enum("Fit region", ("all", *FEATURES))
    surface_svg: blend_path(translation_context=ATELIER, name="Paint SVG", subtype="FILE_PATH")
    emblem: blend_path(translation_context=ATELIER, name="Emblem SVG", subtype="FILE_PATH")
    mounts: EnumProperty(
        name="Mounts",
        translation_context=ATELIER,
        items=[
            (k, label, "", 1 << i)
            for i, (k, label) in enumerate(
                zip(SITES, ("Chest pin", "Hair L", "Hair R", "Boot L", "Boot R"))
            )
        ],
        options={"ENUM_FLAG"},
        default={"chest"},
    )
    emblem_size: FloatProperty(
        name="Emblem size", translation_context=ATELIER, min=0.45, max=1.24, default=1
    )
    strands: blend_path(translation_context=ATELIER, name="Hair paths SVG", subtype="FILE_PATH")
    pack_id: StringProperty(translation_context=ATELIER, name="Pack ID", default="stage", maxlen=32)
    voice_name: StringProperty(
        translation_context=ATELIER, name="Expression name", default="Vowel.A", maxlen=31
    )
    trim_radius: FloatProperty(
        translation_context=ATELIER, name="Trim radius", default=1.3, min=0.12, max=1.9
    )
    trim_position: FloatProperty(
        translation_context=ATELIER, name="Trim position", default=0.52, min=0.04, max=0.96
    )
    pack_file: blend_path(translation_context=ATELIER, name="Extension JSON", subtype="FILE_PATH")
    file: blend_path(translation_context=ATELIER, name="Recipe JSON", subtype="FILE_PATH")
    guide: blend_path(translation_context=ATELIER, name="Measurements", subtype="FILE_PATH")
    drawing: blend_path(translation_context=ATELIER, name="Reference sheet", subtype="FILE_PATH")
    previous: blend_path(translation_context=ATELIER, name="Compare with folder", subtype="DIR_PATH")
    folder: blend_path(
        translation_context=ATELIER, name="Output folder", subtype="DIR_PATH", default="//Atelier/"
    )
    adjust_file: blend_path(translation_context=ATELIER, name="Adjustment JSON", subtype="FILE_PATH")
    adjust_mode: enum("Adjust", ("locks", "layers", "form", "file"))
    form_region: EnumProperty(
        translation_context=ATELIER,
        name="Area",
        items=[(key, label, "") for key, label in contour.LABELS.items()],
    )
    form_side: EnumProperty(
        translation_context=ATELIER,
        name="Form side",
        items=[("both", "Both sides", ""), ("L", "Character left", ""), ("R", "Character right", "")],
    )
    face_mm: FloatProperty(translation_context=ATELIER, name="Outward (mm)", min=-3, max=3, default=0.6)
    body_mm: FloatProperty(translation_context=ATELIER, name="Outward (mm)", min=-6, max=6, default=1)
    lock_area: enum("Area", HAIR_AREAS)
    trim_root: FloatProperty(
        translation_context=ATELIER, name="Fixed root", min=0.03, max=0.85, default=0.20, subtype="FACTOR"
    )
    trim_depth: FloatProperty(
        translation_context=ATELIER, name="Thickness ratio", min=0.35, max=1.6, default=0.9
    )
    trim_width: FloatProperty(translation_context=ATELIER, name="Width ratio", min=0.45, max=1.5, default=1)
    trim_length: FloatProperty(
        translation_context=ATELIER, name="Length ratio", min=0.55, max=1.45, default=1
    )
    trim_back: FloatProperty(translation_context=ATELIER, name="Back (mm)", min=-30, max=30)
    keep_face: BoolProperty(translation_context=ATELIER, name="Preserve front outline")
    cloth_area: enum("Area", BODY_AREAS)
    cloth_gap: FloatProperty(
        translation_context=ATELIER, name="Minimum gap (mm)", min=0, max=20, default=1.2
    )
    cloth_weight: FloatProperty(
        translation_context=ATELIER, name="Blend skin weights", min=0, max=1, default=0.5, subtype="FACTOR"
    )
    cloth_poses: BoolProperty(translation_context=ATELIER, name="Use arm poses")
    split_morphs: BoolProperty(translation_context=ATELIER, name="Split signed cloth morphs")
    pins: blend_path(translation_context=ATELIER, name="Review pins", subtype="FILE_PATH")
    last: StringProperty(options={"HIDDEN", "SKIP_SAVE"}, translation_context=ATELIER, name="Latest folder")
    pose: enum("Test pose", POSES)
    amount: FloatProperty(name="Amount", translation_context=ATELIER, min=0.0, max=1.0, default=1.0)
    shot: EnumProperty(
        name="Camera",
        translation_context=ATELIER,
        items=[
            (k, {"chest": "Bodice", "boot": "Boot detail", "knees": "Knee detail"}.get(k, label(k)), "")
            for k in stage.SHOTS
        ],
    )
    clip: BoolProperty(name="Include wave action", translation_context=ATELIER)
    shading: enum("Game colours", ("cel", "pigment"))
    saved: StringProperty(options={"HIDDEN"})
    status: StringProperty(options={"HIDDEN"})


def controls():
    # Generate both UI limits and choices from the CLI schema, without any
    # per-file Python or costly on-change regeneration.
    props = {}
    for section, bounds in LIMITS.items():
        for k, (start, lo, hi) in bounds.items():
            builder = IntProperty if k in ("folds", "plaits") else FloatProperty
            props[section + "_" + k] = builder(
                translation_context=ATELIER,
                name="Forehead opening" if section == "hair" and k == "opening" else label(k),
                default=start,
                min=lo,
                max=hi,
            )
        for k, items in CHOICES.get(section, {}).items():
            if section == "hair" and k == "construction":
                props["hair_construction"] = EnumProperty(
                    name="Construction",
                    translation_context=ATELIER,
                    items=[("contour", "Contour cut", ""), ("pattern", "Pattern", "")],
                    default="contour",
                )
            elif section == "style" and k == "preset":
                props["style_preset"] = EnumProperty(
                    name="Drawing style",
                    translation_context=ATELIER,
                    items=[
                        (k, n, "")
                        for k, n in zip(
                            items, ("Standard", "Cel drawing", "Watercolour", "Pen and ink", "Jewel light")
                        )
                    ],
                )
            else:
                props[section + "_" + k] = enum(label(k), items)
    # Isolated controls allow authoring a phoneme without changing the neutral face.
    for key in VOICE:
        start, low, high = LIMITS["face"][key]
        props["voice_" + key] = FloatProperty(
            translation_context=ATELIER, name=label(key), default=start, min=low, max=high, precision=3
        )
    colors = resolve({})["palette"]
    for k in SWATCHES:
        props["palette_" + k] = FloatVectorProperty(
            translation_context=ATELIER,
            name=label(k),
            size=3,
            subtype="COLOR",
            min=0.0,
            max=1.0,
            default=rgb(colors[k]).tolist(),
        )
    return props


ASTRA_PG_Atelier.__annotations__.update(controls())


def restore(s, cfg):
    s.design = cfg["name"]
    s.quality = cfg["quality"]
    for section in LIMITS:
        for k, value in cfg[section].items():
            setattr(s, section + "_" + k, value)
    for k in SWATCHES:
        setattr(s, "palette_" + k, rgb(cfg["palette"][k]).tolist())
    s.mounts = set(cfg.get("emblem", {}).get("sites", ["chest"]))
    s.emblem_size = cfg.get("emblem", {}).get("scale", 1)
    s.saved = json.dumps(cfg, allow_nan=False)


def draft(s):
    cfg = resolve(json.loads(s.saved) if s.saved else {})
    cfg.update(name=s.design, quality=s.quality)
    if "emblem" in cfg:
        cfg["emblem"].update(sites=[k for k in SITES if k in s.mounts], scale=round(s.emblem_size, 6))
    for section in LIMITS:
        for k in cfg[section]:
            value = getattr(s, section + "_" + k)
            cfg[section][k] = round(value, 6) if isinstance(value, float) else value
    for k in SWATCHES:
        color = to_srgb(np.array(getattr(s, "palette_" + k)))
        cfg["palette"][k] = np.rint(color * 255).astype(np.uint8).tobytes().hex().upper()
    return resolve(cfg)


def finish(context, s, task):
    from uuid import uuid4

    from ..api import adjust, capture_poses, hair_sections

    info = audit.read_stage(context.scene)
    selected = {o.get("astra_piece") for o in context.selected_objects if o.get("astra_piece")}
    locks = sorted(
        {k.split(".")[1] for k in selected if k.startswith("Hair.") and k.split(".")[1] in info["locks"]}
    )
    output = new_folder(s, task)
    if task in ("fitting", "strand_views"):
        if task == "fitting":
            capture_poses(context, output)
        else:
            if not locks:
                raise ValueError(tr("Select hair locks in the viewport"))
            capture_poses(
                context,
                output,
                poses=["current"],
                views=["face", "reverse", "opposite", "profile"],
                trace_locks=locks,
            )
        s.last = str(output)
        return str(output / "index.html")
    if task == "sections":
        with fresh(output) as folder:
            dump(folder / "sections.json", hair_sections(context, locks or None))
        s.last = str(output)
        return str(output / "sections.json")
    plan = dict(format=ADJUST_FORMAT, id="finish-" + uuid4().hex[:12])
    if s.adjust_mode == "locks":
        if not locks:
            raise ValueError(tr("Select hair locks in the viewport"))
        rule = dict(
            region=s.lock_area,
            locks=locks,
            root=s.trim_root,
            thickness=s.trim_depth,
            width=s.trim_width,
            length=s.trim_length,
            back_mm=s.trim_back,
        )
        if s.keep_face:
            rule["hold_view"] = "face"
        plan["hair"] = [rule]
    elif s.adjust_mode == "form":
        group = "face" if s.form_region in contour.FACE else "body"
        plan[group] = [dict(region=s.form_region, side=s.form_side, mm=getattr(s, group + "_mm"))]
    elif s.adjust_mode == "layers":
        active = context.active_object
        support = active.get("astra_piece") if active else None
        if support not in selected or len(selected) < 2:
            raise ValueError(tr("Select garments, then the support last"))
        plan["layers"] = [
            dict(
                region=s.cloth_area,
                source=support,
                pieces=sorted(selected - {support}),
                weights=s.cloth_weight,
                gap_mm=s.cloth_gap,
                poses=list(ARM_POSES) if s.cloth_poses else [],
            )
        ]
    else:
        if not s.adjust_file:
            raise ValueError(tr("Adjustment JSON"))
        plan = read(Path(bpy.path.abspath(s.adjust_file)))
    preview = task == "preview_pass"
    with fresh(output) as folder:
        dump(folder / "edits.json", plan)
        report = adjust(context, plan, preview=preview)
        dump(folder / "changes.json", report)
        if not preview:
            cfg = audit.read_stage(context.scene)["settings"]
            dump(folder / "recipe.json", cfg)
            if s.saved:
                saved = json.loads(s.saved)
                if saved.get("name") == cfg["name"]:
                    saved["adjustments"] = cfg["adjustments"]
                    s.saved = json.dumps(saved, allow_nan=False)
    s.last = str(output)
    return f"{tr('Moved vertices')} {report['moved_vertices']}　{tr('Weights')} {report['reweighted_vertices']}"


def action(context, op):
    scene = context.scene
    s = scene.astra_builder
    task = op.action
    planning = bool(scene.get(guides.STAMP))

    def working():
        return guides.read(scene) if planning else draft(s)

    def copy_paths(target):
        for key in (
            "file",
            "pack_file",
            "pack_id",
            "voice_name",
            "trim_radius",
            "trim_position",
            *("voice_" + key for key in VOICE),
            "folder",
            "guide",
            "drawing",
            "previous",
            "strands",
            "emblem",
            "surface_svg",
            "section",
            "region",
            "feature",
            "fit_region",
            "read_brows",
            "shading",
            "clip",
            "adjust_file",
            "split_morphs",
        ):
            setattr(target, key, getattr(s, key))

    if task in ("primary", "secondary", "accent"):
        n = guides.reveal(context, task)
        return tr("Visible clumps") + "  " + str(n)
    if task == "voice_live":
        return _live_voice(context, s)
    if task in ("pack_cuffs", "pack_vowels", "voice_save", "voice_load"):
        if planning:
            raise ValueError("Edit a pack from the character draft")
        return _edit_pack(s, task)
    if task == "pack_register":
        return _register_pack(s, working(), planning)
    if task == "pack_clear":
        if not planning:
            cfg = draft(s)
            cfg.pop("extensions", None)
            restore(s, cfg)
        _clear_registry(None)
        s.pack_file = ""
        return tr("Registration cleared")
    if task == "output":
        if not s.last or not Path(s.last).is_dir():
            raise ValueError("Write a file before opening the folder")
        bpy.ops.wm.path_open(filepath=s.last)
        return s.last
    if task == "guides":
        target = guides.make(context, draft(s))
        copy_paths(target.astra_builder)
        return tr("Created scene") + "  " + target.name
    if task in ("emblem_import", "emblem_remove"):
        from . import insignia

        if planning:
            raise ValueError("Apply the emblem to a design draft")
        if task == "emblem_import":
            cfg = draft(s)
            cfg["emblem"] = insignia.read(
                Path(bpy.path.abspath(s.emblem)),
                [k for k in SITES if k in s.mounts],
                round(s.emblem_size, 6),
            )
            restore(s, cfg)
        else:
            cfg = json.loads(s.saved or "{}")
            cfg.pop("emblem", None)
            s.saved = json.dumps(cfg)
            s.emblem = ""
        return tr("Draft updated")
    if task in ("paint_import", "paint_remove"):
        from . import pigment

        if planning:
            raise ValueError("Apply surface paint to the draft outside the hair scene")
        if task == "paint_import":
            cfg = draft(s)
            cfg["paint"] = pigment.read(Path(bpy.path.abspath(s.surface_svg)))
            restore(s, resolve(cfg))
        else:
            cfg = json.loads(s.saved or "{}")
            cfg.pop("paint", None)
            s.saved = json.dumps(cfg)
            s.surface_svg = ""
        return tr("Draft updated")
    if task == "strand_import":
        from . import groom

        if planning:
            raise ValueError("Use the design draft outside the curve editing scene")
        cfg, report = groom.apply(draft(s), Path(bpy.path.abspath(s.strands)))
        restore(s, cfg)
        return tr("Draft updated") + "  " + str(len(report["added"]) + len(report["edited"]))
    if task == "pins":
        from .pick import propose

        info = audit.read_stage(scene)
        layout = measure.guide(read(Path(bpy.path.abspath(s.guide)))) if s.guide else None
        hits, proposal = propose(context, info, read(Path(bpy.path.abspath(s.pins))), layout=layout)
        output = new_folder(s, "selection")
        with fresh(output) as temp:
            dump(temp / "selection.json", hits)
            if proposal:
                dump(temp / "proposal.json", proposal)
        s.last = str(output)
        if proposal:
            restore(s, proposal)
            return tr("Draft updated") + "  +" + str(hits["new_layers"])
        if hits.get("protection", {}).get("blocked"):
            return tr("Protected marks exceeded")
        return ", ".join(x["piece"] for x in hits["selected"])
    if task in ("diagram", "editor", "board"):
        output = new_folder(s, task)
        with fresh(output) as temp:
            if task == "diagram":
                from .diagram import write

                write(temp, working(), planning=True)
            elif task == "editor":
                (temp / "index.html").write_bytes(Path(__file__).with_name("guide.html").read_bytes())
            else:
                from .review import current

                views = list(dict.fromkeys([s.shot, "front", "side", "back", "portrait"]))
                if s.drawing and not s.guide:
                    raise ValueError("Set Measurements to the JSON for this reference sheet")
                drawing = Path(bpy.path.abspath(s.drawing)) if s.drawing else None
                layout = measure.guide(read(Path(bpy.path.abspath(s.guide)))) if drawing else None
                previous = Path(bpy.path.abspath(s.previous)) if s.previous else None
                current(context, temp, views, drawing=drawing, layout=layout, against=previous)
        s.last = str(output)
        return str(output / "index.html")
    if task == "reset":
        restore(s, resolve({}))
    elif task == "load":
        restore(s, resolve(read(Path(bpy.path.abspath(s.file)))))
    elif task == "recall":
        restore(s, audit.read_stage(scene)["settings"])
    elif task == "outline":
        from .outline import refine

        if not s.drawing or not s.guide:
            raise ValueError("Select a reference sheet and its measurement JSON")
        layout = measure.guide(read(Path(bpy.path.abspath(s.guide))))
        fitted, comparison = refine(draft(s), layout, Path(bpy.path.abspath(s.drawing)), registry=_registry)
        output = new_folder(s, "outline")
        with fresh(output) as temp:
            dump(temp / "outline.json", comparison)
            dump(temp / "recipe.json", fitted)
        s.last = str(output)
        if comparison.get("protection", {}).get("blocked"):
            return tr("Protected marks exceeded")
        if not comparison["applied"]:
            return tr("Draft unchanged")
        restore(s, fitted)
        return tr("Draft updated") + "  %.3f → %.3f" % (
            comparison["before"]["mean"],
            comparison["after"]["mean"],
        )
    elif task == "hair_fit":
        from .hairfit import fit as fit_hair

        if not s.drawing or not s.guide:
            raise ValueError("Select a reference sheet and its measurement JSON")
        cfg = draft(s)
        layout = measure.guide(read(Path(bpy.path.abspath(s.guide))))
        _, report = measure.solve(cfg, layout, apply=False)
        cfg, analysis = fit_hair(cfg, measure.registered(layout, report), Path(bpy.path.abspath(s.drawing)))
        out = new_folder(s, "hair-fit")
        with fresh(out) as temp:
            dump(temp / "hair-fit.json", analysis)
            dump(temp / "recipe.json", cfg)
        restore(s, cfg)
        s.section = "hair"
        s.last = str(out)
        return tr("Draft updated") + "  " + str(len(cfg["hair_outline"]))
    elif task == "hair_detach":
        cfg = draft(s)
        cfg.pop("hair_outline", None)
        restore(s, cfg)
        return tr("Draft updated")
    elif task == "art":
        from .style import read_reference

        layout = measure.guide(read(Path(bpy.path.abspath(s.guide))))
        analysis = read_reference(Path(bpy.path.abspath(s.drawing)), layout)
        cfg = draft(s)
        cfg["style"].update(analysis["suggested"])
        out = new_folder(s, "style")
        with fresh(out) as temp:
            dump(temp / "style.json", {**analysis, "applied": cfg["style"]})
            dump(temp / "recipe.json", cfg)
        restore(s, cfg)
        s.section = "style"
        s.last = str(out)
        return tr("Draft updated") + "  " + cfg["style"]["preset"]
    elif task in ("match", "trace"):
        layout = measure.guide(read(Path(bpy.path.abspath(s.guide))))
        if task == "trace":
            from .trace import augment

            layout, trace = augment(layout, Path(bpy.path.abspath(s.drawing)), brows=s.read_brows)
        active = measure.face_only(layout, [s.fit_region]) if s.fit_region != "all" else layout
        fitted, stats = measure.solve(draft(s), active, apply=True)
        if s.fit_region != "all" and not stats["portrait"]["adjusted"]:
            raise ValueError("No usable marks for the requested portrait controls")
        if "portrait" in stats:
            from .portrait import save_study

            if task == "trace":
                stats["portrait"]["tracing"] = trace
            output = new_folder(s, "fit")
            with fresh(output) as temp:
                save_study(temp, layout, stats)
                dump(temp / "guide.json", measure.registered(layout, stats))
                dump(temp / "fit.json", stats)
                dump(temp / "recipe.json", fitted)
            s.last = str(output)
            # Keep the projection fixed for the first render and all revisions.
            s.guide = str(output / "guide.json")
        restore(s, fitted)
        if "portrait" in stats:
            row = stats["portrait"]
            if row.get("protection", {}).get("blocked"):
                return tr("Protected marks exceeded")
            return tr("Draft updated") + "  %.2f → %.2f px" % (
                row["before"]["rms_px"],
                row["proposal"]["rms_px"],
            )
        return tr("Draft updated") + "  %.2f → %.2f / 1000" % (
            stats["before"]["rms_per_1000"],
            stats["proposal"]["rms_per_1000"],
        )
    elif task == "build":
        scene, info = stage.make(context, working(), registry=_registry)
        dest = scene.astra_builder
        restore(dest, info["settings"])
        copy_paths(dest)
        stage.arrange(context, scene)
        dest.shot = "turn"
        if planning:
            dest.section = "hair"
        return tr("Created scene") + "  " + scene.name
    elif task == "save":
        output = new_folder(s, "recipe")
        with fresh(output) as temp:
            cfg = working()
            if cfg.get("extensions") and _registry.registered:
                cfg["extensions"] = _registry.save(cfg, temp / "extensions")
            dump(temp / "recipe.json", cfg)
        s.last = str(output)
        s.file = str(output / "recipe.json")
        return s.file
    elif task in ("apply_pass", "preview_pass", "sections", "fitting", "strand_views"):
        return finish(context, s, task)
    elif task == "inspect":
        report = audit.inspect(context)
        output = new_folder(s, "inspection")
        with fresh(output) as temp:
            dump(temp / "audit.json", report)
        status = report["status"]
        s.last = str(output)
        op.report({"INFO"}, str(output))
        return f"{tr('Errors')} {status['error_count']}   {tr('Review')} {status['review_count']}   {tr('Visual pending')}"
    elif task == "export":
        from . import diagram, playback

        output = new_folder(s, "game")
        with fresh(output) as temp:
            report = game.export(
                scene, temp / "model.glb", shading=s.shading, motion=s.clip, split_morphs=s.split_morphs
            )
            plan = diagram.write(temp, audit.read_stage(scene)["settings"])
            report["preview"] = playback.write(
                temp / "model.glb", editor=temp / "hair.html", keys=plan["clumps"]
            )
            dump(temp / "export.json", report)
        s.last = str(output)
        return str(output / "model.glb")
    elif task == "frame":
        obj = next((o for o in scene.objects if o.type == "CAMERA" and o.get("shot") == s.shot), None)
        if not obj:
            raise ValueError("Missing camera " + s.shot)
        _set(scene, obj, scene.render.resolution_y)
        if context.area and context.area.type == "VIEW_3D":
            context.space_data.region_3d.view_perspective = "CAMERA"
    elif task in ("pose", "clear"):
        arm, _ = audit.members(scene)
        if task == "pose":
            set_pose(arm, s.pose, s.amount)
        else:
            expression(arm, {})
    return tr("Ready")


class ASTRA_OT_Atelier(Operator):
    bl_idname = "astra.atelier"
    bl_label = "Astra Atelier"
    bl_translation_context = ATELIER
    bl_options = {"UNDO"}
    action: enum(
        "Action",
        (
            "build",
            "primary",
            "secondary",
            "accent",
            "output",
            "guides",
            "diagram",
            "strand_import",
            "emblem_import",
            "emblem_remove",
            "paint_import",
            "paint_remove",
            "editor",
            "board",
            "pins",
            "load",
            "pack_register",
            "pack_clear",
            "pack_cuffs",
            "pack_vowels",
            "voice_load",
            "voice_save",
            "voice_live",
            "recall",
            "save",
            "reset",
            "match",
            "art",
            "hair_fit",
            "hair_detach",
            "trace",
            "outline",
            "pose",
            "apply_pass",
            "preview_pass",
            "sections",
            "fitting",
            "strand_views",
            "clear",
            "frame",
            "inspect",
            "export",
        ),
    )

    def execute(self, context):
        if context.mode != "OBJECT":
            self.report({"ERROR"}, tr("Use Object Mode"))
            return {"CANCELLED"}
        try:
            result = action(context, self)
        except (ValueError, OSError, KeyError, RuntimeError, TypeError, IndexError) as err:
            self.report({"ERROR"}, str(err))
            return {"CANCELLED"}
        context.scene.astra_builder.status = result
        self.report({"INFO"}, result)
        return {"FINISHED"}


def button(box, k, title, icon="NONE"):
    box.operator("astra.atelier", text_ctxt=ATELIER, text=title, icon=icon).action = k


def visible(s, k):
    if s.section == "hair":
        sculpt = s.hair_style not in ("free", "braids") and s.hair_construction == "contour"
        if k == "construction" and s.hair_style in ("free", "braids"):
            return False
        if k in ("opening", "hairline", "framing", "density", "drape"):
            if (
                not sculpt
                or (k == "opening" and s.hair_fringe != "split")
                or (k == "density" and s.hair_fringe == "split")
            ):
                return False
        if sculpt and k == "clearance":
            return False
        if s.hair_style == "free" and k in ("bangs", "swing", "feather", "clearance", "fringe"):
            return False
        if k == "waves" and s.hair_style != "flow":
            return False
        if k in ("plaits", "braid_width") and s.hair_style != "braids":
            return False
        if k == "ribbon" and s.hair_style != "tail":
            return False
        if k in ("swing", "length") and s.hair_style == "crop":
            return False
    if s.section == "outfit":
        if k in ("lapel", "hem") and s.outfit_sleeve != "bolero":
            return False
        if k == "boot" and s.outfit_shoes != "heel":
            return False
        if k in ("length", "flare", "folds", "sash", "trim") and s.outfit_style != "pleated":
            return False
        if k == "neck" and s.outfit_style in ("training", "sport"):
            return False
        if k == "sleeve" and s.outfit_style == "training":
            return False
    return True


class ASTRA_PT_Atelier(Panel):
    bl_space_type = "VIEW_3D"
    bl_category = "Astra"
    bl_region_type = "UI"
    bl_order = 0
    bl_translation_context = ATELIER
    bl_label = "Astra Atelier"

    def draw(self, context):
        ui = self.layout
        s = context.scene.astra_builder
        built = bool(context.scene.get(stage.STAMP))
        planning = bool(context.scene.get(guides.STAMP))
        if context.mode == "EDIT_CURVE" and planning:
            ui.label(text_ctxt=ATELIER, text="Move knots or change radius", icon="CURVE_DATA")
            ui.label(text_ctxt=ATELIER, text="Return to Object Mode")
            return
        if context.mode != "OBJECT":
            ui.label(text_ctxt=ATELIER, text="Use Object Mode", icon="INFO")
            return
        from .workflows import panel

        panel.draw(ui, context, built)
        if s.last:
            button(ui, "output", "Open latest folder", "FILE_FOLDER")
        if not bpy.data.is_saved and (not s.folder or s.folder.startswith("//")):
            ui.label(text_ctxt=ATELIER, text="Choose a folder to keep files", icon="INFO")
        if planning or s.section == "files":
            header, pane = ui.panel("astra_packs", default_closed=True)
            header.label(text_ctxt=ATELIER, text="Costume and expression packs")
            if pane:
                path_field(pane, s, "pack_file")
                button(pane, "pack_register", "Register JSON", "IMPORT")
                for ref in _registry.registered:
                    pane.label(text=ref["id"] + "  " + ref["version"], translate=False)
                button(pane, "pack_clear", "Clear registration" if planning else "Detach and clear", "X")
                if not planning:
                    pane.separator()
                    pane.prop(s, "pack_id")
                    button(pane, "pack_vowels", "Add five vowels", "ADD")
                    head, edit = pane.panel("astra_voice_edit", default_closed=True)
                    head.label(text_ctxt=ATELIER, text="Edit a mouth shape")
                    if edit:
                        edit.prop(s, "voice_name")
                        button(edit, "voice_load", "Load expression values", "IMPORT")
                        for field in VOICE:
                            edit.prop(s, "voice_" + field)
                        button(edit, "voice_save", "Apply to expression", "CHECKMARK")
                        if built:
                            button(edit, "voice_live", "Update current mouth key", "FILE_REFRESH")
                    head, trim = pane.panel("astra_cuff_edit", default_closed=True)
                    head.label(text_ctxt=ATELIER, text="Cuff trim")
                    if trim:
                        trim.prop(s, "trim_radius")
                        trim.prop(s, "trim_position")
                        button(trim, "pack_cuffs", "Set both trims", "CHECKMARK")
                    button(pane, "save", "Save recipe and packs", "FILE_TICK")
        if planning:
            ui.label(text_ctxt=ATELIER, text="Hair guide curves", icon="CURVE_DATA")
            row = ui.row(align=True)
            for task, labelname in (
                ("primary", "Primary"),
                ("secondary", "Secondary"),
                ("accent", "All layers"),
            ):
                button(row, task, labelname)
            ui.label(text_ctxt=ATELIER, text="Edit knots with Tab", icon="INFO")
            path_field(ui, s, "folder")
            button(ui, "diagram", "Write hair plan", "FILE_IMAGE")
            button(ui, "save", "Save new recipe", "FILE_TICK")
            row = ui.row()
            row.scale_y = 1.37
            button(row, "build", "Build in new scene", "MESH_DATA")
            return
        if built:
            box = ui.box()
            row = box.row(align=True)
            row.prop(s, "shot", text="")
            button(row, "frame", "View", "CAMERA_DATA")
            row = box.row(align=True)
            row.prop(s, "pose", text="")
            button(row, "pose", "Apply pose", "POSE_HLT")
            box.prop(s, "amount", slider=True)
            arm = next(
                (o for o in context.scene.objects if o.type == "ARMATURE" and o.get("atelier_rig")), None
            )
            if arm:
                header, body = ui.panel("astra_atelier_emote", default_closed=True)
                header.label(text_ctxt=ATELIER, text="Expression")
                if body:
                    try:
                        labels = channels(arm)
                    except (ValueError, TypeError):
                        labels = EXPRESSIONS
                        body.label(text_ctxt=ATELIER, text="Inspect deformations", icon="ERROR")
                    for name in labels:
                        if name in arm:
                            body.prop(arm, '["' + name + '"]', text=name, text_ctxt=ATELIER, slider=True)
                    button(body, "clear", "Clear expression")
            header, pane = ui.panel("astra_atelier_finish", default_closed=True)
            header.label(text_ctxt=ATELIER, text="Local form and fitting")
            if pane:
                pane.prop(s, "adjust_mode", text="")
                if s.adjust_mode == "locks":
                    pane.label(text_ctxt=ATELIER, text="Select hair locks in the viewport")
                    pane.prop(s, "lock_area")
                    for k in (
                        "trim_root",
                        "trim_depth",
                        "trim_width",
                        "trim_length",
                        "trim_back",
                        "keep_face",
                    ):
                        pane.prop(s, k)
                elif s.adjust_mode == "form":
                    pane.prop(s, "form_region")
                    pane.prop(s, "form_side")
                    pane.prop(s, "face_mm" if s.form_region in contour.FACE else "body_mm")
                    pane.label(text_ctxt=ATELIER, text="Negative values reduce the selected surface")
                elif s.adjust_mode == "layers":
                    pane.label(text_ctxt=ATELIER, text="Select garments, then the support last")
                    for k in ("cloth_area", "cloth_gap", "cloth_weight", "cloth_poses"):
                        pane.prop(s, k)
                else:
                    path_field(pane, s, "adjust_file")
                row = pane.row(align=True)
                button(row, "preview_pass", "Preview changes", "INFO")
                button(row, "apply_pass", "Apply changes", "CHECKMARK")
                if s.adjust_mode == "locks":
                    row = pane.row(align=True)
                    button(row, "sections", "Save sections")
                    button(row, "strand_views", "Trace locks")
                button(pane, "fitting", "Render four arm poses", "RENDER_STILL")
            button(ui, "inspect", "Inspect deformations", "CHECKMARK")
            box = ui.box()
            path_field(box, s, "folder")
            header, pane = ui.panel("astra_atelier_roundtrip", default_closed=True)
            header.label(text_ctxt=ATELIER, text="Review and sculpt")
            if pane:
                path_field(pane, s, "drawing")
                if s.drawing:
                    path_field(pane, s, "guide")
                path_field(pane, s, "previous")
                button(pane, "board", "Render review board", "RENDER_STILL")
                path_field(pane, s, "pins")
                button(pane, "pins", "Read pins into draft", "EYEDROPPER")
            box = ui.box()
            box.prop(s, "shading")
            box.prop(s, "clip")
            box.prop(s, "split_morphs")
            button(box, "export", "Export game GLB", "EXPORT")
            button(ui, "recall", "Load this design", "FILE_REFRESH")
            if not s.saved:
                ui.label(text_ctxt=ATELIER, text="Load to edit a copy", icon="INFO")
                return
        ui.prop(s, "design", text="")
        ui.prop(s, "quality")
        ui.prop(s, "section")
        box = ui.box()
        section = s.section
        if section == "files":
            path_field(box, s, "file")
            button(box, "load", "Load recipe", "IMPORT")
            button(box, "editor", "Write guide editor", "FILE_IMAGE")
            path_field(box, s, "guide")
            box.prop(s, "fit_region")
            button(box, "match", "Fit draft to marks", "SNAP_ON")
            path_field(box, s, "drawing")
            if s.drawing:
                if s.guide:
                    button(box, "art", "Suggest style from portrait", "COLOR")
                    box.prop(s, "read_brows")
                    button(box, "trace", "Fit with drawn eye lines", "VIEWZOOM")
                button(box, "outline", "Fit body to outlines", "MOD_SHRINKWRAP")
            path_field(box, s, "folder")
            button(box, "save", "Save new recipe", "FILE_TICK")
            button(box, "reset", "Reset draft", "LOOP_BACK")
        else:
            if section == "body":
                box.prop(s, "region", expand=True)
                keys = BLEND[s.region]
            elif section == "face":
                box.prop(s, "feature")
                keys = FEATURES[s.feature]
            elif section == "palette":
                keys = SWATCHES
            else:
                keys = (*CHOICES.get(section, {}), *LIMITS[section])
            for key in keys:
                if visible(s, key):
                    box.prop(s, section + "_" + key)
        if section == "style":
            box = ui.box()
            path_field(box, s, "drawing")
            path_field(box, s, "guide")
            if s.drawing and s.guide:
                button(box, "art", "Suggest style from portrait", "COLOR")
            if s.style_preset == "standard":
                box.label(text=tr("Standard keeps the original finish"))
        if section == "outfit":
            box = ui.box()
            path_field(box, s, "emblem")
            embedded = '"emblem":' in s.saved
            if s.emblem or embedded:
                box.prop(s, "mounts", expand=True)
                box.prop(s, "emblem_size")
            if s.emblem:
                button(box, "emblem_import", "Embed SVG in draft", "IMPORT")
            if embedded:
                button(box, "emblem_remove", "Remove emblem", "X")
        if section == "palette":
            box = ui.box()
            path_field(box, s, "surface_svg")
            if s.surface_svg:
                button(box, "paint_import", "Apply SVG paint to draft", "IMPORT")
            if '"paint":' in s.saved:
                button(box, "paint_remove", "Remove SVG paint", "X")
        if section == "hair":
            if s.hair_style not in ("free", "braids"):
                box = ui.box()
                box.label(text=tr("Portrait hair outline"))
                path_field(box, s, "drawing")
                path_field(box, s, "guide")
                if s.drawing and s.guide:
                    button(box, "hair_fit", "Fit hair to portrait", "MOD_SHRINKWRAP")
                if '"hair_outline":' in s.saved:
                    button(box, "hair_detach", "Remove outline from draft", "X")
            if not built:
                path_field(ui, s, "folder")
            button(ui, "diagram", "Write hair plan", "FILE_IMAGE")
            button(ui, "guides", "Edit hair in new scene", "CURVE_DATA")
            path_field(ui, s, "strands")
            if s.strands:
                button(ui, "strand_import", "Read SVG curves into draft", "IMPORT")
        row = ui.row()
        row.scale_y = 1.37
        button(row, "build", "Build in new scene", "MESH_DATA")
        if s.status:
            ui.label(text=s.status[:50], translate=False)


CLASSES = (ASTRA_PG_Atelier, ASTRA_OT_Atelier, ASTRA_PT_Atelier)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.astra_builder = PointerProperty(type=ASTRA_PG_Atelier)
    bpy.app.handlers.load_pre.append(_clear_registry)


def unregister():
    bpy.app.handlers.load_pre.remove(_clear_registry)
    _clear_registry(None)
    del bpy.types.Scene.astra_builder
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
