# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the current, self-contained download. Historical study: check_portraits_014.py."""

import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from package import EXT, GODOT, ROOT, SKILL, SOURCE, VERSION, package
from release import COLLECTION, digest, files, sums, verify_bundle

DOC = ROOT / "docs/v15"
EXAMPLE = ROOT / "examples/v15"
RESULT = ROOT / "results/v15"


def check_hashes():
    index = "SHA256SUMS.txt"
    seen = set()
    for line in (ROOT / index).read_text(encoding="utf-8").splitlines():
        signature, name = line.split("  ", 1)
        path = ROOT / name
        assert name not in seen and path.is_file() and not path.is_symlink(), name
        assert path.resolve().is_relative_to(ROOT) and digest(path) == signature, name
        seen.add(name)
    if (ROOT / ".git").exists():
        paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
        assert seen == set(paths) - {"", index}, "Index must cover all tracked files"
    for path in [EXT, SKILL, GODOT, Path(__file__).resolve(), ROOT / "scripts/release.py"]:
        assert path.relative_to(ROOT).as_posix() in seen
    for folder in [EXAMPLE, DOC, RESULT]:
        for path in folder.iterdir():
            assert path.relative_to(ROOT).as_posix() in seen, path
    print("Verified source and checksums", len(seen))


def documentation(assets):
    start = f"Astra-{VERSION}-Start-ja.html"
    links = set(re.findall(r'href="([^"]+)"', assets[start].decode()))
    assert links == (set(assets) - {start, COLLECTION}) | {"SHA256SUMS.txt"}
    notes = (DOC / "release-ja.md").read_text(encoding="utf-8")
    for name in [*assets, "SHA256SUMS.txt"]:
        assert name in notes, name
    for p in [
        ROOT / "README.md",
        ROOT / "README-ja.md",
        ROOT / "codex/SKILL.md",
        SOURCE / "ATELIER-ja.md",
        SOURCE / "EXTENSIONS-ja.md",
        EXAMPLE / "README-ja.md",
        RESULT / "README.md",
        *DOC.glob("*.md"),
    ]:
        source = p.read_text(encoding="utf-8")
        assert VERSION in source
        for link in re.findall(r"\[[^\]]+\]\(([^)\s]+)\)", source):
            if link.startswith(("https://", "#")):
                continue
            target = (p.parent / link.split("#")[0]).resolve()
            assert target.is_relative_to(ROOT) and target.exists(), (p, link)
    assert assets["checks.jpg"].startswith(b"\xff\xd8") and b"(checks.jpg)" in assets["results-ja.md"]


def sample(assets):
    sys.path.insert(0, str(ROOT))
    from astra_modeler.api import Registry
    from astra_modeler.atelier.landmarks import guide
    from astra_modeler.atelier.options import EXPRESSIONS
    from astra_modeler.atelier.settings import resolve

    expected = {p.name: p.read_bytes() for p in EXAMPLE.iterdir() if p.is_file()}
    expected["Jewel.png"] = (ROOT / "examples/styles/Jewel.png").read_bytes()
    expected["SHA256SUMS.txt"] = sums(expected)
    with zipfile.ZipFile(io.BytesIO(assets[f"Astra-{VERSION}-Example.zip"])) as z:
        assert z.namelist() == ["concert/" + name for name in sorted(expected)]
        for name, data in expected.items():
            assert z.read("concert/" + name) == data, name
    checks = json.loads((RESULT / "checks.json").read_bytes())
    registry = Registry()
    ref = registry.register(json.loads(expected["concert.json"]))
    cfg = resolve(json.loads(expected["singer.json"]), preflight=True)
    assert cfg["extensions"] == [ref] == [checks["extension"]]
    [(ref, pack)] = registry.select(cfg)
    assert len(pack["garments"]) == checks["mounts"] == 4
    assert set(checks["reimport"]["targets"]) == set(EXPRESSIONS) | set(pack["expressions"])
    assert checks["reimport"]["distinct_vowels"] == len(pack["expressions"]) == 5
    assert checks["movement_mm"]["Ripple"] > 1 > checks["movement_mm"]["Fall2"]
    assert [(p["frame"], p["lock"]) for p in checks["picks_by_frame"]] == [
        (frame, "Ripple") for frame in (1, 9, 17)
    ]
    fit = checks["fit"]
    policy = guide(json.loads(expected["guide.json"]))["portrait"]["protect"]
    assert fit["right_px"][1] <= policy["tolerances_px"]["outer.R"] < fit["right_px"][0]
    assert fit["all_px"] < fit["lips_px"] < fit["before_px"]
    assert checks["status"]["overall"] == "visual_pending"
    assert checks["status_test"]["status"]["overall"] == "needs_review"
    print("Verified example", ref["id"], ref["version"])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    for archive in (EXT, SKILL, GODOT):
        package(archive, validate=True)
    data = files()
    verify_bundle(data)
    sample(data)
    documentation(data)
    check_hashes()
    print("RELEASE PASS", VERSION)
