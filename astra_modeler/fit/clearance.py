# SPDX-License-Identifier: GPL-3.0-or-later
"""Artist-selected hair clearance from geometry. Never infer a reference drawing from a render."""

import os
import re
from copy import deepcopy
from uuid import uuid4

import numpy as np

from ..character.construct import construct
from ..character.templates import project
from ..motion import Changes
from ..observe import dump
from ..projection import Camera, Geometry, World
from ..spec import Project, fingerprint
from ..studio import options, session
from . import progress, turn
from .backend import Backend, Native
from .measure import measure
from .proposal import IRISES
from .scope import FRINGE
from .shape import Probe, partial

# Search one smooth local Y translation per lock. Roots and drawn X/Z knots stay fixed.
OFFSETS = (0.0,) + tuple(sign * i / 100 for i in range(1, 11) for sign in (1, -1))
TEMPLES = ("Lapel", "Wave", "Silk", "Feather", "Cheek", "CheekTip")
GUARDS = (
    (-82, 12),
    (82, 12),
    (-72, -16),
    (72, -16),
    (-51, 24),
    (51, 24),
    (-21, -12),
    (21, -12),
    (-90, 0),
    (90, 0),
)


def selection(row, locks):
    names = [k.removeprefix("Hair.") for k in locks]
    if not 1 <= len(names) <= 8 or len(names) != len(set(names)):
        raise ValueError("Choose one to eight distinct hair locks for eye clearance")
    sides, strands = set(), set()
    for key in names:
        side, _, name = key.partition(".")
        if key in FRINGE:
            continue
        if side in ("L", "R") and name in TEMPLES:
            sides.add(side)
            continue
        custom = re.fullmatch(r"Custom([0-9]{2})\.Strand", key)
        if custom and 1 <= int(custom[1]) <= len(row.get("hair", {}).get("guides", [])):
            strands.add(int(custom[1]) - 1)
            continue
        raise ValueError("Choose a fringe lock, a temple lock or a custom hair strand")
    return names, sides, strands


def offset(row, lock, change):
    old = row.get("hair", {}).get("locks", {}).get(lock, {})
    result = {}
    for k, weight in (("tip", 1), ("bend", 0.65)):
        values = list(old.get(k, [0, 0, 0]))
        values[1] = round(values[1] + change * weight, 6)
        if np.linalg.norm(values) > 0.32:
            return None
        result[k] = values
    return result


def eyes(world, row, angles, moving):
    """Cache the exact face depth and everything that the artist chose to keep still."""
    prefix = row["name"] + "."
    face = world.group(n for n in world.names if n.startswith(prefix + "Face."))
    fixed = [n for n in world.names if n not in moving and not n.startswith(prefix + "Face.")]
    body = world.group(fixed) if fixed else None
    base = turn.local_basis(row)
    windows = []
    unit = row.get("scale", 1)
    for yaw, pitch in angles:
        for key in IRISES:
            iris = prefix + key
            pts = world.surface(iris).points
            center = pts.mean(axis=0)
            cam = Camera(
                turn.camera_view(yaw, pitch, base), center, 465 / unit, 112, 112, world.distance(center)
            )
            rect = cam.rect(pts)
            tri, depth = cam.rays(face.tree, rect)
            visible = (tri >= 0) & (face.owners(tri) == face.names.index(iris))
            if visible.sum() < 24:
                continue
            clear = visible.copy()
            if body:
                _, d = cam.rays(body.tree, rect)
                clear &= d >= depth
            windows.append((cam, visible, clear, depth, rect, (yaw, pitch)))
    return windows


