# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan reference requests for the calling agent. No network or model credentials."""

import math

import numpy as np
from mathutils import Vector

from .images import png
from .observe import dump
from .panels import board
from .projection import Camera, angles, basis
from .registration import calibrate, reference_arrays
from .spec import digest, fingerprint, integer, keys, number
from .surface import briefs

DEFAULT_ANGLES = [
    "front",
    "right",
    "left",
    "back",
    {"yaw": 135, "pitch": 15},
    {"yaw": -135, "pitch": 15},
    {"yaw": 45, "pitch": 10},
    {"yaw": -45, "pitch": 10},
    {"yaw": 170, "pitch": -35},
    "top",
    "bottom",
]


def _samples(group, count):
    """Deterministic area-stratified samples, independent of triangle density."""
    area = np.concatenate([m.areas for m in group.items])
    if area.sum() <= 1e-13:
        raise ValueError("Cannot sample a group with zero area")
    rng = np.random.default_rng(7519)
    slots = (np.arange(count) + rng.random(count)) * area.sum() / count
    chosen = np.searchsorted(np.cumsum(area), slots).clip(0, len(area) - 1)
    u, v = rng.random((2, count))
    u = np.sqrt(u)
    a, b, c = group.points[group.tris[chosen]].transpose(1, 0, 2)
    return a + (b - a) * (1 - v[:, None]) * u[:, None] + (c - a) * (v * u)[:, None]


def _coverage(points, tree, view, distance, tolerance, camera=None):
    """Return visibility of samples via first-hit test. Ignores material transparency."""
    eye = Vector(basis(view)[2])
    direction = -eye
    offset = eye * distance
    mask = np.ones(len(points), bool)
    if camera is not None:
        xy = camera.project(points)
        mask = np.all((xy >= 0) & (xy < [camera.width, camera.height]), axis=1)
    for index in np.flatnonzero(mask):
        hit = tree.ray_cast(Vector(points[index]) + offset, direction)[3]
        mask[index] = hit is not None and abs(hit - distance) <= tolerance
    return mask


def _match_request(project, part, kind, view):
    """A registered pending result suppresses duplicate requests while awaiting review."""
    direction = basis(view)[2]
    for item in project.data["requests"]:
        if item.get("part") != part or item.get("kind") != kind:
            continue
        if basis(item["view"])[2] @ direction > 0.992:
            registered = next((r for r in project.refs if r.get("request") == item["id"]), None)
            if registered is not None and project.status(registered) in ("accepted", "pending", "rejected"):
                return True
    return False


def sources(project, selected=None):
    rows = []
    for r in project.refs:
        if selected is not None and r["id"] not in selected:
            continue
        if r.get("trust", "original") not in ("approved", "original") or project.status(r) != "accepted":
            continue
        p = project.asset(r)
        rows.append(
            dict(id=r["id"], image=r["image"], sha256=r.get("sha256") or digest(p), crop=r.get("crop"))
        )
    return rows


def planning_context(project):
    """Keep a batch usable across reply snapshots, but not across a retitled/redefined part."""
    data = {k: v for k, v in project.data.items() if k not in ("references", "requests")}
    originals = []
    for r in project.refs:
        if r.get("trust") == "generated":
            continue
        row = {k: v for k, v in r.items() if k not in ("image", "mask", "dimensions")}
        for field, tag in (("image", "sha256"), ("mask", "mask_sha256")):
            if field in r:
                row[tag] = digest(project.asset(r, field))
        originals.append(row)
    return fingerprint(dict(data=data, originals=originals))


def _angle_similarity(v, w):
    return float(basis(v)[2] @ basis(w)[2])


