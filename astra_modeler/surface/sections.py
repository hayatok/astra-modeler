# SPDX-License-Identifier: GPL-3.0-or-later
"""Scan aligned orthographic drawings and turn supported cross-sections into a loft or a profile."""

import csv
import math
from fnmatch import fnmatchcase

import numpy as np

from ..images import png
from ..panels import board
from ..projection import basis
from ..spec import boolean_flags, identifier, integer, keys, number, vector
from . import input

PANELS = ("front", "side", "back")
DIRECTIONS = {"front": "front", "side": "right", "back": "back"}


def _run(row, probe, gap):
    """Choose the run through the part. Do not bridge free space between sleeves and skirt."""
    ids = np.flatnonzero(row)
    if not len(ids):
        return None
    jumps = np.flatnonzero(np.diff(ids) > gap + 1) + 1
    starts = ids[np.r_[0, jumps]]
    ends = 1 + ids[np.r_[jumps, len(ids)] - 1]
    use = (starts <= probe) & (ends > probe) & ((ends - starts) >= 3)
    if not use.any():
        return None
    i = int(np.argmax(use))
    a, b = int(starts[i]), int(ends[i])
    # Contact with the crop edge is ambiguous, never a measured edge.
    if not a or b == len(row):
        return None
    return a, b


def _view(project, cfg, key, part):
    input.validate(cfg, ("axis", "baseline", "scale", "probe", "bridge", "skip", "vertical_scale"))
    chosen = dict(cfg)
    chosen.setdefault("components", "all")
    rgb, mask, stamp = input.load(project, chosen)
    ref = next(r for r in project.refs if r["id"] == cfg["id"])
    if (scope := project.scope(ref)) and part not in scope:
        raise ValueError("A drawing does not cover the selected part: " + cfg["id"])
    axes = basis(DIRECTIONS[key])
    h, w = mask.shape
    if "crop" not in cfg and not np.allclose(axes, basis(ref.get("view", "front")), atol=1e-6, rtol=0):
        raise ValueError("Use an orthographic " + DIRECTIONS[key] + " panel")
    scale = number(cfg.get("scale", ref.get("scale")), 1e-5, 1e6, "pixels per unit")
    vertical = number(cfg.get("vertical_scale", scale), 1e-5, 1e6, "vertical pixels per unit")
    same = ref.get("crop") == cfg.get("crop", ref.get("crop"))
    if not same and not {"axis", "scale", "baseline"} <= cfg.keys():
        raise ValueError("Set axis, scale and baseline explicitly for a new crop")
    center = vector(ref.get("center", [0, 0, 0]))
    axis = number(cfg.get("axis", float(w / 2 - scale * (axes[0] @ center))), -1e6, 1e6, "axis pixel")
    base = number(cfg.get("baseline", float(h / 2 + vertical * center[2])), -1e6, 1e6, "Z zero row")
    probe = cfg.get("probe", axis)
    if isinstance(probe, list):
        if not 2 <= len(probe) <= 64:
            raise ValueError("Give 2 to 64 rows [Z,probe X]")
        probe = np.asarray([vector(r, 2) for r in probe])
        if np.any(np.diff(probe[:, 0]) <= 0):
            raise ValueError("Probe heights must increase")
        xs = np.interp((base - np.arange(h) - 0.5) / vertical, probe[:, 0], probe[:, 1])
    else:
        xs = np.full(h, number(probe, 0, w, "probe pixel"))
    gap = integer(cfg.get("bridge", 1), 0, 64, "allowed holes")
    skip = cfg.get("skip", [])
    if not isinstance(skip, list) or len(skip) > 64:
        raise ValueError("Use up to 64 skip ranges")
    excluded = np.zeros(h, bool)
    for band in skip:
        first, last = vector(band, 2, "skip rows")
        if not 0 <= first < last <= h:
            raise ValueError("Invalid skip range")
        excluded[int(first) : int(last)] = True
    edges = np.full((h, 2), np.nan)
    for i in np.flatnonzero(~excluded):
        pair = _run(mask[i], xs[i], gap)
        if pair is None:
            continue
        edges[i] = (np.asarray(pair) - axis) / scale
        if key == "back":
            edges[i] = -edges[i, ::-1]
    stamp.update(axis=axis, baseline=base, scale=scale, vertical_scale=vertical, bridge=gap)
    return dict(edges=edges, stamp=stamp, preview=rgb, probe=xs)


