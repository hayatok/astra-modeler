# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded fit to explicit construction marks. Do not optimize the validation silhouette."""

import numpy as np

from ..spec import keys, number, vector
from .geometry import Proportions
from .settings import LIMITS, resolve

FORMAT = "astra-measure-1"
VIEWS = ("front", "side", "back")
# Rest design stations. Mark joint pivots, not the outside of the garment.
PIVOTS = {
    "head": {"eye": [19.5, -49, 118], "chin": [0, -37, 165], "temple": [39, -8, 110]},
    "arm": {
        "shoulder": [66, 4, 214],
        "elbow": [95, 11, 324],
        "wrist": [139, -9, 433],
        "bicep": [88, 6, 255],
        "forearm": [122, 9, 354],
    },
    "torso": {
        "waist": [44.5, -5, 325],
        "chest": [55, 0, 258],
        "hip": [83, 8, 434],
        "nape": [0, 18, 172],
        "seat": [0, 60, 424],
        "stomach": [0, -39, 325],
        "bust": [0, -86, 258],
    },
    "leg": {"thigh": [82, 4, 536], "knee": [44, -8, 632], "shin": [87, 14, 716], "ankle": [67, 6, 879]},
}
NAMES = set().union(*(d.keys() for d in PIVOTS.values()))
VARIABLES = tuple(k for k in LIMITS["body"] if k not in ("height", "definition", "grip"))


def guide(data):
    """All points, including the scale anchors, are local to a view's crop."""
    keys(data, ("format", "views", "adjust", "threshold", "portrait"), ("format",), "guide")
    if data["format"] != FORMAT:
        raise ValueError("Expected " + FORMAT)
    required = () if "portrait" in data and not data.get("views") else ("front",)
    views = keys(data.get("views", {}), VIEWS, required, "guide.views")
    adjust = data.get("adjust", list(VARIABLES))
    if (
        not isinstance(adjust, list)
        or not all(k in VARIABLES for k in adjust)
        or len(adjust) != len(set(adjust))
    ):
        raise ValueError("Use distinct adjustable body dimensions")
    threshold = number(data.get("threshold", 28), 4, 180, "background threshold")
    cells = {}
    for view, cell in views.items():
        keys(cell, ("crop", "origin", "marks"), ("origin", "crop"), "measure." + view)
        crop = vector(cell["crop"], 4, "crop")
        left, top, w, h = crop
        if (
            any(v != int(v) for v in crop)
            or min(left, top) < 0
            or min(w, h) < 32
            or max(w, h) > 4096
            or w * h > 6000000
            or w > h
        ):
            raise ValueError("Use a portrait crop [x, y, width, height] of at least 32 px and at most 6 MP")
        mid, top, ground = vector(cell["origin"], 3, "centre, crown, floor")
        if not (0 < mid < w and 0 <= top < ground <= h and ground - top >= 0.53 * h):
            raise ValueError("Locate a centred, full-height standing character in " + view)
        marks = keys(cell.get("marks", {}), NAMES, location=view + ".marks")
        if marks and view == "back":
            raise ValueError("Reserve the back for independent inspection")
        pts = {}
        for key, p in marks.items():
            x, y = vector(p, 2, view + "." + key)
            if not (0 <= x < w and 0 <= y < h):
                raise ValueError(f"{view}.{key} falls outside its crop")
            pts[key] = [x, y]
        cells[view] = dict(crop=list(map(int, crop)), origin=[mid, top, ground], marks=pts)
    layout = dict(format=FORMAT, views=cells, adjust=adjust, threshold=threshold)
    if "portrait" in data:
        from . import portrait

        layout["portrait"] = portrait.validate(data["portrait"])
    return layout


def markers(body, face, sculpt=(), sleeve="bare"):
    space = Proportions(body, sculpt, sleeve)
    result = {}
    for region, points in PIVOTS.items():
        p = np.array(list(points.values()), float)
        if region == "head":
            p[0, 0] *= face["spacing"]
            p[0, 2] += face["eye_level"]
            p[1, 1] -= face["chin"]
            p[1, 2] += face["chin_length"]
            p[2, 0] *= face["width"]
        if region == "torso":
            p[-1, 1] = -50.0 - 36.0 * body["bust"]
        result.update(zip(points, space.world(p, region)))
    return result


def project(p, view, cell, height):
    center, top, ground = cell["origin"]
    scale = (ground - top) / height
    return np.array([center + scale * p[int(view == "side")], ground - scale * p[2]])


