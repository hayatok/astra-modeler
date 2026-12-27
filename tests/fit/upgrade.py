# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the Studio and Reference Fit upgrade paths, then reopen a copy with the old build."""

import hashlib
import shutil
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "studio"))
from install import isolated

BASE = ROOT / "dist/astra_modeler-0.6.0.zip"
PREVIOUS = ("0.7.0", "0.8.0", "0.8.1")
SAMPLE = ROOT / "results/v6/Lyra-Studio.blend"
VERIFY = """
import bpy, addon_utils, sys, tomllib
from pathlib import Path
name="bl_ext.user_default.astra_modeler"
assert addon_utils.check(name)==(True,True)
pkg=Path(sys.modules[name].__file__).parent
manifest=tomllib.loads((pkg/'blender_manifest.toml').read_text('utf-8'))
assert manifest["version"]==expected,(manifest["version"],expected)
assert hasattr(bpy.context.scene,"astra_studio")
assert hasattr(bpy.context.scene,"astra_fit") == (expected!="0.6.0")
meshes=[o for o in bpy.context.scene.objects if o.type=="MESH"]
assert len(meshes)>=300 and any("Hair.Crest" in o.name for o in meshes)
assert "cv2" not in sys.modules
print("OPENED PROJECT", expected, len(meshes))
"""
CANCEL = """
import importlib, time
Task=importlib.import_module(name+".fit.task").Task
dest=Path.cwd()/"出力先 Test"/"Cancelled"
task=Task(dest)
try:
    task.launch(bpy.app.binary_path, ["probe","builtin"])
    start=time.monotonic()
    task.cancel()
    while task.poll() is None:
        if time.monotonic()-start>5:
            raise RuntimeError("Cancel did not stop the background task")
        time.sleep(0.02)
finally:
    task.close()
elapsed=time.monotonic()-start
assert elapsed<5 and not task.root.exists() and not dest.exists()
print("CANCELLED JOB", round(elapsed,3))
addon_utils.disable(name,default_set=False)
assert not hasattr(bpy.context.scene,"astra_fit")
"""


MOVE = """
import bpy, warnings
from pathlib import Path
scene=bpy.context.scene
s=scene.astra_fit
home=Path.cwd()
with warnings.catch_warnings():
    warnings.simplefilter("error", RuntimeWarning)
    scene.astra.folder="//Output/"
    s.guide="//Refs/guide.json"
    s.project="//Refs/project.json"
    s.corrections="//Refs/edits.json"
    scene.astra_studio.plan="//Refs/plan.json"
if "is_path_supports_blend_relative" in bpy.types.StringProperty.bl_rna.properties:
    assert s.bl_rna.properties['project'].is_path_supports_blend_relative
    assert not bpy.context.preferences.addons[name].preferences.bl_rna.properties["fit_python"].is_path_supports_blend_relative
copy=home/"Relocation"/"copy.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(copy),relative_remap=False)
assert copy.is_file()
"""
REOPEN = """
import bpy
from pathlib import Path
scene=bpy.context.scene
s=scene.astra_fit
base=Path(bpy.data.filepath).parent
assert Path(bpy.path.abspath(scene.astra.folder))==base/"Output"
for path in (s.project, s.guide, s.corrections, scene.astra_studio.plan):
    assert path.replace(chr(92),"/").startswith("//Refs/")
    resolved=Path(bpy.path.abspath(path))
    assert resolved.parent==base/"Refs" and resolved.read_text()=="{}"
assert s.backend=="builtin"
print("RELOCATION PASS")
"""


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


