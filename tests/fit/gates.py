# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline behavioral contracts for the optimizer and Studio hand-off."""

import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import decision
from astra_modeler.spec import fingerprint
from astra_modeler.studio import options


def item(key, distance=3, guard=2, report=8):
    def value(d):
        return dict(status="measured" if d is not None else "unmeasurable", contour_px=d, iou=0.84)

    return dict(
        id=key,
        blocked=[],
        targets=dict(fit=value(distance), guard=value(guard), report=value(report)),
        visibility=[dict(yaw=45, pitch=35, side="R", bare=100, ratio=0.9)],
        patch={"hair": {"locks": {"Crest": {"tip": [0.1, 0, 0.05]}}}},
    )


class Gates(unittest.TestCase):
    def setUp(self):
        self.guide = SimpleNamespace(
            limits=dict(gain_px=0.15, slack_px=0.35, iou_loss=0.01, visibility_loss=0.05),
            frames={"cam": {"camera": {"scale": 300}}},
            targets=[dict(id=k, ref="cam", role=k, goal="contour") for k in ("fit", "guard", "report")],
        )
        self.base = item("base")
        self.new = item("proposal", 2.3)

    def compare(self):
        decision.evaluate(self.guide, self.base, self.base, self.new)
        return self.new["reasons"]

    def test_improvement(self):
        self.assertFalse(self.compare())
        self.assertTrue(self.new["eligible"])
        self.assertAlmostEqual(self.new["comparisons"][0]["mean_gain_units"], 0.7 / 300)

    def test_small_gain(self):
        self.new = item("small", 2.86)
        self.assertIn("no_gain", self.compare())
        self.new = item("equal", 2.85)
        self.assertFalse(self.compare())

    def test_guard_veto(self):
        self.new = item("regression", 1.7, 2.36)
        self.assertIn("regression:guard", self.compare())
        self.new = item("partial", 1.7, None)
        self.assertIn("unmeasurable:guard", self.compare())

    def test_aggregate_regression(self):
        self.guide.targets[1]["role"] = "fit"
        self.new = item("worse", 2.84, 2.33)
        self.assertIn("no_gain", self.compare())

    def test_overlap(self):
        self.new["targets"]["fit"]["iou"] = 0.83
        self.assertFalse(self.compare())
        self.new["targets"]["fit"]["iou"] = 0.829
        self.assertIn("overlap_loss:fit", self.compare())

    def test_report_never_participates(self):
        self.new = item("held-out", 1.7, 2, None)
        self.assertFalse(self.compare())
        self.assertNotIn("report", self.new["comparisons"][0]["delta"])
        self.assertFalse(decision.blocked(self.guide, self.new["targets"], dict(checks={"ok": "pass"})))
        self.new = item("unchanged", 3, 2, 0)
        self.assertIn("no_gain", self.compare())

    def test_visibility_and_sampling(self):
        self.new["visibility"][0]["ratio"] = 0.85
        self.assertFalse(self.compare())
        self.new["visibility"][0]["ratio"] = 0.849
        self.assertIn("visibility_loss", self.compare()[0])
        self.new["visibility"][0]["bare"] = 20
        self.assertIn("visibility_missing", self.compare()[0])
        self.base["visibility"][0]["bare"] = 20
        self.assertFalse(self.compare())

    def test_failed_checks_and_incomplete_base(self):
        for checks in ({}, {"arm": "fail"}, {"arm": "unknown"}):
            self.new["blocked"] = decision.blocked(self.guide, self.new["targets"], dict(checks=checks))
            self.assertIn("checks_failed", self.compare())
        self.base["blocked"] = ["checks_failed"]
        self.new["blocked"] = []
        self.assertIn("blocked:base", self.compare())

    def test_no_drift(self):
        mid = item("mid", 2.6, 2.25)
        new = item("late", 2.4, 2.45)
        decision.evaluate(self.guide, self.base, mid, new)
        self.assertIn("regression:guard", new["reasons"])
        self.assertEqual(len(new["comparisons"]), 2)
        self.assertFalse(new["comparisons"][1]["reasons"])

    def test_strict_stability(self):
        self.guide.frames["side"] = self.guide.frames["cam"]
        self.guide.targets[1]["ref"] = "side"
        for c in (self.new, self.base):
            for k in ("fit", "guard"):
                stat = c["targets"][k]
                stat["shifts"] = [stat.copy() for _ in range(9)]
        self.assertFalse(self.compare())
        self.assertEqual(self.new["stability"]["passes"], 81)
        self.new["targets"]["fit"]["shifts"][0]["contour_px"] = 3.25
        self.assertEqual(self.compare(), ["shift_sensitive"])
        self.assertTrue(self.new["stability"]["nominal"])
        self.assertEqual(self.new["stability"]["passes"], 72)
        self.assertEqual(self.new["stability"]["total"], 81)
        self.assertFalse(self.new["eligible"])
        self.guide.targets[1]["ref"] = "cam"
        self.assertTrue(self.compare())
        self.assertEqual(self.new["stability"]["passes"], 8)
        self.assertEqual(self.new["stability"]["total"], 9)

    def test_rig_name_swap_at_same_count(self):
        self.base["rig"] = dict(parents={"Root": None, "A": "Root"}, preserve=True)
        self.new["rig"] = dict(parents={"Root": None, "B": "Root"}, preserve=True)
        self.assertIn("rig_hierarchy_changed", self.compare())
        self.assertEqual(self.new["rig_delta"]["removed"], ["A"])
        self.assertEqual(self.new["rig_delta"]["added"], ["B"])
        self.assertFalse(self.new["eligible"])

    def test_rig_reparenting(self):
        self.base["rig"] = dict(parents={"Root": None, "Head": "Root", "A": "Head"}, preserve=True)
        self.new["rig"] = dict(parents={"Root": None, "Head": "Root", "A": "Root"}, preserve=True)
        self.assertIn("rig_hierarchy_changed", self.compare())
        self.assertEqual(self.new["rig_delta"]["reparented"], {"A": ["Head", "Root"]})

    def test_rig_override_records_warning_and_preserves_other_vetoes(self):
        self.base["rig"] = dict(parents={"Root": None, "A": "Root"}, preserve=False)
        self.new["rig"] = dict(parents={"Root": None}, preserve=False)
        self.assertFalse(self.compare())
        self.assertEqual(self.new["rig_delta"]["removed"], ["A"])
        self.new["targets"]["guard"]["iou"] = 0.7
        self.assertIn("overlap_loss:guard", self.compare())

    def test_rig_unavailable(self):
        self.base["rig"] = dict(parents={"Root": None}, preserve=False)
        self.assertIn("rig_unavailable", self.compare())
        self.new["rig"] = dict(error="Missing bind", preserve=False)
        self.assertIn("rig_unavailable", self.compare())

    def test_rig_unchanged(self):
        self.base["rig"] = self.new["rig"] = dict(parents={"Root": None, "A": "Root"}, preserve=True)
        self.assertFalse(self.compare())
        self.assertEqual(self.new["rig_delta"]["status"], "same")

    def test_plan_integrity(self):
        row = {"name": "Test", "part": "head", "hair": {"locks": {"Crest": {"taper": 0.5}}}}
        self.compare()
        report = dict(id="measurement", source=fingerprint(row), part="hair", candidates=[self.new])
        valid = decision.plan(report)
        result = options.choices(row, "hair", valid)
        self.assertEqual(result[1]["row"]["hair"]["locks"]["Crest"]["taper"], 0.5)
        self.assertNotIn("tip", row["hair"]["locks"]["Crest"])
        for source, part in ((dict(row, name="X"), "hair"), (row, "eyes")):
            with self.assertRaisesRegex(ValueError, "another recipe"):
                options.choices(source, part, valid)
        corrupt = deepcopy(valid)
        corrupt["candidates"][0]["id"] = "corrupt"
        with self.assertRaisesRegex(ValueError, "modified"):
            options.choices(row, "hair", corrupt)
        self.new["eligible"] = False
        self.assertIsNone(decision.plan(report))
        self.assertEqual(options.choices(row, "hair", {"candidates": valid["candidates"]}), result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
