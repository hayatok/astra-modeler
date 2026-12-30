# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve the exact pre-revision images shown to the observer, even if candidate hashes changed."""

import argparse
import zipfile
from pathlib import Path

from style_report import ART, EVIDENCE, SUBJECTS, archive, digest, dump, mapping, read


def save(root, model):
    import numpy as np
    from PIL import Image
    from style_features import evaluate

    from astra_modeler.atelier.impression import Study

    old = read(root / "round6/data/study.json")
    final = read(EVIDENCE / "study.json")
    votes = read(EVIDENCE / "observer.json")
    # Never reinterpret a ballot using the newer reference order.
    archived = {}
    data = {
        "version": final["version"],
        "observed": {},
        "pre_revision_means": old["means"],
        "pre_revision_unseen": old["unseen_characters"],
    }
    for name in SUBJECTS:
        variants = old["subjects"][name]["variants"]
        group = root / "blind" / name
        roles = mapping(variants)
        hashes = read(group / "request.json")["images"]
        assert votes["answers"][name]["review_id"] == read(group / "request.json")["review_id"]
        assert hashes["reference.png"] == digest(ART / (name + ".png"))
        for code, k in roles.items():
            for view in ("front", "turn"):
                h = variants[k]["capture"]["frames"][view]["sha256"]
                key = code + "-" + view + ".png"
                path = group / key
                assert h == hashes[key] == digest(path)
                if h != final["subjects"][name]["variants"][k]["capture"]["frames"][view]["sha256"]:
                    assert k == "v12"
                    archived[name + "/" + view + ".png"] = path
        row = variants["v12"]
        data["observed"][name] = dict(
            images=hashes,
            roles=roles,
            features=row["features"],
            thumbnail_error=row["diagnostics"]["thumbnail_error"],
        )
    # Save one independent manual correction as a tutorial, outside the automatic table.
    example = root / "refine" / "Mio"
    variant = read(example / "recipe.json")
    patch = read(ART / "Mio-retouch.json")
    automatic = read(root / "v12/Mio/recipe.json")
    for k, v in patch.items():
        automatic[k].update(v)
    assert automatic == variant
    result = evaluate(model, [root / "refine"], ["Mio"], ["front", "turn"])["samples"]["Mio"]
    ref = Study(read(ART / "Mio-guide.json")["portrait"])
    with Image.open(ART / "Mio.png") as a, Image.open(example / "front.png") as b:
        diag = ref.compare(np.asarray(a.convert("RGB"))[:, :887], np.asarray(b.convert("RGB")))
    data["manual"] = dict(
        inputs=patch,
        features={k: v["refine"] for k, v in result.items()},
        thumbnail_error=diag["thumbnail_error"],
        frames={},
    )
    for k in ("front", "turn"):
        path = example / (k + ".png")
        key = "manual/Mio/" + path.name
        archived[key] = path
        data["manual"]["frames"][key] = digest(path)
    data["fixed_looks"] = {}
    for preset in ("cel", "wash", "jewel", "ink"):
        folder = root / "looks" / preset / "Cel"
        fixed = read(folder / "recipe.json")
        source = read(root / "v11/Cel/recipe.json")
        style = fixed.pop("style")
        assert style["preset"] == preset and fixed == source
        cap = read(folder / "capture.json")
        assert cap["camera"] == old["subjects"]["Cel"]["variants"]["v11"]["capture"]["camera"]
        data["fixed_looks"][preset] = dict(settings=style, front=digest(folder / "front.png"))
    with zipfile.ZipFile(EVIDENCE / "iterations.zip", "w") as z:
        for name, path in sorted(archived.items()):
            archive(z, name, path.read_bytes())
    data["archive"] = digest(EVIDENCE / "iterations.zip")
    dump(EVIDENCE / "followup.json", data)
    print(data["manual"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("model", type=Path)
    args = parser.parse_args()
    save(args.root, args.model)
