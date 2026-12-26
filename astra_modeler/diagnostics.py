# SPDX-License-Identifier: GPL-3.0-or-later
"""Report evidence. Intersections, detachment and invisibility are different questions."""

from collections import Counter
from itertools import combinations

import numpy as np

from .images import png, sheet
from .projection import Camera
from .spec import identifier, integer, keys, number, unique


def disjoint(bounds1, bounds2):
    a, b = bounds1
    c, d = bounds2
    return float(np.linalg.norm(np.maximum(0, np.maximum(a - d, c - b))))


def contact(a, b, kind="apart", tolerance=0.0):
    """A measured distance to a surface is an upper bound for the true gap.

    Only classify a positive minimum clearance if the AABB lower bound also
    proves it. If bounds straddle the requested clearance, retain a warning.
    """
    gap = disjoint(a.bounds, b.bounds)
    hit = a.tree.overlap(b.tree) if not gap else []
    if hit:
        p, q = hit[0]
        witness = [a.points[a.tris[p]].mean(0), b.points[b.tris[q]].mean(0)]
        upper = 0.0
    elif kind == "apart" and not tolerance:
        upper, witness = None, None
    else:
        upper, witness = float("inf"), None
        for first, second, rev in ((a, b, False), (b, a, True)):
            tree = second.tree
            for vertex in first.points:
                point, _, _, d = tree.find_nearest(vertex)
                if point is not None and d < upper:
                    upper = d
                    witness = [vertex, np.array(point)]
                    if rev:
                        witness.reverse()
        if witness is None:
            raise ValueError("Cannot measure distance to a degenerate surface")
        gap = min(gap, upper)
    if kind == "apart":
        if hit or (upper is not None and upper < tolerance):
            status = "intersection" if hit else "too_close"
        elif gap >= tolerance:
            status = "clear"
        else:
            status = "uncertain"
    elif kind == "touch":
        if hit or upper <= tolerance:
            status = "contact"
        elif gap > tolerance or not tolerance:
            status = "detached"
        else:
            status = "uncertain"
    else:
        raise ValueError("Contact kind must be apart or touch")
    return dict(
        a=a.name,
        b=b.name,
        status=status,
        triangles_intersecting_pairs=len(hit),
        gap_lower_bound=gap,
        gap_upper_bound=upper,
        witness=None if witness is None else [v.tolist() for v in witness],
    )


def pair_check(world, check):
    keys(
        check,
        ("id", "kind", "a", "b", "tolerance", "require", "limit", "description"),
        ("a", "b", "kind"),
        "contact check",
    )
    kind = check["kind"]
    if kind not in ("apart", "touch"):
        raise ValueError("Unknown contact check")
    left, right = world.resolve(check["a"]), world.resolve(check["b"])
    if set(left) & set(right):
        raise ValueError("Contact groups must be disjoint")
    requirement = check.get("require", "each")
    if requirement not in ("each", "all", "any"):
        raise ValueError("require must be each, all or any")
    tol = number(check.get("tolerance", 0), 0, name="tolerance")
    count = len(left) * len(right)
    if count > integer(check.get("limit", 5000), 1, 50000, "contact check budget"):
        raise ValueError(f"{count} pairs. Narrow the check or explicitly raise its limit.")
    reports = []
    by_left = {}
    for a in left:
        aa = world.surface(a)
        rows = []
        for b in right:
            bb = world.surface(b)
            if kind == "apart" and disjoint(aa.bounds, bb.bounds) > tol:
                continue
            result = contact(aa, bb, kind, tol)
            if result["status"] == "clear":
                continue
            rows.append(result)
        reports.extend(rows)
        if kind == "touch":
            good = sum(r["status"] == "contact" for r in rows)
            bad = sum(r["status"] == "detached" for r in rows)
            if requirement == "all":
                by_left[a] = "fail" if bad else "pass" if good == len(right) else "uncertain"
            else:
                by_left[a] = "pass" if good else "fail" if bad == len(right) else "uncertain"
        else:
            by_left[a] = (
                "fail" if any(r["status"] != "uncertain" for r in rows) else "uncertain" if rows else "pass"
            )
    states = set(by_left.values())
    if kind == "touch" and requirement == "any":
        status = "pass" if "pass" in states else "uncertain" if "uncertain" in states else "fail"
    else:
        status = "fail" if "fail" in states else "uncertain" if "uncertain" in states else "pass"
    return dict(
        kind=kind,
        status=status,
        pairs_checked=count,
        intersections=sum(r["triangles_intersecting_pairs"] for r in reports),
        tolerance=tol,
        by_object=by_left,
        details=reports,
    )


