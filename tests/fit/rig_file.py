# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a reopened Lyra stage with the planned parent map and record a portable receipt.

blender -b --factory-startup --disable-autoexec Lyra-Base.blend --python-exit-code 1 \
    -P tests/fit/rig_file.py -- results/v7/rig.json base new_output.json
"""

import json
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astra_modeler.spec import digest, fingerprint, read
from astra_modeler.studio import session, verify


def check(report_path, key, output):
    if not bpy.app.background or not bpy.data.filepath:
        raise ValueError("Use a separate background process to reopen the saved file")
    data = read(Path(report_path))
    assert data["id"] == fingerprint({k: v for k, v in data.items() if k != "id"})
    selected = next(c for c in data["candidates"] if c["id"] == key)
    ctx = bpy.context
    stage, _ = verify.locate(ctx, "Lyra", "Astra • Lyra • Cel")
    recipe = fingerprint(session.source(ctx, "Lyra"))
    assert recipe == selected["recipe_id"]
    (rig,) = [o for o in stage.objects if o.type == "ARMATURE"]
    parents = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
    assert parents == selected["rig"]["parents"]
    receipt = dict(
        file=digest(bpy.data.filepath),
        blender=bpy.app.version_string,
        report=data["id"],
        recipe=recipe,
        choice=key,
        parents=fingerprint(parents),
        count=len(parents),
        status="pass",
    )
    with Path(output).open("x", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2)
        f.write("\n")
    print("ASTRA SAVED RIG", key, len(parents), receipt["parents"])


if __name__ == "__main__":
    check(*sys.argv[sys.argv.index("--") + 1 :])
