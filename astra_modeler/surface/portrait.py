# SPDX-License-Identifier: GPL-3.0-or-later
"""Register a frontal normal pass to a head in local coordinates. Fit an editable relief."""

import numpy as np

from ..character.face import Sculpt
from ..character.geometry import Frame, section
from ..images import png
from ..panels import board
from ..projection import basis
from ..spec import integer, number, vector
from . import field, input, integrate


def _sculpt(params):
    return Sculpt(Frame({}, "draft"), params)


def _align(x, z, mask, cfg):
    h, w = mask.shape
    yy, xx = np.where(mask)
    top, bottom = float(yy.min()), float(yy.max() + 1)
    xc = (float(xx.max()) + 1 + float(xx.min())) / 2
    scale = (bottom - top) / 1.048
    cx = number(cfg.get("axis", xc), 0, w, "axis")
    unit = number(cfg.get("scale", scale), 12, w * 10, "normal pixels per unit")
    anchors = cfg.get("rows", [[-0.432, bottom], [0.616, top]])
    if not isinstance(anchors, list) or not 2 <= len(anchors) <= 24:
        raise ValueError("Give vertical alignment rows from chin to crown")
    knots = np.asarray([vector(v, 2, "normal anchor [z,row]") for v in anchors])
    if (
        np.any(np.diff(knots[:, 0]) < 0.002)
        or np.any(np.diff(knots[:, 1]) >= 0)
        or knots[0, 1] > h
        or knots[-1, 1] < 0
        or knots[-1, 0] <= knots[0, 0]
    ):
        raise ValueError("Increasing local Z must correspond to decreasing image rows inside the crop")
    plus = np.asarray(cfg.get("widths", []), dtype=float)
    if plus.size:
        if (
            plus.ndim != 2
            or not np.isfinite(plus).all()
            or not 2 <= len(plus) <= 24
            or plus.shape[1] != 2
            or np.any(np.diff(plus[:, 0]) < 0.002)
            or np.any(plus[:, 1] < unit * 0.5)
            or np.any(plus[:, 1] > unit * 2)
        ):
            raise ValueError("Give rows [z,pixels per unit] for the horizontal registration")
        unit_map = section(plus, z)[..., 0]
    else:
        unit_map = unit
    u = cx + x * unit_map
    v = section(knots, z)[..., 0]
    keep = (u >= 0.5) & (v >= 0.5) & (u < w - 0.5) & (v < h - 0.5) & (z > knots[0, 0]) & (z < knots[-1, 0])
    if not np.isfinite(u).all():
        raise ValueError("Invalid normal registration")
    return u, v, keep, dict(axis=cx, scale=unit, rows=knots.tolist(), widths=plus.tolist())


def _smooth(values, count):
    q = values
    for _ in range(count):
        a = np.pad(q, 1, mode="edge")
        q = (4 * q + a[1:-1, 2:] + a[1:-1, :-2] + a[2:, 1:-1] + a[:-2, 1:-1]) / 8
    return q


def _normal_view(normals, mask):
    a = np.clip(np.rint((normals + 1) * 127.5), 0, 255).astype(np.uint8)
    a[~mask] = [27, 34, 46]
    return a


