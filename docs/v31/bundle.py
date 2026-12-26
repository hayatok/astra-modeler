# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble the local kit from an allowlist. Verify both installable packages and all member hashes."""

import argparse
import hashlib
import re
import tempfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath

from study import DATA, ROOT, TITLE, D, E, collect, read, sha

EXT = D / "astra_modeler-0.3.1.zip"
CODEX = D / "astra-modeler-codex-0.3.1.zip"
FILM = E.parent / "models/Lyra-Film.blend"
VIDEO = D / (TITLE + "-Lyra.mp4")
STILL = D / (TITLE + "-Lyra.png")
REPORT = D / (TITLE + "-Report-ja.html")
KIT = D / (TITLE + "-Kit.zip")
SUMS = D / (TITLE + "-SHA256SUMS.txt")
SOURCE = ROOT / "astra_modeler"


def tree(base):
    for file in sorted(base.rglob("*")):
        if not file.is_file() or file.is_symlink():
            continue
        if any(t.startswith(".") or t == "__pycache__" for t in file.relative_to(base).parts):
            continue
        if file.suffix.lower() in (".blend1", ".blend2", ".log", ".pyc", ".bak", ".tmp"):
            continue
        yield file


def packages():
    assert tomllib.loads((SOURCE / "blender_manifest.toml").read_text())["version"] == "0.3.1"
    for path in (EXT, CODEX):
        prefix = "" if path == EXT else "astra-modeler/scripts/astra_modeler/"
        want = {prefix + f.relative_to(SOURCE).as_posix(): f for f in tree(SOURCE)}
        if prefix:
            want["astra-modeler/SKILL.md"] = ROOT / "codex/SKILL.md"
        with zipfile.ZipFile(path) as z:
            assert sorted(z.namelist()) == sorted(want) and not z.testzip()
            for name, f in want.items():
                assert z.read(name) == f.read_bytes(), name
        print("MATCH", path.name, len(want), flush=True)


def files(preview=False):
    guide = ROOT / "docs/v31/START-ja.md"
    items = {"README-ja.md": guide if guide.is_file() else ROOT / "README-ja.md"}

    def add(f):
        assert f.is_file() and not f.is_symlink(), f
        rel = f.relative_to(ROOT).as_posix()
        items[rel] = f

    for folder in [
        SOURCE,
        ROOT / "docs/v31",
        ROOT / "tests/v31",
        ROOT / "examples/v31",
        ROOT / "examples/v3",
        E,
    ]:
        for f in tree(folder):
            if f.name != "START-ja.md":
                add(f)
    for rel in (
        "blank/public/studio.py",
        "blank/public/reference.png",
        "blank/measure.py",
        "blank/study.py",
        "tests/v3/cameras.py",
        "tests/v3/compare.py",
        "tests/v3/cli.py",
        "tests/v3/suite.py",
        "tests/v3/upgrade.py",
        "tests/v2/cli.py",
        "tests/v2/suite.py",
        "tests/v2/distribute.py",
        "tests/integration.py",
        "tests/cli.py",
        "models/radio_start.blend",
        "codex/SKILL.md",
        "pyproject.toml",
    ):
        add(ROOT / rel)
    for version in ("0.2.0", "0.3.0"):
        name = f"astra_modeler-{version}.zip"
        candidates = [ROOT / "tests/fixtures" / name, D / name]
        items["tests/fixtures/" + name] = next(f for f in candidates if f.is_file())
    for src in (EXT, CODEX, FILM, STILL, DATA):
        add(src)
    if not preview:
        for src in (REPORT, VIDEO, E.parent / "verification.json", E.parent / "media.json"):
            add(src)
        assert read(E.parent / "media.json")["sha256"] == sha(VIDEO)
        assert read(E.parent / "verification.json")["total"] == 618
        assert read(DATA) == collect()
    assert len(items) == len(set(k.casefold() for k in items))
    assert not any("post.mp4" in k or "/work/" in k or ".." in PurePosixPath(k).parts for k in items)
    for name, src in items.items():
        if src.suffix in {".json", ".md", ".csv", ".txt", ".py", ".html", ".js"}:
            text = src.read_text(encoding="utf8")
            if src.name not in {"bundle.py", "report.py"}:
                assert "/workspace/astra/" not in text, name
            if not preview and name in {
                "README-ja.md",
                "docs/v31/verification-ja.md",
                "astra_modeler/SURFACE-ja.md",
            }:
                for path in re.findall(r"\]\(([^)]+)\)", text):
                    if not path.startswith(("https://", "http://", "#")):
                        ref = (ROOT / name).parent.joinpath(path.split("#")[0]).resolve()
                        assert ref.relative_to(ROOT).as_posix() in items, (name, path)
    return items


def archive(items):
    expected = {}
    with tempfile.TemporaryDirectory(dir=D) as temp:
        dest = Path(temp) / KIT.name
        with zipfile.ZipFile(dest, "x") as z:
            for name, src in sorted(items.items()):
                entry = KIT.stem + "/" + name
                payload = src.read_bytes()
                expected[entry] = hashlib.sha256(payload).hexdigest()
                info = zipfile.ZipInfo(entry, date_time=(2026, 12, 26, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                info.create_system = 3
                method = (
                    zipfile.ZIP_STORED
                    if src.suffix in (".mp4", ".png", ".jpg", ".zip", ".blend")
                    else zipfile.ZIP_DEFLATED
                )
                z.writestr(info, payload, compress_type=method, compresslevel=4)
            index = "".join(d + "  " + name.split("/", 1)[1] + "\n" for name, d in sorted(expected.items()))
            label = KIT.stem + "/SHA256SUMS.txt"
            expected[label] = hashlib.sha256(index.encode()).hexdigest()
            header = zipfile.ZipInfo(label, date_time=(2026, 12, 26, 0, 0, 0))
            header.external_attr = 0o100644 << 16
            z.writestr(header, index.encode())
        with zipfile.ZipFile(dest) as z:
            assert sorted(z.namelist()) == sorted(expected)
            for k, h in expected.items():
                assert hashlib.sha256(z.read(k)).hexdigest() == h, k
        dest.replace(KIT)
    print("BUNDLE PASS", KIT.name, len(expected), KIT.stat().st_size, flush=True)
    sums = "".join(sha(f) + "  " + f.name + "\n" for f in (EXT, CODEX, REPORT, VIDEO, STILL, KIT))
    SUMS.write_text(sums, encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-inputs", action="store_true")
    arg = parser.parse_args()
    packages()
    spec = files(arg.check_inputs)
    print("INPUTS", len(spec), flush=True)
    if not arg.check_inputs:
        archive(spec)
