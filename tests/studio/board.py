# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble a Japanese contact sheet with original 352 px renders and measured captions."""

import argparse
import json
import subprocess
from pathlib import Path


def build(folder, out, font):
    width, height = 1300, 1480
    cmd = ["convert", "-size", f"{width}x{height}", "xc:#fafbf9", "-font", font]
    ink = "#172e37"
    teal = "#116663"
    slate = "#435c66"

    def rect(x, y, w, h, color):
        cmd.extend(["-fill", color, "-draw", f"rectangle {x},{y} {x + w - 1},{y + h - 1}"])

    def label(x, y, size, text, color=ink):
        cmd.extend(["-fill", color, "-pointsize", str(size), "-draw", f"text {x},{y} '{text}'"])

    rect(0, 0, width, 145, ink)
    rect(38, 29, 30, 5, "#ffbf78")
    label(82, 39, 19, "ASTRA  MODELER     /     LYRA     •     0.6", "#ffcf92")
    label(38, 98, 42, "前髪の長さと、斜め上から見た目元", "#ffffff")
    label(1035, 96, 20, "同一カメラ・同一照明", "#cbe0e1")
    label(40, 199, 19, "カメラ位置", slate)
    for i, (view, title, subtitle, pitch) in enumerate(
        [
            ("front", "正面", "高さ 0°", 0),
            ("upper_r", "右 45°", "上 35°", 35),
            ("steep_r", "右 45°", "上 45°", 45),
        ]
    ):
        y = [226, 596, 1010][i]
        label(38, y + 147, 25, title)
        label(38, y + 181, 21, subtitle, teal)
        if i:
            label(38, y + 207, 15, "奥の虹彩", slate)
            label(38, y + 229, 15, "の可視率", slate)
        for j, (k, name) in enumerate(
            [("base", "長め　配布モデル"), ("lift", "毛先を上げる"), ("short", "さらに短くする")]
        ):
            x = 170 + 366 * j
            if i == 0:
                label(x, 201, 24, name)
            f = folder / k / (view + ".png")
            cmd.extend([str(f), "-geometry", f"+{x}+{y}", "-composite"])
            if i:
                record = json.loads((f.parent / "inspection.json").read_text(encoding="utf-8"))
                assert set(record["checks"].values()) == {"pass"}
                (eye,) = [
                    r
                    for r in record["visibility"]
                    if r["yaw"] == 45 and r["side"] == "R" and r.get("pitch") == pitch
                ]
                fraction = eye["ratio"]
                rect(x, y + 352, 352, 45, "#e7f0ee")
                label(x + 14, y + 384, 24, f"{fraction:.1%}", teal)
                label(x + 229, y + 381, 18, str(eye["visible"]) + " / " + str(eye["bare"]) + " px", slate)
    label(
        38,
        1456,
        18,
        "髪を外したときに見える虹彩の投影面積を100%とした割合です。数値は見た目の好みを表しません。",
        slate,
    )
    cmd.extend(["-strip", "-sampling-factor", "4:4:4", "-quality", "94", str(out)])
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--font", default="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")
    args = parser.parse_args()
    build(args.study, args.output, args.font)
