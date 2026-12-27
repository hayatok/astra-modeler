# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only reference and measured contour inset for the modal lock picker."""

from dataclasses import dataclass

import numpy as np

from ..i18n import tr
from ..registration import image_data
from ..spec import Project
from . import compare
from .capture import difference
from .guide import Guide


@dataclass
class Card:
    name: str
    overview: np.ndarray
    detail: np.ndarray
    measured: bool
    mark: str


def sample(rgb):
    """Keep only panel-sized copies, even with several large targets on one view."""
    h, w = rgb.shape[:2]
    scale = min(320 / w, 260 / h)
    y, x = np.indices((max(1, round(h * scale)), max(1, round(w * scale))))
    i = np.minimum(h - 1, ((y + 0.5) * h / len(y)).astype(int))
    j = np.minimum(w - 1, ((x + 0.5) * w / x.shape[1]).astype(int))
    return rgb[i, j].copy(), i, j


def card(guide, target, snapshot):
    key, view = target["id"], target["ref"]
    rgb = guide.views[view]["rgb"]
    valid = guide.valid[key]
    left, top, w, h = target["roi"]
    overview, i, j = sample(rgb)
    dx = np.minimum(j - left, left + w - 1 - j)
    dy = np.minimum(i - top, top + h - 1 - i)
    inside = (dx >= 0) & (dy >= 0)
    overview[~inside] = np.uint8(overview[~inside] * 0.62)
    overview[inside & ~valid[(i - top).clip(0, h - 1), (j - left).clip(0, w - 1)]] = [38, 41, 54]
    edge = max(1, round(2 * len(rgb) / len(overview)))
    overview[inside & (np.minimum(dx, dy) < edge)] = [108, 255, 219]
    detail, i, j = sample(rgb[guide.region(target)])
    mark = ""
    if snapshot:
        folder, result = snapshot
        masks = []
        for layer in ("mask", "model"):
            data, _ = image_data(folder / "base" / f"{key}.{layer}.png")
            if data.shape[:2] != valid.shape:
                raise ValueError("Wrong dimensions in measured mask")
            masks.append(data[i, j, 0] >= 128)
        detail = difference(detail, valid[i, j], *masks)
        item = result["candidates"][0]["targets"][key]
        if item.get("defects") and item["status"] == "measured":
            zone = item["defects"][0]
            x, y = zone["at"]
            v, u = np.indices(detail.shape[:2])
            r = np.hypot(u + 0.5 - (x + 0.5) * detail.shape[1] / w, v + 0.5 - (y + 0.5) * len(detail) / h)
            detail[(r >= 6) & (r <= 10)] = [20, 22, 33]
            detail[(r >= 7) & (r <= 9)] = [255, 255, 255]
            mark = f"{zone['kind'].title()}  {zone['gap_px']:.1f} px  /  {zone['visible_piece']}"
    else:
        detail[~valid[i, j]] = [38, 41, 54]
        if key in guide.masks:
            selected = guide.masks[key][i, j] & valid[i, j]
            detail[selected] = np.uint8(detail[selected] * 0.5 + [50, 113, 94])
    return Card(view + "  /  " + key, overview, detail, bool(snapshot), mark)


def prepare(scene):
    from . import service

    s = scene.astra_fit
    if not s.project:
        return None
    guide = Guide(
        Project.load(service.local(s.project)),
        service.local(s.guide),
        service.local(s.lock),
        service.local(s.corrections),
    )
    snapshot = None
    for path, expected in service.reference_map(scene):
        try:
            result = compare.baseline(path)
            if (
                result["id"] == expected
                and result["stamp"] == guide.stamp
                and result["corrections"] == guide.correction_id
                and result["part"] == "hair"
            ):
                snapshot = path, result
                break
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            print("Astra Fit • ignoring stale contour map:", exc)
    cards = [
        card(guide, t, snapshot) for t in guide.targets if t["role"] == "fit" and t["goal"] == "contour"
    ]
    return Panel(cards) if cards else None


class Panel:
    """Prepare pixels on invocation, allocate the active texture in the GPU context."""

    def __init__(self, cards):
        self.cards = cards
        self.index = 0
        self.mode = 1 if cards[0].measured else 0
        self.texture = self.rect = None

    def switch(self, key):
        if key == "M":
            self.mode = (self.mode + 1) % 3
        else:
            self.index = (self.index + 1) % len(self.cards)
            if self.mode == 2:
                self.mode = 0
        self.texture = self.rect = None

    def covers(self, x, y):
        if not self.rect:
            return False
        a, b, w, h = self.rect
        return a <= x < a + w and b <= y < b + h

    def draw(self, label, width, y):
        import gpu
        from gpu_extras.presets import draw_texture_2d

        self.rect = None
        if self.mode == 2 or width < 540 or y < 282:
            if y > 112:
                label("M   Show map" if self.mode == 2 else "Expand view for map", 80, y, (0.8, 0.92, 1))
            return
        entry = self.cards[self.index]
        data = entry.detail if self.mode else entry.overview
        h, w = data.shape[:2]
        scale = min(1, (width * 0.34 - 70) / w, (y - 202) / h)
        if self.texture is None:
            rgba = np.ones((h, w, 4), np.float32)
            # Blender's IMAGE shader expects a linear buffer.
            rgb = data[::-1].astype(np.float32) / 255
            rgba[:, :, :3] = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
            buf = gpu.types.Buffer("FLOAT", rgba.size, rgba.ravel())
            self.texture = gpu.types.GPUTexture((w, h), format="RGBA8", data=buf)
        w, h = round(w * scale), round(h * scale)
        x, bottom = 80, y - 28 - h
        draw_texture_2d(self.texture, (x, bottom), w, h)
        self.rect = (x, bottom, w, h)
        white = (0.95, 0.97, 1)
        label(f"{self.index + 1}/{len(self.cards)}   {entry.name[:34]}", x, y - 5, white, 15)
        if self.mode and entry.measured:
            label("Missing", x, bottom - 21, (1, 0.73, 0.32))
            label("Excess", x + 67, bottom - 21, (0.48, 0.73, 1))
            label("Shared", x + 128, bottom - 21, (0.42, 1, 0.81))
            label(entry.mark[:38] or "Measured snapshot", x, bottom - 41, white, 13)
        else:
            label("Guide crop" if self.mode else "Guide area", x, bottom - 21, (0.42, 1, 0.81))
            label(
                "Measured snapshot" if entry.measured else "Measure for differences",
                x,
                bottom - 41,
                white,
                13,
            )
        label(
            tr("M   Map / crop / hide") + (tr("     Tab   Next") if len(self.cards) > 1 else ""),
            x,
            bottom - 65,
            white,
            13,
        )
