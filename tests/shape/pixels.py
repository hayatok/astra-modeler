# SPDX-License-Identifier: GPL-3.0-or-later
"""Index decoded RGB data so render dates in PNG metadata cannot create pairs."""

import argparse
import hashlib
import json
from pathlib import Path


def index(root, count=24):
    from PIL import Image

    hashes = {}
    pairs = []
    for i in range(1, count + 1):
        for group in ("eyes", "hair"):
            folder = root / f"{group}{i:02d}"
            views = {}
            for name in ("base", "goal", "baseline", "shape", "lighting"):
                manifest = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
                assert len(manifest["hashes"]) == 3
                views[name] = []
                for angle, sha in enumerate(manifest["hashes"]):
                    path = folder / f"{name}-{angle}.png"
                    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha
                    with Image.open(path) as frame:
                        assert frame.size == (640, 640)
                        rgb = hashlib.sha256(frame.convert("RGB").tobytes()).hexdigest()
                    assert hashes.setdefault(sha, rgb) == rgb
                    views[name].append(rgb)
            if views["shape"] != views["baseline"]:
                pairs.append(folder.name)
    return dict(sha256_rgb=hashes, changed=sorted(pairs))


def verify(data, ratings):
    hashes = data["sha256_rgb"]
    seen, changed = set(), []
    for key, record in ratings["cases"].items():
        for shots in record.values():
            for entry in shots:
                digest = entry["sha256"]
                assert len(bytes.fromhex(hashes[digest])) == 32
                seen.add(digest)
        if any(
            hashes[a["sha256"]] != hashes[b["sha256"]]
            for a, b in zip(record["baseline"], record["shape"], strict=True)
        ):
            changed.append(key)
    assert seen == set(hashes)
    assert sorted(changed) == data["changed"]
    return set(changed)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    if not __debug__:
        raise RuntimeError("Keep assertions enabled")
    result = index(a.root)
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2, sort_keys=True)
        f.write("\n")
    ids = result["sha256_rgb"]
    print(
        len(ids),
        "distinct files,",
        len(set(ids.values())),
        "RGB images,",
        len(result["changed"]),
        "changed pairs",
    )
