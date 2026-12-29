# SPDX-License-Identifier: GPL-3.0-or-later
"""The same bounded, inert design inputs are used by Blender, the CLI and the skill."""

from ..character.construct import collection_name
from ..character.materials import palette
from ..spec import integer, keys, number, vector
from .brush import layers

FORMAT = "astra-atelier-1"
ZONE = ("fringe", "temple", "crown", "back", "tail", "custom")
RANK = ("primary", "secondary", "accent")
# Default, minimum, maximum. Ratios are relative to the underlying control cage.
LIMITS = {
    "body": {
        "height": (1.68, 1.25, 2.2),
        "head": (1.0, 0.90, 1.18),
        "shoulders": (1.0, 0.9, 1.21),
        "torso": (1.0, 0.90, 1.15),
        "chest": (1.0, 0.92, 1.2),
        "thighs": (1.0, 0.89, 1.15),
        "knees": (1.0, 0.81, 1.32),
        "definition": (0.28, 0.0, 1.0),
        "grip": (0.22, 0.0, 1.0),
        "waist": (1.0, 0.88, 1.21),
        "hips": (1.0, 0.91, 1.19),
        "depth": (1.0, 0.89, 1.12),
        "legs": (1.0, 0.86, 1.12),
        "calves": (1.0, 0.84, 1.22),
        "arms": (1.0, 0.9, 1.25),
        "reach": (1.0, 0.92, 1.27),
        "elbow": (1.0, 0.86, 1.14),
        "stance": (1.0, 0.80, 1.35),
        "spread": (1.0, 0.85, 1.7),
        "bust": (1.0, 0.45, 1.12),
        "slope_offset": (3.25, -2.0, 8.0),
        "upper_offset": (0.0, -17.0, 17.0),
        "hip_offset": (0.0, -16.0, 16.0),
        "knee_offset": (0.0, -13.0, 13.0),
    },
    "face": {
        "width": (1.0, 0.91, 1.09),
        "cheeks": (1.0, 0.83, 1.17),
        "eye_level": (0.0, -2.6, 2.6),
        "lid_curve": (1.0, 0.69, 1.39),
        "pupil_size": (1.0, 0.72, 1.34),
        "mouth_width": (1.0, 0.75, 1.28),
        "mouth_level": (0.0, -2.6, 2.1),
        "jaw": (1.0, 0.83, 1.16),
        "chin": (0.0, -3.5, 4.0),
        "nose": (1.0, 0.64, 1.26),
        "eyes": (1.0, 0.82, 1.14),
        "spacing": (1.0, 0.90, 1.09),
        "opening": (1.0, 0.74, 1.22),
        "tilt": (0.0, -2.0, 1.8),
        "iris": (1.0, 0.81, 1.15),
        "brow": (0.0, -1, 1),
        "brow_level": (0.0, -3.0, 3.0),
        "brow_arch": (1.0, 0.1, 1.75),
        "lash": (1.0, 0.65, 1.32),
        "blush": (1.0, 0.0, 1.38),
        "smile": (0.65, -1, 1),
        "mouth": (0.04, 0, 1),
    },
    "hair": {
        "length": (1.0, 0.63, 1.48),
        "volume": (1.0, 0.82, 1.2),
        "bangs": (1.0, 0.80, 1.13),
        "swing": (0.55, -1.0, 1.0),
        "shine": (1.0, 0.0, 1.4),
        "clearance": (0.93, 0.0, 1.0),
        "part": (0.0, -1.0, 1.0),
        "whorl": (0.0, -1.0, 1.0),
        "lift": (0.45, 0.0, 1.0),
        "rhythm": (0.7, 0.0, 1.0),
        "feather": (0.72, 0.0, 1.0),
        "plaits": (8, 4, 10),
        "waves": (0.0, 0.0, 1.0),
        "braid_width": (1.0, 0.70, 1.37),
        "ombre": (0.0, 0.0, 1.0),
    },
    "outfit": {
        "lapel": (0.82, 0.0, 1.0),
        "hem": (0.5, 0.0, 1.0),
        "wrinkles": (0.78, 0.0, 1.25),
        "length": (1.0, 0.87, 1.95),
        "flare": (1.0, 0.93, 1.27),
        "folds": (16, 8, 28),
        "boot": (1.0, 0.76, 2.88),
    },
    "finish": {
        "stroke": (1.0, 0.0, 1.7),
        "accents": (1.0, 0.0, 1.0),
        "fringe_shadow": (1.0, 0.0, 1.4),
        "occlusion": (0.86, 0, 1.45),
        "shadow": (1.0, 0.0, 1.35),
    },
}
CHOICES = {
    "hair": {
        "style": ("tail", "bob", "flow", "crop", "braids", "free"),
        "ribbon": ("bow", "band", "none"),
        "clips": ("pair", "none", "bar"),
        "tuck": ("none", "left", "right", "both"),
        "fringe": ("sweep", "straight", "split"),
    },
    "outfit": {
        "style": ("pleated", "shorts", "tailored", "training", "sport"),
        "shoes": ("heel", "runner"),
        "sash": ("left", "right", "none"),
        "neck": ("sun", "tie", "plain"),
        "sleeve": ("bare", "glove", "puff", "bolero"),
        "trim": ("piping", "uniform", "minimal"),
    },
}
COLORS = dict(
    hair="453954",
    shadow="201832",
    sheen="B78299",
    brow="683947",
    skin="FFCFB4",
    nail="F9B4AE",
    lip="EF7670",
    iris="348DA9",
    iris_top="19264E",
    iris_light="ACECC2",
    rose="FF766C",
    sclera="FFFBF7",
    ink="351C25",
    jacket="2B3049",
    lining="232039",
    shirt="FFF1DF",
    ribbon="2E9A9A",
    skirt="383750",
    tights="211E37",
    boot="302D49",
    leather="FCE9CD",
    dark="56253A",
    gold="F8B44D",
    enamel="DB5255",
    gem="09CED5",
)


