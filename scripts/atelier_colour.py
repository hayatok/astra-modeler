# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the final release with and without a paint sheet on the same 73 clumps.

The experiment recorded in atelier_challenge.py stops before this pass. Use
the frozen exercise as input, leave it intact and write to an empty folder.
"""

import argparse
import hashlib
import json
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

from atelier_challenge import LAYOUT, PICTURE, SOURCE, assemble_evidence
from atelier_examples import ALL, invoke
from atelier_kit import check_plan
from atelier_report import digest, read, verify_renderer
from package import EXT, SKILL, package

PAINT = SOURCE / "flight.svg"
COMMON = ("front", "turn", "side", "back", "chest", "portrait", "hand", "boot", "quarter", "nape")
POSTURES = (
    ("wave", "Joy=0.86", ("front", "turn", "portrait", "hand")),
    ("present", "Joy=0.43", ("turn", "other", "portrait", "hand")),
    ("bend", "Blink=1", ("side", "quarter", "knees")),
)


def run(challenge, root, height, resume=False):
    for tool in (EXT, SKILL):
        package(tool, validate=True)
    assert assemble_evidence(challenge) == read(challenge / "evidence.json")
    original = challenge / "model/recipe.json"
    config = dict(
        skill=digest(SKILL), addon=digest(EXT), recipe=digest(original), paint=digest(PAINT), height=height
    )
    if resume:
        assert config == read(root / "input.json")
    else:
        root.mkdir()
        save(root / "input.json", config)
    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(SKILL) as archive:
            archive.extractall(temp)
        program = Path(temp) / "astra-modeler/scripts/astra_modeler/agent.py"

        def capture(name, *args):
            target = root / name
            if not resume or not target.exists():
                invoke(sys.executable, program, "atelier", *args, "-o", target)

        plain = ["--recipe", original]
        draw = ["--guide", LAYOUT, "--drawing", PICTURE]
        render = ["--height", height, "--samples", 8, "--require-pass"]
        save_game = ["--glb", "--motion"]
        capture("plan", *plain, "--paint-svg", PAINT, "--plan-hair")
        capture("native", root / "plan/hair.blend", "--plan-hair")
        capture("plain", *plain, *draw, *render, *save_game, "--views", *COMMON)
        capture(
            "model",
            "--recipe",
            root / "plan/recipe.json",
            *draw,
            *render,
            *save_game,
            "--against",
            root / "plain",
            "--views",
            *ALL,
        )
        model = root / "model/model.blend"
        capture("reopen", model, "--no-render", "--require-pass", *save_game)
        for name, expression, views in POSTURES:
            capture(name, model, *render, "--pose", name, "--expression", expression, "--views", *views)
    save(root / "colour.json", verify(challenge, root))
    print("PAINTED CHARACTER PASS", root)


def save(path, data):
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, indent=2, allow_nan=False, ensure_ascii=False)
        output.write("\n")


def verify(challenge, root):
    source = read(challenge / "evidence.json")
    model = root / "model"
    control = root / "plain"
    before = read(control / "recipe.json")
    painted = read(model / "recipe.json")
    assert before == read(challenge / "model/recipe.json")
    assert {k: v for k, v in painted.items() if k != "paint"} == before
    assert read(root / "plan/recipe.json") == painted
    check_plan(model, root / "plan")
    check_plan(model, root / "native")
    cfg = read(root / "input.json")
    assert cfg["recipe"] == source["stages"]["model"]["recipe_sha256"] == digest(control / "recipe.json")
    verify_renderer(EXT, cfg["addon"])
    verify_renderer(SKILL, cfg["skill"])
    assert cfg["paint"] == digest(PAINT)
    assert read(control / "hair.json") == read(model / "hair.json") == read(challenge / "model/hair.json")
    captures = {}
    for name in ("plain", "model", "reopen", *(p[0] for p in POSTURES)):
        folder = root / name
        audit = read(folder / "audit.json")
        assert audit["passed"] and not audit["errors"] and not audit["review"]
        assert not audit["unavailable_poses"]
        assert audit["body"] == source["stages"]["model"]["body"]
        assert read(folder / "recipe.json") == (before if name == "plain" else painted)
        if name != "plain":
            for key in ("paint.json", "paint.svg", "paint-map.svg"):
                assert digest(folder / key) == digest(model / key)
        frames = {}
        for row in read(folder / "handoff.json")["renders"]:
            assert row["file"] == row["view"] + ".png"
            assert digest(folder / row["file"]) == row["sha256"]
            frames[row["view"]] = row["sha256"]
        captures[name] = dict(triangles=audit["triangles"], shots=frames, checks=list(audit["poses"]))
    revision = read(model / "revision.json")
    camera = {
        row["view"]: row["rgb_mean_change_255"] for row in revision["pairs"] if row["mode"] == "camera"
    }
    assert set(camera) == set(COMMON)
    assert camera["chest"] > 1 and camera["hand"] > 1
    silhouette = {
        row["view"]: row["silhouette_changed_pixels"]
        for row in revision["pairs"]
        if row["mode"] == "aligned"
    }
    assert set(silhouette) == {"front-aligned", "side-aligned", "back-aligned"}
    assert not any(silhouette.values()), silhouette
    report = read(model / "paint.json")["at_generation"]
    assert len(report) == len(painted["paint"])
    assert {row["path"] for row in report} == {p["id"] for p in painted["paint"]}
    assert all(row.get("vertices") or row.get("mapped_pixels", 0) > 0 for row in report)
    exports = {name: read(root / name / "export.json") for name in ["plain", "model", "reopen"]}
    for name, info in exports.items():
        assert info["triangles"] == source["game"]["triangles"]
        assert info["textures"] == 1 and info["animated"]
        assert info["joints"] == source["game"]["joints"]
        assert (root / name / "model.glb").stat().st_size == info["bytes"]
    products = {
        k: digest(model / k)
        for k in (
            "recipe.json",
            "model.blend",
            "model.glb",
            "paint.svg",
            "paint.json",
            "paint-map.svg",
            "model.html",
            "surfaces.json",
        )
    }
    return dict(
        inputs=cfg,
        products=products,
        export=exports,
        poses=captures,
        operations=report,
        camera_changes=camera,
        silhouette_changed=silhouette,
        reopen_sha256=digest(root / "reopen/model.glb"),
    )


def channels(raw):
    """Compare Astra GLBs per triangle corner even when paint introduces UV seams."""
    magic, version, size, length, kind = struct.unpack_from("<4sIIII", raw)
    assert (magic, version, size, kind) == (b"glTF", 2, len(raw), 0x4E4F534A)
    doc = json.loads(raw[20 : 20 + length])
    blob = memoryview(raw)[28 + length :]
    assert doc["buffers"] == [{"byteLength": len(blob)}]
    assert struct.unpack_from("<II", raw, 20 + length) == (len(blob), 0x004E4942)
    (mesh,) = doc["meshes"]
    (primitive,) = mesh["primitives"]
    attrs = primitive["attributes"]
    assert len(primitive["targets"]) == 7 and len(doc["animations"]) == 1

    def view(record):
        span = doc["bufferViews"][record["bufferView"]]
        assert span["buffer"] == 0 and "byteStride" not in span and not record.get("byteOffset")
        start = span["byteOffset"]
        stop = start + span["byteLength"]
        assert 0 <= start < stop <= len(blob)
        return blob[start:stop]

    def indices(record):
        fmt = {5123: "<H", 5125: "<I"}[record["componentType"]]
        return [i for (i,) in struct.iter_unpack(fmt, view(record))]

    sequence = indices(doc["accessors"][primitive["indices"]])
    assert len(sequence) % 3 == 0
    count = doc["accessors"][attrs["POSITION"]]["count"]
    assert min(sequence) == 0 and max(sequence) == count - 1

    def corners(index):
        attr = doc["accessors"][index]
        assert attr["count"] == count
        size = {"VEC2": 2, "VEC3": 3, "VEC4": 4}[attr["type"]]
        size *= {5126: 4, 5121: 1, 5123: 2}[attr["componentType"]]
        if "sparse" in attr:
            sparse = attr["sparse"]
            values = view(sparse["values"])
            ids = indices(sparse["indices"])
            assert len(values) == len(ids) * size and len(ids) == sparse["count"]
            table = [bytes(size)] * count
            for i, k in enumerate(ids):
                table[k] = bytes(values[i * size : (i + 1) * size])
        else:
            data = bytes(view(attr))
            assert len(data) == size * count
            table = [data[i : i + size] for i in range(0, len(data), size)]
        h = hashlib.sha256()
        for start in range(0, len(sequence), 8192):
            h.update(b"".join(table[i] for i in sequence[start : start + 8192]))
        return h.hexdigest()

    (skin,) = doc["skins"]
    (clip,) = doc["animations"]
    labels = mesh["extras"]["targetNames"]
    fixed = [doc["nodes"], skin, clip, labels]
    graph = hashlib.sha256(json.dumps(fixed, sort_keys=True, allow_nan=False).encode())
    values = [skin["inverseBindMatrices"]]
    for sampler in clip["samplers"]:
        values.extend([sampler["input"], sampler["output"]])
    for idx in values:
        graph.update(view(doc["accessors"][idx]))
    return dict(
        file=hashlib.sha256(raw).hexdigest(),
        vertices=count,
        triangles=len(sequence) // 3,
        layers={key: corners(index) for key, index in attrs.items()},
        expressions={k: corners(v["POSITION"]) for k, v in zip(labels, primitive["targets"], strict=True)},
        skeleton_and_animation=graph.hexdigest(),
        image=hashlib.sha256(view(doc["images"][0])).hexdigest(),
    )


def check_channels(report):
    pieces = report["streams"]
    for stage in ("plain", "model", "reopen"):
        for key in ("triangles", "vertices"):
            assert pieces[stage][key] == report["export"][stage][key]
    before, after = pieces["plain"], pieces["model"]
    assert after["file"] == report["products"]["model.glb"]
    assert pieces["reopen"]["file"] == report["reopen_sha256"]
    assert before["image"] != after["image"]
    assert before["vertices"] < after["vertices"]
    assert before["triangles"] == after["triangles"]
    for key in ("expressions", "skeleton_and_animation"):
        assert before[key] == after[key], key
    assert before["layers"].keys() == after["layers"].keys()
    changed = {k for k, v in before["layers"].items() if v != after["layers"][k]}
    assert changed == {"COLOR_0", "TEXCOORD_0"}, changed


def checked_capture(challenge, root):
    """Enrich the original camera and pose records with GLB stream comparisons."""
    record = verify(challenge, root)
    assert record == read(root / "colour.json")
    record["streams"] = {
        stage: channels((root / stage / "model.glb").read_bytes()) for stage in ("plain", "model", "reopen")
    }
    check_channels(record)
    return record


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("challenge", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--height", type=int, default=1800)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--resume", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        checked_capture(args.challenge, args.output)
        print("PAINTED CHARACTER REVIEW PASS")
    else:
        run(args.challenge.resolve(), args.output.resolve(), args.height, args.resume)
