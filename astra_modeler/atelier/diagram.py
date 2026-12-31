# SPDX-License-Identifier: GPL-3.0-or-later
"""An offline four-view drawing of the hair guides, generated before any meshing."""

import json
from html import escape
from pathlib import Path
from string import Template

import numpy as np

from ..forms import _dense
from ..observe import dump
from . import references, sketch
from .geometry import unit
from .hair import Layout
from .settings import RANK, ZONE

# Display horizontal, vertical and depth (nearest last). The top view faces down the page.
VIEWS = {
    "front": ((1, 0, 0), (0, 0, 1), (0, -1, 0)),
    "profile": ((0, 1, 0), (0, 0, 1), (1, 0, 0)),
    "back": ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
    "crown": ((1, 0, 0), (0, -1, 0), (0, 0, -1)),
}
COLOUR = {
    "fringe": "#db6a43",
    "temple": "#d7a045",
    "crown": "#9186bc",
    "back": "#328f86",
    "tail": "#4179aa",
    "custom": "#a05677",
}


def path(pts):
    return "M" + " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)


def face(view, lines):
    basis = np.array(VIEWS[view])[:2].T

    def curve(k, open=False, tone="none", stroke="#718481", width=0.56):
        p = lines[k] @ basis
        return f'<path data-guide="{k}" d="{path(p)}{"" if open else "Z"}" stroke="{stroke}" stroke-width="{width}" fill="{tone}"/>'

    main = dict(front="front", back="front", profile="profile", crown="equator")[view]
    detail = curve(main, tone="#f9eee0", width=0.79)
    if view == "front":
        for side in (".L", ".R"):
            detail += curve("ear" + side, tone="#f9eee0")
            detail += curve("eyelid" + side, tone="white", stroke="#684b44", width=0.84)
            detail += curve("iris" + side, tone="#597571", stroke="#314848")
            detail += curve("brow" + side, True, stroke="#87674E", width=0.98)
        detail += curve("mouth", True, stroke="#ab6b69", width=0.78)
    elif view == "profile":
        detail += curve("ear.L", tone="#f9eee0") + curve("eyelid.L", tone="white")
        detail += curve("iris.L", tone="#597571") + curve("brow.L", True, stroke="#87674e", width=0.87)
    elif view == "crown":
        detail += (
            '<path d="M0 -60 V54 M-6 54 L0 59 L6 54" fill="none" stroke="#718481" stroke-dasharray="2 2"/>'
        )
    return f'<g data-sketch="face" pointer-events="none">{detail}</g>'


def blade(key, rec, axis, volume):
    control = np.asarray(rec["path"])
    xyz = _dense(control[:, :3], 4)
    points = xyz @ axis.T
    normal = unit(np.gradient(points[:, :2], axis=0)[:, ::-1] * [1, -1])
    # Project the wide and narrow sides of the section separately.
    w, d = _dense(control[:, 3:], 4, monotone=True).T
    major = unit(np.cross(np.gradient(xyz, axis=0), rec["facing"]))
    up = unit(np.cross(major, np.gradient(xyz, axis=0)))
    lateral = normal @ axis[:2]
    size = np.hypot(
        (major * lateral).sum(1) * w * volume, (up * lateral).sum(1) * d * (0.55 + 0.45 * volume)
    )
    offset = size[:, None] * normal
    wide = np.concatenate((points[:, :2] - offset, (points[:, :2] + offset)[::-1]))
    rank = RANK.index(rec["rank"])
    opacity = (0.9, 0.69, 0.48)[rank]
    width = (0.8, 0.54, 0.35)[rank]
    zone = rec["zone"]
    centerline = path(points[:, :2])
    if rec["weave"]:
        from .plait import bundle

        _, tracks = bundle(rec, volume)
        centerline = " ".join(path(track @ axis[:2].T) for track, *_ in tracks)
    group = (
        f'<g data-key="{key}" data-rank="{rank}" data-zone="{zone}">'
        f"<title>{key} · {zone}</title>"
        f'<path class="mass" d="{path(wide)}Z" fill="{COLOUR[zone]}" fill-opacity="{opacity}" stroke="#283c49" stroke-width=".34"/>'
        f'<path class="flow" d="{centerline}" fill="none" stroke="#fff9df" stroke-width="{width}" opacity=".89"/>'
        f"</g>"
    )
    return float(np.median(points[:, 2])), group


def marker(label, pt, axis):
    x, y, _ = axis @ pt
    return (
        f'<g transform="translate({x:.2f} {y:.2f})"><circle r="3.8" fill="#19363b" stroke="#fff" stroke-width=".8"/>'
        f'<text y="1.53" text-anchor="middle" font-size="4.6" fill="white">{label}</text></g>'
    )


