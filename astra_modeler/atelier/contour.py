# SPDX-License-Identifier: GPL-3.0-or-later
"""Local form edits on Atelier design coordinates, with no dependences in the CLI."""

# These labels are also the vocabulary sent to Blender and to the agent.
FACE = {
    "cheek_front": "頬の前方への張り",
    "cheek_side": "頬の横幅",
    "jaw_side": "下顎の角の幅",
}
BODY = {
    "thigh_front": "腿の前側",
    "knee_front": "膝頭の張り",
    "knee_side": "膝の外側",
    "calf_outer": "ふくらはぎの外側",
    "calf_inner": "ふくらはぎの内側",
    "calf_back": "ふくらはぎの後ろ",
}
LABELS = {**FACE, **BODY}
LIMITS = {"face": 3.0, "body": 6.0}


def _band(value, start, peak, end):
    """Compact C1 shoulder on either side of an off-centre maximum."""
    from .geometry import ramp

    return ramp(value, start, peak) * ramp(value, end, peak)


def _cheek(coords, cfg, region):
    import numpy as np

    from .geometry import ramp

    x, y, v = coords.T
    outer = np.abs(x) / cfg["width"]
    # Leave the eyelids and the perioral region alone. The three fields have
    # different axes and support: moving the cheek forward should not inflate
    # its outline in the front orthographic camera.
    below = ramp(v, 126 + cfg["eye_level"], 134 + cfg["eye_level"])
    outside = ramp(outer, 13, 19)
    if region == "cheek_front":
        gain = _band(outer, 13, 22, 34) * ramp(y, -18, -36)
        return 1, -gain * below * _band(v, 124, 135, 146)
    if region == "cheek_side":
        gain = ramp(outer, 24, 35) * ramp(y, 6, -12) * below * _band(v, 124, 135, 147)
    else:
        gain = outside * ramp(outer, 15, 25) * ramp(y, 1, -13)
        gain *= _band(v, 137, 148, 158 + cfg["chin_length"] * 0.35)
    return 0, np.sign(x) * gain


def _leg(coords, region):
    import numpy as np

    from .body import LEG
    from .geometry import ramp

    # Read the centre and radii from the existing leg cage; this keeps front,
    # back, medial and lateral independent where the shin bends off-axis.
    x, y, v = coords.T
    table = np.array(LEG)
    cx, cy, width, depth = (np.interp(v, table[:, 0], col) for col in table.T[1:5])
    side = (np.abs(x) - cx) / width
    back = (y - cy) / depth
    if region == "thigh_front":
        # Body.Skin also contains the fingers, sometimes at upper-thigh height.
        near_leg = ramp(np.abs(side), 1.42, 1.06)
        return 1, -_band(v, 468, 527, 611) * ramp(-back, 0.12, 0.95) * near_leg
    if region == "knee_front":
        return 1, -_band(v, 591, 625, 660) * ramp(-back, 0.25, 0.95)
    if region == "knee_side":
        return 0, np.sign(x) * _band(v, 594, 637, 668) * ramp(side, 0.18, 0.94)
    if region == "calf_back":
        return 1, _band(v, 647, 724, 825) * ramp(back, 0.12, 0.92)
    if region == "calf_outer":
        return 0, np.sign(x) * _band(v, 653, 702, 791) * ramp(side, 0.15, 0.93)
    return 0, -np.sign(x) * _band(v, 664, 732, 816) * ramp(-side, 0.15, 0.93)


def refine(state, rule):
    import numpy as np

    region = rule["region"]
    face = region in FACE
    target = "Face.Head" if face else "Body.Skin"
    direction = rule["side"]
    changes = {}
    for name in [target, *rule.get("follow", [])]:
        piece = state.get(name)
        if name != target and piece.obj.get("astra_role") not in {"tights", "lining", "boot", "shorts"}:
            raise ValueError(f"{name}: use only a close-fitting leg layer")
        coords = piece.design
        if face:
            axis, weights = _cheek(coords, state.info["settings"]["face"], region)
        else:
            axis, weights = _leg(coords, region)
        if direction != "both":
            weights *= coords[:, 0] * (1 if direction == "L" else -1) > 0
        delta = weights * rule["mm"]
        active = np.abs(delta) > 0.00001
        if not active.any():
            raise ValueError(f"{name}: no vertices in {region}. Check the part and side.")
        piece.xyz[:, axis] += delta * 0.001
        changes[name] = dict(
            vertices=int(active.sum()),
            peak_mm=round(float(np.max(np.abs(delta))), 5),
            design_rows=[round(float(f(coords[active, 2])), 3) for f in (np.min, np.max)],
        )
    return dict(region=region, side=direction, requested_mm=rule["mm"], parts=changes)
