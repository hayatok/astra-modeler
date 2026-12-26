# SPDX-License-Identifier: GPL-3.0-or-later
"""Extra local inspections on the actual reopened stage. Not used to rank candidates."""

from html import escape

import numpy as np

from ..character.geometry import rotation
from ..scene import transform
from ..spec import digest
from ..surface import expressions
from . import optics

# Group • label • questions answered by inspecting the rendered files.
GROUPS = {
    "face": (
        "顔を上から見たとき",
        "左右の頬のへこみ、口角から輪郭までの余白、奥の目と横髪を確認。髪なしの同角度と照合してから原因を絞る。",
    ),
    "turn": (
        "横顔と後頭部",
        "隣り合う角度を順に見る。鼻と口の重なり、毛束の浮き、後頭部と襟足の形を確認。",
    ),
    "details": (
        "細部と接続",
        "まつ毛・光の二重化、飾りの留め具、袖と手首、指の重なり、脚と靴の接続を確認。",
    ),
    "blink": (
        "閉眼の途中",
        "25%、50%、75%、100%でハイライトのはみ出し、まつ毛の分裂、左右の閉じ方を確認。",
    ),
    "views": ("基準の視点", "選んだ案と正面、斜め、全体の印象を照合。"),
    "expressions": ("表情", "口角や眉の向き、左右の視線、まぶたの閉じ方を確認。"),
    "frames": ("動作", "指と袖の接続、髪や腕のめり込み、表情の変化を確認。"),
}
PITCHES = {35: (-60, -45, 0, 45, 60), 45: (-60, -45, -30, 0, 30, 45, 60)}
DETAILS = {
    "eye-L": ("Face.L.Eye.", "目元 L", 0, 0),
    "eye-R": ("Face.R.Eye.", "目元 R", 0, 0),
    "mouth": ("Face.Mouth", "口元", 20, -8),
    "star": ("Hair.Star", "髪飾り", 24, 15),
    "collar": ("Shirt.Collar", "襟", 18, 18),
    "ribbon": ("Ribbon.", "リボン", 0, 0),
    "belt": ("Belt.", "ベルト", -16, 2),
    "hand-L": ("Hand.L.", "手 L", 22, 0),
    "hand-R": ("Hand.R.", "手 R", 22, 0),
    "boots": ("Boot.", "足元", 34, 8),
}


def check_groups(groups, arm, motion):
    if len(groups) != len(set(groups)):
        raise ValueError("Choose each audit group once")
    if "blink" in groups and (not arm or motion):
        raise ValueError("Use --audit blink with a saved static rig")


def focused(context, meshes, row):
    # Fit the crop to the named pieces in their actual pose. Leave every occluder visible.
    graph = context.evaluated_depsgraph_get()
    for key, (prefix, title, yaw, pitch) in DETAILS.items():
        parts = [o.evaluated_get(graph) for k, o in meshes.items() if k.startswith(prefix)]
        if not parts:
            continue
        points = np.vstack([transform(np.asarray(o.bound_box), o.matrix_world) for o in parts])
        center, _, mat = optics.axes(row, "front" if prefix.startswith(("Hair.", "Face.")) else "full")
        if key.startswith("hand") or key == "star":
            yaw = abs(yaw) if (points.mean(axis=0) - center) @ mat[:, 0] > 0 else -abs(yaw)
        mat = mat @ rotation([0, 0, yaw]) @ rotation([-pitch, 0, 0])
        local = (points - center) @ mat
        mid = (local.max(axis=0) + local.min(axis=0)) * 0.5
        size = max(np.ptp(local[:, :2], axis=0)) * 1.38
        if size <= 1e-7 or not np.isfinite(points).all():
            raise ValueError("Invalid detail bounds for " + key)
        yield key, title, (center + mat @ mid, size, mat)


def angles(group, row):
    center, span, mat = optics.axes(row, "front")
    if group == "turn":
        # Fixed scale and center across the full sweep.
        directions = [(y, 0, False) for y in (-135, *range(-90, 91, 15), 135, 180)]
        span *= 1.42
    else:
        directions = [(y, p, False) for p, ys in PITCHES.items() for y in ys]
        directions.extend((y, 35, True) for y in (-45, 0, 45))
        directions.extend((y, -25, False) for y in (-45, 0, 45))
        span *= 1.14
    for yaw, pitch, bare in directions:
        title = f"横 {yaw:+}°　縦 {pitch:+}°" + ("　髪なし" if bare else "")
        basis = mat @ rotation([0, 0, yaw]) @ rotation([-pitch, 0, 0])
        yield title, (center, span, basis), bare, yaw, pitch


