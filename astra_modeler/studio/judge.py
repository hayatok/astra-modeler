# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind in both orders. An estimate of taste never overrides an integrity check."""

import hashlib

from ..spec import fingerprint, integer, number
from . import detail, rubric, transport
from .records import Study, png, write

SCALE = "0–4"
MIN_CONFIDENCE = 0.55
SCORE_LOSS = 0.25


def chosen_views(study, requested=None):
    if requested:
        views = requested
    else:
        order = list(rubric.GUARDS.get(study.part, ("front", "left", "right", "full")))
        extra = [s for s in study.views if s not in order and s in rubric.VIEWS]
        views = [s for s in order if s in study.views] + extra[:2]
    if (
        not 1 <= len(views) <= 8
        or len(set(views)) != len(views)
        or not set(views) <= set(study.views) & set(rubric.VIEWS)
    ):
        raise ValueError("Select 1–8 distinct presentation views from this study")
    return views


def review_plan(study, references, views, ids=None, region=None):
    items = ids if ids else list(study.items)[1:]
    if not items or len(set(items)) != len(items) or not set(items) <= (set(study.items) - {"base"}):
        raise ValueError("Choose one or more alternative IDs")
    files = {k: {s: transport.descriptor(study.image(k, s)) for s in views} for k in ["base", *items]}
    if region:
        files = {k: {region[0]: transport.descriptor(data)} for k, data in region[2].items()}
    skip = {}
    for key in items:
        if not study.items["base"]["passed"]:
            skip[key] = "baseline_failed"
        elif not study.items[key]["passed"]:
            skip[key] = "checks_failed"
        elif files[key] == files["base"]:
            skip[key] = "same_images"
    tasks = []
    for key in items:
        if key in skip:
            continue
        for scope in ["detail"] if region else ["appeal", "identity"] if references else ["appeal"]:
            for order in (["base", key], [key, "base"]):
                tasks.append(dict(candidate=key, scope=scope, order=order))
    active = {key for task in tasks for key in task["order"]}
    plan = dict(
        format="astra-decision-plan-1",
        study=study.id,
        part=study.part,
        views=views,
        rubric=rubric.RUBRIC,
        endpoint=transport.ENDPOINT,
        model=transport.MODEL,
        skip=skip,
        tasks=tasks,
        images={k: v for k, v in files.items() if k in active},
        originals=[transport.descriptor(r) for r in references] if tasks else [],
    )
    if region:
        plan["region"] = region[1]
    plan["id"] = fingerprint(plan)
    return plan


def vote(calls, key, threshold=MIN_CONFIDENCE):
    """Translate A/B back to identities. Only agree when both permutations support the same option."""
    result = []
    for call in calls:
        if key not in call["answers"]:
            return "unobserved"
        ans = call["answers"][key]
        if ans.get("refused"):
            return "refused"
        pick = ans["choice"]
        if min(ans["confidence"], ans["probabilities"][pick]) < threshold:
            return "uncertain"
        if pick in ("A", "B"):
            pick = "original" if call["order"]["AB".index(pick)] == "base" else "alternative"
        result.append(pick)
    if len(result) != 2:
        return "missing"
    return result[0] if result[0] == result[1] else "order_sensitive"


def stats(calls, axis, key, field):
    values = []
    for call in calls:
        label = "AB"[call["order"].index(key)]
        item = call["answers"][label + "_" + axis]
        if field not in item:
            return None
        values.append(item[field])
    return round(sum(values) / len(values), 4) if len(values) == 2 else None


def blockers(study, key, views):
    result = []
    if not study.items["base"]["passed"] or not study.items[key]["passed"]:
        result.append("geometry")
    required = set(rubric.GUARDS.get(study.part, ("front", "left", "right", "full")))
    if not required <= set(views):
        result.append("missing_guard_views")
    if study.items[key]["correction"] or study.items["base"]["correction"]:
        result.append("presentation_correction")

    # This test is only a guard against newly hidden eyes in primary views.
    def masked(k):
        return {
            (v["yaw"], v.get("pitch", 0), v["side"]): v
            for v in study.checks[k]["visibility"]
            if abs(v["yaw"]) <= 45
        }

    old, new = masked("base"), masked(key)
    if not old or old.keys() != new.keys():
        result.append("incomplete_visibility")
    for k, v in old.items():
        if k not in new or v["bare"] < 24:
            continue
        candidate = new[k]
        if candidate["bare"] < 24 or (candidate["ratio"] < 0.55 and v["ratio"] - candidate["ratio"] > 0.18):
            result.append("lost_eye_visibility")
            break
    return result


