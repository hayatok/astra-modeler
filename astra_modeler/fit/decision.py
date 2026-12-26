# SPDX-License-Identifier: GPL-3.0-or-later
"""An admissibility test, not a preference score. Report-only targets never vote."""

from collections import Counter
from itertools import product

from ..spec import fingerprint


def blocked(guide, stats, inspection):
    issues = []
    for t in guide.targets:
        key = t["id"]
        if t["role"] != "report" and stats[key]["status"] != "measured":
            issues.append("unmeasurable:" + key)
    if inspection is not None:
        if not inspection["checks"] or set(inspection["checks"].values()) != {"pass"}:
            issues.append("checks_failed")
    return issues


def view_map(data):
    return {(v["yaw"], v.get("pitch", 0), v["side"]): v for v in data}


def compare(guide, old, new):
    """Apply independent limits to every required measurement and reliable eye view."""
    limits = guide.limits
    reasons = []
    delta = {}
    gains = []
    significant = False
    for t in guide.targets:
        if t["role"] == "report":
            continue
        key = t["id"]
        a, b = (item["targets"][key] for item in (old, new))
        if a["status"] != "measured" or b["status"] != "measured":
            reasons.append("unmeasurable:" + key)
            continue
        goal = t["goal"] + "_px"
        gain = a[goal] - b[goal]
        overlap = b["iou"] - a["iou"]
        delta[key] = {"gain_px": gain, "delta_iou": overlap}
        if gain < -limits["slack_px"] - 1e-6:
            reasons.append("regression:" + key)
        if overlap < -limits["iou_loss"] - 1e-9:
            reasons.append("overlap_loss:" + key)
        if t["role"] == "fit":
            significant |= gain >= limits["gain_px"] - 1e-6
            # Use projected world units only for ordering bounded steps of the same study.
            gains.append(gain / guide.frames[t["ref"]]["camera"]["scale"])
    if not significant or sum(gains) <= 0:
        reasons.append("no_gain")
    old_views = view_map(old["visibility"])
    new_views = view_map(new["visibility"])
    max_loss = 0.0
    for view, v in old_views.items():
        if v["bare"] < 24:
            continue
        w = new_views.get(view)
        if not w or w["bare"] < 24:
            reasons.append("visibility_missing:" + str(view))
            continue
        loss = v["ratio"] - w["ratio"]
        max_loss = max(max_loss, loss)
        if loss > limits["visibility_loss"] + 1e-9:
            reasons.append("visibility_loss:" + str(view))
    return dict(
        against=old["id"],
        reasons=reasons,
        delta=delta,
        max_visibility_loss=max_loss,
        mean_gain_units=sum(gains) / len(gains) if gains else None,
    )


def stability(guide, previous, item):
    """All ROIs in a given view share one translation. Holdout views never participate."""
    required = [t for t in guide.targets if t["role"] != "report"]
    refs = sorted({t["ref"] for t in required})
    if not 1 <= len(refs) <= 3:
        raise ValueError("Stability needs one to three required views")

    def shifted(entry, index):
        return dict(
            id=entry["id"],
            visibility=entry["visibility"],
            targets={t["id"]: entry["targets"][t["id"]]["shifts"][index[t["ref"]]] for t in required},
        )

    count = 0
    reasons = Counter()
    example = None
    for shifts in product(range(9), repeat=len(refs)):
        index = dict(zip(refs, shifts))
        candidate = shifted(item, index)
        issues = set()
        for other in previous:
            issues.update(compare(guide, shifted(other, index), candidate)["reasons"])
        if issues:
            reasons.update(sorted(issues))
            if example is None:
                example = {ref: [v // 3 - 1, v % 3 - 1] for ref, v in index.items()}
        else:
            count += 1
    return dict(passes=count, total=9 ** len(refs), reasons=dict(reasons), example_failure=example)


def rig_difference(original, candidate):
    """Names alone or matching counts cannot establish hierarchy compatibility."""
    a, b = original.get("rig"), candidate.get("rig")
    if a is None and b is None:
        return None
    if a is None or b is None or not a.get("parents") or not b.get("parents"):
        return dict(status="unavailable")
    p, q = a["parents"], b["parents"]
    added = sorted(q.keys() - p.keys())
    removed = sorted(p.keys() - q.keys())
    moved = {name: [p[name], q[name]] for name in sorted(p.keys() & q.keys()) if p[name] != q[name]}
    return dict(
        status="changed" if added or removed or moved else "same",
        added=added,
        removed=removed,
        reparented=moved,
    )


def evaluate(guide, base, parent, item):
    issues = item["blocked"].copy()
    comparisons = []
    earlier = [base] if base is parent else [base, parent]
    for previous in earlier:
        if previous["blocked"]:
            issues.append("blocked:" + previous["id"])
        detail = compare(guide, previous, item)
        issues.extend(detail["reasons"])
        comparisons.append(detail)
    if (
        any("shifts" in s for s in item["targets"].values())
        and not item["blocked"]
        and not any(p["blocked"] for p in earlier)
    ):
        check = stability(guide, earlier, item)
        item["stability"] = dict(nominal=not issues, **check)
        if not issues and check["passes"] != check["total"]:
            issues.append("shift_sensitive")
    # This veto is independent of the measured shift sensitivity and nominal image test.
    rig = rig_difference(base, item)
    if rig is not None:
        item["rig_delta"] = rig
        if rig["status"] == "unavailable":
            issues.append("rig_unavailable")
        elif rig["status"] == "changed" and item["rig"]["preserve"]:
            issues.append("rig_hierarchy_changed")
    item.update(eligible=not issues, reasons=list(dict.fromkeys(issues)), comparisons=comparisons)


def plan(report):
    choices = [dict(id=c["id"], patch=c["patch"]) for c in report["candidates"] if c["eligible"]]
    if choices:
        data = dict(
            format="astra-fit-plan-1",
            source=report["source"],
            part=report["part"],
            report=report["id"],
            candidates=choices,
        )
        data["id"] = fingerprint(data)
        return data
    return None
