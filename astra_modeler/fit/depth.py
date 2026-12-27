# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose front-to-back controls using the actual camera axes in the posed head frame."""

import math
from fnmatch import fnmatchcase

import numpy as np

from ..character.geometry import rotation
from ..character.pose import angles
from ..projection import basis


def local_basis(row):
    rotate = rotation(row.get("rotate", [0, 0, 0]))
    if row.get("part") in ("figure", "portrait"):
        rotate = rotate @ rotation(angles(row))
    return rotate


def describe(row, frames):
    rotation = local_basis(row)
    result = {}
    for ref, frame in frames.items():
        d = basis(frame["camera"]["view"])[2] @ rotation
        d /= np.linalg.norm(d)
        result[ref] = dict(
            yaw=round(math.degrees(math.atan2(d[0], -d[1])), 5),
            pitch=round(math.degrees(math.asin(np.clip(d[2], -1, 1))), 5),
            axis=d.tolist(),
        )
    return result


def shared(guide, target):
    """Return the physical features constrained by this mask."""
    names = target["match"]
    if guide.part == "hair" and target["goal"] == "contour":
        return {k for k in guide.locks if any(fnmatchcase("Hair." + k, p) for p in names)}
    if guide.part == "face" and target["goal"] == "contour":
        if any(fnmatchcase("Face.Head", p) for p in names):
            return {"profile"}
    if guide.part == "eyes":
        for side in ("L", "R"):
            root = "Face." + side + ".Eye."
            if set(names) == {root + "Iris"}:
                return {side + ".Iris"}
            if set(names) in (
                {root + "Iris", root + "Sclera"},
                {root + "Iris", root + "Sclera", root + "Light*"},
            ):
                return {side + ".Opening"}
    return set()


def configure(row, guide):
    """Do not infer depth from the front, a flipped back view or an evaluation-only crop."""
    if guide.part not in ("face", "eyes", "hair"):
        raise ValueError("Depth fitting supports face, eyes or hair")
    if "adjust" in guide.config:
        raise ValueError("Remove the 2D eye control list before fitting eye depth")
    views = describe(row, guide.frames)
    primary = []
    others = []
    for t in guide.targets:
        if t["role"] == "report":
            continue
        view = views[t["ref"]]
        yaw, pitch = abs(view["yaw"]), abs(view["pitch"])
        if yaw <= 25 and pitch <= 25:
            primary.append(t)
        if (55 if guide.part == "face" else 35) <= yaw <= 105 and pitch <= 35 and t["role"] == "fit":
            others.append(t)
    pairs = []
    for front in primary:
        for side in others:
            common = shared(guide, front) & shared(guide, side)
            if not common:
                continue
            a, b = front["ref"], side["ref"]
            cosine = abs(np.dot(views[a]["axis"], views[b]["axis"]))
            separation = math.degrees(math.acos(min(1, cosine)))
            if separation < 30 - 1e-5:
                continue
            # Renaming a file or moving an identical crop to a different project
            # is not additional evidence of depth.
            if np.array_equal(guide.views[a]["rgb"], guide.views[b]["rgb"]):
                raise ValueError("Choose different images for the front and angled views")
            pairs.append(
                dict(
                    front=front["id"],
                    angled=side["id"],
                    features=sorted(common),
                    separation=round(separation, 3),
                )
            )
    if not pairs:
        raise ValueError("Depth needs the same feature in a front view and an angled fit view")
    # Only the complementary (non-front) measurements can justify a depth change.
    # All other required masks still veto regressions, even in a multi-round study.
    guide.depth_votes = {pair["angled"] for pair in pairs}
    guide.depth_info = dict(views=views, pairs=pairs, angled=sorted(guide.depth_votes))
    return guide.depth_info


def controls(guide):
    from .shape import Control

    pairs = guide.depth_info["pairs"]
    features = {name for pair in pairs for name in pair["features"]}
    relevant = {p[k] for p in pairs for k in ("front", "angled")}
    targets = [t for t in guide.targets if t["role"] == "fit" and t["id"] in relevant]
    if guide.part == "hair":
        return targets, [
            Control(key, step, (-0.32, 0.32), 0, 1, name)
            for name in guide.locks
            if name in features
            for key, step in (("tip", 0.055), ("bend", 0.04))
        ]
    if guide.part == "eyes":
        return targets, [Control("eye_depth", 0.03, (-0.035, 0.035), 0)]
    return targets, [
        Control("nose", 0.4, (0.5, 1.5), 1),
        Control("lip_depth", 0.03, (-0.035, 0.035), 0),
        Control("chin_depth", 0.05, (-0.055, 0.055), 0),
    ]
