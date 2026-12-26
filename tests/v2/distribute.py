# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the portable skill from a validated Blender extension archive."""

import argparse
import hashlib
import re
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "dist"
SOURCE = ROOT / "astra_modeler"
MANIFEST = tomllib.loads((SOURCE / "blender_manifest.toml").read_text(encoding="utf8"))
VERSION = MANIFEST["version"]
EXT = DIST / f"astra_modeler-{VERSION}.zip"
SKILL = DIST / f"astra-modeler-codex-{VERSION}.zip"


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def verify_extension(path):
    entries = {
        p.relative_to(SOURCE).as_posix(): p
        for p in SOURCE.rglob("*")
        if p.is_file()
        and not any(q.startswith(".") or q == "__pycache__" for q in p.relative_to(SOURCE).parts)
    }
    with zipfile.ZipFile(path) as z:
        assert not z.testzip()
        assert set(entries) == set(z.namelist()), set(entries) ^ set(z.namelist())
        for name, p in entries.items():
            assert z.read(name) == p.read_bytes(), name
    return entries


def matches(path, members):
    if not path.is_file():
        return False
    try:
        with zipfile.ZipFile(path) as z:
            return (
                len(z.namelist()) == len(members)
                and set(z.namelist()) == set(members)
                and z.testzip() is None
                and all(z.read(key) == src.read_bytes() for key, src in members.items())
            )
    except zipfile.BadZipFile:
        return False


def build():
    skill = ROOT / "codex/SKILL.md"
    body = skill.read_text(encoding="utf8")
    assert re.match("---\nname: astra-modeler\ndescription: .+\n---\n", body)
    entries = verify_extension(EXT)
    members = {"astra-modeler/SKILL.md": skill}
    for name, src in sorted(entries.items()):
        members["astra-modeler/scripts/astra_modeler/" + name] = src
    # Extracted kit files have different mtimes. Preserve the tested archive if all members match.
    if not matches(SKILL, members):
        with tempfile.TemporaryDirectory(dir=DIST) as tmp:
            output = Path(tmp) / SKILL.name
            with zipfile.ZipFile(output, "x") as target:
                for name, src in members.items():
                    info = zipfile.ZipInfo(name, date_time=(2026, 12, 25, 0, 0, 0))
                    info.external_attr = 0o100644 << 16
                    info.create_system = 3
                    target.writestr(
                        info, src.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9
                    )
            assert matches(output, members)
            output.replace(SKILL)
    for path in (EXT, SKILL):
        print(sha(path), path.name)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    build()
