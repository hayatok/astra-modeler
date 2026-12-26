# SPDX-License-Identifier: GPL-3.0-or-later
"""Numerical comparison using the existing illustration exercise's cameras and image metrics."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "blank"))
from measure import boundary, face_edges, get_image, hands, input_mask, iou, on_white, score_edges


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def evaluate(path):
    path = Path(path)
    metadata = json.loads((path / "renders.json").read_text())
    ref = ROOT / "blank" / "public" / "reference.png"
    img = get_image(ref)[:, :, :3]
    target = face_edges(img[:, 744:1536])
    expected = sha(ROOT / "blank" / "public" / "studio.py")
    measured = {}
    for k in ("front", "side", "portrait"):
        info = metadata[k]
        pic = path / (k + ".png")
        assert info["png"] == sha(pic) and info["blend"] == metadata["front"]["blend"]
        assert info["camera"] == expected and info["bpy"] == "5.2.6 LTS"
        assert info["samples"] == 12 and info["height"] == 1024 and info["seed"] == 124
        frame = get_image(pic)
        if k == "portrait":
            edge = face_edges(on_white(frame))
            measured[k] = {
                str(d): {key: score_edges(target[key], edge[key], d) for key in target} for d in [4, 8, 12]
            }
            continue
        ref_rgb = img[:, 10:410] if k == "front" else img[:, 368:768]
        mask = frame[:, :, 3] >= 128
        assert mask.shape == (1024, 400)
        fixed = input_mask(ref_rgb, 240)
        measured[k] = dict(
            iou=iou(fixed, mask),
            boundary_px=boundary(fixed, mask),
            head=iou(fixed[:180], mask[:180]),
            sensitivity={str(t): iou(input_mask(ref_rgb, t), mask) for t in (230, 245)},
        )
        if k == "front":
            arm = hands()
            measured["hands"] = iou(fixed & arm, mask & arm)
    measured.update(
        blend=metadata["front"]["blend"],
        reference=sha(ref),
        body=np.mean([measured[k]["iou"] for k in ("front", "side")]),
        head=np.mean([measured[k]["head"] for k in ("front", "side")]),
    )
    return measured


if __name__ == "__main__":
    out = {}
    for p in map(Path, sys.argv[1:-1]):
        m = evaluate(p)
        key = p.parent.name
        assert key not in out
        out[key] = m
        print(
            key,
            *(
                round(v * 100, 3)
                for v in [
                    m["body"],
                    m["front"]["iou"],
                    m["side"]["iou"],
                    m["hands"],
                    m["portrait"]["8"]["all"]["f1"],
                    m["head"],
                ]
            ),
        )
    with open(sys.argv[-1], "x", encoding="utf8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
