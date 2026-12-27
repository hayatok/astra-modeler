# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, reproducible changes. Camera, pose, rig, colors and source fits stay locked."""

from copy import deepcopy

from ..spec import fingerprint, identifier, keys, number, unique

PARTS = {
    "eyes": {
        "face": "eyes iris pupil lash glint spacing gaze brow tilt openness eye_height look eye_depth"
    },
    "face": {"face": "jaw width nose nose_tint blush smile mouth_height lip chin_depth lip_depth"},
    "hair": {"hair": "wave bangs width part sweep locks length shine"},
    "body": {"art": "shoulders waist calves stance"},
    "costume": {"skirt": "hem pleat twist lift length depth", "sleeve": "puff radius gathers twist"},
    "detail": {"hair": "star_size", "outfit": "bow_scale"},
    "finish": {"art": "shade softness shine face_line hair_line cloth_line contact gradient"},
}
REDLINES = {
    "face": ("Face.Head", "Face.Nose", "Face.Mouth", "Face.Cheek"),
    "eyes": ("Face.L.Eye.", "Face.R.Eye."),
    "hair": ("Hair.",),
    "costume": ("Skirt.", "Sleeve.", "Shirt."),
    "detail": ("Ribbon.", "Hair.Star"),
    "body": ("Tights.", "Boot."),
}
TOPICS = {
    "eyes": "制作者は左右のまぶたと目尻の形、虹彩の縁、白目の余白、ハイライトの位置を比べます。特に、左右の視線が同じ対象に向いているかを確認します。",
    "face": "制作者は顔の拡大図を使って、頬からあごへのつながり、鼻先、口角、目と口の間隔を確認します。",
    "hair": "制作者は前髪の根元と毛先の重なりを見比べます。左右の斜めからは、どの毛束が目を隠しているかを確認できます。",
    "body": "制作者は全身図を使って、頭身、肩幅、重心、腰から脚へのつながり、足の接地と衣装の食い込みを確認します。",
    "costume": "制作者は襟と肩、袖口と手首、腰と裾の位置関係を確認し、背面からひだの流れと裾の厚みを比べます。",
    "detail": "制作者は髪飾り、リボン、金具の大きさと取り付け位置を確認します。全身図では、飾りと顔のどちらに目が向くかを比べられます。",
    "finish": "制作者は顔の明暗の境界、髪のつや、線の太さを比べ、影がかかっても視線と口元が読み取れるかを確認します。",
}
# (field, neutral if absent, lower, upper, increment)
STEPS = {
    "eyes": {
        "face": [
            ("iris", 1, 0.78, 1.15, 0.055),
            ("pupil", 1, 0.72, 1.21, 0.070),
            ("glint", 1, 0.44, 1.44, 0.18),
            ("openness", 1, 0.5, 1.18, 0.034),
            ("lash", 1, 0.60, 1.36, -0.115),
        ]
    },
    "face": {
        "face": [
            ("smile", 0.72, -1, 1, 0.14),
            ("jaw", 1, 0.82, 1.14, 0.035),
            ("nose_tint", 1, 0, 1.2, -0.55),
            ("lip", 1, 0.75, 1.23, -0.045),
            ("blush", 0.67, 0, 1, -0.18),
        ]
    },
    "body": {
        "art": [
            ("shoulders", 1, 0.83, 1.17, -0.027),
            ("waist", 1, 0.83, 1.17, -0.056),
            ("calves", 1, 0.83, 1.17, 0.048),
            ("stance", 1, 0.83, 1.17, 0.052),
        ]
    },
    "costume": {"skirt": [("pleat", 0.122, 0, 0.30, 0.028)], "sleeve": [("puff", 1, 0.45, 1.42, 0.085)]},
    "finish": {
        "art": [
            ("shade", 1, 0, 1, -0.50),
            ("softness", 0, 0, 1, 0.65),
            ("contact", 0, 0, 1, 0.65),
            ("gradient", 0, 0, 1, 0.70),
            ("face_line", 1, 0, 2.25, -0.25),
            ("cloth_line", 1, 0, 2.25, 0.14),
            ("hair_line", 1, 0, 2.25, 0.18),
            ("shine", 1, 0, 2.25, 0.26),
        ]
    },
}
HEADS = ("figure", "portrait", "head", "face")


def single(recipe):
    keys(recipe, ("character",), ("character",), "studio recipe")
    rows = recipe["character"]
    if (
        not isinstance(rows, list)
        or len(rows) != 1
        or not isinstance(rows[0], dict)
        or "name" not in rows[0]
        or "update" in rows[0]
    ):
        raise ValueError("Use exactly one complete, named character")
    row = rows[0]
    if row.get("part", "head") not in HEADS:
        raise ValueError("Choose a figure, portrait, head or face")
    return row


def default_views(row, part):
    if part in ("body", "costume"):
        return ["front", "full", "turn", "back", "torso", "hem"]
    extra = {"eyes": ["eyes"], "face": ["profile", "high_r"], "hair": ["profile"], "detail": ["torso"]}.get(
        part, []
    )
    return ["front", "left", "right", *extra, "full"]


