# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode a rendered loop end to end. Optionally compare against the local render sequence."""

import argparse
import hashlib
import json
import statistics
import subprocess
from pathlib import Path


def cmd(*args):
    return subprocess.check_output([str(a) for a in args], stderr=subprocess.PIPE)


def verify(movie, frames=None):
    meta = json.loads(cmd("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", movie))
    (v,) = meta["streams"]
    assert v["codec_type"] == "video" and v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p"
    assert v["width"] == 720 and v["height"] == 1080 and v["avg_frame_rate"] == "24/1"
    assert int(v["nb_frames"]) == 96 and float(meta["format"]["duration"]) == 4
    # The PNG renderer writes sRGB code values. RGB to Y'CbCr conversion changes
    # the matrix and range only. Keep the original sRGB transfer function.
    assert v["color_primaries"] == v["color_space"] == "bt709"
    assert (v["color_transfer"], v["color_range"]) == ("iec61966-2-1", "tv")
    if frames:
        png = json.loads(
            cmd("ffprobe", "-v", "error", "-show_streams", "-of", "json", frames / "lyra-0001.png")
        )["streams"][0]
        assert v["color_transfer"] == png["color_transfer"]
        assert png["color_range"] == "pc"
    data = movie.read_bytes()
    assert 0 < data.find(b"moov") < data.find(b"mdat")
    # Compare motion along the entire timeline and across the wrap.
    buf = cmd(
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "2",
        "-i",
        movie,
        "-vf",
        "scale=144:216,format=gray",
        "-f",
        "rawvideo",
        "-",
    )
    size = 144 * 216
    assert len(buf) == size * 96
    images = [buf[t * size : (t + 1) * size] for t in range(96)]
    assert all(min(frame) < 65 and max(frame) > 218 for frame in images)
    changes = [
        sum(abs(a - b) for a, b in zip(prev, now, strict=True)) / size
        for prev, now in zip(images[-1:] + images[:-1], images, strict=True)
    ]
    assert len(set(images)) == 96 and changes[0] <= max(changes[1:]) * 1.5
    output = dict(
        file=movie.name,
        bytes=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        frames=len(images),
        silent=len(meta["streams"]) == 1,
        duration_s=float(meta["format"]["duration"]),
        width=v["width"],
        height=v["height"],
        fps=v["avg_frame_rate"],
        pixel_format=v["pix_fmt"],
        colorspace=v["color_space"],
        transfer=v["color_transfer"],
        color_range=v["color_range"],
        codec=v["codec_name"],
        unique_thumbnails=len(set(images)),
        luma_change=dict(seam=changes[0], median=statistics.median(changes[1:]), largest=max(changes)),
    )
    if frames:
        assert sorted(p.name for p in frames.glob("lyra-*.png")) == [
            f"lyra-{i:04}.png" for i in range(1, 97)
        ]
        ff = [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-v",
            "error",
            "-xerror",
            "-filter_complex_threads",
            "1",
            "-threads",
            "1",
            "-framerate",
            "24",
            "-start_number",
            "1",
            "-i",
            frames / "lyra-%04d.png",
            "-threads",
            "2",
            "-i",
            movie,
            "-filter_complex",
            "[0:v]scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p[ref];[1:v][ref]ssim=stats_file=-",
            "-frames:v",
            "96",
            "-an",
            "-f",
            "null",
            "-",
        ]
        lines = cmd(*ff).decode().splitlines()
        ssim = [float(s.split("All:")[1].split()[0]) for s in lines if "All:" in s]
        assert len(ssim) == 96 and min(ssim) > 0.95
        output["ssim_vs_png"] = dict(average=statistics.mean(ssim), minimum=min(ssim))
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("movie", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--frames", type=Path)
    a = p.parse_args()
    info = verify(a.movie, a.frames)
    a.out.write_text(json.dumps(info, indent=2) + "\n")
    print("VIDEO PASS", info, flush=True)
