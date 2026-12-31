# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact, replayable displacement layers shared by body, clothes, morphs and rig."""

from math import hypot

from ..spec import boolean_flags, keys, number, vector

ATTRIBUTE = "Astra.design"
MAX_LAYERS = 32


def layers(value):
    if not isinstance(value, list) or len(value) > MAX_LAYERS:
        raise ValueError(f"Provide up to {MAX_LAYERS} sculpt layers")
    checked = []
    for item in value:
        keys(item, ("at", "delta", "radius", "mirror", "scope"), ("at", "delta", "radius"), "sculpt")
        boolean_flags(item, "mirror")
        at = vector(item["at"], 3, "sculpt center")
        change = vector(item["delta"], 3, "sculpt displacement")
        radius = number(item["radius"], 3.0, 230.0, "sculpt radius")
        scope = item.get("scope", "figure")
        if scope not in ("figure", "body", "head"):
            raise ValueError("Choose figure, body or head for sculpt scope")
        if max(map(abs, at)) > 1400 or hypot(*change) > 0.275 * radius:
            raise ValueError(
                "Keep each movement under 27.5% of its brush radius. Increase the radius or shorten the move."
            )
        checked.append(
            dict(at=at, radius=radius, delta=change, scope=scope, mirror=item.get("mirror", False))
        )
    return checked


def move(points, warped, region, edits):
    """Evaluate in stable design coordinates. Later layers do not drift from the first."""
    import numpy as np

    if not edits:
        return warped
    result = warped.copy()
    for layer in edits:
        group = "head" if region == "head" else "body"
        if layer["scope"] not in ("figure", group):
            continue
        radius = layer["radius"]
        center = np.asarray(layer["at"])
        change = np.asarray(layer["delta"])

        def influence(origin):
            d = (np.asarray(points) - origin) / radius
            return np.maximum(0.0, 1.0 - np.sum(d * d, axis=-1)) ** 3

        w = influence(center)
        if layer["mirror"]:
            # Odd motion on x, even on depth and height. At the centre
            # a mirrored move is still one stroke, not double its distance.
            pair = influence(center * [-1, 1, 1])
            both = w + pair - w * pair
            result += np.stack((w - pair, both, both), axis=-1) * change
        else:
            result += w[..., None] * change
    return result