def preset(row, part, step):
    def clamp(x, low, high):
        return round(max(low, min(high, x)), 6)

    patch = {}
    for group, fields in STEPS.get(part, {}).items():
        values = row.get(group, {})
        for field, default, low, high, amount in fields:
            v = values.get(field, default)
            changed = clamp(v + amount * step, low, high)
            if v != changed:
                patch.setdefault(group, {})[field] = changed
    if part == "hair":
        edits = row.get("hair", {}).get("locks", {})
        locks = {}
        for k, change in (("Crest", 0.040), ("Parting", 0.024), ("Wispy", 0.012)):
            cur = edits.get(k, {})
            u, v, w = cur.get("tip", [0, 0, 0])
            locks[k] = dict(tip=[round(u + step * change, 6), v, round(w + step * change, 6)])
            if k == "Crest":
                locks[k]["taper"] = clamp(cur.get("taper", 1) - 0.10 * step, 0.35, 1.60)
        patch = {"hair": {"locks": locks}}
    if part == "detail":
        hair = row.get("hair", {})
        outfit = row.get("outfit", {})
        if row.get("part") != "face" and hair.get("stars", True):
            patch["hair"] = dict(star_size=clamp(hair.get("star_size", 1) + 0.18 * step, 0.64, 1.45))
        if row.get("part") == "figure" and outfit.get("bow", True):
            patch["outfit"] = dict(bow_scale=clamp(outfit.get("bow_scale", 1) + 0.08 * step, 0.74, 1.26))
    return patch


def proposed(row, part, patch):
    if part not in PARTS:
        raise ValueError("Unknown part")
    kind = row.get("part", "head")
    if kind != "figure" and part in ("costume", "body") or kind == "face" and part in ("hair", "detail"):
        raise ValueError("This part needs a different assembly")
    allowed = PARTS[part]
    keys(patch, (*allowed, "redlines"), location="patch")
    new = deepcopy(row)
    for g, edits in patch.items():
        if g == "redlines":
            if part not in REDLINES or not isinstance(edits, list) or not edits:
                raise ValueError("Specify at least one redline for a shape")
            for e in edits:
                if (
                    not isinstance(e, dict)
                    or not isinstance(e.get("match"), str)
                    or not e["match"].startswith(REDLINES[part])
                ):
                    raise ValueError("A redline targets another part")
            new.setdefault("art", {}).setdefault("redlines", []).extend(deepcopy(edits))
            continue
        keys(edits, allowed[g].split(), location=part + "." + g)
        if not edits:
            raise ValueError("An edit cannot be empty")
        dst = new.setdefault(g, {})
        for k, v in edits.items():
            if k == "locks":
                if not isinstance(v, dict) or not v:
                    raise ValueError("Specify lock names")
                for name, parameters in v.items():
                    if not isinstance(parameters, dict) or not parameters:
                        raise ValueError("Use a non-empty lock edit")
                    dst.setdefault("locks", {}).setdefault(name, {}).update(deepcopy(parameters))
            else:
                dst[k] = deepcopy(v)
    if row == new:
        raise ValueError("No parameter change for " + part)
    return new


def choices(row, part, plan=None, strength=1, directions=(1, -1)):
    number(strength, 0.05, 1.5, "strength")
    if part not in PARTS:
        raise ValueError("Unknown part")
    if plan is not None:
        if isinstance(plan, dict) and plan.get("format") in ("astra-fit-plan-1", "astra-clearance-plan-1"):
            fields = ("format", "source", "part", "report", "candidates", "id")
            keys(plan, fields, fields, "fit plan")
            if plan["id"] != fingerprint({k: v for k, v in plan.items() if k != "id"}):
                raise ValueError("The Fit plan was modified. Re-run the measurement.")
            if plan["source"] != fingerprint(row) or plan["part"] != part:
                raise ValueError("This Fit plan belongs to another recipe or part")
            plan = {"candidates": plan["candidates"]}
        keys(plan, ("candidates",), ("candidates",), "plan")
        specs = plan["candidates"]
        if not isinstance(specs, list) or not 1 <= len(specs) <= 6:
            raise ValueError("Use 1 to 6 alternatives")
        for item in specs:
            keys(item, ("id", "patch"), ("id", "patch"), "candidate")
        unique([{"id": "base"}, *specs])
    else:
        specs = []
        for d in directions:
            patch = preset(row, part, strength * d)
            if patch:
                specs.append(dict(id="plus" if d > 0 else "minus", patch=patch, direction=d))
    results = [dict(id="base", row=row, patch={}, direction=0)]
    seen = {fingerprint(row)}
    for item in specs:
        new = proposed(row, part, item["patch"])
        f = fingerprint(new)
        if f in seen:
            raise ValueError("Duplicate candidate recipe")
        seen.add(f)
        results.append(
            dict(
                id=identifier(item["id"]), row=new, patch=item["patch"], direction=item.get("direction", 0)
            )
        )
    if len(results) == 1:
        raise ValueError("No adjustment available for this part")
    return results
