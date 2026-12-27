# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, deterministic checks for isolated OpenCV kernels and mask authoring."""
# ruff: noqa: E402

import sys
import unittest
from pathlib import Path

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import contour
from astra_modeler.fit.polygon import trace


class TraceTests(unittest.TestCase):
    def test_endpoints_and_concavity(self):
        corners = [[2, 3], [20, 3], [20, 6], [9, 6], [9, 15], [2, 15]]
        expected = np.zeros((16, 32), bool)
        expected[3:7, 2:21] = expected[3:16, 2:10] = True
        for order in (corners, corners[::-1]):
            self.assertTrue(np.array_equal(trace(order, expected.shape), expected))

    def test_triangle_inside_and_boundary(self):
        points = [[18, 8], [2, 5], [23, 32]]
        actual = trace(points, (37, 36))
        vertices = np.array(points, np.int32)
        for y in range(37):
            for x in range(36):
                self.assertEqual(actual[y, x], cv.pointPolygonTest(vertices, (x, y), False) >= 0)

    def test_no_crossing_or_retracing(self):
        for points in [
            [[1, 1], [2, 3]],
            [[1, 1], [4, 1], [7, 1]],
            [[1, 1], [4, 1], [3, 1], [7, 7]],
            [[1, 1], [4, 4], [2, 2], [1, 6]],
            [[1, 1], [2, 2], [4, 6], [2, 2]],
            [[1, 1], [6, 6], [6, 1], [1, 6]],
        ]:
            with self.assertRaises(ValueError):
                trace(points, (8, 8))


class ContourTests(unittest.TestCase):
    def setUp(self):
        cv.setNumThreads(1)
        self.y, self.x = np.indices((96, 144))
        self.valid = np.ones(self.x.shape, bool)
        self.box = np.array([[-1, 1], [-1, 1]], float)
        self.spec = dict(id="iris", ref="front", scale=250.0, solid=True)

    def oval(self, move=0, grow=0):
        return ((self.x - 62 - 10 * move) / (25 + 8 * grow)) ** 2 + ((self.y - 47) / 16) ** 2 < 1

    def arrays(self):
        data = np.stack(
            [
                self.oval(0.36, 0.45),
                self.oval(),
                self.oval(-0.4),
                self.oval(0.4),
                self.oval(grow=-0.4),
                self.oval(grow=0.4),
            ]
        )
        return dict(probes=self.box * 0.4, box=self.box.copy(), valid0=self.valid, m0=data)

    def test_response_separates_size_and_location(self):
        result = contour.solve(cv, [self.spec], self.arrays())
        np.testing.assert_allclose(result["step"], [0.36, 0.45], atol=0.095)
        self.assertGreater(result["support"]["iris"], 250)

    def test_unknown_region_does_not_vote(self):
        data = self.arrays()
        data["valid0"][:, 78:] = False
        a = contour.solve(cv, [self.spec], data)
        data["m0"][:, :, 78:] ^= True
        self.assertEqual(a, contour.solve(cv, [self.spec], data))

    def test_glint_hole_is_only_filled_in_proposal(self):
        mask = self.oval()
        mask[41:50, 59:64] = False
        self.assertTrue(
            np.array_equal(contour.distance(cv, mask, True), contour.distance(cv, self.oval(), True))
        )
        self.assertFalse(mask[45, 61])
        self.assertFalse(
            np.array_equal(contour.distance(cv, mask, False), contour.distance(cv, self.oval(), False))
        )

    def test_no_motion_for_identical_contours(self):
        a = self.arrays()
        a["m0"][0] = a["m0"][1]
        got = contour.solve(cv, [self.spec], a)
        np.testing.assert_allclose(got["step"], [0, 0], atol=1e-9)

    def test_no_extrapolation_for_invisible_or_static_pairs(self):
        for mode in ("empty", "hidden", "static"):
            data = self.arrays()
            data["m1"] = data["m0"].copy()
            data["valid1"] = self.valid.copy()
            if mode == "empty":
                data["m1"][0] = False
            if mode == "hidden":
                data["valid1"][:] = False
            if mode == "static":
                data["m1"][2:] = data["m1"][1]
            result = contour.solve(cv, [self.spec, dict(self.spec, id="other")], data)
            self.assertIsNone(result["step"])
            self.assertEqual(result["support"]["other"], 0)

    def test_box_constraints_and_outlier_resistance(self):
        J = np.ones((101, 1)) / 100
        y = np.full(len(J), 0.007)
        y[-1] = -3
        weights = np.full(len(J), 1 / len(J))
        self.assertAlmostEqual(float(contour.bounded(J, y, [-1], [1], weights)[0]), 0.7, delta=0.07)
        self.assertAlmostEqual(float(contour.bounded(J, y, [-1], [0.1], weights)[0]), 0.1)

    def test_each_view_has_equal_weight(self):
        data = self.arrays()
        data["m1"] = data["m0"].copy()
        data["m1"][0] = self.oval(-0.36, 0.45)
        data["valid1"] = self.valid
        other = dict(self.spec, id="oblique", ref="turn")
        fixed = contour.solve(cv, [self.spec, other], data)
        data["m2"] = data["m0"]
        data["valid2"] = self.valid
        duplicate = contour.solve(cv, [self.spec, other, dict(self.spec, id="copy")], data)
        np.testing.assert_allclose(fixed["step"], duplicate["step"], atol=1e-8)


if __name__ == "__main__":
    unittest.main()
