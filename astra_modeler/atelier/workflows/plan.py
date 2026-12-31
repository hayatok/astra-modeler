# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared vocabulary for the agent, the Blender panel and the offline review board."""

from ...spec import keys
from ..edits import POSES
from ..options import SHOTS


def study(title, modes, views, poses="current"):
    return dict(title=title, modes=modes.split(), views=views.split(), poses=poses.split())


STUDIES = {
    "balance": study("身体の支点と外形", "body silhouette full", "front side"),
    "shift": study("片脚へ移る途中の量感", "body full", "turn knees", "stand half_present present"),
    "planes": study("頬と顎の輪郭", "bare_form bare full", "quarter profile"),
    "leg_form": study("膝の前面とふくらはぎ", "body full", "knees leg_side", "stand"),
    "acting": study("閉眼・視線・笑顔の切り分け", "rest half closed gaze smile", "quarter profile"),
    "parting": study("分け目から頬まで", "primary masses full", "crown quarter profile"),
    "seam": study("袖の途中と縫い付け", "body cloth full", "shoulder_R", "arms_down mid_lift arms_up"),
    "clay": study("明暗の形と塗り", "color clay clay_reverse full", "portrait"),
    "reach": study("手足を含む可動域", "full", "wide", "arms_down arms_level arms_up hand_mouth"),
    "read": study("小さな画面での第一印象", "full silhouette", "front portrait"),
    "player": study("納品先で照合する画角", "full", "front portrait"),
    "lens": study("投影と距離", "full far near", "quarter"),
    "palm": study("指の付け根と掌の動き", "body", "hand", "fingers_open fingers_relaxed"),
    "shoulder": study("肩の支点と脇", "body full", "shoulder_R", "arms_down arms_level arms_up"),
    "contact": study("肌と布の重なり", "full exposed contrast", "shoulder_R", "arms_down arms_up"),
    "ink": study("輪郭シェルの切り分け", "full no_ink", "portrait"),
    "shape": study("全身とシルエット", "full silhouette", "front side"),
    "body": study("服の内側の形", "body full", "front side"),
    "eyes": study("目元を隠すもの", "full bare bare_color clean", "face quarter"),
    "blink": study("まばたきと視線", "rest half shut smile", "quarter"),
    "layers": study("髪の三層", "primary masses full", "face profile"),
    "strand": study("毛束の重なり", "full solo without", "face profile"),
    "sleeve": study("肩から袖口へ", "body cloth full", "shoulder_R", "arms_down arms_up"),
    "folds": study("布の形と描き込み", "full color", "turn side"),
    "light": study("塗り・完成色・逆側の光", "color full relit", "portrait"),
    "gloss": study("毛束の反射", "color matte full", "face profile"),
    "motion": study("腕の可動域", "full", "arms", "arms_down arms_level arms_up hand_mouth"),
    "legs": study("支持脚と衣装", "body full", "turn", "stand present bend"),
    "overview": study("顔と全身、保留した角度", "full", "face front"),
}
MODES = {
    "bare_form": "髪なし・造形灯",
    "closed": "閉じ・視線固定",
    "gaze": "視線だけ移動",
    "clay": "造形灯・右から",
    "clay_reverse": "造形灯・左から",
    "far": "透視・遠め",
    "near": "透視・近め",
    "exposed": "髪なし",
    "contrast": "髪なし・肌を強調",
    "no_ink": "輪郭シェルなし",
    "full": "現在の見た目",
    "silhouette": "シルエット",
    "body": "素体",
    "bare": "髪なし",
    "bare_color": "髪なし・地色",
    "clean": "さらに顔の肌を単色に",
    "primary": "主束",
    "masses": "主束＋補助束",
    "solo": "指定束と頭部",
    "without": "指定束を除く",
    "cloth": "素体＋服の本体",
    "mounted": "素体＋指定した部品",
    "removed": "指定した部品を隠す",
    "color": "地色・描き込み",
    "relit": "主光を反対側へ",
    "matte": "髪の鏡面反射なし",
    "rest": "ニュートラル",
    "half": "半閉じ",
    "shut": "閉じ＋視線移動",
    "smile": "笑顔",
}


# Targets are stages, never executable commands. Routes that point back to the
# current stage request a new observation without adding the same card twice.
def stage(title, goal, tests, process, check, question, routes):
    return dict(
        title=title,
        goal=goal,
        studies=tests.split(),
        steps=process,
        check=check,
        reference=question,
        routes={k: dict(when=v[0], target=v[1]) for k, v in routes.items()},
    )