def _rms(rows):
    return float(np.sqrt(np.mean(rows**2)))


def _smooth(values, radius):
    if not radius:
        return values.copy()
    coords = np.arange(-radius, radius + 1)
    weights = np.exp(-0.5 * (coords / max(1, radius * 0.52)) ** 2)
    weights /= weights.sum()
    return np.stack(
        [np.convolve(np.pad(col, radius, mode="edge"), weights, mode="valid") for col in values.T], axis=1
    )


def _bands(z, mask):
    changes = np.diff(np.r_[False, mask, False].astype(np.int8))
    return [
        [float(z[i]), float(z[j - 1])]
        for i, j in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1))
    ]


def _sample(view, z):
    c = view["stamp"]
    row = np.floor(c["baseline"] - z * c["vertical_scale"]).astype(int)
    ok = (row >= 0) & (row < len(view["edges"]))
    out = np.full((len(z), 2), np.nan)
    out[ok] = view["edges"][row[ok]]
    return out, row


def _render(view, key, rows, flags):
    src = view["preview"].copy()
    h, w = src.shape[:2]
    for r, flag in zip(rows, flags):
        if not 0 <= r < h:
            continue
        endpoints = view["edges"][r]
        if not np.isfinite(endpoints).all():
            continue
        c = view["stamp"]
        for x in endpoints:
            x = round(x * c["scale"] * (-1 if key == "back" else 1) + c["axis"])
            src[r, max(0, x - 2) : min(w, x + 3)] = [250, 91, 31] if flag else [13, 206, 147]
        center = round(view["probe"][r])
        if 0 <= center < w and r % 9 < 4:
            src[r, center] = [246, 193, 57]
    return src