def request(
    project,
    part,
    kind,
    view,
    reason,
    priority,
    origin,
    score=None,
    revision=None,
    depth_from=None,
    focus_points=None,
):
    if kind not in ("view", "isolated", "detail", "construction", *briefs.KINDS):
        raise ValueError("Choose a supported reference type")
    yaw, pitch, roll = angles(view)
    if abs(roll) > 1e-5:
        raise ValueError("Use a reference request without camera roll.")
    info = project.parts.get(part, {})
    label = info.get("label", part or project.data.get("subject", "model"))
    name = project.data.get("subject", "model")
    description = " ".join(
        x for x in [project.data.get("description", ""), info.get("description", "")] if x
    )
    isolated = briefs.isolated(kind, part)
    if isolated:
        description = info.get("description", "")
    payload = dict(part=part, kind=kind, view=view, sources=origin)
    if focus_points is not None:
        from .character.advice import focus_text

        if kind != "isolated" or depth_from is None:
            raise ValueError("Focus points require an isolated view and a depth source")
        focus = focus_text(part, focus_points, project.data.get("language") == "en")
        payload["focus_points"] = focus_points
    if depth_from is not None:
        if depth_from not in {s["id"] for s in origin}:
            raise ValueError("Depth planning requires an accepted original or approved image ID.")
        payload["depth_from"] = depth_from
    if revision:
        payload.update(revision)
    rid = "ref-" + fingerprint(payload)[:14]
    en = project.data.get("language") == "en"
    if kind in briefs.KINDS:
        prompt = briefs.prompt(project, part, kind, view, origin)
    elif en:
        task = {
            "view": f"Show the assembled subject with {label} fully visible.",
            "isolated": f"Show only {label} as one detached component. Omit the rest of the model.",
            "detail": f"Show a close-up of {label}, including where it attaches.",
            "construction": f"Show the separate component {label} and its internal construction.",
        }[kind]
        prompt = (
            f"Use the supplied original design of {name}. {task} {description} "
            f"One orthographic view. Camera yaw {yaw:g} degrees (0 front, +90 right side, 180 back), elevation {pitch:g} degrees. "
            "Match the original colors, contours, counts and orientation of visible details. "
            "Infer hidden details conservatively. Neutral light. Plain white background, margin on all sides. "
            "Do not add props, labels, ground shadows or text."
        )
    else:
        task = {
            "view": f"作画担当者は全体を組み立てた状態で「{label}」の構造が分かる図を描いてください。",
            "isolated": f"作画担当者は「{label}」を取り外した部品として単体で描いてください。ほかの部品や人物は不要です。",
            "detail": f"作画担当者は「{label}」とその取り付け位置を一緒に拡大して描いてください。",
            "construction": f"作画担当者は「{label}」を本体から取り外し、部品の内側の構造が分かる図を描いてください。",
        }[kind]
        prompt = (
            f"添付の「{name}」の設定画を基に、立体を作るための補助設定画を1枚お願いします。{task}"
            + (f" 制作者は次の説明を添えています。\n「{description}」\n" if description else "")
            + f" カメラの方位は{yaw:g}度、仰角は{pitch:g}度です。正面を0度、右側面を90度、背面を180度とします。"
            "図にはこの方向から見た姿だけを、遠近感を抑えて正投影に近い形で描いてください。"
            "作画担当者は元の色、輪郭、部品の数、左右の向きを保ち、見えない部分だけを控えめに補ってください。"
            "照明は色の偏りがないものとし、背景は白一色にしてください。四辺には余白を残してください。"
            "文字、寸法線、床に落ちる影、新しい装飾は不要です。"
        )
    if not origin:
        prompt = prompt.replace(
            f"Use the supplied original design of {name}.", f"Use the description of {name}."
        )
        prompt = prompt.replace(f"添付の「{name}」の設定画", f"「{name}」の説明")
    # Keep a manual question in the actual handoff text. Automatic reasons contain
    # sampling statistics that would add noise to an illustration request.
    question = None if kind in briefs.KINDS else (info.get("request") or {}).get("reason")
    if question and question not in prompt:
        prompt += (
            f" Pay special attention to {question}"
            if en
            else f" 制作者は次の点を確認したいと考えています。\n「{question}」"
        )
    if depth_from is not None:
        ref = next(r for r in project.refs if r["id"] == depth_from)
        a, b, _ = angles(ref.get("view", "front"))
        prompt += (
            f" Clarify depth relative to the source at yaw {a:g}°, elevation {b:g}°. "
            "Keep the same landmarks recognizable. Show thickness and front-to-back offsets."
            if en
            else f" 制作者は、方位{a:g}度・仰角{b:g}度の元絵からは読み取れない奥行きを確認します。"
            "作画担当者は元絵と同じ目印を残し、部品の厚みと前後の位置関係を示してください。"
        )
    if revision:
        prompt += (
            (
                " Show one view only, even when the original sheet contains several panels."
                if en
                else " 原画に複数の図があっても、作画担当者は指定した方向の図だけを1つ描いてください。"
            )
            if kind not in briefs.KINDS
            else ""
        )
        feedback = revision["feedback"]
        prompt += (
            f" Correction for this attempt: {feedback}"
            if en
            else f" 制作者は次の修正を依頼しています。\n「{feedback}」"
        )
    if focus_points is not None:
        prompt += focus
    return dict(
        id=rid,
        **payload,
        target=label,
        isolated=isolated,
        priority=priority,
        reason=reason,
        expected_gain=score,
        yaw=yaw,
        pitch=pitch,
        suggested_prompt=prompt,
        action="generate_reference",
        source_mode="original" if origin else "description",
        default_status="pending",
    )


