# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded edits in construction space. Rebuild meshes and landmarks together."""

from fnmatch import fnmatchcase

import numpy as np

from ..character.geometry import rotation
from ..character.pose import angles, pivot
from ..spec import integer, keys, number, vector

# Yaw in head space for close-ups. Other shots use the assembly's unposed axes.
SHOTS = {
    "front": 0,
    "left": -45,
    "right": 45,
    "three_l": -30,
    "three_r": 30,
    "profile": 80,
    "profile_l": -80,
    "upper_l": -45,
    "upper": 0,
    "upper_r": 45,
    "steep_l": -45,
    "steep": 0,
    "steep_r": 45,
    "high_l": -45,
    "high_r": 45,
    "low_l": -45,
    "low_r": 45,
    "bare": 0,
    "bare_l": -45,
    "bare_r": 45,
    "full": 0,
    "turn": 28,
    "back": 162,
    "side": 82,
    "rear_l": -145,
    "torso": 0,
    "hem": -18,
    "eyes": 0,
}
PITCH = {"upper": 35, "steep": 45, "high": 20, "low": -15}


def elevated(views):
    return [(SHOTS[k], PITCH[k.split("_")[0]]) for k in views if k.split("_")[0] in ("upper", "steep")]


WIDE = {"full", "turn", "back", "side", "rear_l", "torso", "hem"}
DEFAULTS = {
    "face_line": 1,
    "hair_line": 1,
    "cloth_line": 1,
    "softness": 0,
    "contact": 0,
    "gradient": 0,
    "shade": 1,
    "shine": 1,
    "far_eye": 0,
    "chin": 0,
    "shoulders": 1,
    "waist": 1,
    "stance": 1,
    "calves": 1,
}


def style_lock(rows, twist, edit):
    """Fit width to left/right outline strokes at the guide knots, or edit a single named lock."""
    keys(edit, ("tip", "bend", "width", "taper", "roll", "edges", "fork"), location="lock edit")
    n = len(rows)
    t = np.linspace(0, 1, n)
    if "edges" in edit:
        # [left x, right x, z] in the lock's (possibly mirrored) plane. Retain authored depth.
        edge = edit["edges"]
        if not isinstance(edge, list) or len(edge) != n:
            raise ValueError(f"Use {n} outline pairs at the existing control rows")
        lo, hi, z = np.asarray([vector(e) for e in edge]).T
        if np.any(hi < lo) or np.any(hi - lo > 1.5) or np.any(hi[1:-1] <= lo[1:-1]):
            raise ValueError("Invalid drawn lock widths")
        rows[:, 0] = (lo + hi) * 0.5
        rows[:, 2] = z
        rows[:, 3] = (hi - lo) * 0.5
    for k, f in [("tip", t * t * (3 - 2 * t)), ("bend", 4 * t * (1 - t))]:
        offset = np.array(vector(edit.get(k, [0, 0, 0])))
        if np.linalg.norm(offset) > 0.32:
            raise ValueError("Move a lock by at most 0.32 local units")
        rows[:, :3] += offset * f[:, None]
    rows[:, 3:] *= (
        number(edit.get("width", 1), 0.45, 1.55) * (1 + t * (number(edit.get("taper", 1), 0.35, 1.6) - 1))
    )[:, None]
    if np.any(np.linalg.norm(np.diff(rows[:, :3], axis=0), axis=1) < 1e-5):
        raise ValueError("Adjacent hair controls must differ")
    twist = np.asarray(twist) + t * number(edit.get("roll", 0), -70, 70)
    fork = None
    if "fork" in edit:
        v = np.array(vector(edit["fork"]))
        if not 0.015 <= np.linalg.norm(v) <= 0.34 or n < 4:
            raise ValueError("Forks need a nonzero shift and at least four controls")
        i = max(0, n - 4)
        fork = rows[i:, :4].copy()
        fork[:, :3] += np.linspace(0, 1, len(fork))[:, None] ** 1.6 * v
        fork[:, 3] *= [0.13, 0.29, 0.39, 0]
    return rows, twist, fork


def framing(row, shot):
    if shot not in SHOTS:
        raise ValueError("Unknown studio shot " + str(shot))
    figure = row.get("part") == "figure"
    face = shot not in WIDE
    if shot in {"full", "turn", "back", "side", "rear_l"}:
        center, span = ([0, 0, 5.0], 10.6) if figure else ([0, 0, -0.72], 4.15)
    elif shot == "torso":
        center, span = ([0, 0, 7.26 if figure else -1.12], 3.74)
    elif shot == "hem":
        center, span = ([0, 0, 4.86], 4.55)
        if not figure:
            raise ValueError("Hem view requires a full figure")
    else:
        center, span = ([0, -0.005, 8.992 if figure else 0.092], 1.59)
        if shot == "eyes":
            span = 0.935
            center[2] -= 0.064
    pitch = PITCH.get(shot.split("_")[0], 0)
    orient = rotation([0, 0, SHOTS[shot]]) @ rotation([-pitch, 0, 0])
    if face:
        mat = rotation(angles(row))
        center = pivot(row) + mat @ (np.array(center) - pivot(row))
        orient = mat @ orient
    return np.asarray(center), span, orient