def measure(project, config, out=None):
    keys(
        config,
        (
            "id",
            "part",
            "front",
            "side",
            "back",
            "span",
            "count",
            "smooth",
            "disagreement",
            "max_gap",
            "loft",
            "fit",
            "diagnostic",
            "anchors",
            "creases",
            "fit_lining",
        ),
        ("id", "front", "side", "span"),
        "cross-section scan",
    )
    boolean_flags(config, "diagnostic", "fit_lining")
    if config.get("fit_lining") and (
        not isinstance(config.get("fit"), dict) or config["fit"].get("target") != "Skirt.Shell"
    ):
        raise ValueError("Use fit_lining only with a fitted Skirt.Shell")
    label = identifier(config["id"])
    part = config.get("part")
    if part and part not in project.parts:
        raise ValueError("Unknown part " + str(part))
    lo, hi = vector(config["span"], 2, "measurement limits")
    if hi - lo < 1e-6:
        raise ValueError("Choose an increasing Z band")
    views = {k: _view(project, config[k], k, part) for k in PANELS if k in config}
    used = set()
    for view in views.values():
        stamp = view["stamp"]
        token = (stamp["sha256"], tuple(stamp["crop"] or ()))
        if token in used:
            raise ValueError("Choose a different panel for every direction")
        used.add(token)
    m = views["front"]["stamp"]
    first, last = (
        math.floor(m["baseline"] - hi * m["vertical_scale"]),
        math.floor(m["baseline"] - lo * m["vertical_scale"]),
    )
    if first < 0 or last >= len(views["front"]["edges"]) or last - first < 7:
        raise ValueError("Measure at least eight full horizontal rows inside the front panel")
    # Sample every front image row once. Side and rear correspondence is by
    # physical Z, not a fraction of the crop or a nearest mesh vertex.
    z = (m["baseline"] - np.arange(last, first - 1, -1) - 0.5) / m["vertical_scale"]
    samples = {k: _sample(v, z) for k, v in views.items()}
    front = samples["front"][0]
    side = samples["side"][0]
    back = samples.get("back", (None,))[0]
    count = integer(config.get("count", min(14, len(z))), 2, min(len(z), 60), "profile controls")
    sigma = integer(config.get("smooth", 3), 0, 32, "smooth radius in front rows")
    limit = number(config.get("disagreement", 0.10), 0.005, 0.8, "back disagreement")
    gap = number(config.get("max_gap", 0.075), 0, 0.45, "largest interpolated band")
    mismatch = np.zeros(len(z))
    if back is not None:
        size = np.maximum(np.ptp(front, axis=1), np.ptp(back, axis=1))
        mismatch = np.max(np.abs(front - back), axis=1) / np.maximum(1e-12, size)
    center = front if back is None else (front + back) / 2
    measured = np.column_stack((center, side))
    good = np.isfinite(measured).all(1) & (mismatch <= limit)
    # Large edge jumps usually mean an occluder has joined the silhouette.
    jump = np.zeros(len(z), bool)
    for panel, (a, _) in samples.items():
        sz = np.maximum(1e-8, np.ptp(a, axis=1))
        q = np.max(np.abs(np.diff(a, axis=0)), axis=1)
        change = (q > 0.15 * np.maximum(sz[1:], sz[:-1])) & (q > 4 / views[panel]["stamp"]["scale"])
        jump[:-1] |= change
        jump[1:] |= change
    good &= ~jump
    missing = _bands(z, ~good)
    broken = any(b - a + 1 / m["vertical_scale"] > gap * (hi - lo) + 1e-8 for a, b in missing)
    blocked = jump.any() or good.sum() < max(6, 0.80 * len(z)) or broken or not good[0] or not good[-1]
    report = dict(
        id=label,
        part=part,
        views={k: v["stamp"] for k, v in views.items()},
        total=len(z),
        measured=int(good.sum()),
        rejected=int((~good).sum()),
        jump_rows=int(jump.sum()),
        disagreement_rows=int((mismatch > limit).sum()),
        missing=missing,
        blocked=bool(blocked),
        status="check_occlusion" if blocked else "ready",
        fit_lining=config.get("fit_lining", False),
    )
    if back is not None and np.isfinite(mismatch).any():
        report["median_rear_error"] = float(np.nanmedian(mismatch))
    if out is not None:
        png(
            out / (label + "-scan.png"),
            board(
                [(k.upper(), _render(v, k, samples[k][1], ~good)) for k, v in views.items()],
                3,
                304,
                aspect=0.78,
            ),
        )
        with (out / (label + ".csv")).open("x", encoding="utf8", newline="") as stream:
            file = csv.writer(stream)
            file.writerow(
                [
                    "local_z",
                    *(k + "_" + s for k in views for s in ("row", "min", "max")),
                    "rear_ratio",
                    "used",
                ]
            )
            for i, height in enumerate(z):
                values = [value for edges, rows in samples.values() for value in (int(rows[i]), *edges[i])]
                file.writerow(
                    [
                        height,
                        *[v if np.isfinite(v) else "" for v in values],
                        mismatch[i] if back is not None and np.isfinite(mismatch[i]) else "",
                        int(good[i]),
                    ]
                )
    if blocked:
        report["request"] = {
            "kind": "normal_sheet",
            "part": part,
            "reason": "A long missing band, an edge jump or inconsistent views. Isolate the component and review the crops.",
        }
        return report, None
    # Only bridge bounded, short gaps. Never invent a missing waist or hem.
    edges = np.stack([np.interp(z, z[good], v[good]) for v in measured.T], axis=1)
    filtered = _smooth(edges, sigma)
    zc = np.linspace(z[0], z[-1], count)
    stations = np.stack([np.interp(zc, z, v) for v in filtered.T], axis=1)
    path = np.column_stack(
        [
            stations[:, :2].mean(1),
            stations[:, 2:].mean(1),
            zc,
            np.ptp(stations[:, :2], axis=1) / 2,
            np.ptp(stations[:, 2:], axis=1) / 2,
        ]
    )
    if np.any(path[:, 3:] <= 1e-6):
        raise ValueError("Collapsed profile")
    if "anchors" in config:
        from .anchors import garment

        report["unanchored"] = path.tolist()
        path, report["anchors"] = garment(project, config["anchors"], part, path)
    if "creases" in config:
        from .pleats import detect

        if (
            part != "skirt"
            or not isinstance(config.get("fit"), dict)
            or config["fit"].get("target") != "Skirt.Shell"
        ):
            raise ValueError("Normal creases require a fitted Skirt.Shell")
        report["crease_map"], report["creases"] = detect(
            views, samples, good, config["creases"], out, label
        )
    report.update(path=path.tolist(), band=[float(z[0]), float(z[-1])])
    return report, path


