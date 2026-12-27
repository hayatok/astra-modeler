# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the 0.2 -> 0.3 user path with a temporary extension repository and preferences."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEGACY = "c1759e52d76b2e8cb48535012b1d1ac4792f89584982bdc04e2e4dc289d0271f"
CHARACTER = "09a97f89135b8f36744d58b12f8abc285428d7b866a2e9b2330ff8f45de72d08"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(mode, root):
    import bpy

    c = bpy.context
    file = root / "active source.blend"
    assert root == Path(os.environ["BLENDER_USER_CONFIG"]).parent
    installed = [a.module for a in c.preferences.addons if a.module.endswith(".astra_modeler")]
    assert len(installed) == 1
    from_character = os.environ.get("ASTRA_MIGRATE_FROM") == "0.3.0"
    if mode == "capture":
        assert hasattr(c.scene, "astra_workspace")
        assert hasattr(c.scene, "astra_character") == from_character
        if from_character:
            assert not hasattr(c.scene, "astra_surface")
            c.scene.astra_character.name = "Dawn"
            c.scene.astra_character.part = "head"
            c.scene.astra_character.quality = "draft"
        w = c.scene.astra_workspace
        w.depth_from = "front"
        w.project = "//reference/set.json"
        s = c.scene.astra
        s.size = 144
        s.view = "front"
        s.mode = "face"
        s.geometry = "base"
        s.radius = 0.875
        s.folder = str(root / "old sessions")
        assert bpy.ops.astra.capture() == {"FINISHED"}
        s.x, s.y = 72, 72
        assert bpy.ops.astra.pick() == {"FINISHED"}
        assert s.summary and s.token
        print("CAPTURED", s.summary, flush=True)
        data = dict(baseline=s.baseline, source=s.source, summary=s.summary, token=s.token)
        bpy.ops.wm.save_as_mainfile(filepath=str(file), compress=True)
        (root / "expected.json").write_text(json.dumps(data), encoding="utf8")
    elif mode == "migrated":
        bpy.ops.wm.open_mainfile(filepath=str(file), use_scripts=False, load_ui=False)
        c.view_layer.update()
        if from_character:
            old = c.scene.astra_character
            assert (old.name, old.part, old.quality) == ("Dawn", "head", "draft")
            assert hasattr(c.scene, "astra_surface")
            assert not hasattr(c.scene.astra_surface, "example") and not c.scene.astra_surface.guide
            print("RESTORED Character settings and new surface controls", flush=True)
        s = c.scene.astra
        assert (s.size, s.view, s.mode, s.geometry, s.radius, s.x, s.y) == (
            144,
            "front",
            "face",
            "base",
            0.875,
            72,
            72,
        )
        expected = json.loads((root / "expected.json").read_text(encoding="utf8"))
        for key, val in expected.items():
            assert getattr(s, key) == val, key
        assert bpy.ops.astra.pick() == {"FINISHED"}
        assert s.summary == expected["summary"] and s.token == expected["token"]
        print("RESTORED", s.summary, flush=True)
        w = c.scene.astra_workspace
        assert w.depth_from == "front" and w.project == "//reference/set.json"
        w.project = ""
        w.depth_from = ""
        assert bpy.ops.astra.inspect(action="audit") == {"FINISHED"}
        assert Path(w.latest, "diagnostics.json").is_file()
        w.recipe = str(ROOT / "examples/inputs/variants.json")
        assert Path(w.recipe).is_file()
        assert s.baseline == expected["baseline"]
        r = c.scene.astra_character
        r.name = "Restored"
        r.part = "hand"
        r.quality = "draft"
        r.guarded = True
        assert bpy.ops.astra.character(action="create") == {"FINISHED"}
        assert "Restored.Hand.L.Skin" in bpy.data.objects
        assert bpy.ops.astra.character(action="inspect") == {"FINISHED"}
        assert "All" in r.status
        print("OLD_SELECTION_AND_NEW_INSPECTION_OK", bpy.app.version_string, flush=True)
    else:
        raise ValueError(mode)


def test():
    previous = os.environ.get("ASTRA_MIGRATE_FROM", "0.2.0")
    expected = {"0.2.0": LEGACY, "0.3.0": CHARACTER}[previous]
    old = ROOT / f"tests/fixtures/astra_modeler-{previous}.zip"
    if not old.is_file():
        old = ROOT / f"dist/astra_modeler-{previous}.zip"
    assert sha(old) == expected
    version = tomllib.loads((ROOT / "astra_modeler/blender_manifest.toml").read_text())["version"]
    new = ROOT / f"dist/astra_modeler-{version}.zip"
    user = os.environ.get("BLENDER", "blender")
    with tempfile.TemporaryDirectory() as parent:
        tmp = Path(parent).resolve() / "Astra migration"
        tmp.mkdir()
        env = {
            **os.environ,
            "BLENDER_USER_CONFIG": str(tmp / "config"),
            "BLENDER_USER_EXTENSIONS": str(tmp / "extensions"),
            "BLENDER_USER_SCRIPTS": str(tmp / "scripts"),
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
        }
        for k in ("config", "extensions", "scripts"):
            (tmp / k).mkdir()

        def run(*args):
            p = subprocess.run(
                [user, "--background", "--disable-autoexec", *map(str, args)],
                env=env,
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf8",
                errors="replace",
                timeout=240,
            )
            if p.returncode:
                print(p.stdout, p.stderr, flush=True)
                p.check_returncode()
            for line in p.stdout.splitlines():
                if line.startswith(
                    ("CAPTURED ", "RESTORED ", "OLD_SELECTION_AND_NEW_INSPECTION_OK", "STATUS ")
                ):
                    print(line, flush=True)

        for job, archive in [("capture", old), ("migrated", new)]:
            run("--command", "extension", "install-file", "-r", "user_default", "-e", archive)
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():
                    path = tmp / "extensions/user_default/astra_modeler" / name
                    assert path.is_file() and path.read_bytes() == z.read(name), name
            run("--python-exit-code", 1, "--python", Path(__file__).resolve(), "--", job, tmp)
            if job == "capture":
                saved = {p: sha(p) for p in (tmp / "old sessions").rglob("*") if p.is_file()}
                saved[tmp / "active source.blend"] = sha(tmp / "active source.blend")
        for path, before in saved.items():
            assert sha(path) == before, path
        print("UPGRADE PASS", sha(old), sha(new), len(saved), "original files unchanged", flush=True)


if __name__ == "__main__":
    if "--" in sys.argv:
        args = sys.argv[sys.argv.index("--") + 1 :]
        stage(args[0], Path(args[1]).resolve())
    else:
        test()