def minimize(start, low, high, span, objective):
    # Small regularised bounded least-squares problem. Backtracking ensures
    # that a sparse or inconsistent sheet cannot make the combined cost worse.
    z = np.zeros_like(start)
    for _ in range(9):
        base = objective(z)
        jac = np.column_stack([(objective(z + dx) - base) * 1.0e4 for dx in np.eye(len(z)) * 1.0e-4])
        step = np.linalg.lstsq(jac, -base, rcond=None)[0]
        if np.linalg.norm(step) < 1.0e-5:
            break
        for factor in (0.99, 0.51, 0.25, 0.12, 0.06):
            attempt = np.clip(z + factor * step, (low - start) / span, (high - start) / span)
            if np.linalg.norm(objective(attempt)) + 1.0e-6 < np.linalg.norm(base):
                z = attempt
                break
        else:
            break
    # Round the saved controls, then measure those values, not the optimizer's intermediate state.
    return np.clip(np.round(start + z * span, 6), low, high)


def dimensions(settings, layout, *, apply=False):
    body = settings["body"]
    dims = layout["adjust"]
    observations = [
        (v, k, cell, np.array(p)) for v, cell in layout["views"].items() for k, p in cell["marks"].items()
    ]
    if not observations or not dims:
        if apply:
            raise ValueError("Provide some construction marks and adjustable dimensions to fit")
        return settings, dict(applied=False, marks=len(observations))
    start = np.array([body[k] for k in dims])
    _, low, high = np.array([LIMITS["body"][k] for k in dims], float).T
    span = (high - low) * 0.5

    def residual(values):
        coords = markers(
            {**body, **dict(zip(dims, values))},
            settings["face"],
            settings["sculpt"],
            settings["outfit"]["sleeve"],
        )
        diffs = []
        for v, k, cell, p in observations:
            mid, top, ground = cell["origin"]
            pred = project(coords[k], v, cell, body["height"])
            if v == "front" and p[0] < mid:
                pred[0] = 2 * mid - pred[0]
            diffs.append(1000.0 * (pred - p) / (ground - top))
        return np.array(diffs).ravel()

    def objective(z):
        data = residual(start + z * span)
        return np.r_[data, 2.1 * z]

    final = minimize(start, low, high, span, objective)
    fitted = resolve({**settings, "body": {**body, **dict(zip(dims, final.tolist()))}})

    def metric(x):
        err = np.linalg.norm(residual(x).reshape(-1, 2), axis=1)
        return dict(
            rms_per_1000=float(np.sqrt(np.mean(err**2))),
            per_mark={v + "." + k: round(float(dist), 3) for (v, k, _, _), dist in zip(observations, err)},
        )

    return fitted if apply else settings, dict(
        applied=apply,
        marks=len(observations),
        before=metric(start),
        proposal=metric(final),
        settings={k: float(x) for k, x in zip(dims, final)},
        bounds=[d for d, v, lo, hi in zip(dims, final, low, high) if min(v - lo, hi - v) < 1.0e-5],
        meaning="Construction stations per 1,000 units of crown-to-floor height. Not measured mesh error.",
    )


def face_only(layout, parts=None):
    """Restrict this pass to requested facial controls, respecting an artist's locks."""
    from .settings import FEATURES

    if not layout or "portrait" not in layout:
        raise ValueError("A portrait crop with face marks is required")
    cell = layout["portrait"]
    if parts:
        allowed = {key for part in parts for key in FEATURES[part]}
        dims = [k for k in cell["adjust"] if k in allowed]
        if not dims:
            raise ValueError("No unlocked controls for the selected facial region")
        cell = {**cell, "adjust": dims}
        if "irises" not in parts and cell.get("gaze") == "fit":
            raise ValueError("Include irises or lock the gaze before selecting another region")
    return {**layout, "adjust": [], "portrait": cell}


def solve(settings, layout, *, apply=False):
    if "portrait" not in layout:
        return dimensions(settings, layout, apply=apply)
    from . import portrait

    body = layout["adjust"] and any(cell["marks"] for cell in layout["views"].values())
    cfg, report = dimensions(settings, layout, apply=apply and bool(body))
    cfg, report["portrait"] = portrait.solve(cfg, layout["portrait"], apply=apply)
    report["body_applied"] = report["applied"]
    report["applied"] |= report["portrait"]["applied"]
    return cfg, report


def registered(layout, fit):
    if not fit or "portrait" not in fit:
        return layout
    r = fit["portrait"]
    cell = {**layout["portrait"], "camera": r["camera"]}
    if cell.get("gaze") == "fit":
        cell["gaze"] = r["gaze"]["active"]
    return {**layout, "portrait": cell}


def frozen(layout, comparison):
    """Save the camera that was actually rendered, including on an opened scene."""
    if "portrait" not in comparison:
        return layout
    r = comparison["portrait"]
    return {**layout, "portrait": {**layout["portrait"], "camera": r["camera"], "gaze": r["gaze"]}}
