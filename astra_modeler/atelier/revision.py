# SPDX-License-Identifier: GPL-3.0-or-later
"""Hold the projection fixed and compare the actual renders of two revisions."""

import shutil

import numpy as np

from ..observe import dump
from ..registration import image_data
from ..spec import digest, number, read


def inspect(folder, previous, records, aligned):
    previous = previous.resolve()
    base = read(previous / "handoff.json")
    if base.get("format") != "astra-atelier-review-1":
        raise ValueError("--against needs an earlier Atelier review directory")
    rendered = {cell["view"]: cell for cell in base["renders"]}
    pairs = []
    skipped = {}

    def pair(key, sha, mode):
        # Derive the filename from the current set of shots only. A previous
        # project's arbitrary links, image names and paths are never followed.
        src = previous / (key + ".png")
        if (
            src.is_symlink()
            or not src.is_file()
            or src.stat().st_size > 100 * 1024**2
            or digest(src) != sha
        ):
            raise ValueError("The previous PNG has changed or is missing: " + key)
        old, old_alpha = image_data(src)
        new, new_alpha = image_data(folder / (key + ".png"))
        if new.shape != old.shape:
            raise ValueError("Review image sizes differ: " + key)
        label = "before-" + key + ".png"
        shutil.copyfile(src, folder / label)
        item = dict(view=key, mode=mode, before=label, after=key + ".png")
        # Differences in shading/sample count may contribute. Transparent
        # aligned renders use the silhouette for the change measurement.
        if mode == "aligned":
            different = (old_alpha >= 0.5) != (new_alpha >= 0.5)
            item["silhouette_changed_pixels"] = int(np.count_nonzero(different))
        else:
            item["rgb_mean_change_255"] = round(float(np.abs(new.astype(np.float32) - old).mean()), 4)
        pairs.append(item)
        return item

    for now in records:
        k = now["view"]
        old = rendered.get(k)
        if not old or old.get("projection_id") != now["projection_id"]:
            skipped[k] = "No matching camera and pixel size"
            continue
        pair(k, old["sha256"], "camera")

    if aligned and base.get("alignment"):
        prior = read(previous / "comparison.json")
        for k, now in aligned["views"].items():
            old = prior["views"].get(k)
            if (
                not old
                or prior["input_sha256"] != aligned["input_sha256"]
                or now["registration"] != old.get("registration")
            ):
                skipped[k + "-aligned"] = "Different drawing, crop, origin or threshold"
                continue
            item = pair(k + "-aligned", old["aligned_sha256"], "aligned")
            score = number(old["iou"], 0, 1, k)
            item.update(
                before_iou=score,
                after_iou=now["iou"],
                delta_iou=now["iou"] - score,
                band_delta={
                    b: round(n - number(old["bands"][b], 0, 1, b), 5)
                    for b, n in now["bands"].items()
                    if b in old["bands"]
                },
            )
        if "portrait" in aligned:
            now = aligned["portrait"]
            old = prior.get("portrait")
            if (
                not old
                or prior["input_sha256"] != aligned["input_sha256"]
                or now["registration"] != old.get("registration")
            ):
                skipped["closeup-aligned"] = "Different drawing, portrait crop or locked camera"
            else:
                pair("closeup-aligned", old["aligned_sha256"], "portrait")
    if not pairs:
        raise ValueError(
            "No matched view for --against. Reuse a camera and image size, or the same drawing and crops."
        )
    record = dict(
        format="astra-revision-1",
        pairs=pairs,
        skipped=skipped,
        scope="Identical camera matrix and orthographic frame, or identical drawing and registration. Check pose, lighting, colour, occlusion and sampling visually. Pixel change does not measure appeal.",
    )
    dump(folder / "revision.json", record)
    return record


def panel(record):
    panels = []
    for item in record["pairs"]:
        k = item["view"]
        note = ""
        if item["mode"] == "aligned":
            note = f"　<i>IoU {item['before_iou']:.3f} → {item['after_iou']:.3f}</i>"
        panels.append(f"""<section><h3>{k}{note}</h3>
<div class="wipe"><img alt="前の案" src="before-{k}.png"><img class="over" alt="今回の案" src="{k}.png"></div>
<label>前の案<input type="range" min="0" max="100" value="50">今回の案</label></section>""")
    return f"""<div class="revisions"><h2>前の案と比べる</h2>
<p>同じ撮影範囲で重ねた画像です。つまみを動かして、変えた部分と残したい部分を確認します。姿勢や照明の違いにも注意してください。</p>
<div class="columns">{"".join(panels)}</div></div>"""
