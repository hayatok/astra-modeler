# SPDX-License-Identifier: GPL-3.0-or-later
"""Read *built* cross sections. The index describes correspondence, never a new surface."""

from contextlib import nullcontext
from hashlib import sha256

import numpy as np

from ..character.geometry import Frame, angles
from ..scene import array, local_vertices, transform, unit
from . import audit
from .brush import ATTRIBUTE
from .edits import lock, names


def digest(points):
    return sha256(np.ascontiguousarray(points, dtype="<f4").tobytes()).hexdigest()


def index(groom, design):
    """Compact run lengths and design fingerprints survive sculpting and renaming."""
    result = {}
    for part, steps in groom.stations.items():
        key = part.split(".")[1]
        record = groom.layout.records[key]
        fields = ("zone", "rank", "parent", "follow", "follow_range", "weave")
        group = result.setdefault(key, {k: record[k] for k in fields if k in record})
        starts = np.r_[0, np.flatnonzero(np.diff(steps)) + 1]
        group.setdefault("parts", {})[part] = dict(
            sizes=np.diff(np.r_[starts, len(steps)]).tolist(),
            t=steps[starts].tolist(),
            design=digest(design[part]),
        )
    return result


def lookup(info, requested=None):
    """0.15 scenes have frozen design points but no run lengths. Recover the map once."""
    if "strand_index" in info:
        return info["strand_index"]
    from .locks import Locks
    from .plait import weave

    cfg = info["settings"]
    groom = Locks(Frame(cfg["palette"], cfg["quality"]).child("Hair"), cfg)
    for key, rec in groom.layout.records.items():
        if requested is not None and key not in requested:
            continue
        if rec["weave"]:
            weave(groom, key, rec)
        else:
            groom.draw(key, rec["path"], rec["facing"], rec["detail"], rec["turn"], rec["palette"])
    return index(groom, {k: v.points for k, v in groom.g.pieces.items()})


def checked_design(obj, meta=None):
    attr = obj.data.attributes.get(ATTRIBUTE)
    if not attr or attr.domain != "POINT" or attr.data_type != "FLOAT_VECTOR":
        raise ValueError(f"{obj.name}: missing original design coordinates")
    data = array(attr.data, "vector", 3)
    if meta is not None and (len(data) != sum(meta["sizes"]) or digest(data) != meta["design"]):
        raise ValueError(f"{obj.name}: changed topology or section order. Use an unremeshed Atelier part.")
    return data


class Rings:
    """Centers and orthogonal transverse axes from actual ring vertices, including the end pole."""

    def __init__(self, points, meta, plaits=None):
        sizes = np.asarray(meta["sizes"], dtype=int)
        self.t = np.asarray(meta["t"], float)
        n = int(sizes[0])
        if (
            n < 3
            or len(sizes) < 3
            or any(sizes[:-1] != n)
            or sizes[-1] != 1
            or sum(sizes) != len(points)
            or len(self.t) != len(sizes)
            or any(np.diff(self.t) <= 0)
        ):
            raise ValueError("Cannot read this lock. Check section sizes and modifiers.")
        self.points = points
        self.starts = np.r_[0, sizes.cumsum()]
        grid = points[:-1].reshape(-1, n, 3)
        self.plaits = plaits or {}
        tip = points[-1]
        envelope = grid
        if self.plaits:
            # All three strands turn around one guide. An individual strand has
            # oscillating tangents and an artificially long arclength.
            tracks = [points, *self.plaits.values()]
            if any(x.shape != points.shape for x in tracks):
                raise ValueError("Inconsistent plait stations")
            average = np.mean(tracks, axis=0)
            tip = average[-1]
            grid = average[:-1].reshape(-1, n, 3)
            envelope = np.concatenate([x[:-1].reshape(-1, n, 3) for x in tracks], axis=1)
        center = self.center = np.vstack((grid.mean(axis=1), tip))
        self.tangent = unit(np.gradient(center, axis=0))
        self.arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(center, axis=0), axis=1))]
        if np.min(np.diff(self.arc)) < 1e-9:
            raise ValueError("A hair centerline has coincident sections")
        self.fraction = self.arc / self.arc[-1]
        # The crest of a flattened sweep need not pass through its centroid.
        # Opposite harmonics identify the drawn width axis even on a circular curl.
        rel = grid - center[:-1, None]
        u = unit((rel * np.sin(angles(n))[None, :, None]).sum(1))
        v = (rel * np.cos(angles(n))[None, :, None]).sum(1)
        v = unit(v - u * (u * v).sum(1)[:, None])
        self.u = np.vstack((u, u[-1]))
        self.v = np.vstack((v, v[-1]))
        rel = envelope - center[:-1, None]
        self.width = np.r_[np.ptp((rel * u[:, None]).sum(2), axis=1), 0.0]
        self.depth = np.r_[np.ptp((rel * v[:, None]).sum(2), axis=1), 0.0]

    def export(self):
        return dict(
            root_m=self.center[0].tolist(),
            tip_m=self.center[-1].tolist(),
            length_mm=float(self.arc[-1] * 1000),
            centerline_m=self.center.tolist(),
            sections=[
                dict(
                    t=float(self.t[i]),
                    s=float(self.fraction[i]),
                    start=int(lo),
                    stop=int(hi),
                    width_mm=float(self.width[i] * 1000),
                    thickness_mm=float(self.depth[i] * 1000),
                    center_m=self.center[i].tolist(),
                    tangent=self.tangent[i].tolist(),
                    across=self.u[i].tolist(),
                    normal=self.v[i].tolist(),
                    vertices_m=self.points[lo:hi].tolist(),
                    **(
                        {"plaits_m": {k: pts[lo:hi].tolist() for k, pts in self.plaits.items()}}
                        if self.plaits
                        else {}
                    ),
                )
                for i, (lo, hi) in enumerate(zip(self.starts[:-1], self.starts[1:]))
            ],
        )


