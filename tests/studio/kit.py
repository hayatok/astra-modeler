# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual ZIPs in a temporary directory with no OpenAI key or human votes."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def test(archive):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "保存先 日本語"
        root.mkdir()
        tools = root / "配布 06"
        with zipfile.ZipFile(archive) as z:
            assert not z.testzip()
            z.extractall(tools)
        (agent,) = tools.rglob("agent.py")
        hashes = {file: sha(file) for file in tools.rglob("*") if file.is_file()}
        home = agent.parent
        inputs = Path(temp) / "資料"
        shutil.copytree(Path(__file__).resolve().parents[2] / "examples/inputs", inputs)
        assert not (home / "demo").exists()
        assert (home / "STUDIO-ja.md").is_file() and (home / "DECISIONS-ja.md").is_file()
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONPATH", "ASTRA_TEST_ROOT") and not k.upper().startswith("OPENAI_")
        }
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        def cli(*args, reject=False):
            assert "--live" not in args
            p = subprocess.run(
                [sys.executable, str(agent), *map(str, args)],
                env=env,
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            if reject:
                assert p.returncode != 0, p.stdout
                return None
            if p.returncode:
                raise RuntimeError(p.stderr[-1500:])
            return json.loads(p.stdout)

        cli("character", "--part", "head", "--quality", "draft", "-o", "初稿")
        study = cli(
            "studio",
            "--recipe",
            "初稿/recipe.json",
            "--part",
            "hair",
            "--views",
            "front",
            "left",
            "right",
            "full",
            "upper_l",
            "steep_r",
            "--direction",
            "plus",
            "--size",
            144,
            "--samples",
            1,
            "-o",
            "比較",
        )
        assert study["checks"] == {"base": True, "plus": True}
        assert (root / "比較/index.html").is_file()
        page = (root / "比較/index.html").read_text(encoding="utf-8")
        payload = json.loads(page.split("const review=")[1].split(";\nconst get=")[0])
        saved = json.loads((root / "比較/studio.json").read_text(encoding="utf-8"))
        assert payload["ids"] == [c["id"] for c in saved["candidates"]]
        assert payload["passed"] == [c["id"] for c in saved["candidates"] if c["passed"]]
        assert 'id="identity" hidden' in page and "案名を確認" in page
        checks = json.loads((root / "比較/base/inspection.json").read_text(encoding="utf-8"))
        assert {v.get("pitch", 0) for v in checks["visibility"]} == {0, 35, 45}
        plan = cli("judge", "比較", "--reference", inputs / "character/reference.png", "-o", "計画")
        assert plan["calls"] == 0 and plan["planned_calls"] == 4 and not plan["live"]
        cli("judge", "比較", "--expect", plan["plan_id"], "-o", "変更", reject=True)
        assert not (root / "変更").exists()
        # Fabricated for a round-trip check only. Never write a profile outside this temporary folder.
        vote = dict(format="astra-ballot-1", study=study["id"], a="plus", b="base", choice="A")
        (root / "テスト.json").write_text(json.dumps(vote), encoding="utf-8")
        preferred = cli("prefer", "比較", "--ballot", "テスト.json", "-o", "選択")
        assert preferred["selected"] == "plus"
        profile = cli("profile", "選択/profile.json")
        assert (
            profile["count"] == 1
            and profile["held_out"] == 0
            and profile["parts"]["hair"]["direction"] == 0
        )
        cli(
            "prefer",
            "比較",
            "--profile",
            "選択/profile.json",
            "--id",
            "plus",
            "--choice",
            "original",
            "-o",
            "重複",
            reject=True,
        )
        result = cli(
            "refine",
            "--profile",
            "選択/profile.json",
            "--recipe",
            "選択/best/recipe.json",
            "--parts",
            "face",
            "--direction",
            "plus",
            "--size",
            144,
            "--samples",
            1,
            "--save",
            "テスト.blend",
            "-o",
            "反復",
        )
        assert not result["live"] and result["usage"]["calls"] == 0
        assert result["initial"] == result["final"] and result["steps"][0]["action"] == "manual_review"
        saved = root / "テスト.blend"
        before = sha(saved)
        report = cli(
            "verify",
            saved,
            "--study",
            "比較",
            "--id",
            "plus",
            "--views",
            "front",
            "left",
            "right",
            "upper_l",
            "--require-pass",
            "-o",
            "検査",
        )
        assert report["stage"] == "from_reopened_meshes" and report["status"] == "pass"
        assert (root / "検査/index.html").is_file() and (root / "検査/inspect.md").is_file()
        cli("verify", saved, "--study", "比較", "--id", "base", "-o", "別案", reject=True)
        assert sha(saved) == before
        assert all(sha(p) == s for p, s in hashes.items())
        assert not list(root.rglob(".astra-*"))
        print("STUDIO ZIP PASS", archive.name, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) >= 2
    for arg in sys.argv[1:]:
        test(Path(arg).resolve())
