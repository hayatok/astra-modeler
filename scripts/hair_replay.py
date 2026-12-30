# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute the 0.13.1 outlines, and optionally the head features, from the published PNGs."""

import argparse
import hashlib
import math
import tempfile
import zipfile
from pathlib import Path

from hair_kit import ART, EVIDENCE, FRAMES, SUBJECTS, VARIANTS, means, read
from hair_report import digest, measure, outline, rgb


def verify(model):
    study = read(EVIDENCE / "study.json")
    rows = read(EVIDENCE / "boundaries.json")
    assert means(study) == study["means"]
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(EVIDENCE / "frames.zip") as z:
        roots = {k: Path(temp) / k for k in VARIANTS}
        for name in SUBJECTS:
            subject = study["subjects"][name]
            art = ART / (name + ".png")
            assert digest(art) == subject["image"]
            ref = rgb(art)
            assert outline(ref).tolist() == rows[name]["reference"]
            for key, root in roots.items():
                folder = root / name
                folder.mkdir(parents=True)
                for view in FRAMES:
                    shot = subject["runs"][key]["capture"]["frames"][view]
                    filename = f"{name}/{key}/{view}.png"
                    assert z.getinfo(filename).file_size < 8 * 1024 * 1024
                    png = z.read(filename)
                    assert hashlib.sha256(png).hexdigest() == shot["sha256"]
                    (folder / (view + ".png")).write_bytes(png)
                image = rgb(folder / "front.png")
                assert outline(image).tolist() == rows[name][key], (name, key)
                assert measure(image, ref) == subject["outline"][key], (name, key)
            print(name, *(subject["outline"][k]["mean_px"] for k in VARIANTS), flush=True)
        print("All 36 PNGs and all 18 frontal measurements verified.")
        if model is None:
            return
        from style_features import evaluate

        actual = evaluate(model, list(roots.values()), SUBJECTS, FRAMES)
        assert actual["sha256"] == study["features"]["sha256"]
        for name in SUBJECTS:
            for view in FRAMES:
                for key in VARIANTS:
                    expected = study["features"]["samples"][name][view][key]
                    for feature in ("head", "inner"):
                        value = actual["samples"][name][view][key][feature]
                        assert math.isclose(value, expected[feature], abs_tol=2e-5), (
                            name,
                            view,
                            key,
                            feature,
                            value,
                            expected[feature],
                        )
        print("Verified both feature windows for every PNG.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Optional local ONNX model with the recorded SHA-256")
    verify(parser.parse_args().model)
