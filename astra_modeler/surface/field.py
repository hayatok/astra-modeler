# SPDX-License-Identifier: GPL-3.0-or-later
"""A compact self-contained face depth correction in head-local Blender units."""

import base64
import hashlib
from functools import lru_cache

import numpy as np

from ..spec import integer, keys, number
from .integrate import sample

QUANTA = 250000.0


def grid(resolution):
    r = integer(resolution, 3, 14, "normal resolution")
    step = 0.05 / r
    x = np.arange(-9 * r, 9 * r + 1) * step
    z = (13 * r - np.arange(22 * r + 1)) * step
    return (*np.meshgrid(x, z), step)


def fade(cosine):
    # Release the field before the silhouette and on the entire rear hemisphere.
    f = np.clip((cosine - 0.24) / 0.4, 0, 1)
    return f * f * (3 - 2 * f)


def encode(offsets, resolution, source, amount=1):
    if not np.isfinite(offsets).all() or np.max(np.abs(offsets)) > 0.081:
        raise ValueError("Unsafe facial depth correction")
    buffer = np.rint(np.asarray(offsets) * QUANTA).astype("<i2").tobytes()
    return dict(
        format="astra-face-height-1",
        resolution=resolution,
        amount=amount,
        source=source,
        sha256=hashlib.sha256(buffer).hexdigest(),
        data=base64.b64encode(buffer).decode("ascii"),
    )


@lru_cache(maxsize=12)
def _unpack(r, encoded, stamp):
    if len(encoded) > 110000:
        raise ValueError("Oversized depth field")
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid depth bytes") from exc
    if len(data) != 2 * (22 * r + 1) * (9 * r + 1) or stamp != hashlib.sha256(data).hexdigest():
        raise ValueError("Stored facial depth size or checksum has changed")
    a = np.frombuffer(data, dtype="<i2").reshape(22 * r + 1, 9 * r + 1) / QUANTA
    if np.max(np.abs(a)) > 0.081:
        raise ValueError("Facial correction is outside the supported range")
    a.flags.writeable = False
    return a


def field(data):
    fields = ("format", "resolution", "amount", "source", "sha256", "data")
    keys(data, fields, fields, "face depth")
    if data["format"] != "astra-face-height-1" or not all(
        isinstance(data[k], str) for k in ("data", "source", "sha256")
    ):
        raise ValueError("Use a face field created by the surface tool")
    r = integer(data["resolution"], 3, 14, "normal resolution")
    amount = number(data["amount"], 0, 1, "normal amount")
    offsets = _unpack(r, data["data"], data["sha256"])

    def at(x, z, c):
        u, v = np.broadcast_arrays(np.abs(x) * 20 * r + 0.5, (0.65 - np.asarray(z)) * 20 * r + 0.5)
        return amount * fade(c) * sample(offsets, u, v)

    return at
