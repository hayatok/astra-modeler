# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the optional adapter from the shipped ZIP in a clean Godot project.

Use Godot 4.7.2, an empty output directory, and the full Atelier study.
--paint requires a display with both OpenGL and Vulkan. No Blender installation needed.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from atelier_examples import NAMES
from atelier_report import digest, read
from package import GODOT, package

SCRIPTS = Path(__file__).resolve().parent / "engine"
PROJECT = """config_version=5
[application]
config/name="Astra Model Inspection"
[rendering]
renderer/rendering_method="gl_compatibility"
"""


def launch(folder, *args, method=None):
    cmd = [os.environ.get("GODOT", "godot4"), "--path", folder]
    if method:
        cmd += [
            "--rendering-method",
            method,
            "--audio-driver",
            "Dummy",
            "--resolution",
            "900x1000",
            "--max-fps",
            "30",
        ]
        if method == "forward_plus":
            cmd += ["--rendering-driver", "vulkan"]
    else:
        cmd.append("--headless")
    completed = subprocess.run(
        cmd + list(args),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=3600,
        check=False,
    )
    if completed.returncode or "ERROR:" in completed.stdout + completed.stderr:
        print(completed.stdout, completed.stderr)
        raise RuntimeError("Godot failed to run " + str(args[:2]))
    return completed.stdout


def inspect(folder, into, paths, method=None):
    into.mkdir()
    log = launch(folder, "--script", SCRIPTS / "readback.gd", "--", into, *paths, method=method)
    data = read(into / "checks.json")
    assert not data["failures"] and data["renderer"] == (method or "headless")
    assert len(data["checks"]) == len(paths) and "ATELIER GODOT PASS" in log
    if method:
        for check in data["checks"]:
            for suffix in ("wave", "face", "blink"):
                path = into / (check["name"] + "-" + suffix + ".png")
                assert path.stat().st_size > 9000
    print(data["renderer"], len(paths), "models passed", flush=True)
    return data


def colours(folder, method):
    log = launch(folder, "--script", SCRIPTS / "swatches.gd", method=method)
    values = json.loads(re.search(r"^COLOR " + method + r" (.*)$", log, re.MULTILINE)[1])
    assert len(values) == 5 and max(row[2] for row in values) <= 3
    print(method, "maximum channel error", max(row[2] for row in values))
    return values


def imported(folder, into, files):
    """First get default import settings, then edit only import_script/path."""
    for name, file in files.items():
        shutil.copyfile(file, folder / (name + ".glb"))
    launch(folder, "--import")
    paths = []
    for name in files:
        source = folder / (name + ".glb")
        config = source.with_suffix(".glb.import")
        text = config.read_text(encoding="utf-8")
        pattern = 'import_script/path=""'
        assert text.count(pattern) == 1
        text = text.replace(pattern, 'import_script/path="res://astra/post_import.gd"')
        config.write_text(text, encoding="utf-8")
        source.touch()
        paths.append("res://" + source.name)
    launch(folder, "--import")
    result = inspect(folder, into / "editor", paths)
    assert all(c["imported_by_editor"] for c in result["checks"])
    return result


def test(study, output, selected, editor, paint):
    package(GODOT, validate=True)
    files = {name: (study if name == "Kohaku" else study / name) / "model/model.glb" for name in selected}
    assert files and all(p.is_file() for p in files.values())
    output.mkdir()
    result = dict(adapter_sha256=digest(GODOT), renderers={}, swatches={})
    with tempfile.TemporaryDirectory() as source:
        folder = Path(source)
        with zipfile.ZipFile(GODOT) as archive:
            archive.extractall(folder)
        (folder / "project.godot").write_text(PROJECT, encoding="utf-8")
        for method in ("gl_compatibility", "forward_plus") if paint else (None,):
            if method:
                result["swatches"][method] = colours(folder, method)
            data = inspect(folder, output / (method or "headless"), list(files.values()), method)
            result["renderers"][data["renderer"]] = data
        if editor:
            result["renderers"]["editor"] = imported(folder, output, files)
        for report in result["renderers"].values():
            assert [c["name"] for c in report["checks"]] == list(files)
            for name, check in zip(files, report["checks"], strict=True):
                assert check["glb_sha256"] == digest(files[name])
        with (output / "godot.json").open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")
    print("GODOT STUDY PASS")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("study", type=Path)
    p.add_argument("output", type=Path)
    subjects = p.add_mutually_exclusive_group()
    subjects.add_argument("--characters", nargs="+", choices=NAMES, default=NAMES)
    subjects.add_argument("--challenge", action="store_true", help="Run only the separate Kohaku exercise")
    p.add_argument("--editor", action="store_true")
    p.add_argument("--paint", action="store_true")
    opts = p.parse_args()
    selected = ("Kohaku",) if opts.challenge else opts.characters
    test(opts.study.resolve(), opts.output.resolve(), selected, opts.editor, opts.paint)