STAGES = {
    "blockout": stage(
        "原画と全身ラフ",
        "最優先の絵と、崩したくない魅力を固定する。",
        "balance shape body lens",
        [
            "主原画のカメラ、表情、左右、支持脚を記す。見えない側は仮説として分ける。",
            "頭・胸郭・骨盤と髪・服の外形を置き、正面と横の重なりを小さく表示して比べる。",
            "新規は doctor → atelier、既存なら保存済みシーンから始める。保留した画角は最後に見る。",
        ],
        "装飾を隠しても人物を区別できるか。画角のずれを骨格で埋めていないか。",
        "同じ立ち姿と縮尺の真横。頭部・胸郭・骨盤・足裏が分かる全身。",
        {"mass": ("髪や服を外しても重心や比率が違う", "body"), "outline": ("頭部の外形だけが違う", "hair")},
    ),
    "body": stage(
        "身体造形",
        "面をつなぎ、姿勢に合う量感を作る。",
        "body shoulder palm legs motion shift leg_form",
        [
            "横から顎下、胸郭、骨盤の傾きと脚の支点を見る。原画の誇張を残す。",
            "素体で首・鎖骨・三角筋・脇、骨盤・膝・足首を追い、関節の内と外で曲率を変える。",
            "手首と掌の厚み、指の付け根の弧を確認。支持脚と肘を曲げて静止時と比べる。",
        ],
        "棒のような等幅や球の継ぎ目が消え、ポーズを変えても関節の目印が残るか。",
        "衣装の構造線を薄くした正面と側面。肩線、腰の傾きと支持脚を同じポーズで。",
        {
            "deformation": ("静止時は自然で曲げた時だけ潰れる", "rig"),
            "garment": ("素体は自然だが服を戻すと硬い", "clothing"),
        },
    ),
    "face": stage(
        "顔面造形",
        "原画の表情と視線を、違う角度でも読める形にする。",
        "eyes blink light lens acting planes",
        [
            "同じ表情、縮尺、カメラで比較。輪郭、眉とまぶたの間、目尻の余白、口角の位置を見る。",
            "髪を外し、地色、さらに顔の肌を単色にして確認。斜めの奥の目、横顔の鼻・上唇・顎を一か所ずつ調整。",
            "半閉じ、閉眼と視線移動、笑顔でまつ毛の二重線と口角のめり込みを探す。",
        ],
        "目を拡大しなくても、目の開き、視線と口元が原画の表情に見えるか。",
        "同一表情で前髪なしの斜め顔。奥の目と頬の境界、口角と顎を含める。",
        {
            "fringe": ("髪を外すと目が自然に見える", "hair"),
            "light": ("髪なしでも陰影を外した時だけ改善", "shading"),
            "shape": ("地色でも眼窩や輪郭の違いが残る", "face"),
            "expression": ("中間表情や視線移動だけで崩れる", "rig"),
        },
    ),
    "hair": stage(
        "ヘアデザイン",
        "頭皮からの流れと、顔まわりに残す余白を設計する。",
        "parting layers strand gloss eyes",
        [
            "分け目、つむじ、耳、第一の曲がりを決め、主束で髪型と後頭部の量を作る。",
            "補助束と細い毛を順に加え、同じ束を横からも追う。くびれは隣の束を隠して原因を分ける。",
            "毛先を伸ばす前に、ねじれ・断面・描線を区別。艶と髪飾りを戻し、目尻と襟足を再確認。",
        ],
        "顔の印象と根元の流れが残り、毛先の近くで意図しないくびれや空洞がないか。",
        "頭頂と斜め後ろ。つむじから耳の前後への分かれ方、襟足、結び目を描き分ける。",
        {
            "shine": ("中心線は自然で、反射を消すと違和感が薄れる", "shading"),
            "eye": ("髪を外しても目や眉が違う", "face"),
            "clump": ("単独の束でも不自然に細る", "hair"),
        },
    ),
    "clothing": stage(
        "衣装・装飾",
        "布の支持点と層を区別し、装飾の取り付けを確かめる。",
        "seam sleeve contact folds legs ink",
        [
            "型紙の継ぎ目、固定点、引かれる方向を決め、下地・重ね布・縫い付け・硬い部品に分類。",
            "素体、服本体、縁と金具の順で重ねる。しわは斜めで凹凸と線を分ける。",
            "腕の上げ下げ、脚の曲げ、復帰を比べる。硬い飾りは台座の移動と形の歪みを分ける。",
        ],
        "反対方向に動かしても裾と袖の形が保たれ、飾りが浮かないか。",
        "肩と袖の裏、重ね順、縫い目と金具の台座が見える衣装単体の拡大図。",
        {
            "base": ("服を外した静止時も輪郭が違う", "body"),
            "joint": ("素体から曲げた時だけ潰れる", "rig"),
            "trim": ("袖本体まで自然で縁だけ離れる", "clothing"),
            "paint": ("段差が地色や描線だけにある", "shading"),
        },
    ),
    "shading": stage(
        "質感と陰影",
        "画風に必要な明暗の面だけを残す。",
        "light gloss folds ink clay",
        [
            "同じ視点で地色・完成色・左右を変えた主光を見比べ、焼き込みと照明の影響を分ける。",
            "陰影の境界、影色、影の形を順に比較。法線の調整範囲は頬・鼻・眼球・唇で分ける。",
            "髪の描き艶と鏡面反射、輪郭線の太さを個別に見て、小さなゲーム画面に戻す。",
        ],
        "光を変えても表情が保たれ、帯状の艶や不要な鼻影が出ず、意図した線が読めるか。",
        "同じ角度・同じ色で、髪と顔の色分けと影の境界が読める拡大図。",
        {
            "facial": ("色を外しても顔の外形が違う", "face"),
            "strand": ("反射を外しても髪の段差が残る", "hair"),
            "fold": ("光を変えても布の外形が崩れる", "clothing"),
        },
    ),
    "rig": stage(
        "リグと表情",
        "静止形状、追従、補正のどこで崩れるか特定する。",
        "reach motion shoulder palm blink legs sleeve",
        [
            "元の姿勢を保存。肩・肘・前腕のひねり・手首屈伸を別々に動かし、その後で複合動作を見る。",
            "肘の内側の折りと外側の先端、腕を上げた脇、膝、手を口元に運ぶ時の干渉を点検。",
            "半閉じ、閉眼＋視線、笑顔を確認。実際の動きは capture --frames で前後と復帰も見る。",
        ],
        "素体、服、飾りの順でずれが増えず、元に戻した時に残留変形がないか。",
        "違和感の直前、最大、復帰を同じ画角で。肩、手首、顔など対象を明示する。",
        {
            "bind": ("静止時にも関節の形が崩れている", "body"),
            "layer": ("服を戻した時だけ破綻する", "clothing"),
            "lid": ("目を閉じる前から顔が違う", "face"),
        },
    ),
    "impression": stage(
        "総合印象",
        "小さな表示と保留していた画角で採用を判断する。",
        "read overview eyes light lens",
        [
            "最初に残すと決めた特徴と原画を再読し、調整に使わなかった角度で初見の印象を見る。",
            "全身、顔、動作の順で見る。本人らしさ、魅力、技術上の問題を別々に記す。同点も許容。",
            "改善が不明なら直前の良案を残す。戻す場合は見た目が最初に崩れる部位を一つ選ぶ。",
        ],
        "原画と別の表情に見えないか。局所改善で全体の魅力を失っていないか。",
        "制作時の資料にない角度。新しい生成資料は仮説と記し、独立の評価画像に数えない。",
        {
            "anatomy": ("全身の重心や比率", "body"),
            "eyes": ("目元や表情の違和感を切り分ける", "face"),
            "cut": ("髪型や顔まわり", "hair"),
            "costume": ("衣装のシルエット", "clothing"),
            "tone": ("影色やコントラスト", "shading"),
            "pose": ("動作時だけの違和感", "rig"),
        },
    ),
    "delivery": stage(
        "出力の確認",
        "制作シーンと納品先の実物を比較する。",
        "player overview motion",
        [
            "採用した .blend の atelier レビューで技術エラーと要確認を分ける。ゲーム用は --glb も指定。",
            "対象プレイヤーで開き、顔・色・衣装・ボーン・表情と代表動作を確認。出力先の画面を証拠に残す。",
            "元の .blend、調整指示、使用パック、確認した形式と未検証の環境を記録する。",
        ],
        "納品先で確認した範囲が明確か。検査の合格だけで外観を承認していないか。",
        "対象プレイヤーの同じカメラで撮った崩れる瞬間の画面。",
        {"motion": ("出力後に骨や表情が崩れる", "rig"), "material": ("出力後に色・影が異なる", "shading")},
    ),
}
ORDER = tuple(STAGES)
PARTS = ORDER[1:-2]
HOLDOUTS = ("reverse", "high", "low", "opposite", "other", "back", "nape")
# Only invalidate previously approved, directly dependent steps after an actual edit.
NEIGHBORS = {
    "blockout": PARTS,
    "body": ("clothing", "rig"),
    "face": ("hair", "shading", "rig"),
    "hair": ("shading", "rig"),
    "clothing": ("shading", "rig"),
    "shading": (),
    "rig": ("clothing",),
}