def propose(world, row, locks, angles, backend):
    names, sides, strands = selection(row, locks)
    prefix = row["name"] + "."
    moving = {}
    for name in names:
        key = "Hair." + name
        if prefix + key not in world.all:
            raise ValueError("A selected hair lock is missing from this character")
        moving[name] = [prefix + k for k in (key, key + "Fork") if prefix + k in world.all]
    # Sample both arcs between the requested poses and the front. Penalize new
    # occlusions here. The separate GUARDS set never drives the numerical search.
    study_angles = list(angles)
    for side in (-1, 1):
        limit = max((side * y for y, _ in angles if side * y >= 30), default=0)
        if limit:
            for t, p in ((0.64, 0), (0.77, 18), (0.89, -9), (0.96, 9)):
                look = (side * limit * t, p)
                if look not in study_angles and look not in GUARDS:
                    study_angles.append(look)
    windows = eyes(world, row, study_angles, {n for group in moving.values() for n in group})
    if not windows:
        return {}, {}
    offsets = np.broadcast_to(np.asarray(OFFSETS), (len(names), len(OFFSETS)))
    allowed = np.ones_like(offsets, dtype=bool)
    arrays = dict(offsets=offsets, allowed=allowed)
    for i, (_, iris, clear, _, _, _) in enumerate(windows):
        arrays[f"iris{i}"] = iris
        arrays[f"clear{i}"] = clear
        arrays[f"cover{i}"] = np.zeros((*allowed.shape, *iris.shape), dtype=bool)
    for j, step in enumerate(OFFSETS):
        progress.publish(0.1 + 0.33 * j / len(OFFSETS), f"Checking hair depth {j + 1}/{len(OFFSETS)}")
        sample = deepcopy(row)
        edits = sample.setdefault("hair", {}).setdefault("locks", {})
        for k, name in enumerate(names):
            if step:
                patch = offset(row, name, step)
                if not patch:
                    allowed[k, j] = False
                    continue
                edits.setdefault(name, {}).update(patch)
        try:
            probes = partial(sample, False, sides=sides, strands=strands)
        except ValueError:
            if not j:
                raise
            allowed[:, j] = False
            continue
        for k, name in enumerate(names):
            pieces = []
            for obj in moving[name]:
                label = obj.removeprefix(prefix)
                mesh = world.surface(obj)
                part = probes.get(label)
                if part is None or mesh.points.shape != part.points.shape:
                    raise ValueError("A hair probe changed the topology")
                if not j and not np.allclose(mesh.points, part.points, atol=1e-5, rtol=1e-6):
                    raise ValueError("The measured hair no longer matches the generated geometry")
                pieces.append(Probe(label, part.points, mesh.tris))
            lock = Geometry(pieces)
            for i, (cam, iris, _, depth, rect, _) in enumerate(windows):
                _, d = cam.rays(lock.tree, rect)
                arrays[f"cover{i}"][k, j] = iris & (d < depth)
    found = backend.clearance([window[-1] in angles for window in windows], arrays)
    patch = {}
    for k, j in enumerate(found["probes"]):
        if not 0 <= j < len(OFFSETS) or not allowed[k, j]:
            raise ValueError("Invalid clearance response")
        if j:
            patch[names[k]] = offset(row, names[k], OFFSETS[j])
    return patch, dict(zip(names, found["baseline"]))


def frontal_hair(world, row):
    center, axes, span = turn.framing(row, "head", None, None)
    cam = Camera(turn.camera_view(0, 0, axes), center, 512 / span, 512, 512, world.distance(center))
    geom = world.scene
    tri, _ = cam.rays(geom.tree)
    flags = np.array([n.startswith(row["name"] + ".Hair.") for n in geom.names])
    return (tri >= 0) & flags[geom.owners(tri)]


def compare(before, after, views, hair, result, rig_ok):
    """The user goal concerns the displayed arc only. Interleaved and elevated views only veto."""
    issues = []
    if set(after["checks"].values()) != {"pass"}:
        issues.append("checks_failed")
    if not rig_ok:
        issues.append("rig_changed")
    stats = measure(
        hair,
        result,
        np.ones_like(hair),
        dict(roi=[0, 0], goal="contour", min_pixels=24, tolerance=1),
        Native,
    )
    if stats["iou"] is None or stats["iou"] < 0.985 or stats["contour_px"] > 0.5:
        issues.append("front_changed")
    out = {}
    actual = {(v["yaw"], v.get("pitch", 0), v["side"]): v for v in after["visibility"]}
    for v in before["visibility"]:
        if v["bare"] < 24:
            continue
        a = v["yaw"], v.get("pitch", 0)
        target = actual.get((*a, v["side"]))
        if not target or target["bare"] < 24:
            issues.append("visibility_missing")
            continue
        gain = target["ratio"] - v["ratio"]
        if gain < -0.025 - 1e-6:
            issues.append("visibility_loss")
        if a in views and v["ratio"] < 0.75:
            out[(*a, v["side"])] = gain
    if not out or max(out.values()) < 0.05 - 1e-6 or sum(out.values()) <= 0:
        issues.append("no_gain")
    return dict(
        reasons=sorted(set(issues)),
        front_iou=stats["iou"],
        front_contour=stats["contour_px"],
        views=after["visibility"],
        checks=after["checks"],
        rig_ok=rig_ok,
    )


