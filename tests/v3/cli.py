# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise both packaged CLIs from a non-ASCII working directory, without a source checkout."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path


def run(package):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "造形の試験 03"
        folder.mkdir()
        with zipfile.ZipFile(package) as archive:
            assert not archive.testzip()
            archive.extractall(folder / "工具")
        (agent,) = (folder / "工具").rglob("agent.py")
        inputs = Path(tmp) / "資料"
        shutil.copytree(Path(__file__).resolve().parents[2] / "examples/inputs", inputs)
        assert not (agent.parent / "demo").exists()
        example = inputs / "character"
        assert (agent.parent / "CHARACTER-ja.md").is_file()
        assert (agent.parent / "character" / "board.html").is_file()
        if "codex" in package.name:
            txt = (agent.parents[2] / "SKILL.md").read_text(encoding="utf8")
            version = tomllib.loads((agent.parent / "blender_manifest.toml").read_text())["version"]
            assert f"# Astra Modeler {version}" in txt and "trace" in txt

        def load(path):
            return json.loads((folder / path).read_text(encoding="utf8"))

        def put(path, data):
            (folder / path).write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")

        def cli(label, *args, error=None):
            result = subprocess.run(
                [sys.executable, str(agent), *map(str, args), "-o", label],
                cwd=folder,
                capture_output=True,
                text=True,
                encoding="utf8",
                errors="replace",
                timeout=300,
            )
            if error is not None:
                assert result.returncode != 0 and error in result.stderr + result.stdout, (label, result)
                assert not (folder / label).exists()
            else:
                if result.returncode:
                    print(result.stderr[-1800:], result.stdout[-900:], flush=True)
                result.check_returncode()
                return json.loads(result.stdout)

        project = example / "project.json"
        start = "初稿.blend"
        cli(
            "setup",
            "character",
            "--part",
            "face",
            "--name",
            "Alba",
            "--origin",
            "0",
            "0",
            "8.9",
            "--quality",
            "draft",
        )
        cli(
            "make",
            "build",
            "--recipe",
            "setup/recipe.json",
            "--project",
            "setup/project.json",
            "--save",
            start,
            "--require-pass",
        )
        checksum = hashlib.sha256((folder / start).read_bytes()).digest()
        common = ("trace", start, "--name", "Alba", "--project", project)
        assert not cli("board", *common, "--ids", "face")["proposed"]
        guide = load("board/guide.json")
        guide["marks"] = load(example / "trace-face.json")["marks"]
        put("draw.json", guide)
        cli("stale", *common, "--guide", "draw.json", error="another recipe")
        ok = cli("draw", *common, "--ids", "face", "--guide", "draw.json")
        assert ok["proposed"] and ok["before_rms_px"] > ok["after_rms_px"]
        assert len(ok["depth_ambiguous"]) == 17 and not ok["conflicts"]
        assert set(ok["checks"].values()) == {"pass"}
        cli(
            "preview", "variants", start, "--recipe", "draw/variants.json", "--project", "draw/project.json"
        )
        assert load("preview/variants.json")["candidates"][1]["id"] == "traced"
        cli(
            "choose",
            "choose",
            start,
            "--source",
            "preview",
            "--id",
            "traced",
            "--require-pass",
            "--save",
            "pose.blend",
        )
        cli("settings", "character", "pose.blend", "--name", "Alba")
        assert load("settings/recipe.json")["character"][0]["face"]["gaze"] != [0, 0]
        cli("bad", "character", start, "--name", "Alba", "--part", "hand", error="own settings")
        assert hashlib.sha256((folder / start).read_bytes()).digest() == checksum
        cli("hand", "character", "--part", "hand", "--name", "指", "--quality", "draft")
        cli("palm", "build", "--recipe", "hand/recipe.json", "--save", "hand.blend")
        put("tip.json", {"L": {"Index": [-0.214, None, -0.62]}})
        result = cli("tips", "fingertips", "hand.blend", "--guide", "tip.json", "--name", "指")
        m = result["measurements"][0]
        assert m["observations"] == 2 and m["after_rms"] < m["before_rms"]
        assert not list(folder.rglob(".astra-*"))
        print("CHARACTER ZIP PASS", package.name, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) == 3
    for candidate in sys.argv[1:]:
        run(Path(candidate).resolve())
