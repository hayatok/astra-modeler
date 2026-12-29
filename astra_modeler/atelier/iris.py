# SPDX-License-Identifier: GPL-3.0-or-later
"""Colour charts in the undeformed coordinates of the curved irises."""

import numpy as np

from ..character.geometry import mix, rgb
from ..scene import array
from .face import Face
from .geometry import bell, ramp

CHARTS = {"Face.R.Eye.Iris": 153, "Face.L.Eye.Iris": 411}
COLUMN = 914
RADII = (85, 91)


def paint(cfg, x, y):
    # Unit coordinates within a single iris, Y increasing down. Incidence
    # and reflected light stay in a common character frame across both eyes.
    def c(label):
        return rgb(cfg["palette"][label])

    top, middle, lower = c("iris_top"), c("iris"), c("iris_light")
    shade = mix(c("pupil"), c("ink"), 0.29)
    edge = mix(shade, top, 0.48)
    r = np.hypot(x, y)
    a = np.arctan2(y, x)
    p = np.hypot(x / 0.276, (y + 0.018) / (0.276 * cfg["face"]["pupil_aspect"])) / cfg["face"]["pupil_size"]
    field = mix(top, middle, ramp(y, -0.37, 0.42))
    # A scalloped upper shade under the lid, with a smaller reflected arc
    # just below. The dark shape is kept legible at normal gameplay distance.
    lid = -0.104 - 0.272 * x * x + 0.051 * x
    field = mix(field, edge, 0.68 * ramp(y - lid, 0.02, -0.042))
    field = mix(field, lower, 0.72 * bell(r, 0.69, 0.235) * ramp(y, 0.03, 0.65))
    iris = np.sin(19 * a + 1.55 * np.sin(7 * a)) * np.cos(11 * a - 0.9 * r)
    field = mix(field, top, 0.45 * ramp(iris, -0.12, 0.7) * bell(r, 0.675, 0.245))
    field = mix(field, edge, ramp(r, 0.838, 0.983) * 0.90)
    field = mix(field, middle, 0.39 * bell(p, 1.15, 0.30))
    # Sharp cut facets around a luminous lower bowl. Leave some space
    # between the pupil, the lower rim and the white surface reflections.
    cells = np.floor((a + np.pi) * 2.9 + 0.23 * np.sin(8 * r))
    relief = 0.5 + 0.5 * np.cos(31.1 * cells + 2.77 * cells**2)
    bowl = ramp(y, 0.09, 0.56) * ramp(r, 0.94, 0.82) * ramp(p, 0.88, 1.15)
    field = mix(field, lower, bowl * (0.23 + 0.55 * relief))
    spokes = np.abs(np.sin(10 * a + 0.43 * np.sin(7 * a)))
    field = mix(field, top, ramp(spokes, 0.172, 0.04) * bell(r, 0.76, 0.23) * 0.68)
    field = mix(field, edge, 0.73 * bell(p, 1.055, 0.071))
    field = mix(field, shade, ramp(p, 1.03, 0.965))
    field = mix(field, middle, 0.67 * bell(p, 0.64, 0.31) * ramp(y, -0.1, 0.37))
    field = mix(field, middle, 0.26 * ramp(p, 0.95, 0.63))
    field = mix(field, edge, 0.81 * bell(p, 1.0, 0.077))
    glow = mix(lower, rgb("FFF7E1"), 0.41)
    arc = y - 0.69 + 0.76 * x**2
    mark = bell(arc, 0, 0.069) * bell(x, 0.08, 0.46)
    field = mix(field, glow, mark * 0.46)
    # Short tapered flares with different radii and a cool reflection
    # facing away from the key. Avoid an evenly spaced starburst.
    for cx, cy, w, h, intensity in (
        (-0.641, 0.16, 0.041, 0.147, 0.55),
        (-0.51, 0.41, 0.035, 0.089, 0.42),
        (-0.37, 0.485, 0.048, 0.110, 0.74),
        (-0.225, 0.665, 0.028, 0.054, 0.9),
        (0.466, 0.467, 0.036, 0.068, 0.88),
        (0.711, -0.043, 0.024, 0.095, 0.75),
    ):
        fleck = np.abs((x - cx) * cy - (y - cy) * cx) / w + np.abs((x - cx) * cx + (y - cy) * cy) / h
        field = mix(field, glow, intensity * ramp(fleck, 0.88, 0.32))
    crest = bell(y - 0.31 * x * x, -0.62, 0.093) * bell(x, 0.12, 0.53)
    field = mix(field, mix(middle, rgb("A7C3FF"), 0.40), 0.27 * crest)
    field = mix(field, rgb("FCF8FF"), 0.10 * bell(x, -0.515, 0.24) * bell(y, -0.338, 0.33))
    mid = mix(middle, rgb("E3E3FF"), 0.15)
    for cx, cy, w, h in (
        (-0.54, -0.28, 0.12, 0.057),
        (0.50, -0.33, 0.16, 0.091),
        (0.74, -0.21, 0.085, 0.070),
    ):
        field = mix(field, mid, 0.44 * ramp(np.abs((x - cx) / w) + np.abs((y - cy) / h), 1.05, 0.76))
    for cx, cy in ((0.63, 0.38), (-0.46, 0.53)):
        sparkle = np.abs(x - cx) / 0.038 + np.abs(y - cy) / 0.081
        field = mix(field, glow, ramp(sparkle, 1.10, 0.51))
    field = mix(field, edge, 0.96 * ramp(r, 0.89, 0.965))
    return field


def apply(canvas, figure, objects, layer, size):
    face = Face(None, figure.cfg["face"])
    cx = COLUMN
    for key, row in CHARTS.items():
        rows = slice(row - 96, row + 96)
        cols = slice(cx - 94, cx + 94)
        y, x = np.mgrid[rows, cols]
        canvas.paper[rows, cols] = paint(figure.cfg, (x + 0.5 - cx) / RADII[0], (y + 0.5 - row) / RADII[1])
        canvas.gain[key] = np.ones(3)
        mesh = objects[key].data
        # Keep the original point colour for solid viewport work. The
        # material uses a neutral layer for multiplying the packed chart.
        preview = mesh.color_attributes["Astra.tint"]
        preview.name = "Astra.preview"
        color = np.ones((len(mesh.vertices), 4), dtype=np.float32)
        color[len(color) // 2 :, :3] = 0.76
        attr = mesh.color_attributes.new(name="Astra.tint", type="FLOAT_COLOR", domain="POINT")
        attr.data.foreach_set("color", color.ravel())
        mesh.color_attributes.active_color = mesh.color_attributes["Astra.preview"]
        # Atlas coordinates use the rest aperture. Blinks cover the chart
        # with actual eyelids. Gaze morphs move its points and reflections.
        xyz = figure.local[key]
        uv = np.column_stack(
            [
                cx + RADII[0] * (xyz[:, 0] - face.iris_x * (1 if ".L." in key else -1)) / face.iris_radius,
                row + RADII[1] * (xyz[:, 2] - face.iris_row) / (face.iris_height),
            ]
        )
        # In a very narrow eye the last column can be clipped just
        # beyond the unit circle. Keep every sample in its padded chart.
        uv = np.clip(uv, [cx - 87, row - 93], [cx + 87, row + 93]) / size
        uv[:, 1] = 1 - uv[:, 1]
        loop = array(mesh.loops, "vertex_index", 1, np.int32).ravel()
        attr = mesh.uv_layers.new(name=layer)
        attr.data.foreach_set("uv", np.ascontiguousarray(uv[loop], dtype=np.float32).ravel())
