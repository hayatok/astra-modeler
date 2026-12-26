# SPDX-License-Identifier: GPL-3.0-or-later
"""Reshape a silhouette with independent width, depth and center stations along Z."""

import fnmatch

import numpy as np

from ..spec import boolean_flags, identifier, keys, vector
from .geometry import section


def profile(spec):
    keys(spec, ("rows", "pivot", "bilateral"), ("rows",), "proportions")
    boolean_flags(spec, "bilateral")
    pivot = np.array(vector(spec.get("pivot", [0, 0]), 2))
    bilateral = spec.get("bilateral", False)
    controls = spec["rows"]
    if not isinstance(controls, list) or not 2 <= len(controls) <= 64:
        raise ValueError("Give 2 to 64 rows of [Z, width factor, depth factor, dX, dY, new Z]")
    rows = np.array([vector(r, 6, "proportion row") for r in controls])
    if np.any(np.diff(rows[:, [0, 5]], axis=0) < 1.0e-7):
        raise ValueError("Both input and destination heights must increase")
    if np.any((rows[:, 1:3] < 0.2) | (rows[:, 1:3] > 5)):
        raise ValueError("Use width and depth factors from .2 to 5")

    def field(xyz):
        before = np.asarray(xyz, float)
        z = before[:, 2]
        stations = section(rows, z)
        sign = np.ones((len(z), 2))
        if bilateral:
            active = (stations[:, 0] != 1.0) | (stations[:, 2] != 0.0)
            xs = before[active, 0]
            if xs.size and np.min(xs) <= 0 <= np.max(xs):
                raise ValueError("Bilateral profiles require the reshaped portion on one side of X=0")
            sign[:, 0] = np.sign(before[:, 0])
        origin = pivot * sign
        xy = before[:, :2]
        out = before.copy()
        out[:, :2] += (xy - origin) * (stations[:, :2] - 1) + stations[:, 2:4] * sign
        if not np.array_equal(rows[:, 0], rows[:, 5]):
            # Beyond the end stations preserve slopes of one, extending the boundary translation.
            out[:, 2] = stations[:, 4] + (z - np.clip(z, rows[0, 0], rows[-1, 0]))
        if bilateral and np.any(out[active, 0] * before[active, 0] <= 0):
            raise ValueError("Proportions would cross the mirror plane")
        return out

    return field


def filters(spec):
    if not isinstance(spec, list) or len(spec) > 24:
        raise ValueError("Use up to 24 proportion profiles")
    for data in spec:
        if not isinstance(data, dict):
            raise ValueError("Expected a profile with match and rows")
        params = dict(data)
        if "scan_id" in params:
            identifier(params.pop("scan_id"))
        names = params.pop("match", None)
        names = [names] if isinstance(names, str) else names
        if (
            not isinstance(names, list)
            or not 1 <= len(names) <= 64
            or any(not isinstance(n, str) or not n or len(n) > 96 for n in names)
        ):
            raise ValueError("Specify one or more local part name patterns")
        yield names, profile(params), params.get("bilateral", False)


def apply(frame, spec):
    # Work in assembly space. Changing global origin, rotation or size does not affect the fit.
    inverse = np.linalg.inv(frame.basis)
    for names, field, bilateral in filters(spec):
        affected = set()
        for pattern in names:
            selected = [k for k in frame.pieces if fnmatch.fnmatchcase(k, pattern)]
            if not selected:
                raise ValueError(f"No generated character part matches {pattern}")
            affected.update(selected)
        for key in sorted(affected):
            piece = frame.pieces[key]
            piece.points = frame.world(field((piece.points - frame.offset) @ inverse.T))
            p = (piece.pivot - frame.offset) @ inverse.T
            if not bilateral or p[0] != 0:
                piece.pivot = frame.world(field(p[None])[0])
        for key, pt in frame.pins.items():
            if frame.owners[key] in affected:
                src = (np.array(pt) - frame.offset) @ inverse.T
                frame.pins[key] = frame.world(field(src[None])[0]).tolist()
