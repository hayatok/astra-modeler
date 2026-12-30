# SPDX-License-Identifier: GPL-3.0-or-later
"""Study the drawing and the actual render in one fixed, face-sized window.

All coordinates derive from the drawing. We never recenter a candidate on its
own eyes. Reserved marks and pixels outside the portrait crop stay out of the
analysis. These are visible cues for an art review, not a rating of beauty.
"""

import numpy as np

SIZE = 240
LUMA = np.array([0.2126, 0.7152, 0.0722])


def window(cell):
    """One unit = the perpendicular distance from the eyes to the chin."""
    marks = {k: np.asarray(p, float) for k, p in cell["marks"].items() if k not in cell.get("check", [])}
    eyes = []
    for s in (".R", ".L"):
        for pair in (("inner", "outer"), ("upper", "lower"), ("pupil",)):
            if all(k + s in marks for k in pair):
                eyes.append(np.mean([marks[k + s] for k in pair], axis=0))
                break
        else:
            raise ValueError("Mark both corners or both lids of each eye for the impression study")
    mid = np.mean(eyes, axis=0)
    axis = eyes[1] - eyes[0]
    if np.linalg.norm(axis) < 8:
        raise ValueError("Separate the eyes in the portrait")
    axis /= np.linalg.norm(axis)
    down = np.array([-axis[1], axis[0]])
    size = float((marks["chin"] - mid) @ down)
    if size < 30 or not 0.25 < np.linalg.norm(eyes[1] - eyes[0]) / size < 1.7:
        raise ValueError("Use a larger, upright portrait with the character's right eye on the left")
    # Axis perpendicular to the canthi absorbs small amounts of head roll.
    turn = np.array([axis, down]) * size
    coords = {k: (v - mid) @ np.linalg.inv(turn) for k, v in marks.items()}
    return mid, turn, coords


