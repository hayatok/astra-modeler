# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit a face to an annotated portrait, with a separate orthographic camera.

Head-space stations come from the same curves used to build the mesh.
The camera is estimated once from training marks and fixed before any
feature can move. No back-view or holdout points enter either solve.
"""

import numpy as np

from ..spec import keys, number, vector
from . import balance
from .face import GAZE_SPAN, Face
from .geometry import Proportions
from .measure import minimize
from .settings import LIMITS, resolve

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
        ("crop", "yaw", "pitch", "marks", "check", "adjust", "camera", "gaze", "sampled"),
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
    if np.linalg.norm(np.subtract(marks["chin"], marks["nose"])) < 6:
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
    return cell


def basis(yaw, pitch, roll=0.0):
    yaw, pitch, roll = np.radians([yaw, pitch, roll])
    right = np.array([np.cos(yaw), np.sin(yaw), 0.0])
    side = np.array([right[1], -right[0], 0.0])
    z = np.array([0.0, 0.0, 1.0])
    up = np.cos(pitch) * z - np.sin(pitch) * side
    back = np.cos(pitch) * side + np.sin(pitch) * z
    return np.array(
        [np.cos(roll) * right + np.sin(roll) * up, np.cos(roll) * up - np.sin(roll) * right, back]
    )


def anchor(space):
    return space.world(ORIGIN, "head"), space.unit * space.b["head"]


def coordinates(space, params):
    """Sample parametric lid rims, brows, lip boundary and silhouette stations."""
    face = Face(None, params)
    upper, lower = face.bounds(0.0)
    cx = face.center
    half = face.half
    eye = face.iris_x
    radius = face.iris_radius
    x, t, _ = face.mouth_curve(0.996)
    _, lip, opening = face.mouth_curve(0.0)
    pupils = face.iris_row
    a = face.bounds(-1.0)[0]
    b = face.bounds(1.0)[0]
    # Offsets follow thickness of the eyelid or lip line towards the viewer.
    samples = {
        "nose": (0.0, face.tip, 0.19),
        "lip": (0.0, lip, 0.55),
        "open": (0.0, lip + opening, 0.44),
        "inner": (cx - half, a, 1.04),
        "outer": (cx + half, b, 1.04),
        "upper": (cx, upper, 1.04),
        "lower": (cx, lower, 0.90),
        "pupil": (eye, pupils, 1.54),
        "rim": (eye + radius, pupils, 1.34),
        "corner": (x, t, 0.55),
    }
    for key, u in (("browIn", -0.995), ("brow", 0.0), ("browOut", 0.995)):
        samples[key] = (face.brow_x(u), face.brow_row(u), 0.49)
    for key, u in (("In", -0.5), ("Out", 0.5)):
        top, bottom = face.bounds(u)
        samples["upper" + key] = (cx + half * u, top, 1.04)
        samples["lower" + key] = (cx + half * u, bottom, 0.90)
    samples["irisIn"] = (eye - radius, pupils, 1.34)
    samples["lashTop"] = (cx, upper - face.lash_height(0), 1.04)
    samples["browTop"] = (face.brow_x(0), face.brow_row(0) - 0.85 * params["brow_weight"], 0.49)
    x, t, height = face.mouth_curve(0.6)
    samples["openSide"] = (x, t + height, 0.44)
    p, r, d = np.array(list(samples.values())).T
    points = {"chin": [0.0, -37.0 - params["chin"], face.chin]}
    for key, x, depth, row in zip(samples, p, face.surface(p, r) - d, r):
        if key in PAIRED:
            points[key + ".L"] = [x, depth, row]
            points[key + ".R"] = [-x, depth, row]
        else:
            points[key] = [x, depth, row]
    for suffix, sign in ((".L", 1.0), (".R", -1.0)):
        tip, height = face.wing_tip()
        points["wing" + suffix] = [sign * tip, face.wing_depth(tip, height), height]
        x, row = face.highlight(eye, sign)
        points["glint" + suffix] = [sign * x, face.eye_y(x, row) - 0.66, row]
        edge = x + sign * 1.12 * params["glint_size"] * radius / 5.75
        points["glintEdge" + suffix] = [sign * edge, face.eye_y(edge, row) - 0.44, row]
    gaze = params.get("gaze", 0.0)
    if gaze:
        # Evaluate the same lateral morph as the rig, interpolating the
        # depth between its endpoints rather than sliding the head.
        for name in ("rim", "pupil", "irisIn", "glint", "glintEdge"):
            for suffix in (".L", ".R"):
                point = points[name + suffix]
                dx = np.copysign(GAZE_SPAN, gaze)
                x = point[0]
                point[1] += abs(gaze) * (face.surface(x + dx, point[2]) - face.surface(x, point[2]))
                point[0] += dx * abs(gaze)
    origin, unit = anchor(space)
    return dict(zip(points, (space.world(np.array(list(points.values())), "head") - origin) / unit))


def outline(space, params, yaw):
    """Cheek and jaw are points on curves, not fixed rows on a tilted drawing."""
    face = Face(None, params)
    v = np.linspace(112, face.chin, 76)[:, None]
    widths, f, back, power = face.head(v)
    theta = np.linspace(-np.pi, np.pi, 80, endpoint=False)[None, :]
    xs = widths * np.sin(theta)
    cs = np.cos(theta)
    ys = (f + back) * 0.5 + (back - f) * 0.5 * np.where(cs > 0, -(np.maximum(cs, 0) ** power), -cs)
    ys += face.relief(xs, v) * np.clip(cs / 0.3, 0, 1)
    ux, uy, _ = basis(yaw, 0)[0]
    origin, unit = anchor(space)
    curves = {}
    for sign, side in ((1, ".L"), (-1, ".R")):
        proj = sign * (ux * xs + uy * ys)
        q = np.exp((proj - np.max(proj, axis=1, keepdims=True)) * 6.0)
        q /= q.sum(axis=1, keepdims=True)
        points = np.column_stack(((xs * q).sum(axis=1), (ys * q).sum(axis=1), v[:, 0]))
        world = (space.world(points, "head") - origin) / unit
        curves["cheek" + side] = world[:40]
        curves["jaw" + side] = world[32:]
        curves["chinSide" + side] = world[55:]
    return curves


def nearest(curve, p):
    if p is None:
        return curve[len(curve) // 2]
    edges = np.diff(curve, axis=0)
    frac = np.clip(
        np.sum((p - curve[:-1]) * edges, axis=1) / np.maximum(1.0e-9, np.sum(edges * edges, axis=1)),
        0.0,
        1.0,
    )
    q = curve[:-1] + frac[:, None] * edges
    return q[np.argmin(np.linalg.norm(q - p, axis=1))]


def projected(space, params, marks, yaw, pitch, roll=0.0, targets=None):
    pts = coordinates(space, params)
    basis2 = basis(yaw, pitch, roll)[:2].T * [1, -1]
    if any(k not in pts for k in marks):
        curves = outline(space, params, yaw)
        return np.array(
            [
                pts[k] @ basis2
                if k in pts
                else nearest(curves[k] @ basis2, None if targets is None else targets[i])
                for i, k in enumerate(marks)
            ]
        )
    return np.array([pts[k] for k in marks]) @ basis2


def project(space, params, marks, camera, targets=None):
    scale = camera["scale"]
    offset = camera["offset"]
    ref = None if targets is None else (targets - offset) / scale
    return (
        projected(space, params, marks, camera["yaw"], camera["pitch"], camera["roll"], ref) * scale
        + offset
    )


def calibrate(space, params, cell, train):
    if "camera" in cell:
        return cell["camera"]
    # A symmetric, declared front elevation should not acquire pitch to
    # compensate for a longer nose or lower brows. Use neutral canthi and
    # chin. Distance and roll come solely from those training marks.
    corners = [part + "." + side for side in ("R", "L") for part in ("inner", "outer")]
    if not cell["yaw"] and not cell["pitch"] and set(corners + ["chin"]) <= set(train):
        pairs = np.array([cell["marks"][k] for k in corners]).reshape(2, 2, 2)
        right, left = pairs.mean(axis=1)
        mid = (right + left) / 2
        run = left - right
        width = np.linalg.norm(run)
        axis = run / max(1e-6, width)
        vertical = np.array([-axis[1], axis[0]])
        chin = cell["marks"]["chin"] - mid
        scale = float(chin @ vertical) / (47 + params["chin_length"] - params["eye_level"])
        roll = float(np.degrees(np.arctan2(run[1], run[0])))
        lengths = np.linalg.norm(pairs[:, 1] - pairs[:, 0], axis=1)
        if (
            width > 8
            and abs(roll) <= 40
            and 0.15 <= scale <= 120
            and max(lengths) > 3
            and min(lengths) > 0.84 * max(lengths)
            and abs(chin @ axis) < 0.085 * width
            and 25 < width / scale < 53
            and not space.sculpt
        ):
            origin = mid - params["eye_level"] * vertical * scale
            return dict(yaw=0.0, pitch=0.0, roll=roll, scale=scale, offset=origin.tolist())
    train = [k for k in train if not k.startswith(OUTLINES)]
    fixed = [k for k in train if not k.startswith(("rim.", "pupil.", "irisIn.", "glint.", "glintEdge."))]
    if len(fixed) >= 6:
        train = fixed
    target = np.array([cell["marks"][k] for k in train])
    mean = target.mean(axis=0)
    y = target - mean
    if np.linalg.svd(y, compute_uv=False)[1] < 4:
        raise ValueError("The portrait needs points in two dimensions")
    initial = np.array([cell["yaw"], cell["pitch"]])
    span = np.array([9.0, 6.0])

    def align(angles):
        points = projected(space, params, train, *angles)
        mid = points.mean(axis=0)
        x = points - mid
        cos = np.sum(x * y)
        sin = x[:, 0] @ y[:, 1] - x[:, 1] @ y[:, 0]
        roll = np.clip(np.arctan2(sin, cos), -np.radians(40), np.radians(40))
        rot = np.array([[np.cos(roll), np.sin(roll)], [-np.sin(roll), np.cos(roll)]])
        scale = float(np.sum((x @ rot) * y) / np.sum(x * x))
        if scale < 0.15 or scale > 120:
            raise ValueError("Check portrait scale and character left/right")
        diff = (x @ rot * scale - y) / scale
        return diff, dict(
            yaw=float(angles[0]),
            pitch=float(angles[1]),
            roll=float(np.degrees(roll)),
            scale=scale,
            offset=(mean - mid @ rot * scale).tolist(),
        )

    def objective(z):
        delta, _ = align(initial + span * z)
        return np.r_[delta.ravel(), z * 2.0]

    limit = np.array([55, 28])
    angles = minimize(
        initial,
        np.maximum(-limit, initial - span * 1.66),
        np.minimum(limit, initial + span * 1.66),
        span,
        objective,
    )
    delta, camera = align(angles)
    if np.sqrt(np.mean(delta**2)) > 12:
        raise ValueError("Portrait projection inconsistent. Check the sides, crop origin and head angle")
    return camera


def solve(cfg, cell, *, apply=False):
    initial_look = cell.get("gaze", 0.0)
    fit_look = initial_look == "fit"
    params = {**cfg["face"], "gaze": 0.0 if fit_look else initial_look}
    space = Proportions(cfg["body"], cfg["sculpt"], cfg["outfit"]["sleeve"])
    marks = list(cell["marks"])
    train = [k for k in marks if k not in cell["check"]]
    camera = calibrate(space, params, cell, train)
    target = np.array([cell["marks"][k] for k in train])
    available = {k.partition(".")[0] for k in train}
    dims = [k for k in cell["adjust"] if k not in SUPPORT or available.intersection(SUPPORT[k])]
    if fit_look:
        dims.append("gaze")

    def changed(values):
        return {**params, **dict(zip(dims, values.tolist()))}

    start = np.array([params[k] for k in dims], float)
    if dims:
        _, low, high = np.array([(0, -1, 1) if k == "gaze" else LIMITS["face"][k] for k in dims], float).T
        span = (high - low) * 0.5

        # A larger design range must not automatically make a control less
        # stable. Depth and sparse contours remain closer to the artist's seed.
        penalties = {
            "nose": 1.22,
            "chin": 1.55,
            "cheeks": 0.87,
            "width": 1.06,
            "jaw": 0.84,
            "iris_inset": 0.65,
        }
        regularize = np.array([penalties.get(k, 0.45) for k in dims])

        def objective(z):
            positions = project(space, changed(start + span * z), train, camera, target)
            error = (positions - target) / camera["scale"]
            return np.r_[error.ravel(), z * regularize]

        final = minimize(start, low, high, span, objective)
    else:
        final = start
    fitted = changed(final)
    config = resolve({**cfg, "face": {k: v for k, v in fitted.items() if k != "gaze"}})

    def metric(data):
        prediction = project(space, data, marks, camera, np.array(list(cell["marks"].values())))
        error = np.linalg.norm(prediction - np.array(list(cell["marks"].values())), axis=1)
        d = dict(zip(marks, error.tolist()))

        def rms(keys):
            return float(np.sqrt(np.mean([d[k] ** 2 for k in keys]))) if keys else None

        return dict(
            rms_px=rms(train),
            holdout_rms_px=rms(cell["check"]),
            per_mark=d,
            projected=dict(zip(marks, prediction.round(4).tolist())),
        )

    report = dict(
        applied=apply and bool(dims),
        camera=camera,
        fit=train,
        holdout=cell["check"],
        adjusted=dims,
        before=metric(params),
        proposal=metric(fitted),
        settings={k: fitted[k] for k in cell["adjust"]},
        gaze=dict(
            start=params["gaze"],
            proposal=fitted["gaze"],
            fitted=fit_look,
            active=fitted["gaze"] if apply else params["gaze"],
        ),
        bounds=[k for k, v, lo, hi in zip(dims, final, low, high) if min(v - lo, hi - v) < 1.0e-5]
        if dims
        else [],
        meaning="Estimated head-space landmarks in a fixed orthographic projection. Held-out points did not determine the camera or the proposal. Check the rendered face and profile.",
    )
    for state in ("before", "proposal"):
        row = report[state]
        row["intervals"] = balance.compare(cell, row["projected"], camera)
    return (config if apply else cfg), report


def save_study(folder, layout, fit, rendered=None):
    """Provide a click-to-correct guide that holds no reference image or file path."""
    import json
    from pathlib import Path

    from ..observe import dump
    from .measure import registered

    data = fit["portrait"] if fit else {}
    if "tracing" in data:
        dump(folder / "trace.json", data["tracing"])
    if rendered is not None:
        # The final comparison also freezes the actual view-specific gaze.
        preset = {"guide": layout, "predicted": rendered["projected"]}
    else:
        state = "proposal" if data["applied"] else "before"
        preset = {"guide": registered(layout, fit), "predicted": data[state]["projected"]}
    content = json.dumps(preset, allow_nan=False).replace("<", r"\u003c")
    page = Path(__file__).with_name("guide.html").read_text(encoding="utf-8")
    (folder / "face-guide.html").write_text(
        page.replace("const preset=null;", f"const preset={content};"), encoding="utf-8"
    )


def closeup(scene, obj, cell, cfg, look=0.0):
    """Place the same registered camera on the real scene, never a face picture."""
    from mathutils import Matrix, Vector

    from ..spec import fingerprint

    space = Proportions(cfg["body"], cfg["sculpt"], cfg["outfit"]["sleeve"])
    origin, unit = anchor(space)
    marks = cell["marks"]
    train = [k for k in marks if k not in cell["check"]]
    cam = calibrate(space, cfg["face"], cell, train)
    basis3 = basis(cam["yaw"], cam["pitch"], cam["roll"])
    right, up, back = basis3
    w, h = cell["crop"][2:]
    x, y = cam["offset"]
    scale = unit / cam["scale"]
    center = origin + scale * ((w / 2 - x) * right + (y - h / 2) * up)
    obj.location = Vector(center + back * 2.0)
    obj.rotation_euler = Matrix(basis3.T).to_euler()
    data = obj.data
    data.type = "ORTHO"
    data.sensor_fit = "AUTO"
    data.ortho_scale = max(w, h) * scale
    data.clip_start = 0.001
    data.clip_end = 12.0
    scene.camera = obj
    scene.render.resolution_x = w
    scene.render.resolution_y = h
    pts = np.array(list(marks.values()))
    estimated = project(space, {**cfg["face"], "gaze": look}, list(marks), cam, pts)
    distances = dict(zip(marks, np.linalg.norm(pts - estimated, axis=1).tolist()))

    def error(names):
        return float(np.sqrt(np.mean([distances[k] ** 2 for k in names]))) if names else None

    return dict(
        camera=cam,
        crop=cell["crop"],
        gaze=look,
        registration=fingerprint(dict(camera=cam, crop=cell["crop"])),
        fit=train,
        holdout=cell["check"],
        rms_px=error(train),
        holdout_rms_px=error(cell["check"]),
        projected=dict(zip(marks, estimated.round(4).tolist())),
        observed=marks,
        intervals=balance.compare(cell, dict(zip(marks, estimated)), cam),
        sampled=cell.get("sampled", []),
        per_mark=distances,
        note="The crop render is live geometry. Stations use the saved recipe. They do not include later manual changes to vertices, expressions or the rig.",
    )
