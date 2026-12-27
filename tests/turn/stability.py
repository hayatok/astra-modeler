# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check the exact blocked joint shift count with a slow independent enumeration."""

import random
import sys
import unittest
from collections import Counter
from copy import deepcopy
from itertools import product
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import decision


def sample(n):
    refs = [f"v{i}" for i in range(n)]
    guide = SimpleNamespace(
        limits=dict(gain_px=0.15, slack_px=0.35, iou_loss=0.01, visibility_loss=0.05),
        frames={name: dict(camera=dict(scale=120 + i * 37)) for i, name in enumerate(refs)},
        targets=[dict(id=f"k{i}", ref=name, role="fit", goal="contour") for i, name in enumerate(refs)]
        + [
            dict(id="guard", ref=refs[-1], role="guard", goal="center"),
            dict(id="ignored", ref="unseen", role="report", goal="contour"),
        ],
    )

    def variant(key, d):
        return dict(
            id=key,
            visibility=[dict(yaw=25, pitch=9, side="L", bare=100, ratio=0.93)],
            targets={
                t["id"]: dict(
                    shifts=[dict(status="measured", contour_px=d, center_px=d, iou=0.90) for _ in range(9)]
                )
                for t in guide.targets
                if t["role"] != "report"
            },
        )

    return guide, variant("base", 3), variant("parent", 2.8), variant("new", 2.3)


def brute(guide, earlier, item):
    required = [t for t in guide.targets if t["role"] != "report"]
    names = sorted({v["ref"] for v in required})
    valid = 0
    issues = Counter()
    first = None
    for shifts in product(range(9), repeat=len(names)):
        offset = dict(zip(names, shifts))

        def extract(row):
            targets = {t["id"]: row["targets"][t["id"]]["shifts"][offset[t["ref"]]] for t in required}
            return {**row, "targets": targets}

        flags = set()
        new = extract(item)
        for prior in earlier:
            flags.update(decision.compare(guide, extract(prior), new)["reasons"])
        if not flags:
            valid += 1
        else:
            if first is None:
                first = {k: [i // 3 - 1, i % 3 - 1] for k, i in offset.items()}
            issues.update(flags)
    return dict(passes=valid, total=9 ** len(names), reasons=dict(issues), example_failure=first)


class Joint(unittest.TestCase):
    def test_matches_exhaustive(self):
        rng = random.Random(3689)
        for n in range(1, 5):
            for depth in (False, True):
                guide, base, parent, item = sample(n)
                if depth:
                    guide.depth = True
                    guide.depth_votes = {"k" + str(n - 1)}
                for target in item["targets"].values():
                    for d in target["shifts"]:
                        d.update(
                            contour_px=rng.uniform(2.3, 3.3),
                            center_px=rng.uniform(2.2, 3.3),
                            iou=rng.choice([0.86, 0.92, 0.91, 0.89]),
                        )
                        if rng.random() < 0.09:
                            d["status"] = "unmeasurable"
                with self.subTest(n=n, depth=depth):
                    self.assertEqual(
                        decision.stability(guide, [base, parent], item), brute(guide, [base, parent], item)
                    )

    def test_all_pass_no_report(self):
        guide, base, parent, item = sample(8)
        self.assertEqual(
            decision.stability(guide, [base, parent], item),
            dict(passes=43046721, total=43046721, reasons={}, example_failure=None),
        )

    def test_guard_at_eighth_angle(self):
        guide, base, parent, item = sample(8)
        item["targets"]["guard"]["shifts"][8]["center_px"] = 3.5
        check = decision.stability(guide, [base, parent], item)
        self.assertEqual(check["passes"], 8 * 9**7)
        self.assertEqual(check["reasons"], {"regression:guard": 9**7})
        self.assertEqual(check["example_failure"]["v7"], [1, 1])
        self.assertEqual(check["example_failure"]["v0"], [-1, -1])

    def test_only_final_joint_shift_fails(self):
        guide, base, _, item = sample(8)
        for t in item["targets"].values():
            t["shifts"][8]["contour_px"] = 2.99
        check = decision.stability(guide, [base], item)
        self.assertEqual(check["passes"], 9**8 - 1)
        self.assertEqual(check["reasons"], {"no_gain": 1})
        self.assertEqual(check["example_failure"], {f"v{i}": [1, 1] for i in range(8)})

    def test_visibility_blocks_all(self):
        guide, base, parent, item = sample(2)
        for ratio in (0.41, None):
            variant = deepcopy(item)
            if ratio is None:
                variant["visibility"] = []
            else:
                variant["visibility"][0]["ratio"] = ratio
            result = decision.stability(guide, [base, parent], variant)
            self.assertEqual(result, brute(guide, [base, parent], variant))
            self.assertFalse(result["passes"])

    def test_only_angled_masks_drive_depth(self):
        guide, base, parent, item = sample(2)
        guide.depth = True
        guide.depth_votes = {"k1"}
        item["targets"]["k1"] = deepcopy(parent["targets"]["k1"])
        check = decision.stability(guide, [base, parent], item)
        self.assertEqual(check["reasons"], {"no_gain": 81})
        item["targets"]["k1"]["shifts"][0]["contour_px"] = 2.4
        self.assertEqual(decision.stability(guide, [base, parent], item)["passes"], 9)

    def test_invalid_view_count(self):
        guide, base, _, item = sample(9)
        with self.assertRaises(ValueError):
            decision.stability(guide, [base], item)


if __name__ == "__main__":
    unittest.main()
