# SPDX-License-Identifier: GPL-3.0-or-later
"""Estimate vertical crease positions from camera-space normals on a flared skirt.

Angular correspondence is approximate. It uses an elliptical cross section, rejects grazing
samples and keeps a regular spacing prior. No view is inferred to be a hidden measurement.
"""

import numpy as np

from ..images import png
from ..panels import board
from ..spec import boolean_flags, integer, keys, number, vector
from . import integrate
from .briefs import NORMALS


def _band(view, key, rows, band, threshold):
    origin = view["stamp"]
    if origin["trust"] == "generated" and origin["kind"] not in NORMALS:
        raise ValueError("Crease estimation requires reviewed normal panels")
    edges = view["edges"][rows]
    if key == "back":
        edges = -edges[:, ::-1]
    t = np.linspace(-0.92, 0.92, 601)
    x = origin["axis"] + origin["scale"] * (
        edges.mean(1)[:, None] + np.ptp(edges, axis=1)[:, None] * 0.5 * t[None, :]
    )
    y = np.broadcast_to(rows[:, None] + 0.5, x.shape)
    samples = integrate.sample(view["preview"], x, y)
    rgb = np.median(samples, axis=0)
    n = rgb / 127.5 - 1
    length = np.linalg.norm(n, axis=1)
    if np.median(np.abs(length - 1)) > 0.25 or np.mean(n[:, 2] > 0.25) < 0.57:
        raise ValueError("Implausible normal field for creases. Check the source and mask")
    if np.median(n[-110:, 0]) - np.median(n[:110, 0]) < 0.2:
        raise ValueError("Normal red channel must point screen right")
    n /= np.maximum(length[:, None], 0.1)
    # A valley has opposing faces. Its red component drops from positive to negative.
    # Median over many rows suppresses a buckle, line aliasing and sporadic normal errors.
    d = n[:-8, 0] - n[8:, 0]
    peaks = (d >= threshold) & (d >= np.roll(d, 1)) & (d > np.roll(d, -1))
    peaks[[0, -1]] = False
    kept = []
    for j in np.argsort(-d):
        if peaks[j] and all(abs(j - k) > 23 for k in kept):
            kept.append(int(j))
    found = []
    for j in sorted(kept):
        c = j + 4
        if n[c, 2] < 0.16 or abs(length[c] - 1) > 0.43:
            continue
        degrees = float(np.degrees(np.arcsin(t[c])))
        theta = (degrees + {"front": 0, "side": 90, "back": 180}[key]) % 360
        confidence = float(min(1, d[j] / 0.44) * np.cos(np.radians(degrees)) ** 1.3)
        found.append(
            dict(
                view=key,
                band=band,
                angle=theta,
                drop=float(d[j]),
                confidence=confidence,
                x=float(x[len(rows) // 2, c]),
                y=float(y[len(rows) // 2, c]),
            )
        )
    return found


def detect(views, samples, good, params, folder, label):
    keys(params, ("count", "phase", "mirror", "weight", "threshold"), ("count",), "normal creases")
    boolean_flags(params, "mirror")
    if "back" not in views:
        raise ValueError("Use all three normal panels to place creases")
    count = integer(params["count"], 6, 32, "pleat count")
    phase = number(params.get("phase", 0.5), 0, 1, "offset in periods")
    strength = number(params.get("weight", 0.80), 0.01, 1, "crease guidance")
    threshold = number(params.get("threshold", 0.215), 0.08, 1.2, "normal edge strength")
    step = 360 / count
    if good.sum() < 36:
        raise ValueError("Use at least 36 visible rows to measure consistent creases")
    samples_by_view = {}
    hits = []
    tiles = []
    for key, (_, indices) in samples.items():
        rows = np.unique(indices[good])
        if len(rows) < 24:
            raise ValueError("Insufficient distinct rows for crease estimation")
        points = []
        for band, block in enumerate(np.array_split(rows, 3)):
            points.extend(_band(views[key], key, block, band, threshold))
        samples_by_view[key] = points
        hits.extend(points)
        if folder:
            src = views[key]["preview"].copy()
            for point in points:
                x, y = int(point["x"]), int(point["y"])
                src[max(0, y - 6) : y + 7, max(0, x - 6) : x + 7] = [23, 36, 48]
                src[max(0, y - 4) : y + 5, max(0, x - 4) : x + 5] = [255, 197, 62]
            tiles.append((key.upper(), src))
    if folder:
        png(folder / (label + "-creases.png"), board(tiles, 3, 304, aspect=0.78))
    if not hits:
        raise ValueError("No consistent crease edges in the chosen rows")
    points = np.array([item["angle"] for item in hits])
    trust = np.array([item["confidence"] for item in hits])
    bands = np.array([item["band"] for item in hits])
    initial = (np.arange(count) + phase) * step
    fit = []
    evidence = []
    for base in initial:
        for mode, angle in (("measured", points), ("mirrored", -points)):
            delta = ((angle - base + 180) % 360) - 180
            ok = np.abs(delta) <= 0.42 * step
            if len(set(bands[ok])) < 2 or (mode == "mirrored" and not params.get("mirror", False)):
                continue
            # Keep well supported repeats and de-emphasize grazes at an adjacent panel boundary.
            distance = delta[ok]
            w = trust[ok]
            pos = np.argsort(distance)
            median = distance[pos[np.searchsorted(w[pos].cumsum(), w.sum() * 0.5)]]
            strong = w / (1 + ((distance - median) / (0.16 * step)) ** 2)
            shift = float(distance @ strong / strong.sum()) * strength
            fit.append(float(base + np.clip(shift, -0.29 * step, 0.29 * step)))
            evidence.append(mode)
            break
        else:
            fit.append(float(base))
            evidence.append("regular")
    if evidence.count("measured") < max(4, int(0.4 * count)):
        raise ValueError("Creases disagree across normal bands. Check fold count and orientation")
    return dict(angles=fit, sources=[views[k]["stamp"]["sha256"] for k in views]), dict(
        samples=samples_by_view,
        uniform=initial.tolist(),
        fitted=fit,
        origin=evidence,
        measured=evidence.count("measured"),
        mirrored=evidence.count("mirrored"),
        regular=evidence.count("regular"),
    )


def wave_function(spec, count):
    keys(spec, ("angles", "sources"), ("angles",), "measured creases")
    angle = np.asarray(vector(spec["angles"], count, "crease angles"))
    if "sources" in spec and (
        not isinstance(spec["sources"], list)
        or len(spec["sources"]) > 3
        or any(not isinstance(s, str) or len(s) > 64 for s in spec["sources"])
    ):
        raise ValueError("Invalid crease sources")
    knots = np.r_[angle, angle[0] + 360]
    if np.min(np.diff(knots)) < 0.4 * 360 / count or np.max(abs(angle)) > 720:
        raise ValueError("Use ordered crease angles over one revolution")

    def wave(a):
        phase = (
            np.interp((np.degrees(a) - angle[0]) % 360 + angle[0], knots, np.arange(count + 1)) * 2 * np.pi
        )
        c = np.cos(phase)
        return 0.24 - 0.27 * c - 0.88 * np.exp(4.4 * (c - 1)) + 0.042 * np.sin(phase)

    return wave
