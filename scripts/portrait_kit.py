# SPDX-License-Identifier: GPL-3.0-or-later
"""Pack the four editable characters separately from the software."""

import argparse
import base64
import json
import zipfile
from pathlib import Path

from package import DIST, ROOT, SOURCE, VERSION
from portrait_report import ART, EVIDENCE, SUBJECTS, archive, digest, read
from release import sums

RECIPES = DIST / f"Astra-{VERSION}-Recipes.zip"
PORTRAITS = DIST / f"Astra-{VERSION}-Portraits.zip"
VIEWER = DIST / f"Astra-{VERSION}-Ruri-ja.html"
REVIEW = DIST / f"Astra-{VERSION}-Review-ja.html"


def payload(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def write_zip(target, files):
    entries = {**files, "SHA256SUMS.txt": sums(files)}
    with zipfile.ZipFile(target, "w") as z:
        for name, data in sorted(entries.items()):
            archive(z, name, data)
    print(target.name, target.stat().st_size, digest(target))


def viewer(glb):
    template = (SOURCE / "atelier/player.html").read_text(encoding="utf-8")
    page = (
        template.replace("__ATELIER_GLB__", base64.b64encode(glb).decode("ascii"))
        .replace("__ATELIER_EDITOR__", "")
        .replace("__ATELIER_KEYS__", "{}")
        .replace("<title>Astra ・ GLB の確認</title>", f"<title>ルリ ｜ Astra Modeler {VERSION}</title>")
    )
    return page.encode("utf-8")


def main(source):
    study = read(EVIDENCE / "study.json")
    recipes = {"README-ja.md": (ROOT / "docs/v11/recipes-ja.md").read_bytes()}
    scenes = {"README-ja.md": (ROOT / "docs/v11/portraits-ja.md").read_bytes()}
    for name in SUBJECTS:
        row = study["subjects"][name]["variants"]["finish"]
        folder = source / "finish" / name
        assert (
            digest(folder / "model.blend") == row["blender_file"]
            and digest(folder / "model.glb") == row["glb"]
        )
        assert read(folder / "recipe.json")["face"] == row["settings"]
        for key in ("recipe.json", "guide.json"):
            recipes[name + "/" + key] = scenes[name + "/" + key] = (folder / key).read_bytes()
        for key in ("trace.json", "fit.json"):
            recipes[name + "/" + key] = (folder / key).read_bytes()
        for suffix in (".json", ".png", "-guide.json", "-details.json"):
            recipes[name + "/" + name + suffix] = (ART / (name + suffix)).read_bytes()
        for key in ("model.blend", "model.glb", "audit.json"):
            scenes[name + "/" + key] = (folder / key).read_bytes()
        scenes[name + "/export.json"] = payload(row["capture"]["game"])
    VIEWER.write_bytes(viewer(scenes["Ruri/model.glb"]))
    write_zip(RECIPES, recipes)
    write_zip(PORTRAITS, scenes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    main(parser.parse_args().source)
