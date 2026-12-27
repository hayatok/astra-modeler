# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the actual release ZIP in a disposable Blender installation.

Use --blender for a trusted local executable. Only --download contacts a mirror.
No network is needed in Blender or in the add-on.
"""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path

from package import EXT, ROOT, SKILL, VERSION, package

LTS = "4.5.10"
ARCHIVES = {
    ("Linux", "x86_64"): (
        "linux-x64.tar.xz",
        "198a4248b38899af661aa9241cebd746394eaddbfafbeb53152440de80b118f7",
    ),
    ("Windows", "amd64"): (
        "windows-x64.zip",
        "ef6d846b8015f47ade6df3f9322ce17419080a5d922fa562b6c966064fe30dce",
    ),
    ("Darwin", "arm64"): (
        "macos-arm64.dmg",
        "cf3076fd531e74713f858830b558e71ffae7b26f104608c5c2cb2fc123535f16",
    ),
    ("Darwin", "x86_64"): (
        "macos-x64.dmg",
        "255cc3f2cfeeedd51f365b3bb68b8641d56001ab02ddb73b76ddeb41a9dd4dde",
    ),
}
MIRRORS = ("download.blender.org", "mirrors.ocf.berkeley.edu/blender", "mirror.clarkson.edu/blender")


def download(path, digest):
    error = None
    for host in MIRRORS:
        try:
            print("Downloading", path.name, "from", host, flush=True)
            url = f"https://{host}/release/Blender4.5/{path.name}"
            with urllib.request.urlopen(url, timeout=90) as response, path.open("wb") as f:
                shutil.copyfileobj(response, f, length=1024 * 1024)
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() == digest:
                    return
            raise ValueError("Archive failed SHA-256 validation")
        except (OSError, ValueError, urllib.error.URLError) as exc:
            print("Rejected archive:", exc, flush=True)
            error = exc
    raise RuntimeError("Could not obtain verified Blender archive") from error


@contextmanager
def blender(folder, local):
    if local:
        exe = shutil.which(local)
        if not exe:
            raise FileNotFoundError(local)
        yield Path(exe).absolute()
        return
    osname = platform.system()
    key = (osname, platform.machine().lower())
    if key not in ARCHIVES:
        raise ValueError(f"Use --blender for platform {key}")
    suffix, expected = ARCHIVES[key]
    path = folder / f"blender-{LTS}-{suffix}"
    download(path, expected)
    if osname == "Darwin":
        mount = folder / "volume"
        mount.mkdir()
        subprocess.run(
            ["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", mount, path], check=True
        )
        try:
            yield mount / "Blender.app/Contents/MacOS/Blender"
        finally:
            subprocess.run(["hdiutil", "detach", mount], check=True)
    elif osname == "Windows":
        with zipfile.ZipFile(path) as arc:
            arc.extractall(folder)
        yield next(folder.glob("blender-*/blender.exe"))
    else:
        subprocess.run(["tar", "--no-same-owner", "-xf", path, "-C", folder], check=True)
        yield next(folder.glob("blender-*/blender"))


def verify(exe):
    for target in (EXT, SKILL):
        package(target, validate=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("OPENAI_", "BLENDER_USER_", "ASTRA_", "PYTHONPATH"))
    }
    python = str(Path(sys.executable).absolute())
    env.update(
        BLENDER=str(exe),
        PYTHONUTF8="1",
        ASTRA_TEST_CV_PYTHON=python,
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )

    def run(*args):
        print("+", *args, flush=True)
        subprocess.run(list(map(str, args)), env=env, cwd=ROOT, check=True, timeout=420)

    print("Testing", VERSION, "on", platform.system(), platform.machine(), flush=True)
    run(exe, "--version")
    run(exe, "--command", "extension", "validate", EXT)
    for name in ("gates", "protection", "vision"):
        run(python, "tests/fit/" + name + ".py")
    run(python, "tests/shape/kernels.py")
    run(python, "tests/turn/stability.py")
    run(python, "tests/fit/install.py", EXT)
    run(python, "tests/fit/upgrade.py", EXT)
    for name in (
        "fit/blender",
        "fit/roundtrip",
        "fit/flow",
        "shape/blender_checks",
        "shape/integration",
        "turn/geometry",
        "turn/integration",
    ):
        run(
            exe,
            "-b",
            "--factory-startup",
            "--disable-autoexec",
            "--offline-mode",
            "-t",
            "2",
            "--python-exit-code",
            "1",
            "-P",
            f"tests/{name}.py",
        )
    print("PLATFORM PASS", VERSION, platform.system(), platform.machine(), flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    group = args.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--download", action="store_true", help="Download the pinned official Blender LTS archive"
    )
    group.add_argument("--blender", help="Blender executable or absolute path")
    opts = args.parse_args()
    if not __debug__:
        raise SystemExit("Do not skip assertions")
    with tempfile.TemporaryDirectory(prefix="astra-") as target, blender(Path(target), opts.blender) as exe:
        verify(exe)