def tracks(key, record):
    name = "Hair." + key
    return (name, name + ".Plait1", name + ".Plait2") if record.get("weave") else (name,)


def ties(info, parts):
    """Three built-in braids per side meet at one rigid fastener."""
    if info["settings"]["hair"]["style"] != "braids":
        return {}
    return {
        "Weave" + side: sorted(k for k in parts if k.startswith("Hair.Weave" + side + "Tie."))
        for side in ("L", "R")
    }


def validate_keys(wanted, known):
    missing = sorted(set(wanted) - set(known))
    if missing:
        raise ValueError("Unknown lock IDs: " + ", ".join(missing))


def attachments(info, previous=None):
    """An ornament skinned to a named strand follows it unless explicitly excluded."""
    targets = {}
    for name, piece in info.get("extensions", {}).get("garments", {}).items():
        anchor = piece.get("anchor", "").split(".")
        if (
            len(anchor) > 1
            and anchor[0] == "Hair"
            and anchor[1] in info["locks"]
            and piece.get("weights") == "surface"
        ):
            targets[name] = anchor[1]
    for plan in info["settings"].get("adjustments", [])[:previous]:
        for row in plan.get("hair", []):
            targets.update(
                {
                    name: key
                    for name, key in row.get("attach", {}).items()
                    if name not in row.get("exclude", [])
                }
            )
    return targets


def snapshot(context, locks=None, *, posed=False, centers_only=False):
    info = audit.read_stage(context.scene)
    arm, parts = audit.members(context.scene)
    if type(posed) is not bool or isinstance(locks, str):
        raise ValueError("Set posed as boolean and pass a list of lock IDs")
    if locks is not None:
        locks = names(list(locks), "locks", lock, True)
    table = lookup(info)
    wanted = list(locks) if locks is not None else list(table)
    validate_keys(wanted, table)
    selected = {}
    for key in wanted:
        for name in tracks(key, table[key]):
            if name not in parts:
                raise ValueError("Missing hair component: " + name)
            selected[name] = parts[name]
    tie_parts = ties(info, parts)
    knots = {name for group in tie_parts.values() for name in group}
    children = {k: [] for k in wanted}
    for key, rec in table.items():
        parent = rec.get("follow") or rec.get("parent")
        if parent in children:
            children[parent].append(key)
    targets = attachments(info)
    result = {}
    with audit.surfaces_only(context, selected) if posed else nullcontext():
        graph = context.evaluated_depsgraph_get() if posed else None
        for key in wanted:
            rec = table[key]
            main = "Hair." + key
            bundle = {}
            for name in tracks(key, rec):
                obj = selected[name]
                src = obj.evaluated_get(graph) if posed else obj
                checked_design(src, rec["parts"][name])
                bundle[name] = transform(local_vertices(src.data), src.matrix_world)
            rings = Rings(bundle.pop(main), rec["parts"][main], bundle)
            if centers_only:
                result[key] = rings.center
                continue
            extra = sorted(set(rec["parts"]) - {main})
            fixed = [o for o, target in targets.items() if target == key]
            if key[-1:] in ("0", "1", "2"):
                fixed += tie_parts.get(key[:-1], [])
            result[key] = dict(
                piece=main,
                zone=rec["zone"],
                rank=rec["rank"],
                parent=rec.get("parent"),
                follow=rec.get("follow"),
                child_locks=children[key],
                child_parts=sorted(extra + fixed + ["Hair." + k for k in children[key]]),
                **rings.export(),
            )
    if centers_only:
        return result
    return dict(
        format="astra-sections-1",
        space="world_m",
        posed=posed,
        locks=result,
        fixed=sorted(
            k for k in parts if k.startswith("Hair.") and k.split(".")[1] not in table and k not in knots
        ),
    )
