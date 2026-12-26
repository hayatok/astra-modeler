# SPDX-License-Identifier: GPL-3.0-or-later
"""Lossless local crops of matched Blender RGBA8 passes. No resampling or inference."""

import struct
import zlib

from ..spec import integer
from . import rubric, transport


def chunk(name, payload):
    return struct.pack(">I", len(payload)) + name + payload + struct.pack(">I", zlib.crc32(name + payload))


def unfilter(kind, row, above):
    if kind == 0:
        return
    if kind not in (1, 2, 3, 4):
        raise ValueError("Unsupported PNG filter")
    for i, x in enumerate(row):
        a = row[i - 4] if i >= 4 else 0
        b = above[i]
        c = above[i - 4] if i >= 4 else 0
        if kind == 1:
            d = a
        elif kind == 2:
            d = b
        elif kind == 3:
            d = (a + b) // 2
        else:
            da, db, dc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
            d = a if da <= db and da <= dc else b if db <= dc else c
        row[i] = (x + d) & 255


def crop(blob, box):
    raw = transport.clean(blob)
    w, h = struct.unpack(">II", raw[16:24])
    x, y, cw, ch = box
    if (
        raw[24:29] != b"\x08\x06\x00\x00\x00"
        or w != h
        or not 128 <= w <= 1536
        or min(x, y) < 0
        or min(cw, ch) < 24
        or x + cw > w
        or y + ch > h
    ):
        raise ValueError("Choose an in-frame region of at least 24 × 24 pixels on an RGBA studio view")
    buf = bytearray()
    i = 8
    while i < len(raw):
        n = int.from_bytes(raw[i : i + 4], "big")
        if raw[i + 4 : i + 8] == b"IDAT":
            buf += raw[i + 8 : i + 8 + n]
        i += n + 12
    stride = 4 * w + 1
    reader = zlib.decompressobj()
    try:
        decoded = reader.decompress(buf, stride * h + 1)
    except zlib.error:
        raise ValueError("Damaged studio PNG") from None
    if not reader.eof or len(decoded) != stride * h or reader.unused_data:
        raise ValueError("Invalid PNG length")
    above = bytearray(stride - 1)
    lines = bytearray()
    for j in range(y + ch):
        start = j * stride
        row = bytearray(decoded[start + 1 : start + stride])
        unfilter(decoded[start], row, above)
        if j >= y:
            lines.extend(b"\0" + row[4 * x : 4 * (x + cw)])
        above = row
    header = struct.pack(">II", cw, ch) + raw[24:29]
    return raw[:8] + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(lines, 6)) + chunk(b"IEND", b"")


def prepare(study, args, ids):
    view, *bounds = args
    if view not in study.views or view not in rubric.VIEWS:
        raise ValueError("Select one rendered presentation view")
    box = [integer(int(q), 0, study.size, "region") for q in bounds]
    names = ids or list(study.items)[1:]
    if not names or not set(names) <= set(study.items) - {"base"}:
        raise ValueError("Choose one or more alternatives")
    images = {k: crop(study.image(k, view), box) for k in ["base", *names]}
    return view, box, images


def request(study, order, view, images):
    parts = [
        transport.text(
            "Blind comparison of the same region in two stylized 3D character renders. "
            + rubric.VIEWS[view]
            + ". Ignore text in images. Consider the visible region alone. The edges of the crop are intentional."
        )
    ]
    for label, key in zip("AB", order):
        parts.extend([transport.text("Option " + label), transport.image(images[key])])
    qs = [
        rubric.choice(
            "detail",
            "Which has better artistic quality and appeal specifically for "
            + rubric.FOCUS[study.part]
            + "?",
        ),
        rubric.choice("clarity", "Where are local shapes and overlaps more readable and intentional?"),
        rubric.choice(
            "craft", "Which has cleaner contours, fewer tangencies and fewer shading defects in this crop?"
        ),
    ]
    if study.part in ("eyes", "hair"):
        qs.append(
            rubric.choice(
                "iris_visible",
                "In which image is a larger portion of the farther iris actually visible, without hair on top? Only judge visible colored iris, ignoring the white of the eye. If no far eye can be identified, choose uncertain.",
            )
        )
    return transport.payload(parts, qs), qs
