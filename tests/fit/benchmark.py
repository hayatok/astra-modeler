# SPDX-License-Identifier: GPL-3.0-or-later
"""Time the isolated v0.6 kernels and OpenCV on byte-identical arrays. Excludes I/O and startup."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def timed(function):
    result = function()
    durations = []
    for _ in range(7):
        start = time.perf_counter()
        function()
        durations.append(time.perf_counter() - start)
    return result, round(median(durations) * 1000, 4)


def blender(folder):
    sys.path.insert(0, str(ROOT))
    import bpy

    from astra_modeler import registration as old

    im, _ = old.image_data(ROOT / "astra_modeler/demo/character/reference.png")
    panels = {"portrait": im[:, 744:], "figure": im[:, 10:410], "eyes": im[335:480, 980:1290]}
    for name, rgb in panels.items():
        mask = rgb.min(axis=2) < 240
        ge, ms_edges = timed(lambda: old.edges(rgb))
        region, ms_largest = timed(lambda: old.component(mask))
        out = dict(
            blender=bpy.app.version_string,
            numpy=np.__version__,
            shape=list(mask.shape),
            largest_ms=ms_largest,
            edges_ms=ms_edges,
        )
        for kind, source in [("silhouette", old.outline(region)), ("detail", ge)]:
            other = np.roll(source, (2, -3), (0, 1))
            distance, ms = timed(lambda: old._dist(source, other))
            np.savez(folder / f"{name}_{kind}.npz", a=source, b=other, d=distance)
            out[kind] = dict(count=int(source.sum()), ms=ms)
        np.savez(folder / f"{name}.npz", rgb=rgb, mask=mask, region=region, edges=ge)
        (folder / (name + ".json")).write_text(json.dumps(out))


def host(folder):
    import cv2 as cv

    cv.setNumThreads(1)
    subprocess.run(
        [
            os.getenv("BLENDER", "blender"),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            "--python",
            str(Path(__file__).resolve()),
            "--",
            str(folder),
        ],
        check=True,
        stdout=sys.stderr,
    )
    from astra_modeler.fit.worker import distances, largest

    summary = dict(opencv=cv.__version__, numpy=np.__version__, repeat=7, opencv_threads=1, panels={})
    for p in sorted(folder.glob("*.json")):
        info = json.loads(p.read_text())
        summary["panels"][p.stem] = info
        with np.load(p.with_suffix(".npz"), allow_pickle=False) as data:
            rgb, mask, region, edges = (data[k] for k in ["rgb", "mask", "region", "edges"])
        result, info["cv_largest_ms"] = timed(lambda: largest(cv, mask))
        info["largest_pixels_changed"] = int((result != region).sum())

        # Canny has different smoothing/thresholds. This check tests equivalence, not quality.
        def canny():
            gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
            return cv.Canny(cv.GaussianBlur(gray, (5, 5), 1), 24, 64, L2gradient=True) > 0

        c, info["canny_ms"] = timed(canny)
        info["canny_vs_edges_iou"] = round(float((c & edges).sum() / (c | edges).sum()), 5)
        for kind in ["silhouette", "detail"]:
            with np.load(folder / f"{p.stem}_{kind}.npz", allow_pickle=False) as d:
                a, b, old = d["a"], d["b"], d["d"]
            new, info[kind]["cv_ms"] = timed(lambda: distances(cv, a, b))
            error = float(np.max(abs(new - old)))
            info[kind]["max_abs_error_px"] = error
            assert error < 1.0e-4
        assert info["largest_pixels_changed"] == 0
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    if "--" in sys.argv:
        blender(Path(sys.argv[-1]))
    else:
        with tempfile.TemporaryDirectory(prefix="astra-bench-") as tmp:
            host(Path(tmp))