class Study:
    """Apply the same crop, orientation and masks to all candidates."""

    def __init__(self, cell):
        self.cell = cell
        self.mid, self.transform, coords = window(cell)
        self.width, self.height = cell["crop"][2:]
        y, x = np.mgrid[0:SIZE, 0:SIZE] + 0.5
        x = (x / SIZE - 0.5) * 2
        y = (y / SIZE - 0.4) * 2
        px, py = (np.stack([x, y], -1) @ self.transform + self.mid - 0.5).transpose(2, 0, 1)
        self.valid = (px >= 0) & (py >= 0) & (px <= self.width - 1) & (py <= self.height - 1)
        self.x = np.clip(px, 0, self.width - 1.001)
        self.y = np.clip(py, 0, self.height - 1.001)
        a = abs(x)
        nose = np.clip(coords["nose"][1], 0.16, 0.60)
        lip = np.clip(coords.get("lip", (0, 0.64))[1], 0.38, 0.84)
        radius = np.interp(
            y, [-0.7, -0.27, 0.10, 0.43, 0.67, 0.9, 1.03], [0.57, 0.72, 0.75, 0.66, 0.49, 0.24, 0]
        )
        center = (y > -0.45) & (y < 1) & (a < radius)
        cheeks = (a > 0.29) & (a < 0.54) & (y > 0.21) & (y < 0.39)
        eye = (a > 0.11) & (a < 0.65) & (y > -0.14) & (y < 0.14)
        self.masks = {
            "face": center,
            "eyes": eye,
            "cheeks": cheeks,
            "brows": (a > 0.12) & (a < 0.58) & (y > -0.34) & (y <= -0.14),
            "bridge": (a < 0.125) & (y > 0.09) & (y < min(nose + 0.065, lip - 0.058)),
            "lips": (a < 0.25) & (y > lip - 0.074) & (y < lip + 0.112),
            "temples": (a > 0.7) & (a < 0.98) & (y < -0.11) & (y > -0.7),
            "fringe": (a < 0.88) & (y < -0.40) & (y > -0.75),
        }
        for k, v in self.masks.items():
            if k not in {"temples", "fringe"} and self.valid[v].mean() < 0.84:
                raise ValueError("Include the eyes, cheeks, mouth and chin inside one portrait crop")
            self.masks[k] = v & self.valid
        self.coverage = round(float(self.valid.mean()), 4)

    def sample(self, image):
        if image.shape != (self.height, self.width, 3):
            raise ValueError(
                "Compare the registered portrait with the original crop at the same resolution"
            )
        x, y = self.x, self.y
        i, j = x.astype(int), y.astype(int)
        fx, fy = (x - i)[..., None], (y - j)[..., None]
        a = (1 - fx) * image[j, i] + fx * image[j, i + 1]
        b = (1 - fx) * image[j + 1, i] + fx * image[j + 1, i + 1]
        return ((1 - fy) * a + fy * b) / 255

    def signals(self, rgb):
        """Use distributions to limit the effect of a stray line or a few white highlights."""
        g = rgb @ LUMA
        chroma = np.ptp(rgb, axis=2)
        m = self.masks
        diff = np.hypot(*np.gradient(g))
        hair = m["temples"] | m["fringe"]
        face, eyes, skin = m["face"], m["eyes"], m["cheeks"]
        if hair.sum() < 100:
            hair = face

        def q(x, p):
            return np.percentile(x, p)

        level = q(g[skin], 65)

        def focus(key):
            return np.maximum(0, level - g[m[key]]).mean()

        stats = dict(
            chroma=q(chroma[face | hair], 94),
            eye_dark=q(g[eyes], 4),
            paper=level,
            cheek_variation=np.std(g[skin]),
            flat=np.mean(diff[skin] < 0.006),
            strand=np.mean(diff[hair] > 0.022),
            highlights=np.mean(g[hair] > 0.87),
            edge=q(diff[eyes], 95),
            eye_focus=focus("eyes"),
            brow_focus=focus("brows"),
            nose_focus=focus("bridge"),
            lip_focus=focus("lips"),
            warmth=np.median((rgb[:, :, 0] - rgb[:, :, 2])[skin]),
            eye_spark=np.mean((g[eyes] > 0.87) & (diff[eyes] > 0.105)),
        )
        return {k: round(float(v), 5) for k, v in stats.items()}

    def compare(self, source, render):
        """Compare colour mass at two sizes and the hierarchy of facial marks."""
        a, b = (self.sample(v) for v in (source, render))
        ref, result = self.signals(a), self.signals(b)
        tiles = {}
        for n in (12, 30):
            # Downsample in linear light before the perceptual transform.
            def small(key):
                e = SIZE // n
                w = (self.masks[key] if key else self.valid).reshape(n, e, n, e)
                coverage = w.sum((1, 3))

                def blocks(v):
                    z = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
                    groups = z.reshape(n, e, n, e, 3) * w[..., None]
                    pooled = groups.sum((1, 3)) / np.maximum(1, coverage)[..., None]
                    cones = (
                        pooled
                        @ np.array(
                            [
                                [0.412221, 0.536333, 0.051446],
                                [0.211904, 0.680700, 0.107396],
                                [0.088302, 0.281719, 0.629979],
                            ]
                        ).T
                    )
                    return (
                        np.cbrt(cones)
                        @ np.array(
                            [
                                [0.210454, 0.793618, -0.004072],
                                [1.977998, -2.428592, 0.450594],
                                [0.025904, 0.782772, -0.808676],
                            ]
                        ).T
                    )

                error = np.linalg.norm(blocks(a) - blocks(b), axis=-1)
                return round(100 * float(np.average(error, weights=coverage)), 4)

            tiles[str(n)] = dict(face=small("face"), head=small(None))

        cues = []
        for name, label, control, scale in (
            ("eye_focus", "目元の存在感", "face.lash / palette.ink", 0.08),
            ("brow_focus", "眉周辺の濃さ", "face.brow_weight / hair.bangs", 0.10),
            ("nose_focus", "鼻筋の強さ", "style.bridge_ink", 0.046),
            ("lip_focus", "口元の存在感", "style.lip_colour / face.lip_tint", 0.048),
            ("paper", "頬の明るさ", "palette.skin / finish.shadow", 0.075),
            ("warmth", "頬の暖色", "palette.rose / face.blush", 0.09),
            ("edge", "目元の線のコントラスト", "palette.ink / style.eye_lustre", 0.11),
            ("strand", "髪の明暗の細かさ", "style.texture / hair.rhythm", 0.16),
        ):
            delta = round(result[name] - ref[name], 5)
            cues.append(
                dict(
                    signal=name,
                    label=label,
                    delta=delta,
                    control=control,
                    reference=ref[name],
                    render=result[name],
                    priority=round(abs(delta) / scale, 4),
                )
            )
        cues.sort(key=lambda x: x["priority"], reverse=True)
        return dict(
            coverage=self.coverage,
            thumbnail_error=tiles,
            reference=ref,
            render=result,
            cues=cues,
            note="Lower thumbnail error means closer average OKLab colour (×100) on the same drawing-anchored grid. Cue deltas are render minus drawing; priority is for inspection only. Eyebrows can include hair. No automatic aesthetic verdict.",
        )


def assess(source, render, cell):
    """Never block rendering an existing sparse, side or tightly cropped guide."""
    cam = cell.get("camera", cell)
    if abs(cam.get("yaw", 0)) > 18 or abs(cam.get("pitch", 0)) > 15:
        return {"skip": "Use a near-frontal portrait for regional cues."}
    try:
        return Study(cell).compare(source, render)
    except ValueError as exc:
        return {"skip": str(exc)}
