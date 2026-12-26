# SPDX-License-Identifier: GPL-3.0-or-later
"""Local frames and mesh primitives. Character builders submit geometry, never context operators."""

from dataclasses import dataclass, field

import numpy as np
from mathutils import Euler

from ..forms import _axes, _dense, _join_rings, _tangents
from ..projection import linear
from ..spec import number, vector


def rgb(code):
    return linear(np.frombuffer(bytes.fromhex(code.lstrip("#")), np.uint8) / 255.0)


def mix(a, b, w):
    w = np.clip(w, 0, 1)[..., None]
    return a * (1 - w) + b * w


def rotation(angles):
    return np.array(Euler(np.deg2rad(vector(angles)), "XYZ").to_matrix())


def section(profile, z):
    """Nonuniform monotone cubic interpolation of width, depth and offsets by height."""
    values = np.asarray(profile, dtype=float)
    x, y = values[:, 0], values[:, 1:]
    h = np.diff(x)[:, None]
    if np.min(h) < 1.0e-9:
        raise ValueError("Profile rows must be strictly increasing")
    d = np.diff(y, axis=0) / h
    a, b = d[:-1], d[1:]
    u, v = 2 * h[1:] + h[:-1], 2 * h[:-1] + h[1:]
    m = np.divide((u + v) * a * b, u * b + v * a, out=np.zeros_like(a), where=(a * b > 0))
    slopes = np.concatenate((d[:1], m, d[-1:]))
    z = np.clip(np.asarray(z), x[0], x[-1])
    i = np.minimum(np.searchsorted(x, z, side="right") - 1, len(x) - 2)
    t = (z - x[i])[..., None] / h[i]
    return (
        y[i]
        + (y[i + 1] - y[i]) * (3 - 2 * t) * t**2
        + h[i] * t * (1 - t) * ((1 - t) * slopes[i] - t * slopes[i + 1])
    )


def angles(n):
    return 2 * np.pi * np.arange(n) / n


def stack(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), axis=-1)


def transport(path, axis=None, closed=False, twist=0):
    t = _tangents(path, closed)
    u, v = _axes(t, axis, closed)
    a = np.radians(np.asarray(twist))[..., None]
    return np.cos(a) * u + np.sin(a) * v, np.cos(a) * v - np.sin(a) * u


def rail(path, width, depth=None, axis=None, steps=4, closed=False, twist=0):
    length = len(path)

    def samples(x):
        val = np.broadcast_to(x, (length,))
        return _dense(val, steps, closed, monotone=True)

    points = _dense(path, steps, closed)
    u, v = transport(points, axis, closed, samples(twist))
    w = samples(width)
    d = w if depth is None else samples(depth)
    return points, u * w[:, None], v * d[:, None]