def graphic(layout, name):
    cr = layout.cfg
    lines = sketch.guides(layout.face)
    style_label = (
        "FREEHAND" if cr["style"] == "free" else cr["style"].upper() + "    /    " + cr["fringe"].upper()
    )
    d = layout.description()
    stats = "  /  ".join(f"{n:02d} {k.upper()}" for k, n in d["counts"].items())
    sheet = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1720 892" width="1720" height="892" role="img" aria-label="Hair construction sheet">
    <rect width="1720" height="892" fill="#f3f1eb"/>
    <g font-family="Arial, sans-serif" fill="#183638">
    <text x="48" y="57" font-size="16" letter-spacing="4" fill="#1a716a">ASTRA   /   ATELIER     •     HAIR DESIGN</text>
    <text x="46" y="122" font-size="52" font-family="Georgia,serif">{escape(name)}</text>
    <text x="1668" y="57" font-size="16" letter-spacing="3" text-anchor="end">{style_label}</text>
    <text data-counts="" x="1668" y="113" font-size="18" letter-spacing="2" text-anchor="end">{stats}</text>"""
    ]
    points = np.vstack(list(np.asarray(p) for p in layout.paths.values()))
    for i, (view, basis) in enumerate(VIEWS.items()):
        axis = np.array(basis)
        q = points[:, :3] @ axis[:2].T
        r = points[:, 3:].max(axis=1, keepdims=True) * cr["volume"]
        low = np.minimum([-56, -62 if view == "crown" else 31], (q - r).min(axis=0))
        high = np.maximum([56, 68 if view == "crown" else 172], (q + r).max(axis=0))
        mid = (low + high) * 0.5
        scale = min(350 / (high[0] - low[0]), 444 / (high[1] - low[1]))
        x0 = 44 + i * 412
        label = ("FRONT", "PROFILE", "BACK", "TOP")[i]
        sheet.append(f"""<g transform="translate({x0} 158)">
        <rect width="396" height="540" rx="7" fill="#fffefb"/>
        <text x="22" y="36" font-size="16" fill="#66817c">0{i + 1}</text>
        <text x="66" y="36" font-size="16" letter-spacing="2">{label}</text>
        <path d="M20 53 H376" stroke="#d4d9d1"/>
        <g data-plane="{view}" transform="translate({198 - mid[0] * scale:.4f} {295 - mid[1] * scale:.4f}) scale({scale:.5f})">
        <path d="M0 {low[1]:.2f}V{high[1]:.2f}" fill="none" stroke="#b0c5be" stroke-width=".53" stroke-dasharray="3 2"/>""")
        layers = [blade(k, row, axis, cr["volume"]) for k, row in layout.records.items()]
        layers.append((-105 if view == "crown" else 0, face(view, lines)))
        sheet.extend(g for _, g in sorted(layers, key=lambda x: x[0]))
        if view == "front" and layout.cut and layout.outline:
            for radius, sign in ((1, -1), (2, 1)):
                edge = np.array([(sign * row[radius], row[0]) for row in layout.outline])
                sheet.append(
                    f'<path data-fit="outer" d="{path(edge)}" fill="none" stroke="#008c80" stroke-width="0.94" stroke-dasharray="2.7 1.4"/>'
                )
        if view in ("crown", "profile"):
            sheet.append(
                f'<path d="{path(np.asarray([layout.whorl, layout.part]) @ axis[:2].T)}" fill="none" stroke="#203d42" stroke-width="1" stroke-dasharray="2.5 1.6"/>'
            )
            sheet.append(marker("P", layout.part, axis))
            sheet.append(marker("W", layout.whorl, axis))
            for chain in layout.braids.values():
                sheet.append(marker("T", chain[-1], axis))
            if layout.tie:
                sheet.append(marker("T", layout.tie, axis))
        sheet.append("</g></g>")
    for j, zone in enumerate(ZONE):
        x = 54 + j * 184
        sheet.append(
            f'<circle cx="{x}" cy="746" r="8" fill="{COLOUR[zone]}"/><text x="{x + 22}" y="752" font-size="17" letter-spacing="1.7">{zone.upper()}</text>'
        )
    sheet.append(f"""<text x="1666" y="751" text-anchor="end" font-size="16">W   Whorl　　　 P   Parting　　　 T   Tie</text>
        <path d="M46 793H1672" stroke="#99aaa6"/>
        <text x="48" y="845" fill="#435f5d" font-size="18">Construction paths and approximate widths in head space. Verify depth, silhouette and eye visibility on the mesh.</text>
        <text x="1668" y="845" text-anchor="end" font-size="16" font-family="monospace">{d["plan_id"][:12]}</text></g></svg>""")
    return "".join(sheet)


def flags(check):
    """Map mesh evidence back to the stable clump names of a drawing."""
    concerns = []
    if check is None:
        return None
    for name in check["detached"]:
        concerns.append(dict(key=name, kind="detach"))
    for name, item in check["exposed_roots"].items():
        concerns.append(dict(key=name, kind="root", view=max(item["views"], key=item["views"].get)))
    for yaw, row in check["iris_covered"].items():
        for side, item in row.items():
            if item["fraction"] <= 0.15:
                continue
            for name, count in sorted(item["by_piece"].items(), key=lambda r: -r[1]):
                if count > 0.03 * item["samples"]:
                    concerns.append(
                        dict(
                            key=name,
                            kind="iris",
                            view=yaw,
                            side=side,
                            percent=round(100 * count / item["samples"]),
                        )
                    )
    return concerns


def write(folder, cfg, *, planning=False, check=None, editable=True):
    layout = Layout(cfg)
    data = layout.description()
    if not editable:
        # Reopening a sculpt should not manufacture an editor for an old recipe.
        dump(folder / "hair.json", data)
        return data
    from . import groom

    forecast = None
    distance = None
    from .hairfit import fringe_taper, residuals

    taper = fringe_taper(layout)
    if layout.cut and layout.outline:
        distance = residuals(layout)
        dump(folder / "hair-distance.json", {"plan_id": data["plan_id"], **distance})
    if planning:
        from . import sight

        forecast, option = sight.design(cfg, layout)
        if option:
            dump(folder / "fringe-option.json", option)
    requests = references.ask(cfg, data)
    artwork = None
    if "emblem" in cfg:
        from .insignia import sheet

        artwork = "emblem.svg"
        (folder / artwork).write_text(sheet(cfg["emblem"]), encoding="utf-8")
    if "paint" in cfg:
        from . import pigment

        (folder / "paint.svg").write_text(pigment.sheet(cfg["paint"]), encoding="utf-8")
    extent = groom.sheet(layout, cfg["name"])
    (folder / "strands.svg").write_text(extent, encoding="utf-8")
    graphic_svg = graphic(layout, cfg["name"])
    dump(folder / "hair.json", data)
    (folder / "hair.svg").write_text(graphic_svg, encoding="utf-8")
    opts = json.dumps(
        dict(
            recipe=cfg,
            plan=data,
            axes=VIEWS,
            colours=COLOUR,
            authored=layout.independent,
            strands=extent,
            findings=flags(check),
            forecast=forecast,
            distance=distance,
            taper=taper,
        ),
        ensure_ascii=True,
        allow_nan=False,
    )
    opts = opts.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = Path(__file__).with_name("hair.html").read_text(encoding="utf-8")
    html = Template(template).substitute(
        drawing=graphic_svg, options=opts, title=escape(cfg["name"]), briefs=references.panel(requests)
    )
    (folder / ("index.html" if planning else "hair.html")).write_text(html, encoding="utf-8")
    if planning:
        dump(folder / "recipe.json", cfg)
        dump(folder / "locks.json", layout.paths)
        dump(
            folder / "handoff.json",
            dict(
                format="astra-hair-review-1",
                portrait=dict(
                    guide="guide.json",
                    editor="face-guide.html",
                    fit="fit.json",
                    action="Inspect sampled marks and proposal.intervals under portrait in fit.json. Correct dots on the same source in face-guide.html before changing volumes.",
                )
                if (folder / "face-guide.html").is_file()
                else None,
                plan_id=data["plan_id"],
                hair_budget=data["budget"],
                extensions=cfg.get("extensions", []),
                eye_clearance=forecast,
                fringe_taper=taper,
                outline_report="hair-distance.json" if distance else None,
                board="index.html",
                sheet="hair.svg",
                emblem=artwork,
                paint="paint.svg" if "paint" in cfg else None,
                reference_policy=references.POLICY,
                reference_requests=requests,
                editable_paths="strands.svg",
                plan="hair.json",
                input="recipe.json",
                steps=[
                    "Establish the cut, whorl, parting and tie. Inspect the silhouette of primaries in all four views.",
                    "Check fringe_taper for abrupt mid-lock narrowing. Review the contact at the hairline, the weight over the brow and the route behind the ear.",
                    "Group secondaries. Parent tips follow their master unless explicitly overridden.",
                    "Check eye_clearance and the silhouette near both brows. Use a fringe option only when both eyes should be shown. Validate it with face, reverse and quarter renders.",
                    "Use SVG & 3D Design to edit front-ID and profile-ID paths on strands.svg. Import with --hair-svg, keeping the same recipe and data-plan.",
                    "Use the edited recipe to generate the next plan. Verify hair, eye occlusion and the profile on rendered geometry.",
                ],
                generated_mesh=False,
            ),
        )
    return data
