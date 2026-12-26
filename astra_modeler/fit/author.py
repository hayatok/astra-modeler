# SPDX-License-Identifier: GPL-3.0-or-later
"""Export just the requested calibrated crops for local guide authoring."""

from ..images import png
from ..observe import fresh
from ..spec import fingerprint, read, unique
from .guide import choices, load_view
from .viewer import image, page


def create(project, out, refs, lock=None):
    choices(refs, 8, "reference IDs")
    unique([{"id": ref} for ref in refs])
    table = {r["id"]: r for r in project.refs}
    align = read(lock) if lock else None
    views = []
    pixels = 0
    with fresh(out) as folder:
        for key in refs:
            if key not in table:
                raise ValueError("Unknown reference " + key)
            view = load_view(project, table[key], align)
            pixels += view["rgb"].shape[0] * view["rgb"].shape[1]
            if pixels > 6000000:
                raise ValueError("Select reference crops totaling at most 6 MP")
            path = folder / (key + ".crop.png")
            png(path, view["rgb"])
            views.append(
                dict(
                    id=key,
                    src=image(path),
                    frame=fingerprint(view["info"]),
                    scale=view["info"]["camera"]["scale"],
                )
            )
            path.unlink()
        page(folder, "author", views)
    return dict(editor=str(out / "index.html"), views=refs)
