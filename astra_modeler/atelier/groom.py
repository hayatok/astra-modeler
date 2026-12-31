# SPDX-License-Identifier: GPL-3.0-or-later
"""Round-trip registered front/profile SVG centrelines and combine new paired curves."""

import re
from html import escape
from pathlib import Path

import numpy as np

from . import vector
from .hair import Layout
from .settings import RANK, resolve

AXES = {"front": 0, "profile": 1}
COLOURS = ("#174846", "#26887b", "#d1774a")


def framing(layout):
    pts = np.vstack(list(layout.paths.values()))
    lo = np.minimum(pts[:, :3].min(axis=0), [-60, -68, 24])
    hi = np.maximum(pts[:, :3].max(axis=0), [60, 73, 179])
    mid = (lo + hi) / 2
    scale = min(550 / (hi[2] - lo[2]), 440 / max(hi[:2] - lo[:2]))
    return {
        v: f"translate({(266 + i * 508) - scale * mid[i]:.4f} {405 - scale * mid[2]:.4f}) scale({scale:.6f})"
        for v, i in AXES.items()
    }


def sheet(layout, name):
    """Local coordinates remain in the paths. The group handles display scale."""
    from .diagram import face
    from .sketch import guides

    lines = guides(layout.face)

    key = layout.description()["plan_id"]
    out = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 752" width="1040" height="752" data-plan="{key}">
<title>{escape(name)} • Paired hair curves</title>
<rect width="1040" height="752" fill="#faf7f1"/>
<text x="39" y="40" font-family="Georgia,serif" font-size="23" fill="#153c38">{escape(name)}   /   Hair paths</text>
<text x="1002" y="39" font-family="monospace" text-anchor="end" font-size="13" fill="#457268">ASTRA    01     /     EDIT KNOTS</text>"""
    ]
    frames = framing(layout)
    for view, i in AXES.items():
        x = 22 + i * 508
        label = ("FRONT     /     X  •  ROW", "PROFILE   /     Y  •  ROW")[i]
        out.append(f"""<rect x="{x}" y="65" width="488" height="641" rx="7" fill="#fff" stroke="#e6dfd1"/>
