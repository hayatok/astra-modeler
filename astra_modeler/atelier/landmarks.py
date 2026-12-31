# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared measurement schema. No image library or Blender needed for input checks."""

from math import dist

from ..spec import keys, number, vector
from .settings import LIMITS

DIMS = (
    "eyes",
    "spacing",
    "eye_level",
    "opening",
    "tilt",
    "lid_balance",
    "lid_curve",
    "lower_curve",
    "lid_peak",
    "lower_peak",
    "lash",
    "wing",
    "wing_lift",
    "iris_inset",
    "iris_level",
    "glint_x",
    "glint_y",
    "glint_size",
    "iris",
    "brow",
    "brow_arch",
    "brow_level",
    "brow_span",
    "brow_offset",
    "brow_weight",
    "width",
    "jaw",
    "cheeks",
    "nose",
    "nose_level",
    "chin",
    "chin_length",
    "chin_round",
    "mouth_shape",
    "mouth_width",
    "mouth_level",
    "smile",
    "mouth",
)
# Detailed points are optional. Sparse guides keep the designed style when
# the relevant stroke (or one of its edges) cannot be seen.
DETAIL = {
    "upperIn": "上まぶた内側",
    "upperOut": "上まぶた外側",
    "lowerIn": "下まぶた内側",
    "lowerOut": "下まぶた外側",
    "lashTop": "上まつげの上端",
    "wing": "目尻のはね",
    "irisIn": "虹彩内縁",
    "glint": "主ハイライト",
    "glintEdge": "光の右端",
    "browTop": "眉の上端",
    "openSide": "下唇の途中",
    "chinSide": "あご先の輪郭",
}
SUPPORT = {
    "lid_curve": ("upperIn", "upperOut"),
    "lid_peak": ("upperIn", "upperOut"),
    "lower_curve": ("lowerIn", "lowerOut"),
    "lower_peak": ("lowerIn", "lowerOut"),
    "lash": ("lashTop",),
    "wing": ("wing",),
    "wing_lift": ("wing",),
    "iris_inset": ("irisIn", "pupil"),
    "iris_level": ("irisIn", "pupil", "rim"),
    "glint_x": ("glint",),
    "glint_y": ("glint",),
    "glint_size": ("glintEdge",),
    "brow_span": ("browIn", "browOut"),
    "brow_offset": ("brow", "browIn", "browOut"),
    "brow_weight": ("browTop",),
    "chin_round": ("chinSide",),
    "mouth_shape": ("openSide",),
}
OUTLINES = ("cheek.", "jaw.", "chinSide.")
PAIRED = (
    *DETAIL,
    "inner",
    "outer",
    "upper",
    "lower",
    "pupil",
    "rim",
    "browIn",
    "brow",
    "browOut",
    "corner",
    "cheek",
    "jaw",
)
MARKS = ("chin", "nose", "lip", "open", *(key + "." + side for side in ("R", "L") for key in PAIRED))
ORIGIN = [0.0, 0.0, 118.0]


def validate(item):
    keys(
        item,
        ("crop", "yaw", "pitch", "marks", "check", "adjust", "camera", "gaze", "sampled", "protect"),
        ("crop", "marks"),
        "portrait",
    )
    crop = vector(item["crop"], 4, "portrait.crop")
    x, y, w, h = crop
    if (
        min(x, y) < 0
        or min(w, h) < 64
        or max(w, h) > 4096
        or w * h > 6000000
        or any(int(x) != x for x in crop)
    ):
        raise ValueError("Give a portrait crop in pixels, 64 to 4096 per edge and up to 6 MP")
    marks = {}
    for key, p in keys(item["marks"], MARKS, location="portrait.marks").items():
        a, b = vector(p, 2, "portrait." + key)
        if not (0 <= a < w and 0 <= b < h):
            raise ValueError("Point outside the portrait crop: " + key)
        marks[key] = [a, b]

    def names(field, allowed, default):
        values = item.get(field, default)
        if (
            not isinstance(values, list)
            or any(not isinstance(k, str) or k not in allowed for k in values)
            or len(set(values)) != len(values)
        ):
            raise ValueError("Choose distinct portrait " + field + " from " + ", ".join(allowed))
        return values

    check = names("check", marks, [])
    dims = names("adjust", DIMS, list(DIMS))
    train = marks.keys() - set(check)
    if (
        sum(not k.startswith(OUTLINES) for k in train) < 6
        or not {"chin", "nose"} <= train
        or not all(
            any(p + "." + s in train for p in ("inner", "outer", "upper", "lower", "pupil"))
            for s in ("L", "R")
        )
    ):
        raise ValueError("Mark the chin, nose and both eyes. Use at least six fitting points.")
    if dist(marks["chin"], marks["nose"]) < 6:
        raise ValueError("Separate nose and chin by six or more pixels")
    cell = dict(
        crop=list(map(int, crop)),
        marks=marks,
        check=check,
        adjust=dims,
        yaw=number(item.get("yaw", 0), -48, 48, "portrait.yaw"),
        pitch=number(item.get("pitch", 0), -23, 23, "portrait.pitch"),
    )
    if "sampled" in item:
        cell["sampled"] = names("sampled", marks, [])
    if "gaze" in item:
        if item["gaze"] == "fit":
            if not any(k.startswith(("pupil.", "rim.")) for k in train):
                raise ValueError("To fit gaze, mark at least one non-reserved iris edge or pupil")
            cell["gaze"] = "fit"
        else:
            cell["gaze"] = number(item["gaze"], -1.0, 1.0, "portrait.gaze")
    if "camera" in item:
        fields = ("yaw", "pitch", "roll", "scale", "offset")
        cam = keys(item["camera"], fields, fields, "portrait.camera")
        offset = vector(cam["offset"], 2, "portrait centre")
        if max(map(abs, offset)) > 20000:
            raise ValueError("Portrait camera centre outside work area")
        cell["camera"] = dict(
            yaw=number(cam["yaw"], -55, 55, "portrait yaw"),
            pitch=number(cam["pitch"], -28, 28, "portrait pitch"),
            roll=number(cam["roll"], -40, 40, "portrait roll"),
            scale=number(cam["scale"], 0.15, 120, "portrait scale"),
            offset=offset,
        )
    if "protect" in item:
        policy = keys(
            item["protect"],
            ("confirmed", "tolerances_px"),
            ("confirmed", "tolerances_px"),
            "portrait.protect",
        )
        if policy["confirmed"] is not True or "camera" not in cell or cell.get("gaze") == "fit":
            raise ValueError("Protect marks only on a confirmed fixed portrait camera and fixed gaze")
        tolerance = keys(policy["tolerances_px"], marks, location="portrait.protect.tolerances_px")
        if not tolerance or set(tolerance).intersection(cell.get("sampled", [])):
            raise ValueError("Protect manually verified marks only. Confirm sampled dots first.")
        cell["protect"] = dict(
            confirmed=True,
            tolerances_px={
                k: number(v, 0.01, 512, "tolerance in pixels for " + k) for k, v in tolerance.items()
            },
        )
    return cell


