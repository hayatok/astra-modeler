# SPDX-License-Identifier: GPL-3.0-or-later
import struct
import zlib

import numpy as np


def png(path, rgb):
    with open(path, "wb") as out:
        out.write(encode(rgb))


def encode(rgb):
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
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(pixels.tobytes(), 3))
        + chunk(b"IEND", b"")
    )
