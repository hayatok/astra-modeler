# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the extracted public kit. All inputs are read locally, without network access."""

import argparse
import hashlib
import json
import subprocess
import tempfile
import tomllib
import zipfile
from pathlib import Path

from bundle import CODEX, EXT, FILM, REPORT, STILL, VIDEO, packages
from study import DATA, ROOT, E, collect, read, sha


def check_index():
    index = ROOT / "SHA256SUMS.txt"
    if index.is_file():
        rows = index.read_text(encoding="utf8").splitlines()
        for row in rows:
            digest, relative = row.split("  ", 1)
            f = (ROOT / relative).resolve()
            assert f.is_relative_to(ROOT) and sha(f) == digest, relative
        print("HASHES", len(rows), flush=True)


def check(blender=None):
    check_index()
    # In a newer source checkout, the two archived 0.3.1 payloads must still match each
    # other and the original recorded package hashes. Only compare like versions to source.
    manifest = tomllib.loads((ROOT / "astra_modeler/blender_manifest.toml").read_text(encoding="utf8"))
    if manifest["version"] == "0.3.1":
        packages()
    else:
        prefix = "astra-modeler/scripts/astra_modeler/"
        with zipfile.ZipFile(EXT) as ext, zipfile.ZipFile(CODEX) as skill:
            assert not ext.testzip() and not skill.testzip()
            assert tomllib.loads(ext.read("blender_manifest.toml").decode())["version"] == "0.3.1"
            assert {n[len(prefix) :] for n in skill.namelist() if n.startswith(prefix)} == set(
                ext.namelist()
            )
            assert all(skill.read(prefix + n) == ext.read(n) for n in ext.namelist())
    info = read(E.parent / "verification.json")
    assert info["total"] == 618
    for f in (EXT, CODEX):
        assert sha(f) == info["packages"][f.name]["sha256"]
    for f in (VIDEO, STILL, REPORT, FILM):
        assert sha(f) == info["files"][f.name]
    assert collect() == read(DATA)
    replay = read(E / "replay.json")
    for case, record in replay["studies"].items():
        for name, digest in record["files"].items():
            assert sha(E / "studies" / case / name) == digest, (case, name)
    for path, check in replay["measurements"].items():
        assert check["values_equal"] and sha(E / path) == check["sha256"], path
    for p in (
        ROOT / "examples/v3/project.json",
        ROOT / "examples/v31/project.json",
        ROOT / "astra_modeler/demo/surface/project.json",
        ROOT / "astra_modeler/demo/character/project.json",
    ):
        d = read(p)
        for r in d["references"] + [s for req in d.get("requests", []) for s in req["sources"]]:
            src = (p.parent / r["image"]).resolve()
            assert src.is_relative_to(ROOT) and sha(src) == r["sha256"], src
    # Confirm the report embeds the very copy of the movie that shipped.
    import base64

    text = REPORT.read_text(encoding="utf8")
    b64 = text.split('src="data:video/mp4;base64,', 1)[1].split('"', 1)[0]
    assert hashlib.sha256(base64.b64decode(b64, validate=True)).hexdigest() == sha(VIDEO)
    assert not any(t in text for t in ('src="http', "/workspace/" + "astra/"))
    if blender:
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "result"
            subprocess.run(
                [
                    blender,
                    "--background",
                    "--factory-startup",
                    "--disable-autoexec",
                    "--python-exit-code",
                    "1",
                    "-P",
                    str(ROOT / "tests/v31/check_stage.py"),
                    "--",
                    str(FILM),
                    str(out),
                ],
                cwd=ROOT,
                check=True,
            )
            recorded = read(E / "stage/film-weights.json")
            actual = json.loads((out / "checks.json").read_text(encoding="utf8"))
            for k in ("meshes", "bones", "vertices", "weighted_bones", "max_links"):
                assert actual[k] == recorded[k], k
    print("EXTRACTED KIT PASS", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender", help="Optional trusted Blender executable to re-open and check the model")
    args = p.parse_args()
    check(args.blender)