def active(meshes, pose, value):
    values = [
        block.value
        for o in meshes.values()
        if o.data.shape_keys and (block := o.data.shape_keys.key_blocks.get(pose))
    ]
    return sum(abs(v - value) < 0.001 for v in values), len(values)


def capture(context, groups, row, meshes, arm, render):
    result = {}
    bad = False
    for group in groups:
        shots = result[group] = {}

        def add(key, title, axes=None, bare=False, **meta):
            file = render("front", "audit-" + group + "-" + key + "-", axes, bare)
            shots[key] = dict(title=title, image=file.name, sha256=digest(file), **meta)

        if group == "details":
            for key, title, axes in focused(context, meshes, row):
                add(key, title, axes)
        elif group == "blink":
            for n in (25, 50, 75, 100):
                expressions.set_values(arm, {"Blink": n / 100})
                context.view_layer.update()
                n_active, total = active(meshes, "Blink", n / 100)
                if not total or n_active != total:
                    bad = True
                add(str(n), f"閉眼 {n}%", active=n_active, expected=total)
            expressions.set_values(arm, {})
            context.view_layer.update()
        else:
            for i, (title, axes, bare, yaw, pitch) in enumerate(angles(group, row)):
                add(f"{i + 1:02}", title, axes, bare, yaw=yaw, pitch=pitch, hair_hidden=bare)
    return result, bad


def annotate(pages, visibility):
    """Keep flags separate from file integrity. A designed fringe may cover an iris."""
    for frame in pages.get("face", {}).values():
        if frame["hair_hidden"]:
            continue
        targets = [v for v in visibility if (v["yaw"], v.get("pitch", 0)) == (frame["yaw"], frame["pitch"])]
        frame["iris"] = {}
        for eye in targets:
            block = eye["blocked"]
            frame["iris"][eye["side"]] = dict(
                ratio=eye["ratio"], status=eye["status"], occluder=max(block, key=block.get, default=None)
            )


def describe(shot):
    lines = []
    for side, r in shot.get("iris", {}).items():
        if r["status"] == "too_small":
            lines.append(side + " 基準不足")
        else:
            label = f"{side} {r['ratio']:.0%}"
            if r["status"] == "review" and r["occluder"]:
                label += " (" + r["occluder"] + ")"
            lines.append(label)
    return "　".join(lines)


def sheet(folder, report):
    # Only local image basenames and trusted labels. No third-party code or scripts.
    status = "再確認が必要" if report["status"] == "review" else "自動検査に合格"
    html = [
        """<!doctype html><html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'">
<title>Astra • 保存後の確認</title><style>
body{margin:auto;padding:2vw;max-width:1500px;font:15px/1.7 system-ui,sans-serif;background:#f2f5f5;color:#19353b}h1{font-size:26px}
h2{font-size:19px;margin:0}p{margin:.4em 0 1em}section{margin-top:24px}div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(230px,43vw),1fr));gap:10px}
a{display:block;text-decoration:none;text-align:center;background:white;border-radius:10px;color:#19565d;padding-bottom:8px;overflow:hidden;max-width:480px}
img{display:block;width:100%;margin-bottom:6px}small{color:#53626d}
</style></head><body><h1>Astra　保存後の確認</h1>""",
        f"<p>{status}　／　{report['meshes']} メッシュ</p>",
        "<small>画像を選ぶと拡大できます。L / R は補正前の虹彩のうち、髪に隠れず見える割合です。50%未満では主な毛束の名前を示します。好みと外観は別途確認してください。</small>",
    ]
    notes = [
        "# 保存後のレビュー",
        "",
        status,
        "",
        "決定した案と同じ画角で比較する。症状を画像名と座標で記録し、原因の推測、直す対象、維持する点、再検査の角度を分けて残す。",
        "",
    ]
    sections = {
        "views": report["views"],
        **report["audit"],
        "expressions": report["expressions"],
        "frames": report["frames"],
    }
    for group, shots in sections.items():
        if not shots:
            continue
        title, hint = GROUPS[group]
        html.append(f"<section><h2>{title}</h2><p>{hint}</p><div>")
        notes += ["## " + title, "", hint, ""]
        for key, row in shots.items():
            file = escape(row["image"])
            caption = escape(row.get("title", key))
            label = escape(describe(row))
            html.append(
                f'<a href="{file}"><img loading="lazy" src="{file}" alt="{caption}">{caption}<br><small>{label}</small></a>'
            )
            notes.append(f"- [ ] {caption}  [{file}]({file}) {label}".rstrip())
        html.append("</div></section>")
        notes.append("")
    html.append("</body></html>")
    (folder / "index.html").write_text("\n".join(html), encoding="utf-8")
    (folder / "inspect.md").write_text("\n".join(notes), encoding="utf-8")
