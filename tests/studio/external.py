# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline unit tests for agent-only commands. No Blender, network or real credentials."""

import copy
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("ASTRA_TEST_ROOT", str(ROOT)))
from astra_modeler.spec import digest, fingerprint, read
from astra_modeler.studio import detail, judge, options, preference, refine, rubric, transport
from astra_modeler.studio.records import Study, write


def png(seed):
    data = b"".join(b"\0" + (bytes([seed, i, 220, 255]) * 128) for i in range(128))
    return (
        b"\x89PNG\r\n\x1a\n"
        + detail.chunk(b"IHDR", struct.pack(">II5B", 128, 128, 8, 6, 0, 0, 0))
        + detail.chunk(b"tEXt", b"name\0private")
        + detail.chunk(b"IDAT", zlib.compress(data))
        + detail.chunk(b"IEND", b"")
    )


def study(folder, part="eyes", same=False, failed=False, row=None, direction=1, seed=1, shots=None):
    row = row or dict(name="Test", part="figure", face={})
    shots = shots or list(rubric.GUARDS.get(part, ("front", "left", "right", "full")))
    results = []
    for i, item in enumerate(options.choices(row, part, directions=[direction])):
        key = item["id"]
        path = folder / key
        path.mkdir(parents=True)
        passed = not (failed and i)
        write(path / "recipe.json", {"character": [item["row"]]})
        write(path / "project.json", dict(subject="Test"))
        write(
            path / "inspection.json",
            dict(
                checks=dict(ok="pass" if passed else "fail"),
                visibility=[
                    dict(yaw=y, side=s, bare=128, ratio=0.80) for y in (-45, 0, 45) for s in ("L", "R")
                ],
            ),
        )
        hashes = {k: digest(path / (k + ".json")) for k in ("recipe", "project", "inspection")}
        frames = {}
        for shot in shots:
            file = path / (shot + ".png")
            file.write_bytes(png(seed if same else seed + i))
            frames[shot] = dict(sha256=digest(file), camera=dict(shot=shot))
        results.append(
            dict(
                id=key,
                files=hashes,
                frames=frames,
                correction=None,
                passed=passed,
                patch=item["patch"],
                recipe_id=fingerprint(item["row"]),
                direction=item["direction"],
            )
        )
    data = dict(
        format="astra-studio-1",
        part=part,
        source=fingerprint(row),
        strength=1,
        size=128,
        samples=1,
        views=shots,
        candidates=results,
        preset=True,
    )
    data["id"] = fingerprint(data)
    write(folder / "studio.json", data)
    return Study(folder)


