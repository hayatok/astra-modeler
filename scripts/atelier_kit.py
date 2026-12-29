# SPDX-License-Identifier: GPL-3.0-or-later
"""Bundle the editable example projects separately from the software distribution."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from atelier_examples import INPUTS, NAMES, invoke
from atelier_report import digest, read, verify_renderer
from package import ROOT, SKILL, VERSION, engine_files, package

PREF_ENTRY = """<!doctype html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';base-uri 'none';form-action 'none'">
<meta http-equiv="refresh" content="0;url=./index.html#preference">
<title>Astra アトリエ　好みで比べる</title></head>
<body><a href="./index.html#preference">バージョンを隠して比べる</a></body></html>
"""
SHARED = (
    "model.blend",
    "model.glb",
    "model.html",
    "recipe.json",
    "hair.json",
    "hair.svg",
    "strands.svg",
    "hair.html",
    "export.json",
    "audit.json",
)


def check_plan(folder, plan):
    for key in ("recipe.json", "hair.json"):
        if read(folder / key) != read(plan / key):
            raise ValueError(f"Final guide differs from the fitted character: {folder}, {key}")


def prepare(study, output, names):
    """Build the native hair curves again, retaining the final body proportions."""
    package(SKILL, validate=True)
    verify_renderer(SKILL, read(study / "study.json")["skill"])
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        with zipfile.ZipFile(SKILL) as z:
            z.extractall(d)
        agent = Path(d) / "astra-modeler/scripts/astra_modeler/agent.py"
        for name in names:
            folder = study / name / "model"
            plan = output / name
            if not plan.exists():
                invoke(
                    sys.executable,
                    agent,
                    "atelier",
                    "--plan-hair",
                    "--recipe",
                    folder / "recipe.json",
                    "-o",
                    plan,
                )
            check_plan(folder, plan)
            with tempfile.TemporaryDirectory() as check:
                dest = Path(check) / "reopened"
                invoke(sys.executable, agent, "atelier", plan / "hair.blend", "--plan-hair", "-o", dest)
                check_plan(folder, dest)
            print("NATIVE PLAN PASS", name, flush=True)


def sheet_bytes(file):
    """Use relative segments in the standalone vector plate. Preserve every control coordinate."""

    def coord(n):
        return f"{n / 100:.2f}".rstrip("0").rstrip(".")

    def replace(match):
        values = [[int(round(float(v) * 100)) for v in xy.split(",")] for xy in match[1].split()]
        output = ["M" + ",".join(map(coord, values[0]))]
        for (x, y), (u, v) in zip(values, values[1:]):
            output.append(("l" if len(output) == 1 else " ") + coord(u - x) + "," + coord(v - y))
        return "".join(output)

    text = file.read_text(encoding="utf-8")
    xy = r"-?\d+\.\d{2},-?\d+\.\d{2}"
    text = re.sub(r"M(" + xy + r"(?: " + xy + r")+)(?=Z?\")", replace, text)
    return text.encode("utf-8")


def project(study, plans, name, row):
    source = study / name
    model = source / "model"
    plan = plans / name
    check_plan(model, plan)
    for key, expected in row["hashes"].items():
        assert digest(model / key) == expected
    for key in SHARED:
        yield key, sheet_bytes(model / key) if key == "hair.svg" else model / key
    yield "hair.blend", plan / "hair.blend"
    yield "plan.html", plan / "index.html"
    note = read(plan / "handoff.json")
    note["board"] = "plan.html"
    yield "plan-handoff.json", (json.dumps(note, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if (plan / "fringe-option.json").exists():
        yield "fringe-option.json", plan / "fringe-option.json"
    if "image_sha256" in row:
        ref = INPUTS / (name + ".png")
        assert digest(ref) == row["image_sha256"]
        yield "sheet.png", ref
        yield "guide.json", model / "guide.json"
        yield "portrait-recipe.json", source / "portrait-after/recipe.json"
        yield "portrait-guide.json", source / "portrait-after/guide.json"
    if name == "Sora":
        from atelier_sora import proof

        result = proof(source)
        assert result == read(source / "revision-proof.json")
        dest, setup = source / "finish", source / "finish-plan"
        check_plan(dest, setup)
        for k, checksum in result["hashes"].items():
            assert digest(dest / k) == checksum
        for k in SHARED + ("guide.json",):
            yield "finish/" + k, sheet_bytes(dest / k) if k == "hair.svg" else dest / k
        yield "finish/hair.blend", setup / "hair.blend"
        yield "finish/plan.html", setup / "index.html"
        yield "finish/revision.json", source / "revision-proof.json"
    if name == "Yura":
        yield "emblem.svg", model / "emblem.svg"
        yield "fringe-before.json", source / "hair-start/recipe.json"
        yield "fringe-before.html", source / "hair-start/index.html"
        yield "fringe-raised.json", source / "hair-start/fringe-option.json"


def project_archive(target, contents, check):
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    hashes = {}
    with tempfile.TemporaryDirectory(dir=target.parent) as d:
        path = Path(d) / "projects.zip"
        with zipfile.ZipFile(path, "x") as archive:
            for name, source in contents:
                assert name not in hashes and name != "SHA256SUMS.txt"
                blob = source if isinstance(source, bytes) else source.read_bytes()
                hashes[name] = hashlib.sha256(blob).hexdigest()
                write(archive, name, blob)
            sums = "".join(f"{v}  {k}\n" for k, v in sorted(hashes.items()))
            write(archive, "SHA256SUMS.txt", sums.encode("utf-8"))
        check(path)
        os.link(path, target)


def write(archive, name, blob):
    info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
    info.external_attr = 0o100644 << 16
    archive.writestr(info, blob, compress_type=zipfile.ZIP_DEFLATED, compresslevel=5)


def hashes_in(z):
    hashes = {}
    for line in z.read("SHA256SUMS.txt").decode("utf-8").splitlines():
        expected, entry = line.split("  ", 1)
        assert entry not in hashes and len(expected) == 64
        hashes[entry] = expected
    assert len(hashes) + 1 == len(z.infolist())
    assert set(z.namelist()) == set(hashes) | {"SHA256SUMS.txt"}
    for entry, expected in hashes.items():
        assert not entry.startswith("/") and "\\" not in entry and ".." not in entry.split("/")
        assert hashlib.sha256(z.read(entry)).hexdigest() == expected, entry
    return hashes


def verify(archive):
    with zipfile.ZipFile(archive) as z:
        hashes = hashes_in(z)
        required = {
            f"{n}/{k}" for n in NAMES for k in SHARED + ("hair.blend", "plan.html", "plan-handoff.json")
        }
        required.add("preference.html")
        required.update("Sora/finish/" + k for k in SHARED + ("hair.blend", "plan.html", "revision.json"))
        proof = json.loads(z.read("Sora/finish/revision.json"))
        assert hashes["Sora/recipe.json"] == proof["input_recipe"]
        for k, expected in proof["hashes"].items():
            assert hashes["Sora/finish/" + k] == expected
        required.update({"Yura/fringe-before.html", "Yura/fringe-raised.json", "guide-editor.html"})
        required.update("godot/" + key for key, _ in engine_files())
        assert required | {"index.html", "README-ja.md", "ATELIER-ja.md"} <= set(hashes)
        assert b'"includesModels":true' in z.read("index.html")
        print("KIT PASS", len(hashes), "files", digest(archive))


def study_files(study, plans, report, gallery):
    rows = read(report)
    assert rows["study"]["version"] == VERSION
    verify_renderer(SKILL, rows["study"]["skill"])
    results = rows["characters"]
    content = gallery.read_text(encoding="utf-8")
    marker = 'const study={"characters":'
    assert content.count(marker) == 1
    # Only the copy in the extracted kit can link to neighbouring local files.
    index = content.replace(marker, 'const study={"includesModels":true,"characters":')
    yield "index.html", index.encode("utf-8")
    yield "preference.html", PREF_ENTRY.encode("utf-8")
    yield "README-ja.md", ROOT / "docs/v10/kit-ja.md"
    yield "ATELIER-ja.md", ROOT / "astra_modeler/ATELIER-ja.md"
    yield "guide-editor.html", ROOT / "astra_modeler/atelier/guide.html"
    yield "study.json", report
    for key, file in engine_files():
        yield "godot/" + key, file
    for name in NAMES:
        for key, file in project(study, plans, name, results[name]):
            yield name + "/" + key, file


def kohaku_files(source, colour, gallery):
    from atelier_challenge import SOURCE, assemble_evidence
    from atelier_colour import checked_capture

    assert read(source / "evidence.json") == assemble_evidence(source)
    receipt = checked_capture(source, colour)
    content = gallery.read_text(encoding="utf-8")
    assert content.count("const kit=false;") == 1
    index = content.replace("const kit=false;", "const kit=true;")
    yield "index.html", index.encode("utf-8")
    yield "README-ja.md", ROOT / "docs/v10/kohaku-ja.md"
    yield "ATELIER-ja.md", ROOT / "astra_modeler/ATELIER-ja.md"
    yield "sheet.png", SOURCE / "Kohaku.png"
    yield "guide.json", SOURCE / "guide.json"
    yield "emblem.svg", colour / "model/emblem.svg"
    yield "evidence.json", source / "evidence.json"
    yield (
        "colour.json",
        (json.dumps(receipt, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8"),
    )
    yield "design.py", SOURCE / "design.py"
    for key in SHARED + ("surfaces.json", "paint-map.svg", "paint.svg", "paint.json"):
        path = colour / "model" / key
        yield key, sheet_bytes(path) if key == "hair.svg" else path
    for stage in ("mass", "layer"):
        plan = source / ("plan-" + stage)
        check_plan(source / stage, plan)
        yield stage + "/plan.html", plan / "index.html"
        yield stage + "/hair.blend", plan / "hair.blend"
        yield stage + "/recipe.json", plan / "recipe.json"
        yield stage + "/strands.svg", plan / "strands.svg"
    yield "base/recipe.json", colour / "plain/recipe.json"
    yield "hair.blend", colour / "plan/hair.blend"
    yield "plan.html", colour / "plan/index.html"
    yield "fringe-before.html", source / "unraised/index.html"
    yield "fringe-before.json", source / "unraised/recipe.json"
    note = read(colour / "plan/handoff.json")
    note["board"] = "plan.html"
    yield "plan-handoff.json", (json.dumps(note, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def verify_kohaku(archive):
    from atelier_colour import channels, check_channels

    with zipfile.ZipFile(archive) as z:
        checks = hashes_in(z)
        assert set(SHARED) | {
            "plan.html",
            "hair.blend",
            "sheet.png",
            "mass/recipe.json",
            "layer/recipe.json",
            "fringe-before.json",
            "fringe-before.html",
            "paint.svg",
            "paint-map.svg",
            "surfaces.json",
            "base/recipe.json",
            "colour.json",
            "guide.json",
            "emblem.svg",
            "plan-handoff.json",
        } <= set(checks)
        report = json.loads(z.read("evidence.json"))
        proof = json.loads(z.read("colour.json"))
        verify_renderer(SKILL, proof["inputs"]["skill"])
        check_channels(proof)
        assert channels(z.read("model.glb")) == proof["streams"]["model"]
        for name, checksum in proof["products"].items():
            assert checks[name] == checksum, name
        for step in ("mass", "layer", "model"):
            prefix = "base/" if step == "model" else step + "/"
            assert checks[prefix + "recipe.json"] == report["stages"][step]["recipe_sha256"]
        base = json.loads(z.read("base/recipe.json"))
        design = json.loads(z.read("recipe.json"))
        colours = design.pop("paint")
        assert design == base and len(colours) == len(proof["operations"])
        assert z.read("model.glb")[:4] == b"glTF"
        for name in ("hair.blend", "model.blend"):
            assert z.getinfo(name).file_size > 50000
        assert b"const kit=true;" in z.read("index.html")
        assert b"data-chart=" in z.read("paint.svg")
        assert checks["ATELIER-ja.md"] == digest(ROOT / "astra_modeler/ATELIER-ja.md")
        assert checks["README-ja.md"] == digest(ROOT / "docs/v10/kohaku-ja.md")
        assert checks["sheet.png"] == report["inputs"]["Kohaku.png"]
        print("KOHAKU KIT PASS", len(checks), "files", digest(archive))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Do not disable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="task", required=True)
    curves = cmd.add_parser("plans")
    curves.add_argument("study", type=Path)
    curves.add_argument("plans", type=Path)
    curves.add_argument("--characters", choices=NAMES, nargs="+", default=NAMES)
    build = cmd.add_parser("build")
    for key in ("study", "plans", "report", "gallery", "target"):
        build.add_argument(key, type=Path)
    kohaku = cmd.add_parser("kohaku")
    for key in ("study", "colour", "gallery", "target"):
        kohaku.add_argument(key, type=Path)
    cmd.add_parser("verify-kohaku").add_argument("target", type=Path)
    cmd.add_parser("verify").add_argument("target", type=Path)
    args = parser.parse_args()
    if args.task == "plans":
        prepare(args.study, args.plans, args.characters)
    elif args.task == "build":
        project_archive(args.target, study_files(args.study, args.plans, args.report, args.gallery), verify)
    elif args.task == "kohaku":
        project_archive(args.target, kohaku_files(args.study, args.colour, args.gallery), verify_kohaku)
    elif args.task == "verify-kohaku":
        verify_kohaku(args.target)
    else:
        verify(args.target)
