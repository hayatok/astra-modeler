# SPDX-License-Identifier: GPL-3.0-or-later
"""Render angle sheets from one locked orthographic rig. No model uploads or network calls."""

import math
from uuid import uuid4

import numpy as np

from ..character import pose
from ..character.construct import construct, read_character
from ..character.geometry import rotation
from ..images import png
from ..motion import Changes
from ..observe import dump, fresh
from ..projection import Camera, World, basis
from ..spec import digest, fingerprint, integer, number, read
from ..studio import options, session, verify
from . import capture, progress
from .depth import local_basis
from .proposal import IRISES
from .viewer import image, page

PRESETS = {
    "sheet": (0, 45, 90, -45, -90, 180),
    "arc": (90, 45, 0, -45, -90),
    "orbit": (0, 45, 90, 135, 180, -135, -90, -45),
    "spin": tuple(range(0, 181, 15)) + tuple(range(-165, 0, 15)),
}
FORMAT = "astra-turnaround-1"


def directions(preset, angles, size):
    integer(size, 128, 1024, "image size")
    values = PRESETS[preset] if angles is None else angles
    if not 2 <= len(values) <= 24 or len(values) * size * size > 12 * 1024**2:
        raise ValueError("Choose 2 to 24 views totaling at most 12 megapixels")
    yaws = [integer(y, -180, 180, "yaw") for y in values]
    if len(set(y % 360 for y in yaws)) != len(yaws):
        raise ValueError("Choose distinct camera directions")
    return yaws


def name(yaw):
    if yaw == 0:
        return "front"
    if abs(yaw) == 180:
        return "back"
    return ("p" if yaw > 0 else "m") + f"{abs(yaw):03}"


def camera_view(yaw, pitch, axes):
    """A Blender world view matching this head-relative or body-relative frame."""
    right, _, eye = basis(dict(yaw=yaw, pitch=pitch)) @ axes.T
    view = dict(
        yaw=math.degrees(math.atan2(eye[0], -eye[1])),
        pitch=math.degrees(math.atan2(eye[2], math.hypot(eye[0], eye[1]))),
    )
    x, up, _ = basis(view)
    return dict(**view, roll=math.degrees(math.atan2(up @ right, x @ right)))


def framing(row, subject, points, width):
    """Use one spinning cylinder, never recenter per angle or on a loose accessory."""
    unit = row.get("scale", 1)
    origin = np.array(row.get("origin", [0, 0, 0]), dtype=float)
    base = rotation(row.get("rotate", [0, 0, 0]))
    if subject == "head":
        axes = local_basis(row)
        center = np.array([0, 0, 0.14 + (8.9 if row.get("part") == "figure" else 0)])
        pivot = pose.pivot(row)
        center = origin + unit * (base @ pivot + axes @ (center - pivot))
        span = 1.76 * unit
    elif subject == "whole":
        axes = base
        # Anchor a figure at a fixed height so a hat or a swinging strand can't
        # translate the next comparison. A specified span also fixes the scale.
        if points is None or row.get("part") == "figure":
            center = origin + axes[:, 2] * 5 * unit
            span = 10.8 * unit
            if points is not None:
                span = max(span, 2.08 * float(np.linalg.norm(points - center, axis=1).max()))
        else:
            projected = (points - origin) @ axes
            center = origin + axes @ ((projected.max(axis=0) + projected.min(axis=0)) / 2)
            span = 2.14 * float(np.linalg.norm(points - center, axis=1).max())
    else:
        raise ValueError("Choose head or whole framing")
    if width is not None:
        span = number(width, 0.5, 50, "frame span") * unit
    return center.tolist(), axes, span


def head_span(points, center, axes, pitch, unit, minimum):
    local = (points - center) @ axes
    crown = local[local[:, 2] >= -0.62 * unit]
    if not len(crown):
        return minimum
    radius = np.hypot(crown[:, 0], crown[:, 1])
    angle = math.radians(abs(pitch))
    height = math.cos(angle) * np.abs(crown[:, 2]) + math.sin(angle) * radius
    return max(minimum, 2.1 * float(max(radius.max(), height.max())))


