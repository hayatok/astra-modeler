# SPDX-License-Identifier: GPL-3.0-or-later
"""Editable briefs. All controls use local coordinates; generated checks use world units."""

from fnmatch import fnmatchcase
from pathlib import Path

import numpy as np

from ..observe import dump, fresh
from ..spec import Project
from .advice import configure
from .construct import COMPONENTS, collection_name, read_character
from .geometry import rotation
from .pose import symmetry
from .pose import views as eye_views
from .profiles import filters


def recipe(name="Character", part="figure", style="courier", quality="studio", origin=(0, 0, 0), scale=1):
    collection_name(name)
    row = dict(name=name, part=part, style=style, quality=quality, origin=list(origin), scale=scale)
    if part not in COMPONENTS:
        raise ValueError("Unknown assembly type")
    fields = COMPONENTS[part]
    if "face" in fields:
        row["face"] = dict(
            eyes=1.0, spacing=1.0, jaw=1.0, openness=1.0, gaze=[0.0, 0.0], brow=0.0, smile=0.72
        )
    if "hair" in fields:
        row["hair"] = dict(style="long", wave=1.0, part=0.0, bangs=1.0, sweep=0.0, tuft=False, stars=False)
    if part == "lock":
        row["lock"] = dict(
            path=[
                [0, 0, 0, 0.06],
                [0.075, -0.111, -0.302, 0.115],
                [-0.061, -0.182, -0.567, 0.072],
                [0.006, -0.146, -0.751, 0.044],
                [0.169, -0.084, -0.807, 0],
            ],
            grooves=5,
            twist=[0, 12, 3, -25, -35],
        )
    if part == "hand":
        row["hand"] = dict(side="L", pose="relaxed", spread=0.72, nails=True)
    if "hands" in fields:
        row["hands"] = dict(pose="relaxed", spread=0.72, nails=True)
    if "skirt" in fields:
        row["skirt"] = dict(style="knife", folds=15, length=2.75, hem=1.396, clearance=0.053, trim=True)
    if "sleeve" in fields:
        row["sleeve"] = dict(style="bishop", puff=1.0, gathers=9, twist=12)
    if "outfit" in fields:
        row["outfit"] = dict(bow=True, bow_scale=1.0, drape=True, hair_gap=0.026)
    return row


def project(row):
    """Build checks in the local coordinate system, expressed in world coordinates."""
    name = row["name"]
    kind = row.get("part", "head")
    fields = COMPONENTS[kind]
    origin = row.get("origin", [0, 0, 0])
    scale = row.get("scale", 1)
    parts = {}
    checks = []

    def part(key, label, expr, isolated=False):
        parts[key] = dict(label=label, objects=name + "." + expr, coverage=isolated, isolate=isolated)

    def check(key, test, **kw):
        checks.append(dict(id=key, kind=test, **kw))

    def bilateral(key, target, count):
        check(key, "pairs", target=target, count=count, **symmetry(row, head=key != "nail_count"))

    part("model", "全パーツ", "*")
    check("surface", "self", target="@model", limit=100000)
    check("assembly", "assembly", target="@model", count=2 if kind == "hands" else 1)
    if "face" in fields:
        part("face", "顔と耳", "Face.*", True)
        part("iris", "虹彩", "Face.*.Eye.Iris")
        part("eyes", "目元", "Face.*.Eye.*", True)
        bilateral("iris_pair", "@iris", 1)
        for side in ("L", "R"):
            check(
                "eye_" + side,
                "angles",
                target=name + ".Face." + side + ".Eye.Iris",
                views=eye_views(row),
                size=156,
                minimum=0.52,
                floor=0.25,
            )
        if row.get("face", {}).get("earrings", True):
            part("earrings", "耳飾り", "Face.*.Ear.Drop.*", True)
            bilateral("gems", name + ".Face.*.Ear.Drop.Jewel", 1)
    if "hair" in fields:
        part("hair", "髪", "Hair.*", True)
        part("tendrils", "顔周りの巻き毛", "Hair.*.Tendril")
        bilateral("locks", "@tendrils", 1)
    if "hand" in fields or "hands" in fields:
        part("hands", "手と爪", "Hand.*", True)
        part("skin", "手のひらと指", "Hand.*.Skin")
        options = row.get("hands", row.get("hand", {}))
        sides = ["L", "R"] if "hands" in fields else [options.get("side", "L")]
        sides = [s for s in sides if options.get(s, {}).get("nails", options.get("nails", True))]
        if sides:
            part("nails", "爪", "Hand.*.Nail.*")
            if len(sides) == 2:
                bilateral("nail_count", "@nails", 5)
            for s in sides:
                check(
                    "nails_" + s,
                    "mounts",
                    target=name + ".Hand." + s + ".Nail.*",
                    count=5,
                    supports=name + ".Hand." + s + ".Skin",
                )
    if "sleeve" in fields:
        part("sleeves", "袖とカフス", "Sleeve.*", True)
    if "skirt" in fields:
        part("skirt", "スカート", "Skirt.*", True)
        skirt = row.get("skirt", {})
        if skirt.get("lining", True):
            inside = name + ".Skirt.Lining"
            outside = name + ".Skirt.Shell"
            check("lining", "apart", a=inside, b=outside)
            if kind == "figure" and any(
                p.get("scan_id") and p.get("match") == "Tights.*" for p in row.get("profiles", [])
            ):
                check("underlayer", "apart", a=[inside, outside], b=name + ".Tights.*")
            z0 = 6.765 if kind == "figure" else 0
            heights = z0 - skirt.get("length", 2.75) * np.array(
                [0.09, 0.18, 0.30, 0.47, 0.58, 0.71, 0.805, 0.92]
            )
            samples = np.column_stack([np.zeros((len(heights), 2)), heights])
            for patterns, field, _ in filters(row.get("profiles", [])):
                if any(fnmatchcase("Skirt.Shell", pat) for pat in patterns):
                    samples = field(samples)
            orient = rotation(row.get("rotate", [0, 0, 0]))
            normal = orient[:, 2].copy()
            normal /= np.linalg.norm(normal)
            stations = origin + scale * samples @ orient.T
            check(
                "order",
                "layers",
                inner=inside,
                outer=outside,
                origin=stations.mean(axis=0).tolist(),
                normal=normal.tolist(),
                levels=(stations @ normal).tolist(),
                minimum=0.018 * scale,
                rays=240,
            )
    if "outfit" in fields:
        from .drape import selectors

        check("hair_clear", "apart", a="@hair", b=selectors(row), limit=30000)
        part("jacket", "ジャケット", "Jacket.*")
        if row.get("outfit", {}).get("bow", True):
            part("ribbon", "リボンと留め具", "Ribbon.*", True)
    if kind == "figure":
        part("boots", "ブーツ", "Boot.*", True)
        if row.get("outfit", {}).get("bag", True):
            part("bag", "ポーチ", "Bag.*", True)
    configure(row, parts)
    data = dict(format="astra-project-1", subject=name, language="ja", parts=parts, checks=checks)
    Project(data)
    return data


