# SPDX-License-Identifier: GPL-3.0-or-later
"""Check both shipped archives and the commands in the getting-started material offline."""

import ast
import json
import re
import shlex
import sys
import tempfile
import tomllib
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT)]
from package import EXT, MANIFEST, SKILL, SOURCE, VERSION, check, package, runtime_files, sources

from astra_modeler.agent import arguments


def runtime():
    expected = runtime_files()
    prefix = "astra-modeler/scripts/astra_modeler/"
    files = dict(sources(False))
    manifest = tomllib.loads((SOURCE / MANIFEST).read_text(encoding="utf-8"))
    assert 1 <= len(manifest["tagline"]) <= 64
    assert manifest["id"] == "astra_modeler" and set(manifest["permissions"]) == {"files"}
    assert len(files) == len(expected)
    for item in (EXT, SKILL):
        package(item, validate=True)
    with zipfile.ZipFile(EXT) as addon, zipfile.ZipFile(SKILL) as agent:
        assert set(addon.namelist()) == expected
        assert set(agent.namelist()) == {"astra-modeler/SKILL.md", *(prefix + k for k in expected)}
        for name in expected:
            content = addon.read(name)
            assert content == agent.read(prefix + name) == files[name].read_bytes()
            assert not set(Path(name).parts) & {
                "example",
                "demo",
                "examples",
                "archive",
                "__pycache__",
                "models",
            }
            if name.endswith(".py"):
                tree = ast.parse(content.decode("utf-8"))
                for n in ast.walk(tree):
                    mods = (
                        [a.name for a in n.names]
                        if isinstance(n, ast.Import)
                        else [n.module or ""]
                        if isinstance(n, ast.ImportFrom)
                        else []
                    )
                    assert not {m.split(".")[0] for m in mods} & {
                        "requests",
                        "openai",
                        "httpx",
                        "cv2",
                        "socket",
                        "aiohttp",
                    }
            if name.endswith(".html"):
                assert b"Content-Security-Policy" in content and b"default-src 'none'" in content
                assert not re.search(rb"<script\b[^>]*\bsrc\s*=", content, re.I)
    with tempfile.TemporaryDirectory() as base:
        target = Path(base) / EXT.name
        package(target)
        # Same bytes on two local builds, file content across compression libraries.
        data = target.read_bytes()
        package(target)
        assert data == target.read_bytes()
        with zipfile.ZipFile(target, "a") as archive:
            archive.writestr("stale.json", "{}")
        try:
            check(target, files)
        except ValueError:
            pass
        else:
            raise AssertionError("A stale file was accepted")
    print("ARCHIVES PASS", VERSION, len(expected))


def guide_count():
    svg = ET.parse(ROOT / "examples/atelier/yura-locks.svg")
    paths = [part.get("id") for part in svg.iter("{http://www.w3.org/2000/svg}path")]
    front = {name[6:] for name in paths if name.startswith("front-")}
    side = {name[8:] for name in paths if name.startswith("profile-")}
    manual = (SOURCE / "ATELIER-ja.md").read_text(encoding="utf-8")
    assert front == side and len(paths) == 2 * len(front)
    assert f"ユラの {len(front)} 本の軸" in manual


def commands():
    total = 0
    for p in (
        ROOT / "README.md",
        ROOT / "codex/SKILL.md",
        SOURCE / "ATELIER-ja.md",
        SOURCE / "EXTENSIONS-ja.md",
        SOURCE / "WORKFLOW-ja.md",
        ROOT / "examples/v18/README-ja.md",
        ROOT / "docs/v18/start.html",
    ):
        doc = p.read_text(encoding="utf-8")
        assert VERSION in doc
        for fence in re.findall(r"~~~json\s+(.*?)\s*~~~", doc, re.S):
            assert isinstance(json.loads(fence), dict)
        calls = re.findall(r'python (?:astra_modeler/agent\.py|agent\.py|"\$AGENT") (atelier[^\n<`]*)', doc)
        assert calls, p
        for line in calls:
            args = arguments(shlex.split(line))
            assert args.command == "atelier" and args.output is not None
            total += 1
            for pack in args.extension or []:
                if pack.parts[:1] == ("examples",):
                    assert (ROOT / pack).is_file(), (p, pack)
            for option in ("recipe", "guide", "drawing", "edits"):
                v = getattr(args, option, None)
                if v and v.parts[:1] == ("examples",):
                    assert (ROOT / v).is_file(), (p, option, v)
    assert total >= 10
    print("EXAMPLES PASS", total)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    runtime()
    guide_count()
    commands()
