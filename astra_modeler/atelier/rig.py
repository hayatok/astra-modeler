# SPDX-License-Identifier: GPL-3.0-or-later
"""Topology-aware skinning, secondary bone chains and coordinated expression morphs."""

import json

import numpy as np

from ..character.geometry import Frame
from ..surface.rig import bind
from ..surface.skeleton import Skeleton
from .body import SIDES
from .face import EXPRESSIONS, Face
from .geometry import ramp


def compact(weights):
    """Cap tiny subdivision tails at four influences and normalize each vertex."""
    a = np.asarray(weights, dtype=float)
    if not np.isfinite(a).all() or a.min() < -1e-7:
        raise ValueError("Invalid transfer to armature")
    if a.shape[1] > 4:
        discard = np.argpartition(a, -4, axis=1)[:, :-4]
        np.put_along_axis(a, discard, 0.0, axis=1)
    if a.sum(1).min() < 1e-5:
        raise ValueError("Empty skin weights")
    return a / a.sum(1)[:, None]


def joint_falloff(t, center, span, strength):
    s = (t - center) / span + 0.5
    full = ramp(s, 0, 1)
    blend = strength * 0.23
    direct = full * (1 - blend)
    mid = (strength - blend) * np.minimum(full, 1 - full)
    return direct + mid + blend * ramp(s, 0, 0.5), direct - mid + blend * ramp(s, 0.5, 1)


def trunk_weights(t):
    spine = ramp(t, 384, 308)
    chest = ramp(t, 305, 240)
    neck = ramp(t, 200, 168)
    head = ramp(t, 166, 143)
    return np.column_stack([1 - spine, spine - chest, chest - neck, neck - head, head])


TORSO = ["Hips", "Spine", "Chest", "Neck", "Head"]


