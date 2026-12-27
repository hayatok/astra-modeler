# SPDX-License-Identifier: GPL-3.0-or-later
"""Assert that Blender and the skill contain only reviewed runtime sources."""

import hashlib
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import package


class ProductionOnly(unittest.TestCase):
    def setUp(self):
        # Mutate only disposable copies. A failed build must not touch the last valid release.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.source = self.base / "addon"
        shutil.copytree(package.SOURCE, self.source, ignore=shutil.ignore_patterns("__pycache__"))
        self.manifest = self.source / package.MANIFEST
        self.patch = patch.object(package, "SOURCE", self.source)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_runtime_is_explicit_and_contains_no_example_data(self):
        required = {
            "LICENSE",
            "__init__.py",
            "fit/shape.py",
            "fit/depth.py",
            "fit/clearance.py",
            "fit/turn.py",
            "TURNAROUND-ja.md",
            "fit/service.py",
            "blender_manifest.toml",
        }
        allowed = package.runtime_files()
        self.assertTrue(required <= allowed)
        self.assertEqual(set(dict(package.sources(False))), allowed)
        self.assertFalse(any(Path(p).suffix in {".png", ".json", ".blend"} for p in allowed))
        for f in (
            "fit/author.html",
            "fit/viewer.html",
            "fit/turn.html",
            "character/board.html",
            "studio/viewer.html",
        ):
            self.assertIn(f, allowed)
        self.assertEqual(
            {n for n in allowed if n.endswith(".html")},
            set(
                [
                    "fit/author.html",
                    "fit/viewer.html",
                    "fit/turn.html",
                    "character/board.html",
                    "studio/viewer.html",
                ]
            ),
        )

    def test_new_payload_is_rejected_even_with_a_valid_suffix(self):
        target = self.base / "prior.zip"
        target.write_bytes(b"previous package")
        for name in (
            "mesh.blend",
            "demo/run.py",
            "photo.png",
            "controls.json",
            "fit/replay.py",
            "fixtures/results.md",
            "fit/notes.html",
            "weights.onnx",
            "model.pt",
            "archive.zip",
        ):
            with self.subTest(name=name):
                extra = self.source / name
                extra.parent.mkdir(exist_ok=True)
                extra.write_bytes(b"unreviewed")
                with self.assertRaisesRegex(ValueError, "Unexpected file"):
                    package.package(target)
                self.assertEqual(target.read_bytes(), b"previous package")
                extra.unlink()

    def test_missing_source_is_rejected(self):
        (self.source / "fit/guide.py").unlink()
        with self.assertRaisesRegex(ValueError, "Missing runtime files"):
            list(package.sources(False))

    def test_even_explicit_lists_cannot_contain_fixtures_or_binary_assets(self):
        text = self.manifest.read_text(encoding="utf-8")
        for entry in (
            "demo/a.py",
            "fixtures/a.md",
            "models/b.py",
            "seeds.json",
            "source.blend",
            "report.png",
            "x.bin",
            "../reference.py",
            "/tmp/a.py",
            "tests/reproduce.py",
        ):
            with self.subTest(entry=entry):
                self.manifest.write_text(
                    text[: text.index("[build]")] + f'[build]\npaths=["{entry}"]\n', encoding="utf-8"
                )
                with self.assertRaisesRegex(ValueError, "Invalid runtime source"):
                    package.runtime_files()

    def test_embedded_image_loses_admission(self):
        html = self.source / "fit/author.html"
        html.write_text('<img src="data:image/png;base64,' + "A" * 120 + '">', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "embedded asset"):
            list(package.sources(True))

    def test_archives_match_source_and_do_not_embed_test_inputs(self):
        fingerprints = {
            hashlib.sha256(f.read_bytes()).digest()
            for f in (ROOT / "examples/inputs").rglob("*")
            if f.is_file()
        }
        for archive in (package.EXT, package.SKILL):
            expected = dict(package.sources(archive == package.SKILL))
            package.check(archive, expected)
            with zipfile.ZipFile(archive) as z:
                self.assertEqual(sorted(z.namelist()), sorted(expected))
                for name in z.namelist():
                    data = z.read(name)
                    self.assertNotIn(hashlib.sha256(data).digest(), fingerprints, name)
                    text = data.decode("utf-8")
                    self.assertIsNone(
                        re.search(
                            r"(?i)\blyra\b|ライラ|(?:^|[^a-z])demo[/\\]|(?:^|[^a-z])examples/inputs|tests/(?:shape|turn)/|results/v[89]/|Try Lyra|Temporary demo",
                            text,
                        ),
                        name,
                    )


if __name__ == "__main__":
    unittest.main()
