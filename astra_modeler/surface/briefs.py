# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference requests for independent layers, aligned orthographic panels and normal maps."""

from ..projection import angles
from ..spec import integer

KINDS = ("turnaround", "without_accessory", "base_layer", "normal", "normal_sheet", "face_pair")
NORMALS = ("normal", "normal_sheet")


def isolated(kind, part):
    return kind in ("isolated", "construction") or (
        kind in ("turnaround", "face_pair", *NORMALS) and bool(part)
    )


def prompt(project, part, kind, view, origin):
    if kind not in KINDS or not origin:
        raise ValueError("Choose a blueprint method and at least one approved source")
    name = project.data.get("subject", "character")
    label = project.label(part) if part else name
    en = project.data.get("language") == "en"
    lead = f"添付した「{name}」の設定画を基に、作画担当者に次の図をお願いします。"
    if kind == "face_pair":
        yaw, pitch, _ = angles(view)
        if part != "face":
            raise ValueError("Use --part face for a matched face pair")
        return lead + (
            f"Draw two aligned orthographic head close-ups in equal side-by-side panels at yaw {yaw:g} degrees (camera right positive), elevation {pitch:g}. "
            "Use the original close-up for facial features. On the left show the complete head. On the right hide only the hair and head ornaments to reveal the cheek, lids and ears. "
            "Keep the pupils, mouth corners, chin, lighting, head scale and expression fixed. Include the whole head with a plain white margin. No text or guides."
            if en
            else f"作画担当者は頭部の拡大図を左右に2枚、同じ幅で並べてください。どちらも正投影で、カメラの方位は{yaw:g}度（右方向が正）、仰角は{pitch:g}度です。"
            "左の図には髪と飾りを含む頭部全体を、右の図には髪と頭飾りだけを隠して頬、まぶた、耳が見える頭部を描いてください。目の形と表情は元の顔の拡大図に合わせてください。"
            "制作者は左右の図を重ねて比べます。両図で瞳、口角、あご先の位置、照明、縮尺、表情を揃えてください。各図に頭全体を収め、周囲には白い余白を残してください。注釈や補助線は不要です。"
        )
    if kind == "base_layer":
        layer = (
            "Show a simplified, fully clothed construction mannequin in a plain opaque fitted long-sleeved exercise suit covering neck to ankles, with a smooth cap. Match the original height, pose, arms, wrists, knees and feet. "
            if en
            else "作画担当者は、設定画の人物と同じ体格と姿勢のマネキンを描いてください。マネキンは首から足首までを覆う無地で不透明な長袖のトレーニングウェアと、頭に沿う帽子を着用します。腕、手首、膝、足の位置は設定画に合わせてください。"
        )
    elif kind == "without_accessory":
        if not part:
            raise ValueError("Choose the removable accessory part")
        layer = (
            f"Show the fully clothed subject with the detachable accessory ({label}) hidden. Clarify the underlying attachment area. "
            if en
            else f"作画担当者は衣装を着た人物から、取り外せる「{label}」だけを外し、その下にある取り付け部を描いてください。"
        )
    elif kind == "normal" and part == "face":
        layer = (
            "Focus on the face close-up. A single centered complete anime head alone, from crown to chin with ears, bare of hair and accessories. Keep the same cheek and jaw shape, nose tip, eyelid geometry and gentle closed smile. Smooth eye surfaces without irises. "
            if en
            else "作画担当者は元の顔の拡大図を基に、髪と装飾を除いたアニメ調の頭部を1つ、画面の中央に大きく描いてください。図には頭頂からあご先までと両耳を収めてください。頬とあごの輪郭、小さな鼻先、まぶたの形、口を閉じた穏やかな微笑みは元の図に合わせてください。眼球の表面は虹彩を描かず、滑らかに仕上げてください。"
        )
    elif part:
        layer = (
            f"Isolate {label} as a separate component, including the attachments. "
            if en
            else f"作画担当者は「{label}」を単体の部品として、取り付け部まで含めて描いてください。"
        )
    else:
        layer = (
            "Show the entire costumed figure, from head to feet. "
            if en
            else "作画担当者は、設定画の衣装と小物を身に着けた人物の全身を、頭頂から足先まで描いてください。"
        )
    if kind == "normal":
        yaw, pitch, roll = angles(view)
        if abs(roll) > 1e-5:
            raise ValueError("Use an unrolled view for a normal map")
        camera = (
            f"One centered orthographic view, matching the source at yaw {yaw:g} degrees and elevation {pitch:g} degrees (front 0, camera to the right +90). Fill 86% of the height. "
            if en
            else f"図は元絵と同じ方向から見た正投影図1枚です。カメラの方位は{yaw:g}度、仰角は{pitch:g}度です。方位は正面を0度、カメラが右側にあるときを90度とします。対象の高さが画像全体の高さの86%になるように配置してください。"
        )
    else:
        camera = (
            "A single landscape sheet with three equal columns. Front, profile (nose points to the viewer's left), rear in that order. Matched orthographic projection and pose. Align the top, bottom and corresponding joints on exactly the same rows. Separate the panels with blank space. "
            if en
            else "用紙は横長です。画面の幅を3等分し、左から正面図、側面図、背面図の順に並べてください。側面図では鼻先が画面左を向きます。3図は同じ縮尺、同じ姿勢の正投影図です。各図の上端、下端、対応する関節を同じ高さに揃え、図の間に余白を残してください。"
        )
    if kind in NORMALS:
        manner = (
            "Output a clean camera-space RGB surface normal map, like a technical matcap pass. In EVERY panel encode red toward screen right, green upward, blue toward the camera. Flat facing areas are RGB (128,128,255), left edge cyan, right edge pink, upper surface pale green, undersides violet. Smooth continuous unit vectors. Solid pure black background. No diffuse colors, line art, texture, highlights, cast shadows or lighting. "
            if en
            else "出力する画像は、カメラから見た面の向きを色で示すRGB法線マップです。各図の赤成分は画面右向き、緑成分は上向き、青成分はカメラ向きの単位法線の成分を表します。正面を向く平面の色はRGB (128,128,255) です。左端はシアン、右端はピンク、上面は明るい緑、下面は紫とし、滑らかな面では色を連続的に変化させてください。背景は黒一色です。物体の固有色、線画、模様、光沢、影、照明の効果は不要です。"
        )
    else:
        manner = (
            "Use a pure white background and clear silhouettes with constant neutral lighting. "
            if en
            else "作画担当者は背景を白一色にし、均一な照明で輪郭が明瞭に見えるように描いてください。"
        )
    end = (
        "Keep a margin around every view. No lettering, numbers, arrows, grid lines, labels or picture frames."
        if en
        else "各図の四辺には余白を残してください。文字、数字、矢印、グリッド、ラベル、外枠は不要です。"
    )
    return lead + layer + camera + manner + end


