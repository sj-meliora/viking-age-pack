"""모션 캡처(BVH)를 뼈대에 옮겨서 동작을 만든다. (3단계: 모션)

실행: python3 pipeline/humanoid/motion.py pipeline/characters/hero.json <출력 폴더> body

rig.py가 뼈대를 넣은 <출력 폴더>/<이름>.blend를 읽어서, 설정의 motion.clips에 적은 동작마다 Action을 만들어
같은 파일에 저장한다. 모션 캡처는 사람이 실제로 움직인 기록이라서 관절의 움직임과 무게의 이동, 팔의 흔들림,
발이 땅을 디디는 순서가 사람의 것 그대로다. 이 스크립트가 하는 일은 그 움직임을 이 인물의 몸에 맞추는 것이다.

1. 옮기기: 모션 캡처의 뼈마다, T 자세에서 지금 자세까지 세계에서 돈 만큼(delta)을 이 뼈대의 T 자세에 더한다.
   팔과 다리는 먼저 이 뼈대의 T 자세의 뼈를 모션 캡처의 T 자세의 방향으로 맞춘다. 그러면 팔다리의 방향은
   모션 캡처의 사람과 같아지고(정확한 발 디딤과 팔의 흔들림), 몸통과 목은 이 인물의 자세(그림의 자세)를 지킨다.
2. 크기: 골반의 이동은 다리의 길이의 비율로 줄이거나 늘인다. 발이 땅에 닿도록 높이를 맞춘다.
3. 반복: 걷기와 뛰기는 두 걸음(한 주기)을 잘라서 끝과 처음이 같도록 잇고, 앞으로 가는 이동을 빼서 제자리에서
   움직이게 한다(게임에서 이동은 코드가 한다). 이동의 빠르기는 결과에 적는다.
4. 모션 캡처에 없는 것: 손가락(CMU의 자료에는 손가락이 없다)은 해부학의 쉬는 손의 모양(검지에서 새끼로 갈수록
   더 굽는다)을 넣는다. 아래팔의 비틀림은 손목의 비틀림의 절반을 아래팔의 비틀림 뼈에 나눈다.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
MC = cfg["motion"]
FPS = MC.get("fps", 30)
PLANT = MC.get("plant", {})
NAME = cfg["name"]
info = json.load(open(os.path.join(OUT, "analysis.json")))
blend = os.path.join(OUT, NAME + ".blend")
bpy.ops.wm.open_mainfile(filepath=blend)
rig = bpy.data.objects["rig"]
arm = rig.data
H = cfg["height"]


# ---------------------------------------------------------------- BVH
from bvh import CM, axis_rot, forward, parse_bvh  # noqa: E402,F401


# ---------------------------------------------------------------- 뼈대
BL = {b.name: b for b in arm.bones}
ORDER = [b.name for b in arm.bones]  # 부모가 자식보다 앞에 온다
PAR = {b.name: (b.parent.name if b.parent else None) for b in arm.bones}
RR = {n: np.array(b.matrix_local.to_3x3()) for n, b in BL.items()}   # 쉬는 자세의 회전 (뼈대의 좌표)
HR = {n: np.array(b.head_local) for n, b in BL.items()}               # 쉬는 자세의 머리
TR = {n: np.array(b.tail_local) for n, b in BL.items()}
TP = {n: np.array(m)[:3, :3] for n, m in json.loads(rig["t_pose"]).items()}  # T 자세의 회전
TPH = {n: np.array(m)[:3, 3] for n, m in json.loads(rig["t_pose"]).items()}
LEN = {n: b.length for n, b in BL.items()}

# 이 뼈대의 뼈 ← 모션 캡처의 관절, 방향을 맞출 때 쓰는 모션 캡처의 다음 관절, 방향을 맞추는 정도
MAP = {"hips": ("Hips", None, 0.0), "spine": ("LowerBack", "Spine", 0.0), "chest": ("Spine", "Spine1", 0.0),
       "upper_chest": ("Spine1", "Neck", 0.0), "neck": ("Neck1", "Head", 0.0), "head": ("Head", None, 0.0)}
for sd, S_ in (("L", "Left"), ("R", "Right")):
    MAP.update({"shoulder." + sd: (S_ + "Shoulder", S_ + "Arm", 0.0),
                "upper_arm." + sd: (S_ + "Arm", S_ + "ForeArm", 1.0),
                "forearm." + sd: (S_ + "ForeArm", S_ + "Hand", 1.0),
                "hand." + sd: (S_ + "Hand", None, 0.0),
                "thigh." + sd: (S_ + "UpLeg", S_ + "Leg", 1.0),
                "shin." + sd: (S_ + "Leg", S_ + "Foot", 1.0),
                "foot." + sd: (S_ + "Foot", S_ + "ToeBase", 1.0),
                "toe." + sd: (S_ + "ToeBase", None, 0.0)})
for k, v in MC.get("align", {}).items():  # 설정으로 방향을 맞추는 정도를 바꿀 수 있다.
    MAP[k] = (MAP[k][0], MAP[k][1], float(v))


def rot_between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3)
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * (1 / (1 + c))


def mat_to_quats(M):
    return np.array([Matrix(m.tolist()).to_quaternion()[:] for m in M])


def quats_to_mats(Q):
    return np.array([np.array(Quaternion(q).to_matrix()) for q in Q])


def axis_angle_mat(axis, ang):
    return np.array(Matrix.Rotation(ang, 3, Vector(axis)))


# 쉬는 손의 모양: 손허리손가락관절, 몸쪽과 먼쪽의 손가락뼈사이관절을 더 굽히는 각도(도). 모델의 손가락은 이미
# 조금 굽어 있다. 검지에서 새끼손가락으로 갈수록 더 굽는 것이 사람의 쉬는 손이다.
HANDS = {"relaxed": {"thumb": (4, 8, 8), "index": (6, 8, 2), "middle": (10, 12, 4), "ring": (14, 15, 6),
                     "pinky": (18, 18, 8)},
         "loose_fist": {"thumb": (14, 22, 18), "index": (34, 42, 18), "middle": (40, 48, 20), "ring": (46, 50, 22),
                        "pinky": (52, 52, 24)}}


# ---------------------------------------------------------------- 옮기기
def retarget(clip):
    b = parse_bvh(os.path.join(ROOT, clip["bvh"]))
    G, P = forward(b)
    G0, P0 = G[0].copy(), P[0].copy()  # 모션 캡처의 T 자세. 방향을 돌리기 전의 것을 기준으로 둔다.
    idx = {n: i for i, n in enumerate(b["names"])}
    src_fps = 1.0 / b["dt"]
    # 다리의 길이의 비율: 이 뼈대의 엉덩관절에서 발목까지 / 모션 캡처의 같은 거리
    leg_t = np.linalg.norm(TPH["shin.L"] - TPH["thigh.L"]) + np.linalg.norm(TPH["foot.L"] - TPH["shin.L"])
    T0 = P[0]
    leg_s = np.linalg.norm(T0[idx["LeftLeg"]] - T0[idx["LeftUpLeg"]]) + np.linalg.norm(T0[idx["LeftFoot"]] - T0[idx["LeftLeg"]])
    k = leg_t / leg_s

    # 고를 구간 (모션 캡처의 프레임). 0번 프레임은 변환한 사람이 넣은 T 자세다.
    a, e = clip.get("frames", [1, len(G) - 1])
    if clip.get("kind") == "cycle" and "frames" not in clip:
        a, e = find_cycle(G, P, idx, src_fps, clip)
    elif clip.get("kind") == "idle" and "frames" not in clip:
        a, e = find_idle(G, P, idx, src_fps, clip)
    print(f"{clip['name']}: 모션 캡처의 프레임 {a}~{e} ({(e - a) / src_fps:.2f}초)")
    # 방향: 걷기와 뛰기는 나아가는 방향을, 서 있기는 골반이 보는 방향을 -Y(인물의 앞)로 돌린다.
    hip = idx["Hips"]
    if clip.get("kind") == "cycle":
        d = P[e, hip] - P[a, hip]
    else:
        fw = np.einsum("nab,b->na", G[a:e + 1, hip] @ G0[hip].T, np.array([0, -1.0, 0]))
        d = fw.mean(0)
    d[2] = 0
    ang = math.atan2(d[0], -d[1])  # -Y에서 d까지의 각도
    Rz = axis_angle_mat((0, 0, 1), -ang)
    G = Rz @ G
    P = P @ Rz.T

    # 30 fps로 고른 구간을 다시 나눈다. 끝 프레임이 정확히 구간의 끝에 오도록 빠르기를 아주 조금 맞춘다.
    # time_scale: 구간을 이 배만큼 느리게 돌린다(걸음의 빠르기가 같은 비율로 줄고, 앞으로 가는 빠르기도 줄어든다).
    n = max(2, int(round((e - a) / src_fps * FPS * clip.get("time_scale", 1.0))) + 1)
    if clip.get("kind") == "cycle" and clip.get("symmetry") and (n - 1) % 2:
        # 좌우를 맞출 때(symmetrize_cycle) 반 주기를 프레임에 딱 맞추려고 한 바퀴의 프레임 수를 짝수로 한다.
        n += 1
    tt = np.linspace(a, e, n)
    i0 = np.floor(tt).astype(int)
    i1 = np.minimum(i0 + 1, len(G) - 1)
    f = (tt - i0)[:, None]

    def resample_rot(Gj):
        q0, q1 = mat_to_quats(Gj[i0]), mat_to_quats(Gj[i1])
        q1 *= np.sign((q0 * q1).sum(1, keepdims=True) + 1e-12)
        q = q0 * (1 - f) + q1 * f
        q /= np.linalg.norm(q, axis=1, keepdims=True)
        return quats_to_mats(q)

    # 이 뼈대의 뼈마다 세계(뼈대 좌표)의 회전을 구한다.
    WP = {}
    for bn in ORDER:
        if bn in MAP:
            sj, sc, al = MAP[bn]
            j = idx[sj]
            D = resample_rot(G[:, j]) @ G0[j].T
            C = np.eye(3)
            if sc and al > 0:
                src_dir = P0[idx[sc]] - P0[j]  # 모션 캡처의 T 자세에서의 마디의 방향
                full = rot_between(TP[bn][:, 1], src_dir)
                C = full if al >= 1 else slerp_mat(np.eye(3), full, al)
            WP[bn] = D @ C @ TP[bn]
        else:
            p = PAR[bn]
            # 모션 캡처에 없는 뼈는 부모를 따라간다 (쉬는 자세의 상대 회전을 지킨다).
            WP[bn] = WP[p] @ (RR[p].T @ RR[bn]) if p else np.broadcast_to(RR[bn], (n, 3, 3)).copy()

    # 발과 발가락: 모션 캡처의 사람이 발바닥 전체로 디딘 순간(발목이 가장 낮은 프레임)에 이 인물의 발이 땅에
    # 평평하게 놓이도록 기준을 잡는다. T 자세끼리 맞추면 두 사람의 발목의 높이가 달라서(발등의 기울기가 그 사람은
    # 12도, 이 인물은 18도) 디딘 발의 발볼이 2 cm쯤 뜬다. 서 있기도 같아서, 맞추지 않으면 발끝이 2~4 cm 들린 채로
    # 발꿈치로 서고 발 전체가 땅에서 1 cm 뜬다.
    # 디딘 발의 발끝 각도(clip의 foot_toe_out, 도, 바깥이 +): 주면 그 순간의 발을 발꿈치에서 발끝으로 가는 선이
    # 이 각도가 되게 놓는다(디딘 동안의 평균은 발을 묶기 전에 aim_toes가 다시 맞춘다). 그 순간에 대한 모션 캡처의
    # 발의 움직임은 그대로 둔다. 주지 않으면 쉬는 자세의 발에 모션 캡처의 사람이 발을 돌린 각도를 더한다. 쉬는 자세의 발은 사진의 발보다 덜 벌렸고(body.foot_toe_out),
    # 서 있기의 모션 캡처의 사람은 발을 15~17도 벌리고 서서, 더하면 40도 넘게 벌어진다. (Claude가 정한 결정)
    if clip.get("kind") in ("cycle", "idle"):
        for sd, S_ in (("L", "Left"), ("R", "Right")):
            # 발바닥 전체로 선 순간: 발목과 발볼의 관절이 함께 가장 낮은 프레임.
            zf = sum(P[i0, idx[S_ + j], 2] * (1 - f[:, 0]) + P[i1, idx[S_ + j], 2] * f[:, 0]
                     - P[a:e + 1, idx[S_ + j], 2].min() for j in ("Foot", "ToeBase"))
            ts = int(np.argmin(zf))
            tgt = clip.get("foot_toe_out")
            if tgt is not None:
                sg = 1 if sd == "L" else -1
                ft_ = info["joints"]["feet"][sd]
                hv = np.array(ft_["toe"]) - np.array(ft_["heel"])
                rest_out = math.degrees(math.atan2(sg * hv[0], -hv[1]))
            for bn, sj in (("foot." + sd, S_ + "Foot"), ("toe." + sd, S_ + "ToeBase")):
                D = resample_rot(G[:, idx[sj]]) @ G0[idx[sj]].T
                if tgt is None:
                    fdir = D[ts] @ TP[bn][:, 1]
                    tdir = TP[bn][:, 1]
                    yaw = math.atan2(fdir[0], -fdir[1]) - math.atan2(tdir[0], -tdir[1])
                else:
                    yaw = math.radians(sg * (tgt - rest_out))
                C = D[ts].T @ axis_angle_mat((0, 0, 1), yaw)
                WP[bn] = D @ C @ TP[bn]

    # 아래팔의 비틀림: 손이 아래팔에 대해 팔의 축으로 돈 각도의 절반을 비틀림 뼈에 준다.
    for sd in "LR":
        fa, ft, hd = "forearm." + sd, "forearm_twist." + sd, "hand." + sd
        no_tw = WP[fa] @ (RR[fa].T @ RR[ft])
        Rw = WP[hd] @ np.swapaxes(no_tw @ (RR[ft].T @ RR[hd]), 1, 2)
        ax = WP[fa][:, :, 1]
        tw = np.zeros(n)
        for i in range(n):
            q = Matrix(Rw[i].tolist()).to_quaternion()
            v = np.array(q[1:])
            proj = (v @ ax[i]) * ax[i]
            tq = Quaternion((q[0], *proj))
            tq.normalize()
            ang_ = 2 * math.atan2(np.linalg.norm(proj) * np.sign(v @ ax[i]), q[0])
            tw[i] = (ang_ + math.pi) % (2 * math.pi) - math.pi
        WP[ft] = np.array([axis_angle_mat(ax[i], MC.get("twist_share", 0.5) * tw[i]) for i in range(n)]) @ no_tw

    # 손가락: 쉬는 손의 모양. 손가락뼈는 부모를 따라가고, 굽히는 축(뼈의 X축)으로 더 굽힌다.
    curl = MC.get("hands", HANDS)[clip.get("hand", "relaxed")]
    for sd in "LR":
        for fname, angs in curl.items():
            for kk in range(3):
                bn = f"{fname}.0{kk + 1}.{sd}"
                p = PAR[bn]
                base = WP[p] @ (RR[p].T @ RR[bn])
                WP[bn] = base @ axis_angle_mat((1, 0, 0), math.radians(angs[kk]))
                # 자식은 아래에서 다시 계산하므로 여기서 순서대로 덮어쓴다.

    # 몸통 축의 평균 방향: 걷기와 뛰기에서는 골반에서 머리까지의 뼈가 평균적으로 나아가는 방향을 보게 한다.
    # 모션 캡처의 사람은 걸으면서 옆을 보기도 한다(35_01은 머리가 평균 11도 옆을 본다). 흔들림은 그대로 둔다.
    for bn in clip.get("face_forward", ["hips", "spine", "chest", "upper_chest", "neck", "head"]
                       if clip.get("kind") == "cycle" else []):
        fz = WP[bn][:, :, 2]  # 몸통 축의 뼈는 Z축이 몸의 앞을 본다 (rig.py)
        yaw = math.atan2(fz[:, 0].mean(), -fz[:, 1].mean())
        WP[bn] = axis_angle_mat((0, 0, 1), -yaw) @ WP[bn]

    # 고개의 평균 방향: 서 있기에서 모션 캡처의 사람은 고른 구간 내내 고개를 옆으로 50도쯤 돌리고 있다.
    # 게임에서 되풀이되는 서 있기는 앞을 보는 것이 자연스러우므로, 가슴에 대한 머리의 평균 회전을 쉬는 자세로
    # 되돌린다(head_center: 되돌리는 비율). 작은 움직임은 그대로 둔다. 목과 머리가 절반씩 나누어 돈다.
    hc = clip.get("head_center", 0.0)
    if hc > 0:
        def chain_below(root):
            out = []
            for bn in ORDER:
                p = bn
                while p is not None and p != root:
                    p = PAR[p]
                if p == root:
                    out.append(bn)
            return out

        def mean_rot(Ms):
            U, _, Vt = np.linalg.svd(Ms.mean(0))
            R = U @ Vt
            return R if np.linalg.det(R) > 0 else U @ np.diag([1, 1, -1]) @ Vt

        top = PAR["neck"]
        for bn_c, share in (("neck", 0.5), ("head", 1.0)):
            rest = RR[top].T @ RR["head"]
            dev = rest.T @ (np.swapaxes(WP[top], 1, 2) @ WP["head"])  # 머리의 좌표로 본 어긋남
            C_head = mean_rot(dev).T  # 평균의 어긋남을 되돌리는 회전 (머리의 좌표)
            q = Matrix(C_head.tolist()).to_quaternion()
            C_head = np.array(Quaternion().slerp(q, hc * share).to_matrix())
            Cw = RR["head"] @ C_head @ RR["head"].T  # 쉬는 자세의 세계 좌표
            Cb = RR[bn_c].T @ Cw @ RR[bn_c]  # 이 뼈의 좌표
            delta = WP[bn_c] @ Cb @ np.swapaxes(WP[bn_c], 1, 2)
            for d in chain_below(bn_c):
                WP[d] = delta @ WP[d]
        dev = (RR[top].T @ RR["head"]).T @ (np.swapaxes(WP[top], 1, 2) @ WP["head"])
        ang_ = np.degrees(np.arccos(np.clip((np.trace(mean_rot(dev)) - 1) / 2, -1, 1)))
        print(f"  고개의 평균 방향을 쉬는 자세로 되돌림: 남은 어긋남 {ang_:.1f}도")

    # 골반의 자리: 모션 캡처의 골반의 이동을 다리의 비율(k)로 줄인다.
    Ph = P[:, hip]
    ph = (Ph[i0] * (1 - f) + Ph[i1] * f) * k
    ph = ph - ph[0] * np.array([1, 1, 0])  # 가로의 출발점을 0으로
    travel = ph[-1] - ph[0]
    if clip.get("kind") in ("cycle", "idle") and clip.get("in_place", True):
        s = np.linspace(0, 1, n)[:, None]
        drift = np.outer(s[:, 0], travel)
        drift[:, 2] = 0 if clip.get("kind") == "cycle" else drift[:, 2]
        ph = ph - drift
    speed = float(np.linalg.norm(travel[:2]) / ((n - 1) / FPS)) if clip.get("kind") == "cycle" else 0.0
    # 높이: 발이 땅에 닿도록 맞춘다 (아래의 ground).
    hips_pos = ph.copy()

    # 고리를 잇기: 끝 프레임의 자세가 처음과 같도록, 어긋난 만큼을 구간 전체에 고르게 나눈다.
    if clip.get("kind") in ("cycle", "idle"):
        s = np.linspace(0, 1, n)
        for bn in ORDER:
            err = WP[bn][-1] @ WP[bn][0].T
            q = Matrix(err.tolist()).to_quaternion()
            for i in range(n):
                corr = Quaternion().slerp(q.inverted(), s[i]).to_matrix()
                WP[bn][i] = np.array(corr) @ WP[bn][i]
        hips_pos -= np.outer(s, hips_pos[-1] - hips_pos[0]) * np.array([1, 1, 1])
    # 가로의 자리: 고리 전체의 평균이 쉬는 자세의 골반의 자리에 오게 한다.
    hips_pos[:, :2] += HR["hips"][:2] - hips_pos[:, :2].mean(0)

    # 땅: 발꿈치, 발볼, 발끝의 바닥이 쉬는 자세에서 땅(z=0)에 있다. 프레임마다 가장 낮은 점을 구해서
    # 디딘 발이 땅에 닿도록 골반의 높이를 한꺼번에 옮긴다.
    heads = fk(WP, hips_pos)
    low = np.full(n, np.inf)
    for sd in "LR":
        ft = J_FEET[sd]
        for bn, pt in (("foot." + sd, ft["heel"]), ("foot." + sd, ft["ball"]), ("toe." + sd, ft["tip"])):
            loc = heads[bn] + np.einsum("nab,b->na", WP[bn] @ RR[bn].T, pt - HR[bn])
            low = np.minimum(low, loc[:, 2])
    # ground_offset(m): 골반을 더 내린다. 한쪽 발이 디딘 동안 떠 있으면 발 고정이 그 다리를 끌어내려서 다리가 다
    # 펴지므로, 골반을 내려서 반대쪽 발을 밀어 올리는(무릎을 더 굽히는) 쪽으로 고침을 나눈다.
    lift = -np.percentile(low, clip.get("ground_percentile", 50)) - clip.get("ground_offset", 0.0)
    hips_pos[:, 2] += lift
    print(f"  골반의 높이를 {1000 * lift:+.0f} mm 옮겨서 발을 땅에 맞춤. 앞으로 가는 빠르기 {speed:.2f} m/s")
    heads = fk(WP, hips_pos)
    # 디딤: 모션 캡처의 사람의 발목이나 발볼의 관절이 가장 낮은 높이에서 3 cm 안에 있고, 그 관절이 땅 위에서
    # 거의 멈춰 있는 프레임. 실제 사람의 기록이라서, 마디의 길이가 다른 이 인물의 발보다 믿을 만하다.
    contact = {}
    for sd, S_ in (("L", "Left"), ("R", "Right")):
        on = np.zeros(n, bool)
        for jn in ("Foot", "ToeBase"):
            pj = P[:, idx[S_ + jn]] * k
            pz = pj[i0, 2] * (1 - f[:, 0]) + pj[i1, 2] * f[:, 0]
            v = np.linalg.norm(np.gradient(pj[:, :2], axis=0), axis=1) * src_fps
            vv = v[i0] * (1 - f[:, 0]) + v[i1] * f[:, 0]
            # contact: 동작마다 디딤을 가르는 높이(m)와 빠르기(m/s)를 바꿀 수 있다.
            cc = clip.get("contact", {})
            on |= (pz < pj[a:e + 1, 2].min() + cc.get("height", MC.get("contact_height", 0.03))) \
                & (vv < cc.get("speed", MC.get("contact_speed", 0.6)))
        contact[sd] = on
    return WP, hips_pos, heads, dict(speed=round(speed, 3), frames=n, source=[int(a), int(e)], scale=round(k, 4),
                                     contact={sd: on.tolist() for sd, on in contact.items()})


def sole_points(WP, heads, sd):
    """발바닥의 세 점(발꿈치, 발볼, 발끝)의 자리 (n, 3, 3). 발은 땅을 디딜 때 발꿈치로 닿고, 발바닥 전체로 서고,
    발볼과 발끝으로 굴러서 뗀다."""
    ft = J_FEET[sd]
    out = []
    for bn, pt in (("foot." + sd, ft["heel"]), ("foot." + sd, ft["ball"]), ("toe." + sd, ft["tip"])):
        out.append(heads[bn] + np.einsum("nab,b->na", WP[bn] @ RR[bn].T, pt - HR[bn]))
    return np.stack(out, 1)


def _pitch(v):
    """방향의 아래로 향한 각도(도)."""
    return np.degrees(np.arctan2(-v[..., 2], np.linalg.norm(v[..., :2], axis=-1)))


def level_toes(WP, contact, cfg, m):
    """발가락(과 발)의 기울기를 맞춘다. 발을 평평하게 디딘 동안 발가락은 땅에 붙어 있어서, 발가락뼈의 기울기가 쉬는
    자세와 같아야 한다. 모션 캡처의 발가락은 표지를 붙인 자리에 따라 일정한 각도로 어긋난다. 주인공의 걷기와 뛰기(같은
    사람의 기록)에서 왼발의 발가락이 오른발보다 10도쯤 더 아래를 향해서, 디딘 동안 발끝만 땅에 닿고 발볼과 발꿈치가
    떴다(걷기의 왼발은 발꿈치가 3~5 cm 떴다). 디딘 프레임 가운데 발의 기울기가 쉬는 자세에서 window(도) 안인
    프레임에서 발가락이 쉬는 자세에서 벗어난 각도의 중앙값을 구하고, 모든 프레임의 발가락을 발의 가로축으로 그만큼
    되돌린다. 관절에 일정한 각도를 더하는 것이라서 움직임의 모양은 그대로다. max(도)를 넘게 돌리지 않는다.
    foot(도)가 있으면 발도 같은 방법으로 맞춘다(발목의 가로축, foot을 넘게 돌리지 않는다): 걷기의 왼발은 발바닥이
    평평해야 할 동안에도 발이 쉬는 자세보다 5~11도 더 아래를 향해서 발꿈치가 들렸다."""

    def turn(bn, axes, off, i0):
        # 축으로 off(도)만큼 돌려서 뼈가 off만큼 덜 아래를 향하게 한다. 어느 쪽으로 돌릴지 한 프레임으로 정한다.
        want = _pitch(WP[bn][i0][:, 1]) - off
        p_plus = _pitch(axis_angle_mat(axes[i0], np.radians(off)) @ WP[bn][i0][:, 1])
        p_minus = _pitch(axis_angle_mat(axes[i0], -np.radians(off)) @ WP[bn][i0][:, 1])
        sgn = 1.0 if abs(p_plus - want) <= abs(p_minus - want) else -1.0
        for i in range(len(WP[bn])):
            WP[bn][i] = axis_angle_mat(axes[i], sgn * np.radians(off)) @ WP[bn][i]

    for sd in "LR":
        fn_, tn = "foot." + sd, "toe." + sd
        st = np.array(contact[sd][:m], bool)
        rf = _pitch(WP[fn_][:m, :, 1]) - _pitch(RR[fn_][:, 1])
        sel = st & (np.abs(rf) < cfg.get("window", 12))
        if sel.sum() < 3:
            continue
        i0 = int(np.nonzero(sel)[0][0])
        msg = []
        if cfg.get("foot"):
            off = float(np.clip(np.median(rf[sel]), -cfg["foot"], cfg["foot"]))
            if abs(off) >= 0.5:
                # 발가락도 함께 돌려서 발가락의 관절의 각도는 그대로 둔다.
                axes = WP[fn_][:, :, 0].copy()
                turn(fn_, axes, off, i0)
                turn(tn, axes, off, i0)
                rf2 = _pitch(WP[fn_][:m, :, 1]) - _pitch(RR[fn_][:, 1])
                msg.append(f"발 {off:+.1f}도 → {np.median(rf2[sel]):+.1f}도")
        rt = _pitch(WP[tn][:m, :, 1]) - _pitch(RR[tn][:, 1])
        lim = cfg.get("max", 15)
        off = float(np.clip(np.median(rt[sel]), -lim, lim))
        if abs(off) >= 0.5:
            turn(tn, WP[fn_][:, :, 0].copy(), off, i0)
            rt2 = _pitch(WP[tn][:m, :, 1]) - _pitch(RR[tn][:, 1])
            msg.append(f"발가락 {off:+.1f}도 → {np.median(rt2[sel]):+.1f}도")
        if msg:
            print(f"  {sd} 평평하게 디딘 동안 쉬는 자세에서 벗어난 기울기를 맞춤: " + ", ".join(msg))


def breathe(WP, hips_pos, cfg, cyclic):
    """숨쉬기. 모션 캡처의 몸통은 표지가 붙은 골반과 가슴의 큰 움직임만 옮겨서, 서 있는 동안 가슴이 숨에 따라
    오르내리지 않았다. 조용히 숨을 들이쉴 때 사람은 등뼈가 조금 펴지고(가슴이 들린다) 빗장뼈와 어깨가 조금
    올라간다. 가슴(chest)과 윗가슴(upper_chest)을 뒤로 펴고 빗장뼈(shoulder)를 올린다. 목과 머리, 팔은 세계에서의
    방향을 그대로 두어서, 시선과 늘어진 팔은 흔들리지 않고 자리만 함께 오르내린다. 들숨이 한 숨의 inhale(비율)이고
    날숨이 나머지다(사람은 날숨이 더 길다). 고리 동작에서는 cycles 번의 숨이 고리에 꼭 맞게 들어간다."""
    n = len(hips_pos)
    m = n - 1 if cyclic else n
    ph = (np.arange(n) / m * cfg.get("cycles", 1)) % 1.0
    a = cfg.get("inhale", 0.4)
    s = np.where(ph < a, 0.5 - 0.5 * np.cos(np.pi * ph / a), 0.5 + 0.5 * np.cos(np.pi * (ph - a) / (1 - a)))
    if cyclic:
        s[-1] = s[0]
    before = fk(WP, hips_pos)

    def turn(bn, axes, deg, test):
        # 각 프레임을 축으로 deg*s만큼 돌린다. 어느 쪽으로 돌릴지는 test(돌린 뼈의 방향)가 커지는 쪽으로 한 프레임에서 정한다.
        d0 = WP[bn][0][:, 1]
        sgn = 1.0 if test(axis_angle_mat(axes[0], np.radians(deg)) @ d0) >= test(axis_angle_mat(axes[0], -np.radians(deg)) @ d0) else -1.0
        for i in range(n):
            WP[bn][i] = axis_angle_mat(axes[i], sgn * np.radians(deg * s[i])) @ WP[bn][i]

    # 등뼈를 편다: 위로 갈수록 펴는 각도가 쌓인다. 뼈의 끝이 뒤(+Y)로 가는 쪽이 펴는 쪽이다.
    cum = 0.0
    for bn in ("chest", "upper_chest"):
        cum += cfg.get(bn, 0.0)
        if cum:
            turn(bn, WP[bn][:, :, 0].copy(), cum, lambda v: v[1])
    for sd in "LR":
        bn = "shoulder." + sd
        if cfg.get("shoulder") and bn in WP:
            d = WP[bn][:, :, 1]
            ax = np.cross(d, np.array([0.0, 0.0, 1.0]))
            ax /= np.linalg.norm(ax, axis=1, keepdims=True)
            turn(bn, ax, cfg["shoulder"], lambda v: v[2])
    after = fk(WP, hips_pos)
    mv = {bn: round(1000 * float(np.linalg.norm(after[bn] - before[bn], axis=1).max()), 1)
          for bn in ("neck", "upper_arm.L", "upper_arm.R", "head") if bn in after}
    print(f"  숨쉬기: 숨 {cfg.get('cycles', 1)}번, 가장 크게 움직인 자리(mm) {mv}")
    return dict(cycles=cfg.get("cycles", 1), max_move_mm=mv)


def heel_rise(WP, heads, target, E, ons, L1, L2, cfg, cyclic, m):
    """디딤의 끝에서 발꿈치를 든다 (Claude가 정한 결정).

    발끝으로 차고 나가는 동안 발볼과 발끝을 땅에 묶으면, 모션 캡처에서 조금 떠 있던 발끝이 땅으로 내려오면서
    발목이 골반에서 다리의 길이보다 멀어진다. 그러면 IK가 다리를 끝까지 펴고(무릎 5도)도 닿지 못하고, 발을 떼는
    순간 무릎이 한 프레임에 25도씩 다시 굽었다(걷기의 무릎의 가속도가 원본의 1.4배). 사람은 이때 발꿈치를 들어서
    다리의 길이를 맞춘다. 발목이 골반보다 뒤에 있고 다리가 reach(다리 길이의 비율)보다 멀면, 발을 발볼의 관절을
    축으로 돌려서 발목을 그만큼 올린다. 발가락은 세계의 방향을 그대로 두어 땅에 붙어 있다. 돌린 각도는 앞뒤의
    프레임으로 번지게 고르게 해서 발을 떼는 순간에 튀지 않게 한다."""
    from scipy.ndimage import gaussian_filter1d, maximum_filter1d
    n = len(target["L"])
    md = "wrap" if cyclic else "nearest"
    up = np.array([0.0, 0.0, 1.0])
    out = {}
    for sd in "LR":
        ft = "foot." + sd
        ball = heads["toe." + sd] + E[sd]
        hip = heads["thigh." + sd]
        lim = cfg.get("reach", 0.993) * (L1[sd] + L2[sd])
        on = np.r_[ons[sd], ons[sd][:1]] if cyclic else ons[sd]
        th = np.zeros(n)
        axes = np.zeros((n, 3))
        for i in range(n):
            f = ball[i] - target[sd][i]
            f[2] = 0.0
            f /= np.linalg.norm(f) + 1e-9
            ax = np.cross(up, f)  # 이 축으로 +만큼 돌리면 발볼 뒤의 발목이 올라간다
            axes[i] = ax / (np.linalg.norm(ax) + 1e-9)
            a0 = target[sd][i]
            if not on[i] or (a0 - hip[i]) @ f > 0 or np.linalg.norm(a0 - hip[i]) <= lim:
                continue

            def dist(t):
                return np.linalg.norm(ball[i] + axis_angle_mat(axes[i], t) @ (a0 - ball[i]) - hip[i])
            lo, hi = 0.0, math.radians(cfg.get("max", 35.0))
            if dist(hi) > lim:
                th[i] = hi
                continue
            for _ in range(24):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if dist(mid) > lim else (lo, mid)
            th[i] = hi
        t = th[:m]
        t = np.maximum(t, gaussian_filter1d(maximum_filter1d(t, 3, mode=md), cfg.get("smooth", 1.0), mode=md))
        th = np.r_[t, t[:1]] if cyclic else t
        for i in np.nonzero(th > 1e-4)[0]:
            R = axis_angle_mat(axes[i], th[i])
            target[sd][i] = ball[i] + R @ (target[sd][i] - ball[i])
            WP[ft][i] = R @ WP[ft][i]
        out[sd] = round(math.degrees(float(th.max())), 1)
    print(f"  디딤의 끝에서 발꿈치를 든 가장 큰 각도: {out}도")
    return out


def toe_out_flat(WP, hips_pos):
    """발바닥이 평평하게 땅에 닿은 프레임(발꿈치 2.5 cm, 발볼 3 cm 아래)에서 발꿈치에서 발끝으로 가는 선이 바깥으로
    벌어진 각도(도)의 평균과 그 프레임들. 평가(foot_angle_eval.py)와 같은 정의다."""
    heads = fk(WP, hips_pos)
    out = {}
    for sd, sg in (("L", 1), ("R", -1)):
        sp = sole_points(WP, heads, sd)
        flat = (sp[:, 0, 2] < 0.025) & (sp[:, 1, 2] < 0.03)
        # 발의 축: build.py가 적은 발꿈치에서 발끝으로 가는 선을 발뼈를 따라 옮긴다. 발끝의 점(sole_points의
        # 발끝)은 가장 앞의 발가락, 곧 엄지의 끝이어서 이 선보다 2도쯤 안쪽을 향한다.
        bn = "foot." + sd
        ft = info["joints"]["feet"][sd]
        d = np.einsum("nab,b->na", WP[bn] @ RR[bn].T, np.array(ft["toe"]) - np.array(ft["heel"]))
        a = np.degrees(np.arctan2(sg * d[:, 0], -d[:, 1]))
        out[sd] = (float(a[flat].mean()) if flat.any() else None, flat)
    return out


def aim_toes(WP, hips_pos, target):
    """디딘 발의 발끝 각도를 목표(도)에 맞춘다 (Claude가 정한 결정).

    retarget은 발바닥 전체로 선 한 순간의 발을 목표에 놓는다. 그런데 디딘 동안 발이 수직축으로 조금씩 돌고(걷기는
    7도에서 13도까지), 그 뒤의 좌우 맞춤(symmetrize_cycle)도 각도를 바꾼다. 그래서 발을 묶기 전에, 발바닥이 평평한
    프레임들의 평균이 목표가 되도록 발과 발가락을 모든 프레임에서 같은 각도만큼 발목을 중심으로 수직축으로 돌린다.
    같은 각도를 돌리므로 디딘 동안 발이 땅에서 미끄러지지 않고, 높이도 바뀌지 않는다."""
    res = {}
    for it in range(3):
        m = toe_out_flat(WP, hips_pos)
        done = True
        for sd, sg in (("L", 1), ("R", -1)):
            a, flat = m[sd]
            if a is None:
                continue
            res.setdefault(sd, {"before": round(a, 2)})
            res[sd]["after"] = round(a, 2)
            dlt = target - a
            if abs(dlt) < 0.05:
                continue
            done = False
            Rz = axis_angle_mat((0, 0, 1), math.radians(sg * dlt))
            for bn in ("foot." + sd, "toe." + sd):
                WP[bn] = Rz @ WP[bn]
        if done:
            break
    m = toe_out_flat(WP, hips_pos)
    for sd in res:
        res[sd]["after"] = round(m[sd][0], 2)
    print(f"  디딘 발의 발끝 각도를 {target}도로: " + ", ".join(f"{sd} {v['before']} → {v['after']}" for sd, v in res.items()))
    return res


def plant_feet(WP, hips_pos, speed, contact, cyclic=True):
    """디딘 발을 땅에 고정한다 (발을 고정하는 IK).

    다리의 방향은 모션 캡처와 같지만 마디의 길이는 이 인물의 것이라서, 디딘 발이 조금씩 미끄러지고 땅에 박히거나
    뜬다. 땅에 닿은 동안에는 닿은 점(발꿈치나 발볼)을 세계의 한 자리에 묶고, 발목이 그만큼 움직이도록 넓적다리와
    정강이를 다시 푼다(두 관절의 IK, 무릎이 향하는 면은 그대로). 발의 기울기는 모션 캡처의 것을 그대로 둔다.
    발이 떠 있는 동안의 고침은 앞뒤의 디딘 동안의 고침을 이어서 튀지 않게 한다.
    """
    n = len(hips_pos)
    m = n - 1 if cyclic else n  # 고리에서는 마지막 프레임이 첫 프레임과 같다
    travel = np.outer(np.arange(n) / FPS, np.array([0.0, -speed, 0.0]))
    if PLANT.get("toe_level"):
        level_toes(WP, contact, PLANT["toe_level"], m)
    heads = fk(WP, hips_pos)
    E = {}
    ONS = {}  # 발마다 늘린 디딤
    for sd in "LR":
        sp = sole_points(WP, heads, sd)
        z = sp[:, :, 2]
        piv = np.argmin(z, 1)
        pz = z.min(1)
        pw = sp[np.arange(n), piv] + travel  # 세계(이동을 되살린)에서의 닿은 점
        vel = np.zeros(n)
        vel[1:] = np.linalg.norm(np.diff(pw[:, :2], axis=0), axis=1) * FPS
        vel[0] = vel[1]
        on = np.array(contact[sd][:m], bool)
        # 짧은 끊김을 메우고 너무 짧은 닿음은 버린다.
        for _ in range(1):
            on = on | (np.roll(on, 1) & np.roll(on, -1))
            on = on & (np.roll(on, 1) | np.roll(on, -1))
        # 발끝으로 차고 나가는 동안: 모션 캡처의 디딤은 발목과 발볼의 관절로 정해서, 발볼이 들린 뒤 발끝만 땅에 남아
        # 미는 몇 프레임을 놓친다. 그동안 발끝이 앞뒤의 고침을 잇는 보간을 따라 땅 위에서 끌리므로, 디딤이 끝난
        # 뒤에도 발끝이 가장 낮고 땅에 가깝고 거의 멈춰 있으면 디딤을 늘린다.
        toe = PLANT.get("toe_off", {"height": 0.02, "speed": 1.0, "frames": 3})
        if toe:
            tipw = sp[:, 2] + travel
            tv = np.zeros(m)
            tv[1:] = np.linalg.norm(np.diff(tipw[:m, :2], axis=0), axis=1) * FPS
            # 고리에서는 마지막 프레임(n-1)이 다음 바퀴의 첫 프레임이다.
            tv[0] = np.linalg.norm(tipw[m, :2] - tipw[m - 1, :2]) * FPS if cyclic else tv[1]
            ends = [i for i in range(m) if on[i] and not on[(i + 1) % m] and (cyclic or i + 1 < m)]
            for i in ends:
                # relative: 높이를 땅이 아니라 디딤의 마지막 프레임의 가장 낮은 점에서 잰다. 모션 캡처의 발이 땅보다
                # 조금 떠서 디디면(주인공의 걷기의 오른발은 2~5 cm), 땅에서 재는 높이로는 발끝이 디딤의 끝보다 더
                # 내려와도 늘리지 못한다.
                ref = pz[i] if toe.get("relative") else 0.0
                for d in range(1, toe.get("frames", 3) + 1):
                    j = (i + d) % m
                    if not cyclic and i + d >= m:
                        break
                    if on[j] or piv[j] != 2 or pz[j] - ref > toe.get("height", 0.02) or tv[j] > toe.get("speed", 1.0):
                        break
                    on[j] = True
        ONS[sd] = on.copy()
        e = np.full((m, 3), np.nan)
        # 닿은 구간마다 시간 순서대로 묶는다: 처음 닿은 점을 그 자리(z=0)에 묶고, 닿는 점이 발꿈치에서 발볼로,
        # 발볼에서 발끝으로 바뀌면 그 순간에 고친 자리를 새로 묶는다. 구간의 평균에 묶으면 발꿈치와 발볼의 묶는
        # 자리가 발의 길이와 어긋나서, 닿는 점이 바뀌는 순간에 발이 튄다.
        segs = []
        start = int(np.argmin(on)) if (~on).any() else 0  # 고리를 끊을 자리: 떠 있는 프레임에서 시작
        cur = []
        for jj in range(m):
            i = (start + jj) % m
            if on[i]:
                cur.append(i)
            elif cur:
                segs.append(cur)
                cur = []
        if cur:
            segs.append(cur)
        lab = np.zeros(m, int)
        # 고리의 이음매를 넘는 구간에서는 시간을 이어서 센다. 프레임 번호로 세면 이음매에서 한 바퀴만큼 끊긴다.
        uw = (np.arange(m) - start) % m + start
        pu = sp[np.arange(m), piv[:m]] + np.outer(uw / FPS, np.array([0.0, -speed, 0.0]))
        # 발바닥의 세 점 각각의 자리 (이동을 되살린 것).
        pa = sp[:m] + np.outer(uw / FPS, np.array([0.0, -speed, 0.0]))[:, None, :]
        hyst = PLANT.get("pivot_hysteresis", 0.004)
        chosen = np.full(m, -1)
        for kk, seg in enumerate(segs, 1):
            lab[seg] = kk
            pv, lock = None, None
            for i in seg:
                if pv is None:
                    cand = piv[i]
                elif hyst > 0:
                    # 발바닥이 거의 평평하면 가장 낮은 점이 프레임마다 바뀐다. 바뀔 때마다 묶는 자리를 새로 잡으면 발이
                    # 조금씩 밀려나므로, 지금 묶은 점보다 앞쪽(발꿈치에서 발볼, 발볼에서 발끝)의 점이 hyst보다 더
                    # 낮아졌을 때만 바꾼다. 발은 디딘 동안 뒤로 구르지 않는다.
                    zi = z[i]
                    lower = [q for q in range(pv + 1, 3) if zi[q] < zi[pv] - hyst]
                    cand = min(lower, key=lambda q: zi[q]) if lower else pv
                else:
                    cand = piv[i]
                if cand != pv:
                    if pv is None:
                        lock = pa[i, cand].copy()
                    elif hyst > 0:
                        # 바뀌는 순간에도 앞의 점을 묶은 자리에 두고, 그때의 새 점의 자리를 새로 묶는다.
                        e_old = lock - pa[i, pv]
                        lock = pa[i, cand] + e_old
                    else:
                        # 닿는 점이 바뀐 순간: 새 점이 지금 고친 자리에 있도록 묶는다 (앞 프레임의 고침을 이어받는다).
                        lock = pa[i, cand] + e[prev_i]
                    lock[2] = 0.0
                    pv = cand
                e[i] = lock - pa[i, pv]
                chosen[i] = pv
                prev_i = i
            # 묶은 자리 전체를 가로로 옮겨서 고침의 평균이 0이 되게 한다. 발은 여전히 한 자리에 머물고, 다리가
            # 한쪽으로만 늘어나지 않는다.
            off = -e[seg, :2].mean(0)
            e[seg, :2] += off
        # 떠 있는 프레임: 앞뒤의 고침을 시간에 따라 잇는다.
        if os.environ.get("PLANT_DEBUG"):
            np.set_printoptions(precision=3, suppress=True, linewidth=200)
            print(sd, "on ", on.astype(int))
            print(sd, "piv", piv[:m])
            print(sd, "pz ", pz[:m])
            print(sd, "vel", vel[:m])
            print(sd, "lab", lab)
            print(sd, "pin", chosen)
        known = ~np.isnan(e[:, 0])
        if not known.any():
            E[sd] = np.zeros((n, 3))
            continue
        t_all = np.arange(m)
        tk = t_all[known]
        for c in range(3):
            if cyclic:
                e[:, c] = np.interp(t_all, np.r_[tk - m, tk, tk + m], np.r_[e[known, c], e[known, c], e[known, c]])
            else:
                e[:, c] = np.interp(t_all, tk, e[known, c])
        # 고친 양이 튀지 않도록 아주 조금 고르게 한다.
        from scipy.ndimage import uniform_filter1d
        e_pin = e.copy()
        e = uniform_filter1d(e, 3, axis=0, mode="wrap" if cyclic else "nearest")
        if PLANT.get("exact_pin", True):
            # 디딘 동안의 가로의 고침은 고르게 하지 않아서, 묶은 점이 땅 위에서 밀리지 않게 한다. 높이는 고르게 한
            # 것을 쓴다: 묶는 점이 바뀌는 순간에 새 점을 땅에 맞추면서 높이가 한 프레임에 1~2 cm 바뀌어, 고르게
            # 하지 않으면 넓적다리가 한 프레임에 튄다.
            e[known, :2] = e_pin[known, :2]
        if PLANT.get("pin_no_float"):
            # 디딘 동안 고르게 한 높이가 묶은 높이보다 높으면 묶은 점이 뜬다. 디딤이 끝날 무렵에 다음의 떠 있는
            # 프레임의 고침(대개 덜 내리는 쪽)과 고르게 되어, 주인공의 걷기에서 발끝이 디딤의 끝에서 두 번째 프레임에
            # 14 mm 떴다(이것을 켜면 9 mm). 디딘 동안은 둘 가운데 낮은 쪽을 쓴다. 땅에 박히는 만큼은 아래에서 발
            # 전체를 올린다. 디딤의 마지막 프레임은 떠 있는 발을 땅 위로 올리는 고침이 번져서 여전히 조금 뜬다.
            e[known, 2] = np.minimum(e[known, 2], e_pin[known, 2])
        E[sd] = np.vstack([e, e[:1]]) if cyclic else e
        # 땅에 박히지 않게: 다리의 IK는 발목의 자리만 옮기고 발의 방향은 그대로 두므로, 고친 뒤의 발바닥의 점은
        # 지금의 점에 고침(E)을 더한 자리다. 그 가운데 가장 낮은 점이 땅 아래로 가는 프레임(대개 발을 떼는
        # 순간의 발끝)은 발 전체를 그만큼 올린다. 위로만 옮기므로 디딘 점이 앞뒤로 미끄러지지 않는다.
        low_z = (sp[:, :, 2] + E[sd][:, None, 2]).min(1)
        need = np.full(n, 0.001)
        # 떠 있는 발이 땅을 스치지 않게: 디딘 동안의 고침(대개 발을 내리는 쪽)이 보간으로 앞뒤의 떠 있는 프레임에
        # 이어지면, 땅에 닿기 직전의 발꿈치가 빠르게 움직이면서 땅에 닿아 끌린다. 떠 있는 동안은 모션 캡처의 높이와
        # swing_clearance 가운데 낮은 쪽보다 내려가지 않게 한다.
        sw = ~(np.r_[on, on[:1]] if cyclic else on)
        need[sw] = np.maximum(0.001, np.minimum(pz[sw], PLANT.get("swing_clearance", 0.008)))
        lift = np.maximum(0.0, need - low_z)
        if lift.any():
            from scipy.ndimage import gaussian_filter1d, maximum_filter1d
            md = "wrap" if cyclic else "nearest"
            # 고리에서는 마지막 프레임(첫 프레임과 같다)을 빼고 고른 뒤 다시 붙인다. 넣은 채 고르면 같은 자세가 두 번
            # 들어가서 이음매의 두 프레임이 달라지고, 고리를 돌 때마다 다리가 튀었다(걷기의 왼다리, 넓적다리가 0.6도쯤).
            lm = lift[:m]
            lm = np.maximum(lm, gaussian_filter1d(maximum_filter1d(lm, 3, mode=md), 1.0, mode=md))
            lift = np.r_[lm, lm[:1]] if cyclic else lm
            E[sd][:, 2] += lift
    # 다리가 닿지 못하면 골반을 내린다.
    L1 = {sd: np.linalg.norm(HR["shin." + sd] - HR["thigh." + sd]) for sd in "LR"}
    L2 = {sd: np.linalg.norm(HR["foot." + sd] - HR["shin." + sd]) for sd in "LR"}
    drop = np.zeros(n)
    target = {sd: heads["foot." + sd] + E[sd] for sd in "LR"}  # 발목이 가야 할 자리 (골반을 내리기 전에 정한다)
    if PLANT.get("heel_rise"):
        heel_rise(WP, heads, target, E, ONS, L1, L2, PLANT["heel_rise"], cyclic, m)
    for sd in "LR":
        reach = np.linalg.norm(target[sd] - heads["thigh." + sd], axis=1)
        need = reach - PLANT.get("reach", 0.995) * (L1[sd] + L2[sd])
        # 디딘 발만 골반을 내려서 닿게 한다. 떠 있는 발은 다리를 펴는 데서 그친다. 한 번에 4 cm 넘게 내리지 않는다.
        st0 = ONS[sd] if PLANT.get("reach_toe_off") else np.array(contact[sd][:m], bool)
        land = PLANT.get("landing_frames", 0)
        if land:
            # 땅에 닿기 직전의 떠 있는 land 프레임에서도 골반을 내려서 발이 닿게 한다. 발을 사진에 맞춰 발꿈치가
            # 뒤로 간 뒤, 걷기에서 발등을 젖히고 내려앉는 두 프레임에 다리를 다 펴도 발목이 7 mm 모자라서,
            # 발꿈치가 땅 가까이 내려갔다가 8 mm 튀어 오른 뒤 다시 닿았다.
            st0 = st0.copy()
            starts = [i for i in range(m) if st0[i] and not st0[(i - 1) % m] and (cyclic or i > 0)]
            for s0 in starts:
                for k in range(1, land + 1):
                    j = s0 - k
                    if (j < 0 and not cyclic) or st0[j % m]:
                        break
                    st0[j % m] = True
        # reach_toe_off: 발끝으로 차고 나가며 늘린 디딤에서도 골반을 내린다. 뛰기의 두 발이 늘린 디딤에서 다리를 다
        # 펴고도 땅에 닿지 못했다(오른발은 발끝이 3.4 cm 떴다가 다음 프레임에 다시 내려왔다. 내리면 2.7 cm).
        st = np.r_[st0, [bool(st0[0])] if cyclic else []][:n]
        drop = np.maximum(drop, np.where(st, np.minimum(need, 0.04), 0.0))
    from scipy.ndimage import gaussian_filter1d
    dm = gaussian_filter1d(np.maximum(drop[:m], 0), 1.5, mode="wrap" if cyclic else "nearest")
    drop = np.r_[dm, dm[:1]] if cyclic else dm
    hips_pos = hips_pos.copy()
    hips_pos[:, 2] -= drop
    heads = fk(WP, hips_pos)
    for sd in "LR":
        th, sh = "thigh." + sd, "shin." + sd
        h = heads[th]
        a = target[sd]
        k0 = heads[sh]
        d = a - h
        dl = np.linalg.norm(d, axis=1)
        if os.environ.get("PLANT_DEBUG"):
            print(sd, "short(mm)", np.round(1000 * np.maximum(0, dl - 0.999 * (L1[sd] + L2[sd]))).astype(int))
            print(sd, "Ez(mm)", np.round(1000 * E[sd][:, 2]).astype(int))
        dl = np.minimum(dl, PLANT.get("ik_reach", 0.999) * (L1[sd] + L2[sd]))
        u = d / np.linalg.norm(d, axis=1, keepdims=True)
        a = h + u * dl[:, None]
        pole = (k0 - h) - ((k0 - h) * u).sum(1, keepdims=True) * u
        pole /= np.linalg.norm(pole, axis=1, keepdims=True) + 1e-9
        cosA = np.clip((L1[sd] ** 2 + dl ** 2 - L2[sd] ** 2) / (2 * L1[sd] * dl), -1, 1)
        kn = h + L1[sd] * (cosA[:, None] * u + np.sqrt(1 - cosA ** 2)[:, None] * pole)
        for i in range(n):
            WP[th][i] = rot_between(WP[th][i][:, 1], kn[i] - h[i]) @ WP[th][i]
            WP[sh][i] = rot_between(WP[sh][i][:, 1], a[i] - kn[i]) @ WP[sh][i]
    if os.environ.get("PLANT_DEBUG"):
        hd = fk(WP, hips_pos)
        for sd in "LR":
            spf = sole_points(WP, hd, sd)
            print(sd, "final sole z(mm) heel/ball/tip", np.round(1000 * spf[:12, :, 2]).astype(int).T.tolist())
    return WP, hips_pos


def slerp_mat(A_, B_, t):
    qa, qb = Matrix(A_.tolist()).to_quaternion(), Matrix(B_.tolist()).to_quaternion()
    return np.array(qa.slerp(qb, t).to_matrix())


def fk(WP, hips_pos):
    """뼈의 머리의 자리 (뼈대 좌표)."""
    heads = {}
    for bn in ORDER:
        p = PAR[bn]
        if bn == "hips":
            heads[bn] = hips_pos.copy()
        elif p is None:
            heads[bn] = np.broadcast_to(HR[bn], hips_pos.shape).copy()
        else:
            heads[bn] = heads[p] + np.einsum("nab,b->na", WP[p] @ RR[p].T, HR[bn] - HR[p])
    return heads


# 발의 바닥의 세 점 (쉬는 자세, 뼈대 좌표): 발꿈치, 발볼, 발끝. build.py가 적은 발의 자리에서 구한다.
J_FEET = {}
for sd in "LR":
    ft = info["joints"]["feet"][sd]
    heel = np.array(ft["heel"])
    # 쉬는 자세가 A 자세여도 다리는 바뀌지 않으므로 T 자세의 자리를 쓴다.
    J_FEET[sd] = dict(heel=heel + (np.array(ft["toe"]) - heel) * 0.05, ball=np.array([*HR["toe." + sd][:2], 0.0]),
                      tip=np.array([*TR["toe." + sd][:2], 0.0]))
    if PLANT.get("tip") == "mesh":
        # 발끝의 점을 발가락뼈의 끝이 아니라 메시의 발끝(발의 방향으로 가장 앞의 꼭짓점)에 둔다. 발가락뼈의 끝은
        # 메시의 발끝보다 1.5 cm쯤 뒤에 있어서, 발을 차고 나가며 발끝이 아래를 향하면 메시의 발끝이 이 점보다
        # 5 mm쯤 낮아져 땅을 스쳤다.
        body = next(o for o in bpy.data.objects if o.type == "MESH")
        gi = {body.vertex_groups[n].index for n in ("foot." + sd, "toe." + sd) if n in body.vertex_groups}
        co = np.array([body.matrix_world @ v.co for v in body.data.vertices
                       if any(g.group in gi and g.weight > 0.5 for g in v.groups)])
        dvec = (np.array(ft["toe"]) - heel)[:2]
        dvec = dvec / np.linalg.norm(dvec)
        front = co[np.argmax(co[:, :2] @ dvec)]
        J_FEET[sd]["tip"] = np.array([front[0], front[1], 0.0])


def mirror_name(bn):
    return bn[:-2] + (".R" if bn.endswith(".L") else ".L") if bn.endswith((".L", ".R")) else bn


def symmetrize_cycle(WP, hips_pos, contact, cfg):
    """고리 동작의 왼쪽과 오른쪽을 맞춘다 (Claude가 정한 결정).

    모션 캡처의 사람은 좌우가 조금씩 다르게 걷는다. 걷기(35_01)는 왼팔이 오른팔보다 평균 5도 뒤에서 흔들렸고,
    손목이 앞뒤로 움직이는 폭이 12% 달랐으며, 두 넓적다리가 반 주기(180도)가 아니라 163도 어긋나 있었다. 팔을
    두 배 가까이 키우면(amplify_arm_swing) 이 차이도 함께 커져서, 두 팔이 다른 박자와 폭으로 흔들려 보였다.
    한 바퀴(두 걸음)에서 오른쪽의 움직임은 반 주기 뒤의 왼쪽을 거울에 비춘 것과 같아야 한다. 그래서 뼈마다
    부모에 대한 회전을, 반 주기 뒤의 짝(왼쪽↔오른쪽, 가운데 뼈는 자기 자신)을 거울에 비춘 회전과 share만큼
    섞는다(0.5이면 좌우가 똑같다). 골반의 자리도 같게 섞는다. bones가 "upper"이면 골반 위의 몸통과 팔만 맞춘다."""
    n = len(hips_pos)
    m = n - 1
    h = m // 2
    share = cfg.get("share", 0.5)
    Sm = np.diag([-1.0, 1.0, 1.0])
    if cfg.get("bones", "all") == "upper":
        sel = set(descendants("spine")) | {"spine"}
    else:
        sel = set(ORDER)
    D = {bn: WP[bn] @ RR[bn].T for bn in ORDER}  # 쉬는 자세에서 돈 회전 (뼈대 좌표)
    LOC = {bn: (np.swapaxes(D[PAR[bn]], 1, 2) @ D[bn] if PAR[bn] else D[bn].copy()) for bn in ORDER}
    before = {}
    LOC0 = {bn: v.copy() for bn, v in LOC.items()}
    for bn in sel:
        src = LOC0[mirror_name(bn)][:m]
        mir = Sm @ np.roll(src, -h, axis=0) @ Sm
        q0, q1 = mat_to_quats(LOC0[bn][:m]), mat_to_quats(mir)
        q1 *= np.sign((q0 * q1).sum(1, keepdims=True) + 1e-12)
        before[bn] = float(np.degrees(2 * np.arccos(np.clip(np.abs((q0 * q1).sum(1)), 0, 1))).mean())
        q = q0 * (1 - share) + q1 * share
        q /= np.linalg.norm(q, axis=1, keepdims=True)
        LOC[bn] = np.concatenate([quats_to_mats(q), quats_to_mats(q[:1])])
    for bn in ORDER:  # 부모가 자식보다 앞에 온다
        p = PAR[bn]
        D[bn] = D[p] @ LOC[bn] if p else LOC[bn]
        WP[bn] = D[bn] @ RR[bn]
    if "hips" in sel:
        c = HR["hips"][0]
        P_ = hips_pos[:m]
        mir = np.roll(P_, -h, axis=0) * np.array([-1.0, 1.0, 1.0]) + np.array([2 * c, 0.0, 0.0])
        hips_pos = hips_pos.copy()
        hips_pos[:m] = P_ * (1 - share) + mir * share
        hips_pos[m:] = hips_pos[:1]
        # 디딤: 반 주기 뒤의 반대쪽 발이 디딘 프레임과 합친다. 섞은 발은 두 발의 가운데를 지나므로, 둘 가운데 한쪽만
        # 디딘 프레임은 디딤의 가장자리이고, 묶어 두는 편이 발이 미끄러지지 않는다.
        cL, cR = np.array(contact["L"], bool), np.array(contact["R"], bool)
        nL = cL[:m] | np.roll(cR[:m], -h)   # nL[t] = cL[t] or cR[t + h]
        nR = np.roll(nL, -h)                  # nR[t] = nL[t + h] = cL[t + h] or cR[t]
        contact = {"L": np.concatenate([nL, nL[:1]]).tolist(), "R": np.concatenate([nR, nR[:1]]).tolist()}
        print(f"  좌우 맞추기: 디딘 프레임 왼발 {int(cL[:m].sum())}, 오른발 {int(cR[:m].sum())} → 두 발 {int(nL.sum())}")
    worst = sorted(before.items(), key=lambda kv: -kv[1])[:6]
    print("  좌우 맞추기: 짝과 어긋난 평균 각도(도) " + ", ".join(f"{k} {v:.1f}" for k, v in worst))
    return WP, hips_pos, contact, dict(bones=cfg.get("bones", "all"), share=share,
                                       mean_mismatch_deg={k: round(v, 1) for k, v in worst})


def find_cycle(G, P, idx, fps, clip):
    """두 걸음(한 주기)의 시작과 끝. 왼발과 오른발의 앞뒤 거리의 변화가 같은 자리로 돌아오는 두 프레임을 찾는다."""
    hip = idx["Hips"]
    d = P[:, idx["LeftFoot"]] - P[:, idx["RightFoot"]]
    # 나아가는 방향으로 잰 두 발의 앞뒤 거리
    travel = P[-1, hip] - P[1, hip]
    travel[2] = 0
    travel /= np.linalg.norm(travel)
    s = d @ travel
    feat = np.concatenate([np.stack([s, np.gradient(s) * fps * 0.1], 1),
                           (G[:, [idx[n] for n in ("LeftUpLeg", "RightUpLeg", "LeftArm", "RightArm")]]
                            .reshape(len(G), -1) * 0.05)], 1)
    lo, hi = clip.get("period", [0.7, 1.6])
    best, arg = np.inf, (1, len(G) - 1)
    margin = int(0.15 * fps)
    # search: 고를 범위(모션 캡처의 프레임). 걷다가 멈추는 기록은 범위를 주지 않으면 멈춰 선 구간을 고른다.
    s0, s1 = clip.get("search", [1, len(G) - 1])
    for a in range(max(1 + margin, s0), min(len(G), s1 + 1) - int(lo * fps)):
        for e in range(a + int(lo * fps), min(len(G) - margin, s1 + 1, a + int(hi * fps))):
            c = np.linalg.norm(feat[a] - feat[e])
            if c < best:
                best, arg = c, (a, e)
    return arg


def find_idle(G, P, idx, fps, clip):
    """서 있기: 발을 옮기지 않고, 손과 골반이 가장 덜 움직이고, 끝과 처음의 자세가 비슷한 구간."""
    L = int(clip.get("seconds", 6.0) * fps)
    from scipy.ndimage import gaussian_filter1d
    sg = 0.05 * fps  # 120 fps의 떨림을 걸러야 빠르기가 움직임을 나타낸다
    Ps = gaussian_filter1d(P, sg, axis=0)
    js = [idx[n] for n in ("Hips", "LeftHand", "RightHand", "Head")]
    v = np.linalg.norm(np.gradient(Ps[:, js], axis=0), axis=2).sum(1) * fps
    fj = [idx[n] for n in ("LeftFoot", "RightFoot")]
    v = v + 4 * np.linalg.norm(np.gradient(Ps[:, fj], axis=0), axis=2).sum(1) * fps  # 발을 옮기는 구간은 피한다
    # 고개를 돌리거나 젖히는 구간도 피한다: 가슴에 대한 머리의 회전 빠르기(rad/s)에 무게(모션 캡처의 길이/rad)를
    # 곱해 더한다. 머리의 위치만 보면 목을 축으로 도는 움직임은 거의 잡히지 않는다.
    ch, hd = idx["Spine1"], idx["Head"]
    rel = np.einsum("nba,nbc->nac", G[:, ch], G[:, hd])
    rs = gaussian_filter1d(rel, sg, axis=0)
    rs = rs / np.linalg.norm(rs, axis=(1, 2), keepdims=True) * math.sqrt(3)
    tr = np.einsum("nab,nab->n", rs[:-1], rs[1:])
    w = np.arccos(np.clip((tr - 1) / 2, -1, 1)) * fps
    v = v + clip.get("head_turn", 3.0) * np.concatenate([w, w[-1:]])
    cs = np.concatenate([[0], np.cumsum(v)])
    lo, hi = clip.get("search", [1, len(G) - 1])  # 고를 범위 (모션 캡처의 프레임)
    best, arg = np.inf, (lo, lo + L)
    for a in range(lo, min(hi, len(G) - 1) - L, 4):
        e = a + L
        energy = (cs[e] - cs[a]) / L
        pose = np.linalg.norm(P[e, js] - P[e, js[0]] - (P[a, js] - P[a, js[0]]))
        # 구간 안에서 고개가 평균의 방향에서 가장 멀리 간 각도(도). 하늘을 보거나 크게 돌아보는 구간을 뺀다.
        U, _, Vt = np.linalg.svd(rs[a:e:4].mean(0))
        tr_m = np.einsum("nab,ab->n", rs[a:e:4], U @ Vt)
        head_range = math.degrees(np.arccos(np.clip((tr_m - 1) / 2, -1, 1)).max())
        c = energy + 40 * pose + clip.get("head_range", 1.0) * head_range
        if c < best:
            best, arg = c, (a, e)
    return arg


# ---------------------------------------------------------------- 위팔의 비틀림을 나누기
def split_twist(WP, cfg):
    """위팔(어깨 쪽)은 비틀림의 keep 몫만 받고, 나머지는 비틀림 뼈(팔꿈치 쪽)가 받는다 (Claude가 정한 결정).

    위팔의 부모(빗장뼈)에 대한 회전을 위팔뼈의 축(뼈의 Y축) 둘레의 비틀림과 나머지(흔들림)로 나눈다. 위팔에서는
    비틀림을 keep배로 줄이고, 비틀림 뼈에는 줄이기 전의 회전을 준다. 비틀림은 위팔뼈의 축 둘레의 회전이라서
    팔꿈치의 자리는 바뀌지 않고, 아래팔과 손은 세계의 회전을 그대로 둔다. rig.py가 위팔의 가중치를 축을 따라
    위팔과 비틀림 뼈에 나누어 두었다."""
    keep = cfg.get("keep", 0.3)
    out = {}
    for sd in "LR":
        ua, tw, sh = "upper_arm." + sd, "upper_arm_twist." + sd, "shoulder." + sd
        if tw not in WP:
            continue
        rel = RR[sh].T @ RR[ua]
        n = len(WP[ua])
        th = np.zeros(n)
        full = WP[ua].copy()
        for i in range(n):
            Lb = rel.T @ WP[sh][i].T @ WP[ua][i]  # 쉬는 자세에 대한 위팔의 회전 (위팔의 좌표)
            q = Matrix(Lb.tolist()).to_quaternion()
            a = 2 * math.atan2(q[2], q[0])
            th[i] = (a + math.pi) % (2 * math.pi) - math.pi
            WP[ua][i] = WP[ua][i] @ axis_angle_mat((0, 1, 0), -(1 - keep) * th[i])
        WP[tw] = full @ (RR[ua].T @ RR[tw])
        out[sd] = [round(math.degrees(float(th.min())), 1), round(math.degrees(float(th.max())), 1)]
    print(f"  위팔의 비틀림(도, 가장 작은 값과 큰 값): {out} 가운데 어깨 쪽은 {keep}배만 받음")
    return out


# ---------------------------------------------------------------- Action으로 저장
def to_action(name, WP, hips_pos):
    n = len(hips_pos)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = act
    for bn in ORDER:
        pb = rig.pose.bones[bn]
        pb.rotation_mode = "QUATERNION"
    prev = {}
    for i in range(n):
        for bn in ORDER:
            pb = rig.pose.bones[bn]
            p = PAR[bn]
            if p is None:
                Rb = np.eye(3)
            else:
                Rb = (RR[p].T @ RR[bn]).T @ WP[p][i].T @ WP[bn][i]
            q = Matrix(Rb.tolist()).to_quaternion()
            if bn in prev and q.dot(prev[bn]) < 0:  # 이웃한 프레임끼리 사원수의 부호를 맞춘다
                q.negate()
            prev[bn] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=i + 1)
            if bn == "hips":
                pb.location = Vector((RR[bn].T @ (hips_pos[i] - HR[bn])).tolist())
                pb.keyframe_insert("location", frame=i + 1)
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name, 1, act)
    rig.animation_data.action = None
    return act


# ---------------------------------------------------------------- 눈 깜빡임
def body_keys():
    me_ = bpy.data.objects[NAME].data
    sk = me_.shape_keys
    return sk if sk is not None and "blink" in sk.key_blocks else None


def blink_action(name, n, times):
    """모양 키 "blink"(rig.py)를 정한 시각에 감았다 뜨게 한다. 동작의 이름과 같은 NLA 트랙에 넣어서, GLB로
    내보낼 때 뼈의 동작과 한 애니메이션으로 묶이게 한다.

    사람의 눈 깜빡임은 1분에 15~20번이고, 한 번에 0.3초쯤 걸린다. 감는 데 0.1초, 뜨는 데 그 두 배쯤 걸린다.
    되풀이하는 동작의 이음매를 넘지 않도록 시각을 고른다. (시각과 길이는 Claude가 정한 결정)
    """
    sk = body_keys()
    kb = sk.key_blocks["blink"]
    sk.animation_data_create()
    act = bpy.data.actions.new(name + "-face")
    act.use_fake_user = True
    sk.animation_data.action = act
    BC = MC.get("blink", {})
    t_close, t_hold, t_open = BC.get("close", 0.1), BC.get("hold", 0.03), BC.get("open", 0.2)
    tt = np.arange(n) / FPS
    v = np.zeros(n)
    for t0 in times:
        a = np.clip((tt - t0) / t_close, 0, 1)
        b = np.clip((tt - t0 - t_close - t_hold) / t_open, 0, 1)
        v = np.maximum(v, a * a * (3 - 2 * a) * (1 - b * b * (3 - 2 * b)))
    for i in range(n):
        kb.value = float(v[i])
        kb.keyframe_insert("value", frame=i + 1)
    track = sk.animation_data.nla_tracks.new()
    track.name = name
    track.strips.new(name + "-face", 1, act)
    sk.animation_data.action = None
    kb.value = 0.0
    print(f"  눈 깜빡임: {list(times)}초")
    return list(times)


# ---------------------------------------------------------------- 묶은 머리의 흔들림
PT = [bn for bn in ORDER if bn.startswith("ponytail.")]
PTC = MC.get("ponytail", {})


def back_profile():
    """머리의 뒤와 뒷목, 등의 살(머리카락이 아닌 곳)이 가운데 선에서 가장 뒤로 나온 꼭짓점(쉬는 자세, 높이 5 mm마다).
    꼭짓점의 번호를 돌려준다. 동작에서는 이 꼭짓점을 뼈대의 자세로 굽혀서 그 프레임의 등의 윤곽으로 쓴다."""
    me = bpy.data.objects[NAME].data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    hair = np.zeros(len(co))
    if "hair" in me.attributes:
        me.attributes["hair"].data.foreach_get("value", hair)
    m = (np.abs(co[:, 0]) < 0.012) & (hair < 0.3) & (co[:, 1] > 0)
    vids = []
    for z in np.arange(1.2, H + 0.005, 0.005):
        c = np.nonzero(m & (np.abs(co[:, 2] - z) < 0.004))[0]
        if len(c):
            vids.append(int(c[np.argmax(co[c, 1])]))
    return np.array(sorted(set(vids), key=lambda i: co[i, 2]))


def swing_ponytail(WP, hips_pos, speed, cyclic):
    """묶은 머리의 마디(뼈의 머리와 끝)를 점으로 보고, 묶은 자리를 머리에 고정한 채 나머지 점을 푼다.

    점마다 받는 힘: 중력, 쉬는 자세로 돌아가려는 힘(stiffness), 머리를 따라가는 빠르기와의 차이에 대한
    마찰(damping), 공기의 저항(air, 이동의 빠르기로 부는 바람). 쉬는 자세는 이미 중력에 늘어진 모양이므로,
    고개를 바로 했을 때 중력과 맞서는 힘을 머리와 함께 돌려서 더한다. 그러면 고개를 숙이거나 젖힐 때만
    중력이 묶은 머리를 아래로 끈다. 점 사이의 거리는 지키고, 점이 뒷목의 살 안으로 들어가지 않게 한다.
    고리 동작은 여러 바퀴 돌려서 흔들림이 자리 잡은 마지막 바퀴를 쓴다.
    """
    n = len(hips_pos)
    heads = fk(WP, hips_pos)
    Dh = WP["head"] @ RR["head"].T          # 머리뼈가 쉬는 자세에서 돈 만큼
    hh = heads["head"]
    X0 = np.array([HR[b] for b in PT] + [TR[PT[-1]]])
    # 쉬는 자세의 모양을 묶은 자리에서 lift_deg만큼 뒤로 들어 올린 것을 흔들림의 쉬는 모양으로 쓴다. 끈이 뿌리를
    # 조이고 머리카락이 뻣뻣해서, 묶은 머리는 묶은 자리에서 조금 뒤로 뻗은 뒤 아래로 늘어진다(A 자세의 옆모습
    # 사진). 메시의 모양은 T 자세의 옆모습 사진에 맞춰 목덜미에 닿게 만들었으므로, 동작에서만 조금 띄운다.
    X = X0.copy()
    lift = math.radians(PTC.get("lift_deg", 0.0))
    if lift:
        X[1:] = X[0] + (X[1:] - X[0]) @ axis_angle_mat((1, 0, 0), lift).T
    m = len(X)
    T = hh[:, None, :] + np.einsum("nab,mb->nma", Dh, X - HR["head"])  # 머리를 그대로 따라갈 때의 자리
    Lr = np.linalg.norm(np.diff(X, axis=0), axis=1)
    k = np.array([0.0] + [float(s) for s in PTC.get("stiffness", [420, 160, 90])][:m - 1])
    c_d, c_a = PTC.get("damping", 5.0), PTC.get("air", 0.25)
    lim = np.radians(np.array(PTC.get("limit_deg", [20, 35, 45]), float)[:m - 1])
    cos_lim, sin_lim = np.cos(lim), np.sin(lim)
    g = np.array([0.0, 0.0, -9.81])
    gc = -np.einsum("nab,b->na", Dh, g)
    v_air = np.array([0.0, speed, 0.0])     # 몸은 -Y로 가므로 바람은 +Y로 분다
    # 뒷목과 등과의 충돌: 관의 앞쪽 겉면(점에서 앞뒤 반지름만큼 앞)이 살에서 clearance(m)만큼 떨어지게 한다.
    # 등의 윤곽은 프레임마다 뼈대의 자세로 굽혀서 구한다. 예전에는 쉬는 자세의 윤곽을 머리의 좌표에서 썼고 관의
    # 두께의 40%까지 살에 묻혀도 되게 해서, 목을 숙이고 걷거나 뛸 때 묶은 머리의 아래쪽이 등에 붙어 보였다.
    bp = back_profile()
    _arm_setup()
    BP = np.array([_skin(WP, heads, f, bp) for f in range(n)])   # (n, k, 3)
    part = next((p for p in A.parts_of(cfg, "ponytail") if "tube" in p), None)
    clr = PTC.get("clearance", 0.003)
    if part:
        tb = np.array(part["tube"], float)
        r = clr + np.interp(X[:, 2], tb[::-1, 2], tb[::-1, 4 if tb.shape[1] > 4 else 3])
    else:
        r = np.full(m, 0.005)
    sub = int(PTC.get("substeps", 8))
    dt = 1.0 / (FPS * sub)
    period = n - 1 if cyclic else n
    loops = int(PTC.get("loops", 6)) if cyclic else 1
    frames = list(range(period)) * loops
    if not cyclic:
        frames = [0] * FPS + frames         # 처음 1초는 첫 자세에서 자리를 잡는다
    x = T[0].copy()
    v = np.zeros_like(x)
    out = np.zeros((n, m, 3))
    start_last = len(frames) - period
    for step, f in enumerate(frames):
        if step >= start_last:
            out[f] = x
        f1 = min(f + 1, n - 1) if (step >= FPS or cyclic) else f
        vT = (T[f1] - T[f]) * FPS
        for s in range(sub):
            a = (s + 1) / sub
            Tt = T[f] * (1 - a) + T[f1] * a
            acc = g + (gc[f] * (1 - a) + gc[f1] * a) + k[:, None] * (Tt - x) + c_d * (vT - v) + c_a * (v_air - v)
            x_old = x.copy()
            v = v + acc * dt
            x = x + v * dt
            x[0] = Tt[0]
            # 묶은 자리에서 끝으로 가면서 점 사이의 거리를 지키고, 뼈마다 부모에 대해 꺾이는 각도를 원뿔 안에 둔다.
            # 끈이 뿌리를 조이고 있어서 묶은 자리에 가까운 마디일수록 덜 꺾인다.
            R = Dh[f1] if a > 0.5 else Dh[f]
            for i in range(m - 1):
                e = R @ (X[i + 1] - X[i]) / Lr[i]
                d = x[i + 1] - x[i]
                d = d / max(np.linalg.norm(d), 1e-9)
                c = float(d @ e)
                if c < cos_lim[i]:
                    w = d - c * e
                    w = w / max(np.linalg.norm(w), 1e-9)
                    d = cos_lim[i] * e + sin_lim[i] * w
                x[i + 1] = x[i] + Lr[i] * d
                R = rot_between(e, d) @ R
            Bt = BP[f] * (1 - a) + BP[f1] * a
            ymin = np.interp(x[:, 2], Bt[:, 2], Bt[:, 1]) + r
            bad = x[:, 1] < ymin
            bad[0] = False
            if bad.any():
                x[bad, 1] = ymin[bad]
            v = (x - x_old) / dt
    if cyclic:
        # 마지막 바퀴의 끝과 처음의 작은 차이를 바퀴 전체에 고르게 나눠서 이음매를 없앤다.
        gap = x - out[0]
        s_ = np.linspace(0, 1, n)[:, None, None]
        out[:period] -= s_[:period] * gap[None]
        out[n - 1] = out[0]
        loop_err = float(np.linalg.norm(gap, axis=1).max())
    else:
        out[n - 1] = x
        loop_err = 0.0
    swing = []
    for kk, bn in enumerate(PT):
        d = out[:, kk + 1] - out[:, kk]
        d0 = np.einsum("nab,b->na", Dh, X0[kk + 1] - X0[kk])
        S = np.array([rot_between(d0[i], d[i]) for i in range(n)])
        WP[bn] = S @ Dh @ RR[bn]
        cosang = np.clip(np.einsum("na,na->n", d, d0) / np.linalg.norm(d, axis=1) / np.linalg.norm(d0, axis=1), -1, 1)
        swing.append(round(float(np.degrees(np.arccos(cosang)).max()), 1))
    tip = out[:, -1] - T[:, -1]
    info_ = dict(max_swing_deg=swing, tip_offset_max_m=round(float(np.linalg.norm(tip, axis=1).max()), 3),
                 loop_gap_m=round(loop_err, 4))
    print(f"  묶은 머리: 쉬는 자세에서 벗어난 각도(최대, 뼈마다) {swing}도, 끝의 최대 이동 "
          f"{info_['tip_offset_max_m'] * 100:.1f} cm, 마지막 바퀴의 이음매 {loop_err * 1000:.1f} mm")
    return WP, info_


# ---------------------------------------------------------------- 자세와 동작의 손질 (Claude가 정한 결정)
def descendants(root):
    """root와 그 아래의 모든 뼈."""
    out = []
    for bn in ORDER:
        p = bn
        while p is not None and p != root:
            p = PAR[p]
        if p == root:
            out.append(bn)
    return out


def turn_chain(WP, root, R, frames=None):
    """root와 그 아래의 뼈를 세계에서 R(프레임마다 (n, 3, 3) 또는 (3, 3))만큼 돌린다. 뼈의 머리는 fk가 부모를 따라
    다시 구하므로, root의 머리를 축으로 돈 것이 된다."""
    for bn in descendants(root):
        if frames is None:
            WP[bn] = R @ WP[bn]
        else:
            WP[bn][frames] = R @ WP[bn][frames]


def two_bone_ik(WP, heads, sd, ankle):
    """넓적다리와 정강이를 다시 풀어서 발목이 ankle((n, 3))에 오게 한다. 무릎이 향하는 면은 그대로 둔다.
    발과 발가락의 세계의 방향은 바꾸지 않는다."""
    th, sh = "thigh." + sd, "shin." + sd
    L1 = np.linalg.norm(HR[sh] - HR[th])
    L2 = np.linalg.norm(HR["foot." + sd] - HR[sh])
    h, k0 = heads[th], heads[sh]
    d = ankle - h
    dl = np.minimum(np.linalg.norm(d, axis=1), 0.9995 * (L1 + L2))
    u = d / np.linalg.norm(d, axis=1, keepdims=True)
    a = h + u * dl[:, None]
    pole = (k0 - h) - ((k0 - h) * u).sum(1, keepdims=True) * u
    pole /= np.linalg.norm(pole, axis=1, keepdims=True) + 1e-9
    cosA = np.clip((L1 ** 2 + dl ** 2 - L2 ** 2) / (2 * L1 * dl), -1, 1)
    kn = h + L1 * (cosA[:, None] * u + np.sqrt(1 - cosA ** 2)[:, None] * pole)
    for i in range(len(h)):
        WP[th][i] = rot_between(WP[th][i][:, 1], kn[i] - h[i]) @ WP[th][i]
        WP[sh][i] = rot_between(WP[sh][i][:, 1], a[i] - kn[i]) @ WP[sh][i]


def knee_angle(heads, sd):
    a = heads["shin." + sd] - heads["thigh." + sd]
    b = heads["foot." + sd] - heads["shin." + sd]
    c = (a * b).sum(1) / np.linalg.norm(a, axis=1) / np.linalg.norm(b, axis=1)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def smooth_motion(WP, hips_pos, cfg, cyclic):
    """모션 캡처의 떨림을 시간에 따라 고르게 한다.

    서 있기의 모션 캡처(82_08)는 골반이 한 프레임(30 fps)에 2.6도까지 돌 만큼 떨린다(98번째 백분위). 원본은 다리도
    함께 떨려서 무릎의 각도가 고르지만, 발을 땅에 묶고 다리를 IK로 다시 풀면 거의 편 무릎이 그 떨림을 모두 받아서
    한 프레임에 3도씩 흔들렸다. 모든 뼈의 세계의 회전(쿼터니언)과 골반의 자리를 가우스 필터로 고른다.
    sigma는 프레임 단위다. 고리에서는 이음매를 넘어서 고른다."""
    from scipy.ndimage import gaussian_filter1d
    sg = cfg.get("sigma", 2.0)
    n = len(hips_pos)
    m = n - 1 if cyclic else n
    md = "wrap" if cyclic else "nearest"
    for bn in ORDER:
        Q = mat_to_quats(WP[bn][:m])
        for i in range(1, m):
            if Q[i] @ Q[i - 1] < 0:
                Q[i] = -Q[i]
        if cyclic and Q[0] @ Q[m - 1] < 0:
            # 이음매에서 부호가 뒤집히면 고리를 넘는 필터가 두 쿼터니언을 지워 버린다. 한 바퀴 동안 부호가 한쪽으로만
            # 이어지므로 이음매의 부호를 맞출 수 없을 때는 고리를 끊고 고른다.
            Qs = gaussian_filter1d(Q, sg, axis=0, mode="nearest")
        else:
            Qs = gaussian_filter1d(Q, sg, axis=0, mode=md)
        Qs /= np.linalg.norm(Qs, axis=1, keepdims=True)
        WP[bn][:m] = quats_to_mats(Qs)
        if cyclic:
            WP[bn][m:] = WP[bn][:1]
    before = hips_pos.copy()
    hips_pos = hips_pos.copy()
    hips_pos[:m] = gaussian_filter1d(hips_pos[:m], sg, axis=0, mode=md)
    if cyclic:
        hips_pos[m:] = hips_pos[:1]
    print(f"  떨림 고르기: sigma {sg} 프레임, 골반의 자리가 평균 {1000 * np.linalg.norm(hips_pos - before, axis=1).mean():.1f} mm 바뀜")
    return WP, hips_pos, dict(sigma=sg)


def stand_upright(WP, hips_pos, cfg):
    """서 있기의 자세를 사진의 자세로 되돌린다.

    서 있기의 모션 캡처(82_08)는 무릎을 평균 24도 굽히고 서 있어서(사람은 보통 0~5도), 옮긴 모델도 무릎이 굽고
    골반과 무릎이 발목보다 앞으로 나가서 무게 중심이 사진의 자세보다 9 cm 앞에 있었다. 옆에서 보면 엉거주춤하게
    앞으로 쏠린 자세였다. 발목은 그 자리에 두고, 골반을 앞뒤로는 사진의 자세의 자리로, 위로는 무릎이 knee(도)만
    굽도록 옮긴다. 다리는 두 관절의 IK로 다시 푼다. 무릎의 작은 움직임(체중을 옮기는 것)은 keep의 비율만큼 남기고,
    골반의 앞뒤 흔들림도 그대로 남긴다. 몸통과 머리, 팔은 세계에서의 방향을 그대로 두고 골반을 따라 옮긴다."""
    heads = fk(WP, hips_pos)
    n = len(hips_pos)
    rest_off = (HR["thigh.L"][1] + HR["thigh.R"][1]) / 2 - (HR["foot.L"][1] + HR["foot.R"][1]) / 2
    mid_hip = (heads["thigh.L"] + heads["thigh.R"]) / 2
    mid_ank = (heads["foot.L"] + heads["foot.R"]) / 2
    dy = float(rest_off) - float((mid_hip[:, 1] - mid_ank[:, 1]).mean())
    kn = {sd: knee_angle(heads, sd) for sd in "LR"}
    km = float(np.mean([kn[sd].mean() for sd in "LR"]))
    tgt = cfg.get("knee", 4.0)
    keep = cfg.get("keep", 0.5)
    dz = np.zeros(n)
    for sd in "LR":
        L1 = np.linalg.norm(HR["shin." + sd] - HR["thigh." + sd])
        L2 = np.linalg.norm(HR["foot." + sd] - HR["shin." + sd])
        th = np.radians(np.maximum(1.0, tgt + keep * (kn[sd] - km)))
        D = np.sqrt(L1 ** 2 + L2 ** 2 + 2 * L1 * L2 * np.cos(th))
        rel = heads["thigh." + sd] + np.array([0.0, dy, 0.0]) - heads["foot." + sd]
        hor = np.linalg.norm(rel[:, :2], axis=1)
        dz += (np.sqrt(np.maximum(D ** 2 - hor ** 2, 0)) - rel[:, 2]) / 2
    move = np.stack([np.zeros(n), np.full(n, dy), dz], 1)
    ankles = {sd: heads["foot." + sd].copy() for sd in "LR"}
    hips_pos = hips_pos + move
    heads = fk(WP, hips_pos)
    for sd in "LR":
        two_bone_ik(WP, heads, sd, ankles[sd])
    heads = fk(WP, hips_pos)
    after = float(np.mean([knee_angle(heads, sd).mean() for sd in "LR"]))
    print(f"  바로 서기: 골반을 뒤로 {-100 * dy:.1f} cm, 위로 평균 {100 * dz.mean():.1f} cm 옮김. "
          f"무릎의 굽힘 평균 {km:.1f}도 → {after:.1f}도")
    return WP, hips_pos, dict(pelvis_back_cm=round(-100 * dy, 1), pelvis_up_cm=round(100 * float(dz.mean()), 1),
                              knee_before=round(km, 1), knee_after=round(after, 1))


def head_pitch(WP):
    f = WP["head"][:, :, 2]  # 머리뼈의 Z축이 얼굴이 보는 쪽이다 (rig.py)
    return np.degrees(np.arcsin(np.clip(-f[:, 2], -1, 1)))  # 아래를 보면 +


def level_gaze(WP, cfg):
    """고개의 평균 숙임을 pitch(도, 아래가 +)로 맞춘다. 흔들림은 그대로 둔다. 목이 neck_share만큼, 머리가 나머지를
    맡는다. 뛰기의 모션 캡처는 고개를 평균 10도 젖히고 하늘 쪽을 보며 뛰어서, 옆에서 보면 턱이 들려 있었다.
    사람은 뛸 때 시선을 앞의 땅(10~20 m 앞)에 두므로 고개가 수평에서 조금 숙여진다."""
    before = float(head_pitch(WP).mean())
    d = np.radians(cfg.get("pitch", 3.0) - before)
    s = cfg.get("neck_share", 0.4)
    # 세계의 X축(인물의 왼쪽)으로 +로 돌리면 앞(-Y)을 보던 얼굴이 아래를 본다.
    turn_chain(WP, "neck", axis_angle_mat((1, 0, 0), d * s))
    turn_chain(WP, "head", axis_angle_mat((1, 0, 0), d * (1 - s)))
    after = float(head_pitch(WP).mean())
    print(f"  시선: 고개의 평균 숙임 {before:+.1f}도 → {after:+.1f}도")
    return dict(before=round(before, 1), after=round(after, 1))


def straighten_neck(WP, hips_pos, cfg):
    """목의 앞으로 기운 각도를 쉬는 자세(사진의 자세)에 맞춘다 (Claude가 정한 결정).

    서 있기와 걷기의 모션 캡처의 사람은 목을 T 자세보다 11도, 3도 더 앞으로 숙이고 서고 걸었다. 그대로 옮기면
    머리가 어깨보다 앞으로 나가고 턱이 가슴 쪽으로 내려와서, 앞에서 보면 목이 짧아지고 승모근이 귀 가까이까지
    올라온 것처럼 보였다(사진의 사람은 목을 곧게 세우고 있다). 일곱째 목뼈에서 머리뼈의 아래로 가는 선이 수직에서
    앞으로 기운 각도를, 쉬는 자세의 각도에 lean(도)을 더한 값으로 맞춘다. 모션 캡처의 각도가 동작의 평균에서
    벗어나는 만큼은 keep의 비율로 남긴다. 목을 돌린 만큼 머리를 반대로 돌려서, 얼굴이 보는 방향(고개의 숙임)은
    그대로 둔다."""
    heads = fk(WP, hips_pos)
    v = heads["head"] - heads["neck"]
    lean = np.degrees(np.arctan2(-v[:, 1], v[:, 2]))  # 앞(-Y)으로 기울면 +
    r = HR["head"] - HR["neck"]
    rest = math.degrees(math.atan2(-r[1], r[2]))
    keep = cfg.get("keep", 1.0)
    tgt = rest + cfg.get("lean", 0.0) + keep * (lean - lean.mean())
    d = np.radians(tgt - lean)
    before = float(lean.mean())
    hp0 = float(head_pitch(WP).mean())
    # 세계의 X축(인물의 왼쪽)으로 +로 돌리면 앞으로 숙는다.
    turn_chain(WP, "neck", np.array([axis_angle_mat((1, 0, 0), a) for a in d]))
    turn_chain(WP, "head", np.array([axis_angle_mat((1, 0, 0), -a) for a in d]))
    heads = fk(WP, hips_pos)
    v = heads["head"] - heads["neck"]
    after = float(np.degrees(np.arctan2(-v[:, 1], v[:, 2])).mean())
    print(f"  목의 기울기(도, 수직에서 앞으로): 쉬는 자세 {rest:.1f}, 평균 {before:.1f} → {after:.1f}; "
          f"고개의 숙임 {hp0:+.1f} → {float(head_pitch(WP).mean()):+.1f}")
    return dict(rest=round(rest, 1), before=round(before, 1), after=round(after, 1))


def widen_steps(WP, hips_pos, contact, cfg, m):
    """디딘 두 발목의 옆 거리(보폭의 너비)가 width(m)보다 좁으면, 두 다리를 엉덩관절에서 바깥으로 같은 각도만큼
    벌린다. 발의 세계의 방향은 그대로 둔다. 다리가 모션 캡처의 사람보다 길고 엉덩관절 사이가 좁아서, 옮기면
    뛰기의 보폭의 너비가 원본의 +2.4 cm에서 -1.7 cm가 되어 두 발이 엇갈려 디뎠다."""
    heads = fk(WP, hips_pos)
    x = {}
    for sd in "LR":
        on = np.array(contact[sd][:m], bool)
        x[sd] = float(heads["foot." + sd][:m][on, 0].mean()) if on.any() else float(heads["foot." + sd][:, 0].mean())
    width = x["L"] - x["R"]
    want = cfg.get("width", 0.05)
    # max(m): 보폭의 너비가 이보다 넓으면 두 다리를 안쪽으로 모은다(주지 않으면 넓히기만 한다).
    if width > cfg.get("max", float("inf")):
        want = cfg["max"]
    elif width >= want:
        print(f"  보폭의 너비 {100 * width:.1f} cm: 그대로 둠")
        return dict(before_cm=round(100 * width, 1), after_cm=round(100 * width, 1))
    for sd, sg in (("L", 1), ("R", -1)):
        h = heads["thigh." + sd]
        a = heads["foot." + sd]
        vert = float((h[:, 2] - a[:, 2]).mean())
        alpha = math.atan2((want - width) / 2, vert)
        R = axis_angle_mat((0, 1, 0), -sg * alpha)  # Y축으로 돌려서 아래를 향한 다리를 바깥(sg*X)으로
        foot_keep = {bn: WP[bn].copy() for bn in descendants("foot." + sd)}
        turn_chain(WP, "thigh." + sd, R)
        WP.update(foot_keep)
    heads = fk(WP, hips_pos)
    x2 = {sd: float(heads["foot." + sd][:m][np.array(contact[sd][:m], bool), 0].mean()) for sd in "LR"}
    print(f"  보폭의 너비 {100 * width:.1f} cm → {100 * (x2['L'] - x2['R']):.1f} cm")
    return dict(before_cm=round(100 * width, 1), after_cm=round(100 * (x2["L"] - x2["R"]), 1))


def lengthen_stride(WP, hips_pos, cfg, m):
    """보폭을 늘린다 (Claude가 정한 결정). 발목이 엉덩관절에서 앞뒤로 오가는 폭을 scale배로 키우고 다리를 다시 푼다.
    디딘 발이 뒤로 가는 빠르기도 scale배가 되므로, 앞으로 가는 빠르기가 그만큼 커진다. 재생만 빠르게 하면 걸음이 잦아져서
    종종거리는 걸음으로 보인다. 사람은 빨리 갈 때 보폭과 박자를 함께 늘린다.
    lift: 떠 있는 발이 디딘 높이보다 올라간 만큼을 이 배로 키운다(발을 더 멀리 보내는 동안 땅을 스치지 않게).
    drop(m): 골반을 이만큼 내린다(보폭이 길어지면 디딤의 끝에서 다리가 닿지 못한다). shift(m): 발목이 오가는 가운데를
    앞(+)으로 옮긴다."""
    k = cfg.get("scale", 1.0)
    heads = fk(WP, hips_pos)
    want, out = {}, {}
    for sd in "LR":
        h, a = heads["thigh." + sd], heads["foot." + sd].copy()
        y = a[:, 1] - h[:, 1]
        c = float(y[:m].mean())
        out[sd] = [round(100 * float(np.ptp(y[:m])), 1), round(100 * k * float(np.ptp(y[:m])), 1)]
        a[:, 1] = h[:, 1] + c - cfg.get("shift", 0.0) + k * (y - c)
        lo = float(np.percentile(a[:m, 2], 15))
        a[:, 2] = np.where(a[:, 2] > lo, lo + cfg.get("lift", 1.0) * (a[:, 2] - lo), a[:, 2])
        want[sd] = a
    hips_pos[:, 2] -= cfg.get("drop", 0.0)
    heads = fk(WP, hips_pos)
    for sd in "LR":
        two_bone_ik(WP, heads, sd, want[sd])
    print(f"  보폭을 {k}배로: 발목이 앞뒤로 오가는 폭(cm, 전후) {out}")
    return dict(scale=k, ankle_range_cm=out)


def settle_pelvis(WP, cfg):
    """골반이 옆으로 기우는 폭(list)과 수직축으로 도는 폭(yaw)을 줄인다 (Claude가 정한 결정).

    걸을 때 골반이 디딘 다리 쪽으로 크게 기울고 도는 것은 여성의 걸음에서 두드러지는 신호다(남성은 골반의 기울기와
    회전이 작고, 어깨가 골반보다 크게 움직인다). 골반 뼈의 옆 축이 수평에서 기운 각도와 수직축으로 돈 각도가 동작의
    평균에서 벗어난 만큼을 list배, yaw배로 줄인다. 골반 뼈만 돌리므로 등뼈와 넓적다리의 세계의 방향은 그대로이고,
    엉덩관절의 높이가 조금 바뀐 것은 뒤의 발 고정이 맞춘다."""
    kl, ky = cfg.get("list", 1.0), cfg.get("yaw", 1.0)
    X = WP["hips"][:, :, 0]  # 몸통 축의 뼈: X가 옆(왼쪽)
    roll = np.arctan2(X[:, 2], np.hypot(X[:, 0], X[:, 1]))
    yaw = np.unwrap(np.arctan2(X[:, 1], X[:, 0]))
    wrap = lambda a: (a + math.pi) % (2 * math.pi) - math.pi
    out = {}
    for name, ang, k, axis in (("list", roll, kl, (0, 1, 0)), ("yaw", yaw, ky, (0, 0, 1))):
        if k == 1.0:
            continue
        d = -(1 - k) * (ang - ang.mean())
        # 어느 쪽으로 돌려야 각도가 커지는지 한 프레임으로 정한다.
        t = axis_angle_mat(axis, 0.01) @ X[0]
        now = math.atan2(t[2], math.hypot(t[0], t[1])) if name == "list" else math.atan2(t[1], t[0])
        sgn = 1.0 if wrap(now - ang[0]) > 0 else -1.0
        WP["hips"] = np.array([axis_angle_mat(axis, sgn * d[i]) for i in range(len(d))]) @ WP["hips"]
        X = WP["hips"][:, :, 0]
        after = np.arctan2(X[:, 2], np.hypot(X[:, 0], X[:, 1])) if name == "list" \
            else np.unwrap(np.arctan2(X[:, 1], X[:, 0]))
        out[name] = [round(float(np.degrees(np.ptp(ang))), 1), round(float(np.degrees(np.ptp(after))), 1)]
    print(f"  골반의 기울기와 회전의 폭(도, 전후): {out}")
    return out


def sway_trunk(WP, hips_pos, cfg, m):
    """좌우로 흔들리는 몫을 골반에서 어깨로 옮긴다 (Claude가 정한 결정).

    여성의 걸음은 골반이 어깨보다 크게 옆으로 흔들리고, 남성의 걸음은 어깨가 골반보다 크게 흔들린다. 골반이
    옆으로 옮겨 가는 폭을 hips배로 줄이고, 등뼈에서 위를 앞뒤 축으로 기울여서 어깨가 골반과 같은 쪽(디딘 다리
    쪽)으로 더 옮겨 가게 한다. lean(도)은 골반이 가장 멀리 갔을 때 기울이는 각도다."""
    x = hips_pos[:m, 0].copy()
    p = hips_pos[:, 0] - x.mean()
    k = cfg.get("hips", 1.0)
    hips_pos[:, 0] = x.mean() + k * p
    lean = math.radians(cfg.get("lean", 0.0))
    if lean:
        th = lean * p / (np.abs(p[:m]).max() + 1e-9)
        R = np.array([axis_angle_mat((0, 1, 0), t) for t in th])  # +Y축으로 돌리면 몸통의 위쪽이 +X로 간다
        turn_chain(WP, "spine", R)
    up = math.radians(cfg.get("upright", 0.0))
    if up:
        # 가슴에서 위를 옆 축으로 뒤로 세운다(upright, 도). 허리와 골반은 그대로 두고 등의 위쪽만 편다. 걸을 때 등의
        # 위쪽이 굽어 상체가 앞으로 숙으면, 큰 엉덩이와 함께 옆에서 허리가 휜 모양으로 보인다. 고개는 뒤의 시선
        # 맞추기(gaze)가 다시 맞춘다.
        turn_chain(WP, "chest", np.repeat(axis_angle_mat((1, 0, 0), -up)[None], len(hips_pos), 0))
    heads = fk(WP, hips_pos)
    sh = (heads["upper_arm.L"][:m, 0] + heads["upper_arm.R"][:m, 0]) / 2
    out = dict(hips_cm=round(100 * float(np.ptp(hips_pos[:m, 0])) / 2, 2), shoulders_cm=round(100 * float(np.ptp(sh)) / 2, 2))
    print(f"  옆으로 흔들리는 폭(cm, 골반 {100 * float(np.ptp(x)) / 2:.2f} → {out['hips_cm']}, 어깨 → {out['shoulders_cm']})")
    return out


def damp_bounce(hips_pos, cfg, m):
    """골반이 위아래로 오르내리는 폭을 scale배로 줄인다 (Claude가 정한 결정). 평균의 높이를 축으로 줄이므로, 디딜 때는
    골반이 조금 높아지고 떠 있을 때는 조금 낮아진다. 디딘 발은 뒤의 발 고정이, 떠 있는 발은 swing_clearance가 맞춘다."""
    k = cfg.get("scale", 1.0)
    z = hips_pos[:m, 2]
    before = float(np.ptp(z))
    hips_pos[:, 2] = z.mean() + k * (hips_pos[:, 2] - z.mean()) + cfg.get("raise", 0.0)
    print(f"  골반의 오르내림 {100 * before:.1f} cm → {100 * float(np.ptp(hips_pos[:m, 2])):.1f} cm")
    return dict(before_cm=round(100 * before, 1), after_cm=round(100 * float(np.ptp(hips_pos[:m, 2])), 1))


def settle_clavicles(WP, cfg):
    """빗장뼈(shoulder)의 들림을 쉬는 자세(A 자세)에 맞춘다 (Claude가 정한 결정).

    모션 캡처의 빗장뼈는 팔을 내려도 T 자세의 각도에서 거의 움직이지 않는다(CMU의 세 동작 모두 T 자세와 1~3도
    차이). 이 인물의 T 자세는 팔을 든 사진에 맞춰서 빗장뼈가 A 자세보다 9도 들려 있으므로, 그 각도를 그대로 옮기면
    팔을 내린 서 있기와 걷기, 뛰기에서 어깨관절이 쉬는 자세보다 3 cm쯤 올라가서 어깨를 으쓱한 것처럼 보였다.
    사람은 팔을 내릴수록 빗장뼈가 조금 내려간다(위팔을 1도 올릴 때 빗장뼈가 0.1~0.2도 들린다). 그래서 윗가슴의
    좌표에서 잰 빗장뼈의 들림을, 쉬는 자세의 들림에 위팔의 벌림이 쉬는 자세와 다른 만큼의 rhythm배를 더한 값으로
    맞춘다. 모션 캡처의 들림이 동작의 평균에서 벗어나는 만큼은 keep배로 남긴다. 빗장뼈만 돌리고 팔은 세계에서의
    방향을 그대로 두므로, 팔은 늘어진 모양 그대로 어깨관절과 함께 내려간다."""
    rhythm, keep = cfg.get("rhythm", 0.1), cfg.get("keep", 1.0)
    info_ = {}
    C = WP["upper_chest"]
    up, lat = C[:, :, 1], C[:, :, 0]
    up0, lat0 = RR["upper_chest"][:, 1], RR["upper_chest"][:, 0]

    def elev(d, u):
        return np.degrees(np.arcsin(np.clip((d * u).sum(-1) / np.linalg.norm(d, axis=-1), -1, 1)))

    def abd(d, u, l):
        return np.degrees(np.arctan2(np.abs((d * l).sum(-1)), -(d * u).sum(-1)))

    for sd in "LR":
        sh, ua = "shoulder." + sd, "upper_arm." + sd
        d = WP[sh][:, :, 1]
        e = elev(d, up)
        e_rest = float(elev(RR[sh][:, 1], up0))
        a = abd(WP[ua][:, :, 1], up, lat)
        a_rest = float(abd(RR[ua][:, 1], up0, lat0))
        target = e_rest + rhythm * (a - a_rest) + keep * (e - e.mean())
        delta = np.radians(target - e)
        ax = np.cross(d, up)
        ax /= np.linalg.norm(ax, axis=1, keepdims=True)
        for i in range(len(d)):
            WP[sh][i] = axis_angle_mat(ax[i], delta[i]) @ WP[sh][i]
        e2 = elev(WP[sh][:, :, 1], up)
        info_[sd] = dict(rest=round(e_rest, 1), before=round(float(e.mean()), 1), after=round(float(e2.mean()), 1),
                         arm_abduction=round(float(a.mean()), 1))
    print(f"  빗장뼈의 들림(도, 윗가슴 기준): {info_}")
    return info_


def amplify_arm_swing(WP, hips_pos, cfg):
    """걸을 때 위팔이 앞뒤로 흔들리는 폭을 factor배로 키운다. 걷기의 모션 캡처(35_01)는 팔을 앞뒤로 11도만
    흔들어서, 팔이 몸에 붙은 채 뻣뻣하게 보였다(이 빠르기에서 사람은 보통 20~35도). 윗가슴의 좌표에서 위팔의
    앞뒤 각도를 재서 평균에서 벗어난 만큼을 키우고, 그만큼 어깨관절을 축으로 팔 전체를 돌린다. shift(도, -가 뒤)를
    주면 흔들기의 가운데도 그만큼 옮긴다. 걷기의 모션 캡처는 팔을 앞쪽으로 치우쳐 흔들어서, 키운 팔이 뒤로 덜 갔다."""
    k = cfg.get("factor", 1.8)
    shift = math.radians(cfg.get("shift", 0.0))
    info_ = {}
    for sd in "LR":
        ua = "upper_arm." + sd
        C = WP["upper_chest"]
        fw, up, lat = C[:, :, 2], C[:, :, 1], C[:, :, 0]  # 몸통 축의 뼈: Z가 앞, Y가 위
        d = WP[ua][:, :, 1]
        phi = np.arctan2((d * fw).sum(1), -(d * up).sum(1))
        dphi = (k - 1) * (phi - phi.mean()) + shift
        # 어느 쪽으로 돌려야 앞으로 가는지 한 프레임으로 정한다.
        t = axis_angle_mat(lat[0], 0.1) @ d[0]
        sgn = 1.0 if math.atan2(t @ fw[0], -(t @ up[0])) > phi[0] else -1.0
        R = np.array([axis_angle_mat(lat[i], sgn * dphi[i]) for i in range(len(d))])
        turn_chain(WP, ua, R)
        d2 = WP[ua][:, :, 1]
        phi2 = np.arctan2((d2 * fw).sum(1), -(d2 * up).sum(1))
        info_[sd] = [round(float(np.degrees(np.ptp(phi))), 1), round(float(np.degrees(np.ptp(phi2))), 1),
                     round(float(np.degrees(phi.mean())), 1), round(float(np.degrees(phi2.mean())), 1)]
    print(f"  팔 흔들기의 폭과 중심(도, 앞뒤의 폭 전후, 중심 전후): {info_}")
    return info_


def carry_arms(WP, hips_pos, cfg):
    """뛸 때 팔을 몸의 옆에서 앞뒤로 흔들게 한다 (Claude가 정한 결정).

    뛰기의 모션 캡처(35_25)는 굽힌 아래팔을 가슴 앞에서 몸의 가운데로 모아 흔들어서, 두 주먹이 가슴 앞에서 만나는
    모양이 되었다. 힘 있게 뛰는 사람은 팔꿈치를 몸의 옆에 두고 주먹이 앞뒤로 오간다. 위팔을 어깨관절에서 abduction(도)만큼
    바깥으로 벌리고, 위팔의 축으로 external(도)만큼 바깥으로 돌려서 굽힌 아래팔이 몸의 가운데가 아니라 앞을 향하게 한다."""
    out = {}
    for sd, sg in (("L", 1.0), ("R", -1.0)):
        ua = "upper_arm." + sd
        C = WP["upper_chest"]
        fw = C[:, :, 2]  # 몸통 축의 뼈: Z가 앞
        hand0 = fk(WP, hips_pos)["hand." + sd].copy()
        ab = math.radians(cfg.get("abduction", 0.0))
        if ab:
            # 앞 축으로 돌려서 팔을 바깥(sg*X)으로: 한 프레임으로 방향을 정한다.
            d = WP[ua][0, :, 1]
            t = axis_angle_mat(fw[0], 0.05) @ d
            sgn = 1.0 if sg * t[0] > sg * d[0] else -1.0
            turn_chain(WP, ua, np.array([axis_angle_mat(fw[i], sgn * ab) for i in range(len(fw))]))
        ex = math.radians(cfg.get("external", 0.0))
        if ex:
            ax = WP[ua][:, :, 1]
            heads = fk(WP, hips_pos)
            hp = heads["hand." + sd][0] - heads[ua][0]
            t = axis_angle_mat(ax[0], 0.05) @ hp
            sgn = 1.0 if sg * t[0] > sg * hp[0] else -1.0  # 손이 바깥으로 가는 쪽
            turn_chain(WP, ua, np.array([axis_angle_mat(ax[i], sgn * ex) for i in range(len(ax))]))
        hand1 = fk(WP, hips_pos)["hand." + sd]
        out[sd] = [round(100 * float(np.mean(np.abs(hand0[:, 0] - HR["hips"][0]))), 1),
                   round(100 * float(np.mean(np.abs(hand1[:, 0] - HR["hips"][0]))), 1)]
    print(f"  손목이 몸의 가운데에서 떨어진 평균 거리(cm, 전후): {out}")
    return out


def swing_forearms(WP, hips_pos, cfg, cyclic):
    """걸을 때 팔꿈치가 위팔의 흔들림을 따라 펴지고 굽게 한다 (Claude가 정한 결정).

    걷기의 모션 캡처(35_01)는 팔꿈치를 22~35도로 늘 굽히고 걸었고, 팔 흔들기를 키울 때(amplify_arm_swing) 팔
    전체를 어깨에서 같이 돌려서 팔꿈치의 굽힘은 그대로였다. 그래서 위팔이 뒤로 가도 아래팔은 늘 앞을 향한 채,
    굽힌 팔이 한 덩어리로 흔들렸다(레고 인형의 팔처럼). 사람의 아래팔은 팔꿈치에 매달린 진자처럼 위팔보다 늦게
    따라와서, 팔이 뒤로 갈 때는 팔꿈치가 거의 펴지고(10~15도) 앞으로 올 때 굽는다(35~45도).

    위팔이 윗가슴에 대해 앞뒤로 흔들린 각도를 lag(프레임)만큼 늦춰서 0~1로 펴고, 팔꿈치의 굽힘을 min~max(도)
    사이에서 그것에 비례하게 맞춘다. 굽힘의 축은 위팔에 붙은 팔꿈치의 경첩축(굽은 프레임에서 구한 위팔의 좌표의
    축)이다. 모션 캡처의 굽힘이 이 맞춤에서 벗어나는 만큼은 keep의 비율로 남긴다."""
    n = len(hips_pos)
    m = n - 1 if cyclic else n
    lag = int(cfg.get("lag", 2))
    e0, e1 = cfg.get("min", 12.0), cfg.get("max", 40.0)
    keep = cfg.get("keep", 0.0)
    info_ = {}
    for sd in "LR":
        ua, fa = "upper_arm." + sd, "forearm." + sd
        heads = fk(WP, hips_pos)
        u = heads[fa] - heads[ua]
        f = heads["hand." + sd] - heads[fa]
        cosang = (u * f).sum(1) / np.linalg.norm(u, axis=1) / np.linalg.norm(f, axis=1)
        e = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
        C = WP["upper_chest"]
        fw, up = C[:, :, 2], C[:, :, 1]
        d = WP[ua][:, :, 1]
        phi = np.degrees(np.arctan2((d * fw).sum(1), -(d * up).sum(1)))
        # 팔꿈치의 경첩축: 프레임마다의 축을 위팔의 좌표로 옮겨서, 많이 굽은 프레임일수록 크게 쳐서 평균한다.
        ax = np.cross(u, f)
        ax /= np.linalg.norm(ax, axis=1, keepdims=True) + 1e-12
        loc = np.einsum("nji,nj->ni", WP[ua], ax)
        axl = (loc * np.sin(np.radians(e))[:, None]).sum(0)
        axl /= np.linalg.norm(axl)
        axw = np.einsum("nij,j->ni", WP[ua], axl)
        if cyclic:
            ph = np.roll(phi[:m], lag)
            ph = np.concatenate([ph, ph[:1]]) if n > m else ph
        else:
            ph = np.concatenate([np.full(lag, phi[0]), phi[:n - lag]]) if lag > 0 else phi.copy()
        s_ = (ph - ph[:m].min()) / max(np.ptp(ph[:m]), 1e-6)
        fit = e0 + (e1 - e0) * s_
        # 모션 캡처의 굽힘이 위팔의 흔들림으로 설명되지 않는 만큼(평균을 뺀 나머지의 고른 부분)
        A_ = np.stack([s_[:m], np.ones(m)], 1)
        coef = np.linalg.lstsq(A_, e[:m], rcond=None)[0]
        resid = e - (coef[0] * s_ + coef[1])
        tgt = fit + keep * resid
        delta = np.radians(tgt - e)
        R = np.array([axis_angle_mat(axw[i], delta[i]) for i in range(n)])
        turn_chain(WP, fa, R)
        heads = fk(WP, hips_pos)
        u2 = heads[fa] - heads[ua]
        f2 = heads["hand." + sd] - heads[fa]
        e2 = np.degrees(np.arccos(np.clip((u2 * f2).sum(1) / np.linalg.norm(u2, axis=1) / np.linalg.norm(f2, axis=1), -1, 1)))
        info_[sd] = dict(before=[round(float(e.min()), 1), round(float(e.max()), 1)],
                         after=[round(float(e2.min()), 1), round(float(e2.max()), 1)])
    print(f"  팔꿈치의 굽힘(도, 가장 작은 값과 큰 값): {info_}")
    return info_


def open_elbows(WP, hips_pos, cfg):
    """팔꿈치의 평균 굽힘을 mean(도)으로 맞춘다. 뛰기의 모션 캡처(35_25)는 팔꿈치를 평균 115도(101~133도) 굽혀서,
    주먹이 어깨 가까이 올라와 가슴을 파고들었다(달리는 사람은 보통 80~100도). 프레임마다 위팔과 아래팔이 이루는
    면의 수직축으로 아래팔과 손을 같은 각도만큼 펴서, 팔꿈치의 움직임은 그대로 두고 평균만 옮긴다."""
    heads = fk(WP, hips_pos)
    info_ = {}
    for sd in "LR":
        ua = heads["forearm." + sd] - heads["upper_arm." + sd]
        fa = heads["hand." + sd] - heads["forearm." + sd]
        cosang = (ua * fa).sum(1) / np.linalg.norm(ua, axis=1) / np.linalg.norm(fa, axis=1)
        ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
        d = math.radians(cfg.get("mean", 95.0) - float(ang.mean()))
        ax = np.cross(ua, fa)
        ax /= np.linalg.norm(ax, axis=1, keepdims=True) + 1e-9
        R = np.array([axis_angle_mat(ax[i], d) for i in range(len(ax))])
        turn_chain(WP, "forearm." + sd, R)
        info_[sd] = [round(float(ang.mean()), 1), round(float(ang.mean()) + math.degrees(d), 1)]
    print(f"  팔꿈치의 평균 굽힘(도): {info_}")
    return info_


# 팔이 몸을 뚫지 않게 하기: 메시를 뼈대의 자세로 직접 굽혀서 잰다.
_ARM = None
_ARM_CACHE = {}


def _arm_setup(arm_max=None):
    """arm_max: 장애물로 잡는 살의 팔 가중치의 상한(동작마다 다를 수 있다). None이면 한 뼈에만 묶인 살만 잡는다."""
    global _ARM
    if arm_max in _ARM_CACHE:
        _ARM = _ARM_CACHE[arm_max]
        return _ARM
    body = bpy.data.objects[NAME]
    me = body.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    gname = {g.index: g.name for g in body.vertex_groups}
    nb = 4
    bi = np.zeros((len(co), nb), int)
    bw = np.zeros((len(co), nb))
    for v in me.vertices:
        gs = sorted(((g.weight, gname[g.group]) for g in v.groups if gname.get(g.group) in BL), reverse=True)[:nb]
        for k, (w, nm) in enumerate(gs):
            bi[v.index, k] = ORDER.index(nm)
            bw[v.index, k] = w
    bw /= np.maximum(bw.sum(1, keepdims=True), 1e-9)

    def part(nm):
        if nm[-2:] in (".L", ".R"):
            base = nm.split(".")[0]
            if base in ("upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand", "thumb", "index", "middle",
                        "ring", "pinky"):
                return "arm" + nm[-1]
            if base in ("thigh", "shin", "foot", "toe"):
                return "leg" + nm[-1]
        return "torso"
    plabel = np.array([part(nm) for nm in ORDER])
    PW = {p: (bw * (plabel[bi] == p)).sum(1) for p in ("torso", "armL", "armR", "legL", "legR")}
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles])
    obst = {}
    # 장애물로 잡는 높이(키에 대한 비율). 넓적다리는 손이 지나가는 높이(엉덩관절 아래 15 cm쯤)까지 잡아야 한다.
    # 0.45였을 때는 걷기에서 팔꿈치가 펴진 채 뒤로 간 손의 엄지가 넓적다리(바닥에서 0.80~0.86 m)를 뚫었다.
    z0, z1 = MC.get("arm_clear", {}).get("obstacle_z", [0.45, 0.86])
    zc = co[tri][:, :, 2].mean(1)
    in_z = (zc > z0 * H) & (zc < z1 * H)
    if arm_max is None:
        for p in ("torso", "legL", "legR"):
            obst[p] = tri[(PW[p][tri] > 0.98).all(1) & in_z]
    else:
        # 팔 뼈가 거의 움직이지 않는 살(세 꼭짓점 모두 팔의 가중치가 arm_max 미만)을 모두 장애물로 잡는다. 한 뼈에만
        # 묶인 살(0.98 넘게)만 잡으면, 골반과 넓적다리 뼈가 함께 움직이는 엉덩이의 옆면과 허리의 옆면이 빠져서,
        # 걷기에서 뒤로 간 손의 엄지가 엉덩이를 11 mm, 아래팔이 허리를 6 mm 뚫었다.
        obst["body"] = tri[((PW["armL"] + PW["armR"])[tri] < arm_max).all(1) & in_z]
    # 겨드랑이 둘레(어깨관절에서 axilla(m) 안)는 뺀다. A 자세에서 팔을 내리면 위팔의 안쪽이 어깨관절을 축으로 돌면서
    # 몸통 속으로 5~6 cm 들어가는데, 이것은 팔을 벌려서 풀 일이 아니라 겨드랑이의 살이 접히는 일이다(rig.py의
    # 겨드랑이 가중치). 팔 전체를 벌려서 빼내면 팔이 30도씩 벌어진다.
    ax_r = MC.get("arm_clear", {}).get("axilla", 0.12)
    arm_v = {sd: np.nonzero((PW["arm" + sd] > 0.98) & (np.linalg.norm(co - HR["upper_arm." + sd], axis=1) > ax_r))[0]
             for sd in "LR"}
    # 꼭짓점마다 몸에서 떨어져야 하는 거리: 위팔은 광배근과 가슴의 살을 눌러도 되므로 음수(press, 눌러도 되는
    # 깊이)이고, 아래팔과 손은 margin만큼 떨어진다. 위팔뼈에 묶인 몫으로 둘 사이를 섞는다.
    ua_w = {sd: (bw * np.isin(bi, [ORDER.index(nm) for nm in ("upper_arm." + sd, "upper_arm_twist." + sd)
                                    if nm in BL])).sum(1) for sd in "LR"}
    # 팔꿈치에서 돌릴 때 재는 꼭짓점: 아래팔의 아래쪽 절반, 손, 손가락 (위팔뼈에 묶인 몫이 없는 곳)
    hand_v = {sd: np.nonzero((PW["arm" + sd] > 0.98) & (ua_w[sd] < 0.01) &
                             (np.linalg.norm(co - HR["forearm." + sd], axis=1) >
                              0.5 * np.linalg.norm(HR["hand." + sd] - HR["forearm." + sd])))[0] for sd in "LR"}
    _ARM = dict(co=co, bi=bi, bw=bw, obst=obst, arm_v=arm_v, ua_w=ua_w, hand_v=hand_v)
    _ARM_CACHE[arm_max] = _ARM
    return _ARM


def _skin(WP, heads, f, vids):
    S = _ARM
    R = np.stack([WP[bn][f] @ RR[bn].T for bn in ORDER])
    t = np.stack([heads[bn][f] for bn in ORDER]) - np.einsum("bij,bj->bi", R, np.stack([HR[bn] for bn in ORDER]))
    bi, bw, co = S["bi"][vids], S["bw"][vids], S["co"][vids]
    p = np.einsum("vkij,vj->vki", R[bi], co) + t[bi]
    return (p * bw[..., None]).sum(1)


def clear_arms(WP, hips_pos, cfg, cyclic):
    """팔이 몸통과 넓적다리를 뚫지 않게 어깨관절에서 팔을 돌린다.

    팔의 방향은 모션 캡처의 사람을 따르는데, 주인공은 그 사람보다 광배근과 가슴이 두꺼워서 늘어뜨린 팔의 안쪽이
    가슴의 옆면을 뚫고(서 있기와 걷기의 모든 프레임), 뛸 때 굽힌 아래팔이 가슴 앞을 지나며 가슴을 뚫었다.
    프레임마다 메시를 뼈대의 자세로 굽혀서, 팔의 꼭짓점이 몸통이나 넓적다리의 겉면 안쪽(margin 안)에 있으면
    겉면의 법선 쪽으로 밀어내는 가장 작은 어깨의 회전을 최소제곱으로 구한다(몇 번 되풀이). 구한 회전은 시간에
    따라 고르게 해서 떨리지 않게 하고, 고른 뒤에 남은 것을 한 번 더 푼다."""
    from mathutils.bvhtree import BVHTree
    from scipy.ndimage import gaussian_filter1d
    S = _arm_setup(cfg.get("obstacle_arm_max"))
    n = len(hips_pos)
    margin = cfg.get("margin", 0.004)
    lam = cfg.get("lambda", 0.005)
    reach = cfg.get("reach", 0.05)
    step = int(cfg.get("vertex_step", 2))
    obst_tri = np.concatenate(list(S["obst"].values()))
    ov = np.unique(obst_tri)
    remap = np.full(len(S["co"]), -1)
    remap[ov] = np.arange(len(ov))
    tri_l = remap[obst_tri].tolist()

    def solve(frames, it_max, root="upper_arm"):
        """root가 upper_arm이면 어깨관절에서 팔 전체를, forearm이면 팔꿈치에서 아래팔과 손을 돌린다."""
        heads = fk(WP, hips_pos)
        W = {sd: np.zeros((n, 3)) for sd in "LR"}
        worst = {sd: 0.0 for sd in "LR"}
        for f in frames:
            P = _skin(WP, heads, f, ov)
            tree = BVHTree.FromPolygons(P.tolist(), tri_l, all_triangles=True)
            for sd in "LR":
                vids = S["arm_v"][sd][::step] if root == "upper_arm" else S["hand_v"][sd]
                X = _skin(WP, heads, f, vids)
                mg = margin * (1 - S["ua_w"][sd][vids]) - cfg.get("press", 0.025) * S["ua_w"][sd][vids]
                piv = heads[root + "." + sd][f]
                Rt = np.eye(3)
                for it in range(it_max):
                    Y = piv + (X - piv) @ Rt.T
                    rows, rhs, dep = [], [], 0.0
                    for y, mgi in zip(Y, mg):
                        hit = tree.find_nearest(y, reach)
                        if hit[0] is None:
                            continue
                        loc, nrm = np.array(hit[0]), np.array(hit[1])
                        dv = y - loc
                        s = float(dv @ nrm)
                        # 잘라 낸 겉면의 가장자리 근처에서는 가장 가까운 점의 법선이 안팎을 잘못 알려 준다.
                        # 겉면에 거의 수직으로 떨어진 점만 믿는다.
                        if s < 0 and s / max(np.linalg.norm(dv), 1e-9) > -0.9:
                            continue
                        if s < mgi:
                            r = y - piv
                            rows.append(np.cross(r, nrm))
                            rhs.append(mgi - s)
                            dep = max(dep, mgi - s)
                    if it == 0:
                        worst[sd] = max(worst[sd], dep)
                    if not rows:
                        break
                    A_ = np.array(rows)
                    b_ = np.array(rhs)
                    # 축마다 다르게 막는다: 앞뒤로 흔드는 축(윗가슴의 가로축)은 팔 흔들기를 지키려고 가장 덜 돌고,
                    # 옆으로 벌리는 축(앞뒤축)은 가장 쉽게 돈다. 팔의 축으로 비트는 것은 그 사이다.
                    C = WP["upper_chest"][f]
                    ua_ax = WP[root + "." + sd][f][:, 1]
                    Bx = np.stack([C[:, 0], C[:, 2], ua_ax], 1)  # 가로축, 앞뒤축, 팔의 축 (열)
                    reg = np.diag([cfg.get("w_swing", 20.0), cfg.get("w_abduct", 1.0), cfg.get("w_twist", 3.0)])
                    Mreg = np.linalg.inv(Bx).T @ reg @ np.linalg.inv(Bx)
                    w = np.linalg.solve(A_.T @ A_ / len(rows) + lam * Mreg, A_.T @ b_ / len(rows))
                    ang_ = np.linalg.norm(w)
                    if ang_ > math.radians(8):
                        w *= math.radians(8) / ang_
                    Rt = axis_angle_mat(w / max(np.linalg.norm(w), 1e-12), float(np.linalg.norm(w))) @ Rt \
                        if np.linalg.norm(w) > 1e-9 else Rt
                q = Matrix(Rt.tolist()).to_quaternion()
                W[sd][f] = np.array(q.axis) * q.angle
        return W, worst

    def apply(W, smooth, root="upper_arm"):
        for sd in "LR":
            w = W[sd]
            if smooth:
                md = "wrap" if cyclic else "nearest"
                w = gaussian_filter1d(w[:n - 1] if cyclic else w, smooth, axis=0, mode=md)
                if cyclic:
                    w = np.vstack([w, w[:1]])
            R = np.array([axis_angle_mat(v / max(np.linalg.norm(v), 1e-12), float(np.linalg.norm(v)))
                          if np.linalg.norm(v) > 1e-9 else np.eye(3) for v in w])
            turn_chain(WP, root + "." + sd, R)
            W[sd] = w
        return W

    def widen(W):
        # 고르게 할 때 줄어드는 만큼을 미리 키운다: 이웃 프레임에서 가장 큰 회전을 쓴다.
        from scipy.ndimage import maximum_filter1d
        for sd in "LR":
            mag = np.linalg.norm(W[sd], axis=1)
            big = maximum_filter1d(mag, 3, mode="wrap" if cyclic else "nearest")
            W[sd] = W[sd] * (big / np.maximum(mag, 1e-9))[:, None] * (mag > 1e-9)[:, None] + \
                W[sd] * (mag <= 1e-9)[:, None]
        return W

    frames = list(range(n - 1 if cyclic else n))
    W1, worst0 = solve(frames, int(cfg.get("iterations", 4)))
    W1 = widen(W1)
    heads0 = fk(WP, hips_pos)
    W1 = apply(W1, cfg.get("smooth", 1.5))
    # 팔꿈치에서 손을 되돌린다: 어깨에서 팔 전체를 돌리면 손이 넓적다리에서 멀리 벌어진다. 근육이 큰 사람이 팔을
    # 늘어뜨리면 위팔은 광배근에 얹혀 벌어지지만, 아래팔은 팔꿈치에서 다시 안으로 들어와서 손이 넓적다리 가까이에
    # 온다. 아래팔을 팔꿈치에서 돌려서 손목이 벌어진 거리의 hand_back만큼을 되돌린다. 되돌린 뒤에 아래팔과 손이
    # 다시 몸을 뚫으면 아래의 둘째 풀이가 고친다.
    hb = cfg.get("hand_back", 0.0)
    if hb > 0:
        heads1 = fk(WP, hips_pos)
        for sd in "LR":
            fa, hd = "forearm." + sd, "hand." + sd
            E1, W1p, W0p = heads1[fa], heads1[hd], heads0[hd]
            want = W1p + hb * (W0p - W1p)
            R = np.array([rot_between(W1p[i] - E1[i], want[i] - E1[i]) for i in range(n)])
            turn_chain(WP, fa, R)
    W2, worst1 = solve(frames, 2)
    # 둘째 풀이도 시간에 따라 고른다. 고르지 않으면 프레임마다 따로 구한 작은 회전이 그대로 들어가서, 앞에서 보면
    # 팔이 한 프레임에 1~2 cm씩 좌우로 떨렸다(걷기의 손목).
    sm2 = cfg.get("smooth2", 0)
    apply(widen(W2) if sm2 else W2, sm2)
    # 셋째 풀이: 남은 손과 아래팔을 팔꿈치에서 돌려서 뺀다. 걷기에서 팔꿈치가 펴진 채 뒤로 간 손의 엄지가 넓적다리를
    # 스쳤는데, 어깨에서 팔 전체를 돌려 손끝 하나를 빼면 팔이 크게 벌어진다.
    if cfg.get("hand_pass", False):
        W3, _ = solve(frames, 3, "forearm")
        apply(widen(W3), sm2 or 1.5, "forearm")
    _, worst2 = solve(frames, 1) if os.environ.get("ARM_CHECK") else (None, {})
    deg = {sd: round(float(np.degrees(np.linalg.norm(W1[sd] , axis=1)).max()), 1) for sd in "LR"}
    print(f"  팔이 몸을 뚫은 가장 깊은 곳(mm): {({k: round(1000 * v, 1) for k, v in worst0.items()})} → "
          f"고르게 한 뒤 {({k: round(1000 * v, 1) for k, v in worst1.items()})}; 어깨를 돌린 가장 큰 각도 {deg}도"
          + (f"; 마지막 {({k: round(1000 * v, 1) for k, v in worst2.items()})}" if worst2 else ""))
    return dict(depth_mm_before={k: round(1000 * v, 1) for k, v in worst0.items()},
                depth_mm_after_smooth={k: round(1000 * v, 1) for k, v in worst1.items()}, max_turn_deg=deg)



results = {}
for clip in MC["clips"]:
    WP, hips_pos, heads, meta = retarget(clip)
    if clip.get("symmetry") and clip.get("kind") == "cycle":
        WP, hips_pos, meta["contact"], meta["symmetry"] = symmetrize_cycle(WP, hips_pos, meta["contact"],
                                                                           clip["symmetry"])
        heads = fk(WP, hips_pos)
    # 이동의 빠르기: 제자리 동작에서 땅을 디딘 발이 뒤로 가는 빠르기와 같아야 게임에서 발이 미끄러지지 않는다.
    # 골반의 이동을 비율로 줄인 값 대신, 디딘 발이 실제로 뒤로 가는 빠르기(중앙값)를 쓴다.
    if clip.get("kind") == "cycle":
        n = len(hips_pos)
        vys = []
        for sd in "LR":
            z = heads["toe." + sd][:, 2]
            on = z < z.min() + 0.02
            vy = np.diff(heads["toe." + sd][:, 1]) * FPS
            vys.append(vy[on[1:] & on[:-1]])
        vys = np.concatenate(vys)
        if len(vys) > 3:
            meta["speed_from_hips"] = meta["speed"]
            meta["speed"] = round(float(np.median(vys)), 3)  # 발이 +Y(뒤)로 가는 빠르기 = 몸이 -Y로 가는 빠르기
            print(f"  디딘 발에서 잰 빠르기 {meta['speed']:.2f} m/s (골반에서 잰 값 {meta['speed_from_hips']:.2f})")
        if clip.get("speed_scale", 1.0) != 1.0:
            # speed_scale: 디딘 발을 묶을 빠르기를 이 배로 바꾼다. 발에서 잰 빠르기가 다리의 흔들림보다 빠르면, 발 고정이
            # 디딘 발을 그만큼 더 뒤로 끌어서 뒤에 남은 다리가 곧게 펴진 채 지나치게 뒤로 뻗는다.
            meta["speed"] = round(meta["speed"] * clip["speed_scale"], 3)
            print(f"  발을 묶을 빠르기를 {clip['speed_scale']}배로: {meta['speed']:.2f} m/s")
    if clip.get("stride"):
        meta["stride"] = lengthen_stride(WP, hips_pos, clip["stride"], len(hips_pos) - 1)
        meta["speed"] = round(meta["speed"] * clip["stride"].get("scale", 1.0), 3)
        print(f"  앞으로 가는 빠르기 {meta['speed']:.2f} m/s, 걸음의 빈도 분당 {120 / ((len(hips_pos) - 1) / FPS):.0f}")

    def slip(WP, hips_pos):
        """닿은 점(발꿈치, 발볼, 발끝 가운데 낮은 점)이 땅에 닿은 동안의 가로 빠르기(평균, m/s)와 땅에 박힌 깊이(m).
        디딘 동안은 닿은 점을 한 자리에 묶으므로 중앙값은 0이 되어서, 묶는 점이 바뀌는 순간까지 드러나는 평균을 쓴다."""
        heads = fk(WP, hips_pos)
        n = len(hips_pos)
        travel = np.outer(np.arange(n) / FPS, np.array([0.0, -meta["speed"], 0.0]))
        vs, pen = [], 0.0
        for sd in "LR":
            sp = sole_points(WP, heads, sd)
            piv = np.argmin(sp[:, :, 2], 1)
            pz = sp[:, :, 2].min(1)
            pw = sp[np.arange(n), piv] + travel
            on = pz < 0.012
            same = (piv[1:] == piv[:-1]) & on[1:] & on[:-1]
            vs.append(np.linalg.norm(np.diff(pw[:, :2], axis=0), axis=1)[same] * FPS)
            if os.environ.get("SLIP_DEBUG"):
                vv = np.linalg.norm(np.diff(pw[:, :2], axis=0), axis=1) * FPS
                print("   SLIP", sd, [(int(i), int(piv[i]), round(float(vv[i]), 2)) for i in np.nonzero(same)[0]])
            pen = max(pen, float(-pz.min()))
        v = np.concatenate(vs)
        return (round(float(np.mean(v)), 3) if len(v) else None), round(pen, 3)
    cyc = clip.get("kind") in ("cycle", "idle")
    plant_saved = dict(PLANT)
    PLANT.update(clip.get("plant", {}))  # 동작마다 발 고정의 설정을 바꿀 수 있다
    if clip.get("smooth"):
        WP, hips_pos, meta["smooth"] = smooth_motion(WP, hips_pos, clip["smooth"], cyc)
    if clip.get("stance"):
        WP, hips_pos, meta["stance"] = stand_upright(WP, hips_pos, clip["stance"])
    if clip.get("pelvis"):
        meta["pelvis"] = settle_pelvis(WP, clip["pelvis"])
    if clip.get("sway"):
        meta["sway"] = sway_trunk(WP, hips_pos, clip["sway"], len(hips_pos) - 1 if cyc else len(hips_pos))
    if clip.get("bounce"):
        meta["bounce"] = damp_bounce(hips_pos, clip["bounce"], len(hips_pos) - 1 if cyc else len(hips_pos))
    if clip.get("step_width"):
        meta["step_width"] = widen_steps(WP, hips_pos, meta["contact"], clip["step_width"],
                                         len(hips_pos) - 1 if cyc else len(hips_pos))
    if clip.get("neck"):
        meta["neck"] = straighten_neck(WP, hips_pos, clip["neck"])
    if clip.get("gaze"):
        meta["gaze"] = level_gaze(WP, clip["gaze"])
    if MC.get("clavicle") and clip.get("clavicle", True):
        meta["clavicle"] = settle_clavicles(WP, MC["clavicle"])
    if clip.get("arm_swing"):
        meta["arm_swing"] = amplify_arm_swing(WP, hips_pos, clip["arm_swing"])
    if clip.get("arm_carry"):
        meta["arm_carry"] = carry_arms(WP, hips_pos, clip["arm_carry"])
    if clip.get("forearm_swing"):
        meta["forearm_swing"] = swing_forearms(WP, hips_pos, clip["forearm_swing"], cyc)
    if clip.get("elbow"):
        meta["elbow"] = open_elbows(WP, hips_pos, clip["elbow"])
    if clip.get("foot_toe_out") is not None:
        meta["foot_toe_out"] = aim_toes(WP, hips_pos, clip["foot_toe_out"])
    if clip.get("plant_feet", True):
        before = slip(WP, hips_pos)
        WP, hips_pos = plant_feet(WP, hips_pos, meta["speed"], meta.pop("contact"),
                                  cyclic=clip.get("kind") in ("cycle", "idle"))
        after = slip(WP, hips_pos)
        meta["foot_slip_m_s"], meta["foot_penetration_m"] = after
        meta["before_plant"] = dict(foot_slip_m_s=before[0], foot_penetration_m=before[1])
        print(f"  디딘 발의 미끄러짐 {before[0]} → {after[0]} m/s, 땅에 박힌 깊이 {before[1]} → {after[1]} m")
    if clip.get("foot_toe_out") is not None:
        # 발을 묶으면 디딘 프레임이 조금 바뀌어서 평균이 1~2도 어긋난다. 묶은 뒤에 한 번 더 맞춘다. 발목을 중심으로
        # 모든 프레임에서 같은 각도만큼 돌리므로, 디딘 발이 미끄러지는 양은 거의 바뀌지 않는다(아래에서 다시 잰다).
        meta["foot_toe_out_after_plant"] = aim_toes(WP, hips_pos, clip["foot_toe_out"])
        if clip.get("plant_feet", True):
            meta["foot_slip_m_s"], meta["foot_penetration_m"] = slip(WP, hips_pos)
            print(f"  발끝을 맞춘 뒤 디딘 발의 미끄러짐 {meta['foot_slip_m_s']} m/s, 땅에 박힌 깊이 {meta['foot_penetration_m']} m")
    if clip.get("breath"):
        meta["breath"] = breathe(WP, hips_pos, clip["breath"], clip.get("kind") in ("cycle", "idle"))
    if MC.get("arm_clear") and clip.get("arm_clear", True):
        ac = clip.get("arm_clear")
        meta["arm_clear"] = clear_arms(WP, hips_pos, {**MC["arm_clear"], **(ac if isinstance(ac, dict) else {})}, cyc)
    if PT and PTC.get("enabled", True):
        WP, meta["ponytail"] = swing_ponytail(WP, hips_pos, meta.get("speed", 0.0) if clip.get("kind") == "cycle"
                                              else 0.0, clip.get("kind") in ("cycle", "idle"))
    PLANT.clear()
    PLANT.update(plant_saved)
    if MC.get("upper_arm_twist"):
        meta["upper_arm_twist"] = split_twist(WP, MC["upper_arm_twist"])
    to_action(clip["name"], WP, hips_pos)
    if clip.get("blink") and body_keys() is not None:
        meta["blink_s"] = blink_action(clip["name"], len(hips_pos), clip["blink"])
    if os.environ.get("CHECK"):
        # 키프레임으로 옮긴 결과가 이 스크립트의 계산과 같은지 확인한다.
        ad = rig.animation_data
        for t in ad.nla_tracks:
            t.mute = True
        act = bpy.data.actions[clip["name"]]
        ad.action = act
        if len(act.slots):
            ad.action_slot = act.slots[0]
        hd = fk(WP, hips_pos)
        worst = {}
        for i in range(0, len(hips_pos), max(1, len(hips_pos) // 6)):
            bpy.context.scene.frame_set(i + 1)
            for bn in ("hips", "thigh.L", "shin.L", "foot.L", "toe.L", "hand.R", "head"):
                d = np.linalg.norm(np.array(rig.pose.bones[bn].head) - hd[bn][i])
                worst[bn] = max(worst.get(bn, 0), d)
        print("  확인(뼈의 머리의 차이, m):", {k: round(v, 4) for k, v in worst.items()})
        ad.action = None
        for t in ad.nla_tracks:
            t.mute = False
    results[clip["name"]] = meta
scene = bpy.context.scene
scene.render.fps = FPS
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
bpy.ops.wm.save_as_mainfile(filepath=blend)
info["motion"] = results
json.dump(info, open(os.path.join(OUT, "analysis.json"), "w"), indent=1)
