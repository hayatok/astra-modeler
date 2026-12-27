# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional offline audit. Run with standard libraries and the documented local safetensor snapshots."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from safetensors.torch import load_file
from torch.nn import functional as F
from transformers import AutoProcessor, CLIPImageProcessor, CLIPModel, SiglipModel

PROMPTS = ["a photo of a cute anime character.", "a photo of an anime character."]
SOURCES = {
    "siglip2-base-patch16-224": "google/siglip2-base-patch16-224@75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2",
    "clip-vit-large-patch14": "openai/clip-vit-large-patch14@32bd64288804d66eefd0ccbe215aa642df71cc41",
    "waifu-scorer-v3": "Eugeoter/waifu-scorer-v3@c2a747fd61d310a90e9cbbf8fc590c522f234424",
}


def head(x, weights):
    """Evaluation-mode linear layers, ReLU and stored batch normalization moments."""
    for i in (0, 4, 8, 12, 16, 18):
        name = f"layers.{i}."
        x = F.linear(x, weights[name + "weight"], weights[name + "bias"])
        if i < 18:
            x = F.relu(x)
        if i < 16:
            norm = f"layers.{i + 2}."
            x = F.batch_norm(
                x,
                weights[norm + "running_mean"],
                weights[norm + "running_var"],
                weights[norm + "weight"],
                weights[norm + "bias"],
                training=False,
            )
    return x.flatten().clamp(0, 10)


def frames(root, count, new):
    paths = []
    for index in range(1, count + 1):
        for part in ("eyes", "hair"):
            case = root / f"{part}{index:02d}"
            for label in ("base", "goal", "baseline", new, "lighting"):
                rec = json.loads((case / (label + ".json")).read_text(encoding="utf-8"))
                for j in range(3):
                    p = case / f"{label}-{j}.png"
                    key = hashlib.sha256(p.read_bytes()).hexdigest()
                    assert key == rec["hashes"][j]
                    paths.append((case.name, label, j, key, p))
    return paths


def batches(files, size):
    entries = list(files.items())
    for start in range(0, len(entries), size):
        group = entries[start : start + size]
        batch = []
        for _, path in group:
            with Image.open(path) as image:
                batch.append(image.convert("RGB"))
        yield [key for key, _ in group], batch


@torch.inference_mode()
def siglip(folder, files, size):
    model = SiglipModel.from_pretrained(folder, local_files_only=True, use_safetensors=True).eval()
    processor = AutoProcessor.from_pretrained(
        folder, local_files_only=True, trust_remote_code=False, use_fast=False
    )
    text = processor(
        text=PROMPTS,
        padding="max_length",
        max_length=model.config.text_config.max_position_embeddings,
        truncation=True,
        return_tensors="pt",
    )
    tokens = F.normalize(model.get_text_features(**text), dim=-1)
    images, scores = {}, {}
    for keys, batch in batches(files, size):
        pixels = processor(images=batch, return_tensors="pt")
        vectors = F.normalize(model.get_image_features(**pixels), dim=-1)
        logits = (vectors @ tokens.T) * model.logit_scale.exp() + model.logit_bias
        assert torch.isfinite(logits).all()
        for v, s, k in zip(vectors, logits, keys):
            images[k] = v.double().numpy().copy()
            scores[k] = float(s[0] - s[1])
    return images, scores


@torch.inference_mode()
def waifu(folder, files, size):
    clip = folder / "clip-vit-large-patch14"
    model = CLIPModel.from_pretrained(clip, local_files_only=True, use_safetensors=True).eval()
    processor = CLIPImageProcessor.from_pretrained(clip, local_files_only=True)
    weights = load_file(folder / "waifu-scorer-v3" / "model.safetensors")
    scores = {}
    for keys, batch in batches(files, size):
        pixels = processor(images=batch, return_tensors="pt")
        vectors = F.normalize(model.get_image_features(**pixels), dim=-1)
        output = head(vectors, weights)
        assert torch.isfinite(output).all()
        scores.update(zip(keys, output.tolist()))
    return scores


def rgb(path):
    with Image.open(path) as data:
        return np.asarray(data.convert("RGB"), dtype=np.int16)


def audit(args):
    torch.set_num_threads(args.threads)
    paths = frames(args.root, args.count, args.new)
    files = {k: p for _, _, _, k, p in paths}
    print(f"{len(files)} distinct renders from {len(paths)} frames", flush=True)
    vectors, text = siglip(args.models / "siglip2-base-patch16-224", files, args.batch)
    print("SigLIP complete", flush=True)
    ratings = waifu(args.models, files, args.batch)
    print("CLIP and scorer complete", flush=True)
    goals = {(c, j): k for c, label, j, k, _ in paths if label == "goal"}
    cases = {}
    for c, label, j, k, p in paths:
        truth = goals[c, j]
        u, v = vectors[k], vectors[truth]
        similarity = float((u @ v) / (np.linalg.norm(u) * np.linalg.norm(v)))
        pixel = np.abs(rgb(p) - rgb(files[truth])).mean()
        row = dict(
            view=j,
            sha256=k,
            mae=round(float(pixel), 8),
            cosine_distance=round(max(0, 1 - similarity), 10),
            text=round(text[k], 7),
            waifu=round(ratings[k], 7),
        )
        cases.setdefault(c, {}).setdefault(label, []).append(row)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(dict(models=SOURCES, prompts=PROMPTS, cases=cases), f, allow_nan=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--new", default="shape")
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--batch", type=int, default=8)
    audit(parser.parse_args())
