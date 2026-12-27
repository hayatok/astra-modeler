# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender owns the scene and the files. An optional isolated Python receives ROI arrays only."""

import os
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from ..observe import dump
from ..registration import _dist, component, outline
from ..spec import read
from .measure import batch


class Native:
    @staticmethod
    def largest(mask):
        return component(mask, first_pixel=True)

    distances = staticmethod(_dist)
    outline = staticmethod(outline)

    @staticmethod
    def center(mask):
        y, x = np.nonzero(mask)
        return x.mean(), y.mean()

    @staticmethod
    def close(mask, radius):
        for operation in [np.maximum, np.minimum]:
            for axis in [0, 1]:
                a = np.pad(
                    mask,
                    ((radius, radius), (0, 0)) if not axis else ((0, 0), (radius, radius)),
                    mode="edge",
                )
                mask = operation.reduce(
                    np.lib.stride_tricks.sliding_window_view(a, 2 * radius + 1, axis), axis=-1
                )
        return mask


class Backend:
    def __init__(self, kind, executable=None, *, stability=False):
        if kind not in ("builtin", "opencv"):
            raise ValueError("Choose builtin or opencv")
        if stability and kind != "opencv":
            raise ValueError("The one-pixel stability test requires the opencv backend")
        self.stability = stability
        self.info = dict(name=kind, numpy=np.__version__)
        self.python = None
        if kind == "opencv":
            # Only the trusted CLI launcher or explicit add-on preferences supply this.
            if not executable or not Path(executable).is_absolute() or not Path(executable).is_file():
                raise ValueError("Choose a local Python executable with numpy and opencv-python-headless")
            self.python = executable

    def probe(self):
        """Verify worker startup and a numerical result without loading a character."""
        rgb = np.zeros((16, 16, 3), np.uint8)
        rgb[4:12, 4:12, 0] = 250
        spec = dict(
            id="probe",
            goal="center",
            roi=[0, 0, 16, 16],
            tolerance=1,
            min_pixels=8,
            source=dict(colors=["FA0000"], radius=0, largest=True, close=1),
        )
        arrays = dict(rgb0=rgb, valid0=np.ones((16, 16), bool), model0=rgb[:, :, 0] > 0)
        result, _ = self.run([spec], arrays)
        if result["probe"]["iou"] != 1 or result["probe"]["contour_px"] != 0:
            raise ValueError("Fit backend self-test failed")
        return self.info.copy()

    def run(self, specs, arrays):
        if not self.python:
            return batch(specs, arrays, Native)
        return self._worker(dict(specs=specs, stability=self.stability), arrays)

    def clearance(self, specs, arrays):
        if not self.python:
            raise ValueError("Hair clearance needs the OpenCV backend")
        result, _ = self._worker(dict(specs=specs, clearance=True), arrays)
        return result

    def solve(self, specs, arrays):
        if not self.python:
            raise ValueError("Shape fitting needs the OpenCV backend")
        result, _ = self._worker(dict(specs=specs, shape=True), arrays)
        return result

    def _worker(self, config, arrays):
        with tempfile.TemporaryDirectory(prefix="astra-fit-") as tmp:
            root = Path(tmp)
            dump(root / "specs.json", config)
            np.savez(root / "input.npz", **arrays)
            try:
                process = subprocess.run(
                    [self.python, "-I", str(Path(__file__).with_name("worker.py")), tmp],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    timeout=120,
                    env={
                        k: v
                        for k, v in os.environ.items()
                        if not k.upper().startswith(("OPENAI_", "PYTHON"))
                    },
                )
            except subprocess.TimeoutExpired as e:
                raise RuntimeError("OpenCV worker exceeded two minutes") from e
            if process.returncode:
                detail = process.stdout.decode("utf-8", errors="replace").strip().splitlines()
                last = detail[-1][:400] if detail else "process failed"
                raise RuntimeError(
                    f"OpenCV worker failed ({last}). Check Python, numpy and opencv-python-headless or use builtin."
                )
            result = read(root / "result.json")
            self.info.update(opencv=result["version"], worker_numpy=result["numpy"])
            with np.load(root / "targets.npz", allow_pickle=False) as data:
                masks = {k: data[k] for k in data.files}
            return result["reports"], masks
