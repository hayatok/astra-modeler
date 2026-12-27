# SPDX-License-Identifier: GPL-3.0-or-later
"""Stress the independent replay and the two-hypothesis decision rule."""

import unittest

from ablation import BLUR, FIELD, control
from agreement import preference
from pixels import verify
from replay import metric, outline, rows
from score import edge_distance, summary
from sensitivity import LABELS, examine, overlap


def case(px):
    prior = dict(error=4.0, selection="step", f1=0.5, seconds=2)
    after = dict(prior, error=4.0 - px)
    return dict(base=prior, prior=prior, new=after)


class AuditTests(unittest.TestCase):
    def test_clipping_is_not_a_silhouette(self):
        self.assertEqual(outline([[0, "ff"], [1, "ff"], [2, "ff"]], 3, 8), {})
        self.assertEqual(outline([[0, "7"], [1, "3"]], 2, 4), {0: 4, 1: 2})

    def test_euclidean_and_f1(self):
        a, b = {1: 1 << 2}, {5: 1 << 5}
        self.assertEqual(metric(a, b, 12), (5.0, 0))
        self.assertEqual(metric(a, {}, 12), (12.0, 0))
        self.assertEqual(metric({}, {}, 12), (0.0, 1))
        self.assertEqual(metric(a, {3: 1 << 2}, 12), (2.0, 1.0))

    def test_against_independent_tree(self):
        try:
            import numpy as np
            import scipy.spatial  # noqa: F401
        except ImportError:
            self.skipTest("Optional NumPy and SciPy cross-check")
        r = np.random.default_rng(3453)
        for h, w in ((1, 1), (32, 32), (67, 130), (52, 324)):
            for a, b in [
                (0, 0),
                (0, 1),
                (0.001, 0.01),
                (0.03, 0.1),
                (0.045, 0.8),
                (0.5, 0.5),
                (0.95, 0.95),
                (0.99, 1),
                (1, 1),
            ]:
                u = r.random((h, w)) < a
                v = r.random((h, w)) < b
                x = edge_distance(u, v)
                y = metric(outline(rows(u), h, w), outline(rows(v), h, w), h)
                np.testing.assert_allclose(x, y, rtol=0, atol=1e-10)

    def test_overlap_empty_and_sparse(self):
        a, b = [[0, "1"], [2, "b"]], [[2, "e"], [3, "4"]]
        self.assertEqual(overlap([], []), (1.0, 0, 0, 1))
        self.assertEqual(overlap(a, []), (0.0, 4, 1, 0))
        self.assertEqual(overlap(a, b), (2 / 6, 4, 0, 0))
        self.assertEqual(overlap(a, b), overlap(b, a))

    def test_caps_then_equal_case_weights(self):
        cases, views = [], {}
        for name, count, distance in [("a", 1, 0), ("b", 3, 12)]:
            row = {key: {"distances": {str(i): distance for i in range(count)}} for key in LABELS}
            cases.append(dict(row, case=name))
            data = {key: {str(i): 0 for i in range(count)} for key in (*LABELS, "goal")}
            views[name] = {"views": data, "masks": [[]]}
        stats = examine({"cases": {"eyes": cases}}, views)["results"]["eyes"]
        self.assertEqual(stats["capped_mean_px"]["10"], [5.0] * 3)
        self.assertEqual(stats["capped_mean_px"]["20"], [6.0] * 3)
        self.assertEqual(stats["masks_per_method"], 4)

    def test_isolated_control_replaces_one_response(self):
        self.assertEqual(control("before" + FIELD + "after"), "before" + BLUR + "after")
        for invalid in ("", FIELD + FIELD):
            with self.assertRaises(AssertionError):
                control(invalid)

    def test_view_vote_tolerance_is_symmetric(self):
        self.assertEqual([preference(x, 0.001) for x in (-0.1, -0.001, 0, 0.001, 0.1)], [-1, 0, 0, 0, 1])

    def test_metadata_only_cannot_count_as_an_image_change(self):
        left, right, changed = "01" * 32, "02" * 32, "03" * 32
        record = {
            "baseline": [{"sha256": left}] * 3,
            "shape": [{"sha256": right}] * 3,
        }
        scores = {"cases": {"same": record}}
        rgb = {left: "04" * 32, right: "04" * 32}
        data = {"sha256_rgb": rgb, "changed": []}
        self.assertEqual(verify(data, scores), set())
        data["changed"] = ["same"]
        with self.assertRaises(AssertionError):
            verify(data, scores)
        record["shape"][-1] = {"sha256": changed}
        rgb[changed] = "05" * 32
        self.assertEqual(verify(data, scores), {"same"})

    def test_conservative_ties(self):
        rows = [case(v) for v in (-0.05, 0, 0.05, 0.051, -0.051)]
        stats = summary({"x": rows})["x"]
        self.assertEqual((stats["win"], stats["tie"], stats["loss"]), (1, 3, 1))
        self.assertEqual(stats["p_holm"], 1.0)
        self.assertFalse(stats["gate"])

    def test_both_effect_size_and_holm(self):
        large = [case(2)] * 6
        small = [case(0.65)] * 6
        result = summary({"a": large, "b": small})
        self.assertEqual(result["a"]["p"], 0.03125)
        self.assertEqual(result["a"]["p_holm"], 0.0625)
        self.assertFalse(result["a"]["gate"])
        result = summary({"a": large, "b": small * 2})
        self.assertTrue(result["a"]["gate"])
        self.assertFalse(result["b"]["gate"])
        self.assertEqual(result["a"]["ci95"], [2.0, 2.0])


if __name__ == "__main__":
    unittest.main()
