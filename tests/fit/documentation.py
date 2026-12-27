# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the public instructions against the CLI without launching Blender or any worker."""

import ast
import importlib.util
import json
import re
import shlex
import tomllib
import unittest
from html.parser import HTMLParser
from pathlib import Path
from string import Formatter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
ADDON = ROOT / "astra_modeler"
SPEC = importlib.util.spec_from_file_location("astra_cli", ADDON / "agent.py")
CLI = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CLI)
BOOKS = sorted(ADDON.glob("*.md"))
VERSION = tomllib.loads((ADDON / "blender_manifest.toml").read_text(encoding="utf-8"))["version"]
DOCS = ROOT / "docs/v9"
REPOSITORY = "https://github.com/hayatok/astra-modeler"


class StartGuide(HTMLParser):
    """Collect navigation, links and resource tags from the downloadable guide."""

    def __init__(self):
        super().__init__()
        self.sections = []
        self.contents = []
        self.links = []
        self.inside_nav = False
        self.external = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "nav":
            self.inside_nav = True
        if tag == "section":
            self.sections.append(attrs.get("id"))
        if tag in ("script", "img", "iframe", "object", "link", "embed", "video", "audio", "form"):
            self.external.append(tag)
        if tag == "a":
            link = attrs["href"]
            if self.inside_nav:
                self.contents.append(link)
            self.links.append(link)

    def handle_endtag(self, tag):
        if tag == "nav":
            self.inside_nav = False


def blocks(path):
    text = path.read_text(encoding="utf-8")
    return re.findall(r"^~~~(\w+)\n(.*?)^~~~\s*$", text, re.MULTILINE | re.DOTALL)


class Instructions(unittest.TestCase):
    def test_json_blocks(self):
        for book in BOOKS:
            for language, content in blocks(book):
                if language == "json":
                    with self.subTest(book=book.name):
                        self.assertIsInstance(json.loads(content), dict)

    def test_commands_parse_offline(self):
        paths = set()
        for book in BOOKS:
            for language, content in blocks(book):
                if language not in ("bash", "sh"):
                    continue
                for line in content.replace("\\\n", " ").splitlines():
                    if "agent.py" not in line or line.lstrip().startswith("#"):
                        continue
                    with self.subTest(book=book.name, example=line):
                        _, entry, *arguments = shlex.split(line)
                        self.assertEqual(entry, "agent.py")
                        command = CLI.arguments(arguments)
                        paths.add(command.command)
        self.assertTrue({"character", "fit", "fit-guide", "fit-recheck", "studio", "turnaround"} <= paths)

    def test_manual_links(self):
        for book in BOOKS:
            text = book.read_text(encoding="utf-8")
            with self.subTest(book=book.name):
                self.assertNotIn("\ufffd", text)
                self.assertTrue(text.startswith("# "))
                self.assertEqual(text.count("~~~"), 2 * len(blocks(book)))
                for link in re.findall(r"\]\(([^)]+)\)", text):
                    if link.startswith(("https://", "#")):
                        continue
                    target = (book.parent / link.split("#")[0]).resolve()
                    self.assertTrue(target.is_relative_to(ADDON) and target.is_file(), link)

    def test_release_links(self):
        assets = {
            f"astra_modeler-{VERSION}.zip",
            f"astra-modeler-codex-{VERSION}.zip",
            f"Astra-{VERSION}-Start-ja.html",
            f"Astra-{VERSION}-Design-ja.html",
            "FIT-ja.md",
            "TURNAROUND-ja.md",
            "SHA256SUMS.txt",
        }
        found = set()
        release = f"{REPOSITORY}/releases/download/v{VERSION}/"
        tree = f"{REPOSITORY}/blob/v{VERSION}/"
        for path in (
            ROOT / "README.md",
            ROOT / "README-ja.md",
            *sorted(DOCS.glob("*.md")),
            DOCS / "start.html",
        ):
            text = path.read_text(encoding="utf-8")
            links = re.findall(r'\]\(([^)]+)\)|href="([^"]+)"', text)
            for md, html in links:
                link = (md or html).split("#")[0]
                if not link:
                    continue
                with self.subTest(source=path.name, link=link):
                    if link.startswith(f"{REPOSITORY}/releases/download/"):
                        self.assertTrue(link.startswith(release))
                        self.assertIn(link.removeprefix(release), assets)
                        found.add(link.removeprefix(release))
                    elif link.startswith(tree):
                        self.assertTrue((ROOT / link.removeprefix(tree)).is_file())
                    elif not link.startswith("https://"):
                        dest = (path.parent / link).resolve()
                        self.assertTrue(dest.is_relative_to(ROOT) and dest.exists())
        self.assertEqual(found, assets)

    def test_start_guide_order(self):
        source = (DOCS / "start.html").read_text(encoding="utf-8")
        page = StartGuide()
        page.feed(source)
        page.close()
        self.assertEqual(page.external, [])
        self.assertNotIn("data:image/", source)
        self.assertIn(VERSION, source)
        self.assertTrue(page.contents)
        self.assertNotIn(None, page.sections)
        self.assertEqual(len(set(page.sections)), len(page.sections))
        self.assertEqual(page.contents, ["#" + s for s in page.sections])
        self.assertTrue(
            all(link.startswith("#") or link.startswith(REPOSITORY + "/") for link in page.links)
        )
        for link in page.links:
            if link.startswith("#"):
                self.assertIn(link[1:], page.sections)