KEEP = """
s=bpy.context.scene.astra_fit
assert hasattr(s, "shape") == (expected != "0.7.0")
if not updated:
    # Old projects can link to both user assets and an obsolete in-package reference.
    refs=Path.cwd()/"手元の設定画"
    s.project=str(refs/"character"/"project.json")
    s.guide=str(refs/"fit"/"hair.json")
    old=bpy.context.scene.astra_surface
    if expected=="0.8.1":
        old.guide=str(refs/"surface"/"pleats.json")
        assert not (pkg/"demo").exists()
    else:
        old.guide=str(pkg/"demo"/"surface"/"pleats.json")
    assert Path(old.guide).is_file()
    assert bpy.ops.astra.fit_locks(action="only", key="Wispy")=={"FINISHED"}
    s.backend="opencv"
    s.stability=True
    s.flow=True
    s.rounds=2
    bpy.ops.wm.save_as_mainfile(filepath=str(Path.cwd()/"old-settings.blend"),relative_remap=False)
else:
    assert not s.shape and not s.depth and not s.turn_check and not s.turn_ready
    assert s.turn_region=="head" and s.turn_preset=="sheet"
    assert not (pkg/"demo").exists() and not hasattr(s,"examples")
    assert not hasattr(bpy.context.scene.astra_surface,"example")
    # The saved path stays intact. The new extension must never resolve a replacement by itself.
    assert bpy.context.scene.astra_surface.guide.endswith("pleats.json")
    original_guide=Path(bpy.path.abspath(bpy.context.scene.astra_surface.guide))
    if prior=="0.8.1":
        assert original_guide==Path.cwd()/"手元の設定画"/"surface"/"pleats.json" and original_guide.is_file()
    else:
        assert not original_guide.exists()
    assert Path(bpy.path.abspath(s.project))==Path.cwd()/"手元の設定画"/"character"/"project.json"
    assert Path(bpy.path.abspath(s.guide))==Path.cwd()/"手元の設定画"/"fit"/"hair.json"
    assert Path(bpy.path.abspath(s.guide)).is_file()
    assert s.backend=="opencv" and s.stability and s.rounds==2
    assert s.flow and sum(s.move)==1
    import importlib
    pick=importlib.import_module(name+".fit.pick")
    assert pick.selection(s)==["Wispy"]
    s.shape=True
    assert s.shape and not s.flow and pick.selection(s)==["Wispy"]
    print("FIT MIGRATION PASS")
"""


def upgrade_fit(zip_path, current, prior):
    with isolated() as (home, call):
        copy = home / "old-settings.blend"
        inputs = home / "手元の設定画"
        shutil.copytree(ROOT / "examples/inputs", inputs)
        original_inputs = {p: sha(p) for p in inputs.rglob("*") if p.is_file()}
        old_zip = ROOT / f"dist/astra_modeler-{prior}.zip"
        call("--command", "extension", "install-file", "-r", "user_default", "-e", old_zip)
        call(
            SAMPLE,
            "--python-exit-code",
            "1",
            "--python-expr",
            f"expected={prior!r}\nupdated=False\n" + VERIFY + KEEP,
        )
        original = sha(copy)
        call("--command", "extension", "install-file", "-r", "user_default", "-e", zip_path)
        result = call(
            copy,
            "--python-exit-code",
            "1",
            "--python-expr",
            f"expected={current!r}\nprior={prior!r}\nupdated=True\n" + VERIFY + KEEP,
        )
        assert "FIT MIGRATION PASS" in result and original == sha(copy), result[-1200:]
        assert original_inputs == {p: sha(p) for p in inputs.rglob("*") if p.is_file()}
        print("FIT MIGRATION PASS", current, "from", prior, flush=True)


def run(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        current = tomllib.loads(z.read("blender_manifest.toml").decode())["version"]
    before = sha(SAMPLE)
    for prior in PREVIOUS:
        upgrade_fit(zip_path, current, prior)
    for versions in (((BASE, "0.6.0"), (zip_path, current)), ((BASE, "0.6.0"),)):
        with isolated() as (home, call):
            model = home / "保管した作例 Lyra.blend"
            shutil.copyfile(SAMPLE, model)
            for f, version in versions:
                call("--command", "extension", "install-file", "-r", "user_default", "-e", f)
                if version == current:
                    refs = home / "Relocation" / "Refs"
                    refs.mkdir(parents=True)
                    for key in ("project", "guide", "edits", "plan"):
                        (refs / (key + ".json")).write_text("{}", encoding="utf-8")
                expr = "expected=" + repr(version) + "\n" + VERIFY
                result = call(
                    model,
                    "--python-exit-code",
                    "1",
                    "--python-expr",
                    expr + (MOVE + CANCEL if version == current else ""),
                )
                if "OPENED PROJECT" not in result or (version == current and "CANCELLED JOB" not in result):
                    raise AssertionError(result[-1500:])
                for line in result.splitlines():
                    if line.startswith(("OPENED PROJECT", "CANCELLED JOB")):
                        print(line, flush=True)
                if version == current:
                    folder = home / "移動後 Project"
                    (home / "Relocation").rename(folder)
                    moved = call(folder / "copy.blend", "--python-exit-code", "1", "--python-expr", REOPEN)
                    assert "RELOCATION PASS" in moved, moved[-1200:]
                    print("RELOCATION PASS", flush=True)
                assert sha(model) == before
    assert before == sha(SAMPLE)
    print("UPGRADE AND ROLLBACK PASS", current)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
