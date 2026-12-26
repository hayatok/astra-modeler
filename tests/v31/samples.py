# SPDX-License-Identifier: GPL-3.0-or-later
"""Copy only the approved sample inputs and relocatable demonstration guides."""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "examples/v31"
EXAMPLES = (
    "face",
    "surface",
    "anchored",
    "pleats",
    "scan-normal_sheet",
    "scan-turnaround",
    "scan-skirt",
    "loft",
    "courier",
)


def verify(folder, write=False):
    dest = folder / "astra_modeler" / "demo" / "surface"
    data = json.loads((SRC / "project.json").read_text())
    if write:
        (dest / "drawings").mkdir(exist_ok=True, parents=True)
    for r in data["references"]:
        if r.get("trust") == "generated":
            assert r["status"] == "accepted" and r["purpose"] == "structure" and not r["camera_confirmed"]
            image = SRC / r["image"]
            assert image.parent == SRC / "drawings" and image.suffix == ".png"
            if write:
                shutil.copyfile(image, dest / r["image"])
        else:
            r["image"] = "../character/reference.png"
        assert hashlib.sha256((dest / r["image"]).read_bytes()).hexdigest() == r["sha256"]
    for item in data["requests"]:
        for r in item["sources"]:
            r["image"] = "../character/reference.png"
    if write:
        (dest / "project.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
        )
    assert data == json.loads((dest / "project.json").read_text())
    for key in EXAMPLES:
        item = key + ".json"
        if write:
            shutil.copyfile(SRC / item, dest / item)
        assert (SRC / item).read_bytes() == (dest / item).read_bytes()
    print("SAMPLES OK", dest, flush=True)


if __name__ == "__main__":
    verify(Path(os.environ.get("ASTRA_TEST_ROOT", str(ROOT))), "--write" in sys.argv)
