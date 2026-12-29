# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare expression and spacing in the reference camera, in drawing pixels.

These are diagnostics after fitting, never a loss, quality score or approval.
"""

import numpy as np

PAIRS = (
    ("aperture", "まぶたの開き", "upper", "lower", 1, "opening lid_balance"),
    ("rise", "目尻の上がり", "outer", "inner", 1, "tilt lid_peak"),
    ("brow_rise", "眉頭の上がり", "browIn", "browOut", 1, "brow brow_hook"),
    ("gap", "眉から上まぶた", "brow", "upper", 1, "brow_level brow_arch"),
    ("inset", "目頭から瞳", "inner", "pupil", 0, "iris_inset spacing"),
    ("iris", "虹彩の幅", "irisIn", "rim", 0, "iris"),
    ("line", "上まつげの厚み", "lashTop", "upper", 1, "lash"),
    ("tip", "まつげのはね上げ", "wing", "outer", 1, "wing_lift"),
    ("smile", "口角の上がり", "corner", "lip", 1, "smile lip_bow"),
)
SINGLE = (
    ("length", "鼻先から口", "nose", "lip", 1, "nose_level mouth_level"),
    ("mouth", "口の開き", "lip", "open", 1, "mouth mouth_shape"),
    ("chin", "下唇からあご先", "open", "chin", 1, "chin_length mouth_level"),
    ("spread", "目頭の間隔", "inner.R", "inner.L", 0, "spacing eyes"),
    ("span", "口の幅", "corner.R", "corner.L", 0, "mouth_width"),
)


def compare(cell, projected, camera):
    marks = cell["marks"]
    rows = []
    roll = np.radians(camera["roll"])
    basis = np.array([[np.cos(roll), np.sin(roll)], [-np.sin(roll), np.cos(roll)]])

    def add(spec, suffixes):
        code, label, first, second, axis, controls = spec
        pairs = []
        for side in suffixes:
            a = first + side
            b = second + side if second != "lip" else second
            if a in marks and b in marks:
                pairs.append((a, b, -1 if axis == 0 and side == ".R" else 1))
        if not pairs:
            return

        def span(points):
            return float(
                np.mean([sign * (np.subtract(points[b], points[a]) @ basis[axis]) for a, b, sign in pairs])
            )

        source, result = span(marks), span(projected)
        keys = {key for a, b, _ in pairs for key in (a, b)}
        rows.append(
            dict(
                id=code,
                label=label,
                source_px=round(source, 2),
                design_px=round(result, 2),
                delta_px=round(result - source, 2),
                controls=controls.split(),
                uses_holdout=bool(keys.intersection(cell["check"])),
                uses_sample=bool(keys.intersection(cell.get("sampled", []))),
                keys=sorted(keys),
            )
        )

    for item in PAIRS:
        add(item, (".R", ".L"))
    for item in SINGLE:
        add(item, ("",))
    return sorted(rows, key=lambda row: -abs(row["delta_px"]))


def table(rows):
    if not rows:
        return ""
    body = []
    for row in rows:
        mark = (" ※" if row["uses_holdout"] else "") + (" †" if row["uses_sample"] else "")
        label = row["label"] + mark
        body.append(
            f'<tr><th scope="row">{label}</th><td>{row["source_px"]:.1f}</td>'
            f"<td>{row['design_px']:.1f}</td><td>{row['delta_px']:+.1f}</td>"
            f"<td><code>{' · '.join(row['controls'])}</code></td></tr>"
        )
    return (
        '<details class="intervals" open><summary>目元と口元の間隔を比べる</summary>'
        "<p>原画と同じ画角で計算した距離（px）です。差が正なら設計のほうが大きくなります。"
        "両側が見えるときは左右の平均です。※ は検証点、† は自動で拾った点を含みます。</p>"
        "<div><table><thead><tr><th>部位</th><th>原画</th><th>設計</th><th>差</th>"
        "<th>調整候補</th></tr></thead><tbody>" + "".join(body) + "</tbody></table></div></details>"
    )
