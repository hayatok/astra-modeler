# SPDX-License-Identifier: GPL-3.0-or-later
"""Small RGB/PNG utilities. No pip or offscreen GPU context required."""

import struct
import zlib

import numpy as np

INK = (15, 21, 31)
BG = (27, 35, 47)
ACCENT = (99, 226, 199)
TEXT = (215, 225, 237)
FONT = dict(
    zip(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+./ ",
        (
            "0e11111f111111",
            "1e11111e11111e",
            "0f10101010100f",
            "1e11111111111e",
            "1f10101e10101f",
            "1f10101e101010",
            "0f10101311110f",
            "1111111f111111",
            "0e04040404040e",
            "0702020202120c",
            "11121418141211",
            "1010101010101f",
            "111b1515111111",
            "11191513111111",
            "0e11111111110e",
            "1e11111e101010",
            "0e11111115120d",
            "1e11111e141211",
            "0f10100e01011e",
            "1f040404040404",
            "1111111111110e",
            "11111111110a04",
            "1111111515150a",
            "11110a040a1111",
            "11110a04040404",
            "1f01020408101f",
            "0e11131519110e",
            "040c040404040e",
            "0e11010204081f",
            "1e01010601011e",
            "02060a121f0202",
            "1f10101e01011e",
            "0e10101e11110e",
            "1f010204080808",
            "0e11110e11110e",
            "0e11110f01010e",
            "0000001f000000",
            "0004041f040400",
            "00000000000606",
            "01010204081010",
            "00000000000000",
        ),
    )
)


def png(path, rgb):
    def chunk(tag, payload):
        return (
            struct.pack(">I", len(payload))
            + tag
            + payload
            + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)
        )

    h, w, _ = rgb.shape
    pixels = np.zeros((h, w * 3 + 1), np.uint8)
    pixels[:, 1:] = rgb.reshape(h, -1)
    with open(path, "wb") as out:
        out.write(b"\x89PNG\r\n\x1a\n")
        out.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        out.write(chunk(b"IDAT", zlib.compress(pixels.tobytes(), 3)))
        out.write(chunk(b"IEND", b""))


def label(img, x, y, text, color=TEXT, scale=2):
    for ch in text.upper():
        for i, row in enumerate(bytes.fromhex(FONT.get(ch, FONT[" "]))):
            for j in range(5):
                if row & (16 >> j):
                    a, b = y + scale * i, x + scale * j
                    img[a : a + scale, b : b + scale] = color
        x += 6 * scale


def sheet(tiles, cols, tile_size=480):
    """List of (title, square image). Limit sheet size, never change individual views."""
    n = min(tiles[0][1].shape[0], tile_size)
    cols = min(len(tiles), cols)
    gap, head = 8, 34
    rows = (len(tiles) + cols - 1) // cols
    img = np.full((gap + rows * (n + gap + head), gap + cols * (n + gap), 3), INK, np.uint8)
    for idx, (title, rgb) in enumerate(tiles):
        x = gap + (idx % cols) * (n + gap)
        y = gap + (idx // cols) * (n + head + gap)
        s = 2 if 12 * len(title) + 14 <= n else 1
        img[y + 8 : y + 24, x : x + 3] = ACCENT
        label(img, x + 10, y + 16 - 3 * s, title[: (n - 8) // (6 * s)], scale=s)
        if rgb.shape[0] != n:
            sample = ((np.arange(n) + 0.5) * rgb.shape[0] / n).astype(int)
            rgb = rgb[sample[:, None], sample[None, :]]
        img[y + head : y + head + n, x : x + n] = rgb
    return img
