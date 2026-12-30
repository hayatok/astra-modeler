# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve both rounds without shipping duplicate full-frame image data.

The PNG archive holds original final trial images. The optional initial
archive stores the first run's RGBA bytes as reversible per-byte differences.
All rasters are lossless. No corrected pixels enter visual comparisons.
"""

import argparse
import io
import json
import zipfile
import zlib
from pathlib import Path

from face_judge import METHODS, SUBJECTS, VIEWS, digest, make, read, save
from face_kit import EVIDENCE, code, stamp, write_zip

FIRST = EVIDENCE / "initial"
PACK = FIRST / "differences.zip"


def frame(raw):
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as im:
        assert im.size == (887, 887) and im.mode == "RGBA"
        return im.copy()


def archive(source):
    from PIL import ImageChops

    delta = {}
    index = {}
    for method in METHODS:
        file = "frames-" + method + ".zip"
        first = read(FIRST / f"captures-{method}.json")
        last = read(EVIDENCE / f"captures-{method}.json")
        with zipfile.ZipFile(source / file) as prior, zipfile.ZipFile(EVIDENCE / file) as current:
            for name in SUBJECTS:
                for view in VIEWS:
                    path = name + "/" + view + ".png"
                    k = method + "/" + path
                    a = prior.read(path)
                    b = current.read(path)
                    assert stamp(a) == first[name]["capture"]["frames"][view]["sha256"]
                    assert stamp(b) == last[name]["capture"]["frames"][view]["sha256"]
                    im = frame(a)
                    other = frame(b)
                    delta[k + ".diff"] = zlib.compress(ImageChops.subtract_modulo(im, other).tobytes(), 7)
                    index[k] = stamp(im.tobytes())
                    if method == "control" and view != "joy":
                        assert other.tobytes() == im.tobytes(), k
    delta["rgba.json"] = json.dumps(index, indent=2, sort_keys=True).encode()
    write_zip(PACK, delta)


def recover(folder):
    from PIL import Image, ImageChops

    folder.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(PACK) as diff:
        checks = json.loads(diff.read("rgba.json"))
        for method in METHODS:
            with zipfile.ZipFile(EVIDENCE / ("frames-" + method + ".zip")) as z:
                for name in SUBJECTS:
                    for view in VIEWS:
                        path = name + "/" + view + ".png"
                        k = method + "/" + path
                        im = frame(z.read(path))
                        data = zlib.decompress(diff.read(k + ".diff"))
                        layer = Image.frombytes("RGBA", im.size, data)
                        raw = ImageChops.add_modulo(im, layer)
                        assert stamp(raw.tobytes()) == checks.pop(k)
                        out = folder / k
                        out.parent.mkdir(exist_ok=True, parents=True)
                        raw.save(out, compress_level=2)
        assert not checks
    # Verify all reconstructed visual inputs, not the new PNG metadata.
    make(folder, folder / "replay", read(FIRST / "order.json"), initial=True)
    saved = read(FIRST / "deal.json")
    assert saved["order"] == digest(FIRST / "order.json")
    assert saved == read(folder / "replay" / "deal.json")
    print("Restored 90 initial RGBA frames and verified 18 initial cards")


def compare(source, target):
    old = code(initial=True)
    new = code()
    out = {}
    assert {k for k, v in new["control"].items() if v != old["control"].get(k)} == {"atelier/face.py"}
    for name in SUBJECTS:
        a, b = [read(p / "control" / name / "fingerprints.json") for p in (source, target)]
        assert a.keys() == b.keys()
        delta = {
            k: sorted(field for field in a[k] if a[k][field] != b[k][field]) for k in a if a[k] != b[k]
        }
        assert delta == {"Face.Head": ["keys"]}, (name, delta)
        assert a["Face.Head"]["keys"] == {} and set(b["Face.Head"]["keys"]) == {"Basis", "Joy"}
        out[name] = {"changed": delta, "pieces": len(a), "added": b["Face.Head"]["keys"]}
    save(EVIDENCE / "correction.json", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="task", required=True)
    sub.add_parser("archive").add_argument("source", type=Path)
    sub.add_parser("restore").add_argument("out", type=Path)
    test = sub.add_parser("compare")
    test.add_argument("source", type=Path)
    test.add_argument("target", type=Path)
    args = parser.parse_args()
    if args.task == "archive":
        archive(args.source)
    elif args.task == "restore":
        recover(args.out)
    else:
        compare(args.source, args.target)


if __name__ == "__main__":
    main()
