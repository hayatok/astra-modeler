# SPDX-License-Identifier: GPL-3.0-or-later
"""A bounded geometry-only subset of SVG. No browser, resources, styles or script."""

import math
import re
import xml.etree.ElementTree as ET

import numpy as np

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
TOKEN = re.compile(rf"{NUMBER}|[a-zA-Z]|[\s,]+")
LENGTH = dict(M=2, L=2, H=1, V=1, C=6, Q=4, S=4, T=2)
NS = "{http://www.w3.org/2000/svg}"


def tokens(s):
    if not isinstance(s, str) or not s or len(s) > 16384:
        raise ValueError("Supply a short SVG path")
    out = []
    i = 0
    for part in TOKEN.finditer(s):
        if part.start() != i:
            raise ValueError("Unrecognised SVG path syntax")
        word = part.group()
        if word[0].isalpha():
            out.append(word)
        elif not word[0].isspace() and word[0] != ",":
            f = float(word)
            if not math.isfinite(f) or abs(f) > 1e5:
                raise ValueError("SVG number outside the design area")
            out.append(f)
        i = part.end()
    if i != len(s):
        raise ValueError("Unexpected SVG path suffix")
    return out


def points(s, count=None):
    seq = tokens(s)
    if not seq or (count is not None and len(seq) != count) or any(isinstance(k, str) for k in seq):
        raise ValueError("Expected SVG numbers")
    return np.array(seq, dtype=float)


def path(s, *, closed=False, limit=80):
    """Return a start and polynomial segments. One contour per path."""
    seq = tokens(s)
    if not seq or seq[0] not in ("M", "m"):
        raise ValueError("Start the SVG path with M")
    finish = seq[-1] in ("Z", "z")
    if finish != closed:
        raise ValueError("Close the path with Z" if closed else "Use an open hair centreline")
    if finish:
        seq.pop()
    pos = np.zeros(2)
    origin = None
    i = 0
    prev = None
    op = ""
    segments = []
    while i < len(seq):
        if isinstance(seq[i], str):
            op = seq[i]
            i += 1
        key = op.upper()
        if key not in LENGTH:
            raise ValueError("SVG path supports M L H V Q T C S and closing Z")
        stop = i + LENGTH[key]
        if stop > len(seq) or any(isinstance(k, str) for k in seq[i:stop]):
            raise ValueError("Missing numbers after SVG command " + op)
        a = np.asarray(seq[i:stop], float)
        i = stop
        if key in ("H", "V"):
            xy = pos.copy()
            j = int(key == "V")
            xy[j] = a[0] + (pos[j] if op.islower() else 0)
            rows = xy[None, :]
        else:
            rows = a.reshape((-1, 2)) + (pos if op.islower() else 0.0)
        if key == "M":
            if origin is not None:
                raise ValueError("Use a separate path for each shape")
            origin = pos = rows[0]
            op = "l" if op.islower() else "L"
            continue
        if key in ("T", "S"):
            reflect = prev in (("Q", "T") if key == "T" else ("C", "S"))
            control = 2 * pos - segments[-1][-2] if reflect else pos
            rows = np.vstack([control, rows])
        segments.append(np.vstack([pos, rows]))
        pos = rows[-1]
        prev = key
        if len(segments) > limit or np.max(abs(rows)) > 1e5:
            raise ValueError("SVG path exceeds the design limits")
    if origin is None or not segments:
        raise ValueError("Empty SVG shape")
    return segments


def evaluate(segment, t):
    a = segment
    for i in range(len(a) - 1):
        a = a[:-1] * (1 - t) + a[1:] * t
    return a[0]


def polyline(segments, steps=5):
    pts = [segments[0][0]]
    for a in segments:
        n = steps if len(a) > 2 else 1
        pts.extend(evaluate(a, k / n) for k in range(1, n + 1))
    return np.asarray(pts)


def tag(node):
    return node.tag.removeprefix(NS)


def document(source, *, limit=384):
    """Read paths as data only. Never embed source XML in output."""
    with source.open("rb") as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError("Use an SVG smaller than 1 MiB")
    text = raw.decode("utf-8-sig")
    if re.search(r"<!\s*(?:ENTITY|DOCTYPE)|<\?(?!xml\s)|\0", text, re.I):
        raise ValueError("No XML declarations other than a UTF-8 header")
    try:
        svg = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError("Invalid SVG document") from e
    if tag(svg) != "svg":
        raise ValueError("Expected an SVG document")
    for i, node in enumerate(svg.iter()):
        if i > limit:
            raise ValueError("Simplify the SVG before importing")
        if tag(node) not in ("svg", "title", "desc", "g", "path", "rect", "text", "circle", "ellipse"):
            raise ValueError("Only path geometry and simple guide marks are supported")
        if tag(node) == "svg" and node is not svg:
            raise ValueError("Use a single viewBox")
        for name, value in node.attrib.items():
            key = name.split("}")[-1].lower()
            if (
                key.startswith("on")
                or key in ("href", "style", "src", "filter", "mask", "clip-path")
                or "url(" in value.lower()
            ):
                raise ValueError("External content and styles are not supported in a geometry drawing")
    return svg
