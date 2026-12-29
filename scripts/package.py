# SPDX-License-Identifier: GPL-3.0-or-later
"""Build or check the Astra packages from explicit allowlists using Python 3.11+."""

import argparse
import hashlib
import os
import re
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
GODOT = DIST / f"astra_modeler_godot-{VERSION}.zip"
MANIFEST = "blender_manifest.toml"
# Both ZIPs contain source, documentation and HTML templates only. Keep references,
# model data and comparison fixtures outside the runtime, even in source checkouts.
FORMATS = {".py", ".md", ".html"}
SPECIAL = {"LICENSE"}
EXCLUDED = {"demo", "examples", "fixtures", "tests", "results", "benchmarks", "models"}
BINARY_URI = re.compile(rb"data:[^\s,]{0,120};base64,[a-zA-Z0-9+/]{64,}", re.IGNORECASE)


def runtime_files():
    manifest = tomllib.loads((SOURCE / MANIFEST).read_text(encoding="utf-8"))
    names = manifest.get("build", {}).get("paths", [])
    if not names or sorted(set(names)) != names:
        raise ValueError("The runtime list must be nonempty, unique and sorted")
    for name in names:
        path = Path(name)
        if (
            not name
            or path.is_absolute()
            or path.as_posix() != name
            or "\\" in name
            or any(p.startswith(".") or p.lower() in EXCLUDED for p in path.parts)
            or (name not in SPECIAL and path.suffix not in FORMATS)
        ):
            raise ValueError("Invalid runtime source: " + name)
    return {*names, MANIFEST}


def check_text(path):
    data = path.read_bytes()
    data.decode("utf-8")
    if b"\0" in data or b"/workspace/" in data or b"-----BEGIN PRIVATE KEY" in data:
        raise ValueError("Binary, local path or private key in " + path.name)
    if BINARY_URI.search(data):
        raise ValueError("An embedded asset is not allowed in " + path.name)
    return data


def sources(codex):
    prefix = "astra-modeler/scripts/astra_modeler/" if codex else ""
    pending = runtime_files()
    if codex:
        guide = ROOT / "codex/SKILL.md"
        if guide.is_symlink() or "# Astra Modeler " + VERSION not in guide.read_text(encoding="utf-8"):
            raise ValueError("Unexpected skill version")
        check_text(guide)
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
        name = relative.as_posix()
        if name not in pending:
            raise ValueError("Unexpected file: " + name)
        check_text(path)
        pending.remove(name)
        yield prefix + name, path
    if pending:
        raise ValueError("Missing runtime files: " + ", ".join(sorted(pending)))


def check(path, files):
    with zipfile.ZipFile(path) as archive:
        if archive.namelist() != list(files) or archive.testzip():
            raise ValueError("Unexpected or damaged package members")
        for name, src in files.items():
            if archive.read(name) != src.read_bytes():
                raise ValueError("Stale package member: " + name)


def engine_files():
    folder = ROOT / "integrations/godot"
    for name in (
        "README-ja.md",
        "astra/atelier.gd",
        "astra/half_bends.gd",
        "astra/post_import.gd",
        "astra/cel.gdshader",
        "astra/ink.gdshader",
    ):
        path = folder / name
        if path.is_symlink() or not path.resolve().is_relative_to(folder):
            raise ValueError("Unexpected Godot package source")
        check_text(path)
        yield name, path
    yield "LICENSE", SOURCE / "LICENSE"


def package(target, validate=False):
    if target.name == GODOT.name:
        files = dict(engine_files())
    elif target.name in (EXT.name, SKILL.name):
        files = dict(sources(target.name == SKILL.name))
    else:
        raise ValueError("Unknown archive: " + target.name)
    if not validate:
        target.parent.mkdir(exist_ok=True)
        # Verify in a temporary directory on the same volume before replacing an existing build.
        with tempfile.TemporaryDirectory(dir=target.parent) as temp:
            tmp = Path(temp) / target.name
            with zipfile.ZipFile(tmp, "w") as archive:
                for name, path in files.items():
                    data = check_text(path)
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
    for target in (EXT, SKILL, GODOT):
        package(target, args.check)
