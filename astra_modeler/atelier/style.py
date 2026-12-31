# SPDX-License-Identifier: GPL-3.0-or-later
"""A drawing treatment, independent of likeness, expression, camera and lighting."""

PRESETS = ("standard", "cel", "wash", "ink", "jewel")
CONTROLS = {
    "strength": (1.0, 0.0, 1.0),
    "outline_weight": (1.0, 0.25, 1.75),
    "edge_softness": (1.0, 0.25, 2.0),
    "eye_lustre": (1.0, 0.0, 1.6),
    "bridge_ink": (1.0, 0.0, 1.5),
    "lip_colour": (1.0, 0.0, 1.6),
    "hair_gloss": (1.0, 0.0, 1.5),
    "texture": (1.0, 0.0, 1.5),
}


class Look:
    """Interpolate from the original treatment once at construction time.

    These factors do not go back into the artist's palette or fitted face.
    A zero mix or standard recipe is a true bypass, also for morph targets.
    """

    def __init__(self, options=None):
        opts = options or {}
        self.name = opts.get("preset", "standard")
        self.amount = 0 if self.name == "standard" else opts.get("strength", 1.0)
        for key in PRESETS[1:]:
            setattr(self, key, self.amount if key == self.name else 0.0)
        for key in CONTROLS:
            if key != "strength":
                setattr(self, key, opts.get(key, 1.0))

    def blend(self, *, cel=1.0, ink=1.0, wash=1.0, jewel=1.0, control=1.0, start=1.0):
        return (1 - self.amount) * start + control * (
            self.cel * cel + self.ink * ink + self.wash * wash + self.jewel * jewel
        )

    def mono(self, colour):
        if self.ink:
            import numpy as np

            source = np.asarray(colour)
            grey = source @ [0.2126, 0.7152, 0.0722]
            return source + self.ink * (grey[..., None] - source)
        return colour

    def line(self, colour, width, role, palette):
        if not self.amount:
            return colour, width
        import numpy as np

        from ..character.geometry import mix, rgb
        from ..projection import to_srgb

        if self.ink:
            target = rgb("111111")
        elif self.cel:
            target = rgb(palette["ink"]) * 0.56
        else:
            target = rgb(palette["shadow" if role == "hair" else "brow"])
            if role == "skin":
                target = mix(target, rgb(palette["skin"]), 0.39 if self.wash else 0.20)
        code = np.clip(np.rint(to_srgb(mix(rgb(colour), target, self.amount)) * 255), 0, 255)
        return code.astype(np.uint8).tobytes().hex().upper(), width * self.blend(
            cel=1.46, ink=0.91, wash=0.47, jewel=0.64, control=self.outline_weight
        )


def recommend(rgb, cell):
    """Observable heuristics for *starting points*, not a genre classifier."""
    import numpy as np

    from .impression import Study

    cam = cell.get("camera", cell)
    if abs(cam.get("yaw", 0)) > 18 or abs(cam.get("pitch", 0)) > 15:
        raise ValueError("Use a near-frontal portrait for --style auto or choose a named preset")
    view = Study(cell)
    image = view.sample(rgb)
    evidence = view.signals(image)
    if evidence["edge"] < 0.03 or evidence["paper"] - evidence["eye_dark"] < 0.07:
        raise ValueError(
            "The crop contains too little eye contrast. Check its marks or choose a named style"
        )
    soft = evidence["eye_dark"] > 0.25 and evidence["edge"] < 0.26
    flat = evidence["flat"] > 0.87 and evidence["strand"] < 0.37
    if evidence["chroma"] < 0.066:
        preset, reason = "ink", "Very little colour throughout the head"
    elif flat:
        preset, reason = "cel", "Broad areas of flat colour around the cheeks and hair"
    elif soft:
        preset, reason = "wash", "Pale linework and gradual transitions around the eyes"
    else:
        preset, reason = "jewel", "Layered pigment or reflections with high local contrast"
    # Let even a black-ink style leave a tiny nose alone. Relative pigment
    # load keeps a deep skin colour from being mistaken for heavy linework.
    nose = evidence["nose_focus"] / max(0.05, evidence["eye_focus"])
    value = {"cel": 0.26, "wash": 0.092, "ink": 0.11, "jewel": 0.10}[preset]
    opts = {"preset": preset, "bridge_ink": round(float(np.clip(nose / value, 0.12, 1.12)), 3)}
    lip = evidence["lip_focus"] / max(0.05, evidence["eye_focus"])
    if "lip" in view.cell["marks"] and "lip" not in view.cell.get("check", []):
        opts["lip_colour"] = round(
            float(np.clip(lip / {"cel": 0.21, "wash": 0.22, "ink": 0.45, "jewel": 0.3}[preset], 0.27, 1.1)),
            3,
        )
    return dict(
        format="astra-style-1",
        suggested=opts,
        evidence=evidence,
        reason=reason,
        coverage=view.coverage,
        alternatives=[k for k in PRESETS if k != preset],
        note="Starting point from the marked front crop. Check an alternate angle before accepting. Palette and proportions are unchanged.",
    )


def read_reference(path, layout):
    from ..registration import crop_slice, image_data
    from ..spec import digest

    if not layout or "portrait" not in layout:
        raise ValueError("--style auto needs a portrait in --guide and the corresponding --drawing")
    cell = layout["portrait"]
    full, _ = image_data(path)
    y, x = crop_slice(cell, full.shape[1::-1])
    return {**recommend(full[y, x], cell), "source_sha256": digest(path)}