def camera_for(world, names, rule):
    view = rule.get("view", "front")
    size = rule.get("size", 320)
    if "scale" in rule:
        if "center" not in rule:
            raise ValueError("Use center with scale to specify a fixed view")
        center = rule["center"]
        return Camera(
            view,
            center,
            rule["scale"],
            rule.get("width", size),
            rule.get("height", size),
            world.distance(center),
        )
    if "width" in rule or "height" in rule:
        raise ValueError("Use scale and center with a custom width or height")
    points = world.group(names).points
    center = rule.get("center", (points.min(0) + points.max(0)) * 0.5)
    return Camera.fit(points, view, size, rule.get("padding", 1.28), world.distance(center), center)


def _layers(world, target, cam, rows, cols, z, max_samples=4096):
    """Trace even objects behind the *first* blocker, with a bounded sample."""
    sample = np.arange(len(rows))
    if len(rows) > max_samples:
        sample = np.sort(np.random.default_rng(123).choice(len(rows), max_samples, replace=False))
    if not len(sample):
        return dict(samples=0, objects=[])
    pixels = np.column_stack((cols[sample], rows[sample]))
    depth = z[rows[sample], cols[sample]]
    lo = pixels.min(0)
    hi = pixels.max(0) + 1
    blockers = []
    for surface in world.scene.items:
        if surface.name in target.names:
            continue
        b = surface.bounds
        corners = np.array([[x, y, h] for x in b[:, 0] for y in b[:, 1] for h in b[:, 2]])
        rect = cam.project(corners)
        if np.any(rect.max(0) < lo) or np.any(rect.min(0) > hi):
            continue
        near = cam.distance - ((corners - cam.center) @ cam.axes[2]).max()
        if near > depth.max():
            continue
        _, d = cam.rays(surface.tree, pixels=pixels)
        blocked = d < depth
        if blocked.any():
            blockers.append(
                dict(
                    object=surface.name,
                    pixels=int(blocked.sum()),
                    fraction=float(blocked.mean()),
                    median_depth=float(np.median(d[blocked])),
                )
            )
    blockers.sort(key=lambda r: (-r["pixels"], r["median_depth"], r["object"]))
    return dict(samples=len(sample), objects=blockers)


def visibility(world, names, cam, *, heat=False, layers=True):
    """Visit every pixel center hit by the target, then cast into the *full* scene."""
    target = world.group(names)
    bounds = cam.project(target.points)
    clipped = bool((bounds.min(0) < 0).any() or (bounds.max(0) > [cam.width, cam.height]).any())
    ids, target_z = cam.rays(target.tree, rect=cam.rect(target.points))
    rows, cols = np.nonzero(ids >= 0)
    area = len(rows)
    hits, _ = cam.rays(world.scene.tree, pixels=np.column_stack((cols, rows)))
    owners = np.where(hits < 0, -1, world.scene.owners(hits))
    valid = np.isin(owners, [world.scene.names.index(n) for n in names])
    n = int(valid.sum())
    counts = Counter(owners[~valid].tolist())
    blockers = [
        dict(object=world.scene.names[int(k)] if k >= 0 else None, pixels=v, fraction=v / area)
        for k, v in counts.most_common()
    ]
    pixels = None
    if heat:
        pixels = np.full((cam.height, cam.width, 3), [27, 35, 47], np.uint8)
        pixels[rows, cols] = [250, 110, 72]
        pixels[rows[valid], cols[valid]] = [97, 228, 195]
    stack = _layers(world, target, cam, rows, cols, target_z) if layers and n < area else None
    return dict(
        objects=names,
        projected=area,
        visible=n,
        fraction=n / area if area else None,
        blocking_layers=stack,
        occluders=blockers,
        clipped=clipped,
        camera=cam.record(),
    ), pixels


def visible_check(world, rule, out=None):
    keys(
        rule,
        (
            "id",
            "kind",
            "target",
            "view",
            "center",
            "width",
            "height",
            "scale",
            "size",
            "padding",
            "minimum",
            "description",
            "layers",
        ),
        ("target",),
        "visibility check",
    )
    names = world.resolve(rule["target"])
    cam = camera_for(world, names, rule)
    info, pixels = visibility(world, names, cam, heat=out is not None, layers=rule.get("layers", True))
    minimum = number(rule.get("minimum", 0.5), 0, 1, "minimum")
    status = (
        "uncertain"
        if info["fraction"] is None or info["clipped"]
        else "pass"
        if info["fraction"] >= minimum
        else "fail"
    )
    if out:
        path = identifier(rule["id"]) + ".visibility.png"
        png(out / path, pixels)
        info["image"] = path
        if cam.width == cam.height and cam.width <= 800:
            actual = world.scene.render(cam)[0]
            single = world.group(names).render(cam)[0]
            info["evidence"] = identifier(rule["id"]) + ".cause.png"
            png(
                out / info["evidence"],
                sheet([("TARGET", single), ("ASSEMBLY", actual), ("HIDDEN / VISIBLE", pixels)], 3),
            )
    return dict(kind="visible", minimum=minimum, status=status, **info)


