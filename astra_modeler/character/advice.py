# SPDX-License-Identifier: GPL-3.0-or-later
"""Suggest references for construction landmarks whose depth is still underdetermined."""

import math
from collections import defaultdict

from mathutils import Vector

from .. import requests
from ..projection import angles, basis
from ..spec import integer
from .geometry import rotation
from .pose import angles as head_angles


def focus_text(part, points, english=False):
    """Translate only known construction pins into a request for an illustrator."""
    if not isinstance(points, list) or not 1 <= len(points) <= 19:
        raise ValueError("Choose one or more construction landmarks")
    if part == "face":
        labels = {
            "Face.Nose": ("鼻先", "tip of the nose"),
            "Face.Chin": ("あご先", "chin"),
            "Face.Lip": ("唇の中央", "center of the lips"),
        }
        for key, jp, en in (("L", "左", "left"), ("R", "右", "right")):
            labels["Face.Jaw" + key] = (jp + "のあごの輪郭", en + " jawline")
            labels["Face.Smile" + key] = (jp + "の口角", en + " corner of the mouth")
            for pin, name, label in (
                ("Iris", "虹彩", "iris"),
                ("Brow", "眉", "eyebrow"),
                ("Inner", "目頭", "inner eye corner"),
                ("Outer", "目尻", "outer eye corner"),
                ("Upper", "上まぶた", "upper eyelid"),
                ("Lower", "下まぶた", "lower eyelid"),
            ):
                labels[f"Face.{key}.Eye.{pin}"] = (jp + "の" + name, en + " " + label)
    elif part in ("hand_l", "hand_r"):
        prefix = f"Hand.{part[-1].upper()}."
        labels = {prefix + "Wrist": ("手首", "wrist")}
        for pin, name in (
            ("Thumb", "親指"),
            ("Index", "人差し指"),
            ("Middle", "中指"),
            ("Ring", "薬指"),
            ("Little", "小指"),
        ):
            labels[prefix + pin + ".Tip"] = (
                name + "の先",
                "tip of the " + ("thumb" if pin == "Thumb" else pin.lower() + " finger"),
            )
    else:
        raise ValueError("Choose a face or a single hand for landmark suggestions")
    if any(not isinstance(k, str) or k not in labels for k in points) or len(set(points)) != len(points):
        raise ValueError("Unknown or repeated landmark in request")
    selected = [pair[english] for k, pair in labels.items() if k in points]
    if english:
        return (
            " Make the depth and overlap clear around the following features, using the character's own left and right. "
            + ", ".join(selected)
            + "."
        )
    return " 左右はキャラクター自身の左右です。作画を担当する方は、特に" + "、".join(selected) + "の位置と重なりが分かるように描いてください。"


def directions(row, part):
    """World-space, zero-roll directions. Prefer the front half of the head."""
    transform = rotation(row.get("rotate", [0, 0, 0]))
    if part == "face":
        transform = transform @ rotation(head_angles(row))
        local = [(a * sign, b) for a, b in ((56, 3), (71, 0), (38, 12), (49, -12)) for sign in (-1, 1)]
    else:
        side = -1 if part == "hand_r" else 1
        local = [
            (side * a, b)
            for a, b in (
                (78, 6),
                (-75, 7),
                (106, -9),
                (-107, -5),
                (55, 16),
                (-54, 18),
                (125, 14),
                (-125, 14),
                (90, 0),
                (-90, 0),
            )
        ]
    out = []
    for yaw, pitch in local:
        x, y, z = transform @ basis(dict(yaw=yaw, pitch=pitch))[2]
        out.append(
            dict(
                yaw=round(math.degrees(math.atan2(x, -y)), 6),
                pitch=round(math.degrees(math.atan2(z, math.hypot(x, y))), 6),
            )
        )
    return out