def _applicable(project, r, part):
    scope = project.scope(r)
    return (
        (not scope or part in scope)
        and r.get("kind") not in briefs.KINDS
        and project.status(r) == "accepted"
        and (r.get("trust", "original") != "generated" or r.get("camera_confirmed") is True)
    )


def _preflight(project, part, views, req, origin):
    rule = project.parts.get(part, {})
    label = rule.get("label", part or project.data.get("subject", "model"))
    en = project.data.get("language") == "en"
    candidates = []
    for v in views:
        matches = [k for k in project.refs if _applicable(project, k, part)]
        nearest = max((_angle_similarity(v, r.get("view", "front")) for r in matches), default=-1.0)
        if nearest > 0.992 and (
            not rule.get("isolate")
            or any(
                r.get("isolated") and _angle_similarity(v, r.get("view", "front")) > 0.992 for r in matches
            )
        ):
            continue
        kind = "isolated" if rule.get("isolate") else "view"
        if _match_request(project, part, kind, v):
            continue
        candidates.append((1.0 - nearest, kind, v))
    if candidates:
        _, kind, v = max(candidates, key=lambda k: k[0])
        reason = (
            f"Plan before mesh creation. Missing view for {label}."
            if en
            else f"Astra は制作前に登録資料を調べました。「{label}」をこの方向から見た図はまだ登録されていません。"
        )
        req.append(request(project, part, kind, v, reason, rule.get("priority", 2), origin))


def _depth_plan(project, part, anchor, observed, candidates, stat, origin):
    """Prefer independent orthographic directions. Opposite views share the same missing axis.

    This is camera planning only. A generated image does not resolve a landmark or
    establish a real measurement, even when its angle has been reviewed.
    """
    info = stat["depth"] = dict(source=anchor["id"])
    if anchor not in observed:
        info["status"] = "source_not_visible" if _applicable(project, anchor, part) else "outside_scope"
        return
    axis = basis(anchor.get("view", "front"))[2]

    def difference(view):
        cosine = min(1.0, abs(float(axis @ basis(view)[2])))
        return round(math.degrees(math.acos(cosine)), 6)

    # This threshold filters nearly parallel views. The actual fit also checks
    # the rank, conditioning and residuals of the supplied corresponding points.
    minimum = 30
    paired = [r for r in observed if difference(r.get("view", "front")) >= minimum]
    if paired:
        primary = [r for r in paired if r.get("trust") != "generated"]
        info.update(
            status="primary_view_available" if primary else "supplementary_view_available",
            views=[r["id"] for r in paired],
        )
        return
    options = []
    for kind, view, visible, gain in candidates:
        angle = difference(view)
        if angle < minimum or visible == 0 or _match_request(project, part, kind, view):
            continue
        support = visible if visible is not None else 1
        options.append((angle, support * (0.88 if kind == "isolated" else 1.0), kind, view, gain, visible))
    if not options:
        info["status"] = "no_complementary_view"
        return
    angle, _, kind, view, gain, visible = max(options, key=lambda row: row[:2])
    info.update(status="suggested", angle_degrees=angle, kind=kind, view=view, visible_samples=visible)
    en = project.data.get("language") == "en"
    reason = (
        f"The view axis is {angle:g}° from {anchor['id']}. A reversed view alone cannot show depth. "
        "Use a trusted second drawing with matching landmarks for measurement."
        if en
        else f"Astra が提案する図の投影軸は、基準図 {anchor['id']} の投影軸と{angle:g}度の角度をなします。"
        "制作者が奥行きを測るには、基準図と同じ目印を斜めや横から確認できる信頼性の高い図が必要です。正反対から見た図だけでは、奥行きは決まりません。"
    )
    return request(
        project,
        part,
        kind,
        view,
        reason,
        project.parts.get(part, {}).get("priority", 2),
        origin,
        gain,
        depth_from=anchor["id"],
    )


