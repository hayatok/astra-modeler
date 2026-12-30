# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the exact, previously tested release assets, or verify a downloaded copy."""

import argparse
import hashlib
import io
import re
import tempfile
import zipfile
from functools import cache
from pathlib import Path

from package import EXT, GODOT, ROOT, SKILL, VERSION, package


def start():
    """Return a self-contained production guide without any reference images."""
    root = ROOT / "docs/v131"
    source = (root / "start.html").read_text(encoding="utf-8")
    if VERSION not in source:
        raise ValueError("Start guide must describe this release")
    return source.encode("utf-8")


def portable_results():
    """Keep every figure and citation reachable when the Markdown is downloaded alone."""
    document = ROOT / "docs/v131/results-ja.md"
    source = document.read_text(encoding="utf-8")
    repo = "hayatok/astra-modeler"

    def resolve(match):
        label, target = match.groups()
        if target.startswith(("https://", "#")):
            return match.group()
        name, marker, section = target.partition("#")
        linked = (document.parent / name).resolve(strict=True)
        path = linked.relative_to(ROOT).as_posix()
        if label.startswith("!"):
            url = f"https://raw.githubusercontent.com/{repo}/v{VERSION}/{path}"
        else:
            tab = "tree" if linked.is_dir() else "blob"
            url = f"https://github.com/{repo}/{tab}/v{VERSION}/{path}"
        return f"{label}({url}{marker}{section})"

    return re.sub(r"(!?\[[^\]]+\])\(([^\s)]+)\)", resolve, source).encode("utf-8")


COLLECTION = f"Astra-{VERSION}-Complete-ja.zip"


def sums(assets):
    return "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(assets.items())
    ).encode("ascii")


def bundle(assets):
    """Keep the installer and all sibling links intact when the outer ZIP is extracted."""
    items = {**assets, "SHA256SUMS.txt": sums(assets)}
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(items.items()):
            if name != Path(name).name or "\\" in name or name in (".", ".."):
                raise ValueError("Expected a flat asset set")
            entry = zipfile.ZipInfo(f"Astra-{VERSION}/{name}", (2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data, compress_type=zipfile.ZIP_STORED)
    return stream.getvalue()


def verify_bundle(assets):
    entries = {k: v for k, v in assets.items() if k != COLLECTION}
    entries["SHA256SUMS.txt"] = sums(entries)
    prefix = f"Astra-{VERSION}/"
    with zipfile.ZipFile(io.BytesIO(assets[COLLECTION])) as package_zip:
        if package_zip.namelist() != [prefix + name for name in sorted(entries)]:
            raise ValueError("Wrong list of files in the complete download")
        for name, data in entries.items():
            if package_zip.read(prefix + name) != data:
                raise ValueError("Wrong file in the complete download: " + name)
    print("Verified complete download", VERSION, len(entries))


@cache
def files():
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", VERSION):
        raise ValueError("A stable manifest version is required")
    result = [
        EXT,
        SKILL,
        GODOT,
        ROOT / "astra_modeler/ATELIER-ja.md",
        ROOT / "dist" / f"Astra-{VERSION}-Review-ja.html",
        ROOT / "dist" / f"Astra-{VERSION}-Recipes.zip",
        ROOT / "dist" / f"Astra-{VERSION}-Mio-ja.html",
        ROOT / "dist" / f"Astra-{VERSION}-Portraits.zip",
        ROOT / "dist" / f"Astra-{VERSION}-Game.zip",
    ]
    assets = {
        **{p.name: p.read_bytes() for p in result},
        "results-ja.md": portable_results(),
        f"Astra-{VERSION}-Start-ja.html": start(),
        f"Astra-{VERSION}-Guide-ja.html": (ROOT / "astra_modeler/atelier/guide.html").read_bytes(),
    }
    return {**assets, COLLECTION: bundle(assets)}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check(folder):
    expected = files()
    verify_bundle(expected)
    if set(p.name for p in folder.iterdir()) != set(expected) | {"SHA256SUMS.txt"}:
        raise ValueError("Unexpected or missing release files")
    for name, data in expected.items():
        local = folder / name
        if not local.is_file() or local.is_symlink() or digest(local) != hashlib.sha256(data).hexdigest():
            raise ValueError("Release content mismatch: " + name)
    index = folder / "SHA256SUMS.txt"
    if index.is_symlink() or index.read_bytes() != sums(expected):
        raise ValueError("Unexpected checksum file")
    print("Verified release assets", VERSION, len(expected) + 1)


def stage(folder):
    for archive in (EXT, SKILL, GODOT):
        package(archive, validate=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as root:
        source = Path(root) / "assets"
        source.mkdir()
        for name, data in files().items():
            (source / name).write_bytes(data)
        (source / "SHA256SUMS.txt").write_bytes(sums(files()))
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