def resolve(src):
    keys(
        src,
        (
            "format",
            "name",
            "quality",
            "palette",
            "locks",
            "lock_style",
            "light",
            "sculpt",
            "emblem",
            "paint",
            *LIMITS,
        ),
        location="atelier",
    )
    if src.get("format", FORMAT) != FORMAT:
        raise ValueError(f"Expected {FORMAT}")
    name = src.get("name", "Character")
    collection_name(name)
    quality = src.get("quality", "game")
    if quality not in ("game", "studio"):
        raise ValueError("Choose game or studio quality")
    colors = palette({"palette": src.get("palette", {})})
    colors.update({k: v for k, v in COLORS.items() if k not in src.get("palette", {})})
    light = vector(src.get("light", [-0.54, -0.63, 0.66]), name="key light")
    if not 1e-4 < sum(d * d for d in light) < 1e4:
        raise ValueError("Choose a finite, nonzero light direction")
    result = dict(
        format=FORMAT,
        name=name,
        quality=quality,
        palette=colors,
        light=light,
        sculpt=layers(src.get("sculpt", [])),
    )
    for group, bounds in LIMITS.items():
        choices = CHOICES.get(group, {})
        data = keys(src.get(group, {}), (*bounds, *choices), location=group)
        out = {}
        for k, (default, low, high) in bounds.items():
            convert = integer if k in ("folds", "plaits") else number
            out[k] = convert(data.get(k, default), low, high, group + "." + k)
        for k, options in choices.items():
            out[k] = data.get(k, options[0])
            if out[k] not in options:
                raise ValueError(group + "." + k + " must be one of " + ", ".join(options))
        result[group] = out
    if result["hair"]["style"] == "free" and "clips" not in src.get("hair", {}):
        result["hair"]["clips"] = "none"
    if result["hair"]["style"] != "tail":
        result["hair"]["ribbon"] = "none"
    if result["outfit"]["style"] != "pleated":
        result["outfit"].update(sash="none", trim="piping")
    if result["outfit"]["style"] == "training":
        result["outfit"].update(neck="plain", sash="none", sleeve="bare")
    if result["outfit"]["style"] == "sport":
        result["outfit"]["neck"] = "plain"
        for key, val in (("shoes", "runner"), ("sleeve", "glove")):
            if key not in src.get("outfit", {}):
                result["outfit"][key] = val
    if "emblem" in src:
        from .insignia import validate

        result["emblem"] = validate(src["emblem"])
    if "paint" in src:
        from . import pigment

        result["paint"] = pigment.validate(src["paint"], settings=result)
    locks = src.get("locks", {})
    if not isinstance(locks, dict) or len(locks) > 96:
        raise ValueError("Use an object with up to 96 lock paths")
    result["locks"] = {}
    for name, path in locks.items():
        if (
            not isinstance(name, str)
            or not name.isascii()
            or not name.isalnum()
            or not 1 <= len(name) <= 16
        ):
            raise ValueError("Use a short alphanumeric lock name")
        if not isinstance(path, list) or not 3 <= len(path) <= 36:
            raise ValueError("Each lock needs 3 to 36 knots")
        rows = [vector(v, 5, "x, depth, row, half width, thickness") for v in path]
        if any(
            max(abs(i) for i in v[:3]) > 700 or not 0 < v[3] <= 80 or not 0 < v[4] <= 50 for v in rows[:-1]
        ):
            raise ValueError("Use positive lock sections within the hair work area")
        if rows[-1][3:] != [0, 0] or max(map(abs, rows[-1][:3])) > 700:
            raise ValueError("Use a single tip ending in 0, 0")
        result["locks"][name] = rows
    if result["hair"]["style"] == "free" and not result["locks"]:
        raise ValueError("Free hair requires named lock paths. Load a recipe containing locks first")
    styles = keys(src.get("lock_style", {}), result["locks"].keys(), location="lock_style")
    result["lock_style"] = {}
    for k, style in styles.items():
        where = "lock_style." + k
        keys(
            style, ("zone", "rank", "facing", "turn", "tone", "detail", "segments", "weave"), location=where
        )
        opt = {}
        for field, choices in (("zone", ZONE), ("rank", RANK)):
            if field in style:
                if style[field] not in choices:
                    raise ValueError(f"{where}.{field} must be one of {', '.join(choices)}")
                opt[field] = style[field]
        if "facing" in style:
            opt["facing"] = vector(style["facing"], 3, where + ".facing")
            if not 1e-4 < sum(d * d for d in opt["facing"]) < 1e4:
                raise ValueError("Choose a finite, nonzero lock facing")
        for field, lo, hi, check in (
            ("tone", 0.2, 1.6, number),
            ("turn", -170, 170, number),
            ("detail", 0, 3, integer),
            ("segments", 0, 4, integer),
            ("weave", 0, 16, integer),
        ):
            if field in style:
                opt[field] = check(style[field], lo, hi, where + "." + field)
        result["lock_style"][k] = opt
    if sum(v.get("weave", 0) for v in result["lock_style"].values()) > 128:
        raise ValueError("Use up to 128 braid repeats in a hairstyle")
    if sum(v.get("segments", 0) for v in result["lock_style"].values()) > 80:
        raise ValueError("Use up to 80 extra hair bones")
    return result
