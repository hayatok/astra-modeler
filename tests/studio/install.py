# SPDX-License-Identifier: GPL-3.0-or-later
"""Install, enable, restart and exercise the extension using a temporary Blender user directory."""

import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

CHECK = """
import bpy, addon_utils
name="bl_ext.user_default.astra_modeler"
assert addon_utils.check(name)==(True,True), addon_utils.check(name)
scene=bpy.context.scene
assert scene.astra_studio
scene.astra_character.name="LyraStudio"
scene.astra_studio.views="above"
assert bpy.ops.astra.studio(action="import_best")=={"FINISHED"}
assert scene.objects.get("LyraStudio.Face.Head") is not None
assert scene.objects.get("LyraStudio.Hair.Crest") is not None
addon_utils.disable(name,default_set=False)
assert not hasattr(scene,"astra_studio")
addon_utils.enable(name,default_set=False)
assert hasattr(scene,"astra_studio")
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
        yield home, call


def run(path):
    with isolated() as (_, call):
        call("--command", "extension", "install-file", "-r", "user_default", "-e", path)
        result = call("--python-exit-code", "1", "--python-expr", CHECK)
        if "ASTRA INSTALLED AND REOPENED" not in result:
            raise AssertionError(result[-900:])
        print("INSTALL PASS", path.name)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