FORMAT = "astra-measure-1"
VIEWS = ("front", "side", "back")
# Rest design stations. Mark joint pivots, not the outside of the garment.
PIVOTS = {
    "head": {"eye": [19.5, -49, 118], "chin": [0, -37, 165], "temple": [39, -8, 110]},
    "arm": {
        "shoulder": [66, 4, 214],
        "elbow": [95, 11, 324],
        "wrist": [139, -9, 433],
        "bicep": [88, 6, 255],
        "forearm": [122, 9, 354],
    },
    "torso": {
        "waist": [44.5, -5, 325],
        "chest": [55, 0, 258],
        "hip": [83, 8, 434],
        "nape": [0, 18, 172],
        "seat": [0, 60, 424],
        "stomach": [0, -39, 325],
        "bust": [0, -86, 258],
    },
    "leg": {"thigh": [82, 4, 536], "knee": [44, -8, 632], "shin": [87, 14, 716], "ankle": [67, 6, 879]},
}
NAMES = set().union(*(d.keys() for d in PIVOTS.values()))
VARIABLES = tuple(k for k in LIMITS["body"] if k not in ("height", "definition", "grip"))


def guide(data):
    """All points, including the scale anchors, are local to a view's crop."""
    keys(data, ("format", "views", "adjust", "threshold", "portrait"), ("format",), "guide")
    if data["format"] != FORMAT:
        raise ValueError("Expected " + FORMAT)
    required = () if "portrait" in data and not data.get("views") else ("front",)
    views = keys(data.get("views", {}), VIEWS, required, "guide.views")
    adjust = data.get("adjust", list(VARIABLES))
    if (
        not isinstance(adjust, list)
        or not all(k in VARIABLES for k in adjust)
        or len(adjust) != len(set(adjust))
    ):
        raise ValueError("Use distinct adjustable body dimensions")
    threshold = number(data.get("threshold", 28), 4, 180, "background threshold")
    cells = {}
    for view, cell in views.items():
        keys(cell, ("crop", "origin", "marks"), ("origin", "crop"), "measure." + view)
        crop = vector(cell["crop"], 4, "crop")
        left, top, w, h = crop
        if (
            any(v != int(v) for v in crop)
            or min(left, top) < 0
            or min(w, h) < 32
            or max(w, h) > 4096
            or w * h > 6000000
            or w > h
        ):
            raise ValueError("Use a portrait crop [x, y, width, height] of at least 32 px and at most 6 MP")
        mid, top, ground = vector(cell["origin"], 3, "centre, crown, floor")
        if not (0 < mid < w and 0 <= top < ground <= h and ground - top >= 0.53 * h):
            raise ValueError("Locate a centred, full-height standing character in " + view)
        marks = keys(cell.get("marks", {}), NAMES, location=view + ".marks")
        if marks and view == "back":
            raise ValueError("Reserve the back for independent inspection")
        pts = {}
        for key, p in marks.items():
            x, y = vector(p, 2, view + "." + key)
            if not (0 <= x < w and 0 <= y < h):
                raise ValueError(f"{view}.{key} falls outside its crop")
            pts[key] = [x, y]
        cells[view] = dict(crop=list(map(int, crop)), origin=[mid, top, ground], marks=pts)
    layout = dict(format=FORMAT, views=cells, adjust=adjust, threshold=threshold)
    if "portrait" in data:
        layout["portrait"] = validate(data["portrait"])
    return layout
