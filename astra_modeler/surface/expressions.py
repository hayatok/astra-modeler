# SPDX-License-Identifier: GPL-3.0-or-later
"""Coordinated expression sliders, calculated on the same fitted facial surface."""

from fnmatch import fnmatchcase

import numpy as np

from ..character import pose, profiles
from ..character.face import Sculpt
from ..character.geometry import Frame
from ..scene import transform
from ..spec import number

EXPRESSIONS = {
    "Blink": {},
    "Bright": dict(smile=1.0, brow=0.52, lip=1.14),
    "Worried": dict(smile=-0.86, brow=-0.97, lip=0.86),
    "Serious": dict(smile=-0.25, brow=0.91),
    "Look.L": dict(gaze=[0.75, 0.04]),
    "Look.R": dict(gaze=[-0.75, 0.04]),
}


def _blink(g, skin):
    # Close on a single arc over the curved face. Bury the sclera and glints
    # just under the lash stroke, preserving nonzero volumes at full closure.
    for key, p in g.pieces.items():
        if ".Eye." not in key or key.endswith("Brow"):
            continue
        x, y, z = p.points.T
        z = z - 8.9
        u = (np.abs(x) - skin.ex) / skin.rx
        lo, hi = skin.bounds(u)
        bow = skin.ez + u * skin.tilt + 0.018 * (1 - u * u) - 0.016
        d = y - skin.surface(x, z)
        name = key.split(".")[-1]
        if name == "Upper":
            h = bow + 0.68 * (z - hi)
            y1 = skin.surface(x, h) + d - 0.001
        elif name.startswith("Lash"):
            h = bow + 0.18 * (z - hi) + 0.012 * np.maximum(0, u - 0.25)
            y1 = skin.surface(x, h) + d
        elif name == "Lower" or name.startswith("Tip"):
            h = bow + 0.32 * (z - lo)
            y1 = skin.surface(x, h) + d + 0.003
        elif name == "Fold":
            h = bow + 0.027 + 0.26 * (z - hi)
            y1 = skin.surface(x, h) + d + 0.0009
        else:
            h = bow + 0.016 * (z - skin.ez)
            y1 = skin.surface(x, h) + 0.0018 + 0.032 * d
        p.points[:, 1] = y1
        p.points[:, 2] = 8.9 + h


def _draw(row, frame, expression):
    settings = {**row.get("face", {}), **EXPRESSIONS.get(expression, {})}
    g = Frame(frame.palette, frame.quality)
    skin = Sculpt(g.child("Face", at=[0, 0, 8.90]), settings)
    skin.draw()
    if expression == "Blink":
        _blink(g, skin)
    for rule in row.get("profiles", []):
        names = rule["match"] if isinstance(rule["match"], list) else [rule["match"]]
        names = [n for n in names if any(fnmatchcase(k, n) for k in g.pieces)]
        if names:
            profiles.apply(g, [dict(rule, match=names)])
    if "art" in row:
        from ..studio.design import sculpt

        sculpt(g, row, face_only=True)
    pose.pose(g, row)
    return g.pieces


def shapes(arm, frame, row, objects):
    neutral = _draw(row, frame, None)
    report = {}
    for expression in EXPRESSIONS:
        pieces = _draw(row, frame, expression)
        arm[expression] = 0.0
        arm.id_properties_ui(expression).update(
            min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, description="Astra • " + expression, default=0.0
        )
        driven = []
        for key, p in pieces.items():
            delta = p.points - neutral[key].points
            if np.max(np.abs(delta)) < 1e-9:
                continue
            target = objects[key]
            if not target.data.shape_keys:
                target.shape_key_add(name="Basis", from_mix=False)
            coords = transform(frame.world(p.points), target.matrix_world.inverted())
            block = target.shape_key_add(name=expression, from_mix=False)
            block.data.foreach_set("co", np.asarray(coords, dtype=np.float32).ravel())
            drv = block.driver_add("value").driver
            drv.type = "AVERAGE"
            var = drv.variables.new()
            var.name = "control"
            var.type = "SINGLE_PROP"
            var.targets[0].id = arm
            var.targets[0].data_path = '["' + expression + '"]'
            driven.append(key)
        report[expression] = driven
    return report


def set_values(arm, amounts):
    if not arm.get("astra_rig") or not isinstance(amounts, dict) or amounts.keys() - EXPRESSIONS.keys():
        raise ValueError("Select an Astra rig and supported expressions")
    for name in EXPRESSIONS:
        arm[name] = number(amounts.get(name, 0.0), 0.0, 1.0, "expression amount")
    arm.update_tag()
