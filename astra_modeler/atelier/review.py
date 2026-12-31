# SPDX-License-Identifier: GPL-3.0-or-later
"""A human-readable inspection board and a compact handoff to a design agent."""

import json
import string
from html import escape
from pathlib import Path

from ..observe import dump
from ..spec import digest, fingerprint
from . import balance, references
from .geometry import Proportions
from .stage import SHOTS

NOTES = {
    "head": (
        "face / hair",
        ["face", "portrait", "quarter", "reverse", "profile", "opposite", "high", "low", "crown", "nape"],
        "Check eyelids, catchlights, the chin in profile and the negative space between clumps.",
        "face.jaw, face.opening, hair.fringe, or one named curve from locks.json",
    ),
    "torso": (
        "torso / arms",
        ["front", "other", "chest", "hand"],
        "Follow the clavicle into the deltoid and elbow. Check cuffs in a wave.",
        "body.chest, body.shoulders, body.reach, body.arms, body.grip",
    ),
    "hips": (
        "hips / clothing",
        ["turn", "back", "side"],
        "Check the pelvis, waist, layered hems and attachments in a raised-leg pose.",
        "body.hips, body.waist, body.torso, outfit.length, outfit.flare",
    ),
    "legs": (
        "legs / footwear",
        ["front", "side", "knees", "boot"],
        "Check the knee, asymmetric calf, ankle spacing, sole height and contact in profile.",
        "body.legs, body.thighs, body.knees, body.calves, body.stance",
    ),
}


def suggest(views, report, comparison):
    steps = []
    if report["errors"] or report["review"]:
        steps.append(
            dict(
                area="deformation",
                action="Inspect the named surfaces and sample coordinates in audit.json",
                issues=report["errors"] + report["review"],
            )
        )
    rank = []
    if comparison:
        for view, record in comparison["views"].items():
            if record["cropped"]:
                steps.append(
                    dict(area="framing", view=view, action="Look for a truncated silhouette or narrow crop")
                )
            if record.get("reference_at_edge"):
                steps.append(
                    dict(area="framing", view=view, action="Check the reference outline at the crop edge")
                )
            for band, iou in record["bands"].items():
                rank.append((iou, band, view))
        if "portrait" in comparison:
            close = comparison["portrait"]
            steps.append(
                dict(
                    area="face projection",
                    inspect=["closeup-drawing.png", "closeup-aligned.png", "comparison.json"],
                    action="Check the three largest offsets against eyelid occlusion, expression and gaze. Verify the profile before changing facial depth.",
                    largest_offsets_px={
                        k: round(v, 3)
                        for k, v in sorted(close["per_mark"].items(), key=lambda p: -p[1])[:3]
                    },
                    gaze_in_comparison_only=close["gaze"],
                    holdout=close["holdout"],
                    intervals=close.get("intervals", []),
                    sampled=close.get("sampled", []),
                )
            )
    seen = set()
    for error, band, view in sorted(rank) + [(None, k, None) for k in NOTES]:
        if band in seen:
            continue
        seen.add(band)
        area, pictures, check, settings = NOTES[band]
        entry = dict(
            area=area,
            action=check,
            controls=settings,
            inspect=[k + ".png" for k in pictures if k in views],
            missing_angles=[k for k in pictures if k not in views],
        )
        if view:
            entry.update(diagnostic=view + "-delta.png", band_iou=error)
        steps.append(entry)
    return steps


