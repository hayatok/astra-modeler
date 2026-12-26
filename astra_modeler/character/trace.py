# SPDX-License-Identifier: GPL-3.0-or-later
"""Export local landmark boards. Observe the proposed shapes only inside a rollback."""

import base64
import json
from pathlib import Path

import numpy as np

from ..diagnostics import evaluate
from ..images import png
from ..motion import Changes, execute
from ..observe import dump, fresh
from ..projection import Camera, World
from ..registration import calibrate, crop_slice, image_data
from ..spec import Project, digest, fingerprint, number, read
from . import advice, drawing, templates
from .construct import protected_part, read_character, require_pristine


def references(world, ids):
    project = world.project
    refs = {}
    count = 0
    for ref in project.refs:
        name = ref["id"]
        if ids and name not in ids:
            continue
        if ref.get("trust") == "generated" or not project.measurable(ref):
            continue
        if not ref.get("anchors") and "scale" not in ref:
            continue
        path = project.asset(ref)
        if ref.get("fit") == "bounds":
            continue
        rgb = image_data(path)[0]
        region = rgb[crop_slice(ref, rgb.shape[1::-1])]
        count += region.shape[0] * region.shape[1]
        if count > 16000000 or len(refs) >= 12:
            raise ValueError("Select at most 12 views, 16 MP in total, with --ids")
        cam, info = calibrate(world, ref, region[:, :, 0], None)
        refs[name] = (cam, region.copy(), dict(sha256=digest(path), crop=ref.get("crop"), **info))
    if not refs or (ids and set(ids) != set(refs)):
        raise ValueError(
            "Select accepted original or approved measurement views with a fixed camera or anchors. Generated hints are excluded."
        )
    return refs


def check_owners(context, root, data, pins):
    name = data["recipe"]["name"]
    context.view_layer.update()
    for key in sorted(set(data["owners"][k] for k in pins)):
        require_pristine(protected_part(context, root, name, name + "." + key))


def visible(row, points):
    return {
        k: v
        for k, v in points.items()
        if drawing.group(k) and (row.get("part") == "figure" or not k.endswith(".Wrist"))
    }


def inspect_frames(before, after, row, marks):
    parts = sorted({drawing.group(k) for points in marks.values() for k in points})
    frames = []
    for key in parts:
        face = key == "face"
        focus = row["name"] + "." + ("Face" if face else key) + ".*"
        points = np.vstack([world.group(world.resolve(focus)).points.copy() for world in (before, after)])
        span = np.linalg.norm(np.ptp(points, axis=0)) * (0.87 if face else 1.19)
        for view in (
            ["front", dict(yaw=-32, pitch=3)]
            if face
            else ["front", dict(yaw=73 if key.endswith("L") else -73, pitch=-12)]
        ):
            cam = Camera.fit(
                points,
                view,
                size=368,
                span=max(span, 1.15 * max(np.ptp(points, axis=0))),
                distance=max(10.0, 24 * row.get("scale", 1)),
            )
            frames.append(dict(**cam.record(), focus=focus))
    return frames


def board(folder, report, refs, guide):
    backgrounds = {}
    for name, (_, image, _) in refs.items():
        path = folder / (name + "-reference.png")
        png(path, image)
        backgrounds[name] = base64.b64encode(path.read_bytes()).decode("ascii")
    payload = dict(**report, images=backgrounds, guide=guide)
    if "advice" in report:
        # Only include the local render and briefing text. Keep source paths
        # and project data in the agent's request manifest.
        asks = {}
        for item in read(folder / "requests.json")["reference_requests"]:
            asks[item["part"]] = dict(
                id=item["id"],
                yaw=item["yaw"],
                pitch=item["pitch"],
                prompt=item["suggested_prompt"],
                guide=base64.b64encode((folder / item["guide"]).read_bytes()).decode("ascii"),
            )
        payload["asks"] = asks
    # User text is embedded as inert data. Never inject names as markup or executable JS.
    data = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    source = Path(__file__).with_name("board.html").read_text(encoding="utf8")
    (folder / "board.html").write_text(source.replace("__ASTRA_BOARD__", data), encoding="utf8")


