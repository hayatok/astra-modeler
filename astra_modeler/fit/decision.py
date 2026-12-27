# SPDX-License-Identifier: GPL-3.0-or-later
"""An admissibility test, not a preference score. Report-only targets never vote."""

from collections import Counter, defaultdict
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


def drives(guide, target):
    if target["role"] != "fit":
        return False
    return not getattr(guide, "depth", False) or target["id"] in guide.depth_votes


def compare(guide, old, new):
    """Apply independent limits to every required measurement and reliable eye view."""
    limits = guide.limits
    reasons = []
    delta = {}
    gain_sum = 0.0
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
        if drives(guide, t):
            significant |= gain >= limits["gain_px"] - 1e-6
            # Match the batched joint shift test exactly at the zero boundary.
            normalized = gain / guide.frames[t["ref"]]["camera"]["scale"]
            gain_sum += normalized
            gains.append(normalized)
    if not significant or gain_sum <= 0:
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
        # Keep the full-precision mean used by prior reports for ranking only.
        mean_gain_units=sum(gains) / len(gains) if gains else None,
    )


def stability(guide, previous, item):
    """Count every joint shift exactly, without allocating an 8-dimensional grid.

    Nine evaluations provide all per-view terms. A local veto in a given view
    occurs for 9**(n-1) joint shifts. Only the sum and the gain threshold couple
    views. Accumulate those in target order on blocks of at most 9**6 cells.
    """
    import numpy as np

    required = [t for t in guide.targets if t["role"] != "report"]
    refs = sorted({t["ref"] for t in required})
    n = len(refs)
    if not 1 <= n <= 8:
        raise ValueError("Stability needs one to eight required views")
    total = 9**n
    counts = Counter()
    # A failing shift at either prior counts once, even when both reject it.
    failing_shifts = defaultdict(set)
    local = np.ones((n, 9), bool)
    terms = []
    for old in previous:
        gains = {t["id"]: np.zeros(9) for t in required if drives(guide, t)}
        significant = np.zeros_like(local)
        for shift in range(9):

            def shifted(entry):
                return dict(
                    id=entry["id"],
                    visibility=entry["visibility"],
                    targets={t["id"]: entry["targets"][t["id"]]["shifts"][shift] for t in required},
                )

            result = compare(guide, shifted(old), shifted(item))
            for issue in result["reasons"]:
                if issue.startswith("visibility_"):
                    counts[issue] = total
                    local[:] = False
            for t in required:
                key = t["id"]
                axis = refs.index(t["ref"])
                for prefix in ("unmeasurable:", "regression:", "overlap_loss:"):
                    reason = prefix + key
                    if reason in result["reasons"]:
                        local[axis, shift] = False
                        failing_shifts[reason].add(shift)
                if key in gains and key in result["delta"]:
                    gain = result["delta"][key]["gain_px"]
                    gains[key][shift] = gain / guide.frames[t["ref"]]["camera"]["scale"]
                    significant[axis, shift] |= gain >= guide.limits["gain_px"] - 1e-6
        terms.append(
            (significant, [(refs.index(t["ref"]), gains[t["id"]]) for t in required if t["id"] in gains])
        )

    for issue, bad in failing_shifts.items():
        counts[issue] = len(bad) * (total // 9)

    # A guaranteed significant gain in one view and a positive lower bound
    # across all ROIs avoid enumerating the common well-separated case.
    def guaranteed(significant, gains):
        lower = 0.0
        for _, values in gains:
            lower += values.min()
        return significant.all(axis=1).any() and lower > 0

    certain = all(guaranteed(*term) for term in terms)
    if certain and not counts:
        return dict(passes=total, total=total, reasons={}, example_failure=None)

    count = 0
    example = None
    rank = min(6, n)
    shape = (9,) * rank
    for prefix in product(range(9), repeat=n - rank):

        def table(values, axis):
            if axis < len(prefix):
                return values[prefix[axis]]
            return values.reshape((9,) + (1,) * (n - axis - 1))

        valid = np.ones(shape, bool)
        for axis in range(n):
            valid &= table(local[axis], axis)
        if not certain:
            gain_ok = np.ones(shape, bool)
            for significant, gains in terms:
                some = np.zeros(shape, bool)
                for axis in range(n):
                    some |= table(significant[axis], axis)
                score = np.zeros(shape)
                for axis, values in gains:
                    score += table(values, axis)
                gain_ok &= some & (score > 0)
            lost = gain_ok.size - np.count_nonzero(gain_ok)
            if lost:
                counts["no_gain"] += lost
            valid &= gain_ok
        count += int(np.count_nonzero(valid))
        if example is None and not valid.all():
            values = prefix + np.unravel_index(valid.argmin(), shape)
            example = {ref: [int(i // 3 - 1), int(i % 3 - 1)] for ref, i in zip(refs, values)}
    return dict(passes=count, total=total, reasons=dict(sorted(counts.items())), example_failure=example)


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
