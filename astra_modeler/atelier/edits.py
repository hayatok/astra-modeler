# SPDX-License-Identifier: GPL-3.0-or-later
"""Named, density-independent finishing operations. Only inert data crosses the CLI boundary."""

import re
from copy import deepcopy

from ..spec import InputError, boolean_flags, identifier, keys, number, vector
from .options import SHOTS

FORMAT = "astra-adjust-1"
HAIR_AREAS = ("ear", "cheek", "collar", "tips", "lock")
BODY_AREAS = ("shoulder", "underarm", "waist", "piece")
SIDES = ("both", "L", "R")
ARM_POSES = ("arms_down", "arms_level", "arms_up", "hand_mouth")
BASE_POSES = ("stand", "present", "wave", "bend")
POSES = (*BASE_POSES, *ARM_POSES)


def part(name, *, pattern=False):
    regex = r"[A-Za-z][A-Za-z0-9_.*?-]{0,79}" if pattern else r"[A-Za-z][A-Za-z0-9_.-]{0,79}"
    if not isinstance(name, str) or not re.fullmatch(regex, name):
        raise ValueError(f"Invalid part name: {name!r}")
    return name


def lock(name):
    if not isinstance(name, str) or not re.fullmatch("[a-zA-Z0-9]{1,16}", name):
        raise ValueError("Use a lock ID such as RWing, with no Hair. prefix")
    return name


def names(data, field, check, required=False):
    if not isinstance(data, list) or len(data) > 512 or (required and not data):
        raise ValueError(f"{field}: supply a list of named parts")
    for name in data:
        check(name)
    if len(set(data)) != len(data):
        raise ValueError(f"{field}: remove duplicate names")
    return data


def hair(rule):
    limits = dict(
        root=(0.2, 0.03, 0.85),
        width=(1, 0.45, 1.5),
        thickness=(1, 0.35, 1.6),
        length=(1, 0.55, 1.45),
        back_mm=(0, -30, 30),
        out_mm=(0, -30, 30),
        down_mm=(0, -30, 30),
        smooth=(0, 0, 1),
    )
    keys(
        rule,
        ("region", "side", "locks", "exclude", "children", "attach", "hold_view", "profile", *limits),
        ("region",),
        "hair edit",
    )
    if rule["region"] not in HAIR_AREAS or rule.get("side", "both") not in SIDES:
        raise ValueError("Choose a hair region and a side")
    boolean_flags(rule, "children")
    selected = names(rule.get("locks", []), "locks", lock, rule["region"] == "lock")
    skip = names(rule.get("exclude", []), "exclude", part)
    attach = rule.get("attach", {})
    if not isinstance(attach, dict) or len(attach) > 64:
        raise ValueError("Map up to 64 ornaments to named locks")
    for piece, target in attach.items():
        part(piece)
        lock(target)
        if not piece.startswith("Costume."):
            raise ValueError("Only registered Costume ornaments can be attached explicitly")
    hold = rule.get("hold_view")
    if isinstance(hold, dict):
        keys(hold, ("origin_m",), ("origin_m",), "perspective camera")
        hold = {"origin_m": vector(hold["origin_m"], name="camera position in rig space")}
    elif hold is not None and (not isinstance(hold, str) or hold not in SHOTS):
        raise ValueError("Use an Atelier shot ID or a camera origin for hold_view")
    params = {k: number(rule.get(k, d), lo, hi, k) for k, (d, lo, hi) in limits.items()}
    # Multipliers are measured along the actual lock, independent of ring count.
    # Keep the point at the scalp fixed and let the final pole close naturally.
    if "profile" in rule:
        profile = rule["profile"]
        if rule["region"] != "lock" or not isinstance(profile, list) or not 2 <= len(profile) <= 16:
            raise ValueError("A lock profile needs 2–16 [length fraction, width, thickness] rows")
        if params["width"] != 1 or params["thickness"] != 1:
            raise ValueError("Use profile instead of a uniform width or thickness change")
        rows = []
        for row in profile:
            s, w, d = vector(row, name="profile row")
            if not 0 <= s <= 1 or (rows and s <= rows[-1][0]):
                raise ValueError("Profile positions must increase strictly from 0 to 1")
            rows.append([s, number(w, 0.35, 3, "profile width"), number(d, 0.35, 2, "profile thickness")])
        if rows[0] != [0, 1, 1] or rows[-1][0] != 1 or all(row[1:] == [1, 1] for row in rows):
            raise ValueError("Start profile with [0,1,1], end at 1 and vary a scale")
        params["profile"] = rows
    if "profile" not in params and all(params[k] == d for k, (d, _, _) in limits.items() if k != "root"):
        raise ValueError("Specify a change to thickness, width, length, smoothing or offset")
    return dict(
        region=rule["region"],
        side=rule.get("side", "both"),
        locks=selected,
        exclude=skip,
        children=rule.get("children", True),
        attach=attach,
        **({"hold_view": hold} if hold is not None else {}),
        **params,
    )


