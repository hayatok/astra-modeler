# SPDX-License-Identifier: GPL-3.0-or-later

import numpy as np

from ..character import hands


def ease(t):
    v = np.clip(t, 0, 1)
    return v * v * (3 - 2 * v)


class WeightedHand(hands.Cage):
    """Build the same palm cage, tracking generated digit rings by ownership."""

    def __init__(self, state):
        super().__init__(
            state.get("curl", hands.POSES[state.get("pose", "relaxed")]),
            state.get("spread", 0.72),
            state.get("opposition", 0.49),
        )
        self.groups = {}
        self.palm()

    def finger(self, index, base):
        first = len(self.verts)
        super().finger(index, base)
        name = hands.NAMES[index]
        self.groups[name] = (
            first,
            len(self.verts),
            np.array([self.bases[name], *self.joints[-2:], self.tips[name]]),
        )

    def weights(self, levels):
        # Subdivide scalar weights on exactly the same topology and stencils as the skin.
        # Spatial nearest-bone weights would bleed across adjacent or curled fingertips.
        w = np.zeros((len(self.verts), 16))
        w[:, 0] = 1
        for i, (start, end, joints) in enumerate(self.groups.values()):
            centers = np.asarray(self.verts[start:end]).reshape(-1, 14, 3).mean(axis=1)
            if len(centers) != 14:
                raise ValueError("Unsupported hand cage")
            d0 = np.linalg.norm(centers - joints[0], axis=1)
            root = ease(d0 / 0.068)
            ring = np.arange(len(centers))
            a = ease((ring - 2.24) / 3.52)
            b = ease((ring - 6.62) / 2.76)
            blend = np.column_stack([1 - root, root * (1 - a), root * (a - b), root * b])
            w[start:end, [0, 3 * i + 1, 3 * i + 2, 3 * i + 3]] = np.repeat(blend, 14, axis=0)
        faces = self.faces
        for _ in range(levels):
            w, faces = hands.subdivide(w, faces)
        return w


class Skeleton:
    def bone(self, name, head, tail, parent, collection, axis=None):
        head, tail = np.array(head), np.array(tail)
        if (
            name in self.bones
            or (parent and parent not in self.bones)
            or np.linalg.norm(head - tail) < 1e-5
        ):
            raise ValueError("Invalid bone placement: " + name)
        self.bones[name] = dict(head=head, tail=tail, parent=parent, group=collection, axis=axis)
        self.groups[collection] = self.groups.get(collection, 0) + 1
        return name

    def bind(self, key, names, weights=None):
        names = [names] if isinstance(names, str) else list(names)
        if key in self.assigned or any(b not in self.bones for b in names):
            raise ValueError("Invalid weight target " + key)
        if weights is not None:
            weights = np.asarray(weights, float)
            if (
                weights.shape != (len(self.frame.pieces[key].points), len(names))
                or np.min(weights) < -1.0e-6
                or not np.allclose(weights.sum(1), 1, atol=1.0e-5)
            ):
                raise ValueError("Weights must sum to one on " + key)
        self.assigned[key] = (names, weights)

    def pair(self, key, first, second, t):
        w = ease(t)
        self.bind(key, [first, second], np.column_stack([1 - w, w]))
