# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare new construction recipes in temporary scenes and publish an immutable review set."""

import json
from contextlib import contextmanager
from uuid import uuid4

import bpy

from ..character.construct import construct, protected_part, read_character, require_pristine
from ..character.templates import project
from ..diagnostics import evaluate
from ..motion import Changes
from ..observe import dump, fresh
from ..projection import World
from ..spec import Project, digest, fingerprint, integer, read
from ..surface import stage
from . import contours, optics, options
from .design import SHOTS, elevated


def source(context, name):
    root, info = read_character(context, name)
    parts = [protected_part(context, root, name, key) for key in info["objects"]]
    # In a re-opened multi-scene file the inactive scene can still have identity world matrices.
    # Ask Blender to sync transforms from the dependency graph before comparing edit signatures.
    for obj in parts:
        obj.update_tag(refresh={"OBJECT"})
    context.view_layer.update()
    for obj in parts:
        require_pristine(obj)
    return options.single({"character": [info["recipe"]]})


@contextmanager
def temporary(context):
    if context.mode != "OBJECT" or not context.window:
        raise ValueError("Use Object Mode with a working scene")
    original = context.scene
    ids = stage._ids()
    try:
        context.window.scene = bpy.data.scenes.new("Astra • Study")
        yield
    finally:
        context.window.scene = original
        added = [
            item for attr in stage.DATA for item in getattr(bpy.data, attr) if item.as_pointer() not in ids
        ]
        if added:
            bpy.data.batch_remove(added)


def inspect(context, row, pins, *, extra_angles=(), world=None):
    if world is None:
        world = World(context, Project(project(row)), paint=False)
    result = evaluate(world)
    checks = {k: v["status"] for k, v in result.items()}
    # Retain concrete evidence such as detached objects and occluders for failed checks.
    failures = {k: v for k, v in result.items() if v["status"] != "pass"}
    return dict(
        checks=checks,
        failures=failures,
        visibility=optics.visibility(world, row, size=768, extra=extra_angles),
        contours=contours.inspect(world, row, pins),
    )


def images(context, row, views, size, samples, folder):
    scene, info = stage.make(context, row["name"], samples=samples)
    scene.render.use_persistent_data = True
    camera = scene.camera
    hair = [obj for obj in scene.objects if obj.get("astra_piece", "").startswith("Hair.")]
    frames = {}
    for shot in views:
        for obj in hair:
            obj.hide_render = shot.startswith("bare")
        if row.get("art", {}).get("contact", 0):
            from .light import show_contact

            show_contact(scene, 0 if shot.startswith("bare") else row["art"]["contact"])
        frame = optics.aim(scene, camera, row, shot, size)
        context.view_layer.update()
        path = folder / (shot + ".png")
        scene.render.filepath = str(path)
        if (
            "FINISHED" not in bpy.ops.render.render(write_still=True, scene=scene.name)
            or not path.is_file()
        ):
            raise RuntimeError("Could not render " + shot)
        frames[shot] = dict(camera=frame, sha256=digest(path))
    return frames, info.get("correction")


def build_one(context, choice, folder, views, size, samples):
    folder.mkdir()
    recipe = choice["row"]
    dump(folder / "recipe.json", dict(character=[recipe]))
    dump(folder / "project.json", project(recipe))
    with temporary(context):
        # Short unique names coexist with a source character in the input blend.
        row = {**recipe, "name": "S" + uuid4().hex[:7]}
        with Changes(context) as txn:
            _, records = construct(context, txn, [row])
            txn.commit()
        assessment = inspect(context, row, records[0]["pins"], extra_angles=elevated(views))
        if assessment["failures"]:
            assessment["failures"] = json.loads(
                json.dumps(assessment["failures"], allow_nan=False).replace(
                    row["name"] + ".", recipe["name"] + "."
                )
            )
        frames, correction = images(context, row, views, size, samples, folder)
    dump(folder / "inspection.json", assessment)
    passed = bool(assessment["checks"]) and set(assessment["checks"].values()) == {"pass"}
    hashes = {k: digest(folder / (k + ".json")) for k in ("recipe", "project", "inspection")}
    return dict(
        id=choice["id"],
        direction=choice["direction"],
        patch=choice["patch"],
        passed=passed,
        recipe_id=fingerprint(recipe),
        files=hashes,
        frames=frames,
        correction=correction,
    )


def create(
    context, row, out, *, part, plan=None, strength=1, views=None, size=384, samples=6, direction="both"
):
    from .guide import write_guide
    from .viewer import compare

    integer(size, 128, 1536, "size")
    integer(samples, 1, 128, "samples")
    views = views or options.default_views(row, part)
    if not 1 <= len(views) <= 24 or len(set(views)) != len(views) or not set(views) <= set(SHOTS):
        raise ValueError("Choose distinct shots from " + ", ".join(SHOTS))
    if part not in options.PARTS:
        raise ValueError("Choose a studio part")
    if plan is not None and (direction != "both" or strength != 1):
        raise ValueError("An explicit plan replaces the preset strength and direction")
    if direction == "base":
        choices = [dict(id="base", row=row, patch={}, direction=0)]
    else:
        choices = options.choices(
            row, part, plan, strength, {"both": (1, -1), "plus": (1,), "minus": (-1,)}[direction]
        )
    with fresh(out) as folder:
        items = []
        for choice in choices:
            items.append(build_one(context, choice, folder / choice["id"], views, size, samples))
        study = dict(
            format="astra-studio-1",
            part=part,
            source=fingerprint(row),
            strength=strength,
            size=size,
            samples=samples,
            views=views,
            candidates=items,
            preset=plan is None,
            blender=bpy.app.version_string,
        )
        study["id"] = fingerprint(study)
        dump(folder / "studio.json", study)
        write_guide(folder, study)
        compare(folder, study)
    return dict(
        review=str(out / "index.html"),
        guide=str(out / "next.md"),
        study=str(out / "studio.json"),
        id=study["id"],
        checks={item["id"]: item["passed"] for item in items},
    )


def run(context, args, out):
    if bool(args.recipe) == bool(args.blend):
        raise ValueError("Choose a .blend or a --recipe")
    row = options.single(read(args.recipe)) if args.recipe else source(context, args.name)
    return create(
        context,
        row,
        out,
        part=args.part,
        plan=read(args.plan) if args.plan else None,
        strength=args.strength,
        views=args.views,
        size=args.size,
        samples=args.samples,
        direction=args.direction,
    )
