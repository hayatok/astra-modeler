# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-part review with shared angular framing and explicit foreground causes."""

import numpy as np

from .diagnostics import evaluate, mesh_health, visibility
from .images import png
from .observe import dump
from .panels import board, fit_rgb
from .projection import Camera, angles, basis
from .requests import analyze
from .spec import integer, keys, number, unique


def review_rules(world, focus=None):
    rules = world.project.data["review"]
    if focus:
        rules = [dict(id="focus", objects=focus)]
    if not rules:
        rules = [
            dict(id=k, objects="@" + k)
            for k in list(world.project.parts)[:12]
            if world.resolve("@" + k, allow_empty=True)
        ]
    if not rules:
        rules = [dict(id="model")]
    if len(rules) > 32:
        raise ValueError("Use at most 32 review entries per run")
    unique(rules)
    return rules


def view_label(view):
    if isinstance(view, str):
        return view
    yaw, pitch, roll = angles(view)
    return f"{yaw:g}/{pitch:g}" + (f"/{roll:g}" if roll else "")


def locked_cameras(points, views, size, padding, distance):
    center = (points.max(0) + points.min(0)) * 0.5
    span = 2 * padding * max(float(np.max(np.abs((points - center) @ basis(v)[:2].T))) for v in views)
    return [Camera.fit(points, v, size, padding, distance, center, span) for v in views]


def inspect(world, folder, *, focus=None, size=256, include_requests=True):
    rules = review_rules(world, focus)
    checks = evaluate(world, out=folder)
    records = {}
    posters = []
    for rule in rules:
        keys(
            rule,
            ("id", "objects", "views", "size", "padding", "modes", "minimum", "label"),
            ("id",),
            "review",
        )
        key = rule["id"]
        names = world.resolve(rule.get("objects"))
        obj = world.group(names)
        views = rule.get("views", ["front", "iso", "right", "rear"])
        modes = rule.get("modes", ["assembly", "isolate", "clay", "visibility"])
        if (
            not isinstance(modes, list)
            or not modes
            or len(set(modes)) != len(modes)
            or set(modes) - {"assembly", "isolate", "clay", "visibility", "normals", "highlight"}
        ):
            raise ValueError("Choose unique inspection modes")
        if not isinstance(views, list) or not 1 <= len(views) <= 10:
            raise ValueError("Use one to ten review angles")
        n = integer(rule.get("size", size), 96, 768, "part review size")
        padding = number(rule.get("padding", 1.22), 1.0, 6.0, "padding")
        frames = locked_cameras(obj.points, views, n, padding, world.span * 2)
        threshold = number(rule.get("minimum", 0.2), 0, 1, "review visibility")
        report = dict(
            label=rule.get("label", world.project.parts.get(key, {}).get("label", key)),
            objects=names,
            health=mesh_health(world, names),
            views=[],
            notes=[],
        )
        tiles = []
        group_folder = folder / key
        group_folder.mkdir()
        for i, (view, camera) in enumerate(zip(views, frames)):
            info, mask = visibility(world, names, camera, heat=True, layers=False)
            if not info["projected"]:
                report["notes"].append(dict(view=i, reason="no projected surface"))
            elif info["fraction"] < threshold:
                report["notes"].append(
                    dict(view=i, reason="low visibility", blockers=info["occluders"][:4])
                )
            info["images"] = {}
            for mode in modes:
                if mode == "assembly":
                    img = world.scene.render(camera)[0]
                elif mode == "highlight":
                    img = world.scene.render(camera, highlight=names)[0]
                elif mode == "visibility":
                    img = mask
                else:
                    style = {"clay": "clay", "isolate": "paint", "normals": "normal"}[mode]
                    img = obj.render(camera, style=style)[0]
                name = f"v{i + 1}-{mode}.png"
                png(group_folder / name, img)
                info["images"][mode] = key + "/" + name
                title = view_label(view) + " / " + mode
                if mode == "visibility" and info["fraction"] is not None:
                    title = view_label(view) + f" / {100 * info['fraction']:.1f} visible"
                tiles.append((title, fit_rgb(img, min(n, 384), min(n, 384))))
                if i == 0 and mode == modes[0]:
                    posters.append((key, fit_rgb(img, 256, 256)))
            report["views"].append(info)
        png(group_folder / "review.png", board(tiles, len(modes), min(n, 384)))
        report["sheet"] = key + "/review.png"
        records[key] = report
    png(folder / "index.png", board(posters, 3, 256))
    summary = dict(
        parts=records,
        checks=checks,
        skipped=world.skipped,
        note="Orange pixels are blocked. Clay and approximate vertex colors do not include lights or textures.",
    )
    if (
        include_requests
        and world.project.refs
        and any(
            world.project.status(r) == "accepted" and r.get("trust") != "generated"
            for r in world.project.refs
        )
    ):
        plan = analyze(world.project, world, out=folder)
        summary["reference_requests"] = plan["reference_requests"]
        summary["coverage"] = plan["coverage"]
    elif include_requests and world.project.refs:
        summary["request_note"] = "No accepted primary image available. Add an original for new requests."
    dump(folder / "review.json", summary)
    return summary
