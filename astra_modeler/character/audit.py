# SPDX-License-Identifier: GPL-3.0-or-later
"""World-space checks usable with imported meshes as well as character recipes."""

import numpy as np
from mathutils import Vector

from ..spec import integer, keys, number, vector
from .assembly import assembly


def _axis(rule):
    k = rule.get("axis", "x")
    if k not in ("x", "y", "z"):
        raise ValueError("Choose an axis x, y or z")
    return "xyz".index(k)


def plane_normal(rule):
    axis = _axis(rule)
    if "normal" in rule and "axis" in rule:
        raise ValueError("Give a symmetry axis or a normal, not both")
    normal = np.array(vector(rule["normal"])) if "normal" in rule else np.eye(3)[axis]
    length = np.linalg.norm(normal)
    if length < 1.0e-9 or not np.isfinite(length):
        raise ValueError("Specify a finite nonzero plane normal")
    normal = normal / length
    return normal


def _threshold_assignment(cost):
    """Smallest radius admitting a bijection. Greedy nearest can reuse a match."""

    def try_match(radius):
        owner = {}

        def place(i, seen):
            for j in neighbors[i]:
                if cost[i, j] > radius:
                    break
                if j in seen:
                    continue
                seen.add(j)
                if j not in owner or place(owner[j], seen):
                    owner[j] = i
                    return True
            return False

        return owner if all(place(i, set()) for i in range(len(cost))) else None

    neighbors = np.argsort(cost, axis=1, kind="stable").tolist()
    values = np.unique(cost)
    lo, hi = 0, len(values) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if try_match(values[mid]):
            hi = mid
        else:
            lo = mid + 1
    return try_match(values[lo])


def pairs(world, rule):
    """Count objects by geometric half-space. Optionally verify reflected bounds centers."""
    keys(
        rule,
        ("id", "description", "kind", "target", "count", "axis", "normal", "plane", "margin", "tolerance"),
        ("target", "count"),
        "paired details",
    )
    count = integer(rule["count"], 1, 128, "objects per side")
    plane = number(rule.get("plane", 0))
    margin = number(rule.get("margin", 0), 0, name="margin")
    normal = plane_normal(rule)
    tol = number(rule["tolerance"], 0, name="tolerance") if "tolerance" in rule else None
    if rule["target"] is None:
        raise ValueError("Select the paired details")
    target = world.resolve(rule["target"], allow_empty=True)
    neg, pos, across, centers = [], [], [], {}
    for name in target:
        box = world.surface(name).bounds
        centers[name] = box.mean(0)
        extent = world.surface(name).points @ normal
        if extent.max() < plane - margin:
            neg.append(name)
        elif extent.min() > plane + margin:
            pos.append(name)
        else:
            across.append(name)
    matches, error = [], None
    if len(target) != 2 * count or max(len(pos), len(neg)) > count:
        status = "fail"
    elif across:
        status = "uncertain"
    else:
        status = "pass"
        a = np.array([centers[n] for n in neg])
        a += 2 * (plane - a @ normal)[:, None] * normal
        b = np.array([centers[n] for n in pos])
        cost = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
        for j, i in sorted(_threshold_assignment(cost).items()):
            matches.append(dict(a=neg[i], b=pos[j], distance=float(cost[i, j])))
        error = max(m["distance"] for m in matches)
        if tol is not None and error > tol:
            status = "fail"
    return dict(
        kind="pairs",
        status=status,
        objects=target,
        axis=rule.get("axis", "x") if "normal" not in rule else None,
        normal=normal.tolist(),
        plane=plane,
        count=count,
        negative=len(neg),
        positive=len(pos),
        by_side={"-": neg, "+": pos},
        on_plane=across,
        tolerance=tol,
        maximum=error,
        details=matches,
        note="Counts separate objects. Distances compare reflected bounds centers, not shape.",
    )


