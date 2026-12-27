# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with the OpenCV venv. Exercise the unpacked extension and/or Codex CLI."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test(path):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        package = root / "Astra テスト"
        with zipfile.ZipFile(path) as z:
            assert not z.testzip()
            z.extractall(package)
        cli = next(package.rglob("agent.py"))
        src = cli.parent
        inputs = Path(tmp) / "資料"
        shutil.copytree(Path(__file__).resolve().parents[2] / "examples/inputs", inputs)
        assert not (src / "demo").exists()
        demo = inputs
        recipe = demo / "character/courier.json"
        project = demo / "character/project.json"
        guide = demo / "fit/hair.json"
        hashes = {f: hash_file(f) for f in package.rglob("*") if f.is_file()}

        def run(*argv, fail=None):
            p = subprocess.run(
                [sys.executable, str(cli), *map(str, argv)],
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600,
                env={k: v for k, v in os.environ.items() if not k.upper().startswith("OPENAI_")},
            )
            if fail:
                assert p.returncode != 0 and fail in p.stderr, (p.stdout[-250:], p.stderr[-650:])
                return None
            assert p.returncode == 0, p.stderr[-1000:]
            return json.loads(p.stdout)

        print("FIT KIT", path.name, flush=True)
        run("fit-guide", "--project", project, "--refs", "face", "front", "-o", "入力")
        assert (root / "入力/index.html").is_file()
        args = ["fit", "--recipe", recipe, "--project", project, "--guide", guide]
        run(*args, "--backend", "opencv", "--suggest", "--stability", "-o", "計測")
        out = root / "計測"
        result = read(out / "fit.json")
        assert result["backend"]["opencv"]
        assert result["candidates"][0]["checks"] and len(result["candidates"]) == 4
        assert not result["candidates"][1]["eligible"]
        base, full, half, quarter = result["candidates"]
        assert len(base["rig"]["parents"]) == 146 and base["rig"]["preserve"]
        assert len(full["rig"]["parents"]) == 146 and full["rig_delta"]["status"] == "changed"
        assert half["stability"]["passes"] == 9 and not half["eligible"]
        assert "rig_hierarchy_changed" in half["reasons"]
        assert half["rig_delta"]["removed"] == ["Hair.Crest.A", "Hair.Crest.B"]
        assert quarter["eligible"] and quarter["stability"]["passes"] == 9
        assert quarter["rig"]["parents"] == base["rig"]["parents"]
        plan = read(out / "plan.json")
        assert [c["id"] for c in plan["candidates"]] == ["r1-quarter"], plan
        assert plan["report"] == result["id"]
        assert (out / "index.html").is_file()
        original = hash_file(out / "fit.json")
        run(*args, "-o", out, fail="new output folder")
        assert hash_file(out / "fit.json") == original
        (root / "edited.json").write_text(
            json.dumps({"format": "astra-fit-masks-1", "stamp": "stale", "masks": {}})
        )
        run(*args, "--corrections", "edited.json", "-o", "stale", fail="Corrections are stale")
        run(*args, "--plan", out / "plan.json", "-o", "再検査")
        second = root / "再検査"
        assert read(second / "fit.json")["backend"]["name"] == "builtin"
        assert read(second / "plan.json")["candidates"] == plan["candidates"]
        pair = run("fit-compare", out, second, "-o", "比較")
        assert all(abs(d["contour_px"]) < 0.0001 and d["iou"] == 0 for d in pair["changes"].values())
        assert (root / "比較/index.html").is_file()
        damaged = second / "base/fringe.mask.png"
        damaged.write_bytes(b"damaged")
        run("fit-compare", out, second, "-o", "broken", fail="changed comparison asset")
        run(
            "studio",
            "--recipe",
            recipe,
            "--part",
            "hair",
            "--plan",
            out / "plan.json",
            "--size",
            "128",
            "--samples",
            "1",
            "--views",
            "front",
            "right",
            "-o",
            "採用",
        )
        study = read(root / "採用/studio.json")
        assert [c["id"] for c in study["candidates"]] == ["base", "r1-quarter"]
        assert study["candidates"][1]["recipe_id"] == quarter["recipe_id"]
        assert study["candidates"][1]["passed"]
        # Repeat with two explicitly permitted controls, then check the saved stage against the plan.
        run(
            *args,
            "--backend",
            "opencv",
            "--suggest",
            "--flow",
            "--locks",
            "Crest",
            "Wispy",
            "--stability",
            "-o",
            "追跡",
        )
        tracked = read(root / "追跡/fit.json")
        assert tracked["solver"] == "contour_flow" and tracked["selected_locks"] == ["Crest", "Wispy"]
        chosen = read(root / "追跡/plan.json")["candidates"][0]["id"]
        source = root / "追跡" / chosen / "recipe.json"
        run(
            "build",
            "--recipe",
            source,
            "--project",
            root / "採用/base/project.json",
            "--require-pass",
            "--save",
            "選択.blend",
            "-o",
            "原型",
        )
        run(
            "finish",
            "選択.blend",
            "--name",
            "Lyra",
            "--style",
            "cel",
            "--rig",
            "--height",
            "384",
            "--samples",
            "1",
            "--shots",
            "portrait",
            "--save",
            "完成.blend",
            "-o",
            "仕上げ",
        )
        original_file = hash_file(root / "完成.blend")
        run(
            "fit-recheck",
            "完成.blend",
            "--name",
            "Lyra",
            "--project",
            project,
            "--guide",
            guide,
            "--backend",
            "opencv",
            "--study",
            "追跡",
            "-o",
            "仕上げ検査",
        )
        checked = read(root / "仕上げ検査/recheck.json")
        assert checked["candidate"] == chosen and checked["reports"]["study"] == tracked["id"]
        assert checked["stage"]["rigs"][0]["count"] == 146 and checked["stage"]["ink"]["count"] == 179
        assert checked["file"] == original_file == hash_file(root / "完成.blend")
        assert (root / "仕上げ検査/index.html").is_file()
        wrong = read(recipe)
        wrong["character"][0]["name"] = "New"
        (root / "wrong.json").write_text(json.dumps(wrong), encoding="utf-8")
        run(
            "studio",
            "--recipe",
            "wrong.json",
            "--part",
            "hair",
            "--plan",
            out / "plan.json",
            "-o",
            "mismatch",
            fail="another recipe",
        )
        for name in ("mismatch", "broken", "stale"):
            assert not (root / name).exists()
        assert not list(root.rglob(".astra-*"))
        assert all(hash_file(f) == v for f, v in hashes.items())
        print("FIT KIT PASS", path.name, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) > 1
    for item in sys.argv[1:]:
        test(Path(item).resolve())