def construct_model(context, recipe, angles):
    """Build all geometry before making a decision, just as Studio does."""
    rig = {}

    def inspect(frame, spec):
        if spec.get("part") == "figure":
            from ..surface.skeleton import Skeleton

            skeleton = Skeleton(frame, spec)
            rig.update({k: b["parent"] for k, b in skeleton.bones.items()})

    row = {**recipe, "name": "T" + uuid4().hex[:7]}
    with Changes(context) as txn:
        _, records = construct(context, txn, [row], inspect_layout=inspect)
        txn.commit()
    world = World(context, Project(project(row)), paint=True)
    result = session.inspect(context, row, records[0]["pins"], extra_angles=angles, world=world)
    return world, row, result, rig


def study(context, row, args, out):
    if row.get("part") == "face":
        raise ValueError("Choose a character with hair")
    views = [
        (yaw, args.pitch) for yaw in turn.directions(args.preset, args.yaws, args.size) if abs(yaw) <= 90
    ]
    if not any(abs(yaw) >= 30 for yaw, _ in views) or abs(args.pitch) > 35 or args.region != "head":
        raise ValueError(
            "Eye clearance needs a head view 30 to 90 degrees from front with elevation up to 35 degrees"
        )
    chosen, _, _ = selection(row, args.clearance)
    backend = Backend("opencv", os.environ.get("ASTRA_FIT_PYTHON"))
    default = {(-60, 0), (-45, 0), (-35, 0), (-28, 0), (0, 0), (28, 0), (35, 0), (45, 0), (60, 0)}
    angles = sorted(set(views).union(GUARDS) - default)
    report = dict(locks=chosen, trial_angles=views, attempts=[], stop="no_blockage", backend=backend.info)

    def option(folder, original, base, hair, rig):
        if set(base["checks"].values()) != {"pass"}:
            report["stop"] = "base_blocked"
            return
        patch, support = propose(world, original, chosen, views, backend)
        report["support"] = support
        if not patch:
            return
        report["stop"] = "no_eligible_step"
        for i, amount in enumerate((1, 0.5, 0.25)):
            progress.publish(0.48 + 0.09 * i, "Checking the complete hairstyle")
            locks = {
                key: offset(
                    row,
                    key,
                    (
                        edit["tip"][1]
                        - row.get("hair", {}).get("locks", {}).get(key, {}).get("tip", [0, 0, 0])[1]
                    )
                    * amount,
                )
                for key, edit in patch.items()
            }
            if any(v is None for v in locks.values()):
                continue
            change = {"hair": {"locks": locks}}
            candidate = options.proposed(row, "hair", change)
            with session.temporary(context):
                trial, spec, after, test_rig = construct_model(context, candidate, angles)
                info = compare(base, after, views, hair, frontal_hair(trial, spec), rig == test_rig)
                report["attempts"].append(dict(patch=change, **info))
                if info["reasons"]:
                    continue
                report["stop"] = "proposal"
                with progress.interval(0.74, 0.96, "Drawing the alternative"):
                    trial_info = turn.export(trial, candidate, folder / "option", args, prefix=spec["name"])
                report["option"] = trial_info["id"]
                return

    with session.temporary(context):
        progress.publish(0.02, "Checking the source hairstyle")
        world, source, base, rig = construct_model(context, row, angles)
        report.update(source=fingerprint(row), checks=base["checks"], views=base["visibility"])

        def assess(folder):
            option(folder, source, base, frontal_hair(world, source), rig)
            report["id"] = fingerprint(report)
            dump(folder / "clearance.json", report)
            if report["stop"] == "proposal":
                plan = dict(
                    format="astra-clearance-plan-1",
                    source=report["source"],
                    part="hair",
                    report=report["id"],
                    candidates=[dict(id="clear", patch=report["attempts"][-1]["patch"])],
                )
                plan["id"] = fingerprint(plan)
                options.choices(row, "hair", plan)
                dump(folder / "plan.json", plan)
            return report

        return turn.export(world, row, out, args, prefix=source["name"], assess=assess)