def publish(
    folder,
    info,
    views,
    report,
    comparison,
    glb,
    *,
    source,
    capture,
    height,
    scene,
    against=None,
    make_ballot=False,
    scene_sha256=None,
):
    title = info["name"]
    steps = suggest(views, report, comparison)
    records = []
    from .diagram import write

    plan = write(
        folder, info["settings"], check=report["poses"]["current"].get("hair"), editable=not source
    )
    requests = references.ask(info["settings"], plan, report, comparison)
    from . import audit, pigment

    _, pieces = audit.members(scene)
    inventory, guides = pigment.inventory(pieces, info["settings"])
    colours = info["settings"].get("paint")
    dump(folder / "surfaces.json", inventory)
    if not source:
        (folder / "paint-map.svg").write_text(pigment.sheet(colours, guides), encoding="utf-8")
    if colours:
        dump(folder / "paint.json", dict(at_generation=info.get("applied_paint", [])))
    artwork = "emblem.svg" if not source and "emblem" in info["settings"] else None
    if glb:
        from .playback import write as player

        glb["preview"] = player(
            folder / glb["file"], editor=None if source else folder / "hair.html", keys=plan["clumps"]
        )
        dump(folder / "export.json", glb)
    stamp = fingerprint(info["settings"])
    unit = Proportions(info["settings"]["body"]).unit
    for k in views:
        yaw, pitch, *_ = SHOTS[k]
        camera = scene.objects[info["cameras"][k]]
        width = max(8, round(height * camera["aspect"]))
        extent = camera.data.ortho_scale / unit
        records.append(
            dict(
                view=k,
                file=k + ".png",
                yaw=yaw,
                pitch=pitch,
                size=[width, height],
                sha256=digest(folder / (k + ".png")),
                projection_id=fingerprint(
                    dict(
                        camera=camera.data.type,
                        size=[width, height],
                        matrix=[[round(x, 6) for x in row] for row in camera.matrix_world],
                        frame=[
                            round(v, 6)
                            for v in (
                                camera.data.ortho_scale,
                                camera.data.lens,
                                camera.data.shift_x,
                                camera.data.shift_y,
                            )
                        ],
                        fit=camera.data.sensor_fit,
                    )
                ),
                units_per_pixel=round(extent / max(width, height), 7),
            )
        )
    paired = ""
    matched = {}
    impression = None
    if against:
        from . import revision

        matched = revision.inspect(folder, against, records, comparison)
        paired = revision.panel(matched)
    if make_ballot and not (comparison and "portrait" in comparison):
        raise ValueError("Use --ballot with a portrait in the guide")
    if make_ballot:
        from . import ballot

        impression = ballot.publish(folder, comparison, records, matched)
    dump(
        folder / "handoff.json",
        dict(
            format="astra-atelier-review-1",
            workflow="SVG & 3D Design / inspect rendered geometry in context",
            scene_sha256=scene_sha256,
            production=dict(
                format="astra-workflow-1",
                start=[
                    "workflow",
                    "start",
                    "journal",
                    "--goal",
                    "<target>",
                    "--keep",
                    "<protected feature>",
                ],
                continue_with=["workflow", "status", "journal"],
                models="Inspect the saved .blend or the active scene. Keep source files and evidence separate.",
                scopes=["body", "face", "hair", "clothing", "shading", "rig"],
                decision="agent_or_artist_required",
            ),
            name=title,
            mode="reopened" if source else "new",
            renders=records,
            pin_input=dict(
                format="astra-pins-1",
                recipe_id=stamp,
                capture_id=capture["capture_id"],
                moves_allowed=capture["can_move"],
                coordinates="Image pixels from top left. Pick inside a mesh. Pass --pins pins.json on the same pose to inspect selection.json and optionally rebuild from proposal.json.",
            ),
            status=report["status"],
            protection=report.get("protection"),
            integrity=dict(passed=report["passed"], report="audit.json"),
            errors=report["errors"],
            review=report["review"],
            extensions=report.get("extensions", {}),
            inputs=["recipe.json", "locks.json", "hair.json"],
            extension_files=[
                f"extensions/{ref['id']}.json"
                for ref in info.get("extensions", {}).get("requires", [])
                if (folder / "extensions" / (ref["id"] + ".json")).is_file()
            ],
            emblem=artwork,
            surface_design=dict(
                inventory="surfaces.json",
                editable=None if source else "paint-map.svg",
                source="paint.svg" if colours and not source else None,
                report="paint.json" if colours else None,
                action="After checking proportions, use SVG & 3D Design to draw local closed paths. Rebuild a copy with --paint-svg and check a second view and a pose.",
            ),
            reference_policy=references.POLICY,
            reference_requests=requests,
            hair_budget=plan["budget"],
            hair_design=dict(
                plan_id=plan["plan_id"],
                diagram=None if source else "hair.svg",
                editable_paths=None if source else "strands.svg",
                editor=None if source else "hair.html",
                applied=[p["id"] for p in info["settings"].get("adjustments", [])],
                sections="adjust model.blend --sections -o rings",
                counts=plan["counts"],
                audit="audit.json#poses.current.hair",
                source="Recipe before finishing passes and manual mesh edits. Read actual sections from the saved scene.",
            ),
            impression=impression,
            alignment="comparison.json" if comparison else None,
            revision="revision.json" if against else None,
            output={
                "blend": None if source else "model.blend",
                "game": glb["file"] if glb else None,
                "preview": glb["preview"] if glb else None,
            },
            checks=steps,
            decision="visual review pending",
            next="Protect a good view. Make a local change on a copy. Compare the same framing and one unseen angle. Reopen exports.",
        ),
    )
    if not source:
        (folder / "guide-editor.html").write_bytes(Path(__file__).with_name("guide.html").read_bytes())
    links = [
        ("hair.html", "髪の設計"),
        ("guide-editor.html", "設定画の計測"),
        ("handoff.json", "レビュー項目"),
        ("audit.json", "検査"),
        ("recipe.json", "生成条件"),
        ("locks.json", "毛束の制御点"),
        ("surfaces.json", "部品と座標"),
        ("paint-map.svg", "着色の下絵"),
    ]
    if (folder / "face-guide.html").exists():
        links.insert(0, ("face-guide.html", "顔の点を直す"))
    if colours:
        links.extend([("paint.svg", "着色の SVG"), ("paint.json", "着色範囲")])
    if artwork:
        links.append((artwork, "装飾の SVG"))
    if not source:
        links.insert(0, ("model.blend", "Blender"))
    if glb:
        links.insert(int(not source), ("model.glb", "glTF"))
        links.insert(0, ("model.html", "3D で確認"))
    if comparison:
        links += [("guide.json", "計測点"), ("comparison.json", "輪郭の比較")]
    if against:
        links.append(("revision.json", "前の案との差"))
    if (folder / "outline.json").exists():
        links.append(("outline.json", "体型の輪郭調整"))
    if (folder / "fit.json").exists():
        links.append(("fit.json", "調整案"))
    if (folder / "selection.json").exists():
        links.append(("selection.json", "指定した部品"))
    if (folder / "proposal.json").exists():
        links.append(("proposal.json", "局所修正案"))
    if impression:
        links.insert(0, ("impression.html", "顔の印象を見比べる"))
    links = [(url, label) for url, label in links if (folder / url).is_file()]
    nav = "".join(f'<a href="{url}">{label}</a>' for url, label in links)
    shots = "".join(f'<a href="{k}.png"><img alt="{k}" src="{k}.png"><span>{k}</span></a>' for k in views)
    cells = ""
    if comparison:
        for k, item in comparison["views"].items():
            value = f"{item['iou']:.3f}"
            if item["cropped"]:
                value += "　モデルが外枠に接しています"
            if item.get("reference_at_edge"):
                value += "　設定画の端を確認"
            if item.get("model_outside_crop_px"):
                value += f"　元の枠外を含む（{item['model_outside_crop_px']:,} px）"
            cells += f"""<section><h3>{k}　<i>IoU {value}</i></h3><div class="panes">
            <img alt="設定画" src="{k}-drawing.png"><div class="wipe"><img alt="生成結果" src="{k}-aligned.png">
            <img class="over" alt="重ね合わせ" src="{k}-drawing.png"></div>
            <img alt="輪郭の差" src="{k}-delta.png"></div>
            <label>重ね合わせ<input type="range" min="0" max="100" value="0">設定画</label></section>"""
    issues = escape(", ".join(report["errors"] + report["review"]) or "対象範囲内で検出なし")
    status = report["status"]
    issues = (
        f"技術検査　エラー {status['error_count']} 件　／　要確認 {status['review_count']} 件　／　目視待ち<br>"
        + issues
    )
    stats = f"{report['triangles']:,} triangles　　{report['rig']['bones']} bones"
    page = Path(__file__).with_name("review.html").read_text(encoding="utf-8")

    content = string.Template(page).substitute(
        name=escape(title),
        stats=stats,
        briefs=references.panel(requests),
        links=nav,
        shots=shots,
        comparisons=cells,
        closeup=portrait_panel(comparison.get("portrait")) if comparison else "",
        paired=paired,
        issues=issues,
        manifest=json.dumps(
            dict(views=records, stamp=stamp, **capture, room=32 - len(info["settings"].get("sculpt", []))),
            allow_nan=False,
        ),
        mode="保存データの確認" if source else "新規モデル",
    )
    (folder / "index.html").write_text(content, encoding="utf-8")


