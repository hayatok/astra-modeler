# SPDX-License-Identifier: GPL-3.0-or-later
"""Small model-space edits. Only visible correspondences drive the controls."""

from copy import deepcopy

import numpy as np

from ..character.drawing import CONTROLS, face_fit, facial_points
from ..character.geometry import rotation
from ..character.pose import angles
from ..projection import Camera
from .measure import interior

IRISES = ("Face.L.Eye.Iris", "Face.R.Eye.Iris")


def lower(mask, valid):
    """Bottom transitions inside a valid region; ignore short holes and thin highlights."""
    edge = np.zeros_like(mask)
    edge[1:-2] = mask[:-3] & mask[1:-2] & ~mask[2:-1] & ~mask[3:] & valid[3:]
    return edge & interior(valid)


def fringe(row, guide, t, model, owners, names):
    """Match same-column lower outlines and estimate movement in local Z.

    Every view votes once per lock. Keep the original depth and abstain for grazing
    views, strong roll, missing ownership or scattered/ambiguous correspondences.
    """
    key = t["id"]
    cam = Camera(**guide.frames[t["ref"]]["camera"], distance=1)
    up = (rotation(row.get("rotate", [0, 0, 0])) @ rotation(angles(row)))[:, 2]
    scale = row.get("scale", 1) * cam.scale
    dx, dy = (cam.axes[:2] @ up) * cam.step * row.get("scale", 1)
    if abs(dy) < 0.65 * scale or abs(dx) > 0.4 * abs(dy):
        return {}
    valid = guide.valid[key]
    a = lower(guide.masks[key], valid)
    b = lower(model, valid)
    result = {}
    # One vote per column. Ignore a column with multiple visible edges of this lock.
    for lock in guide.locks:
        name = "Hair." + lock
        if name not in names:
            continue
        at = b & (owners == names.index(name))
        cols = np.flatnonzero(at.sum(axis=0) == 1)
        residuals = []
        for x in cols:
            y = at[:, x].argmax()
            offsets = np.flatnonzero(a[:, x]) - y
            offsets = offsets[abs(offsets) <= 0.16 * scale]
            if len(offsets) == 1 and valid[min(y, y + offsets[0]) : max(y, y + offsets[0]) + 1, x].all():
                residuals.append(float(offsets[0]))
        if len(residuals) < 4:
            continue
        median = np.median(residuals)
        mad = np.median(abs(np.array(residuals) - median))
        if mad <= max(2, 0.045 * scale):
            result[lock] = dict(
                columns=len(residuals), dy_px=float(median), mad_px=float(mad), dz=float(median / dy)
            )
    return result


def eye_step(row, guide, stats):
    # Preserve offsets between the visible and mathematical iris centers. The
    # proxy solver gets only the *shift*; actual meshes decide whether it worked.
    pairs = {}
    for t in guide.targets:
        if (
            t["role"] == "fit"
            and t["goal"] == "center"
            and len(t["match"]) == 1
            and t["match"][0] in IRISES
        ):
            name = t["match"][0]
            by_eye = pairs.setdefault(t["ref"], {})
            if name in by_eye:
                raise ValueError("Choose one fitting center per iris per view")
            by_eye[name] = stats[t["id"]]["delta_px"]
    points = facial_points(row, row.get("face", {}), angles(row))
    obs = []
    for view, eyes in pairs.items():
        if len(eyes) == 2:
            cam = Camera(**guide.frames[view]["camera"], distance=1)
            for name, delta in eyes.items():
                obs.append((name, cam, cam.project(points[name]) + np.array(delta)))
    if not obs:
        return {}, "need_paired_iris_centers"
    patch, improved = face_fit(row, obs, dict(adjust=guide.adjust, regularity=0.004))
    return (patch, None) if improved and patch else ({}, "no_eye_step")


