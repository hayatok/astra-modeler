# SPDX-License-Identifier: GPL-3.0-or-later
"""Recompute every full and cropped feature and thumbnail measurement without Blender."""

import argparse
import hashlib
import math
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image
from style_report import ART, EVIDENCE, SUBJECTS, VARIANTS, digest, means, read

from astra_modeler.atelier.impression import Study


def verify(model):
    study = read(EVIDENCE / "study.json")
    assert digest(EVIDENCE / "frames.zip") == study["frames_sha256"]
    count = 0
    with tempfile.TemporaryDirectory() as temp, zipfile.ZipFile(EVIDENCE / "frames.zip") as z:
        dirs = {k: Path(temp) / k for k in VARIANTS}
        for name in SUBJECTS:
            inp = study["subjects"][name]
            art = ART / (name + ".png")
            guide = ART / (name + "-guide.json")
            for path in (art, guide):
                assert digest(path) == inp["inputs"][path.name]
            observer = Study(read(guide)["portrait"])
            with Image.open(art) as f:
                drawing = np.asarray(f.convert("RGB"))[:887, :887]
            for key, folder in dirs.items():
                row = inp["variants"][key]
                (folder / name).mkdir(parents=True)
                for view in ["front"] if key == "style-only" else ["front", "turn"]:
                    filename = f"{name}/{key}/{view}.png"
                    assert z.getinfo(filename).file_size < 8 * 1024 * 1024
                    buf = z.read(filename)
                    assert hashlib.sha256(buf).hexdigest() == row["capture"]["frames"][view]["sha256"]
                    path = folder / name / (view + ".png")
                    path.write_bytes(buf)
                    count += 1
                    if view == "front":
                        with Image.open(path) as f:
                            values = observer.compare(drawing, np.asarray(f.convert("RGB")))
                        for n in ("12", "30"):
                            for region in ("face", "head"):
                                assert math.isclose(
                                    values["thumbnail_error"][n][region],
                                    row["diagnostics"]["thumbnail_error"][n][region],
                                    abs_tol=0.00011,
                                )
        if model is not None:
            from style_features import evaluate

            for angle, phases in (("front", VARIANTS), ("turn", ("v11", "v12"))):
                found = evaluate(model, [dirs[k] for k in phases], SUBJECTS, [angle])
                for name in SUBJECTS:
                    for k in phases:
                        actual = found["samples"][name][angle][k]
                        expected = study["subjects"][name]["variants"][k]["features"][angle]
                        for region in ("head", "inner"):
                            assert math.isclose(actual[region], expected[region], abs_tol=0.00003), (
                                name,
                                k,
                                angle,
                                region,
                                actual,
                                expected,
                            )
            print("Recomputed 60 DINOv2 cosines within 0.00003")
    assert count == 30 and means(study) == study["means"]
    print("Recomputed 72 OKLab thumbnail measurements across 18 front renders")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model", type=Path, help="Also check local image features with the pinned DINOv2 checkpoint"
    )
    verify(parser.parse_args().model)