def analyze(project, world=None, *, out=None, only=None, limit=None, samples=None, depth_from=None):
    """Estimate coverage of surfaces accessible from *tested* directions.

    A suggested image is a request, never evidence. Generated references are
    not counted until explicitly reviewed and their view confirmed.
    """
    options = project.data.get("coverage", {})
    keys(
        options,
        ["parts", "views", "samples", "limit", "target", "minimum_gain", "allow_isolation", "depth_from"],
        location="coverage",
    )
    samples = integer(options.get("samples", 1400) if samples is None else samples, 64, 20000, "samples")
    limit = integer(options.get("limit", 4) if limit is None else limit, 0, 64, "request limit")
    threshold = number(options.get("target", 0.85), 0.01, 1, "coverage target")
    min_gain = number(options.get("minimum_gain", 0.035), 0, 1, "minimum gain")
    origin = sources(project)
    if not origin and project.refs:
        raise ValueError("Planning requires an original or approved reference.")
    anchor = None
    if depth_from is None:
        depth_from = options.get("depth_from")
    if depth_from is not None:
        if not isinstance(depth_from, str) or depth_from not in {r["id"] for r in origin}:
            raise ValueError("Depth planning requires an accepted original or approved image ID.")
        anchor = next(r for r in project.refs if r["id"] == depth_from)
    ids = (
        only
        or options.get("parts")
        or [k for k, v in project.parts.items() if v.get("coverage", True)]
        or [None]
    )
    if isinstance(ids, str):
        ids = [ids]
    if len(ids) > 64 or set(ids) - set(project.parts) - {None}:
        raise ValueError("Choose up to 64 known parts for coverage.")
    req = []
    stats = {}
    cameras = {}
    awaiting = {r.get("request") for r in project.refs if project.status(r) == "pending"}
    deferred = {v.get("part") for v in project.data["requests"] if v["id"] in awaiting}
    en = project.data.get("language") == "en"
    for part in ids:
        rule = project.parts.get(part, {})
        views = rule.get("views", options.get("views", DEFAULT_ANGLES))
        if not isinstance(views, list) or not 1 <= len(views) <= 48:
            raise ValueError("Choose 1 to 48 directions")
        priority = integer(rule.get("priority", 2), 1, 5, "priority")
        manual = rule.get("request")
        if not manual and rule.get("isolate") and not options.get("allow_isolation", True):
            raise ValueError(f"Part {part} requires an isolated view but coverage.allow_isolation is false")
        if manual:
            keys(manual, ("kind", "view", "reason"), ("kind", "view", "reason"), "manual request")
            if not isinstance(manual["reason"], str) or not manual["reason"].strip():
                raise ValueError("Enter a reason for the manual request")
            if not _match_request(project, part, manual["kind"], manual["view"]):
                req.append(request(project, part, **manual, priority=priority, origin=origin))
        names = None
        if world:
            names = world.resolve("@" + part if part else None, allow_empty=rule.get("optional", False))
        if not names:
            stat = stats[part or "_all"] = dict(mode="preflight", coverage=None)
            if not manual and anchor:
                kind = "isolated" if rule.get("isolate") else "view"
                candidates = [
                    (kind, v, None, None)
                    for v in views
                    if kind == "view" or options.get("allow_isolation", True)
                ]
                matched = [r for r in project.refs if _applicable(project, r, part)]
                proposal = _depth_plan(project, part, anchor, matched, candidates, stat, origin)
                if proposal:
                    req.append(proposal)
            elif not manual:
                _preflight(project, part, views, req, origin)
            continue
        group = world.group(names) if part else world.scene
        points = _samples(group, samples)
        tolerance = max(world.span * 2e-6, 2e-7)

        def observed(tree, v, camera=None):
            return _coverage(points, tree, v, world.span * 1.4, tolerance, camera)

        seen = np.zeros(samples, bool)
        primary = seen.copy()
        matched = []
        for r in project.refs:
            if not _applicable(project, r, part):
                continue
            view = r.get("view", "front")
            cam = None
            if any(k in r for k in ("scale", "center", "anchors")):
                if r["id"] not in cameras:
                    _, mask = reference_arrays(project, r)
                    cameras[r["id"]] = calibrate(world, r, mask, group)[0]
                cam = cameras[r["id"]]
            tree = world.scene.tree
            if r.get("isolated"):
                scope = project.scope(r)
                if not scope:
                    raise ValueError("An isolated reference needs an explicit part scope")
                tree = (
                    group.tree
                    if scope == [part]
                    else world.group(world.resolve(["@" + p for p in scope])).tree
                )
            hits = observed(tree, view, cam)
            if anchor and hits.any():
                matched.append(r)
            seen |= hits
            if r.get("trust") != "generated":
                primary |= hits
        reachable = seen.copy()
        gains = []
        directions = []
        for view in views:
            context = observed(world.scene.tree, view)
            if part and options.get("allow_isolation", True):
                isolated = observed(group.tree, view)
            else:
                isolated = context
            reachable |= context | isolated
            # Prefer the assembled view when isolation adds little information.
            new = int((context & ~seen).sum())
            solo = int((isolated & ~seen).sum())
            for kind, gain in (("view", new), ("isolated", solo)):
                if kind == "isolated" and (not part or not options.get("allow_isolation", True)):
                    continue
                if rule.get("isolate", False) and kind != "isolated":
                    continue
                if _match_request(project, part, kind, view):
                    continue
                if anchor and not manual:
                    visible = int((isolated if kind == "isolated" else context).sum())
                    directions.append((kind, view, visible, gain))
                gains.append((gain * (0.88 if kind == "isolated" else 1.0), gain, kind, view, new, solo))
        total = int(reachable.sum())
        count = int(seen.sum())
        stat = stats[part or "_all"] = dict(
            mode="geometry",
            samples=samples,
            tested_exposed=total,
            already_visible=count,
            coverage=count / total if total else None,
            primary_coverage=int(primary.sum()) / total if total else None,
            seen_area_fraction=count / samples,
            exposed_fraction=total / samples,
        )
        if anchor and not manual:
            candidates = [(k, v, n, g / total if total else None) for k, v, n, g in directions]
            proposal = _depth_plan(project, part, anchor, matched, candidates, stat, origin)
            if proposal:
                req.append(proposal)
            continue
        if total == 0 or not gains or manual:
            continue
        _, gain, kind, view, new, solo = max(gains, key=lambda k: k[0])
        stat["best"] = dict(
            kind=kind, view=view, gain=gain / total, context_gain=new / total, isolated_gain=solo / total
        )
        if count / total >= threshold or gain / total < min_gain or gain == 0:
            continue
        reason = (
            f"Visible samples {count}/{total}. This view may expose {gain} additional surface samples."
            if en
            else f"Astra が候補の視点から確認できた表面の{total}点のうち、登録資料の向きで見える点は{count}点です。Astra は、この図を追加するとさらに{gain}点が見えると推定しました。"
        )
        if kind == "isolated" and solo > new:
            reason += (
                " Other parts obstruct this angle."
                if en
                else "組み立てた状態では、ほかの部品が対象の一部を隠します。"
            )
        req.append(request(project, part, kind, view, reason, priority, origin, gain / total))
    req.sort(
        key=lambda v: (
            -v["priority"],
            -(v["expected_gain"] if v["expected_gain"] is not None else 1.0),
            v["id"],
        )
    )
    final = []
    seen = set()
    for r in req:
        if r["part"] in deferred:
            stats[r["part"] or "_all"]["deferred"] = "pending_review"
            continue
        if r["id"] not in seen and len(final) < limit:
            final.append(r)
            seen.add(r["id"])
    return _report(project, world, out, stats, final, origin)