def hair_step(row, guide, stats):
    updates = {}
    for lock in guide.locks:
        values = []
        for t in guide.targets:
            if t["role"] != "fit" or t["goal"] != "contour":
                continue
            ms = stats[t["id"]].get("fringe", {})
            if lock in ms:
                values.append(ms[lock]["dz"])
        if not values or (min(values) < -0.01 and max(values) > 0.01):
            continue
        u, v, w = row.get("hair", {}).get("locks", {}).get(lock, {}).get("tip", [0, 0, 0])
        dz = float(np.median(values))
        if abs(dz) > 0.0001:
            updates[lock] = dict(tip=[u, v, w + dz])
    if not updates:
        return {}, "no_consistent_fringe_step"
    return {"hair": {"locks": updates}}, None


def bounded(row, patch, fraction, *, lateral=False):
    """Do not change other face parameters, authored edges, forks or depth."""
    if "face" in patch:
        face = {}
        for name, desired in patch["face"].items():
            default = [0, 0] if name == "gaze" else CONTROLS[name][0]
            before = np.array(row.get("face", {}).get(name, default))
            limit = {"gaze": 0.18, "spacing": 0.04, "eye_height": 0.015}[name]
            updated = before + fraction * np.clip(np.array(desired) - before, -limit, limit)
            if not np.allclose(updated, before, rtol=0, atol=0.000001):
                face[name] = np.round(updated, 6).tolist()
        return {"face": face} if face else {}
    updates = {}
    for lock, edits in patch["hair"]["locks"].items():
        x, y, z = row.get("hair", {}).get("locks", {}).get(lock, {}).get("tip", [0, 0, 0])
        if lateral and x != edits["tip"][0]:
            # Constrain a two-axis proposal along its original line. Depth stays authored.
            original = np.array([x, z], float)
            move = np.array(edits["tip"])[[0, 2]] - original
            move *= fraction * min(1.0, 0.06 / max(1e-10, np.linalg.norm(move)))
            radius = np.sqrt(max(0.0, 0.32**2 - y * y))
            goal = original + move
            if np.linalg.norm(goal) > radius:
                unit = move / max(1e-10, np.linalg.norm(move))
                d = float(original @ unit)
                step = max(0.0, np.sqrt(max(0.0, d * d + radius * radius - original @ original)) - d - 2e-6)
                goal = original + unit * step
            dx, dz = np.round(goal, 6).tolist()
            if abs(dx - x) + abs(dz - z) > 1e-6 and dx**2 + y * y + dz**2 <= 0.32**2:
                updates[lock] = {"tip": [dx, y, dz]}
            continue
        bound = max(0.0, np.sqrt(max(0.0, 0.32**2 - x * x - y * y)) - 0.000001)
        desired = z + fraction * np.clip(edits["tip"][2] - z, -0.06, 0.06)
        tip = round(float(np.clip(desired, -bound, bound)), 6)
        if abs(tip - z) > 0.000001:
            updates[lock] = {"tip": [x, y, tip]}
    return {"hair": {"locks": updates}} if updates else {}


def combine(previous, change):
    """Return a cumulative Studio patch relative to the original recipe."""
    patch = deepcopy(previous)
    if "face" in change:
        patch.setdefault("face", {}).update(change["face"])
    if "hair" in change:
        patch.setdefault("hair", {}).setdefault("locks", {}).update(change["hair"]["locks"])
    return patch


def candidates(row, guide, item, iteration, *, quarter=False):
    if item["blocked"]:
        return [], "base_blocked"
    stepper = (
        eye_step if guide.part == "eyes" else flow_step if getattr(guide, "flow", False) else hair_step
    )
    patch, issue = stepper(row, guide, item["targets"])
    if issue:
        return [], issue
    choices = []
    amounts = (("quarter", 0.25),) if quarter else (("full", 1), ("half", 0.5))
    for label, amount in amounts:
        delta = bounded(row, patch, amount, lateral=stepper is flow_step)
        if delta:
            choices.append(dict(id=f"r{iteration}-{label}", patch=combine(item["patch"], delta)))
    return choices, None if choices else "at_control_limit"


