# SPDX-License-Identifier: GPL-3.0-or-later
"""Render a portable two-round contact sheet with no external requests."""

import base64
import io
import json
import re
import zipfile
import zlib
from pathlib import Path

from face_history import FIRST, PACK, frame
from face_judge import ART, METHODS, SUBJECTS, VIEWS, read
from face_kit import EVIDENCE, LABELS, TITLES, stamp, study
from style_kit import REVIEW

TEMPLATE = Path(__file__).with_suffix(".html")
OPEN = '<script id="data" type="application/json">'


def photo(picture):
    f = io.BytesIO()
    picture.convert("RGB").save(f, "WEBP", quality=94, method=4)
    return "data:image/webp;base64," + base64.b64encode(f.getvalue()).decode("ascii")


def assets():
    from PIL import Image, ImageChops

    images = {}
    for key in SUBJECTS:
        with Image.open(ART / (key + ".png")) as img:
            images[key] = {
                "art": {v: photo(img.crop((x, 0, x + 887, 887))) for v, x in [("front", 0), ("turn", 887)]}
            }
    with zipfile.ZipFile(PACK) as diff:
        hashes = json.loads(diff.read("rgba.json"))
        for method in METHODS:
            with zipfile.ZipFile(EVIDENCE / ("frames-" + method + ".zip")) as files:
                for name in SUBJECTS:
                    photos = {}
                    for view in VIEWS:
                        path = name + "/" + view + ".png"
                        k = method + "/" + path
                        img = frame(files.read(path))
                        data = zlib.decompress(diff.read(k + ".diff"))
                        layer = Image.frombytes("RGBA", img.size, data)
                        first = ImageChops.add_modulo(img, layer)
                        assert stamp(first.tobytes()) == hashes.pop(k)
                        now = photo(img)
                        prior = photo(first)
                        # A one-item array means identical WebP in both phases.
                        photos[view] = [now] if now == prior else [now, prior]
                    images[name][method] = photos
        assert not hashes
    return images


def decision(folder, scores):
    orders = read(folder / "order.json")
    ballots = read(folder / "ballots.json")
    # Translate column numbers in the reasons, even if readers shuffle
    # the display. Never replace a digit inside an angle such as 35°.
    for key, ballot in ballots.items():

        def label(match, ordering=orders[key]):
            return LABELS[ordering[int(match.group(1)) - 1]] + "案"

        ballot[1] = re.sub(r"(?<![0-9.])([123])(?![0-9.°])", label, ballot[1])
    return dict(orders=orders, scores=scores, ballots=ballots)


def data(report):
    return dict(
        version=report["version"],
        subjects=TITLES,
        methods=LABELS,
        rounds=[decision(EVIDENCE, report["scores"]), decision(FIRST, read(FIRST / "scores.json"))],
    )


def page(raw):
    dataset = json.dumps(raw, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    return (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("__PACKET__", dataset)
        .replace("__VER__", raw["version"])
        .encode()
    )


if __name__ == "__main__":
    REVIEW.write_bytes(page({**data(study()), "images": assets()}))
    print(REVIEW.name, REVIEW.stat().st_size)
