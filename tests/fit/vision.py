# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the external worker Python. No Blender or network access is needed."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import vision
from astra_modeler.fit.worker import OpenCV


class ContourEvidence(unittest.TestCase):
    def setUp(self):
        self.engine = OpenCV(cv)
        self.valid = np.ones((128, 192), bool)
        y, x = np.indices(self.valid.shape)
        self.plate = x < 72
        self.wider = x < 80
        self.owner = ((y > 10) & (y < 118) & self.plate).astype(np.uint8)
        self.outline = self.engine.outline

    def align(self, src, dest, labels, scale=210):
        return vision.tracks(cv, src, dest, self.valid, (labels, labels), scale, self.outline)

    def test_distances_match_the_integer_grid_across_buffer_layouts(self):
        # Exact Euclidean distances to a single point, rounded once to float32.
        y, x = np.indices((101, 190))
        squared = (y - 47) ** 2 + (x - 89) ** 2
        expected = np.sqrt(squared).astype(np.float32)
        mask = (squared > 0).astype(np.uint8)
        query = (x + y) % 3 == 0
        ipp = getattr(getattr(cv, "ipp", None), "useIPP", lambda: False)
        before = ipp()
        for shift in (0, 1, 7):
            aligned = np.pad(mask, ((0, 0), (shift, 9)))[:, shift : shift + mask.shape[1]]
            np.testing.assert_array_equal(vision.precise_l2(cv, aligned), expected)
            np.testing.assert_array_equal(self.engine.distances(query, aligned == 0), expected[query])
        self.assertEqual(ipp(), before)

    def test_distance_backend_restored_on_error_and_optional(self):
        changes = []

        def fail(*args):
            raise RuntimeError("invalid image")

        kernel = SimpleNamespace(DIST_L2=2, DIST_MASK_PRECISE=0, distanceTransform=fail)
        for before in (True, False, None):
            changes.clear()
            kernel.ipp = (
                SimpleNamespace(useIPP=lambda: before, setUseIPP=changes.append)
                if before is not None
                else None
            )
            with self.assertRaisesRegex(RuntimeError, "invalid image"):
                vision.precise_l2(kernel, None)
            self.assertEqual(changes, [False, True] if before else [])

    def test_untextured_edge_has_no_tangential_guess(self):
        a = self.align(self.plate, self.wider, self.owner)["1"]
        self.assertEqual(a["method"], "normal")
        self.assertTrue(np.allclose(a["delta_px"], [8, 0], atol=0.05))
        self.assertAlmostEqual(abs(a["axis"][0]), 1, places=4)
        self.assertEqual(a["reverse_px"], 0.0)
        self.assertGreater(a["inliers"], 60)

    def test_opposite_normal_not_a_match(self):
        self.assertFalse(
            vision.normals(cv, self.plate, ~self.wider, self.valid, self.owner, 210, self.outline)
        )

    def test_features_use_backward_check(self):
        shape = np.zeros_like(self.plate, np.uint8)
        cv.fillPoly(shape, [np.int32([(12, 45), (67, 22), (108, 75), (146, 60), (78, 96), (20, 100)])], 1)
        out = self.align(shape > 0, np.roll(shape, (6, 5), (0, 1)) > 0, shape)["1"]
        self.assertEqual(out["method"], "lucas_kanade")
        self.assertTrue(np.allclose(out["delta_px"], [5, 6], atol=0.15))
        self.assertLess(out["reverse_px"], 1.0)
        self.assertGreaterEqual(out["inliers"], 4)

    def test_unknown_stripe_blocks_correspondence(self):
        self.valid[:, 75] = False
        self.assertFalse(self.align(self.plate, self.wider & self.valid, self.owner))

    def test_no_correspondence_outside_selection(self):
        self.assertFalse(self.align(self.plate, self.wider, np.zeros_like(self.owner)))
        self.assertFalse(self.align(self.plate, np.zeros_like(self.wider), self.owner))
        self.assertFalse(self.align(self.plate, self.wider, self.owner, scale=25))

    def test_defect_centers_and_clipping(self):
        a = vision.defects(cv, self.wider, self.plate, self.valid, 2)
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["kind"], "missing")
        self.assertEqual(a[0]["gap_px"], 8.0)
        self.assertTrue(self.wider[tuple(a[0]["at"][::-1])])
        b = vision.defects(cv, self.plate, self.wider, self.valid, 2)
        self.assertEqual(b[0]["kind"], "outside")
        self.valid[:, 76:] = False
        limited = vision.defects(cv, self.wider, self.plate, self.valid, 1)
        self.assertEqual(limited[0]["gap_px"], 2.0)
        self.assertFalse(vision.defects(cv, self.wider, self.plate, self.valid, 2))

    def test_gaps_exclude_noise_and_are_ordered(self):
        a = np.zeros_like(self.plate)
        a[18:30, 20:32] = True
        a[42:64, 45:85] = True
        a[24, 72] = True
        b = np.zeros_like(a)
        out = vision.defects(cv, a, b, self.valid, 2)
        self.assertEqual(len(out), 2)
        self.assertGreater(out[0]["mass"], out[1]["mass"])
        self.assertEqual(out[0]["box"], [45, 42, 40, 22])
        self.assertEqual(out, vision.defects(cv, a, b, self.valid, 2))


if __name__ == "__main__":
    print("OpenCV", cv.__version__, "NumPy", np.__version__, flush=True)
    unittest.main(verbosity=2)