class Mock:
    def __init__(self, *args):
        self.bodies = []
        self.calls = 0

    def __call__(self, body):
        self.calls += 1
        payload = json.loads(body)
        self.bodies.append(payload)
        result = []
        for question in payload["questions"]:
            name = question["name"]
            kind = question["type"]
            if kind == "choice":
                pick = "B" if self.calls % 2 else "A"
                row = dict(
                    choice=pick,
                    confidence=0.96,
                    probabilities=[
                        dict(value=v, probability=0.97 if v == pick else 0.01)
                        for v in ("A", "B", "tie", "uncertain")
                    ],
                )
            elif kind == "score":
                row = dict(
                    score=3.0,
                    confidence=1.0,
                    probabilities=[dict(value=i, probability=float(i == 3)) for i in range(5)],
                )
            else:
                row = dict(probability=0.03)
            result.append(dict(type=kind, name=name, **row))
        return dict(
            answers=result[::-1],
            model=transport.MODEL,
            usage=dict(
                input_tokens=500, input_tokens_details=dict(cached_tokens=80, cache_write_tokens=30)
            ),
        )


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.out = self.folder / "out"
        self.study = study(self.folder / "study")
        self.client = Mock()

    def test_no_network(self):
        with patch.object(transport, "Client", side_effect=AssertionError("No network")):
            r = judge.evaluate(self.study, self.out, originals=[png(8)])
            self.assertEqual(r["planned_calls"], 4)
            self.assertEqual(r["calls"], 0)
            with self.assertRaises(ValueError):
                judge.evaluate(self.study, self.folder / "other", live=True, max_calls=1)
            with self.assertRaises(ValueError):
                judge.evaluate(self.study, self.folder / "other", live=True, expect=r["plan_id"])
            with self.assertRaises(ValueError):
                judge.evaluate(self.study, self.out, live=True)
            self.assertFalse((self.out / "evaluation.json").exists())
        self.assertNotIn("private", (self.out / "plan.json").read_text())

    def test_skip(self):
        for option, reason in [("same", "same_images"), ("failed", "checks_failed")]:
            s = study(self.folder / option, **{option: True})
            r = judge.evaluate(s, self.folder / (option + "-out"), live=True, client=self.client)
            self.assertEqual(r["skip"]["plus"], reason)
            self.assertEqual(r["usage"]["calls"], 0)
            self.assertFalse(self.client.bodies)

    def test_mock(self):
        s = judge.evaluate(self.study, self.out, originals=[png(88)], live=True, client=self.client)
        self.assertEqual(
            s["usage"], dict(calls=4, input_tokens=2000, cached_tokens=320, cache_write_tokens=120)
        )
        self.assertTrue(s["results"]["plus"]["adopt"])
        self.assertEqual(s["results"]["plus"]["votes"]["appeal"], "alternative")
        self.assertEqual(s["results"]["plus"]["scores"]["charm"], {"base": 3.0, "plus": 3.0})
        ref = transport.image(png(88))["image_url"]
        for i, body in enumerate(self.client.bodies):
            message = json.dumps(body)
            self.assertNotIn("private", message)
            self.assertNotIn("plus", message)
            self.assertEqual(ref in message, i >= 2)
        self.assertNotIn("data:image", (self.out / "evaluation.json").read_text())
        calls = [read(f) for f in sorted(self.out.glob("call-*.json"))]

        def blocked(data):
            return judge.summarize(self.study, "plus", self.study.views, data)["blocked"]

        self.assertFalse(blocked(calls))
        tmp = copy.deepcopy(calls)
        tmp[0]["answers"]["appeal"] = tmp[1]["answers"]["appeal"]
        self.assertIn("appeal_order_sensitive", blocked(tmp))
        tmp = copy.deepcopy(calls)
        tmp[0]["answers"]["A_eye"] = {"refused": True}
        self.assertIn("refusal", blocked(tmp))
        tmp = copy.deepcopy(calls)
        tmp[0]["answers"]["B_finish"]["score"] = 1
        self.assertIn("finish_regressed", blocked(tmp))
        self.assertIn("no_original_art", blocked(calls[:2]))
        self.study.checks["plus"]["visibility"][0]["ratio"] = 0.3
        self.assertIn("lost_eye_visibility", blocked(calls))

    def test_crop(self):
        result = judge.evaluate(
            self.study,
            self.out,
            detail_args=["front", "0", "10", "90", "90"],
            live=True,
            client=self.client,
        )
        self.assertEqual(result["usage"]["calls"], 2)
        self.assertEqual(result["results"]["plus"]["blocked"], ["detail_only"])
        self.assertFalse(result["results"]["plus"]["adopt"])
        self.assertEqual((self.out / "plus.png").read_bytes(), detail.crop(png(2), [0, 10, 90, 90]))
        for box in ([0, -2, 90, 90], [89, 3, 50, 50], [0, 0, 10, 20]):
            with self.assertRaises(ValueError):
                detail.crop(png(2), box)
        self.assertNotIn(b"private", transport.clean(png(1)))
        for kind in range(5):
            target = bytearray([1, 2, 3, 4, 5, 6, 7, 8])
            above = bytearray([7, 9, 18, 23, 35, 45, 57, 66])
            filtered = bytearray()
            for i, x in enumerate(target):
                left = target[i - 4] if i >= 4 else 0
                diag = above[i - 4] if i >= 4 else 0
                up = above[i]
                nearest = min([left, up, diag], key=lambda p: abs(p - (left + up - diag)))
                filtered.append((x - [0, left, up, (left + up) // 2, nearest][kind]) % 256)
            detail.unfilter(kind, filtered, above)
            self.assertEqual(filtered, target)

    def test_integrity(self):
        path = self.study.folder / "plus" / "recipe.json"
        path.write_text("{}")
        with self.assertRaises(ValueError):
            Study(self.study.folder)
        file = self.study.folder / "base" / "front.png"
        file.unlink()
        file.symlink_to(file.with_name("left.png"))
        with self.assertRaises(ValueError):
            self.study.image("base", "front")

    def test_security(self):
        data = self.folder / "fixture"
        data.write_text("ignored=1\nOPENAI_API_KEY='test_token_only'\n", encoding="utf-8")
        self.assertEqual(transport.secret(data), "test_token_only")
        data.write_text("OPENAI_API_KEY=bad\nOPENAI_API_KEY=other\n")
        with self.assertRaises(ValueError):
            transport.secret(data)
        with self.assertRaises(ValueError):
            transport.StopRedirect().redirect_request(None)
        with self.assertRaises(ValueError):
            transport.clean(png(1)[:-6] + b"broken")

    def test_high_and_horizontal_occlusions_stay_separate(self):
        checks = self.study.checks
        for key in ("base", "plus"):
            checks[key]["visibility"].append(dict(yaw=45, pitch=35, side="R", bare=100, ratio=0.88))
        self.assertEqual(judge.blockers(self.study, "plus", self.study.views), [])
        levels = checks["plus"]["visibility"]
        for index in [-2, -1]:
            with self.subTest(index=index):
                levels[index]["ratio"] = 0.21
                self.assertIn("lost_eye_visibility", judge.blockers(self.study, "plus", self.study.views))
                levels[index]["ratio"] = 0.88
        levels.pop()
        self.assertIn("incomplete_visibility", judge.blockers(self.study, "plus", self.study.views))

    def test_reversed_ballot_and_holdout(self):
        ballot = dict(format="astra-ballot-1", study=self.study.id, a="plus", b="base", choice="A")
        self.assertEqual(preference.vote(self.study, ballot), ("plus", "alternative"))
        with self.assertRaises(ValueError):
            preference.vote(self.study, {**ballot, "study": "old"})
        report = judge.evaluate(self.study, self.out, live=True, client=self.client, originals=[png(3)])
        p = preference.record(
            self.study, self.folder / "rated", ballot=ballot, holdout=True, evaluation=report["evaluation"]
        )
        self.assertEqual(p["selected"], "base")
        self.assertEqual(p["agreement"]["decisive_only"]["fraction"], 1)
        self.assertEqual(p["preference"]["direction"], 0)
        events = preference.read_profile(p["profile"])
        self.assertEqual(len(events), 1)
        summary = preference.summary(events)
        self.assertEqual(summary["held_out"], 1)
        self.assertEqual(summary["parts"]["eyes"]["direction"], 0)
        self.assertEqual(summary["agreement"], p["agreement"])
        with self.assertRaises(ValueError):
            preference.record(
                self.study, self.folder / "twice", key="plus", selection="alternative", profile=p["profile"]
            )
        for k in ("uncertain", "tie"):
            result = preference.record(self.study, self.folder / k, ballot={**ballot, "choice": k})
            self.assertEqual(result["selected"], "base")
            self.assertIsNone(result["agreement"]["including_ties"]["fraction"])
            self.assertEqual(result["preference"]["direction"], 0)

    def test_local_learning(self):
        profile = None
        for i in range(2):
            s = study(
                self.folder / f"study{i}", row=dict(name="X", part="head", face=dict(iris=0.95 + 0.015 * i))
            )
            p = preference.record(
                s, self.folder / f"r{i}", key="plus", selection="alternative", profile=profile
            )
            self.assertEqual(p["selected"], "plus")
            self.assertEqual(p["preference"]["direction"], i)
            profile = p["profile"]
        events = preference.read_profile(profile)
        self.assertEqual(preference.preference(events, "hair")["direction"], 0)
        self.assertEqual(preference.preference(events, "eyes")["direction"], 1)
        modified = read(profile)
        modified["events"][0]["human"] = "original"
        file = self.folder / "tampered.json"
        write(file, modified)
        with self.assertRaises(ValueError):
            preference.read_profile(file)

    def loop_args(self):
        pic = self.folder / "drawing.png"
        pic.write_bytes(png(55))
        return SimpleNamespace(
            recipe=self.study.folder / "base" / "recipe.json",
            profile=None,
            parts=["eyes", "face"],
            strength=1.0,
            rounds=1,
            size=128,
            samples=1,
            max_calls=16,
            threshold=0.55,
            first_plan=None,
            direction="plus",
            reference=[pic],
            live=True,
            env_file=None,
            output=self.out,
            save=None,
        )

    def fake_run(self, cmd):
        def param(k):
            return cmd[cmd.index(k) + 1]

        row = read(param("--recipe"))["character"][0]
        views = cmd[cmd.index("--views") + 1 : cmd.index("--size")]
        study(param("-o"), part=param("--part"), row=row, shots=views)

    def test_refine_advance(self):
        args = self.loop_args()
        with (
            patch.object(refine, "invoke", side_effect=self.fake_run),
            patch.object(transport, "Client", return_value=self.client),
        ):
            result = refine.run(args)
        self.assertEqual(result["usage"]["calls"], 16)
        self.assertEqual(result["usage"]["input_tokens"], 8000)
        self.assertEqual(len(result["champions"]), 2)
        self.assertTrue(all(s["action"] == "accept" for s in result["steps"]))
        self.assertNotEqual(result["final"], result["initial"])
        selected = read(result["recipe"])["character"][0]
        self.assertIn("iris", selected["face"])
        self.assertIn("smile", selected["face"])
        self.assertNotIn("high_r", read(self.out / "01-eyes/review/plan.json")["views"])
        self.assertIn("high_r", read(self.out / "01-eyes/guard/plan.json")["views"])

    def test_refine_rollback(self):
        args = self.loop_args()
        args.parts = ["face"]

        class Contrary(Mock):
            def __call__(self, body):
                resp = super().__call__(body)
                if self.calls > 4:
                    for r in resp["answers"]:
                        if r["type"] == "choice":
                            r["choice"] = "A" if r["choice"] == "B" else "B"
                            r["probabilities"] = [
                                dict(
                                    value=p["value"],
                                    probability=0.97 if p["value"] == r["choice"] else 0.01,
                                )
                                for p in r["probabilities"]
                            ]
                return resp

        with (
            patch.object(refine, "invoke", side_effect=self.fake_run),
            patch.object(transport, "Client", Contrary),
        ):
            result = refine.run(args)
        self.assertEqual(result["initial"], result["final"])
        self.assertEqual(result["steps"][0]["action"], "rollback")
        self.assertEqual(result["usage"]["calls"], 8)

    def test_refine_dry_and_cap(self):
        args = self.loop_args()
        args.max_calls = 1
        with (
            patch.object(refine, "invoke", side_effect=self.fake_run),
            patch.object(transport, "Client", side_effect=AssertionError("No network")),
        ):
            with self.assertRaises(ValueError):
                refine.run(args)
            self.assertFalse(self.out.exists())
            args.live = False
            result = refine.run(args)
        self.assertEqual(result["initial"], result["final"])
        self.assertEqual(result["usage"]["calls"], 0)

    def test_malformed(self):
        body, qs = rubric.request(self.study, ["base", "plus"], self.study.views, [])
        result = self.client(body)
        result["answers"][-1]["probabilities"][0]["probability"] = float("nan")
        with self.assertRaises(ValueError):
            transport.parse(result, qs)
        result = self.client(body)
        result["answers"][0] = result["answers"][1]
        with self.assertRaises(ValueError):
            transport.parse(result, qs)
        result = self.client(body)
        result["answers"].pop()
        with self.assertRaises(ValueError):
            transport.parse(result, qs)


if __name__ == "__main__":
    unittest.main()
