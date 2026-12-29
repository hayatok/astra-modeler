# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail-closed output staging. Never overwrite a previous study."""

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def fresh(path):
    dest = Path(path).expanduser().resolve()
    if dest.exists():
        raise FileExistsError(f"Choose a new output folder: {dest}")
    dest.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(prefix=".astra-", dir=dest.parent) as tmp:
        yield Path(tmp)
        if dest.exists():
            raise FileExistsError(dest)
        os.rename(tmp, dest)


def dump(path, info):
    Path(path).write_text(
        json.dumps(info, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
