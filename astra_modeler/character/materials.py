# SPDX-License-Identifier: GPL-3.0-or-later
import re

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


def palette(spec):
    colors = keys(spec.get("palette", {}), BASE.keys(), location="palette")
    for value in colors.values():
        if not isinstance(value, str) or not re.fullmatch(r"#?[\da-fA-F]{6}", value, flags=re.ASCII):
            raise ValueError("Use six sRGB hex digits for character colors")
    return {**BASE, **colors}
