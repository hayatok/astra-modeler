# SPDX-License-Identifier: GPL-3.0-or-later
"""Embed the actual emitted bytes, including the optional editable design."""

import base64
import json
from pathlib import Path


def write(path, *, editor=None, keys=()):
    # Do not insert user-provided markup or paths into the page.
    template = Path(__file__).with_name("player.html").read_text(encoding="utf-8")
    for token, source in (("__ATELIER_GLB__", path), ("__ATELIER_EDITOR__", editor)):
        payload = base64.b64encode(source.read_bytes()).decode("ascii") if source else ""
        template = template.replace(token, payload)
    names = json.dumps(dict.fromkeys(keys, True), ensure_ascii=True).replace("<", "\\u003c")
    html = template.replace("__ATELIER_KEYS__", names)
    output = path.with_suffix(".html")
    output.write_text(html, encoding="utf-8")
    return output.name
