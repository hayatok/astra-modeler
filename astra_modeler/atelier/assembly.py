# SPDX-License-Identifier: GPL-3.0-or-later
"""Rest geometry is independent of the Blender scene and evaluated presentation."""

from ..api import Registry
from ..character.geometry import Frame
from . import body, tailor
from .face import Face
from .geometry import Proportions, volume
from .locks import Locks
from .settings import resolve


class Character:
    def __init__(self, settings, *, registry=None):
        self.cfg = resolve(settings)
        self.selected = (registry or Registry()).select(self.cfg)
        if self.selected:
            self.cfg["extensions"] = [ref for ref, _ in self.selected]
        self.space = Proportions(self.cfg["body"], self.cfg["sculpt"], self.cfg["outfit"]["sleeve"])
        self.frame = Frame(self.cfg["palette"], self.cfg["quality"])
        self.cage = body.Cage(self.cfg).finish(self.frame)
        self.cage.fingertips(self.frame)
        cloth = {}
        tailor.make(self.frame, self.cfg, self.cage, cloth=cloth)
        Face(self.frame.child("Face"), self.cfg["face"], style=self.cfg["style"]).draw()
        self.locks = Locks(self.frame.child("Hair"), self.cfg)
        self.locks.style()
        if "emblem" in self.cfg:
            from .insignia import mount

            mount(self.frame, self.cfg)
        from .couture import dress

        self.extensions = dress(self.frame, cloth, self.selected)
        self.local = {}
        for key, mesh in self.frame.pieces.items():
            self.local[key] = mesh.points
            if key in self.cage.transfer:
                amount = self.cage.transfer[key][1][:, :2].sum(axis=1)
                mesh.points = self.space.world(mesh.points, "skin", amount)
            else:
                region = self.extensions["garments"].get(key, {}).get("space", self.space.location(key))
                mesh.points = self.space.world(mesh.points, region)
            mesh.pivot = mesh.points.mean(axis=0)
            if volume(mesh.points, mesh.faces) < 0:
                mesh.faces = [tuple(reversed(f)) for f in mesh.faces]
