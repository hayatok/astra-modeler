# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit character construction controls directly to crop-local image points."""

from fnmatch import fnmatchcase
from itertools import combinations

import numpy as np

from ..spec import boolean_flags, keys, number, vector
from .face import Sculpt
from .fingertips import fit
from .geometry import Frame, rotation
from .hands import NAMES
from .pose import angles, pivot
from .profiles import filters
from .solve import minimize

# Default, lower and upper limit and one regularization unit in assembly space.
CONTROLS = {
    "eyes": (1, 0.78, 1.13, 0.081),
    "openness": (1, 0.5, 1.18, 0.15),
    "eye_height": (0, -0.033, 0.036, 0.017),
    "spacing": (1, 0.88, 1.06, 0.058),
    "tilt": (0.012, -0.025, 0.036, 0.013),
    "brow": (0, -1, 1, 0.42),
    "smile": (0.72, -1, 1, 0.35),
    "lip": (1, 0.75, 1.23, 0.14),
    "mouth_height": (0, -0.042, 0.037, 0.019),
    "jaw": (1, 0.82, 1.14, 0.08),
    "width": (1, 0.90, 1.12, 0.037),
    "nose": (1, 0.5, 1.5, 0.26),
}
FINGERS = tuple(i + ".Tip" for i in NAMES) + ("Wrist",)


def group(key):
    if key.startswith("Face.") and ".Ear." not in key:
        return "face"
    if key.startswith(("Hand.L.", "Hand.R.")) and key[7:] in FINGERS:
        return key[:6]
    return None


def facial_points(row, params, pose, fields=None):
    """Evaluate just the same construction pins, including local profiles and the neck pivot."""
    g = Frame({}, "draft")
    frame = g.child("Face", at=[0, 0, 8.9 if row.get("part") == "figure" else 0])
    Sculpt(frame, params).marks()
    names = list(g.pins)
    locs = np.array(list(g.pins.values()))
    if fields is None:
        fields = list(filters(row.get("profiles", [])))
    for patterns, field, bilateral in fields:
        selected = [
            i for i, k in enumerate(names) if any(fnmatchcase(g.owners[k], pat) for pat in patterns)
        ]
        if bilateral:  # Each component is tested independently against the sagittal plane.
            for i in selected:
                locs[i : i + 1] = field(locs[i : i + 1])
        elif selected:
            locs[selected] = field(locs[selected])
    if any(pose):
        center = pivot(row)
        locs = center + (locs - center) @ rotation(pose).T
    xyz = g.child(
        at=row.get("origin", [0, 0, 0]), rotate=row.get("rotate", [0, 0, 0]), scale=row.get("scale", 1)
    ).world(locs)
    return dict(zip(names, xyz))


def face_fit(row, obs, settings):
    keys(settings, ("adjust", "regularity"), location="face trace")
    regularity = number(settings.get("regularity", 0.004), 0.0001, 0.2, "face regularity")
    base = row.get("face", {})
    turn = angles(row)
    desired = settings.get("adjust", [*CONTROLS, "gaze"])
    if not isinstance(desired, list) or not desired or any(not isinstance(k, str) for k in desired):
        raise ValueError("List the face controls to adjust")
    if len(set(desired)) != len(desired) or set(desired) - {*CONTROLS, "gaze", "head_turn"}:
        raise ValueError("Unknown or repeated face control")
    if "head_turn" in desired and row.get("part") not in ("figure", "portrait"):
        raise ValueError("Only a figure or portrait can turn at the neck")
    names = [k for k in desired if k in CONTROLS]
    values = [(base.get(k, CONTROLS[k][0]), *CONTROLS[k][1:]) for k in names]
    if "gaze" in desired:
        values += [(v, -1, 1, 0.27) for v in base.get("gaze", [0, 0])]
    if "head_turn" in desired:
        values += [(v, -h, h, 4.0) for v, h in zip(turn, [17, 15, 32])]
    initial, lo, hi, unit = np.array(values, float).T
    bounds = np.array([lo, hi])
    fields = list(filters(row.get("profiles", [])))

    def options(x):
        update = dict(zip(names, x[: len(names)].tolist()))
        if "gaze" in desired:
            update["gaze"] = x[len(names) : len(names) + 2].tolist()
        pose = x[-3:].tolist() if "head_turn" in desired else turn
        return update, pose

    def residual(step):
        patch, pose = options(np.clip(initial + step * unit, lo, hi))
        p = facial_points(row, {**base, **patch}, pose, fields)
        diff = [(cam.project(p[k]) - xy) / cam.scale for k, cam, xy in obs]
        return np.r_[np.array(diff).ravel() / row.get("scale", 1), regularity * step]

    result, improved = minimize(initial, bounds, unit, residual)
    edits, pose = options(result)
    edits = {
        k: v
        for k, v in edits.items()
        if not np.allclose(v, base.get(k, [0, 0] if k == "gaze" else CONTROLS[k][0]), atol=1e-9, rtol=0)
    }
    patch = dict(face=edits) if edits else {}
    if pose != turn:
        patch["outfit"] = dict(head_turn=pose)
    return patch, improved


