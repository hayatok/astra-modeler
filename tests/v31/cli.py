# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify standalone unpacked surface tools on both sides of the user / agent hand-off."""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def read(file):
    return json.loads(file.read_text(encoding="utf8"))


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def test(archive):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "夜明け 03"
        root.mkdir()
        package = root / "ツール 日本語"
        with zipfile.ZipFile(archive) as z:
            assert not z.testzip()
            z.extractall(package)
        (agent,) = package.rglob("agent.py")
        home = agent.parent
        if "codex" in archive.name:
            skill = (home.parents[1] / "SKILL.md").read_text(encoding="utf8")
            manifest = (home / "blender_manifest.toml").read_text(encoding="utf8")
            version = re.search('^version = "([^"]+)"', manifest, re.M).group(1)
            assert all(
                s in skill for s in ("# Astra Modeler " + version, "SURFACE-ja.md", "reference blueprint")
            )
        assert (home / "SURFACE-ja.md").is_file()
        inputs = root / "検査用の入力"
        shutil.copytree(Path(__file__).resolve().parents[2] / "examples/inputs", inputs)
        assert not (home / "demo").exists()
        demo = inputs / "surface"
        original = inputs / "character/project.json"
        project = demo / "project.json"
        refs = {r["id"]: r for r in read(project)["references"]}
        assert sum(r.get("trust") == "generated" for r in refs.values()) == 4
        hashes = {p: sha(p) for p in package.rglob("*") if p.is_file()}

        def cli(out, *args, reject=False):
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            env.pop("ASTRA_TEST_ROOT", None)
            p = subprocess.run(
                [sys.executable, str(agent), *map(str, args), "-o", out],
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf8",
                env=env,
                timeout=360,
            )
            if reject:
                assert p.returncode and not (root / out).exists(), p.stdout[-1800:]
                return p.stdout + p.stderr
            assert not p.returncode, (args, p.stdout[-1200:], p.stderr[-1200:])
            print("OK", out, archive.name, flush=True)
            return json.loads(p.stdout)

        args = ("--project", original, "--kind", "normal", "--part", "face", "--ids", "face")
        req = cli("依頼", "reference", "blueprint", *args)
        (item,) = req["reference_requests"]
        assert item["kind"] == "normal" and "RGB" in item["suggested_prompt"]
        cli(
            "資料",
            "reference",
            "pack",
            "--project",
            original,
            "--queue",
            req["queue"],
            "--request",
            item["id"],
        )
        (bundle,) = (root / "資料").rglob("*.zip")
        with zipfile.ZipFile(bundle) as z:
            assert not z.testzip()
            assert sum(k.lower().endswith(".png") for k in z.namelist()) >= 1
        pending = cli(
            "登録",
            "reference",
            "add",
            demo / "drawings/face.png",
            "--project",
            original,
            "--id",
            "aux-face",
            "--queue",
            req["queue"],
            "--request",
            item["id"],
        )
        cfg = read(demo / "face.json")
        cfg.update(part="portrait", quality="draft")
        guide = root / "顔.json"
        guide.write_text(json.dumps(cfg), encoding="utf8")
        err = cli("未確認", "surface", "--project", pending["project"], "--guide", guide, reject=True)
        assert "Review the reference" in err, err[-1200:]
        approved = cli(
            "回答",
            "reference",
            "accept",
            "aux-face",
            "--project",
            pending["project"],
            "--notes",
            "既知のサンプルを確認。顔の構造のみ。",
        )
        ref = read(Path(approved["project"]))["references"][-1]
        assert ref["status"] == "accepted" and ref["purpose"] == "structure"
        scan = cli("診断", "surface", "--project", project, "--guide", demo / "scan-normal_sheet.json")
        assert scan["blocked"] and not scan["proposed"] and not (root / "診断/recipe.json").exists()
        fit = cli("候補", "surface", "--project", approved["project"], "--guide", guide)
        assert fit["proposed"] and not fit["blocked"]
        assert fit["normal_angle_deg"][0] > fit["normal_angle_deg"][1]
        assert all(v == "pass" for v in fit["checks"].values())
        model = root / "造形.blend"
        cli(
            "構築",
            "build",
            "--project",
            fit["project"],
            "--recipe",
            fit["recipe"],
            "--require-pass",
            "--save",
            model,
        )
        stamp = sha(model)
        stage = cli(
            "仕上げ",
            "finish",
            model,
            "--name",
            "Lyra",
            "--style",
            "cel",
            "--save",
            "別シーン.blend",
            "--shots",
            "front",
            "--height",
            144,
            "--samples",
            2,
        )
        assert (root / "別シーン.blend").is_file() and sha(model) == stamp
        png = Path(stage["images"][0]).read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", png[16:24])[1] == 144
        assert read(Path(stage["report"]))["style"] == "cel"
        assert all(sha(p) == expected for p, expected in hashes.items())
        assert not list(root.rglob(".astra-*"))
        print("SURFACE ZIP PASS", archive.name, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) >= 2
    for arg in sys.argv[1:]:
        test(Path(arg).resolve())