def variants(row):
    """Two edit candidates. This is a starting point for comparison, not an automatic decision."""
    kind = row.get("part", "head")
    fields = COMPONENTS[kind]
    focus, views, padding = "@model", ["front", "iso"], 1.6
    turn = {"yaw": -29, "pitch": 4}
    if "face" in fields:
        focus = "@face"
        views = ["front", turn]
        padding = 1.79
        opts = [
            ("calm", dict(face=dict(gaze=[0.26, -0.10], brow=0.35, openness=0.91, smile=0.14))),
            ("bright", dict(face=dict(gaze=[-0.30, 0.06], brow=-0.16, openness=1.055, smile=0.96))),
        ]
    elif "hair" in fields:
        opts = [
            ("part", dict(hair=dict(bangs=0.80, part=0.036))),
            ("wave", dict(hair=dict(wave=1.20, sweep=0.032))),
        ]
    elif "lock" in fields:
        opts = [
            ("fine", dict(lock=dict(grooves=9, depth=0.37))),
            ("soft", dict(lock=dict(grooves=3, depth=0.79))),
        ]
    elif "hand" in fields or "hands" in fields:
        from .hands import POSES

        key = "hand" if "hand" in fields else "hands"
        opts = [(pose, {key: dict(pose=pose, curl=POSES[pose])}) for pose in ("cup", "point")]
    elif kind == "sleeve":
        opts = [
            ("fitted", dict(sleeve=dict(style="fitted", gathers=5))),
            ("gathered", dict(sleeve=dict(puff=1.21, gathers=13))),
        ]
    else:
        opts = [
            ("box", dict(skirt=dict(style="box", pleat=0.091))),
            ("soft", dict(skirt=dict(style="soft", twist=-9, pleat=0.132))),
        ]
    choices = [dict(id=label, character=[dict(name=row["name"], update=True, **op)]) for label, op in opts]
    return dict(focus=focus, views=views, padding=padding, size=320, variants=choices)


def write_pack(row, out, pins=None, owners=None):
    with fresh(out) as folder:
        dump(folder / "recipe.json", dict(character=[row]))
        dump(folder / "project.json", project(row))
        dump(folder / "variants.json", variants(row))
        if pins:
            dump(
                folder / "pins.json",
                dict(
                    name=row["name"],
                    positions=pins,
                    owners={k: row["name"] + "." + v for k, v in (owners or {}).items()},
                    note="Construction positions before any manual, sculpt or transform steps. Verify on the current mesh.",
                ),
            )
    return {k: str(Path(out) / (k + ".json")) for k in ("recipe", "project", "variants")}


def run(context, args, out):
    if args.blend:
        if any(x is not None for x in (args.part, args.style, args.quality, args.scale, args.origin)):
            raise ValueError("A saved assembly supplies its own settings. Select it with --name.")
        _, data = read_character(context, args.name)
        return write_pack(data["recipe"], out, data["pins"], data.get("owners"))
    row = recipe(
        args.name,
        args.part or "figure",
        args.style or "courier",
        args.quality or "studio",
        args.origin or (0, 0, 0),
        1 if args.scale is None else args.scale,
    )
    if not 0.01 <= row["scale"] <= 100:
        raise ValueError("Choose a scale from .01 to 100")
    return write_pack(row, out)