def layer(rule):
    keys(
        rule,
        (
            "source",
            "pieces",
            "region",
            "side",
            "exclude",
            "gap_mm",
            "gap_mode",
            "strength",
            "weights",
            "max_step_mm",
            "reach_mm",
            "keep",
            "poses",
        ),
        ("source", "pieces", "region"),
        "layer edit",
    )
    source = part(rule["source"])
    if rule["region"] not in BODY_AREAS or rule.get("side", "both") not in SIDES:
        raise ValueError("Choose a garment region and a side")
    if rule.get("gap_mode", "minimum") not in ("minimum", "target"):
        raise ValueError("Choose minimum or target for gap_mode")

    def pattern(k):
        return part(k, pattern=True)

    targets = names(rule["pieces"], "pieces", pattern, True)
    skip = names(rule.get("exclude", []), "exclude", pattern)
    keep = names(rule.get("keep", ["Pleat.*", "Sash.*"]), "keep", pattern)
    poses = rule.get("poses", [])
    names(poses, "poses", part)
    if any(p not in POSES for p in poses) or (
        poses and ("gap_mm" not in rule or rule.get("gap_mode", "minimum") != "minimum")
    ):
        raise ValueError("Pose fitting needs known poses and a minimum gap")
    gap = number(rule["gap_mm"], 0, 20, "gap_mm") if "gap_mm" in rule else None
    strength = number(rule.get("strength", 1), 0, 1, "strength")
    weight = number(rule.get("weights", 0), 0, 1, "weights")
    if not weight and (gap is None or not strength):
        raise ValueError("Set gap_mm or a positive weight blend")
    return dict(
        source=source,
        pieces=targets,
        region=rule["region"],
        side=rule.get("side", "both"),
        poses=poses,
        exclude=skip,
        keep=keep,
        **({"gap_mm": gap} if gap is not None else {}),
        gap_mode=rule.get("gap_mode", "minimum"),
        strength=strength,
        weights=weight,
        max_step_mm=number(rule.get("max_step_mm", 3), 0.05, 12, "max_step_mm"),
        reach_mm=number(rule.get("reach_mm", 28), 1, 100, "reach_mm"),
    )


def joint(rule):
    keys(rule, ("region", "side", "strength"), ("region", "strength"), "joint edit")
    if rule["region"] != "shoulder" or rule.get("side", "both") not in SIDES:
        raise ValueError("Select the shoulder region and side L, R or both")
    return dict(
        region="shoulder",
        side=rule.get("side", "both"),
        strength=number(rule["strength"], 0.01, 1, "strength"),
    )


def plan(raw):
    keys(raw, ("format", "id", "hair", "layers", "joints"), ("format", "id"), "adjustments")
    if raw["format"] != FORMAT:
        raise ValueError(f"Choose {FORMAT}")
    data = dict(format=FORMAT, id=identifier(raw["id"]))
    for group, validate in (("hair", hair), ("layers", layer), ("joints", joint)):
        rows = raw.get(group, [])
        if not isinstance(rows, list) or len(rows) > 32:
            raise ValueError(f"Use up to 32 {group} edits per pass")
        data[group] = []
        for i, row in enumerate(rows):
            try:
                data[group].append(validate(deepcopy(row)))
            except (ValueError, TypeError) as exc:
                raise InputError(
                    "invalid_adjustment", f"{group}[{i}]: {exc}", group=group, index=i
                ) from exc
    if not any(data[k] for k in ("hair", "layers", "joints")):
        raise ValueError("Supply a hair, joint or clothing adjustment")
    if not data["joints"]:
        del data["joints"]
    return data


def sequence(rows):
    if not isinstance(rows, list) or len(rows) > 16:
        raise ValueError("Use up to 16 finishing passes")
    result = []
    used = set()
    for item in rows:
        data = plan(item)
        name = data["id"]
        if name.casefold() in used:
            raise InputError(
                "already_adjusted",
                f"{name} already applied. Use the original scene or a new pass ID.",
                id=name,
            )
        used.add(name.casefold())
        result.append(data)
    return result


def scoped(raw, group):
    data = plan(raw)
    if (
        group is None
        or not data.get(group)
        or any(data.get(k) for k in ("hair", "layers", "joints") if k != group)
    ):
        raise ValueError("Keep the proposed adjustment within the active part")
