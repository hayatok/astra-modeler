# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicitly invoked only by system Python. No SDK, environment discovery or remote assets."""

import base64
import hashlib
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
import zlib
from pathlib import Path

from ..spec import integer, number

ENDPOINT = "https://api.openai.com/v1/decisions"
MODEL = "gpt-6-luna"
MAX_BODY = 28 * 1024**2


def clean(data):
    """Omit Blender's timestamps, paths, text, EXIF and other private PNG metadata."""
    result = bytearray(data[:8])
    offset = 8
    image = False
    chunks = 0
    while offset < len(data):
        n = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        end = offset + 12 + n
        chunks += 1
        if (
            end > len(data)
            or chunks > 8192
            or zlib.crc32(data[offset + 4 : end - 4]) != int.from_bytes(data[end - 4 : end], "big")
            or kind in (b"acTL", b"fcTL", b"fdAT")
            or kind == b"IEND"
            and end != len(data)
        ):
            raise ValueError("Invalid or animated PNG")
        if kind in (b"IHDR", b"IDAT", b"PLTE", b"tRNS", b"IEND", b"sRGB", b"gAMA", b"cHRM"):
            result.extend(data[offset:end])
        if kind == b"IDAT":
            image = True
        offset = end
    if not image:
        raise ValueError("Missing PNG image data")
    return bytes(result)


def text(value):
    return dict(type="input_text", text=value)


def image(data):
    return dict(
        type="input_image",
        image_url="data:image/png;base64," + base64.b64encode(clean(data)).decode("ascii"),
        detail="high",
    )


def payload(parts, questions):
    req = dict(model=MODEL, input=[dict(role="user", content=parts)], questions=questions)
    body = json.dumps(req, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(body) > MAX_BODY:
        raise ValueError("Too much image data. Reduce resolution or select fewer views.")
    return body


def secret(env_file=None):
    if env_file is not None:
        path = Path(env_file)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 131072:
            raise ValueError("Use an explicit local environment file")
        lines = []
        for raw in path.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = raw.strip().removeprefix("export ").partition("=")
            if sep and name.strip() == "OPENAI_API_KEY":
                value = value.strip()
                if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                lines.append(value)
        if len(lines) != 1:
            raise ValueError("Expected exactly one OPENAI_API_KEY in the selected file")
        key = lines[0]
    else:
        key = os.environ.get("OPENAI_API_KEY", "")
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError("Set OPENAI_API_KEY for this system Python process or pass --env-file")
    return key


class StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kw):
        raise ValueError("Redirect refused. No credentials forwarded.")


class Client:
    def __init__(self, limit, env_file=None):
        if "bpy" in sys.modules:
            raise RuntimeError("Run the paid command outside Blender")
        self.limit = integer(limit, 1, 256, "call cap")
        self.__key = secret(env_file)
        self.calls = 0
        self.transport = urllib.request.build_opener(
            StopRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context())
        )

    def __call__(self, body):
        if self.calls >= self.limit:
            raise ValueError("The API call budget has been reached")
        req = urllib.request.Request(
            ENDPOINT, data=body, method="POST", headers={"Content-Type": "application/json"}
        )
        req.add_unredirected_header("Authorization", "Bearer " + self.__key)
        self.calls += 1
        try:
            with self.transport.open(req, timeout=75) as resp:
                data = resp.read(2**20 + 1)
                if resp.status != 200 or len(data) > 2**20:
                    raise ValueError("Unexpected Decisions response")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(
                f"Decisions HTTP {exc.code}. No automatic retry. Check access, quota or request format."
            ) from None
        except (OSError, TimeoutError, urllib.error.URLError):
            raise RuntimeError("Decisions connection failed. No automatic retry.") from None
        try:
            return json.loads(data)
        except (ValueError, UnicodeError):
            raise ValueError("Invalid Decisions response") from None


def parse(response, questions):
    if not isinstance(response, dict) or response.get("model") != MODEL:
        raise ValueError("Unsupported Decisions model or response")
    usage = response.get("usage", {})
    tokens = integer(usage.get("input_tokens"), 0, 10**8, "input tokens")
    details = usage.get("input_tokens_details") or {}
    cached = integer(details.get("cached_tokens", 0), 0, tokens, "cached tokens")
    writes = integer(details.get("cache_write_tokens", 0), 0, tokens - cached, "cache write tokens")
    stats = dict(input_tokens=tokens, cached_tokens=cached, cache_write_tokens=writes)
    expected = {item["name"]: item for item in questions}
    answers = {}
    for answer in response.get("answers", []):
        name = answer.get("name")
        if name not in expected or name in answers:
            raise ValueError("Unknown or duplicate answer")
        q = expected[name]
        typ = answer["type"]
        if typ == "refusal":
            answers[name] = dict(refused=True)
            continue
        if typ != q["type"]:
            raise ValueError("Wrong answer type")
        if typ == "predicate":
            answers[name] = dict(probability=number(answer["probability"], 0, 1, "probability"))
            continue
        confidence = number(answer["confidence"], 0, 1, "confidence")
        expected_values = (
            [opt["value"] for opt in q["choices"]] if typ == "choice" else list(range(len(q["levels"])))
        )
        table = {}
        for p in answer["probabilities"]:
            v = p["value"]
            if type(v) is not type(expected_values[0]) or v not in expected_values or v in table:
                raise ValueError("Invalid answer value")
            table[v] = number(p["probability"], 0, 1, "probability")
        if set(expected_values) != set(table) or abs(sum(table.values()) - 1) > 0.01:
            raise ValueError("Invalid probabilities")
        field = answer[typ]
        if typ == "choice":
            if field not in table or table[field] + 0.0001 < max(table.values()):
                raise ValueError("Invalid selection")
        else:
            field = number(field, 0, len(table) - 1, "score")
            if abs(sum(i * p for i, p in table.items()) - field) > 0.015:
                raise ValueError("Inconsistent score")
        answers[name] = {
            typ: field,
            "confidence": confidence,
            "probabilities": {str(k): p for k, p in table.items()},
        }
    if set(answers) != set(expected):
        raise ValueError("Missing answer")
    return dict(usage=stats, answers=answers)


def usage(calls):
    rows = [r["usage"] for r in calls]
    total = {k: sum(r[k] for r in rows) for k in ("input_tokens", "cached_tokens", "cache_write_tokens")}
    return dict(calls=len(rows), **total)


def descriptor(data):
    raw = clean(data)
    return dict(png_bytes=len(raw), pixel_file_sha256=hashlib.sha256(raw).hexdigest())