def center_check(world, rule):
    """Distance between the centers of two evaluated, world-axis bounding boxes."""
    keys(rule, ("id", "kind", "a", "b", "axes", "tolerance", "description"), ("a", "b"), "center check")
    axes = rule.get("axes", "xyz")
    if not isinstance(axes, str) or not axes or set(axes) - set("xyz"):
        raise ValueError("Choose axes x, y, z or a combination")
    left, right = world.resolve(rule["a"]), world.resolve(rule["b"])
    if set(left) & set(right):
        raise ValueError("Center groups must be disjoint")

    def middle(names):
        pts = world.group(names).points
        return (pts.min(0) + pts.max(0)) / 2

    a, b = middle(left), middle(right)
    vector = (b - a) * [k in axes for k in "xyz"]
    distance = float(np.linalg.norm(vector))
    tolerance = number(rule.get("tolerance", 1e-5), 0, name="tolerance")
    return dict(
        kind="center",
        status="pass" if distance <= tolerance else "fail",
        a=left,
        b=right,
        center_a=a.tolist(),
        center_b=b.tolist(),
        axes=axes,
        delta=vector.tolist(),
        distance=distance,
        tolerance=tolerance,
    )


def angle_check(world, rule):
    """Weight each requested view equally. A clipped or sub-pixel target is inconclusive."""
    keys(
        rule,
        (
            "id",
            "kind",
            "target",
            "views",
            "center",
            "width",
            "height",
            "scale",
            "size",
            "padding",
            "minimum",
            "floor",
            "description",
        ),
        ("target", "views"),
        "angle check",
    )
    views = rule["views"]
    if not isinstance(views, list) or not 2 <= len(views) <= 48:
        raise ValueError("Use 2 to 48 views for angles")
    minimum = number(rule.get("minimum", 0.5), 0, 1, "minimum")
    floor = number(rule.get("floor", 0), 0, 1, "floor")
    names = world.resolve(rule["target"])
    details = []
    directions = set()
    for view in views:
        cam = camera_for(world, names, {**rule, "view": view})
        direction = tuple(np.round(cam.axes[2], 7))
        if direction in directions:
            raise ValueError("Each angle must have a distinct direction")
        directions.add(direction)
        info, _ = visibility(world, names, cam, heat=False, layers=False)
        details.append(info)
    fractions = [d["fraction"] for d in details if d["fraction"] is not None and not d["clipped"]]
    average = worst = None
    status = "uncertain"
    if len(fractions) == len(details):
        average = sum(fractions) / len(fractions)
        worst = min(fractions)
        status = "pass" if average >= minimum and worst >= floor else "fail"
    return dict(
        kind="angles",
        status=status,
        minimum=minimum,
        floor=floor,
        fraction=average,
        worst=worst,
        details=details,
    )


def self_check(world, rule):
    """Find nonadjacent intersecting triangles within each mesh, not across different parts."""
    keys(rule, ("id", "kind", "target", "description", "limit"), ("target",), "self-intersection check")
    names = world.resolve(rule["target"])
    limit = integer(rule.get("limit", 30000), 1, 100000, "triangle limit per mesh")
    count = 0
    skipped = []
    records = []
    for key in names:
        m = world.surface(key)
        if len(m.tris) > limit:
            skipped.append(key)
            continue
        overlaps = m.tree.overlap(m.tree)
        total = 0
        examples = []
        for j in range(0, len(overlaps), 50000):
            block = np.asarray(overlaps[j : j + 50000], np.int32)
            keep = block[block[:, 0] < block[:, 1]]
            if not len(keep):
                continue
            a, b = m.tris[keep[:, 0]], m.tris[keep[:, 1]]
            bad = keep[~(a[:, :, None] == b[:, None, :]).any(axis=(1, 2))]
            total += len(bad)
            for pair in bad[: max(0, 3 - len(examples))]:
                examples.append(
                    dict(triangles=pair.tolist(), centers=m.points[m.tris[pair]].mean(axis=1).tolist())
                )
        if total:
            records.append(dict(objects=[key], pairs=total, examples=examples))
            count += total
    return dict(
        kind="self",
        status="fail" if count else "uncertain" if skipped else "pass",
        tested=len(names) - len(skipped),
        intersections=count,
        details=records,
        skipped=skipped,
        note="Pairs sharing a vertex are excluded. Only explicitly selected meshes were checked.",
    )