def plan(project, out, kind, part=None, ids=None, pair_view=None):
    from .. import requests

    if kind not in KINDS or (part and part not in project.parts):
        raise ValueError("Choose a known part and a blueprint type")
    if ids and len(set(ids)) != len(ids):
        raise ValueError("Duplicate source ID")
    origin = requests.sources(project, ids)
    if not origin or (ids and {s["id"] for s in origin} != set(ids)):
        raise ValueError("Select original or approved source images")
    if kind == "normal" and len(origin) != 1:
        raise ValueError("For one normal map, choose one source panel with --ids")
    selected = {s["id"] for s in origin}
    refs = [r for r in project.refs if r["id"] in selected]
    if any(project.scope(r) and part not in project.scope(r) for r in refs):
        raise ValueError("The selected panel is scoped to another component")
    if pair_view is not None and kind != "face_pair":
        raise ValueError("--pair-view is only for face_pair")
    if kind == "face_pair":
        view = pair_view if pair_view is not None else dict(yaw=45, pitch=0)
    elif kind == "normal":
        view = refs[0].get("view", "front")
    else:
        view = "front"
    if isolated(kind, part) and not project.data.get("coverage", {}).get("allow_isolation", True):
        raise ValueError("Isolated requests are disabled for this project")
    priority = integer(project.parts.get(part, {}).get("priority", 4), 1, 5, "priority")
    en = project.data.get("language") == "en"
    reason = (
        (
            "Estimate surface orientation. Check registration and conventions before fitting."
            if en
            else "Astra は法線マップの色から面の向きを推定します。制作者は採用前に、元絵と図の位置が合うか、各色が正しい向きを表すかを確認してください。"
        )
        if kind in NORMALS
        else (
            "Match cross-sections at corresponding heights. Verify the pose first."
            if en
            else "Astra は3方向の図から同じ高さの幅と奥行きを読み取ります。制作者は先に、各図の姿勢が一致するかを確認してください。"
        )
    )
    if kind == "face_pair":
        reason = (
            "Compare corresponding face markers before using either panel."
            if en
            else "制作者は左右の図で顔の目印が一致するかを調べてから、前髪に隠れる顔の形を確認してください。"
        )
    item = requests.request(project, part, kind, view, reason, priority, origin)
    pending = {r.get("request") for r in project.refs if project.status(r) == "pending"}
    same = [r for r in project.data["requests"] if r.get("kind") == kind and r.get("part") == part]

    def same_panels(row):
        # Project snapshots may have relocated the exact same original file.
        def panels(sources):
            return [(s.get("id"), s.get("sha256"), s.get("crop")) for s in sources]

        return row["id"] == item["id"] or (
            row.get("view") == view and panels(row.get("sources", [])) == panels(origin)
        )

    status = (
        "pending_review"
        if any(r["id"] in pending and same_panels(r) for r in same)
        else "already_registered"
        if any(same_panels(r) for r in same)
        else "suggested"
    )
    stats = {part or "_all": dict(mode="preflight", status=status, purpose=kind)}
    return requests._report(project, None, out, stats, [item] if status == "suggested" else [], origin)