def individual_steps(row, guide, item, iteration):
    """After a combined motion was vetoed, independently test two supported half steps.

    A camera can vote once per lock even if its crops overlap. This ordering
    does not affect eligibility. The geometry and every guard are checked again.
    """
    if not getattr(guide, "flow", False) or item["blocked"]:
        return []
    patch, issue = flow_step(row, guide, item["targets"])
    if issue:
        return []
    delta = bounded(row, patch, 0.5, lateral=True)
    locks = delta.get("hair", {}).get("locks", {})
    if len(locks) < 2:
        return []

    def support(key):
        votes = {}
        for t in guide.targets:
            if t["role"] != "fit" or t["goal"] != "contour":
                continue
            motion = item["targets"][t["id"]].get("flow", {}).get(key)
            if not motion:
                continue
            ref = t["ref"]
            ratio = motion.get("inliers", 1) / max(1, motion.get("tracks", 1))
            value = np.linalg.norm(motion["delta_px"]) * ratio / guide.frames[ref]["camera"]["scale"]
            votes[ref] = max(votes.get(ref, 0), value)
        return -sum(votes.values()), key

    return [
        dict(
            id=f"r{iteration}-{key}-half",
            patch=combine(item["patch"], {"hair": {"locks": {key: locks[key]}}}),
        )
        for key in sorted(locks, key=support)[:2]
    ]


def flow_step(row, guide, stats):
    """Fit the observed image axes in calibrated model space, keeping authored depth.

    Multiple overlapping masks do not get extra votes. A straight contour
    constrains only its normal. Never infer motion along an unobserved axis.
    """
    local = rotation(row.get("rotate", [0, 0, 0])) @ rotation(angles(row))
    directions = local[:, [0, 2]] * row.get("scale", 1)
    directions[:, 0] *= row.get("hair", {}).get("width", 1)
    updates = {}
    for key in guide.locks:
        by_view = {}
        for t in guide.targets:
            if t["role"] != "fit" or t["goal"] != "contour":
                continue
            motion = stats[t["id"]].get("flow", {}).get(key)
            if motion:
                by_view.setdefault(t["ref"], []).append(motion)
        system = []
        for ref, measurements in by_view.items():
            cam = Camera(**guide.frames[ref]["camera"], distance=1)
            jac = (cam.axes[:2] @ directions) * cam.step[:, None]
            # Normalize the sum of squared residuals per camera.
            weight = 1.0 / (cam.scale * np.sqrt(len(measurements)))
            for motion in measurements:
                axes = np.atleast_2d(motion.get("axis", np.eye(2)))
                system.append((axes @ jac, axes @ motion["delta_px"], weight))
        if not system or max(np.linalg.norm(obs) for _, obs, _ in system) < 0.45:
            continue
        matrix = np.vstack([jac * w for jac, _, w in system])
        b = np.concatenate([obs * w for _, obs, w in system])
        move, _, rank, sigma = np.linalg.lstsq(matrix, b, rcond=0.32)
        if not rank or sigma[0] < 0.32 * row.get("scale", 1):
            continue
        if rank == 1 and any(len(obs) == 2 for _, obs, _ in system):
            # A two-axis observation with a near-edge-on projection is ill-conditioned.
            continue

        # A fit to several views must improve every moving observation or stay
        # within subpixel noise of a stationary one. Actual geometry is tested next.
        def supports(jac, obs):
            error = np.linalg.norm(jac @ move - obs)
            return error <= max(0.35, np.linalg.norm(obs) * 0.99)

        if not all(supports(jac, obs) for jac, obs, _ in system):
            continue
        x, y, z = row.get("hair", {}).get("locks", {}).get(key, {}).get("tip", [0, 0, 0])
        updates[key] = dict(tip=[float(x + move[0]), y, float(z + move[1])])
    if not updates:
        return {}, "no_consistent_flow"
    return dict(hair=dict(locks=updates)), None
