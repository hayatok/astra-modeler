# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline release checks for the blank six-view drawing guide. No Blender dependencies."""

import base64
import hashlib
import io
import json
import re
import struct
import sys
import unittest
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import design
from package import SOURCE, VERSION


def decode(text):
    return base64.b64decode(text, validate=True)


class Drawing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = design.build().decode()
        cls.script = cls.html.split("<script>")[1].split("</script>")[0]
        cls.assets = json.loads(re.search(r"const assets=(.+);", cls.script)[1])

    def test_policy_and_assets(self):
        self.assertEqual(set(self.assets), {"head", "whole"})
        self.assertIn(VERSION, self.html)
        self.assertEqual(self.html.count("<script>"), 1)
        digest = design.encode(hashlib.sha256(self.script.encode()).digest())
        self.assertIn(f"script-src 'sha256-{digest}'", self.html)
        self.assertIn("default-src 'none'", self.html)
        for forbidden in (
            "http://",
            "https://",
            "fetch(",
            "XMLHttpRequest",
            "localStorage",
            "innerHTML",
            "__PROGRAM__",
            "__ASSETS__",
        ):
            self.assertNotIn(forbidden, self.html)
        for button in ("layout", "full", "review", "save", "copy"):
            self.assertIn(f'id="{button}"', self.html)
            self.assertIn(f'$("{button}").onclick', self.script)

    def test_review_downloads(self):
        before, after = (SOURCE / "fit/turn.html").read_text(encoding="utf-8").split("/*DATA*/")
        for region, entry in self.assets.items():
            self.assertEqual(set(entry), {"paper", "full", "review"})
            with zipfile.ZipFile(io.BytesIO(decode(entry["full"]))) as archive:
                expected = {"turnaround.json", "index.html", "layout.png", "prompt.txt", "prompt-ja.txt"}
                expected.update(name + ".png" for name, _ in design.DIRECTIONS)
                self.assertEqual(sorted(archive.namelist()), sorted(expected))
                self.assertIsNone(archive.testzip())
                self.assertEqual(archive.read("index.html"), decode(entry["review"]))
                report = archive.read("index.html").decode()
                self.assertTrue(report.startswith(before) and report.endswith(after))
                data = json.loads(report[len(before) : -len(after)])
                self.assertEqual(set(data), {"info", "prompt", "prompt_ja", "grid", "lines", "images"})
                self.assertEqual(data["info"], json.loads(archive.read("turnaround.json")))
                self.assertEqual(data["prompt"], archive.read("prompt.txt").decode())
                self.assertEqual(data["prompt_ja"], archive.read("prompt-ja.txt").decode())
                self.assertIn("横3列、縦2段", data["prompt_ja"])
                self.assertIn("6枚目　背面", data["prompt_ja"])
                self.assertIn("6. back", data["prompt"])
                self.assertEqual(data["info"]["region"], region)
                self.assertIsNone(data["info"]["source"])
                self.assertIsNone(data["lines"])
                self.assertEqual(archive.read("layout.png"), decode(entry["paper"]))
                self.assertEqual(data["grid"], "data:image/png;base64," + entry["paper"])
                for image, (key, _) in zip(data["images"], design.DIRECTIONS, strict=True):
                    self.assertEqual(
                        image, "data:image/png;base64," + design.encode(archive.read(key + ".png"))
                    )

    def test_only_construction_lines(self):
        # Every row of every PNG is part of the paper grid. No drawing or specimen.
        for region, entry in self.assets.items():
            base = design.PAPER / region
            info = json.loads((base / "turnaround.json").read_bytes())
            lines = info["frames"][0]["levels"]
            self.assertEqual(
                set(lines),
                {"eyes", "nose", "mouth", "chin"}
                if region == "head"
                else {"eyes", "shoulders", "hips", "knees", "ground"},
            )
            edge = bytes((230, 233, 237))
            white = bytes((255, 255, 255))
            col = edge + white * 511 + bytes((183, 203, 219)) + white * 510 + edge
            rows = [col] * 1024
            rows[0] = rows[-1] = edge * 1024
            for name, y in lines.items():
                fill = bytes((152, 186, 191) if name == "eyes" else (213, 226, 227))
                rows[int(y)] = edge + fill * 1022 + edge
            for file, nx, ny in (("front.png", 1, 1), ("layout.png", 3, 2)):
                content = (base / file).read_bytes()
                self.assertEqual(content[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", content[16:24]), (nx * 1024, ny * 1024))
                self.assertEqual(content[24:29], bytes((8, 2, 0, 0, 0)))
                self.assertEqual(content[37:41], b"IDAT")
                length = int.from_bytes(content[33:37], "big")
                self.assertEqual(content[45 + length :], b"\0\0\0\0IEND\xaeB\x60\x82")
                payload = zlib.decompress(content[41 : 41 + length])
                width = nx * 3072 + 1
                self.assertEqual(len(payload), width * len(rows) * ny)
                for y in range(1024 * ny):
                    self.assertEqual(payload[y * width : (y + 1) * width], b"\0" + rows[y % 1024] * nx)

    def test_reject_altered_sheet(self):
        base = design.PAPER / "head"
        info = json.loads((base / "turnaround.json").read_bytes())
        frame = (base / "front.png").read_bytes()
        paper = (base / "layout.png").read_bytes()
        for metadata, region, image, single in (
            ({**info, "source": "custom"}, "head", paper, frame),
            (info, "whole", paper, frame),
            (info, "head", frame, frame),
            (info, "head", paper, paper),
        ):
            with self.assertRaises(ValueError):
                design.validate(metadata, region, image, single)


if __name__ == "__main__":
    unittest.main()