class Plan(Skeleton):
    def __init__(self, figure):
        self.figure = figure
        self.frame = figure.frame
        self.bones = {}
        self.groups = {}
        self.assigned = {}
        self.correctives = {}
        # In linear skinning the inside of the elbow can fold through
        # itself if the weight transition is shorter than the arm diameter
        # times the angular falloff. Use more rings on short, broad arms.
        body = figure.cfg["body"]
        self.elbow_span = max(59.0, 55.0 * body["arms"] / body["reach"])
        # The posterior knee surface also needs room to compress. A shorter
        # femur/tibia or a deeper calf increases the local thickness ratio.
        self.knee_span = max(74.0, 72.0 * body["depth"] * (0.8 + 0.2 * body["calves"]) / body["legs"])
        w = figure.space.world
        self.bone("Root", [0.0, 0.0, 0.0], [0.0, -0.15, 0.0], None, "Body")
        self.bone("Hips", w([0, 6, 439]), w([0, 0, 334]), "Root", "Body")
        self.bone("Spine", w([0, 0, 334]), w([0, -4, 259]), "Hips", "Body")
        self.bone("Chest", w([0, -4, 259]), w([0, 2, 189]), "Spine", "Body")
        self.bone("Neck", w([0, 2, 189]), w([0, 1, 147]), "Chest", "Body")
        self.bone("Head", w([0, 1, 147]), w([0, 0, 55], "head"), "Neck", "Body")
        self.limb_rig()
        self.skin()
        self.accessories()
        if getattr(figure, "selected", None):
            from .couture import bind as bind_costume

            bind_costume(self)
        if set(self.assigned) != set(figure.frame.pieces):
            raise ValueError("Missing bone assignment")

    def limb_rig(self):
        f = self.figure
        marks = f.cage.landmarks
        w = f.space.world
        for s, label in SIDES:
            k = "." + label
            shoulder = w(marks["Shoulder" + k], "arm")
            elbow = w(marks["Elbow" + k], "arm")
            wrist = w(marks["Wrist" + k], "arm")
            digits = f.cage.fingers[label]
            clavicle = self.bone("Shoulder" + k, w([13 * s, 0, 203]), shoulder, "Chest", "Arms")
            arm = self.bone("UpperArm" + k, shoulder, elbow, clavicle, "Arms")
            lower = self.bone("Forearm" + k, elbow, wrist, arm, "Arms")
            self.correctives[self.bone("ShoulderArc" + k, shoulder, elbow, clavicle, "Helpers")] = arm
            self.correctives[self.bone("ElbowArc" + k, elbow, wrist, arm, "Helpers")] = lower
            palm = self.bone("Hand" + k, wrist, w(digits["Middle"][0], "arm"), lower, "Arms")
            for finger, path in digits.items():
                chain = palm
                pts = w(path, "arm")
                for index, (p, q) in enumerate(zip(pts, pts[1:])):
                    chain = self.bone(f"{finger}.{index + 1:02d}{k}", p, q, chain, "Fingers" + k)
            hip = w(marks["Hip" + k], "leg")
            knee = w(marks["Knee" + k], "leg")
            ankle = w(marks["Ankle" + k], "foot")
            thigh = self.bone("Thigh" + k, hip, knee, "Hips", "Legs")
            shin = self.bone("Shin" + k, knee, ankle, thigh, "Legs")
            self.correctives[self.bone("KneeArc" + k, knee, ankle, thigh, "Helpers")] = shin
            self.bone("Foot" + k, ankle, w([75 * s, -68, 963], "foot"), shin, "Legs")

    def skin(self):
        f = self.figure
        for name, (xyz, tags) in f.cage.transfer.items():
            self.attached(name, xyz, tags)

    def attached(self, name, xyz, tags):
        f = self.figure
        t = xyz[:, 2]
        names = list(TORSO)
        weights = [trunk_weights(t) * np.maximum(0, 1 - tags[:, :4].sum(axis=1))[:, None]]
        for i, (_, side) in enumerate(SIDES):
            k = "." + side
            # Keep the clavicle attached to the chest, with one shared transition
            # from the collar to the deltoid on both skin and sewn garments.
            side_x = xyz[:, 0] * (1 if side == "L" else -1)
            upper = np.maximum(ramp(t, 190, 250), 0.3 * ramp(side_x, 53, 81))
            collar = 0.14 * weights[0][:, 2] * ramp(side_x, 18, 55) * ramp(t, 227, 197) * ramp(t, 174, 193)
            weights[0][:, 2] -= collar
            arc = 0.87 * np.minimum(upper, 1 - upper) * tags[:, i]
            span = self.elbow_span
            hand = ramp(t, 419, 449)
            # The thumb has its own web. Never select fingers by Euclidean proximity.
            digit_weights = tags[:, 4 + i * 15 : 19 + i * 15]
            arm = tags[:, i]
            digits = digit_weights.sum(1)
            flex = np.minimum(arm, np.maximum(arm * hand, digits))
            # Transition twice across the flexion band. Use part of the
            # direct interpolation at the centre to keep a soft inner fold.
            first, second = joint_falloff(t, 322.5, span, 0.964)
            prox = arm * (upper - first)
            distal = np.maximum(0, arm * second - flex)
            middle = arm * (first - second)
            weights.append(
                np.column_stack(
                    [
                        arm * (1 - upper) - arc + collar,
                        2 * arc,
                        prox - arc,
                        distal,
                        middle,
                        np.maximum(0, flex - digits),
                        digit_weights,
                    ]
                )
            )
            names.extend(
                [p + k for p in ("Shoulder", "ShoulderArc", "UpperArm", "Forearm", "ElbowArc", "Hand")]
            )
            names.extend([f"{p}.{index:02d}{k}" for p in f.cage.fingers[side] for index in range(1, 4)])
            foot = ramp(t, 851, 906)
            first, second = joint_falloff(t, 631, self.knee_span, 0.842)
            weights.append(
                np.column_stack([1 - first, second - foot, first - second, foot]) * tags[:, 2 + i, None]
            )
            names.extend([p + k for p in ("Thigh", "Shin", "KneeArc", "Foot")])
        self.bind(name, names, compact(np.column_stack(weights)))

    def chain(self, label, line, parent, group):
        names = [parent]
        for i, (p, q) in enumerate(zip(line, line[1:])):
            names.append(self.bone(f"{label}.{i + 1:02d}", p, q, names[-1], group))
        return names

    def accessories(self):
        f = self.figure
        w = f.space.world
        hair = f.cfg["hair"]
        outfit = f.cfg["outfit"]
        strands = {}
        if outfit["style"] == "pleated":
            length = 115 * float(outfit["length"])
            hem = 354 + length
            panels = []
            for i in range(8):
                a = i * np.pi / 4
                start, end = w(
                    [[53 * np.sin(a), -43 * np.cos(a), 354], [107 * np.sin(a), -88 * np.cos(a), hem]]
                )
                panels.append(self.bone(f"Pleat.{i + 1:02d}", start, end, "Hips", "Skirt"))
            if outfit["sash"] != "none":
                s = 1 if outfit["sash"] == "left" else -1
                trail = self.chain(
                    "Sash",
                    w(
                        [
                            [s * 47, -50, 359],
                            [s * 71, -87, 436 + length - 115],
                            [s * 93, -79, hem + 65],
                            [s * 111, -62, hem + 126],
                        ]
                    ),
                    "Hips",
                    "Accessories",
                )
        if hair["style"] == "tail":
            h = hair["length"]
            s = hair["swing"]
            line = w(
                [
                    [0, 47, 42],
                    [59 * s, 83, 78],
                    [78 * s, 75, 78 + 69 * h],
                    [96 * s, 85, 78 + 128 * h],
                    [116 * s, 104, 78 + 181 * h],
                ],
                "head",
            )
            if f.locks.layout.cut:
                # Gather at the actual knot. The old pony bones extended
                # past these shorter tips and turned too late in profile.
                sample = np.linspace(0, 1, 5)
                curves = []
                for i in range(11):
                    path = f.locks.clumps["Tail" + str(i)]
                    axis = np.linspace(0, 1, len(path))
                    curves.append(np.asarray([np.interp(sample, axis, v) for v in path.T]).T)
                line = w(np.mean(curves, axis=0), "head")
            tail = self.chain("Ponytail", line, "Head", "Hair")
        ropes = {}
        if hair["style"] == "braids":
            for label, chain in f.locks.layout.braids.items():
                knots = chain[np.linspace(0, len(chain) - 1, 7).round().astype(int)]
                ropes["Weave" + label] = (
                    self.chain("Plait" + label, w(knots, "head"), "Head", "Hair"),
                    knots,
                )
        if hair["style"] in ("bob", "flow"):
            for k, path in f.locks.clumps.items():
                if k.startswith("Fan"):
                    knots = path[np.linspace(0, len(path) - 1, 4).astype(int)]
                    strands[k] = self.chain(k, w(knots, "head"), "Head", "Hair")
        for k in ("LTendril", "RTendril"):
            if k not in f.locks.clumps or hair["style"] == "free":
                continue
            positions = f.locks.clumps[k]
            strands[k] = self.chain(k, w(positions[[0, len(positions) // 2, -1]], "head"), "Head", "Hair")
        for key, row in f.locks.layout.records.items():
            n = row["segments"]
            if not n:
                continue
            path = f.locks.clumps[key]
            pts = path[np.linspace(0, len(path) - 1, n + 1).round().astype(int)]
            if np.min(np.linalg.norm(np.diff(pts, axis=0), axis=1)) < 0.1:
                raise ValueError("Separate guide joints on " + key)
            strands[key] = self.chain("Lock." + key, w(pts, "head"), "Head", "Hair")
        for name, local in f.local.items():
            if name in self.assigned or name.startswith("Costume."):
                continue
            group = name.partition(".")[0]
            x, y, t = local.T
            k = name.split(".")[1]
            if group == "Hair":
                if k in f.locks.layout.records:
                    record = f.locks.layout.records[k]
                    if "follow" in record:
                        master = record["follow"]
                        if master[:6] in ropes:
                            chain = ropes[master[:6]][0]
                        elif master.startswith("Tail") and hair["style"] == "tail":
                            chain = tail
                        else:
                            chain = strands[master]
                        lo, hi = record["follow_range"]
                        stations = f.locks.stations[name]
                        self.follow(name, chain, (lo + (hi - lo) * stations) * (len(chain) - 1))
                        continue
                    k = record["parent"] or k
                if k[:6] in ropes:
                    rope, knots = ropes[k[:6]]
                    interp = np.interp(t, np.maximum.accumulate(knots[:, 2]), np.arange(len(rope)))
                    self.follow(name, rope, interp)
                elif k.startswith("Tail") and hair["style"] == "tail":
                    if f.locks.layout.cut and name in f.locks.stations:
                        self.follow(name, tail, f.locks.stations[name] * (len(tail) - 1))
                    else:
                        self.follow(name, tail, (t - 41) / (hair["length"] * 60))
                elif k in strands:
                    # Assign the entire section to its master station. A
                    # nearest-point test can jump across an adjacent loop or
                    # separate the fibres of a braid when a joint rotates.
                    if name in f.locks.stations and k == name.split(".")[1]:
                        along = f.locks.stations[name]
                    else:
                        # A fork on a parent lock has its own local stations.
                        center = f.locks.clumps[k]
                        index = np.argmin(
                            np.linalg.norm((local[:, None, :] - center[None, :, :]), axis=2), axis=1
                        )
                        along = index / (len(center) - 1)
                    self.follow(name, strands[k], along * (len(strands[k]) - 1))
                else:
                    self.bind(name, "Head")
            elif group == "Face":
                self.bind(name, "Head")
            elif group == "Uniform":
                if k in ("Pin", "Tie"):
                    self.bind(name, "Chest")
                else:
                    weights = trunk_weights(t)
                    self.bind(name, TORSO, compact(weights))
            elif group == "Shorts":
                if k in ("Hem", "Welt1", "Welt5", "Stud"):
                    self.bind(name, "Thigh." + name.split(".")[-1])
                elif k.startswith("Insert"):
                    amount = f.cage.attach[name]
                    self.bind(
                        name,
                        ["Hips", "Thigh." + name.split(".")[-1]],
                        np.column_stack([1 - amount, amount]),
                    )
                else:
                    self.bind(name, TORSO, trunk_weights(t))
            elif group == "Hand":
                self.bind(name, name.split(".")[-1] + ".03." + k)
            elif group == "Arm":
                self.pair(name, "UpperArm." + k, "Forearm." + k, (t - 322.5) / self.elbow_span + 0.5)
            elif group == "Boot":
                self.pair(name, "Shin." + k, "Foot." + k, (t - 851) / 55)
            elif group == "Skirt":
                a = np.arctan2(x, (3 - y) * 1.176) * 4 / np.pi
                i = np.floor(a).astype(int)
                lower = ramp(t, 352, hem)
                skin = np.zeros((len(t), 9))
                j = np.arange(len(t))
                skin[:, 0] = 1 - lower
                skin[j, 1 + i % 8] = (1 - a + i) * lower
                skin[j, 1 + (i + 1) % 8] = (a - i) * lower
                self.bind(name, ["Hips", *panels], skin)
            elif group == "Sash" and k in ("Outer", "Inner"):
                self.follow(name, trail, (t - 354) / (length * 0.68))
            elif group == "Sash":
                self.bind(name, TORSO, trunk_weights(t))
            else:
                raise ValueError("No rig owner for " + name)

    def follow(self, key, bones, along):
        idx = np.clip(along + 0.28, 0, len(bones) - 1)
        lower = np.floor(idx).astype(int)
        t = ramp(idx - lower, 0, 1)
        weights = np.zeros((len(t), len(bones)))
        n = np.arange(len(t))
        weights[n, lower] = 1.0 - t
        weights[n, np.minimum(lower + 1, len(bones) - 1)] += t
        self.bind(key, bones, weights)


def expressions(arm, figure, objects):
    counts = {}
    extras = figure.extensions["expressions"]
    if extras:
        arm["astra_channels"] = json.dumps(list(extras))
    for label in (*EXPRESSIONS, *extras):
        frame = Frame(figure.frame.palette, figure.frame.quality)
        params = {**figure.cfg["face"], **extras.get(label, {}).get("controls", {})}
        Face(frame.child("Face"), params, label, style=figure.cfg["style"]).draw(moving_only=True)
        arm[label] = 0.0
        arm.id_properties_ui(label).update(min=0.0, max=1.0, soft_min=0.0, soft_max=1.0, default=0.0)
        count = 0
        for key, p in frame.pieces.items():
            base = figure.local[key]
            if p.points.shape != base.shape:
                raise ValueError("Expression topology changed for " + key)
            if np.max(np.abs(p.points - base)) < 1.0e-8:
                continue
            obj = objects[key]
            if not obj.data.shape_keys:
                obj.shape_key_add(name="Basis", from_mix=False)
            shape = obj.shape_key_add(name=label, from_mix=False)
            points = figure.space.world(p.points, "head")
            shape.data.foreach_set("co", np.asarray(points, dtype=np.float32).ravel())
            driver = shape.driver_add("value").driver
            driver.type = "AVERAGE"
            control = driver.variables.new()
            control.name = "amount"
            control.type = "SINGLE_PROP"
            control.targets[0].id = arm
            control.targets[0].data_path = '["' + label + '"]'
            count += 1
        if count:
            counts[label] = count
        elif label in extras:
            raise ValueError(f"{label}: expression does not move this face")
    return counts


def create(context, figure, objects, collection):
    plan = Plan(figure)
    arm, stats = bind(context, figure.frame, plan, objects, collection)
    stats["expressions"] = expressions(arm, figure, objects)
    arm["atelier_rig"] = True
    arm["astra_shoulder_arc"] = True
    arm.show_in_front = False
    for obj in objects.values():
        obj.parent = arm
        # Use the skinning method available in glTF. Keeping Blender's
        # dual-quaternion preview here would hide volume loss in a bend.
        for modifier in obj.modifiers:
            if modifier.type == "ARMATURE":
                modifier.use_deform_preserve_volume = False
    arm.select_set(False)
    context.view_layer.objects.active = objects["Body.Skin"]
    context.view_layer.update()
    return stats
