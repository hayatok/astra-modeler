# SPDX-License-Identifier: GPL-3.0-or-later
"""Recount aligned silhouette images without Blender, NumPy or the fitting code."""

import hashlib
import struct
import zipfile
import zlib

# The four RGB values written by sheets.compare to a difference image.
EMPTY = (250, 249, 245)
BOTH = (50, 61, 77)
REFERENCE = (224, 96, 68)
MODEL = (20, 162, 156)


def read_mask(blob):
    # Read only the specific PNG subset produced by astra_modeler/images.py.
    # Fail closed on palette changes or if the encoder ever starts filtering.
    assert blob[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = []
    for kind in (b"IHDR", b"IDAT", b"IEND"):
        size, label = struct.unpack_from(">I4s", blob, pos)
        assert kind == label
        payload = blob[pos + 8 : pos + 8 + size]
        crc = struct.unpack_from(">I", blob, pos + 8 + size)[0]
        assert zlib.crc32(label + payload) == crc
        pos += 12 + size
        chunks.append(payload)
    assert pos == len(blob) and not chunks[2]
    w, h = struct.unpack(">II", chunks[0][:8])
    assert 0 < w * h < 5000000 and chunks[0][8:] == bytes([8, 2, 0, 0, 0])
    stride = 1 + w * 3
    decoder = zlib.decompressobj()
    data = decoder.decompress(chunks[1], stride * h + 1)
    assert decoder.eof and not decoder.unused_data and len(data) == stride * h
    assert not any(data[::stride])
    rgb = b"".join(data[i + 1 : i + stride] for i in range(0, len(data), stride))
    labels = rgb[::3]
    palette = EMPTY, BOTH, REFERENCE, MODEL
    assert sum(labels.count(c[0]) for c in palette) == w * h
    for channel in (1, 2):
        table = bytearray(256)
        for colour in palette:
            table[colour[0]] = colour[channel]
        assert labels.translate(table) == rgb[channel::3]
    return w, h, labels


def check_size(width, height, pixels, scores, crop):
    assert not scores["reference_at_edge"]
    pad = scores["padding_px"]
    assert width == crop[2] + pad * 2 and height == crop[3] + pad * 2
    assert len(pixels) == width * height
    tp = pixels.count(BOTH[0])
    fp = pixels.count(MODEL[0])
    fn = pixels.count(REFERENCE[0])
    assert tp + fn == scores["reference_pixels"] and tp + fp == scores["model_pixels"]
    assert abs(tp / (tp + fp + fn) - scores["iou"]) < 1e-12
    # Recompute the four reported height bands from pixels independent of NumPy.
    _, crown, sole = scores["origin"]
    cuts = [
        max(0, round(crown + pad + fraction * (sole - crown)))
        for fraction in (-0.12, 0.15, 0.38, 0.56, 1.08)
    ]
    bands = {}
    for label, top, bottom in zip(("head", "torso", "hips", "legs"), cuts[:-1], cuts[1:], strict=True):
        band = pixels[top * width : bottom * width]
        total = len(band) - band.count(EMPTY[0])
        if total:
            bands[label] = round(band.count(BOTH[0]) / total, 5)
    assert bands == scores["bands"]
    inside = b"".join(pixels[y * width + pad : (y + 1) * width - pad] for y in range(pad, height - pad))
    assert inside.count(BOTH[0]) == tp and inside.count(REFERENCE[0]) == fn
    assert fp - inside.count(MODEL[0]) == scores["model_outside_crop_px"]
    border = pixels[:width] + pixels[-width:] + pixels[::width] + pixels[width - 1 :: width]
    assert border == bytes([EMPTY[0]]) * len(border)
    return hashlib.sha256(
        pixels.translate(bytes.maketrans(bytes(c[0] for c in (BOTH, REFERENCE, MODEL, EMPTY)), b"1100"))
    ).hexdigest()


def verify(archive, rows, guides):
    checked = set()
    with zipfile.ZipFile(archive) as bundle:
        for name, subject in rows.items():
            reference = {}
            for phase, views in subject.get("shape", {}).items():
                assert set(views) == {"front", "side", "back"}
                for view, record in views.items():
                    key = f"{name}/{phase}/{view}.png"
                    assert bundle.getinfo(key).file_size < 200000
                    sample = read_mask(bundle.read(key))
                    crop = guides[name]["views"][view]["crop"]
                    signature = check_size(*sample, record, crop)
                    assert reference.setdefault(view, signature) == signature, (name, phase, view)
                    checked.add(key)
        assert len(checked) == len(bundle.infolist())
    print("Verified difference masks", len(checked))


def pack(path, folder, rows):
    with zipfile.ZipFile(path, "x") as bundle:
        for name, subject in rows.items():
            for phase, views in subject.get("shape", {}).items():
                step = folder / name / ("legacy" if phase == "v09" else phase)
                for view in views:
                    info = zipfile.ZipInfo(f"{name}/{phase}/{view}.png", (2026, 1, 1, 0, 0, 0))
                    blob = (step / (view + "-delta.png")).read_bytes()
                    bundle.writestr(info, blob, compress_type=zipfile.ZIP_DEFLATED)
