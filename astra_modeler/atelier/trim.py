# SPDX-License-Identifier: GPL-3.0-or-later
"""Local changes to actual rings. Derive strokes from the same field as their support."""

import numpy as np

from ..scene import unit
from .geometry import ramp
from .options import SHOTS
from .strand import Rings, lookup, ties, tracks, validate_keys


def field(rule, guide, s):
    x, y, row = guide.T
    # These are *design* coordinates, before head size, body proportions or sculpt layers.
    # Use a soft boundary to avoid clipping the same lock at the volume boundary.
    region = rule["region"]
    weight = np.ones_like(s)
    if region == "tips":
        weight = ramp(s, 0.48, 0.96)
    elif region in ("ear", "cheek", "collar"):
        center, radius = {
            "ear": ((50, 1, 114), (35, 49, 48)),
            "cheek": ((39, -37, 130), (34, 41, 46)),
            "collar": ((32, 12, 184), (64, 73, 51)),
        }[region]
        distance = np.linalg.norm((np.stack((abs(x), y, row), 1) - center) / radius, axis=1)
        weight = ramp(distance, 1.1, 0.28)
    root = rule["root"]
    weight *= ramp(s, root, min(1, root + 0.27))
    if rule["side"] != "both":
        weight *= ramp(x * (1 if rule["side"] == "L" else -1), 0, 13)
    return weight


def along(t, s, points):
    return np.stack([np.interp(t, s, row) for row in points.T], axis=1)


def project(hold, points, move):
    if not hold:
        return move
    if isinstance(hold, str):
        yaw, pitch = np.radians(SHOTS[hold][:2])
        axis = np.array([np.sin(yaw) * np.cos(pitch), -np.cos(yaw) * np.cos(pitch), np.sin(pitch)])
    else:
        ray = points - hold["origin_m"]
        if np.min(np.linalg.norm(ray, axis=1)) < 0.1:
            raise ValueError("Camera origin too close to the selected lock")
        axis = unit(ray)
    return axis * (axis * move).sum(1)[:, None]


def sections(part, rec, design=False):
    key = part.name.split(".")[1]

    def read(name):
        p = part.state.get(name)
        return p.design if design else p.xyz.copy()

    plaits = {name: read(name) for name in tracks(key, rec)[1:]}
    return Rings(read(part.name), rec["parts"][part.name], plaits)


class Field:
    def __init__(self, part, rec, rule):
        self.rings = rings = sections(part, rec)
        guide = sections(part, rec, design=True).center
        weight = self.weight = field(rule, guide, rings.fraction)
        center = rings.center
        # Integrate local changes to segment length. Do not squeeze every station
        # back to its original position when a lock leaves the edit volume.
        steps = np.diff(center, axis=0) * (rule["length"] - 1)
        delta = steps * (0.5 * (weight[:-1] + weight[1:]))[:, None]
        shift = np.vstack((np.zeros(3), np.cumsum(delta, axis=0)))
        sign = np.clip(guide[:, 0] / 10, -1, 1)
        offset = np.zeros_like(center)
        offset[:, 0] = sign * rule["out_mm"]
        offset[:, 1] = rule["back_mm"]
        offset[:, 2] = -rule["down_mm"]
        # Non-uniform arclength: smooth kinks without moving roots and end poles.
        d = np.diff(rings.arc)
        mid = (center[:-2] * d[1:, None] + center[2:] * d[:-1, None]) / (d[:-1] + d[1:])[:, None]
        shift += weight[:, None] * offset * 0.001
        shift[1:-1] += (mid - center[1:-1]) * (weight[1:-1] * rule["smooth"] * 0.65)[:, None]
        if bend := rule.get("bend"):
            # A minimum-jerk rise and fall leave the centreline tangent and
            # curvature continuous at each end. Stationing uses measured arc.
            s = rings.fraction
            start, peak, end = rule["root"], bend["peak"], bend["end"]
            t = np.clip(np.minimum((s - start) / (peak - start), (end - s) / (end - peak)), 0, 1)
            envelope = t**3 * (10 + t * (-15 + 6 * t))
            if rule["side"] != "both":
                envelope *= ramp(guide[:, 0] * (1 if rule["side"] == "L" else -1), 0, 13)
            shift = envelope[:, None] * np.asarray(bend["delta_mm"]) * 0.001
        self.shift = shift
        self.rule = rule

    def moves(self, points, t, *, axes=True):
        r = self.rings
        delta = along(t, r.t, self.shift)
        if axes:
            rel = points - along(t, r.t, r.center)
            w = np.interp(t, r.t, self.weight)
            profile = self.rule.get("profile")
            if profile:
                samples, width, depth = np.asarray(profile).T
                distance = np.interp(t, r.t, r.fraction)
            for key, axis in (("width", r.u), ("thickness", r.v)):
                if not profile and self.rule[key] == 1:
                    continue
                vec = unit(along(t, r.t, axis))
                scale = self.rule[key]
                if profile:
                    scale = np.interp(distance, samples, width if key == "width" else depth)
                delta += vec * ((rel * vec).sum(1) * w * (scale - 1))[:, None]
        return project(self.rule.get("hold_view"), points, delta)

    def station(self, points):
        """Closest station on the polyline, not just the closest ring."""
        center = self.rings.center
        start = center[:-1]
        step = np.diff(center, axis=0)
        dist = points[:, None] - start
        u = np.clip((dist * step).sum(2) / (step * step).sum(1), 0, 1)
        i = np.argmin(np.linalg.norm(dist - u[:, :, None] * step, axis=2), axis=1)
        return self.rings.t[i] + np.diff(self.rings.t)[i] * u[np.arange(len(i)), i]


