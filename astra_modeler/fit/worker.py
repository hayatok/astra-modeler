# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional OpenCV kernels. Never import a binary OpenCV wheel into Blender."""

import numpy as np


def largest(cv, mask):
    if not mask.any():
        return np.zeros_like(mask)
    count, labels = cv.connectedComponentsWithAlgorithm(mask.astype(np.uint8), 4, cv.CV_32S, cv.CCL_SAUF)
    sizes = np.bincount(labels.ravel(), minlength=count)
    return labels == (1 + sizes[1:].argmax())


def distances(cv, a, b):
    if not a.any() or not b.any():
        return None
    # The isolated CLI worker adds its own directory to sys.path in main().
    if __package__:
        from .vision import precise_l2
    else:
        from vision import precise_l2
    return precise_l2(cv, (~b).astype(np.uint8))[a].astype(float)


class OpenCV:
    def __init__(self, cv):
        self.cv = cv
        cv.setNumThreads(1)

    def largest(self, mask):
        return largest(self.cv, mask)

    def distances(self, a, b):
        return distances(self.cv, a, b)

    def close(self, mask, radius):
        kernel = np.ones((2 * radius + 1,) * 2, np.uint8)
        return (
            self.cv.morphologyEx(
                mask.astype(np.uint8), self.cv.MORPH_CLOSE, kernel, borderType=self.cv.BORDER_REPLICATE
            )
            > 0
        )

    def outline(self, mask):
        cv = self.cv
        kernel = cv.getStructuringElement(cv.MORPH_CROSS, (3, 3))
        return mask & (
            cv.erode(mask.astype(np.uint8), kernel, borderType=cv.BORDER_CONSTANT, borderValue=0) == 0
        )

    def center(self, mask):
        moments = self.cv.moments(mask.astype(np.uint8), binaryImage=True)
        return (moments["m10"] / moments["m00"], moments["m01"] / moments["m00"])

    def hsv(self, rgb, ranges):
        cv = self.cv
        hsv = cv.cvtColor(np.ascontiguousarray(rgb), cv.COLOR_RGB2HSV)
        mask = np.zeros(rgb.shape[:2], np.uint8)
        for lo, hi in ranges:
            mask |= cv.inRange(hsv, tuple(lo), tuple(hi))
        return mask > 0

    def grabcut(self, rgb, mask, valid, settings):
        cv = self.cv
        state = np.where(mask, cv.GC_PR_FGD, cv.GC_PR_BGD).astype(np.uint8)
        for name, code in (("foreground", cv.GC_FGD), ("background", cv.GC_BGD)):
            for x, y in settings[name]:
                state[y, x] = code
        state[~valid] = cv.GC_BGD
        cv.setRNGSeed(0)
        cv.grabCut(
            np.ascontiguousarray(rgb[:, :, ::-1]),
            state,
            None,
            None,
            None,
            settings["iterations"],
            cv.GC_INIT_WITH_MASK,
        )
        return (state & 1).astype(bool)


def perturbations(spec, valid, target, model, cv, backend, measure):
    """A shift affects the drawing and its support, never the projected geometry."""

    def shift(mask, xy):
        h, w = mask.shape
        return (
            cv.warpAffine(
                mask.astype(np.uint8),
                np.float32([[1, 0, xy[0]], [0, 1, xy[1]]]),
                (w, h),
                flags=cv.INTER_NEAREST,
                borderMode=cv.BORDER_CONSTANT,
                borderValue=0,
            )
            > 0
        )

    results = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            domain = valid & shift(valid, (dx, dy))
            stat = measure(shift(target, (dx, dy)) & domain, model & domain, domain, spec, backend)
            results.append(
                dict(
                    offset=[dx, dy],
                    status=stat["status"],
                    iou=stat["iou"],
                    center_px=stat["center_px"],
                    contour_px=stat["contour_px"],
                )
            )
    return results


def main():
    import json
    import sys
    from pathlib import Path

    import cv2

    # Invoked with Python -I. No imports from the input or working directory.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from measure import batch, measure
    from vision import defects, tracks

    root = Path(sys.argv[1])
    config = json.loads((root / "specs.json").read_text(encoding="utf-8"))
    specs = config["specs"]
    backend = OpenCV(cv2)
    with np.load(root / "input.npz", allow_pickle=False) as data:
        if config.get("clearance"):
            from vision import clearance

            result, masks = clearance(cv2, specs, data), {}
        elif config.get("shape"):
            from contour import solve

            result, masks = solve(cv2, specs, data), {}
        else:
            result, masks = batch(specs, data, backend)
            for i, t in enumerate(specs):
                row = result[t["id"]]
                if row["status"] != "measured":
                    continue
                target, valid = masks[f"target{i}"], data[f"valid{i}"]
                model = data[f"model{i}"] & valid
                row["defects"] = defects(cv2, target, model, valid, t["tolerance"])
                if f"locks{i}" in data:
                    row["flow"] = tracks(
                        cv2,
                        model,
                        target,
                        valid,
                        data[f"locks{i}"],
                        float(data[f"scale{i}"].item()),
                        backend.outline,
                    )
            if config["stability"]:
                for i, t in enumerate(specs):
                    if t.get("role") != "report":
                        result[t["id"]]["shifts"] = perturbations(
                            t,
                            data[f"valid{i}"],
                            masks[f"target{i}"],
                            data[f"model{i}"],
                            cv2,
                            backend,
                            measure,
                        )
    np.savez(root / "targets.npz", **masks)
    info = dict(reports=result, version=cv2.__version__, numpy=np.__version__)
    (root / "result.json").write_text(json.dumps(info, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
