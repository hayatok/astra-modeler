# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline contracts for movable controls, publishing and finished-stage comparisons."""

import os
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.fit import outcome, scope, watch
from astra_modeler.fit.task import Task, atomic, write_progress
from astra_modeler.spec import fingerprint


class Controls(unittest.TestCase):
    def setUp(self):
        self.config = dict(format="astra-fit-1", part="hair", locks=["Wispy", "Crest"])

    def test_identity_and_canonical_order(self):
        guide = SimpleNamespace(config=self.config, stamp=fingerprint(self.config))
        self.assertIs(scope.configure(guide, ["Crest"]), guide)
        self.assertEqual(guide.locks, ["Crest"])
        self.assertEqual(guide.stamp, fingerprint(guide.config))
        self.assertEqual(guide.config["locks"], ["Wispy", "Crest"])
        self.assertEqual(scope.subset(self.config, ["Crest", "Wispy"]), ["Wispy", "Crest"])

    def test_default_scope(self):
        self.config.pop("locks")
        self.assertEqual(scope.permitted(self.config), ["Crest", "Parting", "Wispy"])
        with self.assertRaises(ValueError):
            scope.permitted(dict(self.config, part="eyes"))

    def test_invalid_selection(self):
        for keys in ([], ["Parting"], ["Crest", "Crest"], ["Crest", "LeftArc"], "Crest", [None]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                scope.subset(self.config, keys)

    def test_scope_applies_to_explicit_plans(self):
        ok = {"hair": {"locks": {"Wispy": {"tip": [0, 0, 0.01]}}}}
        self.assertIsNone(scope.validate_patch(ok, ["Wispy"]))
        for choice in (
            dict(ok, face={"spacing": 1}),
            {"hair": dict(ok["hair"], width=1.05)},
            {"hair": {"locks": {"Crest": {"width": 0.75}}}},
            {"hair": {"locks": {}}},
        ):
            with self.assertRaises(ValueError):
                scope.validate_patch(choice, ["Wispy"])


class Finish(unittest.TestCase):
    def setUp(self):
        self.limits = dict(slack_px=0.3, iou_loss=0.01, visibility_loss=0.03)
        self.targets = [dict(id="a", ref="front", role="fit", goal="contour", tolerance=2)]
        self.current = dict(
            render_differences=[],
            style="cel",
            pose="neutral",
            rigs=[dict(Head="Neck")],
            frame=1,
            subframe=0.0,
            layer="Main",
            source_transform="identity",
            ink=dict(count=1, widths=[0.1]),
        )

    @staticmethod
    def stats(distance, overlap=0.8, f=0.75, visible=100):
        return {
            "a": dict(
                status="measured",
                issues=[],
                iou=overlap,
                f1=f,
                center_px=1,
                contour_px=distance,
                p95_px=distance * 2,
                model_pixels=120,
                iris_visibility=dict(ratio=visible / 100, visible=visible),
            )
        }

    def test_direction_and_ink(self):
        changes = outcome.evaluate(
            self.targets,
            self.limits,
            self.stats(3),
            self.stats(4),
            self.stats(3),
            original=self.stats(5),
            previous=self.stats(2),
        )["a"]
        self.assertEqual(changes["before_gain"]["contour_px"], 2)
        self.assertEqual(changes["after_gain"]["contour_px"], -2)
        self.assertEqual(changes["ink_effect"]["contour_px"], -1)
        self.assertIn("reversed_contour_px", changes["issues"])
        self.assertIn("distance_regression", changes["issues"])

    def test_disagree_and_visibility(self):
        x = outcome.evaluate(self.targets, self.limits, self.stats(3), self.stats(2, 0.69, 0.5, 0), None)[
            "a"
        ]
        self.assertTrue(
            {
                "distance_iou_disagree",
                "distance_f1_disagree",
                "overlap_regression",
                "iris_hidden",
                "iris_loss",
            }.issubset(x["issues"])
        )
        self.assertEqual(x["ink_effect"], {})

    def test_unmeasurable_is_not_a_gain(self):
        empty = self.stats(0)
        empty["a"]["status"] = "unmeasurable"
        x = outcome.evaluate(self.targets, self.limits, self.stats(1), empty, None)["a"]
        self.assertFalse(x["after_gain"])
        self.assertIn("unmeasurable", x["issues"])

    def test_context_and_rig(self):
        self.assertFalse(
            outcome.context_flags(self.current, deepcopy(self.current), self.current["rigs"][0])
        )
        before = deepcopy(self.current)
        before.update(
            frame=2,
            subframe=0.5,
            layer="Other",
            style="ink",
            pose="blink",
            source_transform="moved",
            rigs=[],
            render_differences=["light"],
        )
        before["ink"]["count"] = 0
        flags = outcome.context_flags(self.current, before, dict(Head="Root"))
        self.assertEqual(
            set(flags),
            {
                "frame_changed",
                "subframe_changed",
                "layer_changed",
                "style_changed",
                "pose_changed",
                "source_transform_changed",
                "rigs_changed",
                "ink_changed",
                "rig_plan_mismatch",
                "baseline_viewport_render_differ",
            },
        )

    def test_advisory_never_changes_required_status(self):
        result = outcome.outcome(
            dict(
                context_warnings=[], targets={"advice": dict(role="report", issues=["overlap_regression"])}
            )
        )
        self.assertEqual(result["status"], "clear")
        self.assertTrue(result["advisory"])
        self.assertEqual(result["id"], fingerprint({k: v for k, v in result.items() if k != "id"}))


class AngleReview(unittest.TestCase):
    def sample(self, ratio, *, side="L", yaw=42, bare=100):
        return dict(yaw=yaw, pitch=22, side=side, bare=bare, ratio=ratio)

    def test_angles_never_compare_different_sides_or_views(self):
        result = outcome.compare_angles(
            [self.sample(0.3)],
            [self.sample(1, yaw=-42)],
            [self.sample(0.9, side="R")],
            0.05,
        )
        self.assertEqual(result[0]["issues"], [])
        self.assertIsNone(result[0]["before"])
        self.assertIsNone(result[0]["without_ink"])

    def test_angle_loss_is_advisory(self):
        values = outcome.compare_angles([self.sample(0)], [self.sample(0.9)], [self.sample(0.95)], 0.05)
        self.assertEqual(values[0]["issues"], ["iris_loss", "ink_loss", "iris_hidden"])
        report = outcome.outcome(dict(context_warnings=[], targets={}, angles=values))
        self.assertEqual(report["status"], "clear")
        self.assertEqual(len(report["advisory"]), 3)

    def test_insufficient_pixels_and_threshold(self):
        result = outcome.compare_angles(
            [self.sample(0.2, bare=23), self.sample(0.9, side="R")],
            [self.sample(0.9), self.sample(0.95, side="R")],
            [self.sample(0.9), self.sample(1, side="R", bare=23)],
            0.05,
        )
        self.assertEqual(result[0]["issues"], ["too_small"])
        self.assertIsNone(result[0]["ratio"])
        self.assertIsNone(result[1]["before"])
        self.assertEqual(result[1]["issues"], [])


class Dependencies(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "guides").mkdir()
        self.guide = self.root / "guides/fit.json"
        self.project = self.root / "project.json"
        for name in ("drawing.png", "ignore.png", "guides/foreground.png", "unused.png"):
            (self.root / name).write_bytes(b"original")
        atomic(
            self.project,
            dict(
                references=[
                    dict(id="a", image="drawing.png", mask="ignore.png"),
                    dict(id="b", image="unused.png"),
                ]
            ),
        )
        atomic(self.guide, dict(targets=[dict(ref="a", source=dict(mask="foreground.png"))]))

    def test_guide_dependencies_include_local_masks_and_optional_files(self):
        expected = ["project.json", "guides/fit.json", "drawing.png", "ignore.png", "guides/foreground.png"]
        optional = {}
        for key in ("corrections", "plan", "lock"):
            optional[key] = self.root / (key + ".json")
            atomic(optional[key], {})
        paths = watch.sources(self.project, guide=self.guide, **optional)
        # An OS may expose the temp root as /var or a Windows 8.3 alias.
        # Project.asset resolves its inputs, while explicit plan paths retain that alias.
        files = {self.root / n for n in expected} | set(optional.values())
        self.assertEqual(len(paths), len(files))
        self.assertEqual({p.resolve(strict=True) for p in paths}, {p.resolve(strict=True) for p in files})
        inputs = watch.Inputs(paths)
        (self.root / "unused.png").unlink()
        self.assertFalse(inputs.difference(verify=True))
        optional["plan"].unlink()
        self.assertEqual(inputs.difference(), "plan.json")

    def test_same_path_different_image_during_job(self):
        inputs = watch.Inputs(watch.sources(self.project, refs=["a"]))
        data = self.root / "drawing.png"
        other = data.with_suffix(".new")
        other.write_bytes(b"modified")
        os.replace(other, data)
        self.assertEqual(inputs.difference(), "drawing.png")

    def test_content_rechecked_even_with_unchanged_file_properties(self):
        with patch.object(watch, "_stat", return_value=(1, 2, 3, 4, 5)):
            inputs = watch.Inputs([self.project])
            atomic(self.project, dict(references=[]))
            self.assertEqual(inputs.difference(), "")
            self.assertEqual(inputs.difference(verify=True), "project.json")

    def test_snapshot_rejects_race(self):
        with (
            patch.object(watch, "_stat", side_effect=[1, 2]),
            self.assertRaisesRegex(ValueError, "Input changed"),
        ):
            watch.Inputs([self.project])


class Publish(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "results"
        self.task = Task(self.folder)
        self.addCleanup(self.task.close)
        self.task.process = Mock()
        self.task.process.poll.return_value = 0
        self.task.signal_tree = Mock()
        self.result = self.task.root / "result"
        self.result.mkdir()
        atomic(self.result / "index.json", dict(status="ready"))

    def test_only_complete_result(self):
        with self.assertRaises(ValueError):
            self.task.publish()
        atomic(self.task.root / "done.json", dict(id="ok"))
        self.assertEqual(self.task.poll(), dict(id="ok"))
        self.task.publish()
        self.task.close()
        self.assertFalse(self.task.root.exists())
        self.assertTrue((self.folder / "index.json").is_file())

    def test_cancel_wins_over_done(self):
        atomic(self.task.root / "done.json", dict(id="ok"))
        self.task.cancel()
        self.task.cancel()
        self.assertEqual(self.task.poll(), dict(cancelled=True))
        with self.assertRaises(ValueError):
            self.task.publish()
        self.assertFalse(self.folder.exists())

    def test_no_overwrite(self):
        atomic(self.task.root / "done.json", dict(id="ok"))
        self.folder.mkdir()
        with self.assertRaises(FileExistsError):
            self.task.publish()
        self.assertFalse(os.listdir(self.folder))
        with self.assertRaises(FileExistsError):
            Task(self.folder)

    def test_failure_keeps_prior_results(self):
        self.task.process.poll.return_value = 1
        atomic(self.task.root / "failure.json", dict(message="Failed to read guide"))
        with self.assertRaisesRegex(RuntimeError, "read guide"):
            self.task.poll()
        self.task.close()
        self.assertFalse(self.folder.exists() or self.task.root.exists())

    def test_cancel_waits_for_tree_helper_without_blocking(self):
        self.task.process.poll.return_value = None
        self.task.cancel()
        helper = self.task._terminator = Mock()
        helper.poll.return_value = None
        self.assertIsNone(self.task.poll())
        self.task.process.poll.return_value = 0
        self.assertIsNone(self.task.poll())
        helper.wait.assert_not_called()
        helper.poll.return_value = 0
        self.assertEqual(self.task.poll(), dict(cancelled=True))
        helper.wait.assert_not_called()

    def test_cancel_bounds_wait_for_stuck_helper(self):
        self.task.cancel()
        helper = self.task._terminator = Mock()
        helper.poll.return_value = None
        self.task.stopping -= 10
        self.assertEqual(self.task.poll(), dict(cancelled=True))
        helper.kill.assert_called_once()

    def test_progress_concurrent_reader(self):
        path = self.task.root / "progress.json"
        write_progress(self.task.root, 0.1, "start")
        with path.open("rb") as held:
            # On Windows the reader may prevent replacement. Its own snapshot must survive.
            write_progress(self.task.root, 0.3, "step")
            self.assertIn(b'"start"', held.read())
        write_progress(self.task.root, 0.6, "resume")
        self.task._update()
        self.assertEqual((self.task.fraction, self.task.label), (0.6, "resume"))
        self.assertFalse(path.with_suffix(".new").exists())

    def test_progress_transient_lock(self):
        error = PermissionError("reader holds progress.json")
        error.winerror = 5
        replace = os.replace
        attempts = 0

        def locked_once(source, target):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise error
            return replace(source, target)

        with patch("os.replace", side_effect=locked_once), patch("time.sleep") as wait:
            write_progress(self.task.root, 0.5, "measuring")
        self.assertEqual(attempts, 2)
        wait.assert_called_once()
        self.task._update()
        self.assertEqual((self.task.fraction, self.task.label), (0.5, "measuring"))

    def test_progress_persistent_lock_cannot_block_completion(self):
        write_progress(self.task.root, 0.2, "ready")
        for code in (5, 32, 33):
            error = PermissionError("sharing violation")
            error.winerror = code
            with patch("os.replace", side_effect=error) as move, patch("time.sleep") as wait:
                write_progress(self.task.root, 0.9, "busy")
                self.assertEqual(move.call_count, 3)
                self.assertEqual(wait.call_count, 2)
            self.task._update()
            self.assertEqual((self.task.fraction, self.task.label), (0.2, "ready"))
        atomic(self.task.root / "done.json", dict(id="ok"))
        self.assertEqual(self.task.poll(), dict(id="ok"))
        self.task.publish()
        self.assertEqual({p.name for p in self.folder.iterdir()}, {"index.json"})

    def test_progress_does_not_hide_other_errors(self):
        for code in (None, 112):
            error = OSError("storage error")
            error.winerror = code
            with patch("os.replace", side_effect=error), self.assertRaises(OSError):
                write_progress(self.task.root, 0.1, "start")
        error = PermissionError("denied")
        error.winerror = 5
        for name in ("request.json", "done.json", "failure.json"):
            with patch("os.replace", side_effect=error), self.assertRaises(PermissionError):
                atomic(self.task.root / name, dict(id="required"))
            self.assertFalse((self.task.root / name).exists())
        with self.assertRaises(ValueError):
            self.task.publish()

    def test_progress_monotonic(self):
        self.task.process.poll.return_value = None
        for progress in (0.45, 0.2):
            atomic(self.task.root / "progress.json", dict(fraction=progress, label="working"))
            self.assertIsNone(self.task.poll())
            self.assertEqual(self.task.fraction, 0.45)
        self.task.process.poll.return_value = 0


if __name__ == "__main__":
    unittest.main(verbosity=2)