def follow_ornament(field, adjusted, piece):
    """Transport a rigid ornament using the actual movement of its supporting lock."""
    initial = field.rings
    pivot = piece.xyz.mean(0, keepdims=True)
    t = field.station(pivot)

    def frame(rings):
        axis = unit(along(t, rings.t, rings.tangent))[0]
        across = along(t, rings.t, rings.u)[0]
        normal = np.cross(axis, across)
        if np.linalg.norm(normal) < 1.0e-7:
            return None
        normal /= np.linalg.norm(normal)
        return np.vstack((np.cross(normal, axis), normal, axis))

    origin = along(t, initial.t, initial.center)
    target = along(t, adjusted.t, adjusted.center)
    before, after = frame(initial), frame(adjusted)
    if before is None or after is None or field.rule.get("hold_view"):
        # Keep a rigid pin's orientation when a projection is protected.
        piece.xyz += project(field.rule.get("hold_view"), pivot, target - origin)
    else:
        piece.xyz = (piece.xyz - origin) @ before.T @ after + target


def groom(state, rule):
    if state.table is None:
        state.table = lookup(state.info)
    table = state.table
    wanted = rule["locks"] or list(table)
    validate_keys(wanted, table)
    exclude = set(rule["exclude"])

    def excluded(k):
        return k in exclude or "Hair." + k in exclude

    explicit = {k for k in wanted if not excluded(k)}
    active = set(explicit)
    if rule["children"]:
        for _ in range(len(table)):
            size = len(active)
            active.update(
                k
                for k, rec in table.items()
                if (rec.get("follow") or rec.get("parent")) in active and not excluded(k)
            )
            if len(active) == size:
                break
    tie_parts = ties(state.info, state.parts) if rule["children"] else {}
    knots = {name for group in tie_parts.values() for name in group}
    result = dict(
        region=rule["region"],
        locks={},
        followers=[],
        fixed=sorted(
            name
            for name in state.parts
            if name.startswith("Hair.")
            and (
                (name.split(".")[1] not in table and name not in knots)
                or name in exclude
                or excluded(name.split(".")[1])
            )
        ),
    )
    fields = {}
    adjusted = {}
    # Build fields against one snapshot first, including forked locks and ribbons.
    for key in sorted(active):
        fields[key] = Field(state.get("Hair." + key), table[key], rule)
    for key in sorted(active):
        rec = table[key]
        master = rec.get("follow") or rec.get("parent")
        field = fields[key]
        parent = fields.get(master) if rule["children"] else None
        # A fork already anchored downstream should move with the parent.
        # Preserve the attachment's own cross section and offset.
        if parent:
            if "follow" in rec:
                lo, hi = rec["follow_range"]
                stations = lo + (hi - lo) * field.rings.t
            else:
                stations = parent.station(field.rings.center)
            carrier = parent.moves(field.rings.center, stations)
        main = "Hair." + key
        changed = False
        for name, meta in rec["parts"].items():
            if name in exclude or (name != main and not rule["children"] and ".Plait" not in name):
                continue
            part = state.get(name)
            t = np.repeat(meta["t"], meta["sizes"])
            if parent:
                delta = along(t, field.rings.t, carrier)
                if "follow" not in rec:
                    # Blend into the fork's own local shape after the split.
                    local = field.moves(part.xyz, t) + carrier[0]
                    blend = np.interp(t, field.rings.t, ramp(field.rings.fraction, 0.15, 0.65))
                    delta = delta * (1 - blend[:, None]) + local * blend[:, None]
                delta = project(rule.get("hold_view"), part.xyz, delta)
            else:
                delta = field.moves(part.xyz, t)
            if np.max(abs(delta)) < 1e-9:
                continue
            part.xyz += delta
            if name != main:
                result["followers"].append(name)
            if name == main or ".Plait" in name:
                changed = True
        if changed:
            after = adjusted[key] = sections(state.get(main), rec)
            before = field.rings
            delta = after.points - before.points
            result["locks"][key] = dict(
                max_mm=round(float(np.linalg.norm(delta, axis=1).max() * 1000), 5),
                root_mm=round(float(np.linalg.norm(after.center[0] - before.center[0]) * 1000), 5),
                tip_mm=round(float(np.linalg.norm(after.center[-1] - before.center[-1]) * 1000), 5),
                length_mm=[round(float(e.arc[-1] * 1000), 4) for e in (before, after)],
                **({"follows": master} if parent else {}),
            )
    for braid, pieces in tie_parts.items():
        ends = [braid + str(j) for j in range(3)]
        offset = (
            sum(
                (adjusted[k].center[-1] - fields[k].rings.center[-1] for k in ends if k in adjusted),
                np.zeros(3),
            )
            / 3
        )
        if np.linalg.norm(offset) < 1.0e-9:
            continue
        for name in pieces:
            if name not in exclude:
                state.get(name).xyz += offset
                result["followers"].append(name)
    targets = dict(state.attachments) if rule["children"] else {}
    targets.update(rule["attach"])
    for name, key in targets.items():
        if name in exclude:
            continue
        if name in rule["attach"]:
            if key not in fields:
                raise ValueError(f"{name}: select the supporting lock {key}")
            if name not in state.info.get("extensions", {}).get("garments", {}):
                raise ValueError(f"{name}: use a registered ornament")
            state.attachments[name] = key
        if key not in result["locks"]:
            continue
        follow_ornament(fields[key], adjusted[key], state.get(name))
        result["followers"].append(name)
    return result
