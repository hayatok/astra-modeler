# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the exact, previously tested release assets, or verify a downloaded copy."""

import argparse
import base64
import hashlib
import re
import tempfile
from functools import cache
from pathlib import Path

from package import DIST, EXT, ROOT, SKILL, VERSION, package


def start():
    """Make the illustrated guide readable offline as a single HTML file."""
    root = ROOT / "docs/v8"
    source = (root / "start.html").read_text(encoding="utf-8")
    if VERSION not in source:
        raise ValueError("Start guide must describe this release")
    for name in ("guide.png", "comparison.png"):
        image = base64.b64encode((root / name).read_bytes()).decode("ascii")
        if source.count(f'src="{name}"') != 1:
            raise ValueError("Missing start guide image: " + name)
        source = source.replace(f'src="{name}"', f'src="data:image/png;base64,{image}"')
    return source.encode("utf-8")


@cache
def files():
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", VERSION):
        raise ValueError("A stable manifest version is required")
    result = [EXT, SKILL, ROOT / "astra_modeler/FIT-ja.md", ROOT / "examples/fit/lyra-eye-contours.json"]
    result.extend(
        DIST / f"Astra-{VERSION}-{name}-ja.html"
        for name in ("Shape", "Hair", "Finish", "Review", "Examples")
    )
    return {**{p.name: p.read_bytes() for p in result}, f"Astra-{VERSION}-Start-ja.html": start()}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def sums():
    return "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files().items())
    ).encode("ascii")


def check(folder):
    expected = files()
    if set(p.name for p in folder.iterdir()) != set(expected) | {"SHA256SUMS.txt"}:
        raise ValueError("Unexpected or missing release files")
    for name, data in expected.items():
        local = folder / name
        if not local.is_file() or local.is_symlink() or digest(local) != hashlib.sha256(data).hexdigest():
            raise ValueError("Release content mismatch: " + name)
    index = folder / "SHA256SUMS.txt"
    if index.is_symlink() or index.read_bytes() != sums():
        raise ValueError("Unexpected checksum file")
    print("Verified release assets", VERSION, len(expected) + 1)


def stage(folder):
    for archive in (EXT, SKILL):
        package(archive, validate=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as root:
        source = Path(root) / "assets"
        source.mkdir()
        for name, data in files().items():
            (source / name).write_bytes(data)
        (source / "SHA256SUMS.txt").write_bytes(sums())
        check(source)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError("Choose a new output directory")
        source.rename(folder)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--check", action="store_true", help="Check a download against the tagged source tree")
    args = p.parse_args()
    (check if args.check else stage)(args.directory.absolute())
