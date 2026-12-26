# SPDX-License-Identifier: GPL-3.0-or-later
"""Small CPU contact sheets and vector markers for inspection output."""

import numpy as np

from .images import ACCENT, INK, TEXT, label


def fit_rgb(rgb, width, height):
    a, b = rgb.shape[:2]
    k = min(width / b, height / a)
    w, h = max(round(b * k), 1), max(round(a * k), 1)
    x = np.clip(((np.arange(w) + 0.5) * b / w).astype(int), 0, b - 1)
    y = np.clip(((np.arange(h) + 0.5) * a / h).astype(int), 0, a - 1)
    return rgb[y[:, None], x[None, :]]


def board(tiles, cols=3, cell=320, *, aspect=1.0, header=34):
    if not tiles:
        raise ValueError("No tiles to display")
    cols = min(cols, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    w, h = int(cell), round(cell / aspect)
    gap = 8
    shape = (gap + rows * (gap + h + header), gap + cols * (gap + w), 3)
    if np.prod(shape) > 180_000_000:
        raise ValueError("Board too large. Reduce views, parts or resolution.")
    img = np.full(shape, INK, np.uint8)
    for i, (title, rgb) in enumerate(tiles):
        y = gap + (gap + h + header) * (i // cols)
        x = gap + (gap + w) * (i % cols)
        size = 2 if len(title) * 12 + 15 <= w else 1
        img[y + 7 : y + header - 7, x : x + 3] = ACCENT
        label(img, x + 10, y + header // 2 - 3 * size, title[: max(1, (w - 11) // (6 * size))], TEXT, size)
        tile = fit_rgb(rgb, w, h)
        a, b = tile.shape[:2]
        left, top = x + (w - b) // 2, y + header + (h - a) // 2
        img[top : top + a, left : left + b] = tile
    return img


def arrows(rgb, points):
    h, w = rgb.shape[:2]
    for a, b in points:
        delta = np.subtract(b, a)
        n = min(2 * max(w, h), max(1, int(np.linalg.norm(delta))))
        line = np.linspace(a, b, n + 1)
        inside = (line[:, 0] >= 0) & (line[:, 0] < w) & (line[:, 1] >= 0) & (line[:, 1] < h)
        x, y = line[inside].astype(int).T
        rgb[y, x] = [44, 41, 73]
        for center, color in ((a, [9, 41, 213]), (b, [253, 102, 42])):
            x0, y0 = np.rint(center).astype(int)
            for r in (5, 3):
                y, x = np.ogrid[-r : r + 1, -r : r + 1]
                y, x = np.where(x * x + y * y <= r * r)
                x += x0 - r
                y += y0 - r
                use = (x >= 0) & (x < w) & (y >= 0) & (y < h)
                rgb[y[use], x[use]] = (255, 255, 255) if r == 5 else color
    return rgb