EDIT_SECTIONS = {"face": "face", "body": "body", "hair": "hair", "clothing": "layers", "rig": "joints"}
SHOTS_AND_ARMS = (*SHOTS, "leg_side", "wide", "arms", "shoulder_R", "shoulder_L")
HALF_POSES = {"half_present": ("present", 0.5), "mid_lift": ("arms_up", 0.5)}
FINISH_STUDIES = {"overview", "read", "player"}
FINGER_POSES = ("fingers_open", "fingers_relaxed")
COMMON = {
    "accept": "この工程を採用",
    "retry": "同じ工程で別案を試す",
    "reference": "追加資料を求める",
}


def distinct(values, options, label):
    if not isinstance(values, list) or not values or len(values) > len(options):
        raise ValueError(f"Select one or more {label}")
    if any(not isinstance(k, str) or k not in options for k in values) or len(set(values)) != len(values):
        raise ValueError(f"Choose distinct {label} from {', '.join(options)}")
    return values


def recipe(data):
    """A narrow format. Stage order and study presets are declarative, with no scripting."""
    fields = ("format", "stages", "holdout", "studies")
    keys(data, fields, fields[:3], "workflow plan")
    if data["format"] != "astra-plan-1" or data["holdout"] not in HOLDOUTS:
        raise ValueError("Use astra-plan-1 with a holdout from " + ", ".join(HOLDOUTS))
    order = distinct(data["stages"], STAGES, "stages")
    if "impression" not in order or order[order.index("impression") :] not in (
        ["impression"],
        ["impression", "delivery"],
    ):
        raise ValueError("Finish with impression, optionally followed by delivery")
    for k, kind in keys(data.get("studies", {}), STAGES, location="studies").items():
        if kind not in STAGES[k]["studies"]:
            raise ValueError("Choose a study offered by " + k)
    return data


