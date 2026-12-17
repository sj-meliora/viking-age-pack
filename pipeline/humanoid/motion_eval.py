"""동작이 사람답게 자연스러운지 잰다. (3단계: 모션의 평가)

실행: python3 pipeline/humanoid/motion_eval.py pipeline/characters/hero.json <출력 폴더> body

motion.py가 만든 동작마다, 같은 구간의 모션 캡처(실제 사람)와 같은 방법으로 잰 값을 나란히 적고, 사람의 걸음과
서 있기에 대해 알려진 범위(아래의 NORMS)에서 벗어난 값을 표시한다. 결과는 <출력 폴더>/motion-eval.json이다.

재는 것 (각도는 도, 거리는 cm):
- 관절의 각도: 무릎과 팔꿈치의 굽힘, 넓적다리와 위팔이 몸통에 대해 앞뒤로 흔들리는 각도(시상면), 위팔이 옆으로
  벌어진 각도. 어깨관절이 목의 뿌리보다 아래에 있는 거리와 그것이 쉬는 자세보다 올라간 거리(어깨의 으쓱함). 몸통(골반의 가운데에서 일곱째 목뼈)의 앞뒤와 옆의 기울기, 고개의 숙임과 돌림.
- 걸음: 디딘 두 발목의 옆 거리(보폭의 너비), 두 발목과 두 무릎이 옆으로 가장 가까워진 거리(음수이면 엇갈린다),
  골반의 오르내림, 같은 쪽의 팔과 다리가 반대로 흔들리는 정도(상관 계수, -1에 가까울수록 사람답다).
  골반이 옆으로 기울고 수직축으로 도는 전체 폭, 앞에서 본 어깨와 골반의 옆 흔들림과 그 비(걸음새의 성별 신호).
- 서 있기: 옆에서 본 수직선(다림줄)에서 고개, 어깨, 골반, 무릎이 발목보다 앞에 있는 거리, 무게 중심이 발목보다
  앞에 있는 거리(모델의 메시로 잰다).
- 몸끼리 파고듦 (모델만): 팔과 몸통, 팔과 다리, 두 다리, 두 팔의 메시가 서로 뚫고 들어간 삼각형의 쌍의 수와,
  그런 프레임의 비율. 경계의 섞인 곳은 빼고, 한 부위에 98% 넘게 묶인 삼각형끼리만 잰다.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402
from bvh import forward, parse_bvh  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
NAME = cfg["name"]
info = json.load(open(os.path.join(OUT, "analysis.json")))
bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))
rig = bpy.data.objects["rig"]
body = bpy.data.objects[NAME]
FPS = cfg["motion"].get("fps", 30)
COLLIDE = not os.environ.get("NO_COLLIDE")
CSTEP = int(os.environ.get("CSTEP", "2"))  # 파고듦을 몇 프레임마다 잴지

# wrist_back_share: 걷기에서 손목이 어깨관절보다 앞뒤로 흔들린 전체 폭 가운데 뒤로 간 몫. CMU 모션 캡처의 걷기
# 22명의 기록 26개(52팔)를 같은 방법으로 쟀다(pipeline/README.md의 "팔을 뒤로 보내는 거리"). 손목을 팔 길이의 0.40~0.65만큼
# 흔드는 사람들(우리 모델과 같은 폭)의 10~90%가 0.25~0.45이고, 흔드는 폭이 작으면 이 몫도 작아진다.
# pelvis_list_range, sway_ratio: 걷기에서 골반이 옆으로 기우는 전체 폭(도)과, 어깨의 옆 흔들림을 골반의 옆 흔들림으로 나눈 값.
# 골반의 기울기는 남성 7.4±3.4도, 여성 9.4±3.5도로 보고되었다(Smith 2002). 여성의 평균보다 작고, 어깨가 골반보다 크게
# 흔들려야(1 이상) 전사의 걸음으로 본다. 뛰기는 재기만 하고 범위는 두지 않는다.
# 사람에 대해 알려진 범위 (Claude가 정한 판정의 기준). 보행 분석의 교과서적인 값(Perry의 Gait Analysis,
# Winter의 Biomechanics, 뛰기는 Novacheck 1998)을 맨발의 이 빠르기에 맞게 넓게 잡았다.
# shoulder_height_rel: 팔을 A 자세(45도 벌림)에서 내리면 빗장뼈가 조금 내려가서 어깨관절은 같은 높이이거나 1~2 cm
# 낮아진다(빗장뼈는 위팔을 1도 올릴 때 0.1~0.2도 들린다). 뛸 때는 팔을 흔드느라 조금 더 올라가도 된다.
NORMS = {
    "walk": {"step_width_cm": (5, 14), "ankle_gap_min_cm": (2, 99), "knee_max": (55, 72), "knee_contact": (0, 22),
             "hip_sag_range": (35, 55), "trunk_lean_rel": (-2, 8), "trunk_lean_range": (0, 6),
             "head_pitch_mean": (-8, 12), "shoulder_sag_range": (15, 50), "elbow_min": (5, 25), "elbow_max": (15, 50),
             "arm_leg_corr": (-1, -0.6), "pelvis_bob_cm": (2, 6), "arm_abduction_mean": (3, 16),
             "shoulder_height_rel": (-2.5, 1.0), "wrist_back_share": (0.25, 0.5),
             "pelvis_list_range": (3, 9), "sway_ratio": (1.0, 3.0)},
    "run": {"step_width_cm": (0, 12), "ankle_gap_min_cm": (-1, 99), "knee_max": (85, 130), "knee_contact": (10, 45),
            "hip_sag_range": (50, 85), "trunk_lean_rel": (2, 15), "trunk_lean_range": (0, 10),
            "head_pitch_mean": (-8, 12), "shoulder_sag_range": (35, 90), "elbow_min": (50, 100),
            "elbow_max": (80, 130), "arm_leg_corr": (-1, -0.6), "pelvis_bob_cm": (4, 12), "arm_abduction_mean": (5, 25),
            "shoulder_height_rel": (-2.5, 1.5)},
    # 서 있기의 무릎은 체중을 실은 다리(프레임마다 덜 굽은 다리)로 잰다. 체중을 한쪽에 싣고 다른 다리를 풀고 서면
    # 푼 다리의 무릎은 10~25도 굽는 것이 자연스럽다. 두 다리의 평균(knee_mean)은 그것을 굽은 무릎으로 잘못 잡는다.
    "idle": {"knee_support_mean": (0, 8), "trunk_lean_rel": (-3, 3), "head_pitch_mean": (-6, 10), "elbow_mean": (5, 25),
             "plumb_head_rel": (-3, 5), "plumb_hip_rel": (-3, 3), "plumb_knee_support_rel": (-2, 3), "com_ahead_rel": (-3, 3),
             "arm_abduction_mean": (3, 16), "shoulder_height_rel": (-2.5, 1.0)},
}

UP = np.array([0.0, 0.0, 1.0])


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def ang(a, b):
    return np.degrees(np.arccos(np.clip((_unit(a) * _unit(b)).sum(-1), -1, 1)))


def metrics(J, kind, head_fwd=None, com=None, rest=None, wrap=True):
    """J: 관절마다 (n, 3)의 자리(m). 같은 함수로 모델과 모션 캡처를 잰다.
    rest: 쉬는 자세(모델은 사진의 자세, 모션 캡처는 첫 프레임의 T 자세)를 idle로 잰 값. 주면 몸통의 기울기와
    다림줄을 그 자세에 대한 차이(_rel)로도 낸다. 척추의 관절은 몸의 뒤쪽에 있어서, 바로 선 사진의 자세에서도
    골반에서 일곱째 목뼈로 가는 선은 뒤로 5도쯤 기운다."""
    lat = (J["hipL"] - J["hipR"]).mean(0)
    lat[2] = 0
    lat = _unit(lat)
    fwd = np.cross(lat, UP)
    mid_hip = (J["hipL"] + J["hipR"]) / 2
    trunk = J["c7"] - mid_hip
    lean = np.degrees(np.arctan2(trunk @ fwd, trunk @ UP))
    lean_lat = np.degrees(np.arctan2(trunk @ lat, trunk @ UP))
    tu = _unit(trunk)

    def sag(v):
        """몸통의 축에 대해 앞으로 흔들린 각도 (아래를 향한 마디, 앞이 +)."""
        return np.degrees(np.arctan2(v @ fwd, -(v * tu).sum(1)))

    # 목의 기울기: 일곱째 목뼈에서 고리뼈와 뒤통수뼈의 관절로 가는 선이 수직에서 앞으로 기운 각도.
    neck = J["skull"] - J["c7"]
    neck_lean = np.degrees(np.arctan2(neck @ fwd, neck @ UP))
    # 허리의 굽힘: 골반의 가운데에서 등뼈의 가운데(가슴 아래)까지와 그 위에서 일곱째 목뼈까지의 앞뒤 각도의 차이.
    # 클수록 허리가 앞으로 꺾여(젖혀져) 배가 나오고 엉덩이가 뒤로 빠진다.
    out = {"trunk_lean_mean": float(lean.mean()), "trunk_lean_range": float(np.ptp(lean)),
           "neck_lean_mean": float(neck_lean.mean()),
           "trunk_lean_lat_mean": float(lean_lat.mean()), "trunk_lean_lat_range": float(np.ptp(lean_lat))}
    if "mid" in J:
        low, up_ = J["mid"] - mid_hip, J["c7"] - J["mid"]
        out["lumbar_mean"] = float((np.degrees(np.arctan2(up_ @ fwd, up_ @ UP))
                                    - np.degrees(np.arctan2(low @ fwd, low @ UP))).mean())
    if "pelvis_fwd" in J:
        pf = J["pelvis_fwd"]
        out["pelvis_tilt_mean"] = float(np.degrees(np.arcsin(np.clip(-pf[:, 2], -1, 1))).mean())  # 앞이 내려가면 +
    if head_fwd is not None:
        hp = np.degrees(np.arcsin(np.clip(-head_fwd[:, 2], -1, 1)))  # 아래를 보면 +
        hy = np.degrees(np.arctan2(head_fwd @ lat, head_fwd @ fwd))
        out.update(head_pitch_mean=float(hp.mean()), head_pitch_range=float(np.ptp(hp)),
                   head_yaw_mean=float(hy.mean()), head_yaw_range=float(np.ptp(hy)))
    per = {}
    for sd, sg in (("L", 1), ("R", -1)):
        th, sh = J["knee" + sd] - J["hip" + sd], J["ankle" + sd] - J["knee" + sd]
        ua, fa = J["el" + sd] - J["sh" + sd], J["wr" + sd] - J["el" + sd]
        knee = ang(th, sh)
        elbow = ang(ua, fa)
        hs = sag(th)
        ss = sag(ua)
        # 위팔이 몸통의 옆면에서 바깥으로 벌어진 각도: 몸통의 축과 앞뒤 축이 이루는 면에서 잰다.
        side = np.degrees(np.arctan2(sg * (ua @ lat), -(ua * tu).sum(1)))
        foot_z = np.minimum(J["ankle" + sd][:, 2] - 0.0, J["ball" + sd][:, 2])
        contact = foot_z < foot_z.min() + 0.02
        per[sd] = dict(knee=knee, elbow=elbow, hs=hs, ss=ss, side=side, contact=contact,
                       ax=J["ankle" + sd] @ lat, kx=J["knee" + sd] @ lat)
    L, R = per["L"], per["R"]
    out.update(knee_max=float(max(L["knee"].max(), R["knee"].max())),
               knee_min=float(min(L["knee"].min(), R["knee"].min())),
               knee_mean=float((L["knee"].mean() + R["knee"].mean()) / 2),
               elbow_min=float(min(L["elbow"].min(), R["elbow"].min())),
               elbow_max=float(max(L["elbow"].max(), R["elbow"].max())),
               elbow_mean=float((L["elbow"].mean() + R["elbow"].mean()) / 2),
               arm_abduction_mean=float((L["side"].mean() + R["side"].mean()) / 2),
               arm_abduction_max=float(max(L["side"].max(), R["side"].max())))
    # 튐: 관절의 가속도(m/s²)의 가장 큰 값. 고리 동작은 이음매를 넘어서 잰다. 원본보다 크게 튀면 손질이 만든 것이다.
    def acc(p):
        q = np.vstack([p[-1:], p, p[:1]]) if (kind == "cycle" and wrap) else p
        return np.linalg.norm(q[2:] - 2 * q[1:-1] + q[:-2], axis=1) * FPS ** 2
    if len(J["pelvis"]) > 3:
        jk = {nm: float(np.percentile(acc(J[nm]), 98))
              for nm in ("kneeL", "kneeR", "ankleL", "ankleR", "wrL", "wrR", "skull", "pelvis")}
        out["accel_p98_max"] = max(jk.values())
        out["accel_p98_worst"] = max(jk, key=jk.get)
    # 어깨관절(위팔뼈 머리)이 목의 뿌리(일곱째 목뼈)에서 몸통의 축을 따라 얼마나 아래에 있는지. 쉬는 자세(A 자세의
    # 사진)에 대한 차이(shoulder_height_rel)가 +이면 어깨를 으쓱한 것이다.
    shr = (((J["shL"] - J["c7"]) * tu).sum(1) + ((J["shR"] - J["c7"]) * tu).sum(1)) / 2
    out["shoulder_height_cm"] = float(100 * shr.mean())
    if kind == "cycle":
        kc = [p["knee"][p["contact"]] for p in (L, R) if p["contact"].any()]
        out.update(knee_contact=float(np.mean([k.mean() for k in kc])) if kc else None,
                   hip_sag_range=float((np.ptp(L["hs"]) + np.ptp(R["hs"])) / 2),
                   shoulder_sag_range=float((np.ptp(L["ss"]) + np.ptp(R["ss"])) / 2),
                   arm_leg_corr=float((np.corrcoef(L["ss"], L["hs"])[0, 1] + np.corrcoef(R["ss"], R["hs"])[0, 1]) / 2),
                   step_width_cm=float(100 * (L["ax"][L["contact"]].mean() - R["ax"][R["contact"]].mean())),
                   ankle_gap_min_cm=float(100 * (L["ax"] - R["ax"]).min()),
                   knee_gap_min_cm=float(100 * (L["kx"] - R["kx"]).min()),
                   pelvis_bob_cm=float(100 * np.ptp(mid_hip[:, 2])),
                   pelvis_sway_cm=float(100 * np.ptp(mid_hip @ lat)))
        # 걸음새의 성별 신호: 앞에서 본 옆 흔들림이 골반보다 어깨에서 크면 남성의 걸음으로, 골반이 디딘 다리 쪽으로 크게
        # 기울고 돌면 여성의 걸음으로 읽힌다(Mather & Murdoch 1994, Johnson & Tassinary 2005, Smith 2002).
        hv = J["hipL"] - J["hipR"]
        hz = hv @ UP
        out.update(shoulder_sway_cm=float(100 * np.ptp(((J["shL"] + J["shR"]) / 2) @ lat)),
                   pelvis_list_range=float(np.ptp(np.degrees(np.arctan2(hz, np.linalg.norm(hv - hz[:, None] * UP, axis=1))))),
                   pelvis_rot_range=float(np.ptp(np.degrees(np.unwrap(np.arctan2(hv @ fwd, hv @ lat))))))
        out["sway_ratio"] = out["shoulder_sway_cm"] / max(out["pelvis_sway_cm"], 1e-6)
        # 손목이 어깨관절보다 앞뒤로 간 거리(팔 길이에 대한 비). 앞끝과 뒤끝은 가장 앞, 가장 뒤의 5%의 프레임의 중앙값.
        fr_, bk_ = [], []
        for sd in "LR":
            arm = np.median(np.linalg.norm(J["el" + sd] - J["sh" + sd], axis=1)
                            + np.linalg.norm(J["wr" + sd] - J["el" + sd], axis=1))
            w = (J["wr" + sd] - J["sh" + sd]) @ fwd / arm
            lo, hi = np.percentile(w, 5), np.percentile(w, 95)
            fr_.append(float(np.median(w[w >= hi])))
            bk_.append(float(np.median(w[w <= lo])))
        f_, b_ = np.mean(fr_), np.mean(bk_)
        out.update(wrist_front_rel=float(f_), wrist_back_rel=float(b_), wrist_swing_rel=float(f_ - b_),
                   wrist_back_share=float(-b_ / max(f_ - b_, 1e-6)))
    if kind == "idle":
        mid_ank = (J["ankleL"] + J["ankleR"]) / 2
        f = lambda p: float(100 * ((p - mid_ank) @ fwd).mean())
        sup = (L["knee"] <= R["knee"])[:, None]
        out.update(knee_support_mean=float(np.minimum(L["knee"], R["knee"]).mean()),
                   knee_free_max=float(np.maximum(L["knee"], R["knee"]).max()),
                   plumb_knee_support_cm=f(np.where(sup, J["kneeL"], J["kneeR"])))
        out.update(plumb_head_cm=f(J["skull"]), plumb_c7_cm=f(J["c7"]), plumb_shoulder_cm=f((J["shL"] + J["shR"]) / 2),
                   plumb_hip_cm=f(mid_hip), plumb_knee_cm=f((J["kneeL"] + J["kneeR"]) / 2),
                   stance_width_cm=float(100 * ((J["ankleL"] - J["ankleR"]) @ lat).mean()))
        if com is not None:
            out["com_ahead_cm"] = f(com)
    if rest is not None:
        for kk in ("shoulder_height_cm", "trunk_lean_mean", "neck_lean_mean", "pelvis_tilt_mean", "lumbar_mean", "plumb_head_cm", "plumb_hip_cm", "plumb_knee_cm", "plumb_knee_support_cm", "plumb_c7_cm", "com_ahead_cm"):
            if kk in out and kk in rest:
                out[kk.replace("_mean", "").replace("_cm", "") + "_rel"] = out[kk] - rest[kk]
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in out.items()}



# ---------------------------------------------------------------- 모델
RJ = {"pelvis": ("hips", "head"), "c7": ("neck", "head"), "skull": ("head", "head"), "mid": ("chest", "head")}
for sd in "LR":
    RJ.update({"hip" + sd: ("thigh." + sd, "head"), "knee" + sd: ("shin." + sd, "head"),
               "ankle" + sd: ("foot." + sd, "head"), "ball" + sd: ("toe." + sd, "head"),
               "sh" + sd: ("upper_arm." + sd, "head"), "el" + sd: ("forearm." + sd, "head"),
               "wr" + sd: ("hand." + sd, "head")})


def set_action(name):
    ad = rig.animation_data
    for t in ad.nla_tracks:
        t.mute = True
    act = bpy.data.actions[name]
    ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots):
        ad.action_slot = act.slots[0]
    return act


# 부위마다 묶인 꼭짓점: 가중치의 합으로 부위를 정한다.
me = body.data
gname = {g.index: g.name for g in body.vertex_groups}


def part_of(bn):
    if bn.endswith(".L") or bn.endswith(".R"):
        base, sd = bn.rsplit(".", 1)
        base = base.split(".")[0]
        if base in ("upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand", "thumb", "index", "middle",
                    "ring", "pinky"):
            return "arm" + sd
        if base in ("thigh", "shin", "foot", "toe"):
            return "leg" + sd
    return "torso"


PARTS = ["torso", "armL", "armR", "legL", "legR"]
PW = np.zeros((len(me.vertices), len(PARTS)))
for v in me.vertices:
    for g in v.groups:
        nm = gname.get(g.group)
        if nm:
            PW[v.index, PARTS.index(part_of(nm))] += g.weight
PW /= np.maximum(PW.sum(1, keepdims=True), 1e-9)
me.calc_loop_triangles()
TRI = np.array([t.vertices[:] for t in me.loop_triangles])
PURE = {p: np.nonzero((PW[TRI, i] > 0.98).all(1))[0] for i, p in enumerate(PARTS)}
PAIRS = [("armL", "torso"), ("armR", "torso"), ("armL", "legL"), ("armR", "legR"), ("legL", "legR"), ("armL", "armR")]


def collisions():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = body.evaluated_get(dg)
    m = ev.to_mesh()
    co = np.empty(len(m.vertices) * 3)
    m.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    ev.to_mesh_clear()
    trees = {}
    for p, ix in PURE.items():
        trees[p] = BVHTree.FromPolygons(co.tolist(), TRI[ix].tolist(), all_triangles=True)
    out = {f"{a}-{b}": len(trees[a].overlap(trees[b])) for a, b in PAIRS}
    # 무게 중심: 꼭짓점의 평균 (몸의 밀도가 고르다고 본다)
    return out, co.mean(0)


def rest_metrics():
    """사진의 자세(뼈대의 쉬는 자세)를 서 있기와 같은 방법으로 잰다."""
    ad = rig.animation_data
    for t in ad.nla_tracks:
        t.mute = True
    ad.action = None
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.view_layer.update()
    J = {k: np.array([rig.matrix_world @ (rig.pose.bones[bn].head if e == "head" else rig.pose.bones[bn].tail)])
         for k, (bn, e) in RJ.items()}
    J["pelvis_fwd"] = np.array([(rig.matrix_world.to_3x3() @ rig.pose.bones["hips"].matrix.to_3x3()).col[2]])
    _, com = collisions()
    return metrics(J, "idle", com=com[None])


def model_metrics(clip, kind, rest):
    act = set_action(clip)
    f0, f1 = (int(x) for x in act.frame_range)
    frames = list(range(f0, f1 + (0 if kind == "cycle" else 1)))  # 고리의 마지막 프레임은 첫 프레임과 같다
    sc = bpy.context.scene
    J = {k: [] for k in RJ}
    hf, cols, coms, pfw = [], [], [], []
    for i, f in enumerate(frames):
        sc.frame_set(f)
        for k, (bn, end) in RJ.items():
            pb = rig.pose.bones[bn]
            J[k].append(np.array(rig.matrix_world @ (pb.head if end == "head" else pb.tail)))
        hf.append(np.array((rig.matrix_world.to_3x3() @ rig.pose.bones["head"].matrix.to_3x3()).col[2]))
        pfw.append(np.array((rig.matrix_world.to_3x3() @ rig.pose.bones["hips"].matrix.to_3x3()).col[2]))
        if COLLIDE and i % CSTEP == 0:
            c, com = collisions()
            cols.append(c)
            coms.append(com)
        elif kind == "idle" and i % CSTEP == 0:
            coms.append(None)
    J = {k: np.array(v) for k, v in J.items()}
    J["pelvis_fwd"] = np.array(pfw)
    com = None
    if kind == "idle" and COLLIDE:
        # 무게 중심은 고른 프레임에서만 쟀으므로, 그 프레임의 발목에 대해 잰다.
        com = np.repeat(np.array(coms), CSTEP, axis=0)[:len(frames)]
    m = metrics(J, kind, np.array(hf), com, rest)
    if cols:
        m["collide"] = {k: dict(pairs_max=int(max(c[k] for c in cols)),
                                frames_pct=round(100 * float(np.mean([c[k] > 0 for c in cols])), 1)) for k in cols[0]}
    return m


# ---------------------------------------------------------------- 모션 캡처 (같은 구간)
BJ = {"pelvis": "Hips", "c7": "Neck", "skull": "Head", "mid": "Spine"}
for sd, S_ in (("L", "Left"), ("R", "Right")):
    BJ.update({"hip" + sd: S_ + "UpLeg", "knee" + sd: S_ + "Leg", "ankle" + sd: S_ + "Foot",
               "ball" + sd: S_ + "ToeBase", "sh" + sd: S_ + "Arm", "el" + sd: S_ + "ForeArm", "wr" + sd: S_ + "Hand"})


def source_metrics(clip_cfg, meta, kind):
    b = parse_bvh(os.path.join(ROOT, clip_cfg["bvh"]))
    G, P = forward(b)
    idx = {n: i for i, n in enumerate(b["names"])}
    a, e = meta["source"]
    step = max(1, int(round(1 / b["dt"] / FPS)))
    fr = np.arange(a, e + (0 if kind == "cycle" else 1), step)
    k = meta.get("scale", 1.0)
    J = {kk: P[fr, idx[n]] * k for kk, n in BJ.items()}
    J = {kk: v - np.array([0, 0, min(J["ankleL"][:, 2].min(), J["ankleR"][:, 2].min())]) for kk, v in J.items()}
    J0 = {kk: P[:1, idx[n]] * k for kk, n in BJ.items()}  # 첫 프레임: 변환한 사람이 넣은 T 자세
    return metrics(J, kind, rest=metrics(J0, "idle"), wrap=False)  # 원본은 앞으로 나아가서 고리가 아니다


def flag(m, norms):
    bad = {}
    for key, (lo, hi) in norms.items():
        v = m.get(key)
        if v is not None and not (lo <= v <= hi):
            bad[key] = [v, [lo, hi]]
    return bad


res = {}
REST = rest_metrics()
res["rest"] = REST
for clip in cfg["motion"]["clips"]:
    name = clip["name"]
    kind = clip.get("kind", "cycle")
    meta = info["motion"][name]
    mm = model_metrics(name, kind, REST)
    sm = source_metrics(clip, meta, kind)
    norms = NORMS.get(name, NORMS.get("walk" if kind == "cycle" else "idle"))
    res[name] = dict(model=mm, source=sm, out_of_range=flag(mm, norms), source_out_of_range=flag(sm, norms))
    print(f"== {name}")
    keys = [k for k in mm if k != "collide"]
    for kk in keys:
        lo_hi = norms.get(kk)
        mark = " *" if kk in res[name]["out_of_range"] else ""
        print(f"  {kk:22s} 모델 {str(mm[kk]):>8s}  모션캡처 {str(sm.get(kk, '')):>8s}  범위 {str(lo_hi or ''):>12s}{mark}")
    if "collide" in mm:
        print("  파고듦(삼각형 쌍의 최대 수 / 프레임 비율 %):",
              {k: (v["pairs_max"], v["frames_pct"]) for k, v in mm["collide"].items()})
json.dump(res, open(os.path.join(OUT, "motion-eval.json"), "w"), indent=1, ensure_ascii=False)
