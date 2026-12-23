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
import gait_metrics  # noqa: E402
from bvh import forward, parse_bvh  # noqa: E402
from gait_metrics import metrics  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
NAME = cfg["name"]
info = json.load(open(os.path.join(OUT, "analysis.json")))
bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))
rig = bpy.data.objects["rig"]
body = bpy.data.objects[NAME]
FPS = gait_metrics.FPS = cfg["motion"].get("fps", 30)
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