def configure(row, parts):
    """Keep aggregate selectors for edits and checks. Plan a separate close-up per hand."""
    if "face" in parts:
        parts["face"].update(
            views=directions(row, "face"),
            priority=5,
            description="顔の拡大図には耳とあごも含めてください。制作者は目元、鼻先、唇、あごの位置を確認します。前髪が目にかからないようにし、表情と視線は元の設定画に合わせてください。",
        )
        for key in ("eyes", "earrings"):
            if key in parts:
                parts[key]["coverage"] = False
    if "hands" in parts:
        parts["hands"]["coverage"] = False
        single = row.get("part") == "hand"
        for side, label in (("L", "左手"), ("R", "右手")):
            if single and side != row.get("hand", {}).get("side", "L"):
                continue
            key = "hand_" + side.lower()
            parts[key] = dict(
                label="キャラクター自身の" + label,
                objects=row["name"] + ".Hand." + side + ".*",
                coverage=True,
                isolate=True,
                priority=5,
                views=directions(row, key),
                description=f"制作者はキャラクター自身の{label}を確認します。手首から5本の指先までを拡大し、親指の向き、指の曲がり、爪が付く側を示してください。左右と手のポーズは設定画に合わせてください。",
            )


def independent(axis, others):
    """An opposing view gives no new axis for depth, even if it shows another surface."""
    return min(math.degrees(math.acos(min(1.0, abs(float(axis @ v))))) for v in others)


def visible(geometry, eye, position, length, margin):
    """Approximate visibility near a construction pin, which can lie inside a solid."""
    axis = Vector(eye)
    distance = geometry.tree.ray_cast(Vector(position) + axis * length, -axis)[3]
    return distance is not None and abs(distance - length) <= margin


def _inspect(world, cameras, row, points, marks, part, pending):
    project = world.project
    rule = project.parts.get(part, {})
    prefix = "Face." if part == "face" else "Hand." + part[-1].upper() + "."
    expected = row["name"] + "." + prefix
    record = dict(
        mode="landmarks", markers=sorted(marks), review={}, unresolved=[], samples="pin neighbourhoods"
    )
    if not rule or not rule.get("coverage", True):
        record.update(status="disabled" if rule else "missing_part", selector=expected + "*")
        return record
    options = project.data.get("coverage", {})
    allowed = options.get("parts")
    if isinstance(allowed, str):
        allowed = [allowed]
    if allowed and part not in allowed:
        record["status"] = "disabled"
        return record
    if rule.get("request") or not options.get("allow_isolation", True) or not rule.get("isolate", True):
        record["status"] = "manual_or_disabled"
        return record
    if part in pending:
        record["status"] = "pending_review"
        return record
    try:
        names = world.resolve("@" + part, allow_empty=rule.get("optional", False))
    except ValueError as exc:
        record.update(status="check_part", selector=expected + "*", detail=str(exc))
        return record
    if not names or set(names) != {n for n in world.names if n.startswith(expected)}:
        record.update(status="check_part", selector=expected + "*")
        return record
    length = world.span * 2
    focus = world.group(names)
    axes = {k: [cameras[x].axes[2] for x in marks[k]] for k in marks}
    scale = row.get("scale", 1.0)
    marked = {rid for ids in marks.values() for rid in ids}
    if any(ref["id"] in marked and not requests._applicable(project, ref, part) for ref in project.refs):
        record["status"] = "outside_scope"
        return record

    def seen(key, geometry, eye):
        thickness = 0.18 if key.endswith(".Wrist") else (0.06 if part != "face" else 0.032)
        return visible(geometry, eye, points[key], length, scale * thickness)

    # Only calibrated, accepted views used by trace are eligible. Return exact
    # IDs so the agent can check the existing drawings before soliciting new ones.
    reviewed = set()
    for ref in project.refs:
        rid = ref["id"]
        if rid not in cameras or not requests._applicable(project, ref, part):
            continue
        camera = cameras[rid]
        candidate_scene = world.scene
        if ref.get("isolated"):
            scope = project.scope(ref)
            if not scope:
                continue
            candidate_scene = world.group(world.resolve(["@" + p for p in scope]))
        eye = camera.axes[2]
        found = []
        for key in marks:
            if rid in marks[key] or independent(eye, axes[key]) < 30 - 1.0e-7:
                continue
            u, v = camera.project(points[key])
            if 0 <= u < camera.width and 0 <= v < camera.height and seen(key, candidate_scene, eye):
                found.append(key)
        if found:
            record["review"][rid] = sorted(found)
            reviewed.update(found)
    missing = record["unresolved"] = sorted(set(marks) - reviewed)
    if not missing:
        record["status"] = "review_existing"
        return record

    local_face = None
    if part == "face":
        local_face = rotation(row.get("rotate", [0, 0, 0])) @ rotation(head_angles(row)) @ basis("front")[2]
    best = None
    views = rule.get("views", options.get("views", directions(row, part)))
    if not isinstance(views, list) or not 1 <= len(views) <= 48:
        raise ValueError("Choose 1 to 48 directions for " + part)
    for view in views:
        eye = basis(view)[2]
        if abs(angles(view)[2]) > 1e-5 or local_face is not None and float(eye @ local_face) < 0.08:
            continue
        if requests._match_request(project, part, "isolated", view):
            continue
        use = {}
        for k in missing:
            angle = independent(eye, axes[k])
            if angle >= 30 - 1e-7 and seen(k, focus, eye):
                use[k] = angle
        if not use:
            continue
        score = sum(math.sin(math.radians(x)) for x in use.values())
        if best is None or score > best[0] + 1e-8:
            best = score, view, use
    if not best:
        record["status"] = "no_complementary_view"
        return record
    _, view, use = best
    first = max(cameras, key=lambda rid: sum(rid in marks[k] for k in use))
    record.update(
        status="suggested",
        view=view,
        depth_from=first,
        visible=sorted(use),
        angle_degrees=round(min(use.values()), 3),
    )
    return record