class Visibility:
    """Distinguish a naturally hidden eye from occlusion by hair or an accessory."""

    def __init__(self, world, name):
        self.world = world
        self.labels = [""] + [
            world.all[key].get("astra_piece") or key.removeprefix(name + ".") for key in world.scene.names
        ]
        face = [key for key, item in zip(world.scene.names, self.labels[1:]) if item.startswith("Face.")]
        self.face = world.group(face) if face else None

    def measure(self, camera, owner):
        result = {}
        for key, side in zip(IRISES, ("L", "R")):
            if not self.face or self.labels.count(key) != 1:
                continue
            rec = capture.iris_visibility(self.world, self.face, camera, owner + 1, self.labels, key)
            rec["status"] = (
                "too_small" if rec["bare"] < 24 else "review" if rec["ratio"] < 0.75 else "visible"
            )
            result[side] = rec
        return result


def draw(geometry, camera, unit, samples, visibility):
    """Shaded diffuse vertex colors and depth discontinuities from the very same rays."""
    if samples == 2:
        camera = Camera(
            **{
                **camera.record(),
                "width": camera.width * 2,
                "height": camera.height * 2,
                "scale": camera.scale * 2,
            }
        )
    rgb, owner, z = geometry.render(camera, background=(255, 255, 255))
    surface = owner >= 0
    edges = np.zeros_like(surface)
    # Edges follow true occlusions; do not draw the triangular tessellation.
    for axis in (0, 1):
        for offset in (-1, 1):
            other = np.roll(z, offset, axis=axis)
            border = surface & (z + 0.024 * unit < other)
            if axis == 0:
                border[0 if offset == 1 else -1, :] = False
            else:
                border[:, 0 if offset == 1 else -1] = False
            edges |= border
    ink = np.full_like(rgb, 255)
    ink[edges] = [49, 57, 69]
    if samples == 2:

        def reduce(values):
            return np.rint(
                values.reshape(camera.height // 2, 2, camera.width // 2, 2, 3).mean(axis=(1, 3))
            ).astype(np.uint8)

        rgb, ink = reduce(rgb), reduce(ink)
    return rgb, ink, visibility.measure(camera, owner)


def grid(frames, columns):
    n = frames[0].shape[0]
    rows = math.ceil(len(frames) / columns)
    sheet = np.full((rows * n, columns * n, 3), 255, np.uint8)
    for i, frame in enumerate(frames):
        y, x = divmod(i, columns)
        sheet[y * n : (y + 1) * n, x * n : (x + 1) * n] = frame
    return sheet


def guides(cam, center, axes, unit, row, subject):
    """Construction heights, projected through the same rig as the PNGs."""
    if subject == "whole":
        if row and row.get("part") != "figure":
            return {}
        pivot = 5
        z = dict(eyes=8.916, shoulders=8.04, hips=6.086, knees=3.39, ground=0.0)
    else:
        pivot = 0.14
        face = row.get("face", {})
        z = dict(
            eyes=0.016 + face.get("eye_height", 0),
            nose=-0.148,
            mouth=-0.257 + face.get("mouth_height", 0),
            chin=-0.432,
        )
    points = np.asarray(center) + (np.array(list(z.values())) - pivot)[:, None] * unit * axes[:, 2]
    return dict(zip(z, cam.project(points)[:, 1].round(4).tolist()))


def scaffold(size, lines):
    rgb = np.full((size, size, 3), 255, np.uint8)
    rgb[:, size // 2] = [183, 203, 219]
    for key, y in lines.items():
        if 0 <= y < size:
            rgb[int(y)] = [152, 186, 191] if key == "eyes" else [213, 226, 227]
    rgb[0] = rgb[-1] = rgb[:, 0] = rgb[:, -1] = [230, 233, 237]
    return rgb


LEVEL_NAMES = dict(
    eyes="目",
    nose="鼻",
    mouth="口",
    chin="あご",
    shoulders="肩",
    hips="腰",
    knees="ひざ",
    ground="地面",
)


def direction(yaw, japanese):
    if not yaw:
        return "正面" if japanese else "front"
    if abs(yaw) == 180:
        return "背面" if japanese else "back"
    rear = abs(yaw) > 90
    side = abs(yaw) == 90
    if japanese:
        label = "横顔" if side else "斜め後ろ" if rear else "斜め前"
        facing = "左" if yaw > 0 else "右"
        return f"{label}（顔は画面の{facing}{'奥' if rear else ''}を向きます）"
    label = "profile" if side else "rear oblique" if rear else "front oblique"
    return label + (", facing image left" if yaw > 0 else ", facing image right")


def brief(meta, *, japanese=False):
    """Draw from the exact camera order, including custom non-horizontal views."""
    frames = meta["frames"]
    cols, rows = meta["columns"], meta["rows"]
    head = meta["region"] == "head"
    if japanese:
        subject = "頭頂から首までの顔と髪" if head else "頭頂から足元までの全身"
        lines = [
            f"作画担当者は、原画やデザイン案に合わせて、同じキャラクターの{subject}を{len(frames)}方向から描いてください。",
            f"作画担当者は、同じ大きさの正方形を横{cols}列、縦{rows}段に、隙間なく並べてください。枠の番号は左上から右へ、上段から下段へ進みます。",
            "キャラクターは表情、姿勢、頭に対する視線の向きを保ちます。カメラだけが指定の角度に移動します。",
            "作画担当者は平行投影を使い、すべての枠で縮尺と回転軸をそろえてください。各図を別々に拡大したり中央に寄せたりすると、部品の位置を比べられなくなります。",
            "作画担当者は顔立ちと色を統一し、髪の分け目、毛束の根元、衣装の縫い目や留め具、飾りを本人の同じ側に残してください。左右の図は別々に描き、奥に回った部品は自然に隠してください。",
            "作画担当者は背景を白にし、完成した絵から補助線、枠線、文字、角度の表示、番号を取り除いてください。",
        ]
    else:
        subject = "head and neck" if head else "entire model, including the feet or lowest visible element"
        lines = [
            f"Create a clean turnaround drawing of the same {subject} from {len(frames)} directions.",
            f"Use exactly {cols} columns and {rows} rows of equal square cells without gaps. Read left to right, top to bottom.",
            "Keep the identity, shapes and colors in the original drawing or design brief. Follow the layout for camera directions, scale and alignment.",
            "Move only the camera around one fixed three-dimensional character. Orthographic projection. No perspective, roll or pose changes.",
            "Keep one scale, pivot, expression and gaze relative to the head. Do not center or enlarge each view separately.",
            "Keep the anatomical sides of asymmetrical parts, hair roots, closures, seams and accessories. Never mirror the opposite view. Respect self-occlusion.",
            "Plain white background. No printed guides, words, angles, borders, contact shadows or panel numbers in the result.",
        ]
    heights = [
        f"{LEVEL_NAMES[k] if japanese else k} {100 * value / meta['size']:.1f}%"
        for k, value in frames[0]["levels"].items()
        if 0 <= value < meta["size"]
    ]
    if heights:
        lines.append(
            "台紙の横線は、各枠の上端から測った高さの目安です。各部位の位置は上から"
            + "、".join(heights)
            + "です。原画と異なる場合、作画担当者は原画の比率を全方向で保ってください。"
            if japanese
            else "Suggested heights from the top of each cell, subject to the proportions in the original design: "
            + ", ".join(heights)
            + "."
        )
    if any(f["pitch"] for f in frames):
        lines.append(
            "仰角が正のとき、カメラは上から見下ろします。仰角が負のとき、カメラは下から見上げます。各部位の画面上の高さは、奥行きに応じて変わります。"
            if japanese
            else "Positive elevation looks down, negative elevation looks up. Projected eye heights can change with depth."
        )
    if len(frames) > 8:
        lines.append(
            "作画担当者が何回かに分けて描く場合も、キャラクターの姿勢、回転軸、縮尺、カメラの投影方式を統一してください。"
            if japanese
            else "If drawing in batches, keep the same pivot, character, lens and scale for every batch."
        )
    lines.append("")
    for i, frame in enumerate(frames, 1):
        y, p = frame["yaw"], frame["pitch"]
        label = direction(y, japanese)
        yaw = f"{y:+d}" if y else "0"
        pitch = f"{p:+g}" if p else "0"
        lines.append(
            f"{i}枚目　{label}　水平角 {yaw}度、仰角 {pitch}度"
            if japanese
            else f"{i}. {label}, camera yaw {yaw} degrees, elevation {pitch} degrees."
        )
    if len(frames) < rows * cols:
        lines.append(
            "作画担当者は最後に余った枠を空白のまま残してください。"
            if japanese
            else "Leave any remaining cells at the end blank."
        )
    return "\n".join(lines) + "\n"


def export(world, row, out, args, *, frame=None, prefix=None, assess=None):
    yaws = directions(args.preset, args.yaws, args.size)
    pitch = number(args.pitch, -55, 55, "pitch")
    size = args.size
    cols = (
        {"arc": 5, "sheet": 3, "orbit": 4, "spin": 6}[args.preset]
        if args.yaws is None
        else min(5, math.ceil(math.sqrt(1.5 * len(yaws))))
    )
    geometry = world.scene if world else None
    points = geometry.points if geometry else None
    visibility = Visibility(world, prefix or row["name"]) if world else None
    center, axes, width = framing(row, args.region, points, args.span)
    unit = row.get("scale", 1)
    if geometry and args.include_collection and args.region == "head" and args.span is None:
        # Keep tall and off-center accessories in the shot throughout the arc.
        # Ignore the lower body when fitting the head. Explicit framing always wins.
        width = head_span(points, center, axes, pitch, unit, width)
    distance = float(np.linalg.norm(points - center, axis=1).max()) + width if geometry else 10.0
    meta = dict(
        format=FORMAT,
        source=fingerprint(row) if geometry else None,
        region=args.region,
        stage=args.stage,
        frame=frame,
        collection=args.include_collection,
        size=size,
        span=width,
        frame_width=width / unit,
        samples=args.samples,
        columns=cols,
        rows=math.ceil(len(yaws) / cols),
        frames=[],
    )
    tiles, linework, layouts = [], [], []
    with fresh(out) as folder:
        if assess:
            with progress.interval(0.03, 0.7, "Hair clearance"):
                report = assess(folder)
            meta["clearance"] = report["id"]
        for i, yaw in enumerate(yaws):
            progress.publish(
                (0.71 + 0.2 * i / len(yaws)) if assess else (0.05 + 0.85 * i / len(yaws)),
                f"Drawing angle {i + 1}/{len(yaws)}",
            )
            camera = Camera(camera_view(yaw, pitch, axes), center, size / width, size, size, distance)
            calibration = camera.record()
            del calibration["distance"]
            levels = guides(camera, center, axes, unit, row, args.region) if pitch == 0 else {}
            layout = scaffold(size, levels)
            key = name(yaw)
            entry = dict(
                id=key, yaw=yaw, pitch=pitch, camera=calibration, axes=camera.axes.tolist(), levels=levels
            )
            if geometry:
                rgb, lines, entry["eyes"] = draw(geometry, camera, unit, args.samples, visibility)
                # A rear silhouette is not a request to make the eyes visible.
                gaze = local_basis(row).T @ camera.axes[2]
                if gaze[1] > 1e-5:
                    for eye in entry["eyes"].values():
                        eye["status"] = "rear"
                tiles.append(rgb)
                linework.append(lines)
                png(folder / (key + ".lines.png"), lines)
                entry["lines_sha256"] = digest(folder / (key + ".lines.png"))
            png(folder / (key + ".png"), rgb if geometry else layout)
            entry["sha256"] = digest(folder / (key + ".png"))
            layouts.append(layout)
            meta["frames"].append(entry)
        progress.publish(0.92, "Writing angle sheet")
        if geometry:
            png(folder / "sheet.png", grid(tiles, cols))
            png(folder / "lines.png", grid(linework, cols))
        png(folder / "layout.png", grid(layouts, cols))
        english = brief(meta)
        japanese = brief(meta, japanese=True)
        (folder / "prompt.txt").write_text(english, encoding="utf-8")
        (folder / "prompt-ja.txt").write_text(japanese, encoding="utf-8")
        meta["files"] = {
            p.name: digest(p)
            for p in folder.iterdir()
            if p.name in {"sheet.png", "lines.png", "layout.png"}
        }
        meta["id"] = fingerprint(meta)
        dump(folder / "turnaround.json", meta)
        data = dict(
            info=meta,
            prompt=english,
            prompt_ja=japanese,
            grid=image(folder / "layout.png"),
            lines=image(folder / "lines.png") if geometry else None,
            images=[image(folder / (f["id"] + ".png")) for f in meta["frames"]],
        )
        if assess:
            data["clearance"] = report
            if report.get("option"):
                path = folder / "option"
                data["alternative"] = dict(
                    info=read(path / "turnaround.json"),
                    images=[image(path / (f["id"] + ".png")) for f in meta["frames"]],
                )
        page(folder, "turn", data)
    return dict(
        sheet=str(out / ("sheet.png" if geometry else "layout.png")),
        manifest=str(out / "turnaround.json"),
        review=str(out / "index.html"),
        id=meta["id"],
        views=[v["id"] for v in meta["frames"]],
        plan=str(out / "plan.json") if assess and report.get("option") else None,
        clearance=report["stop"] if assess else None,
    )


def run(context, args, out):
    if sum(map(bool, (args.recipe, args.blend, args.blank))) != 1 or args.stage and not args.blend:
        raise ValueError("Choose one .blend, --recipe or --blank for the angle sheet")
    directions(args.preset, args.yaws, args.size)
    if args.include_collection and not args.blend:
        raise ValueError("Additional collections require a .blend file")
    if args.clearance:
        from .clearance import study

        if args.blank or args.stage or args.include_collection:
            raise ValueError(
                "Use an editable source or a recipe without extra collections for eye clearance"
            )
        if args.recipe:
            row = options.single(read(args.recipe))
        else:
            verify.locate(context, args.name, None)
            row = session.source(context, args.name)
        return study(context, row, args, out)
    if args.blank:
        return export(None, {}, out, args)
    if args.recipe:
        row = options.single(read(args.recipe))
    else:
        saved, _ = verify.locate(context, args.name, args.stage)
        _, info = read_character(context, args.name)
        row = options.single({"character": [info["recipe"]]})
        if args.stage:
            context.window.scene = saved
        world = World(context, paint=True)
        names = set(info["objects"])
        if args.stage:
            named = [
                (args.name + "." + o["astra_piece"], o.name)
                for o in world.all.values()
                if o.get("astra_piece")
            ]
            if len(named) != len(names) or {key for key, _ in named} != names:
                raise ValueError("The finished scene has hidden, missing or duplicate character meshes")
            names = {obj for _, obj in named}
        elif not names or names - world.all.keys():
            raise ValueError("Show every part of the editable character before drawing the angle sheet")
        if args.include_collection:
            collection = next(
                (
                    c
                    for c in context.scene.collection.children_recursive
                    if c.name == args.include_collection
                ),
                None,
            )
            if not collection:
                raise ValueError("Choose an extra collection from the active scene")
            extra = {o.name for o in collection.all_objects if o.name in world.all and not o.hide_render}
            if not extra:
                raise ValueError("The extra collection has no visible meshes")
            names.update(extra)
        # Read the actual frame, including manual edits and evaluated modifiers.
        # Never pull in a background prop or a second character implicitly.
        world.names = sorted(names)
        return export(world, row, out, args, frame=context.scene.frame_current_final)
    with session.temporary(context):
        spec = {**row, "name": "T" + uuid4().hex[:7]}
        with Changes(context) as txn:
            construct(context, txn, [spec])
            txn.commit()
        return export(World(context, paint=True), row, out, args, prefix=spec["name"])