def revision_info(project, reply_id, feedback=None):
    """Only an explicit review can initiate a replacement. Never cascade automatically."""
    reply = next((r for r in project.refs if r["id"] == reply_id), None)
    if not reply or reply.get("trust") != "generated" or not reply.get("request"):
        raise ValueError("Choose an image from a previous reference request")
    previous = next((q for q in project.data["requests"] if q["id"] == reply["request"]), None)
    if not previous:
        raise ValueError("Missing original request")
    part = previous["part"]
    ids = {r["id"] for r in project.data["requests"] if r.get("part") == part}
    for ref in project.refs:
        if ref.get("request") in ids and project.status(ref) == "pending":
            raise ValueError("Review pending replies for this part before requesting another")
        if (
            ref.get("request") == previous["id"]
            and project.status(ref) == "accepted"
            and ref.get("camera_confirmed")
            and _angle_similarity(previous["view"], ref.get("view", "front")) > 0.992
        ):
            raise ValueError("This view is already confirmed. Review it before a retry.")
    if any(r.get("retry_of") == previous["id"] for r in project.data["requests"]):
        raise ValueError("A replacement already exists. Review the latest reply.")
    note = (feedback or reply.get("notes") or "").strip()
    if not note or len(note) > 1000:
        raise ValueError("Supply a short correction (1 to 1000 characters)")
    revision = dict(retry_of=previous["id"], previous_reply=reply_id, feedback=note)
    return previous, revision


