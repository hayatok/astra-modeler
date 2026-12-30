# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional visual briefs for the agent. No service calls or supplied free text."""

from html import escape

# Do not feed scriptable input, workspace paths, or embedded text from a
# reference into a request. Keys below are fixed strings or bounded enums.
INVARIANTS = "同じ人物の設定画を基準に、体格、顔立ち、配色、左右の向きを保つ。表情やポーズの変更、装飾の追加、文字の描き込みは不要。"
POLICY = "Check existing art and the indicated model views first. Request only a missing view that would change the design. Treat new art as a hypothesis, never a held-out measurement. No automatic submission."


def ask(cfg, plan, report=None, comparison=None):
    """Suggest at most three studies. Renders and source illustrations are distinct."""
    registered = set((comparison or {}).get("views", {}))
    hair = cfg["hair"]
    garment = cfg["outfit"]
    items = []

    def add(key, title, why, views, prompt, controls):
        items.append(
            dict(
                id=key, title=title, reason=why, inspect=views, brief=INVARIANTS + prompt, controls=controls
            )
        )

    check = (report or {}).get("poses", {}).get("current", {}).get("hair", {})
    occluded = any(v["fraction"] > 0.15 for v in check.get("iris_covered", {}).get("0", {}).values())
    if occluded:
        add(
            "fringe",
            "前髪と目の重なり",
            "正面の虹彩が一部隠れています。意図的な重なりかを確かめます。",
            ["face", "quarter", "profile"],
            "目の高さから、前髪を下ろした正面と左右の斜め顔を同じ倍率で並べる。目尻と頬に対する毛先の位置を見せる。",
            ["hair.fringe", "hair.opening" if hair["fringe"] == "split" else "hair.density", "strands.svg"]
            if hair["construction"] == "contour"
            else ["hair.fringe", "hair.clearance", "strands.svg"],
        )

    woven = [k for k, v in plan["clumps"].items() if v["weave"]]
    if woven or hair["style"] == "braids":
        construction = "編み始め、交差の順序と束の太さ、編み終わりの固定箇所"
    elif hair["style"] == "tail":
        construction = "こめかみと襟足から結び目に集まる毛流れ、結び目とリボンの取り付け順"
    elif hair["style"] == "flow":
        construction = "つむじから肩を越える主束の前後関係とうねりの山、毛先の隙間"
    else:
        construction = "つむじと分け目の位置、耳の前と後ろに分かれる束、襟足の長さ"
    add(
        "roots",
        "髪型の立体設計",
        "根元や結び目が正面から判断できないときに使います。",
        ["crown", "nape", "profile"],
        "髪型を真上と斜め後ろから見た頭部の設定資料。輪郭と耳の位置を薄く残し、"
        + construction
        + "が分かるように大きな毛束を描き分ける。",
        [
            "hair.svg",
            "strands.svg",
            "hair.part",
            "hair.whorl",
            *["lock_style." + k + ".weave" for k in woven[:4]],
        ],
    )
    if report is None:
        return items

    if "side" not in registered:
        add(
            "side",
            "姿勢と奥行き",
            "真横の計測がありません。元資料に横向きの図があれば先に計測します。",
            ["side", "profile"],
            "服を着た立ち姿の全身を正投影の真横から描く。人物は画面左を向き、頭頂と床を正面図と同じ高さに揃え、耳、肩、骨盤、膝、かかとの前後関係を見せる。",
            ["body.upper_offset", "body.hip_offset", "body.knee_offset", "guide.json"],
        )
    if "back" not in registered:
        add(
            "back",
            "背面の構造",
            "背面の計測がありません。左右が逆になる装飾と後ろ姿を確認します。",
            ["back", "nape"],
            "服を着た同じ立ち姿を背面から正投影で描く。頭頂と床を正面図と同じ高さに揃え、髪の後端、背中の衣装の留め、腰まわりと靴のかかとを見せる。",
            ["strands.svg", "outfit", "body.hips"],
        )
    if cfg.get("emblem"):
        add(
            "emblem",
            "装飾の形と固定方法",
            "意匠が小さく、表面の厚みや取り付け位置を読み取れないときに使います。",
            ["quarter", "chest", "boot"],
            "衣装の飾り一つを取り出し、金具を正面と側面から同じ縮尺で示す。外周、抜きの形、面取り、固定ピンの順に見せる。",
            ["emblem.svg", "emblem.sites", "emblem.scale"],
        )
    sleeve = {
        "puff": "パフ袖のギャザーと腕飾りの重なり",
        "bolero": "短い上着の襟、背面の切り替え、袖の付け根",
        "glove": "袖ぐりと手袋の端、腰の配色の切り替え",
        "bare": "袖ぐりと肩線、腰の重ね順",
    }[garment["sleeve"]]
    add(
        "garment",
        "服の重なり",
        "髪や腕で縫い目が隠れる場合に、衣装の形を確かめます。",
        ["chest", "turn", "back"],
        "人物を除いた衣装単体の設定資料。上着とボトムを並べ、" + sleeve + "を前後と斜めから示す。",
        ["outfit.sleeve", "outfit.style", "outfit.trim"],
    )
    add(
        "expression",
        "顔の表情",
        "横顔や閉じたまぶたの形に迷ったときに使います。",
        ["face", "quarter", "profile"],
        "正面の無表情と笑顔、閉眼、真横の横顔を同じ頭部寸法で並べる。眉から目、鼻先、唇、顎への輪郭を隠さない。",
        ["face.opening", "face.jaw", "face.tilt", "face.smile"],
    )
    return items[:3]


def panel(items):
    rows = []
    for item in items:
        rows.append(
            "<h3>"
            + escape(item["title"])
            + "</h3><p>"
            + escape(item["reason"])
            + "　"
            + escape(" / ".join(item["inspect"]))
            + "</p><blockquote>"
            + escape(item["brief"])
            + "</blockquote>"
        )
    return (
        """<details class="reference"><summary>追加資料の依頼案</summary>
<p>既存の設定画とモデルの別角度を確認し、判断に必要な案だけ使います。外部への送信や画像生成は行いません。補った絵は推定資料として扱います。</p>"""
        + "".join(rows)
        + "</details>"
    )