def limit_bend(path, u, v):
    """Reduce the in-plane reach when a broad section runs into the center of curvature."""
    arc = np.r_[0, np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    curvature = np.gradient(_tangents(path, False), arc, axis=0)

    def dot(x):
        return (x * curvature).sum(1)

    amount = np.sqrt(dot(u) ** 2 + dot(v) ** 2)
    factor = np.minimum(1, 0.81 / np.maximum(amount, 0.001))
    for i in (1, 2, 4):
        factor[i:] = np.minimum(factor[i:], factor[:-i] + 0.093 * i)
        factor[:-i] = np.minimum(factor[:-i], factor[i:] + 0.093 * i)
    return u * factor[:, None], v * factor[:, None]


def sleeve_grid(rail_data, n):
    p, u, v = rail_data
    a = angles(n)[None, :, None]
    return p[:, None] + u[:, None] * np.cos(a) + v[:, None] * np.sin(a)


@dataclass
class Piece:
    key: str
    role: str
    points: np.ndarray
    faces: list
    colors: object
    smooth: bool
    pivot: np.ndarray


@dataclass
class Frame:
    """Frame handedness is explicit. Reflections preserve outward winding."""

    palette: dict
    quality: str
    prefix: str = ""
    basis: np.ndarray = field(default_factory=lambda: np.eye(3))
    offset: np.ndarray = field(default_factory=lambda: np.zeros(3))
    pieces: dict = field(default_factory=dict)
    pins: dict = field(default_factory=dict)
    owners: dict = field(default_factory=dict)
    shifts: dict = field(default_factory=dict)
    lock_edits: dict = field(default_factory=dict)

    def child(self, name="", at=(0, 0, 0), rotate=(0, 0, 0), scale=1, basis=None):
        transform = rotation(rotate) if basis is None else np.asarray(basis)
        return Frame(
            self.palette,
            self.quality,
            self.prefix + (name + "." if name else ""),
            self.basis @ (transform * scale),
            self.world(at),
            self.pieces,
            self.pins,
            self.owners,
            self.shifts,
            self.lock_edits,
        )

    def world(self, xyz):
        return np.asarray(xyz) @ self.basis.T + self.offset

    def pin(self, key, xyz, owner=None):
        self.owners[self.prefix + key] = self.prefix + (owner or key)
        self.pins[self.prefix + key] = self.world(xyz).tolist()

    def q(self, draft, studio):
        return studio if self.quality == "studio" else draft

    def color(self, role):
        return rgb(self.palette[role])

    def mesh(self, key, role, pts, faces, colors=None, smooth=True, pivot=None):
        name = self.prefix + key
        pts = np.asarray(pts)
        if name in self.pieces:
            raise ValueError("Duplicate generated part " + name)
        if np.linalg.det(self.basis) < 0:
            faces = [tuple(reversed(f)) for f in faces]
        if callable(colors):
            colors = colors(pts)
        if colors is not None:
            colors = np.broadcast_to(colors, pts.shape)
        origin = self.world(pivot) if pivot is not None else self.offset.copy()
        self.pieces[name] = Piece(name, role, self.world(pts), faces, colors, smooth, origin)
        return self.pieces[name]

    def rings(self, key, role, grid, *, closed=False, colors=None, smooth=True, invert=False, pivot=None):
        pts, faces = _join_rings(np.asarray(grid), closed, True)
        if invert:
            faces = [tuple(reversed(f)) for f in faces]
        if colors is not None and not callable(colors):
            data = np.broadcast_to(colors, np.shape(grid)).copy()
            # _join_rings collapses pole rings to a single vertex.
            if len(pts) != data.shape[0] * data.shape[1]:
                rows = []
                for row, col in zip(grid, data):
                    rows.append(col.mean(0, keepdims=True) if np.ptp(row, axis=0).max() < 1.0e-10 else col)
                colors = np.concatenate(rows)
            else:
                colors = data.reshape(-1, 3)
        return self.mesh(key, role, pts, faces, colors, smooth, pivot)

    def oval(self, key, role, center, radii, *, rotate=(0, 0, 0), basis=None, n=None, colors=None, power=1):
        n = n or self.q(16, 24)
        lat = np.linspace(-np.pi / 2, np.pi / 2, n // 2 + 1)[:, None]
        a = angles(n)[None, :]
        ring = np.cos(lat)
        ring[[0, -1]] = 0
        grid = stack(np.cos(a) * ring, np.sin(a) * ring, np.sin(lat))
        if power != 1:
            grid = np.sign(grid) * abs(grid) ** power
        m = rotation(rotate) if basis is None else np.asarray(basis)
        grid = (grid * radii) @ m.T + center
        return self.rings(key, role, grid, colors=colors, pivot=center, invert=np.linalg.det(m) < 0)

    def cord(
        self,
        key,
        role,
        path,
        width,
        depth=None,
        *,
        axis=None,
        twist=0,
        closed=False,
        n=None,
        steps=None,
        colors=None,
        smooth=True,
        fit=False,
    ):
        """Variable cross section tubular detail. A zero end radius makes a single tip."""
        data = rail(path, width, depth, axis, steps or self.q(3, 5), closed, twist)
        if fit:
            data = (data[0], *limit_bend(*data))
        return self.rings(
            key,
            role,
            sleeve_grid(data, n or self.q(8, 12)),
            closed=closed,
            colors=colors,
            pivot=path[0],
            smooth=smooth,
        )

    def profile(self, key, role, rows, *, n=None, steps=None, colors=None, warp=None, smooth=True):
        """Rows: z, radius x, radius y, center y [, center x]."""
        n = n or self.q(40, 72)
        steps = steps or self.q(3, 5)
        z = np.array([r[0] for r in rows])
        samples = np.r_[np.linspace(z[:-1], z[1:], steps, endpoint=False).T.ravel(), z[-1]]
        radii = section(rows, samples)
        rx, ry, cy = radii[:, :3].T
        cx = radii[:, 3] if radii.shape[1] > 3 else np.zeros_like(rx)
        a = angles(n)[None, :]
        surface = stack(
            cx[:, None] + np.sin(a) * rx[:, None], cy[:, None] - np.cos(a) * ry[:, None], samples[:, None]
        )
        if warp:
            surface = warp(surface, a)
        return self.rings(key, role, surface, colors=colors, smooth=smooth, pivot=surface[0].mean(0))


def combine(frame, key, parts):
    """Group disconnected ornaments of the same material without losing their surface normals."""
    pieces = [frame.pieces.pop(frame.prefix + p) for p in parts]
    if len({p.role for p in pieces}) != 1 or any(p.colors is not None for p in pieces):
        raise ValueError("Combine only unpainted elements with a single material")
    faces = []
    offset = 0
    for p in pieces:
        faces.extend(tuple(i + offset for i in f) for f in p.faces)
        offset += len(p.points)
    first = pieces[0]
    name = frame.prefix + key
    if name in frame.pieces:
        raise ValueError("Duplicate generated part " + name)
    frame.pieces[name] = Piece(
        name, first.role, np.concatenate([p.points for p in pieces]), faces, None, first.smooth, first.pivot
    )


def param(spec, key, default, lo, hi):
    return number(spec.get(key, default), lo, hi, key)


def panel(g, key, role, surface, inside, *, smooth=True, colors=None):
    """Close the four sides of a pair of rectangular cloth grids with consistently wound quads."""
    rows, cols = surface.shape[:2]
    size = rows * cols
    idx = np.arange(size).reshape(rows, cols)
    pts = np.concatenate([surface.reshape(-1, 3), inside.reshape(-1, 3)])
    faces = []
    for i in range(rows - 1):
        for j in range(cols - 1):
            k = i * cols + j
            faces.append((k, k + 1, k + 1 + cols, k + cols))
            faces.append((size + k + cols, size + k + cols + 1, size + k + 1, size + k))
    outline = np.r_[idx[0, :-1], idx[:-1, -1], idx[-1, :0:-1], idx[:0:-1, 0]].tolist()
    for i, b in enumerate(outline):
        a = outline[i - 1]
        faces.append((b, a, a + size, b + size))
    a, b, c, d = pts[faces].transpose(1, 0, 2)
    if (np.einsum("ij,ij->", np.cross(a, b), c) + np.einsum("ij,ij->", np.cross(c, d), a)) < 0:
        faces = [f[::-1] for f in faces]
    g.mesh(key, role, pts, faces, smooth=smooth, colors=colors, pivot=pts.mean(0))


def border(grid):
    return np.concatenate((grid[0, :-1], grid[:-1, -1], grid[-1, :0:-1], grid[:0:-1, 0]))