def fit(project, cfg, params, out=None):
    input.validate(
        cfg,
        (
            "axis",
            "rows",
            "scale",
            "widths",
            "resolution",
            "radius",
            "limit",
            "amount",
            "green",
            "smooth",
            "robust",
            "polish",
            "ignore",
            "floor",
            "anchors",
        ),
    )
    ref = next((r for r in project.refs if r["id"] == cfg["id"]), {})
    if ref and (
        basis(ref.get("view", "front"))[2] @ basis("front")[2] < 0.999
        or abs(basis(ref.get("view", "front"))[0][2]) > 0.002
    ):
        raise ValueError("Use a frontal unrolled normal map of the head")
    if ref and (scope := project.scope(ref)) and "face" not in scope:
        raise ValueError("Choose a face normal map")
    rgb, mask, stamp = input.load(project, cfg, True)
    if mask.sum() < 128:
        raise ValueError("Normal map coverage is too small")
    normal, trust, stats = integrate.decode(
        rgb, mask, cfg.get("green", "up"), number(cfg.get("floor", 0.24), 0.12, 0.68, "floor")
    )
    stats["closure"] = integrate.curl_error(normal, trust)
    # Fit from the unmodified analytic face each time. Repeating a call cannot stack corrections.
    base = {k: v for k, v in params.items() if k != "normal_fit"}
    skin = _sculpt(base)
    res = integer(cfg.get("resolution", 8), 3, 14, "normal resolution")
    x, z, step = field.grid(res)
    u, v, inside, registration = _align(x, z, mask, cfg)
    n = integrate.sample(normal, u, v)
    n /= np.maximum(1e-7, np.linalg.norm(n, axis=2, keepdims=True))
    w = np.clip(integrate.sample(trust, u, v), 0, 1)
    rx = skin.dims(z)[0]
    c = np.sqrt(np.maximum(0, 1 - (x / np.maximum(0.0001, rx)) ** 2))
    support = inside & (c > 0.28) & (z < 0.61) & (z > -0.429)
    w *= support * field.fade(c)
    ignore = cfg.get("ignore", [])
    if not isinstance(ignore, list) or len(ignore) > 64:
        raise ValueError("Use up to 64 small exclusion rectangles")
    for rect in ignore:
        a, b, width, height = vector(rect, 4, "ignore rectangle")
        if min(width, height) <= 0:
            raise ValueError("Use positive exclusion dimensions")
        w[(u >= a) & (u < a + width) & (v >= b) & (v < b + height)] = 0
    if np.count_nonzero(w > 0.15) < 0.16 * support.size:
        raise ValueError("Too few reliable facial normals. Check the crop, color space and orientation")
    depth = -skin.surface(x, z)
    # Calibrate the channel signs using broad left/right and forehead gradients.
    # A map for tangent-space material detail does not contain global head curvature.
    left = (x < -0.13) & (w > 0.15)
    right = (x > 0.13) & (w > 0.15)
    up = (z > 0.35) & (w > 0.15)
    down = (z < -0.19) & (w > 0.15)
    if not all(np.any(t) for t in (left, right, up, down)):
        raise ValueError("Include forehead, cheeks and chin in the face normal view")
    horizontal = float(np.median(n[right, 0]) - np.median(n[left, 0]))
    vertical = float(np.median(n[up, 1]) - np.median(n[down, 1]))
    if horizontal < 0.20:
        raise ValueError("Check red orientation or map space. Use camera-space face normals")
    if vertical < 0.16:
        raise ValueError("Check green orientation. Try green up/down as appropriate")
    stats["axis_contrast"] = dict(right_minus_left=horizontal, upper_minus_lower=vertical)
    # Merge paired gradients in local coordinates before the solve. The parametric
    # eye, jaw and lid construction uses mirrored frames.
    reverse = n[:, ::-1, :] * [-1, 1, 1]
    combine = w + w[:, ::-1]
    direction = n * w[..., None] + reverse * w[:, ::-1, None]
    norm = np.linalg.norm(direction, axis=2)
    pair = np.minimum(1, combine * 0.57) * np.clip(norm / np.maximum(combine, 1e-6), 0, 1)
    direction /= np.maximum(1e-6, norm[..., None])
    settings = dict(
        radius=number(cfg.get("radius", 0.046), 0.009, 0.22, "anchor radius"),
        smooth=number(cfg.get("smooth", 0.10), 0.005, 1.0, "smoothing"),
        robust=number(cfg.get("robust", 0.38), 0.06, 3.0, "robustness"),
    )
    delta, steps = integrate.reconstruct(direction, pair, depth, step, **settings)
    delta = _smooth(delta, integer(cfg.get("polish", 3), 0, 32, "polish iterations"))
    limit = number(cfg.get("limit", 0.032), 0.0005, 0.08, "depth limit")
    amount = number(cfg.get("amount", 0.82), 0.01, 1.0, "normal amount")
    delta = limit * np.tanh(delta / limit)
    if "anchors" in cfg:
        from .anchors import profile

        correction, stats["anchors"] = profile(
            project, cfg["anchors"], "face", x, z, depth + amount * field.fade(c) * delta, c
        )
        delta = np.clip(delta + correction, -0.08, 0.08)
    # Taper the correction at the top, chin and support boundary.
    delta *= np.clip((z + 0.43) / 0.045, 0, 1) * np.clip((0.616 - z) / 0.055, 0, 1)
    encoded = field.encode(delta[:, 9 * res :], res, stamp["sha256"], amount)
    fitted = _sculpt(dict(base, normal_fit=encoded))
    after = -fitted.surface(x, z)
    actual = after - depth
    if "anchors" in stats:
        h = stats["anchors"]
        measured = np.interp(h["heights"], z[::-1, 0], np.max(np.where(c > 0.25, after, -2), axis=1)[::-1])
        h.update(after=measured.tolist(), after_rms=float(np.mean((measured - h["expected"]) ** 2) ** 0.5))
    old = integrate.angular(depth, n, w, step)
    new = integrate.angular(after, n, w, step)
    stats.update(
        source=stamp,
        registration=registration,
        before=old,
        after=new,
        step=step,
        solver=steps,
        parameters=dict(settings, amount=amount, limit=limit),
        max_displacement=float(np.max(np.abs(actual))),
        rms_displacement=float(np.sqrt(np.mean(actual[w > 0.15] ** 2))),
        fraction_used=float(np.mean(w[support] > 0.15)),
        symmetric=True,
    )
    if new["mean"] >= old["mean"] - 1e-5:
        stats["warning"] = "No measurable agreement gain. Recheck alignment before use."
    if out:
        actual_color = np.clip(
            np.stack(
                [0.34 + actual / limit, 0.69 - np.abs(actual) / limit * 0.55, 0.62 - actual / limit], 2
            )
            * 255,
            0,
            255,
        ).astype(np.uint8)
        actual_color[~support] = [27, 34, 46]
        tiles = [
            ("MAP / REGISTERED", _normal_view(n, w > 0.15)),
            ("ORIGINAL", _normal_view(integrate.gradients(depth, step), support)),
            ("FITTED", _normal_view(integrate.gradients(after, step), support)),
            ("OFFSET / WARM IS NEAR", actual_color),
        ]
        png(out / "normals.png", board(tiles, 4, 240, aspect=0.82))
        png(out / "confidence.png", np.repeat((w * 255).round().astype(np.uint8)[:, :, None], 3, axis=2))
    return encoded, stats
