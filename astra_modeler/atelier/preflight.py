# SPDX-License-Identifier: GPL-3.0-or-later
"""Check inputs without importing NumPy or bpy. Construction repeats validation in Blender."""

import os
import re
import shutil
import sys
from pathlib import Path

from ..api import Registry
from ..spec import InputError, integer, number, read
from .budget import declared
from .landmarks import guide
from .options import EXPRESSIONS, expression_mix, validate, weights_from_args
from .settings import resolve


def version():
    text = Path(__file__).parents[1].joinpath("blender_manifest.toml").read_text(encoding="utf-8")
    return re.search(r'^version = "([^"]+)"', text, re.M)[1]


def destination(path):
    if path is None:
        return
    if path.is_symlink() or path.exists():
        raise InputError("output_exists", f"Choose a new output folder: {path}", path=str(path))
    for parent in path.parents:
        if parent.exists():
            if not parent.is_dir() or not os.access(parent, os.W_OK):
                raise InputError("output_parent", f"Cannot write to {parent}", path=str(parent))
            break


def check_files(args):
    destination(args.output)
    for name in (
        "blend",
        "recipe",
        "guide",
        "drawing",
        "hair_svg",
        "paint_svg",
        "emblem_svg",
        "pins",
        "edits",
    ):
        path = getattr(args, name, None)
        if path is not None and not path.is_file():
            raise InputError("missing_file", f"Missing {name} file: {path}", field=name, path=str(path))
    for path in getattr(args, "extension", None) or []:
        if not path.is_file():
            raise InputError(
                "missing_file", f"Missing extension file: {path}", field="extension", path=str(path)
            )
    against = getattr(args, "against", None)
    if against and args.command == "capture":
        if not (against / "fitting.json").is_file():
            raise ValueError("Use the folder of a previous pose board with fitting.json")
        return
    if against and not (against / "handoff.json").is_file():
        raise InputError("missing_review", f"Missing handoff.json in {against}", path=str(against))


def register(paths):
    registry = Registry()
    for path in paths or []:
        registry.load(path)
    return registry


def check(args):
    check_files(args)
    from . import edits

    if getattr(args, "split_morphs", False) and not args.glb:
        raise ValueError("Use --split-morphs with --glb")
    if args.command == "adjust":
        if args.edits:
            edits.plan(read(args.edits))
            if args.posed or (args.preview and args.glb):
                raise ValueError("Use --posed with --sections and --glb without --preview")
            register(args.extension)
        else:
            if args.preview or args.glb or args.extension:
                raise ValueError("--sections reads a saved mesh. Omit --preview, --extension and --glb")
            edits.names(args.sections, "locks", edits.lock)
        return
    if args.command == "retune":
        from ..api import extension
        from .pack_edit import VOICE, _edits

        registry = register(args.extension)
        pack = registry.pack(args.pack)
        fields = _edits(args.expression, "expressions")
        for label, values in fields.items():
            if label not in pack.get("expressions", {}) or set(values) - set(VOICE):
                raise ValueError(
                    f"Choose an existing mouth target in {args.pack} and controls from {VOICE}"
                )
        extension(args.pack, pack["version"], expressions=fields)
        return
    if args.command == "capture":
        integer(args.samples, 1, 256, "samples")
        if args.poses is not None or args.views or args.trace_locks or args.only or args.against:
            from .options import SHOTS

            if args.frames or (args.views and args.camera):
                raise ValueError(
                    "Use pose boards separately from timeline capture, with --views or --camera"
                )
            if args.against and not args.render:
                raise ValueError("Use --render to compare pose boards")
            if args.only:
                edits.names(args.only, "pieces", lambda k: edits.part(k, pattern=True))
            if args.trace_locks:
                edits.names(args.trace_locks, "locks", edits.lock)
                if len(args.trace_locks) > 12:
                    raise ValueError("Choose at most 12 locks per board")
            for values, choices in (
                (args.poses, (*edits.POSES, "current")),
                (args.views, (*SHOTS, "arms")),
            ):
                if values and (len(set(values)) != len(values) or set(values) - set(choices)):
                    raise ValueError("Choose distinct names from " + ", ".join(choices))
        if args.frames:
            if len(args.frames) > 120 or len(set(args.frames)) != len(args.frames):
                raise ValueError("Choose up to 120 distinct timeline frames")
            for v in args.frames:
                integer(v, -1048574, 1048574, "frame")
        for v in args.size or []:
            integer(v, 8, 8192, "size")
        return
    if args.command == "pick":
        job = read(args.pins)
        if any(isinstance(pin, dict) and "move" in pin for pin in job.get("pins", [])):
            raise ValueError(
                "pick only inspects targets. Use atelier with a bind-pose mark to propose edits."
            )
        return
    if args.command == "atelier":
        validate(args)
        for key, lo, hi in (("style_strength", 0, 1), ("pose_amount", 0, 1), ("emblem_size", 0.45, 1.24)):
            value = getattr(args, key)
            if value is not None:
                number(value, lo, hi, key)
        if args.pins:
            job = read(args.pins)
            if job.get("format") == "astra-pins-2" and (not args.blend or args.pose or args.expression):
                raise ValueError(
                    "Replay recorded frames on the original saved scene without pose overrides"
                )
    if args.guide:
        guide(read(args.guide))
    if args.blend and (args.recipe or args.extension):
        raise ValueError("Inspect a saved Blender scene or check a recipe with extensions")
    cfg = resolve(read(args.recipe) if args.recipe else {}, preflight=True)
    if getattr(args, "edits", None):
        cfg["adjustments"] = edits.sequence([*cfg.get("adjustments", []), read(args.edits)])
    registry = register(args.extension)
    chosen = registry.select(cfg)
    labels = [*EXPRESSIONS, *(k for _, pack in chosen for k in pack.get("expressions", {}))]
    if len(chosen) != len(registry.registered) and (args.recipe or args.command == "atelier"):
        unused = sorted({r["id"] for r in registry.registered} - {r["id"] for r, _ in chosen})
        raise InputError("unused_extension", "Include each --extension in recipe.extensions", unused=unused)
    if args.command == "atelier":
        values = weights_from_args(args.expression)
        if not args.blend:
            expression_mix(values, labels)
        else:
            for k, v in values.items():
                number(v, 0, 1, k)
    executable = shutil.which(os.environ.get("BLENDER", "blender"))
    return dict(
        ok=True,
        version=version(),
        python=sys.version.split()[0],
        blender=executable,
        blender_started=False,
        registered=registry.registered,
        required=[ref for ref, _ in chosen],
        channels=labels if not args.blend else None,
        hair_budget=declared(cfg) if not args.blend else None,
        scope="Files, options, recipe limits, packs and marks. Blender checks saved scenes, generated names, geometry, paint, artwork and projections.",
    )
