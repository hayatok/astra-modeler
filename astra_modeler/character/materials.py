# SPDX-License-Identifier: GPL-3.0-or-later
"""Material roles, linked to editable point colors where applicable."""

import re
from types import SimpleNamespace

from ..forms import _material
from ..spec import keys

BASE = dict(
    skin="F9BE9F",
    rose="F45C53",
    lip="DF4734",
    mouth="8A2931",
    ink="241521",
    brow="392634",
    sclera="E8E0E4",
    iris="119398",
    iris_top="131429",
    iris_light="F4F2AA",
    pupil="100F24",
    glint="FFFDF4",
    nail="E38680",
    hair="2A2442",
    sheen="665C96",
    shadow="161228",
    jacket="326362",
    lining="222138",
    skirt="393755",
    shirt="FFF0D8",
    lace="FBE9D6",
    tights="403741",
    ribbon="C75525",
    gold="F8BD5C",
    gem="02898D",
    boot="704237",
    leather="704031",
    dark="3D2524",
    sole="281D26",
    thread="DAA66E",
    enamel="F0B25F",
)
STYLES = {
    "courier": {},
    "dawn": dict(
        hair="9B4434",
        sheen="ED9A63",
        shadow="542637",
        brow="69352C",
        iris="69B961",
        iris_light="FFF29D",
        iris_top="233930",
        jacket="484568",
        skirt="315358",
        ribbon="488D7F",
        lining="22363B",
        skin="ECA881",
        nail="DE846F",
        rose="D74F42",
        lip="B93F41",
        tights="373347",
        gem="7FDF75",
    ),
    "frost": dict(
        hair="CBD0E6",
        sheen="F7F4FF",
        shadow="6A728E",
        brow="665C73",
        iris="9679EE",
        iris_top="331B53",
        iris_light="FFDBF4",
        jacket="51618D",
        skirt="8F5367",
        ribbon="9F335A",
        gem="9957DC",
        gold="DDD9EF",
    ),
}


def palette(spec):
    style = spec.get("style", "courier")
    if style not in STYLES:
        raise ValueError("Choose courier, dawn or frost")
    colors = keys(spec.get("palette", {}), BASE.keys(), location="palette")
    for value in colors.values():
        if not isinstance(value, str) or not re.fullmatch(r"#?[\da-fA-F]{6}", value, flags=re.ASCII):
            raise ValueError("Use six sRGB hex digits for character colors")
    return {**BASE, **STYLES[style], **colors}


def material(piece, frame, txn):
    role = piece.role
    color = frame.palette[role]
    painted = piece.colors is not None
    key = ("character", role, color, painted)
    if key in txn.colors:
        return txn.colors[key]
    params = dict(color=color, roughness=0.53)
    if role in ("skirt", "jacket", "ribbon", "shirt", "lace", "tights", "lining"):
        params.update(roughness=0.68, grain=dict(scale=180, distance=0.00085, strength=0.31))
    if role in ("boot", "leather", "dark"):
        params.update(roughness=0.44, grain=dict(scale=135, distance=0.0011, strength=0.24))
    if role == "gold":
        params.update(roughness=0.24, metallic=0.69)
    if role in ("gem", "nail", "enamel"):
        params.update(roughness=0.24, metallic=0.15 if role == "gem" else 0)
    if role in ("hair", "shadow", "sheen"):
        params.update(roughness=0.465)
    if role in ("iris", "pupil", "sclera"):
        params.update(roughness=0.33)
    temp = SimpleNamespace(colors={})
    try:
        mat = _material(params, temp)
    finally:
        if temp.colors:
            txn.colors[key] = next(iter(temp.colors.values()))
    mat.name = "Astra • " + role + (" • tint" if painted else "")
    tree = mat.node_tree
    bsdf = next(x for x in tree.nodes if x.type == "BSDF_PRINCIPLED")
    spec = bsdf.inputs.get("Specular IOR Level")
    if spec:
        spec.default_value = {
            "skin": 0.21,
            "hair": 0.11,
            "iris": 0.095,
            "sclera": 0.19,
            "ink": 0.08,
            "brow": 0.10,
            "pupil": 0.08,
            "shadow": 0.13,
        }.get(role, 0.37)
    if painted:
        node = tree.nodes.new("ShaderNodeVertexColor")
        node.layer_name = "Astra.tint"
        node.location = (-410, 300)
        tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    glow = {
        "glint": 1.30,
        "gold": 0.093 if painted else 0.008,
        "iris": 0.255,
        "gem": 0.14,
        "sclera": 0.09,
        "skin": 0.028,
        "hair": 0.035,
    }.get(role)
    if glow:
        if painted:
            tree.links.new(node.outputs["Color"], bsdf.inputs["Emission Color"])
        else:
            bsdf.inputs["Emission Color"].default_value = mat.diffuse_color
        bsdf.inputs["Emission Strength"].default_value = glow
    return mat