def summarize(study, key, views, calls, threshold=MIN_CONFIDENCE):
    a = [c for c in calls if c["scope"] == "appeal"]
    b = [c for c in calls if c["scope"] == "identity"]
    block = blockers(study, key, views)
    if len(a) != 2 or b and len(b) != 2:
        raise ValueError("Incomplete review")
    for group in (a, b):
        if group and {tuple(r["order"]) for r in group} != {("base", key), (key, "base")}:
            raise ValueError("Both presentation orders are required")
    refused = any(ans.get("refused") for c in calls for ans in c["answers"].values())
    if refused:
        block.append("refusal")
    votes = {axis: vote(a, axis, threshold) for axis in ("appeal", "part", "front", "whole", "polish")}
    scores = {axis: {k: stats(a, axis, k, "score") for k in ("base", key)} for axis in ("charm", "finish")}
    issues = {
        axis: {k: stats(a, axis, k, "probability") for k in ("base", key)}
        for axis in ("eye", "light", "break")
    }
    if b:
        votes.update({axis: vote(b, axis, threshold) for axis in ("identity", "match_part")})
        scores["likeness"] = {k: stats(b, "likeness", k, "score") for k in ("base", key)}
    else:
        block.append("no_original_art")
    for axis, v in votes.items():
        if v not in ("alternative", "tie"):
            block.append(axis + "_" + v)
    if votes["appeal"] != "alternative":
        block.append("no_stable_appeal_win")
    if not refused:
        for axis, v in scores.items():
            if v[key] < v["base"] - SCORE_LOSS:
                block.append(axis + "_regressed")
        for axis, v in issues.items():
            if v[key] >= 0.55 and v[key] > v["base"] + 0.15:
                block.append(axis + "_risk")
    return dict(
        candidate=key,
        votes=votes,
        scores=scores,
        issue_probabilities=issues,
        adopt=not block,
        blocked=block,
    )


def references(paths):
    if len(paths) > 2:
        raise ValueError("Use at most two original PNG files (design sheet and/or face)")
    raws = [png(p) for p in paths]
    if len(set(raws)) != len(raws):
        raise ValueError("Duplicate reference")
    return raws


def evaluate(
    study,
    out,
    *,
    originals=(),
    views=None,
    ids=None,
    live=False,
    env_file=None,
    max_calls=8,
    client=None,
    threshold=MIN_CONFIDENCE,
    expect=None,
    detail_args=None,
):
    number(threshold, 0.5, 0.99, "confidence threshold")
    integer(max_calls, 1, 256, "max calls")
    if detail_args and (originals or views):
        raise ValueError("Detail review uses the selected crop only")
    region = detail.prepare(study, detail_args, ids) if detail_args else None
    shots = [region[0]] if region else chosen_views(study, views)
    plan = review_plan(study, originals, shots, ids, region)
    if expect and plan["id"] != expect:
        raise ValueError("Review plan changed since inspection")
    count = len(plan["tasks"])
    if live and count > max_calls:
        raise ValueError(f"Would require {count} calls, over the limit of {max_calls}")
    if out.exists() or out.is_symlink():
        raise ValueError("Use a new review folder")
    if live and count and client is None:
        client = transport.Client(max_calls, env_file)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "plan.json", plan)
    if region:
        for k, data in region[2].items():
            (out / (k + ".png")).write_bytes(data)
    base = dict(
        plan=str(out / "plan.json"), plan_id=plan["id"], planned_calls=count, skip=plan["skip"], live=live
    )
    # Validate the full request size before the first paid call, even for dry runs.
    for group in {r["candidate"] for r in plan["tasks"]}:
        if region:
            detail.request(study, ["base", group], shots[0], region[2])
        else:
            rubric.request(study, ["base", group], shots, originals)
    if not live:
        return dict(**base, calls=0)
    calls = []
    for i, task in enumerate(plan["tasks"]):
        refs = originals if task["scope"] == "identity" else []
        body, qs = (
            detail.request(study, task["order"], shots[0], region[2])
            if region
            else rubric.request(study, task["order"], shots, refs)
        )
        record = transport.parse(client(body), qs)
        entry = {**task, **record, "request_sha256": hashlib.sha256(body).hexdigest()}
        write(out / f"call-{i + 1:02d}.json", entry)
        calls.append(entry)
    results = {}
    for key in dict.fromkeys(t["candidate"] for t in plan["tasks"]):
        group = [c for c in calls if c["candidate"] == key]
        if region:
            results[key] = dict(
                candidate=key,
                votes={axis: vote(group, axis, threshold) for axis in group[0]["answers"]},
                adopt=False,
                blocked=["detail_only"],
            )
        else:
            results[key] = summarize(study, key, shots, group, threshold)
    data = dict(
        format="astra-evaluation-1",
        study=study.id,
        model=plan["model"],
        rubric=plan["rubric"],
        plan_id=plan["id"],
        views=shots,
        scale=SCALE,
        threshold=threshold,
        results=results,
        skip=plan["skip"],
        usage=transport.usage(calls),
        call_fingerprints=[fingerprint(c) for c in calls],
    )
    data["id"] = fingerprint(data)
    write(out / "evaluation.json", data)
    return dict(**base, results=results, usage=data["usage"], evaluation=str(out / "evaluation.json"))


def run(args):
    return evaluate(
        Study(args.study),
        args.output,
        originals=references(args.reference),
        views=args.views,
        ids=args.ids,
        live=args.live,
        env_file=args.env_file,
        max_calls=args.max_calls,
        threshold=args.threshold,
        expect=args.expect,
        detail_args=args.detail,
    )
