# SPDX-License-Identifier: GPL-3.0-or-later
"""Build or check the two Astra archives from one allowlist using Python 3.11+."""

import argparse
import hashlib
import os
import stat
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "astra_modeler"
DIST = ROOT / "dist"
VERSION = tomllib.loads((SOURCE / "blender_manifest.toml").read_text(encoding="utf-8"))["version"]
EXT = DIST / f"astra_modeler-{VERSION}.zip"
SKILL = DIST / f"astra-modeler-codex-{VERSION}.zip"
ALLOWED = {".py", ".md", ".png", ".json", ".toml", ".html"}


def sources(codex):
    prefix = "astra-modeler/scripts/astra_modeler/" if codex else ""
    if codex:
        guide = ROOT / "codex/SKILL.md"
        if guide.is_symlink() or "# Astra Modeler " + VERSION not in guide.read_text(encoding="utf-8"):
            raise ValueError("Unexpected skill version")
        yield "astra-modeler/SKILL.md", guide
    # The archive order is independent of case folding by the host OS.
    for path in sorted(SOURCE.rglob("*"), key=lambda p: p.relative_to(SOURCE).as_posix()):
        relative = path.relative_to(SOURCE)
        if any(p.startswith(".") or p == "__pycache__" for p in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError("Refusing linked content: " + str(relative))
        if not path.is_file() or path.suffix in {".pyc", ".pyo"}:
            continue
        if path.suffix not in ALLOWED and path.name != "LICENSE":
            raise ValueError("Unexpected file: " + str(relative))
        yield prefix + relative.as_posix(), path


def check(path, files):
    with zipfile.ZipFile(path) as archive:
        if archive.namelist() != list(files) or archive.testzip():
            raise ValueError("Unexpected or damaged package members")
        for name, src in files.items():
            if archive.read(name) != src.read_bytes():
                raise ValueError("Stale package member: " + name)


def package(target, validate=False):
    files = dict(sources(target == SKILL))
    if not validate:
        target.parent.mkdir(exist_ok=True)
        # Verify in a temporary directory on the same volume before replacing an existing build.
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            tmp = Path(temp) / target.name
            with zipfile.ZipFile(tmp, "w") as archive:
                for name, path in files.items():
                    data = path.read_bytes()
                    if path.suffix != ".png" and (
                        b"/workspace/" in data or b"-----BEGIN PRIVATE KEY" in data
                    ):
                        raise ValueError("Local path or key in package member " + name)
                    item = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
                    item.create_system = 3
                    item.external_attr = (stat.S_IFREG | 0o644) << 16
                    archive.writestr(item, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
            check(tmp, files)
            os.replace(tmp, target)
    else:
        check(target, files)
    print(target.name, "files", len(files), "sha256", hashlib.sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Only inspect the current archives")
    args = parser.parse_args()
    for target in (EXT, SKILL):
        package(target, args.check)
