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
assert hasattr(bpy.ops.astra,"fit")
assert bpy.ops.astra.fit(action="probe")=={"FINISHED"}
folder=Path.cwd()/"Astra local"
scene.astra.folder=str(folder)
assert bpy.ops.astra.fit(action="hair")=={"FINISHED"}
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
assert bpy.ops.astra.fit(action="demo")=={"FINISHED"}
assert before=={o.as_pointer() for o in bpy.data.objects}
import json
assert json.loads(Path(scene.astra_fit.folder,"plan.json").read_text())["candidates"][0]["id"]=="r1-quarter"
assert Path(scene.astra_fit.folder,"index.html").is_file()
addon_utils.disable(name,default_set=False)
assert not hasattr(scene,"astra_fit")
print("FIT INSTALLED AND REOPENED")
"""

if __name__ == "__main__":
    isolated.run(Path(sys.argv[1]).resolve())
