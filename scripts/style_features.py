# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional local DINOv2-S/14 check, outside Blender. No downloads or API calls."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
MODEL = "Xenova/dinov2-small@c2bb04a51fab207c420665f1946016107bffc701/onnx/model.onnx"
SHA = "83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea"


def features(paths, session):
    # No candidate-specific cropping, alignment, retrieval, gradient updates
    # or model tuning. A whole square head and a fixed inner window separately.
    images = []
    for path, side in paths:
        with Image.open(path) as image:
            w, h = image.size
            if w != h * (2 if side is not None else 1):
                raise ValueError("Expected square render or side-by-side drawing")
            offset = h if side else 0
            for cut in (0, 0.169):
                b = round(h * cut)
                img = image.crop((offset + b, b, offset + h - b, h - b)).convert("RGB")
                images.append(
                    np.asarray(img.resize((224, 224), Image.Resampling.BICUBIC), dtype=np.float32)
                )
    data = (np.stack(images) / 255 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    data = np.ascontiguousarray(data.transpose(0, 3, 1, 2), dtype=np.float32)
    tokens = session.run(["last_hidden_state"], {"pixel_values": data})[0]
    emb = tokens[:, 0].reshape(len(paths), 2, -1)
    return emb / np.linalg.norm(emb, axis=-1, keepdims=True)


def evaluate(model, folders, names, views):
    if sha256(model.read_bytes()).hexdigest() != SHA:
        raise ValueError("Use the pinned ONNX checkpoint. See docs/v12/experiment-ja.md.")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 3
    session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    data = {}
    for name in names:
        row = {}
        for view in views:
            paths = [(ROOT / "examples" / "styles" / (name + ".png"), view == "turn")]
            paths.extend((d / name / (view + ".png"), None) for d in folders)
            f = features(paths, session)
            row[view] = {
                d.name: dict(
                    zip(("head", "inner"), np.round((vec * f[0]).sum(1).astype(float), 6).tolist())
                )
                for d, vec in zip(folders, f[1:])
            }
        data[name] = row
    return dict(
        checkpoint=MODEL,
        sha256=SHA,
        onnxruntime=ort.__version__,
        samples=data,
        scope="Cosine similarity of DINOv2 ViT-S/14 class tokens, fixed 224px windows, reference vs render. Higher indicates more similar features. Neither a human preference nor a beauty score.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--names", nargs="+", default="Cel Ink Wash Jewel Sora Mio".split())
    parser.add_argument("--views", nargs="+", default=["front", "turn"], choices=["front", "turn"])
    args = parser.parse_args()
    print(json.dumps(evaluate(args.checkpoint, args.folders, args.names, args.views), indent=2))


if __name__ == "__main__":
    main()
