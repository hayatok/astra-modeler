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
    lead = f"Use the attached design of {name}. " if en else f"添付した「{name}」の設定画を基準にする。"
    if kind == "face_pair":
        yaw, pitch, _ = angles(view)
        if part != "face":
            raise ValueError("Use --part face for a matched face pair")
        return lead + (
            f"Draw two aligned orthographic head close-ups in equal side-by-side panels at yaw {yaw:g} degrees (camera right positive), elevation {pitch:g}. "
            "Use the original close-up for facial features. On the left show the complete head. On the right hide only the hair and head ornaments to reveal the cheek, lids and ears. "
            "Keep the pupils, mouth corners, chin, lighting, head scale and expression fixed. Include the whole head with a plain white margin. No text or guides."
            if en
            else f"正投影で方位{yaw:g}度（正はカメラが右）、仰角{pitch:g}度。頭部の拡大図を同じ幅で左右に2枚並べる。目と表情は元の顔のアップを優先。"
            "左は髪と飾り込みの完成像。右は髪と頭飾りだけを隠して頬、まぶた、耳を見せる。両方で瞳、口角、あご先の位置、光、縮尺、表情を一致させる。"
            "頭全体を収めて白い余白を残し、注釈や補助線を入れない。"
        )
    if kind == "base_layer":
        layer = (
            "Show a simplified, fully clothed construction mannequin in a plain opaque fitted long-sleeved exercise suit covering neck to ankles, with a smooth cap. Match the original height, pose, arms, wrists, knees and feet. "
            if en
            else "首から足首までを覆う無地で不透明な長袖のトレーニングウェアとぴったりした帽子を着た、造形用のマネキンとして描く。体格、腕、手首、膝、足の位置を保つ。"
        )
    elif kind == "without_accessory":
        if not part:
            raise ValueError("Choose the removable accessory part")
        layer = (
            f"Show the fully clothed subject with the detachable accessory ({label}) hidden. Clarify the underlying attachment area. "
            if en
            else f"衣装を着たまま、取り外せるアクセサリー（{label}）だけを非表示にし、下の取り付け部を示す。"
        )
    elif kind == "normal" and part == "face":
        layer = (
            "Focus on the face close-up. A single centered complete anime head alone, from crown to chin with ears, bare of hair and accessories. Keep the same cheek and jaw shape, nose tip, eyelid geometry and gentle closed smile. Smooth eye surfaces without irises. "
            if en
            else "顔の拡大図を参照。髪と装飾を省いたアニメ風の顔の立体だけを1つ、頭頂からあご先まで両耳も含めて中央に大きく配置。頬とあごの輪郭、小さな鼻先、まぶたの形、唇を閉じた穏やかな微笑みを保つ。虹彩は描かず眼球の表面は滑らかにする。"
        )
    elif part:
        layer = (
            f"Isolate {label} as a separate component, including the attachments. "
            if en
            else f"{label}だけを取り付け部も含めた単体の部品として描く。"
        )
    else:
        layer = (
            "Show the entire costumed figure, from head to feet. "
            if en
            else "衣装と小物を保った全身を頭頂から足先まで入れる。"
        )
    if kind == "normal":
        yaw, pitch, roll = angles(view)
        if abs(roll) > 1e-5:
            raise ValueError("Use an unrolled view for a normal map")
        camera = (
            f"One centered orthographic view, matching the source at yaw {yaw:g} degrees and elevation {pitch:g} degrees (front 0, camera to the right +90). Fill 86% of the height. "
            if en
            else f"正投影で元絵の視点に合わせる。方位{yaw:g}度、仰角{pitch:g}度の1図だけ。方位は正面0度、カメラが右で90度。高さの86%を使う。"
        )
    else:
        camera = (
            "A single landscape sheet with three equal columns. Front, profile (nose points to the viewer's left), rear in that order. Matched orthographic projection and pose. Align the top, bottom and corresponding joints on exactly the same rows. Separate the panels with blank space. "
            if en
            else "横長の1枚を横に3等分し、左から正面、側面（鼻先は画面左向き）、背面。各図は同じ縮尺の正投影、同じ姿勢。上端、下端、関節など対応する箇所を正確に同じ高さに揃え、図の間を空ける。"
        )
    if kind in NORMALS:
        manner = (
            "Output a clean camera-space RGB surface normal map, like a technical matcap pass. In EVERY panel encode red toward screen right, green upward, blue toward the camera. Flat facing areas are RGB (128,128,255), left edge cyan, right edge pink, upper surface pale green, undersides violet. Smooth continuous unit vectors. Solid pure black background. No diffuse colors, line art, texture, highlights, cast shadows or lighting. "
            if en
            else "出力はカメラ空間のRGB法線マップ。各図で赤は画面右、緑は上、青はカメラ方向の面の向き。正面を向く平面は RGB (128,128,255)、左端はシアン、右端はピンク、上面は明るい緑、下面は紫。連続した滑らかな単位法線の色にする。背景は純黒一色。物体の固有色、線画、模様、ハイライト、影、ライティングを入れない。"
        )
    else:
        manner = (
            "Use a pure white background and clear silhouettes with constant neutral lighting. "
            if en
            else "白一色の背景、均一な照明で輪郭を明瞭に。"
        )
    end = (
        "Keep a margin around every view. No lettering, numbers, arrows, grid lines, labels or picture frames."
        if en
        else "四辺に余白を確保し、文字、数字、矢印、グリッド、ラベル、外枠を入れない。"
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
            else "面の向きを推定します。採用前に、位置合わせと色の向きを確認してください。"
        )
        if kind in NORMALS
        else (
            "Match cross-sections at corresponding heights. Verify the pose first."
            if en
            else "同じ高さの幅と奥行きを対応させます。先に3方向の姿勢の一致を確認してください。"
        )
    )
    if kind == "face_pair":
        reason = (
            "Compare corresponding face markers before using either panel."
            if en
            else "顔の対応点を照合し、前髪に隠れる形を確認します。"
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
