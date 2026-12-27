# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the Studio installation sandbox to check Fit after Blender restarts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import install as isolated

isolated.CHECK += """
import os, sys
from pathlib import Path
assert scene.astra_fit.backend=="builtin" and scene.astra_fit.preserve
for settings, key in ((scene.astra_character, "part"), (scene.astra_studio, "pick"),
                      (scene.astra_fit, "guide"), (scene.astra_surface, "guide")):
    assert settings.bl_rna.properties[key].translation_context == "Astra Modeler"
assert hasattr(bpy.ops.astra,"fit")
assert bpy.ops.astra.fit(action="probe")=={"FINISHED"}
folder=Path.cwd()/"Astra local"
scene.astra.folder=str(folder)
scene.astra_character.name="ExternalDesign"
for op, keys in ((bpy.ops.astra.fit, {"hair","eyes","demo"}),(bpy.ops.astra.character, {"sample"})):
    registered={item.identifier for item in op.get_rna_type().properties["action"].enum_items}
    assert registered and registered.isdisjoint(keys),registered
scene.astra_fit.project=str(inputs/"character"/"project.json")
scene.astra_fit.guide=str(inputs/"fit"/"hair.json")
scene.astra_fit.refs="face"
assert hasattr(bpy.ops.astra,"fit_pick") and bpy.ops.astra.fit_locks(action="only",key="Wispy")=={"FINISHED"}
assert sum(scene.astra_fit.move)==1 and not scene.astra_fit.after_finish and not scene.astra_fit.flow
assert not scene.astra_fit.shape
scene.astra_fit.shape=True
scene.astra_fit.flow=True
assert not scene.astra_fit.shape and scene.astra_fit.flow
scene.astra_fit.shape=True
assert scene.astra_fit.shape and not scene.astra_fit.flow
scene.astra_fit.shape=False
assert bpy.ops.astra.fit_locks(action="clear")=={"FINISHED"}
assert bpy.ops.astra.fit(action="author")=={"FINISHED"}
assert Path(scene.astra_fit.editor,"index.html").is_file()
if os.getenv("ASTRA_TEST_CV_PYTHON"):
    bpy.context.preferences.addons[name].preferences.fit_python=os.environ["ASTRA_TEST_CV_PYTHON"]
    scene.astra_fit.backend="opencv"
    assert bpy.ops.astra.fit(action="probe")=={"FINISHED"}
    assert "OpenCV" in scene.astra_fit.status
    assert "cv2" not in sys.modules
before={o.as_pointer() for o in bpy.data.objects}
scene.astra_fit.backend="builtin"
assert bpy.ops.astra.fit(action="suggest")=={"FINISHED"}
assert before=={o.as_pointer() for o in bpy.data.objects}
import json
report=json.loads(Path(scene.astra_fit.folder,"fit.json").read_text(encoding="utf-8"))
assert report["mode"]=="suggest" and report["part"]=="hair"
assert report["candidates"][0]["id"]=="base"
assert len(report["candidates"])>1
plan=json.loads(Path(scene.astra_fit.folder,"plan.json").read_text(encoding="utf-8"))
assert plan["report"]==report["id"] and plan["candidates"]
assert {e["id"] for e in plan["candidates"]}=={c["id"]for c in report["candidates"]if c["eligible"]}
assert Path(scene.astra_fit.folder,"index.html").is_file()
addon_utils.disable(name,default_set=False)
assert not hasattr(scene,"astra_fit")
print("FIT INSTALLED AND REOPENED")
"""

if __name__ == "__main__":
    isolated.run(Path(sys.argv[1]).resolve())