def evaluate(world, checks=None, out=None):
    from .character.audit import CHECKS

    rules = world.project.data["checks"] if checks is None else checks
    unique(rules)
    report = {}
    for rule in rules:
        if rule.get("kind") in CHECKS:
            record = CHECKS[rule["kind"]](world, rule)
        elif rule.get("kind") == "visible":
            record = visible_check(world, rule, out)
        elif rule.get("kind") == "angles":
            record = angle_check(world, rule)
        elif rule.get("kind") == "center":
            record = center_check(world, rule)
        elif rule.get("kind") == "self":
            record = self_check(world, rule)
        else:
            record = pair_check(world, rule)
        report[rule["id"]] = record
    return report


def mesh_health(world, names=None):
    items = []
    for key in world.scene.names if names is None else names:
        surface = world.surface(key)
        tri = surface.tris
        edges = np.concatenate((tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]))
        code = (np.minimum(edges[:, 0], edges[:, 1]).astype(np.int64) << 32) + np.maximum(
            edges[:, 0], edges[:, 1]
        )
        unique_edges, idx, counts = np.unique(code, return_inverse=True, return_counts=True)
        winding = np.bincount(idx.ravel(), (edges[:, 0] > edges[:, 1]).astype(float))
        row = dict(
            name=key,
            vertices=len(surface.points),
            triangles=len(tri),
            boundary=int((counts == 1).sum()),
            nonmanifold=int((counts > 2).sum()),
            inconsistent=int(((counts == 2) & (winding != 1)).sum()),
            tiny=int((surface.areas <= 1e-12).sum()),
        )
        items.append(row)
    fields = ("vertices", "triangles", "boundary", "nonmanifold", "inconsistent", "tiny")
    return dict(
        meshes=len(items),
        **{k: sum(t[k] for t in items) for k in fields},
        flagged=[r for r in items if any(r[k] for k in fields[2:])],
    )


def broad_pairs(items, limit):
    """Sweep on the widest axis. Truncate only with an explicit warning."""
    centers = np.stack([s.bounds.mean(0) for s in items])
    axis = int(np.ptp(centers, axis=0).argmax())
    active = []
    pairs = []
    for v in sorted(items, key=lambda a: a.bounds[0, axis]):
        active = [a for a in active if a.bounds[1, axis] >= v.bounds[0, axis]]
        for a in active:
            if not disjoint(v.bounds, a.bounds):
                if len(pairs) >= limit:
                    return pairs, False
                pairs.append((a, v))
        active.append(v)
    return pairs, True


def scan(world, *, max_pairs=30000, focus=None):
    """Unclassified contacts are observations. Intentional overlaps are common."""
    limit = integer(max_pairs, 1, 100000, "pair budget")
    all_items = world.scene.items
    if focus:
        selected = set(focus)
        pairs = []
        complete = True
        for a, b in combinations(all_items, 2):
            if a.name not in selected and b.name not in selected:
                continue
            if not disjoint(a.bounds, b.bounds):
                if len(pairs) >= limit:
                    complete = False
                    break
                pairs.append((a, b))
    else:
        pairs, complete = broad_pairs(all_items, limit)
    connected = set()
    findings = []
    for a, b in pairs:
        n = len(a.tree.overlap(b.tree))
        if n:
            connected.update([a.name, b.name])
            findings.append(dict(a=a.name, b=b.name, pairs=n))
    findings.sort(key=lambda k: (-k["pairs"], k["a"], k["b"]))
    return dict(
        complete=complete,
        tested=len(pairs),
        crossing_pairs=len(findings),
        isolated=sorted(set(focus or world.scene.names) - connected)
        if complete and len(all_items) > 1
        else [],
        intersections=findings,
        note="These are triangle contacts, not defects. Disjoint or enclosed shells can be intentional."
        if complete
        else "Pair budget exceeded. Isolation list suppressed. Narrow the focus or raise max_pairs.",
    )


def diagnose(world, folder, *, automatic=True, focus=None, max_pairs=30000, health=True):
    checks = evaluate(world, out=folder)
    main = dict(
        checks=checks,
        failed=[k for k, v in checks.items() if v["status"] == "fail"],
        uncertain=[k for k, v in checks.items() if v["status"] == "uncertain"],
    )
    if automatic:
        main["scan"] = scan(world, max_pairs=max_pairs, focus=focus)
    if health:
        main["health"] = mesh_health(world, focus)
    return main