<text x="{x + 20}" y="98" fill="#235f56" font-family="monospace" font-size="14">{label}</text>
<g id="{view}" transform="{frames[view]}">
{face(view, lines)}""")
        for lock, record in layout.records.items():
            pts = record["path"]
            d = "M" + " L".join(f"{p[i]},{p[2]}" for p in pts)
            if i == 0:
                dimensions = " ".join(f"{p[3]},{p[4]}" for p in pts)
                extra = f' data-sections="{dimensions}"'
                if record["weave"]:
                    extra += f' data-weave="{record["weave"]}"'
            else:
                extra = ""
            rank = RANK.index(record["rank"])
            tone = COLOURS[rank]
            thick = (1.20, 0.85, 0.6)[rank]
            out.append(
                f'<path id="{view}-{lock}" d="{d}"{extra} fill="none" stroke="{tone}" stroke-width="{thick}" stroke-linejoin="round" stroke-linecap="round"><title>{lock}</title></path>'
            )
        out.append("</g>")
    out.append(
        '<text x="37" y="733" font-size="13" font-family="sans-serif" fill="#346460">Edit path nodes in the local frame. Match rows when editing both views. Width and thickness live in data-sections.</text></svg>'
    )
    return "\n".join(out)


def curves(source, layout):
    doc = vector.document(Path(source), limit=884)
    token = doc.get("data-plan")
    if token and token != layout.description()["plan_id"]:
        raise ValueError("These paths belong to a different hair plan")
    frames = framing(layout)
    data = {}
    groups = set()
    for el in doc.iter():
        if "transform" in el.attrib:
            plane = el.get("id")
            if (
                plane not in AXES
                or (token and el.get("transform") != frames[plane])
                or (
                    not token
                    and not re.fullmatch(
                        r"translate\([-+.0-9, ]+\)(?: +scale\([.0-9]+\))?", el.get("transform")
                    )
                )
                or vector.tag(el) != "g"
                or plane in groups
            ):
                raise ValueError("Edit knots in the existing coordinates, without group or path transforms")
            groups.add(plane)
        if vector.tag(el) != "path":
            continue
        label = el.get("id", "")
        m = re.fullmatch(r"(front|profile)-([A-Za-z0-9]{1,16})", label)
        if not m:
            if label or not token:
                raise ValueError("Name each centreline front-Lock or profile-Lock")
            continue
        view, key = m.groups()
        if key in layout.records and not token:
            raise ValueError("Edit existing paths on a registered strands.svg sheet")
        entry = data.setdefault(key, {})
        if view in entry:
            raise ValueError("Duplicate SVG path " + label)
        entry[view] = el
    if not data or len(data) > 320:
        raise ValueError("Provide one or more named hair curves")
    if token and groups != set(AXES):
        raise ValueError("Missing the original front or profile group")
    return data


def sections(value, n):
    values = vector.points(value, 2 * n).reshape(-1, 2)
    if np.max(abs(values[-1])) > 0 or np.min(values[:-1]) <= 0:
        raise ValueError("Set both radii to zero at the tip only")
    return values


def combine(key, pair, old):
    """Use only changed projections. The other axes keep their exact values."""
    different = {}
    station = None
    for name, el in pair.items():
        seq = vector.path(el.get("d"), limit=35)
        coords = np.vstack([seq[0][0], *[s[-1] for s in seq]])
        if (
            old is None
            or len(coords) != len(old)
            or any(len(s) > 2 for s in seq)
            or not np.allclose(coords, old[:, [AXES[name], 2]], rtol=0, atol=1e-6)
        ):
            different[name] = seq
            if station and station != len(seq):
                raise ValueError("Different numbers of segments in the two paths for " + key)
            station = len(seq)
    if old is None and set(different) != set(AXES):
        raise ValueError("New locks require both front and profile for " + key)
    front = pair.get("front")
    attributes = front.attrib if front is not None else {}
    count = station + 1 if station else len(old)
    if (old is None or len(old) != count) and (
        set(different) != set(AXES) or "data-sections" not in attributes
    ):
        raise ValueError("Supply paired anchors and data-sections together for " + key)
    radii = sections(attributes["data-sections"], count) if "data-sections" in attributes else old[:, 3:]
    params = {}
    for field in (
        "zone",
        "rank",
        "turn",
        "tone",
        "segments",
        "detail",
        "facing",
        "weave",
        "follow",
        "follow_range",
    ):
        raw = attributes.get("data-" + field.replace("_", "-"))
        if raw is None:
            continue
        if field in ("zone", "rank", "follow"):
            params[field] = raw
        elif field == "follow_range":
            params[field] = vector.points(raw, 2).tolist()
        elif field == "facing":
            params[field] = vector.points(raw, 3).tolist()
        elif field in ("segments", "detail", "weave"):
            params[field] = int(raw)
        else:
            params[field] = float(raw)

    if not different:
        if np.allclose(radii, old[:, 3:], rtol=0, atol=1.0e-7) and not params:
            return None, {}
        return np.column_stack([old[:, :3], radii]).tolist(), params
    steps = int(attributes.get("data-samples", 4))
    if not 1 <= steps <= 16:
        raise ValueError("Use one to sixteen samples per curved section")
    pts = []
    for i in range(count - 1):
        size = steps if any(len(seq[i]) > 2 for seq in different.values()) else 1
        for h in range(0 if not i else 1, size + 1):
            t = h / size
            p = np.zeros(5)
            if old is not None and len(old) == count:
                p[:] = old[i] * (1 - t) + old[i + 1] * t
            p[3:] = radii[i] * (1 - t) + radii[i + 1] * t
            row = None
            for name, seq in different.items():
                col, z = vector.evaluate(seq[i], t)
                p[AXES[name]] = col
                if row is not None and abs(z - row) > 0.025:
                    raise ValueError(f"Mismatch in height on {key}, segment {i + 1}")
                row = float(z)
            p[2] = row
            pts.append(p.round(5).tolist())
    if not 3 <= len(pts) <= 36:
        raise ValueError(f"{key} needs 3–36 knots. Adjust data-samples or split the lock.")
    return pts, params


def apply(cfg, source):
    layout = Layout(cfg)
    entries = curves(source, layout)
    updates = {}
    styles = dict(cfg["lock_style"])
    for name, pair in entries.items():
        old = np.array(layout.paths[name], float) if name in layout.paths else None
        pts, params = combine(name, pair, old)
        if pts is None:
            continue
        # A registered sheet includes its braid count as an editable
        # attribute. Reimporting an unchanged sheet must be a no-op.
        if (
            old is not None
            and pts == old.tolist()
            and all(styles.get(name, {}).get(k) == v for k, v in params.items())
        ):
            continue
        updates[name] = pts
        if params:
            styles[name] = {**styles.get(name, {}), **params}
    new = resolve({**cfg, "locks": {**cfg["locks"], **updates}, "lock_style": styles})
    rebuilt = Layout(new)
    report = dict(
        source_plan=layout.description()["plan_id"],
        plan_id=rebuilt.description()["plan_id"],
        added=sorted(updates.keys() - layout.records.keys()),
        edited=sorted(updates.keys() & layout.records.keys()),
    )
    return new, report