def hand_fit(row, side, obs, options):
    keys(
        options,
        ("rotation_limit", "resize", "regularity", "wrist_limit", "size_limit"),
        location="hand trace",
    )
    boolean_flags(options, "resize")
    if "size_limit" in options and not options.get("resize"):
        raise ValueError("Use resize=true with size_limit")
    landmarks = [(FINGERS.index(k[7:]), cam, xy) for k, cam, xy in obs]
    if not any(i < 5 for i, _, _ in landmarks):
        raise ValueError("Mark at least one visible fingertip on each selected hand")
    limit = number(
        options.get("wrist_limit", 0.19 if row["part"] == "figure" else 0), 0, 0.45, "wrist_limit"
    )
    if not limit and any(i == 5 for i, _, _ in landmarks):
        raise ValueError("Wrist targets need a figure and a positive wrist_limit")

    def projected(pts):
        return np.concatenate(
            [(cam.project(pts[i]) - xy) / cam.scale * (1.6 if i == 5 else 1) for i, cam, xy in landmarks]
        )

    return fit(
        row,
        side,
        {},
        options.get("resize", False),
        number(options.get("rotation_limit", 36), 0, 85, "rotation_limit"),
        number(options.get("regularity", 0.018), 0.001, 0.4, "regularity"),
        limit,
        number(options.get("size_limit", 0.12), 0, 0.44, "size_limit"),
        projected,
    )


def observations(guide, cameras, pins):
    keys(guide, ("marks", "stamp", "face", "hands"), ("marks",), "drawing")
    by_part = {}
    for ref, values in keys(guide["marks"], cameras, location="reference marks").items():
        cam = cameras[ref]
        for k, val in keys(values, pins, location="landmark names").items():
            part = group(k)
            if part is None:
                raise ValueError("This control cannot be fitted to an image: " + k)
            xy = vector(val, 2, "region-local pixel coordinates")
            if not 0 <= xy[0] < cam.width or not 0 <= xy[1] < cam.height:
                raise ValueError(f"{ref}: {k} is outside the crop")
            by_part.setdefault(part, []).append((k, cam, xy))
    if not by_part:
        raise ValueError("Assign one or more targets in board.html first")
    if "face" in guide and "face" not in by_part:
        raise ValueError("Remove face options or mark the face")
    if "hands" in guide and not any(k.startswith("Hand.") for k in by_part):
        raise ValueError("Remove hand options or mark some fingertips")
    return by_part


def propose(row, guide, cameras, pins):
    groups = observations(guide, cameras, pins)
    patch = dict(name=row["name"], update=True)
    steps = {}
    for part, obs in groups.items():
        if part == "face":
            edit, steps[part] = face_fit(row, obs, guide.get("face", {}))
            patch.update(edit)
        else:
            side = part[-1]
            update, steps[part] = hand_fit(row, side, obs, guide.get("hands", {}))
            if steps[part]:
                if row["part"] == "hand":
                    patch["hand"] = update
                else:
                    patch.setdefault("hands", {})[side] = update
    return dict(character=[patch]) if len(patch) > 2 else None, steps


def conflicts(guide, cameras, tolerances):
    """Test the distance between orthographic rays, including opposite or repeated views."""
    issues = []
    for a, b in combinations(guide["marks"], 2):
        ca, cb = cameras[a], cameras[b]
        left, right = guide["marks"][a], guide["marks"][b]
        cross = np.cross(ca.axes[2], cb.axes[2])
        norm = np.linalg.norm(cross)
        allowance = tolerances[a] / ca.scale + tolerances[b] / cb.scale
        for key in sorted(left.keys() & right.keys()):
            delta = ca.lift(left[key]) - cb.lift(right[key])
            if norm < 1e-9:
                gap = np.linalg.norm(ca.axes[:2] @ delta)
            else:
                gap = abs(delta @ cross) / norm
            if gap > allowance + 1e-7:
                issues.append(dict(pin=key, views=[a, b], gap=float(gap), allowed=float(allowance)))
    return issues


def errors(guide, cameras, start, end, tolerances=None):
    """Use Euclidean pixel error per mark. Observability is for each individual 3D point."""
    rows, directions = [], {}
    for ref, records in guide["marks"].items():
        cam = cameras[ref]
        for k, xy in records.items():
            directions.setdefault(k, []).extend(cam.axes[:2])
            a, b = [cam.project(p[k]) for p in (start, end)]
            old, new = [float(np.linalg.norm(u - xy)) for u in (a, b)]
            rows.append(
                dict(
                    pin=k,
                    reference=ref,
                    target=xy,
                    before=a.tolist(),
                    after=b.tolist(),
                    before_px=old,
                    after_px=new,
                )
            )
    coverage = {}
    for k, axes in directions.items():
        singular = np.linalg.svd(axes, compute_uv=False)
        if len(singular) < 3 or singular[2] < 1e-7 * singular[0]:
            status = "depth_ambiguous"
        else:
            status = "unstable_angles" if singular[0] / singular[2] > 30 else "multi_view"
        coverage[k] = status

    def rms(v):
        return float(np.sqrt(np.mean([r[v] ** 2 for r in rows])))

    return dict(
        points=rows,
        geometry=coverage,
        conflicts=conflicts(guide, cameras, tolerances or {key: 4.0 for key in cameras}),
        before_rms_px=rms("before_px"),
        after_rms_px=rms("after_px"),
        worsened=sum(r["after_px"] > r["before_px"] + 1e-6 for r in rows),
        note="Training residuals on marked pixels, not independent measurements. The construction model supplies the unobserved dimensions.",
    )
