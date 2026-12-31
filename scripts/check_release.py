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
from release import COLLECTION, digest, example_files, files, sums, verify_bundle

DOC = ROOT / "docs/v18"
EXAMPLE = ROOT / "examples/v18"
RESULT = ROOT / "results/v18"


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
    assert links == (set(assets) - {start, COLLECTION}) | {"SHA256SUMS.txt", "data:,"}
    notes = (DOC / "release-ja.md").read_text(encoding="utf-8")
    for name in [*assets, "SHA256SUMS.txt"]:
        assert name in notes, name
    for p in [
        ROOT / "README.md",
        ROOT / "README-ja.md",
        ROOT / "codex/SKILL.md",
        SOURCE / "ATELIER-ja.md",
        SOURCE / "WORKFLOW-ja.md",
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
    assert assets[start].count(b"data:image/png;base64,") == len(list(RESULT.glob("*.png")))
    assert b"../../results/" not in assets[start]


def sample(assets):
    sys.path.insert(0, str(ROOT))
    from astra_modeler.api import Registry
    from astra_modeler.atelier import edits
    from astra_modeler.atelier.landmarks import guide
    from astra_modeler.atelier.settings import resolve
    from astra_modeler.atelier.workflows import methods, plan

    expected = example_files()
    with zipfile.ZipFile(io.BytesIO(assets[f"Astra-{VERSION}-Example.zip"])) as archive:
        for name, data in {**expected, "SHA256SUMS.txt": sums(expected)}.items():
            assert archive.read("atelier/" + name) == data, name

    def item(name):
        return json.loads(expected[name + ".json"])

    registry = Registry()
    pack_ref = registry.register(item("concert"))
    cfg = resolve(item("singer"), preflight=True)
    assert cfg["extensions"] == [pack_ref]
    [(ref, pack)] = registry.select(cfg)
    assert len(pack["garments"]) == 4 and len(pack["expressions"]) == 5
    assert guide(item("guide"))["portrait"]["protect"]
    for name in ("Mio", "mio-density"):
        assert resolve(item(name), preflight=True)["name"] == "Mio"
    plan.recipe(item("face-plan"))
    methods.method(item("pleats"))
    edits.scoped(item("mio-fringe"), "hair")
    edits.scoped(item("mio-rhythm"), "hair")
    edits.scoped(item("nao-shoulder"), "joints")
    edits.plan(item("finish"))
    assert item("Mio")["name"] == item("mio-density")["name"]
    assert item("Mio")["hair"] != item("mio-density")["hair"]
    checks = json.loads(assets["checks.json"])
    assert checks["format"] == "astra-local-form-1" and checks["version"] == VERSION
    for name, section in (("cheek", "face"), ("calf", "body"), ("bend", "hair")):
        edits.scoped(item(name), section)
        assert checks["edits"][name]["reweighted"] == 0
    assert resolve(item("mio-wash"), preflight=True)["style"]["preset"] == "wash"
    sena = resolve(item("sena"), preflight=True)
    assert sena["name"] == "Sena" and sena["adjustments"][0]["hair"]
    assert item("sena")["emblem"]["sites"] == ["hair.L"]
    fit = item("sena-checks")
    assert fit["version"] == VERSION and fit["recipe_sha256"] == digest(EXAMPLE / "sena.json")
    for name, checksum in fit["captures"].items():
        assert name in expected and checksum == digest(EXAMPLE / name)
    final = fit["inspections"][-1]
    assert final["run"] == "fitted" and final["errors"] == final["review"] == []
    assert all(p["after"] == "Sash.Silk" for p in fit["waist"]["pixels"])
    assert set(checks["captures"]) == {"face", "quarter", "calf", "cheek", "bend"}
    assert set(checks["edits"]["cheek"]["parts"]) == {"Face.Head"}
    assert set(checks["edits"]["calf"]["parts"]) == {"Body.Skin"}
    bend = checks["edits"]["bend"]
    assert bend["root_mm"] == bend["tip_mm"] == 0 and bend["max_mm"] > 0
    assert bend["projected"]["face"]["delta_px"] == 0 < bend["projected"]["profile"]["delta_px"]
    assert {c["stage"] for c in methods.TASKS} == set(plan.STAGES)
    assert len(set(c["id"] for c in methods.CARDS)) == len(methods.CARDS)
    assert all(c["study"] in plan.STAGES[c["stage"]]["studies"] for c in methods.TASKS)
    for pair in checks["captures"].values():
        assert len(pair) == 2 and pair[0]["projection"] == pair[1]["projection"]
        for image in pair:
            assert image["sha256"] == digest(RESULT / image["file"])
    # Preserve the previously published fixtures as historical evidence.
    checks = json.loads((ROOT / "results/v17/checks.json").read_text(encoding="utf-8"))
    for case in ("mio", "nao"):
        assert checks[case]["review"]["technical"] == "passed"
    assert checks["mio"]["max_root_mm"] == 0 and checks["mio"]["reweighted"] == 0
    assert checks["nao"]["reweighted"] > 0 and checks["nao"]["moved"] == 0
    assert all(a == b == 0 for a, b in checks["nao"]["self_pairs"].values())
    sources = "".join(
        (ROOT / "docs/v17" / (name + "-ja.md")).read_text(encoding="utf-8")
        for name in ("head", "body", "clothing", "shading")
    )
    sources += (DOC / "research-ja.md").read_text(encoding="utf-8")
    for card in methods.CARDS:
        assert card["source"] in sources, card["id"]
    print(
        "Verified examples",
        len(plan.STAGES),
        "stages",
        len(plan.STUDIES),
        "studies",
        len(methods.CARDS),
        "techniques",
    )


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