def plan(world, cameras, row, pins, errors, out):
    """Return a regular Astra request queue. The source project is never updated."""
    project = world.project
    groups = defaultdict(lambda: defaultdict(list))
    conflicts = {entry["pin"] for entry in errors["conflicts"]}
    for item in errors["points"]:
        k = item["pin"]
        if errors["geometry"][k] == "multi_view" and k not in conflicts:
            continue
        part = "face" if k.startswith("Face.") else "hand_" + k[5].lower()
        groups[part][k].append(item["reference"])
    pending_ids = {r.get("request") for r in project.refs if project.status(r) == "pending"}
    pending = {v.get("part") for v in project.data["requests"] if v["id"] in pending_ids}
    origin = requests.sources(project, cameras)
    stats = {}
    queue = []
    for key, marks in groups.items():
        bad = sorted(conflicts.intersection(marks))
        if bad:
            stats[key] = dict(
                mode="landmarks", status="check_correspondence", markers=sorted(marks), conflicts=bad
            )
            continue
        rec = stats[key] = _inspect(world, cameras, row, pins, marks, key, pending)
        if rec["status"] != "suggested":
            continue
        count = len(rec["visible"])
        missing = len(rec["unresolved"])
        rule = project.parts[key]
        angle = rec["angle_degrees"]
        reason = (
            f"{count} of {missing} unresolved points may be visible at least {angle:g}° from their marked axes. Use generated references for structure only."
            if project.data.get("language") == "en"
            else f"奥行きの手掛かりが足りない目印は{missing}点です。元の投影軸から{angle:g}度以上離れた方向なら、そのうち{count}点の周囲が見えると Astra は推定しました。制作者は追加図で構造を確認できます。"
        )
        eligible = {r["id"] for r in project.refs if requests._applicable(project, r, key)}
        item = requests.request(
            project,
            key,
            "isolated",
            rec["view"],
            reason,
            integer(rule.get("priority", 2), 1, 5, "priority"),
            [s for s in origin if s["id"] in eligible],
            depth_from=rec["depth_from"],
            focus_points=rec["visible"],
        )
        queue.append(item)
    queue.sort(key=lambda q: (-q["priority"], -len(stats[q["part"]]["visible"]), q["id"]))
    limit = integer(project.data.get("coverage", {}).get("limit", 4), 0, 64, "request limit")
    for i, item in enumerate(queue):
        rec = stats[item["part"]]
        if i >= limit:
            rec["status"] = "outside_limit"
        else:
            rec["request"] = item["id"]
    requests._report(project, world, out, stats, queue[:limit], origin)
    return stats
