# SPDX-License-Identifier: GPL-3.0-or-later
"""Connectivity of evaluated triangle islands, including clusters with internal contacts."""

import numpy as np

from ..spec import integer, keys


def islands(surface):
    """One label per triangle. Faces connected only through indices belong to one island."""
    tri = surface.tris
    x, y = tri[:, 0], tri[:, 1:]
    parent = np.arange(len(surface.points), dtype=np.int32)
    while True:
        a, b = parent[x, None], parent[y]
        mask = a != b
        if not mask.any():
            break
        small = np.minimum(a, b)[mask]
        large = np.maximum(a, b)[mask]
        np.minimum.at(parent, large, small)
        parent = parent[parent]
    labels, codes = np.unique(parent[x], return_inverse=True)
    return len(labels), codes.ravel()


def assembly(world, rule):
    """Report evaluated surface groups. An enclosed island with no crossings remains separate."""
    from ..diagnostics import broad_pairs

    keys(rule, ("id", "description", "kind", "target", "count", "limit"), ("target",), "assembly")
    limit = integer(rule.get("limit", 30000), 1, 100000, "pair limit")
    expected = integer(rule.get("count", 1), 1, 4096, "expected contact groups")
    items = [world.surface(n) for n in world.resolve(rule["target"])]
    pairs, complete = broad_pairs(items, limit)
    owner = {}
    index = []
    for item in items:
        count, label = islands(item)
        if count > 1:
            if len(pairs) >= limit:
                complete = False
            else:
                pairs.append((item, item))
        owner[item.name] = len(index) + label
        index.extend((item.name, i + 1) for i in range(count))
    if len(index) > 50000:
        raise ValueError("Choose a smaller assembly. At most 50000 islands per check.")
    parent = list(range(len(index)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in pairs:
        hits = a.tree.overlap(b.tree)
        if not hits:
            continue
        left, right = owner[a.name], owner[b.name]
        for p, q in set((int(left[i]), int(right[j])) for i, j in hits):
            p, q = root(p), root(q)
            if p != q:
                parent[max(p, q)] = min(p, q)
    groups = {}
    for i, record in enumerate(index):
        groups.setdefault(root(i), []).append(record)
    details = []
    for members in sorted(groups.values(), key=lambda v: (-len(v), v[0])):
        selected = {}
        for name, i in members:
            selected.setdefault(name, []).append(i)
        details.append(dict(objects=list(selected), islands=selected, size=len(members)))
    return dict(
        kind="assembly",
        status=("uncertain" if not complete else "pass" if len(details) == expected else "fail"),
        total_islands=len(index),
        groups=len(details),
        count=expected,
        details=details,
        pairs_checked=len(pairs),
        complete=complete,
        note="Triangle intersections or shared mesh vertices link islands. "
        "This does not imply welded, printable or physically supported geometry.",
    )