def current(context, folder, views, height=800, *, drawing=None, layout=None, against=None):
    """Export the live scene for review; return its render settings even on cancellation."""
    from ..surface.stage import render
    from . import audit, pick

    scene = context.scene
    info = audit.read_stage(scene)
    info["cameras"] = {
        obj["shot"]: obj.name for obj in scene.objects if obj.type == "CAMERA" and obj.get("shot") in SHOTS
    }
    if not scene.camera or "aspect" not in scene.camera:
        raise ValueError("Select a standard Atelier camera first")
    state = pick.capture(scene)
    if against and not (against / "handoff.json").is_file():
        raise ValueError("Select the review folder containing handoff.json")
    if drawing:
        if not layout or not drawing.is_file():
            raise ValueError("Select a reference sheet and its measurement JSON")
        if not state["can_move"]:
            raise ValueError("Use a standing, aligned model to compare a reference sheet")
    report = audit.inspect(context)
    from .portrait import annotate

    annotate(report, info["settings"], layout)
    comparison = None
    settings = scene.render
    attrs = (
        "resolution_x",
        "resolution_y",
        "resolution_percentage",
        "pixel_aspect_x",
        "pixel_aspect_y",
        "use_border",
        "use_sequencer",
        "use_compositing",
        "film_transparent",
        "filepath",
    )
    saved = {key: getattr(settings, key) for key in attrs}
    samples = scene.cycles.samples
    image = settings.image_settings
    fmt, mode, depth = image.file_format, image.color_mode, image.color_depth
    try:
        scene.cycles.samples = min(6, samples)
        settings.resolution_percentage = 100
        settings.film_transparent = settings.use_border = settings.use_sequencer = (
            settings.use_compositing
        ) = False
        settings.pixel_aspect_x = settings.pixel_aspect_y = 1.0
        image.file_format, image.color_mode, image.color_depth = "PNG", "RGB", "8"
        render(scene, info, views, folder, height)
        if drawing:
            from .sheets import compare

            comparison = compare(scene, drawing, layout, folder, info["settings"]["body"]["height"])
            from .measure import frozen

            dump(folder / "guide.json", frozen(layout, comparison))
            dump(folder / "comparison.json", comparison)
    finally:
        scene.cycles.samples = samples
        image.file_format = fmt
        # Some output formats have a single mode/depth and hide the RNA enum.
        if image.color_mode != mode:
            image.color_mode = mode
        if image.color_depth != depth:
            image.color_depth = depth
        for key, value in saved.items():
            setattr(settings, key, value)
    dump(folder / "audit.json", report)
    dump(folder / "recipe.json", info["settings"])
    dump(folder / "locks.json", info["locks"])
    publish(
        folder,
        info,
        views,
        report,
        comparison,
        None,
        source=True,
        capture=state,
        height=height,
        scene=scene,
        against=against,
    )