class JapaneseInterface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("astra_language", ADDON / "i18n.py")
        cls.lang = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.lang)

    def test_only_private_contexts_and_valid_templates(self):
        strings = self.lang.strings
        self.assertTrue(strings)
        for (context, source), target in strings.items():
            with self.subTest(source=source):
                self.assertTrue(context.startswith("Astra "))
                self.assertTrue(target.strip())
                self.assertNotIn("\ufffd", target)
                self.assertNotIn("...", target)

                def fields(s):
                    return sorted(k for _, k, _, _ in Formatter().parse(s) if k)

                self.assertEqual(fields(source), fields(target))
        for _, key in self.lang._MESSAGES:
            self.assertIn((self.lang.CTX, key), strings)
        self.assertEqual(strings[self.lang.CTX, "Measure"], "ずれを測る")
        self.assertEqual(strings[self.lang.CTX, "Face"], "顔")
        self.assertEqual(strings[self.lang.SELECTION, "Face"], "面")
        self.assertEqual(strings[self.lang.EYE, "Open"], "目の開き")
        self.assertEqual(strings[self.lang.CTX, "Open"], "開いた手")

    def test_named_controls_have_translation_context(self):
        modules = [*ADDON.rglob("ui.py"), ADDON / "workspace_ui.py", ADDON / "fit/pick.py"]
        for module in modules:
            tree = ast.parse(module.read_text(encoding="utf-8"))
            for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
                name = ast.unparse(call.func).split(".")[-1]
                args = {k.arg: k.value for k in call.keywords}
                if name in {"prop", "operator", "label"} and "text" in args:
                    text = args["text"]
                    if isinstance(text, ast.Constant) and text.value:
                        with self.subTest(path=module.name, line=call.lineno):
                            self.assertIn("text_ctxt", args)
                            key = getattr(self.lang, args["text_ctxt"].id)
                            if text.value not in {"W", "H", "X", "Y"}:
                                self.assertIn((key, text.value), self.lang.strings)
                if not (name.endswith("Property") or name == "blend_path") or "name" not in args:
                    continue
                with self.subTest(path=module.name, line=call.lineno):
                    self.assertIn("translation_context", args)
                    key = getattr(self.lang, args["translation_context"].id)
                    for kind in ("name", "description"):
                        value = args.get(kind)
                        if isinstance(value, ast.Constant) and value.value not in {"X", "Y"}:
                            self.assertIn((key, value.value), self.lang.strings)

    def test_language_changes_do_not_change_names(self):
        def translated(key):
            return self.lang.JAPANESE.get(key, key)

        with patch.object(self.lang, "tr", translated):
            self.assertEqual(self.lang.message("Loaded Face"), "Astra が「Face」を読み込みました。")
            self.assertIn("右_01", self.lang.message("Loaded 右_01"))
            self.assertIn("12件", self.lang.message("12 eligible • open index.html"))
            self.assertIn("3/9", self.lang.message("Shape 1/1 · Projecting contours 3/9 · 2/6"))
            self.assertEqual(self.lang.message("Custom ID: {name}"), "Custom ID: {name}")
        with patch.object(self.lang, "tr", lambda key: key):
            for sample in [
                "Loaded Face",
                "Loaded {name}",
                "3 meshes updated",
                "10 eligible • open index.html",
            ]:
                self.assertEqual(self.lang.message(sample), sample)

    def test_wrapping_preserves_the_japanese_text(self):
        for width in (14, 21, 30, 38):
            for phrase in self.lang.JAPANESE.values():
                lines = self.lang.lines(phrase, width)
                self.assertEqual("".join("".join(lines).split()), "".join(phrase.split()))
                for line in lines:
                    self.assertFalse(line.startswith(tuple(self.lang._ATTACH_LEFT)), line)
                    self.assertFalse(line.endswith(tuple(self.lang._ATTACH_RIGHT)), line)
                    self.assertLessEqual(sum(self.lang._width(c) for c in line), width + 4)
        for width in range(14, 51):
            for text in ("Astra は追加のコレクションを確認します。", "制作者は「チェック」を押します。"):
                rows = self.lang.lines(text, width)
                self.assertFalse(any(line[0] in "ョッ」" or line[-1] == "「" for line in rows))
        self.assertIn(
            "OpenCV", " ".join(self.lang.lines("制作者が指定した OpenCV の動作を確認します。", 14))
        )

    def test_guide_labels_match_the_installed_interface(self):
        pairs = set(self.lang.strings.items())
        labels = {(label, source) for (_, source), label in pairs}
        for book in BOOKS:
            body, table = book.read_text(encoding="utf-8").split("| 日本語表示 | 英語表示 |\n|---|---|\n")
            rows = re.findall(r"^\| (.+?) \| (.+?) \|$", table, re.M)
            with self.subTest(book=book.name):
                self.assertTrue(rows)
                self.assertEqual(len(rows), len(set(rows)))
            for pair in rows:
                with self.subTest(book=book.name, control=pair[0]):
                    self.assertIn(pair, labels)
                    self.assertIn(pair[0], body)
        html = (DOCS / "start.html").read_text(encoding="utf-8")
        start, rest = html.split('<details class="labels">')
        table, end = rest.split("</details>", 1)
        rows = re.findall(r'<dt>([^<]+)</dt><dd lang="en">([^<]+)</dd>', table)
        self.assertTrue(rows)
        for pair in rows:
            self.assertIn(pair, labels)
            self.assertIn(pair[0], start + end)


if __name__ == "__main__":
    unittest.main()