def make_plan(focus=None, holdout="reverse"):
    order = [*distinct(list(focus), PARTS, "parts"), "impression"] if focus else list(ORDER)
    return recipe(dict(format="astra-plan-1", stages=order, holdout=holdout))


def settings(plan, step, test=None, views=None, poses=None, lock=None, piece=None):
    from ..edits import lock as lock_id

    test = test or plan.get("studies", {}).get(step) or STAGES[step]["studies"][0]
    if not isinstance(test, str) or test not in STUDIES:
        raise ValueError("Choose a study from " + ", ".join(STUDIES))
    definition = STUDIES[test]
    if test == "strand" and not lock:
        raise ValueError("Use --lock with one strand ID, e.g. RWing")
    if lock is not None:
        lock_id(lock)
    check = step in ("impression", "delivery")
    hold = plan["holdout"]
    if views is None:
        views = list(definition["views"])
        if check and test in FINISH_STUDIES and hold not in views:
            views.append(hold)
    if hold in views and not check:
        raise ValueError(
            f"{hold} is reserved for impression and delivery. Choose a different working view."
        )
    poses = definition["poses"] if poses is None else poses
    distinct(views, SHOTS_AND_ARMS, "views")
    distinct(poses, (*POSES, *HALF_POSES, *FINGER_POSES, "current"), "poses")
    modes = definition["modes"]
    if piece is not None:
        from ..edits import part

        if test != "seam":
            raise ValueError("Use --piece with the seam study")
        part(piece, pattern=True)
        modes = ["removed", "mounted", "full"]
    if len(modes) * len(poses) * len(views) > 36:
        raise ValueError("Select up to 36 images per study")
    return dict(
        test=test, title=definition["title"], modes=modes, views=views, poses=poses, lock=lock, piece=piece
    )