def mounts(world, rule):
    """Each part must contact exactly one support, optionally with a per-support quota."""
    from ..diagnostics import contact, disjoint

    keys(
        rule,
        ("id", "description", "kind", "target", "supports", "count", "tolerance"),
        ("target", "supports"),
        "detail supports",
    )
    if rule["target"] is None or rule["supports"] is None:
        raise ValueError("Select details and supports explicitly")
    names = world.resolve(rule["target"], allow_empty=True)
    anchors = world.resolve(rule["supports"])
    if set(names).intersection(anchors):
        raise ValueError("Select separate details and supports")
    if len(names) * len(anchors) > 5000:
        raise ValueError("Narrow the mounts check to 5000 pairs or fewer")
    quota = integer(rule["count"], 1, 512, "details per support") if "count" in rule else None
    tolerance = number(rule.get("tolerance", 0), 0, name="tolerance")
    assigned = {k: [] for k in anchors}
    possible = {k: 0 for k in anchors}
    records, summary = [], {}
    for name in names:
        item = world.surface(name)
        certain, maybe = [], []
        for host in anchors:
            other = world.surface(host)
            if disjoint(item.bounds, other.bounds) > tolerance:
                continue
            found = contact(item, other, "touch", tolerance)
            if found["status"] == "contact":
                certain.append(host)
            elif found["status"] == "uncertain":
                maybe.append(host)
        if len(certain) == 1:
            assigned[certain[0]].append(name)
        elif not certain:
            for candidate in maybe:
                possible[candidate] += 1
        state = "fail" if len(certain) > 1 or not (certain or maybe) else "uncertain" if maybe else "pass"
        summary[name] = state
        records.append(
            dict(
                objects=[name, *certain, *maybe],
                target=name,
                confirmed=certain,
                uncertain=maybe,
                status=state,
            )
        )
    failed = not names or "fail" in summary.values()
    if quota is not None:
        failed |= len(names) != quota * len(anchors) or any(
            not len(v) <= quota <= len(v) + possible[k] for k, v in assigned.items()
        )
    status = "fail" if failed else "uncertain" if "uncertain" in summary.values() else "pass"
    return dict(
        kind="mounts",
        status=status,
        objects=names + anchors,
        by_object=summary,
        tolerance=tolerance,
        count=quota,
        by_support=assigned,
        details=records,
        attached=sum(v == "pass" for v in summary.values()),
        note="A surface crossing or proven gap within tolerance counts as contact, not a weld.",
    )


def layers(world, rule):
    """Radial clothing check. Shoot from both ends to include the thickness of each shell."""
    keys(
        rule,
        (
            "id",
            "description",
            "kind",
            "inner",
            "outer",
            "origin",
            "axis",
            "normal",
            "levels",
            "rays",
            "minimum",
            "maximum",
            "coverage",
            "start",
            "sweep",
        ),
        ("inner", "outer", "levels"),
        "layers",
    )
    inside, outside = world.resolve(rule["inner"]), world.resolve(rule["outer"])
    if set(inside) & set(outside):
        raise ValueError("Choose distinct clothing layers")
    o = np.asarray(vector(rule.get("origin", [0, 0, 0])))
    normal = plane_normal(rule if "normal" in rule else {"axis": rule.get("axis", "z")})
    axis = int(np.argmax(abs(normal)))
    levels = rule["levels"]
    if not isinstance(levels, list) or not 1 <= len(levels) <= 128:
        raise ValueError("Specify one to 128 slice coordinates")
    levels = [number(x) for x in levels]
    if len(set(levels)) != len(levels):
        raise ValueError("Slice coordinates must differ")
    rays = integer(rule.get("rays", 120), 8, 720, "rays")
    minimum = number(rule.get("minimum", 0), 0, name="minimum")
    maximum = number(rule["maximum"], minimum, name="maximum") if "maximum" in rule else None
    coverage = number(rule.get("coverage", 1), 1e-6, 1, "coverage")
    start = np.radians(number(rule.get("start", 0), -360, 360, "start"))
    sweep = np.radians(number(rule.get("sweep", 360), 0.01, 360, "sweep"))
    first, second = world.group(inside), world.group(outside)
    span = 1.1 * max(np.linalg.norm(g.points - o, axis=1).max() for g in (first, second)) + 1e-5
    angles = start + sweep * np.arange(rays) / rays
    u = np.eye(3)[(axis + 1) % 3]
    u -= normal * (normal @ u)
    u /= np.linalg.norm(u)
    v = np.cross(normal, u)
    directions = [Vector(np.cos(a) * u + np.sin(a) * v) for a in angles]
    samples, bad, missed, details, rows, low = [], 0, 0, [], [], False
    for height in levels:
        base = Vector(o + (height - o @ normal) * normal)
        gaps = []
        for i, d in enumerate(directions):
            # Inner layer's outermost point and outer layer's innermost point, on one half ray.
            a = first.tree.ray_cast(base + d * span, -d, span)[0]
            b = second.tree.ray_cast(base, d, span)[0]
            if a is None or b is None:
                missed += 1
                continue
            gap = (b - a).dot(d)
            gaps.append(gap)
            if gap < minimum or (maximum is not None and gap > maximum):
                bad += 1
                if len(details) < 16:
                    details.append(
                        dict(
                            level=height,
                            angle=float(np.degrees(angles[i])),
                            gap=gap,
                            inner=list(a),
                            outer=list(b),
                        )
                    )
        samples.extend(gaps)
        low |= len(gaps) / rays < coverage
        rows.append(
            dict(
                level=height,
                hits=len(gaps),
                minimum=min(gaps, default=None),
                maximum=max(gaps, default=None),
            )
        )
    return dict(
        kind="layers",
        status="fail" if bad else "uncertain" if low else "pass",
        objects=inside + outside,
        minimum=minimum,
        maximum=maximum,
        rays_per_level=rays,
        coverage=coverage,
        misses=missed,
        hits=len(samples),
        violations=bad,
        slices=rows,
        smallest=min(samples, default=None),
        largest=max(samples, default=None),
        details=details,
        note="Signed radial clearances at specified slices only. Use a common interior axis.",
    )


CHECKS = {"pairs": pairs, "mounts": mounts, "layers": layers, "assembly": assembly}
