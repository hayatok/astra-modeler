# SPDX-License-Identifier: GPL-3.0-or-later
"""Make a local, dependency-free comparison page with no remote assets."""

import json
from pathlib import Path


def compare(folder, study):
    data = dict(
        study=study["id"],
        part=study["part"],
        views=study["views"],
        ids=[x["id"] for x in study["candidates"]],
        passed=[x["id"] for x in study["candidates"] if x["passed"]],
    )
    template = Path(__file__).with_name("viewer.html").read_text(encoding="utf-8")
    (folder / "index.html").write_text(
        template.replace("/*STUDY*/", json.dumps(data).replace("<", r"\u003c")), encoding="utf-8"
    )
