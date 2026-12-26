# SPDX-License-Identifier: GPL-3.0-or-later
"""Black-box ZIP tests for both the extension and its Codex skill."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(target, obj):
    target.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf8")
    return target


def load(target):
    return json.loads(Path(target).read_text(encoding="utf8"))


def test(package):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "3D モデル test"
        root.mkdir()
        with zipfile.ZipFile(package) as z:
            assert z.testzip() is None
            z.extractall(root / "ツール")
        agent = next((root / "ツール").rglob("agent.py"))
        assert (agent.parent / "blender_manifest.toml").is_file()
        print("TESTING", package.name, agent.relative_to(root), flush=True)
        log = []

        def cmd(out, *args, fail=None):
            dest = root / out
            proc = subprocess.run(
                [sys.executable, str(agent), *map(str, args), "-o", str(dest)],
                cwd=root,
                env={**os.environ, "PYTHONUTF8": "1"},
                capture_output=True,
                encoding="utf8",
                errors="replace",
                timeout=240,
            )
            if fail:
                assert proc.returncode and fail.lower() in proc.stderr.lower(), (
                    args,
                    proc.stdout,
                    proc.stderr,
                )
                if fail != "new output":
                    assert not dest.exists()
                log.append("Blocked " + out)
                print(log[-1], flush=True)
                return
            assert proc.returncode == 0, (proc.stdout, proc.stderr)
            r = json.loads(proc.stdout)
            assert dest.is_dir() and str(dest) == r["output"]
            log.append("Passed " + out)
            print(log[-1], flush=True)
            return r

        src = root / "組立 1.blend"
        ring = dict(
            kind="loft",
            name="Body",
            path=[[0, 0, -0.1], [0, 0, 0.1]],
            radius=0.55,
            sides=24,
            color="#546190",
        )
        dot = dict(
            kind="sweep",
            name="Badge",
            path=[[0.71, -0.02, 0], [0.71, 0.02, 0]],
            radius=0.17,
            sides=32,
            color="D8A348",
            metallic=0.61,
        )
        recipe = write(root / "recipe.json", dict(shapes=[ring, dot]))
        m = cmd("build", "build", "--recipe", recipe, "--save", src)
        assert src.is_file() and m["created"] == 2
        seal = sha(src)
        image = Path(m["preview"])
        primary = sha(image)
        init = cmd(
            "project",
            "reference",
            "init",
            image,
            "--subject",
            "Studio case",
            "--id",
            "drawing",
            "--view",
            "iso",
        )
        project = load(init["project"])
        project["parts"] = {
            "handle": dict(
                label="留め具",
                objects="Badge",
                isolate=True,
                priority=5,
                request=dict(kind="isolated", view=dict(yaw=135, pitch=-18), reason="underside"),
            )
        }
        project["review"] = [
            dict(id="cap", objects="@handle", views=["front", "iso"], modes=["clay", "visibility"], size=96)
        ]
        project["checks"] = [
            dict(id="match", kind="center", a="@handle", b="Body", axes="x", tolerance=0.01)
        ]
        p = write(root / "project" / "local.json", project)

        def proj(out, *args, **kw):
            return cmd(out, *args, "--project", p, **kw)

        assert proj("inventory", "inventory", src)["mesh_count"] == 2
        depth = cmd(
            "depth", "reference", "analyze", src, "--project", init["project"], "--depth-from", "drawing"
        )
        assert depth["reference_requests"][0]["depth_from"] == "drawing"
        assert depth["coverage"]["_all"]["depth"]["angle_degrees"] >= 30
        cmd(
            "depth-invalid",
            "reference",
            "analyze",
            "--project",
            init["project"],
            "--depth-from",
            "missing",
            fail="approved image ID",
        )
        assert proj("diag1", "diagnose", src)["failed"] == ["match"]
        a = proj("align1", "align", src)
        cmds = proj("review", "review", src)
        assert (root / "review" / cmds["parts"]["cap"]).exists()
        request = cmds["reference_requests"][0]
        assert request["kind"] == "isolated" and request["view"]["yaw"] == 135
        assert "underside" in request["reason"]
        assert "underside" in request["suggested_prompt"]
        regions = cmd("regions", "reference", "regions", image)
        assert regions["sha256"] == primary and regions["suggested_crops"] == []
        assert load(root / "regions/regions.json")["dimensions"] == regions["dimensions"]
        again = proj("queue", "reference", "analyze", src)
        assert request["id"] == again["reference_requests"][0]["id"]
        assert Path(again["inputs"]["drawing"]).is_file()
        brief = proj("pack", "reference", "pack", "--queue", cmds["queue"], "--request", request["id"])
        with zipfile.ZipFile(brief["archive"]) as archive:
            assert archive.testzip() is None and len(archive.namelist()) == 5
            assert json.loads(archive.read("brief.json"))["request"]["id"] == request["id"]
            assert archive.read("originals/01.png") == image.read_bytes()
        generated = root / "review" / "cap" / "v1-clay.png"
        pending = proj(
            "pending",
            "reference",
            "add",
            generated,
            "--queue",
            cmds["queue"],
            "--request",
            request["id"],
            "--id",
            "reply",
        )
        assert pending["pending"] == ["reply"]
        # Catch a common transcription error before accepting a sheet as a numeric source.
        bad = load(pending["project"])
        bad["references"][-1].update(status="accepted", purpose="measurement", camera_confirmed="false")
        path = write(Path(pending["project"]).with_name("wrong-flag.json"), bad)
        cmd("bad-flag", "reference", "check", "--project", path, fail="camera_confirmed")
        restricted = load(p)
        restricted["coverage"] = dict(allow_isolation=False)
        del restricted["parts"]["handle"]["request"]
        path = write(p.with_name("wrong-mode.json"), restricted)
        cmd("bad-mode", "reference", "analyze", "--project", path, fail="allow_isolation")
        waiting = cmd("deferred", "reference", "analyze", src, "--project", pending["project"])
        assert len(waiting["reference_requests"]) == 0
        rejected = cmd("rejected", "reference", "reject", "reply", "--project", pending["project"])
        assert rejected["rejected"] == ["reply"]
        retry = cmd(
            "retry",
            "reference",
            "retry",
            "reply",
            src,
            "--project",
            rejected["project"],
            "--feedback",
            "留め具の内側を見せる",
        )
        correction = retry["reference_requests"][0]
        assert correction["retry_of"] == request["id"]
        assert "留め具の内側を見せる" in correction["suggested_prompt"]
        assert (root / "retry" / correction["guide"]).is_file()
        replacement = cmd(
            "replacement",
            "reference",
            "add",
            root / "review" / "cap" / "v2-clay.png",
            "--project",
            rejected["project"],
            "--id",
            "fixed",
            "--queue",
            retry["queue"],
            "--request",
            correction["id"],
        )
        assert replacement["pending"] == ["fixed"] and replacement["rejected"] == ["reply"]
        accepted = cmd(
            "accepted", "reference", "accept", "reply", "--project", pending["project"], "--confirm-camera"
        )
        assert accepted["valid"] == ["drawing", "reply"]
        r = cmd("consistency", "reference", "check", "--project", accepted["project"])
        assert not r["conflicts"]
        good = dict(targets="@handle", align_to="Body", axes="x")
        bad = dict(targets="@handle", move=[0.1, 0, 0])
        options = write(
            root / "候補.json",
            dict(
                views=["front", "iso"],
                size=128,
                variants=[dict(id="wrong", steps=[bad]), dict(id="center", steps=[good])],
            ),
        )
        choice = proj("options", "variants", src, "--recipe", options)
        assert len(choice["alternatives"]) == 3
        front = dict(view="front", center=[0, 0, 0], scale=88, width=128, height=128, distance=8)
        cfg = dict(
            frames=[
                dict(front, focus="Body"),
                dict(front, focus="@handle", center=[0.71, 0, 0], context=False),
            ],
            variants=[dict(id="center", steps=[good])],
        )
        details = write(root / "detail.json", cfg)
        res = proj("details", "variants", src, "--recipe", details)
        before, after = load(res["manifest"])["candidates"]
        assert not before["warnings"] and [w["view"] for w in after["warnings"]] == [2]
        cfg["frames"][1].update(context="false")
        write(details, cfg)
        proj("detail-invalid", "variants", src, "--recipe", details, fail="context must be")
        cmd(
            "failed-check",
            "choose",
            src,
            "--source",
            "options",
            "--id",
            "wrong",
            "--require-pass",
            "--save",
            "bad.blend",
            fail="required checks",
        )
        assert not (root / "bad.blend").exists()
        final = root / "組立 2.blend"
        m = cmd(
            "choose",
            "choose",
            src,
            "--source",
            "options",
            "--id",
            "center",
            "--save",
            final,
            "--require-pass",
        )
        assert m["saved"] == str(final)
        assert not proj("diag2", "diagnose", final, "--checks-only")["failed"]
        cmd("stale", "choose", final, "--source", "options", "--id", "center", fail="Stale variants")
        cmd(
            "write-block",
            "choose",
            src,
            "--source",
            "options",
            "--id",
            "center",
            "--save",
            src,
            fail="new .blend",
        )
        cmd("no-rules", "build", "--recipe", recipe, "--require-pass", fail="at least one")
        lock = proj("align2", "align", final, "--lock", a["report"])
        assert lock["references"]["drawing"]["calibration"]["method"] == "locked"
        direct = write(root / "step.json", dict(steps=[good]))
        transformed = proj("replay", "transform", src, "--recipe", direct, "--require-pass")
        assert not transformed["saved"] and transformed["signature"] == m["signature"]
        cmd("build", "build", "--recipe", recipe, fail="new output")
        bad_steps = write(root / "bad.json", dict(steps=[good, dict(targets="X404", move=[1, 0, 0])]))
        proj(
            "partial",
            "transform",
            src,
            "--recipe",
            bad_steps,
            "--save",
            "bad.blend",
            fail="matches no visible",
        )
        assert not (root / "bad.blend").exists()
        unsafe = dict(
            targets="Body",
            scale=[1.5, 1, 1],
            followers=[dict(targets="Badge", mode="field", max_shape_error=1e-5)],
        )
        guard = write(root / "guard.json", dict(steps=[unsafe]))
        cmd("deform", "transform", src, "--recipe", guard, fail="shape error")
        unsafe["followers"][0]["mode"] = "rigid"
        write(guard, dict(steps=[unsafe]))
        protected = cmd("preserved", "transform", src, "--recipe", guard)
        assert protected["largest_follower_change"]["shape_error"]["maximum"] < 1e-5
        assert sha(src) == seal and sha(image) == primary
        assert not [f for f in root.rglob(".astra-*")]
        print("ZIP PASS", len(log), package.name, flush=True)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        test(Path(path).resolve())