def loft(cfg, label, path):
    keys(cfg, ("name", "sides", "steps", "color", "thickness", "power", "smooth"), location="measured loft")
    shape = dict(
        kind="loft",
        name=cfg.get("name", label),
        sides=cfg.get("sides", 64),
        steps=cfg.get("steps", 2),
        smooth=cfg.get("smooth", True),
        path=path.tolist(),
        interpolation="linear",
    )
    shape.update({k: v for k, v in cfg.items() if k in ("power", "thickness", "color")})
    return shape


def _segments(frame, source):
    piece = frame.pieces.get(source)
    if piece is None:
        raise ValueError("Missing measured part " + str(source))
    points = (piece.points - frame.offset) @ np.linalg.inv(frame.basis).T
    pairs = np.asarray([(f[i - 1], v) for f in piece.faces for i, v in enumerate(f)], np.int32)
    p, q = points[pairs[:, 0]], points[pairs[:, 1]]
    keep = np.abs(q[:, 2] - p[:, 2]) > 1e-10
    return p[keep], q[keep]


def cross_section(frame, source, z):
    a, b = _segments(frame, source)
    delta = b - a
    floor = np.minimum(a[:, 2], b[:, 2])
    ceil = np.maximum(a[:, 2], b[:, 2])
    result = []
    for v in z:
        ok = (floor <= v) & (ceil >= v)
        if not np.any(ok):
            raise ValueError(f"Height {v:g} misses {source}. Adjust fit.source_span to the measured part")
        q = a[ok, :2] + ((v - a[ok, 2]) / delta[ok, 2])[:, None] * delta[ok, :2]
        r = q.min(0)
        s = q.max(0)
        result.append([*(r + s) * 0.5, v, *(s - r) * 0.5])
    return np.array(result)


def fit(frame, cfg, path):
    keys(
        cfg,
        (
            "target",
            "match",
            "strength",
            "source_span",
            "pin_below",
            "pin_above",
            "max_scale",
            "max_shift",
            "center",
        ),
        ("target", "match"),
        "profile fit",
    )
    boolean_flags(cfg, "center")
    names = cfg["match"] if isinstance(cfg["match"], list) else [cfg["match"]]
    if not any(fnmatchcase(cfg["target"], pat) for pat in names):
        raise ValueError("The measured part must be included in match")
    if any(not any(fnmatchcase(k, p) for k in frame.pieces) for p in names):
        raise ValueError("Every selected part needs a match")
    strength = number(cfg.get("strength", 0.80), 0.001, 1, "profile strength")
    max_scale = number(cfg.get("max_scale", 1.25), 1.001, 3, "maximum local scale")
    max_shift = number(cfg.get("max_shift", 0.09), 0, 1, "maximum local translation")
    lo, hi = vector(cfg.get("source_span", [float(path[0, 2]), float(path[-1, 2])]), 2, "height interval")
    if hi - lo < 1e-6:
        raise ValueError("Give an increasing source interval")
    z = np.linspace(lo, hi, len(path))
    current = cross_section(frame, cfg["target"], z)
    raw = path[:, 3:] / np.maximum(current[:, 3:], 1e-9)
    ratio = 1 + (np.clip(raw, 1 / max_scale, max_scale) - 1) * strength
    target = path[:, :2] if cfg.get("center", True) else current[:, :2]
    shift = np.clip(target - current[:, :2], -max_shift, max_shift) * strength
    move = shift + (1 - ratio) * current[:, :2]
    z1 = z + (path[:, 2] - z) * strength
    rows = np.column_stack((z, ratio, move, z1)).tolist()
    for name, idx in (("pin_above", len(rows)), ("pin_below", 0)):
        if name in cfg:
            height = number(cfg[name])
            if (idx and height <= max(z1[-1], z[-1])) or (not idx and height >= min(z[0], z1[0])):
                raise ValueError("Pinned heights must be outside the measurement band")
            rows.insert(idx, [height, 1, 1, 0, 0, height])
    return dict(match=names, rows=rows), dict(
        target=cfg["target"],
        clamped_scales=int(((raw > max_scale) | (raw < 1 / max_scale)).sum()),
        before_rms=_rms(current - path),
        before_size_rms=_rms(2 * (current[:, 3:] - path[:, 3:])),
        before=current.tolist(),
        sample_z=z1.tolist(),
    )
