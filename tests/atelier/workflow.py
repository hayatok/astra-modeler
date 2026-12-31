# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise handoffs with small real image files, without Blender or a network."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from astra_modeler.atelier import edits
from astra_modeler.atelier.workflows import journal, methods, plan
from astra_modeler.spec import read

EXAMPLE = ROOT / "examples/v17"
IMG = ROOT / "results/v17/nao-base.png"


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "production"

    def start(self, **kwargs):
        return journal.start(self.folder, goal="横顔を合わせる", keep="眉の余白", **kwargs)

    def record(self, step, choice="accept", **kwargs):
        return journal.record(self.folder, step=step, choice=choice, note="実画像の所見", **kwargs)

    def test_route_and_holdout(self):
        status = self.start(plan=EXAMPLE / "face-plan.json", reference=IMG)
        self.assertEqual(status["step"], "face")
        self.assertRaises(ValueError, self.record, "face")
        self.assertRaises(ValueError, self.record, "face", "fringe", revision=2)
        status = self.record("face", "fringe", revision=0, method="occlusion")
        self.assertEqual(status["queue"], ["hair", "face", "impression"])
        self.assertRaises(ValueError, self.record, "face", evidence=[IMG])
        self.record("hair", "reference")
        self.assertRaises(ValueError, journal.active, self.folder)
        self.assertRaises(ValueError, self.record, "hair", "supplied")
        status = self.record("hair", "supplied", evidence=[IMG])
        self.assertEqual(len(status["references"]), 1)
        self.assertRaises(ValueError, self.record, "hair")
        self.record("hair", change="主束の向き", evidence=[IMG])
        status = self.record("face", change="口元", evidence=[IMG])
        self.assertEqual(status["queue"], ["hair", "impression"])
        self.record("hair", evidence=[IMG])
        self.assertRaises(ValueError, self.record, "impression", evidence=[IMG], seen=["front"])
        status = self.record("impression", evidence=[IMG], seen=["reverse"])
        self.assertEqual(status["status"], "complete")
        self.assertRaises(ValueError, journal.active, self.folder)

    def test_data_only(self):
        self.start(focus=["clothing"])
        card = read(EXAMPLE / "pleats.json")
        self.assertRaises(ValueError, methods.method, dict(card, command="unused"))
        self.assertRaises(ValueError, methods.method, dict(card, source="javascript:alert(1)"))
        self.assertRaises(ValueError, methods.method, dict(card, study="external"))
        self.assertRaises(ValueError, methods.method, dict(card, route="fringe"))
        probe = self.folder / "card.json"
        probe.write_text(json.dumps(dict(card, title="</script><script>danger()</script>")))
        result = journal.add(self.folder, probe)
        self.assertEqual(result["methods"][-1]["id"], card["id"])
        self.assertNotIn("<script>danger", (self.folder / "index.html").read_text())
        self.assertRaises(ValueError, journal.add, self.folder, probe)
        self.assertEqual(journal.status(self.folder)["revision"], 1)

    def test_review_and_export(self):
        path = self.folder.parent / "plan.json"
        path.write_text(
            json.dumps(dict(format="astra-plan-1", stages=["impression", "delivery"], holdout="high"))
        )
        self.start(plan=path)
        self.record("impression", evidence=[IMG], seen=["high"])
        self.assertRaises(ValueError, self.record, "delivery", evidence=[IMG])
        review = self.folder.parent / "audit"
        review.mkdir()
        info = dict(
            format="astra-atelier-review-1",
            status=dict(technical="passed", error_count=0, review_count=0),
            integrity=dict(passed=True),
            name="example",
        )
        (review / "handoff.json").write_text(json.dumps(info))
        self.assertRaises(ValueError, self.record, "delivery", review=review)
        self.record("delivery", evidence=[IMG], review=review)
        board = self.folder.parent / "proof.html"
        journal.status(self.folder, html=board)
        self.assertIn("data:image/png;base64,", board.read_text())
        self.assertRaises(FileExistsError, journal.status, self.folder, html=board)
        (self.folder / "000001" / "provided-1.png").write_bytes(b"changed")
        self.assertRaises(ValueError, journal.status, self.folder, html=self.folder.parent / "new.html")

    def test_plans_and_adjustments(self):
        self.assertRaises(ValueError, plan.settings, plan.make_plan(), "face", views=["reverse"])
        self.assertRaises(ValueError, plan.settings, plan.make_plan(), "hair", test="strand")
        self.assertRaises(ValueError, plan.make_plan, ["face", "face"])
        self.assertRaises(ValueError, plan.make_plan, ["missing"])
        adjustment = read(EXAMPLE / "mio-fringe.json")
        edits.scoped(adjustment, "hair")
        self.assertRaises(ValueError, edits.scoped, adjustment, "layers")
        self.assertRaises(ValueError, edits.joint, dict(region="shoulder", strength=1.1))
        edits.scoped(read(EXAMPLE / "nao-shoulder.json"), "joints")
        for profile in ([[0, 1, 1], [0, 2, 1], [1, 1, 1]], [[0, 1, 1], [1, 20, 1]], [[0, 0, 0], [1, 1, 1]]):
            rule = dict(adjustment["hair"][0], profile=profile)
            self.assertRaises(ValueError, edits.hair, rule)


if __name__ == "__main__":
    unittest.main()