def map_parts(g, names, fn):
    inv = np.linalg.inv(g.basis)

    def convert(p):
        return g.world(fn((np.asarray(p) - g.offset) @ inv.T))

    for name in names:
        piece = g.pieces[name]
        piece.points = convert(piece.points)
        piece.pivot = convert(piece.pivot[None])[0]
    for key, owner in g.owners.items():
        if owner in names:
            g.pins[key] = convert([g.pins[key]])[0].tolist()


def redline(g, row, rule, face_only):
    """A patch refers to pixels on a locked studio render, never to hidden scene selections."""
    fields = ("match", "view", "size", "start", "end", "radius")
    keys(rule, (*fields, "protect"), fields, "redline")
    shot = rule["view"]
    size = integer(rule["size"], 96, 4096, "image width")
    radius = number(rule["radius"], 2, size * 0.38, "radius")
    protect = rule.get("protect", [])
    if not isinstance(protect, list) or len(protect) > 24:
        raise ValueError("At most 24 protected points")
    pts = np.array([vector(pt, 2) for pt in [rule["start"], rule["end"], *protect]])
    if np.any(pts < 0) or np.any(pts > size):
        raise ValueError("Redline points outside the drawing")
    shift = pts[1] - pts[0]
    if not 0 < np.linalg.norm(shift) <= radius * 0.50:
        raise ValueError("Use a nonzero correction within half the brush radius")
    pattern = rule["match"]
    if not isinstance(pattern, str) or not pattern or len(pattern) > 96 or pattern[0] in "*?":
        raise ValueError("Specify the local part or a narrow pattern such as Hair.Crest")
    targets = {k for k in g.pieces if fnmatchcase(k, pattern)}
    if face_only and not targets:
        return
    if not targets:
        raise ValueError("No part for redline " + pattern)
    # Before pose the face and roots are in their unturned rest frame.
    if any(k.startswith(("Hair.", "Face.")) != (shot not in WIDE) for k in targets):
        raise ValueError("Use head views for face/hair and body views for clothing")
    center, span, mat = framing({**row, "outfit": {}}, shot)
    screen = np.stack([mat[:, 0], -mat[:, 2]], axis=1)

    def falloff(r):
        v = np.clip(1 - r, 0, 1)
        return v * v * (3 - 2 * v)

    def weights(p):
        pixels = (p - center) @ screen * (size / span) + size / 2
        w = falloff(np.linalg.norm(pixels - pts[0], axis=1) / radius)
        for pin in pts[2:]:
            w *= 1 - falloff(np.linalg.norm(pixels - pin, axis=1) / (radius * 0.52))
        return w

    inv = np.linalg.inv(g.basis)
    if all(weights((g.pieces[k].points - g.offset) @ inv.T).max() < 0.05 for k in targets):
        raise ValueError("Redline missed the selected part or is fully protected")
    delta = (screen @ shift) * span / size
    map_parts(g, targets, lambda p: p + weights(p)[:, None] * delta)


def sculpt(g, row, face_only=False):
    art = keys(row["art"], (*DEFAULTS, "redlines"), location="art controls")
    for k in ("face_line", "hair_line", "cloth_line", "shine"):
        number(art.get(k, 1), 0, 2.25, k)
    for k in ("softness", "shade", "far_eye", "chin", "contact", "gradient"):
        number(art.get(k, DEFAULTS[k]), 0, 1, k)
    body = ("shoulders", "waist", "stance", "calves")
    b = {k: number(art.get(k, 1), 0.83, 1.17, k) - 1 for k in body}
    if any(b.values()) and not face_only:
        if row.get("part") != "figure":
            raise ValueError("Body shaping needs a figure")

        def proportions(p):
            q = p.copy()
            z = p[:, 2]

            # Smooth stations keep the clothing layers, buttons and cuffs together.
            def window(mid, half):
                return np.maximum(0, 1 - ((z - mid) / half) ** 2) ** 2

            q[:, 0] *= 1 + b["shoulders"] * window(7.80, 0.62) + b["waist"] * window(6.50, 0.73)
            q[:, 1] *= 1 + b["waist"] * 0.68 * window(6.50, 0.73)
            return q

        map_parts(g, {k for k in g.pieces if not k.startswith(("Hair.", "Face."))}, proportions)

        def legs(p):
            q = p.copy()
            z = p[:, 2]
            blend = np.maximum(0, 1 - ((z - 2.5) / 1.19) ** 2) ** 2
            s = np.sign(p[:, 0])
            q[:, 0] += b["stance"] * s * 0.764 * np.clip((5.8 - z) / 4, 0, 1) ** 1.3
            q[:, 0] += b["calves"] * blend * (p[:, 0] - 0.697 * s)
            q[:, 1] += b["calves"] * blend * p[:, 1]
            return q

        map_parts(g, {k for k in g.pieces if k in {"Tights.L", "Tights.R"} or k.startswith("Boot.")}, legs)
    edits = art.get("redlines", [])
    if not isinstance(edits, list) or len(edits) > 16:
        raise ValueError("Use up to 16 redlines")
    for item in edits:
        redline(g, row, item, face_only)