def run(context, args, project, out):
    if getattr(args, "suggest_views", False) and not args.guide:
        raise ValueError("Use --suggest-views with a marked guide (--guide)")
    with fresh(out) as folder:
        return _run(context, args, project, out, folder)


def _run(context, args, project, out, folder):
    root, data = read_character(context, args.name)
    row = data["recipe"]
    pins = visible(row, data["pins"])
    if not pins:
        raise ValueError("Select a character with a face or hands")
    check_owners(context, root, data, pins)
    before = World(context, project, paint=False)
    refs = references(before, args.ids)
    cameras = {key: v[0] for key, v in refs.items()}
    # Distance is a clipping safeguard. It does not affect this orthographic projection.
    stamp = fingerprint(
        dict(
            recipe=row,
            pins=pins,
            views={
                k: dict(
                    source=info,
                    calibration={key: v for key, v in cam.record().items() if key != "distance"},
                )
                for k, (cam, _, info) in refs.items()
            },
        )
    )
    guide = read(args.guide) if args.guide else dict(marks={})
    if "stamp" in guide and guide["stamp"] != stamp:
        raise ValueError("The board belongs to another recipe, image set or camera. Export a new board.")
    guide["stamp"] = stamp
    report = dict(name=args.name, stamp=stamp, views={}, part=row.get("part", "head"), proposed=False)
    end, recipe, variants, checks = pins, None, None, None
    if args.guide:
        recipe, steps = drawing.propose(row, guide, cameras, pins)
        report["accepted_steps"] = steps

    def assess(active):
        tolerances = {
            ref["id"]: number(ref.get("tolerance", 4), 0, 200, "tolerance")
            for ref in project.refs
            if ref["id"] in cameras
        }
        report["errors"] = drawing.errors(guide, cameras, pins, end, tolerances)
        if getattr(args, "suggest_views", False):
            report["advice"] = advice.plan(
                World(context, project), cameras, active, end, report["errors"], folder
            )

    if recipe:
        # Cache source points before Blender replaces mesh data, including material and object IDs.
        for group in {drawing.group(k) for pins_in_view in guide["marks"].values() for k in pins_in_view}:
            pattern = args.name + "." + ("Face" if group == "face" else group) + ".*"
            before.group(before.resolve(pattern))
        with Changes(context) as txn:
            receipt = execute(context, txn, Project(), recipe, out.parent)["character"][0]
            end = visible(receipt["recipe"], receipt["pins"])
            after = World(context, paint=False)
            frames = inspect_frames(before, after, row, guide["marks"])
            checks = templates.project(receipt["recipe"])
            report.update(
                proposed=True,
                updated=receipt["updated"],
                proposed_checks=evaluate(World(context, Project(checks), paint=False)),
            )
            variants = dict(frames=frames, variants=[dict(id="traced", **recipe)])
            assess(receipt["recipe"])
    elif args.guide:
        assess(row)
    for key, (cam, _, info) in refs.items():
        report["views"][key] = dict(
            camera=cam.record(),
            source=info,
            before={k: cam.project(p).tolist() for k, p in pins.items()},
            after={k: cam.project(p).tolist() for k, p in end.items()},
        )
    dump(folder / "trace.json", report)
    dump(folder / "guide.json", guide)
    board(folder, report, refs, guide)
    if recipe:
        dump(folder / "variants.json", variants)
        dump(folder / "recipe.json", recipe)
        dump(folder / "project.json", checks)
    result = dict(board=str(out / "board.html"), report=str(out / "trace.json"), proposed=bool(recipe))
    if "advice" in report:
        result.update(queue=str(out / "requests.json"), advice=report["advice"])
    if recipe:
        result.update(
            variants=str(out / "variants.json"),
            checks={k: v["status"] for k, v in report["proposed_checks"].items()},
        )
    if "errors" in report:
        result.update(
            {k: report["errors"][k] for k in ("before_rms_px", "after_rms_px", "worsened", "conflicts")}
        )
        result["depth_ambiguous"] = [
            k for k, v in report["errors"]["geometry"].items() if v != "multi_view"
        ]
    return result
