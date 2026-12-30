# SPDX-License-Identifier: GPL-3.0-or-later
"""Install, enable, restart and exercise the extension using a temporary Blender user directory."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

CHECK = """
import bpy, addon_utils, sys, json
from pathlib import Path
name="bl_ext.user_default.astra_modeler"
assert addon_utils.check(name)==(True,True), addon_utils.check(name)
scene=bpy.context.scene
path=Path(sys.modules[name].__file__).parent
assert (path/"atelier"/"player.html").is_file()
assert (path/"atelier"/"impression.html").is_file()
s=scene.astra_builder
s.folder=str(Path.cwd()/"制作資料")
initial=set(scene.objects)
root=Path(s.folder)
s.file=str(root/"Sumire.json")
assert bpy.ops.astra.atelier(action="load")=={"FINISHED"}
s.guide=str(root/"Sumire-guide.json")
s.drawing=str(root/"Sumire.png")
s.fit_region="irises"
eye_width=s.face_eyes
iris=s.face_iris
assert bpy.ops.astra.atelier(action="trace")=={"FINISHED"}
assert s.face_eyes==eye_width and abs(s.face_iris-iris)>1e-4
out=Path(s.last)
assert all((out/k).is_file() for k in ("recipe.json","trace.json","face-guide.html","guide.json","fit.json"))
assert "glint.L" in json.loads((out/"trace.json").read_text(encoding="utf-8"))["added"]
locked=json.loads((out/"guide.json").read_text(encoding="utf-8"))["portrait"]["camera"]
s.fit_region="eyebrows"
brow=s.face_brow_level
assert bpy.ops.astra.atelier(action="match")=={"FINISHED"}
assert abs(s.face_brow_level-brow)>1e-4 and s.face_eyes==eye_width
assert json.loads(Path(s.guide).read_text(encoding="utf-8"))["portrait"]["camera"]==locked
assert bpy.ops.astra.atelier(action="art")=={"FINISHED"}
style=json.loads((Path(s.last)/"style.json").read_text(encoding="utf-8"))
assert s.section=="style" and s.style_preset==style["suggested"]["preset"]!="standard"
assert abs(s.style_bridge_ink-style["suggested"]["bridge_ink"])<1e-5 and s.face_eyes==eye_width
assert set(scene.objects)==initial
assert bpy.ops.astra.atelier(action="hair_fit")=={"FINISHED"}
draft=json.loads(s.saved)
assert draft["hair"]["construction"]=="contour" and draft["hair_outline"]
assert (Path(s.last)/"hair-fit.json").exists()
assert bpy.ops.astra.atelier(action="hair_detach")=={"FINISHED"}
assert not json.loads(s.saved).get("hair_outline")
assert bpy.ops.astra.atelier(action="guides")=={"FINISHED"}
guide=bpy.context.scene
assert guide!=scene and initial==set(scene.objects)
assert sum(o.type=="CURVE" for o in guide.objects)>10
assert not any(o.type=="MESH" for o in guide.objects)
assert bpy.ops.astra.atelier(action="diagram")=={"FINISHED"}
board=Path(guide.astra_builder.last)
assert all((board/k).is_file() for k in ("index.html","recipe.json","hair.svg"))
addon_utils.disable(name,default_set=False)
assert not hasattr(scene,"astra_builder")
addon_utils.enable(name,default_set=False)
assert hasattr(scene,"astra_builder")
print("ASTRA INSTALLED AND REOPENED")
"""


@contextmanager
def isolated():
    blender = os.environ.get("BLENDER", "blender")
    with tempfile.TemporaryDirectory() as temp:
        home = Path(temp)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(("OPENAI_", "BLENDER_USER_")) and k != "PYTHONPATH"
        }
        for key, folder in (
            ("HOME", "home"),
            ("XDG_CONFIG_HOME", "config"),
            ("XDG_CACHE_HOME", "cache"),
            ("XDG_DATA_HOME", "data"),
            ("BLENDER_USER_RESOURCES", "user"),
            ("BLENDER_USER_CONFIG", "user/config"),
            ("BLENDER_USER_EXTENSIONS", "user/extensions"),
            ("BLENDER_USER_SCRIPTS", "user/scripts"),
            ("APPDATA", "appdata"),
            ("LOCALAPPDATA", "appdata-local"),
        ):
            (home / folder).mkdir(parents=True, exist_ok=True)
            env[key] = str(home / folder)

        def call(*args):
            cmd = [blender, "--background", "--disable-autoexec", "--offline-mode", *map(str, args)]
            p = subprocess.run(
                cmd, env=env, cwd=home, capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            if p.returncode:
                raise RuntimeError((p.stdout + p.stderr)[-4500:])
            return p.stdout

        # Keep all preferences and extension directories inside the isolated home.
        call(
            "--python-exit-code",
            "1",
            "--python-expr",
            "import bpy, os; from pathlib import Path; root=Path.cwd().resolve(); assert all(Path(bpy.utils.user_resource(k)).resolve().is_relative_to(root) for k in ('EXTENSIONS','CONFIG'))",
        )
        yield home, call, env


def run(path, skill):
    with isolated() as (home, call, env):
        folder = home / "制作資料"
        folder.mkdir()
        inputs = Path(__file__).resolve().parents[2] / "examples/portraits"
        for name in ("Sumire.json", "Sumire-guide.json", "Sumire.png"):
            shutil.copyfile(inputs / name, folder / name)
        call("--command", "extension", "install-file", "-r", "user_default", "-e", path)
        result = call("--python-exit-code", "1", "--python-expr", CHECK)
        if "ASTRA INSTALLED AND REOPENED" not in result:
            raise AssertionError(result[-1100:])
        print("INSTALL PASS", path.name, flush=True)
        with zipfile.ZipFile(skill) as z:
            z.extractall(home / "制作 資料")
        agent = home / "制作 資料" / "astra-modeler" / "scripts" / "astra_modeler" / "agent.py"

        def run_agent(*args):
            p = subprocess.run(
                [sys.executable, str(agent), "atelier", *map(str, args)],
                cwd=folder,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if p.returncode:
                raise AssertionError((p.stdout + p.stderr)[-3600:])
            return json.loads(p.stdout)

        (folder / "原案.json").write_text(
            json.dumps({"name": "Test", "hair": {"style": "bob"}}), encoding="utf-8"
        )
        study = run_agent(
            "--study-face",
            "--recipe",
            "Sumire.json",
            "--guide",
            "Sumire-guide.json",
            "--drawing",
            "Sumire.png",
            "--fit",
            "--trace-face",
            "-o",
            "顔",
        )
        assert (
            not study["generated_mesh"]
            and study["sampled"] > 4
            and study["proposal_px"] < study["before_px"]
        )
        assert (folder / "顔/face-guide.html").is_file() and not (folder / "顔/model.blend").exists()
        plan = run_agent("--recipe", "原案.json", "--plan-hair", "-o", "毛束")
        assert not plan["generated_mesh"]
        flags = ("--no-render", "--glb", "--motion", "--require-pass", "-o", "立体")
        (folder / "色.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-250 0 500 1000">'
            '<path data-chart="hand" fill="#234578" d="M114 422H169V465H114Z"/></svg>',
            encoding="utf-8",
        )
        run_agent("--recipe", "毛束/recipe.json", "--paint-svg", "色.svg", *flags)
        model = folder / "立体"
        for part in ("model.blend", "model.glb", "model.html", "recipe.json", "audit.json"):
            assert (model / part).is_file(), part
        assert (model / "model.glb").read_bytes()[:4] == b"glTF"
        assert json.loads((model / "paint.json").read_bytes())["at_generation"][0]["mapped_pixels"] > 200
        assert (model / "paint-map.svg").is_file() and (model / "surfaces.json").is_file()
        run_agent("立体/model.blend", "--no-render", "--pose", "wave", "--require-pass", "-o", "再検査")
        assert (folder / "再検査/audit.json").is_file()
        assert (model / "paint.svg").read_bytes() == (folder / "再検査/paint.svg").read_bytes()
        print("PACKAGED AGENT PASS", skill.name, flush=True)


if __name__ == "__main__":
    run(*[Path(a).resolve() for a in sys.argv[1:]])