def retry(project, reply_id, *, feedback=None, world=None, out=None):
    previous, revision = revision_info(project, reply_id, feedback)
    part = previous["part"]
    rule = project.parts[part] if part else {}
    priority = integer(rule.get("priority", 2), 1, 5, "priority")
    subset = (
        {s["id"] for s in previous["sources"]}
        if "focus_points" in previous or previous["kind"] in briefs.KINDS
        else None
    )
    origin = sources(project, subset)
    if {s["id"]: s["sha256"] for s in origin} != {s["id"]: s["sha256"] for s in previous["sources"]}:
        raise ValueError("Original images changed. Analyze again before requesting a replacement.")
    item = request(
        project,
        part,
        previous["kind"],
        previous["view"],
        revision["feedback"],
        priority,
        origin,
        revision=revision,
        depth_from=previous.get("depth_from"),
        focus_points=previous.get("focus_points"),
    )
    stats = {
        part or "_all": dict(
            mode="retry" if world and previous["kind"] not in briefs.KINDS else "preflight", coverage=None
        )
    }
    return _report(project, world, out, stats, [item], origin)


def _report(project, world, out, stats, final, origin):
    report = dict(
        format="astra-requests-1",
        project=fingerprint(project.data),
        context=planning_context(project),
        source_root=str(project.root),
        inputs={
            r["id"]: str(project.asset(r)) for r in project.refs if r["id"] in {s["id"] for s in origin}
        },
        coverage=stats,
        reference_requests=final,
        pending=[r["id"] for r in project.refs if project.status(r) == "pending"],
        notes=[
            "Geometric sample visibility is an estimate, not visual or semantic agreement.",
            "Use the original image files as inputs. Do not silently accept a generated view.",
        ],
    )
    if out:
        if world:
            tiles = []
            for i, r in enumerate(final):
                p = r["part"]
                if stats[p or "_all"]["mode"] == "preflight":
                    continue
                focus = world.resolve("@" + p if p else None)
                target = world.group(focus) if p else world.scene
                cam = Camera.fit(target.points, r["view"], size=320, distance=world.span * 2)
                img = (target if r["isolated"] else world.scene).render(
                    cam, highlight=[] if r["isolated"] or not p else focus
                )[0]
                r["guide"] = r["id"] + ".png"
                r["camera"] = cam.record()
                png(out / r["guide"], img)
                r["guide_sha256"] = digest(out / r["guide"])
                tiles.append((f"{i + 1} {p or 'model'} / {r['kind']}", img))
            if tiles:
                png(out / "request-views.png", board(tiles, 2, 320))
        dump(out / "requests.json", report)
    return report
