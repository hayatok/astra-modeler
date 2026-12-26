# SPDX-License-Identifier: GPL-3.0-or-later
"""Report independent image, finish and rig findings. Never auto-apply a correction."""

from ..spec import fingerprint

METRICS = ("contour_px", "center_px", "p95_px", "iou", "f1")
EPS = 1e-6


def values(item):
    if not item:
        return None
    iris = item.get("iris_visibility", {})
    return dict(
        **{key: item[key] for key in METRICS},
        status=item["status"],
        issues=item["issues"],
        iris=iris.get("ratio"),
        visible=iris.get("visible"),
        pixels=item["model_pixels"],
    )


def gains(before, after):
    """A positive change here always denotes improvement."""
    if not before or not after or before["status"] != "measured" or after["status"] != "measured":
        return {}
    out = {}
    for k in METRICS + ("iris",):
        if before.get(k) is None or after.get(k) is None:
            continue
        out[k] = (after[k] - before[k]) * (-1 if k.endswith("_px") else 1)
    return out


def direction(value):
    if value is None or abs(value) <= EPS:
        return 0
    return 1 if value > 0 else -1


def findings(target, before, after, pre, post, limits):
    key = target["goal"] + "_px"
    issues = []
    if after["status"] != "measured":
        issues.append("unmeasurable")
    if before and before["status"] != "measured":
        issues.append("unmeasurable_baseline")
    if post.get(key, 0) < -limits["slack_px"] - EPS:
        issues.append("distance_regression")
    if post.get("iou", 0) < -limits["iou_loss"] - EPS:
        issues.append("overlap_regression")
    if post.get("iris", 0) < -limits["visibility_loss"] - EPS:
        issues.append("iris_loss")
    if before and before.get("visible") and after.get("visible") == 0:
        issues.append("iris_hidden")
    if target["goal"] == "contour":
        if direction(post.get("f1")) * direction(post.get(key)) < 0:
            issues.append("distance_f1_disagree")
        if direction(post.get("iou")) * direction(post.get(key)) < 0:
            issues.append("distance_iou_disagree")
    for metric in (key, "iou", "f1") if target["goal"] == "contour" else (key, "iou"):
        if direction(pre.get(metric)) * direction(post.get(metric)) < 0:
            issues.append("reversed_" + metric)
    return issues


def context_flags(current, previous, planned):
    flags = []
    if current["render_differences"]:
        flags.append("viewport_render_differ")
    if len(current["rigs"]) > 1:
        flags.append("multiple_rigs")
    if previous:
        for k in ("style", "pose", "rigs", "frame", "subframe", "layer", "source_transform"):
            if k in previous and current[k] != previous[k]:
                flags.append(k + "_changed")
        if any(current["ink"][k] != previous["ink"][k] for k in ("count", "widths")):
            flags.append("ink_changed")
        if previous["render_differences"]:
            flags.append("baseline_viewport_render_differ")
    if planned and current["rigs"] != [planned]:
        flags.append("rig_plan_mismatch")
    return flags


def evaluate(targets, limits, raw, finished, without_ink, *, previous=None, original=None):
    """Use the previous finished stage as baseline when available.

    With a stage pair compare the sign of the edit before and after finishing.
    For a standalone stage the rebuild itself is the reference, with no inferred
    direction from unrelated studies.
    """
    result = {}
    for t in targets:
        name = t["id"]

        def sample(group):
            return values(group[name]) if group is not None else None

        initial = sample(original)
        recipe = sample(raw)
        surface = sample(finished)
        unlined = sample(without_ink)
        baseline = sample(previous)
        pre = gains(initial, recipe)
        post = gains(baseline or recipe, surface)
        problems = findings(t, baseline or recipe, surface, pre, post, limits)
        if recipe["status"] != "measured":
            problems.append("unmeasurable_recipe")
        if initial and initial["status"] != "measured":
            problems.append("unmeasurable_original")
        result[name] = dict(
            ref=t["ref"],
            role=t["role"],
            goal=t["goal"],
            tolerance=t["tolerance"],
            original=initial,
            recipe=recipe,
            baseline=baseline,
            finished=surface,
            without_ink=unlined,
            before_gain=pre,
            after_gain=post,
            finish_effect=gains(recipe, surface),
            ink_effect=gains(unlined, surface),
            issues=list(dict.fromkeys(problems)),
        )
    return result


def compare_angles(finished, unlined, previous, limit):
    """Compare like directions only. Very small or absent irises carry no numerical score."""

    def key(v):
        return v["yaw"], v["pitch"], v["side"]

    def ratios(rows):
        return {key(v): v["ratio"] for v in rows if v["bare"] >= 24}

    ink_off = ratios(unlined)
    baseline = ratios(previous)
    rows = []
    for current in finished:
        now = current["ratio"] if current["bare"] >= 24 else None
        off = ink_off.get(key(current))
        before = baseline.get(key(current))
        issues = []
        if now is None:
            issues.append("too_small")
        else:
            if before is not None and before - now > limit + EPS:
                issues.append("iris_loss")
            if off is not None and off - now > limit + EPS:
                issues.append("ink_loss")
            if now == 0:
                issues.append("iris_hidden")
        rows.append({**current, "ratio": now, "before": before, "without_ink": off, "issues": issues})
    return rows


def outcome(data):
    problems = list(data["context_warnings"])
    advisory = []
    for k, t in data["targets"].items():
        (advisory if t["role"] == "report" else problems).extend(k + " · " + issue for issue in t["issues"])
    for angle in data.get("angles", []):
        name = f"{angle['side']} ({angle['yaw']}, {angle['pitch']})"
        advisory.extend(name + " · " + issue for issue in angle["issues"])
    data.update(status="review" if problems else "clear", warnings=problems, advisory=advisory)
    data["id"] = fingerprint(data)
    return data