def portrait_panel(cell):
    """The overlay compares projected design stations and the original drawing."""
    if not cell:
        return ""
    w, h = cell["crop"][2:]
    points = []
    errors = []
    from .portrait import DETAIL

    names = {
        **DETAIL,
        "chin": "あご先",
        "nose": "鼻先",
        "inner": "目頭",
        "outer": "目尻",
        "jaw": "あご線",
        "cheek": "頬",
        "lip": "上唇",
        "open": "下唇",
        "corner": "口角",
        "upper": "上まぶた",
        "lower": "下まぶた",
        "pupil": "瞳",
        "rim": "虹彩外縁",
        "brow": "眉中央",
        "browIn": "眉頭",
        "browOut": "眉尻",
    }
    radius = max(w, h) / 180
    for key, value in sorted(cell["per_mark"].items(), key=lambda p: -p[1]):
        x, y = cell["observed"][key]
        u, v = cell["projected"][key]
        reserve = key in cell["holdout"]
        sampled = key in cell.get("sampled", [])
        color = "#8252b1" if reserve else "#b76d0d" if sampled else "#d84031"
        main, _, side = key.partition(".")
        name = {"L": "左", "R": "右", "": ""}[side] + names[main]
        points.append(f"""<path d="M{x} {y} L{u} {v}" stroke="#382e2d" stroke-width="{radius * 0.54}"/>
        <circle cx="{x}" cy="{y}" r="{radius * 1.1}" fill="{color}" stroke="white" stroke-width="{radius * 0.29}"/>
        <circle cx="{u}" cy="{v}" r="{radius * 0.84}" stroke="#0e7065" fill="none" stroke-width="{radius * 0.57}"/>""")
        if len(errors) < 5:
            hold = "（検証）" if reserve else "（自動）" if sampled else ""
            errors.append(f"<li>{name}{hold}　{value:.1f} px</li>")
    holdout = cell["holdout_rms_px"]
    holdout = f"　検証用 {holdout:.1f} px" if holdout is not None else ""
    gaze = cell["gaze"]
    direction = "Look.L" if gaze > 0 else "Look.R"
    return f"""<h2>顔の角度をそろえて見比べる</h2><section class="closeup">
    <figure class="still"><img alt="設定画の顔" src="closeup-drawing.png"></figure>
    <figure class="wipe"><img alt="3D の顔" src="closeup-aligned.png">
    <img class="over" alt="設定画の顔を重ねる" src="closeup-drawing.png">
    <svg viewBox="0 0 {w} {h}" hidden aria-hidden="true">{"".join(points)}</svg></figure>
    <div><h3>基準点のずれ</h3>
    <label>3D<input type="range" min="0" max="100" value="0">設定画</label>
    <label><input type="checkbox">基準点を重ねる</label>
    <p><em>緑の輪は設計上の位置</em>、<strong>赤は手動の点</strong>、<span style="color:#985408">黄土色は自動点</span>、<span class="mark">紫は検証用の点</span>です。左右は本人から見た向きです。</p>
    <p>二乗平均平方根　調整用 {cell["rms_px"]:.1f} px{holdout}</p>
    <ol>{"".join(errors)}</ol><p>視線の表示値　{direction}　{abs(gaze):.2f}</p>
    <p>画像は実際のメッシュです。緑の輪は生成条件と視線から計算した目安で、手作業の変形やほかの表情は含みません。横顔でも曲面を確認します。</p></div></section>{balance.table(cell.get("intervals", []))}"""
