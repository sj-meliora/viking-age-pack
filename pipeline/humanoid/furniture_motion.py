"""가구를 쓰는 동작: 앉기, 앉아 있기, 일어서기, 눕기, 누워 있기, 일어나기 (#47)

실행: python3 pipeline/humanoid/furniture_motion.py pipeline/characters/hero.json <출력 폴더>

motion.py까지 마친 <출력 폴더>/<이름>.blend를 읽어서, 동작을 <출력 폴더>/<이름>-use.blend에 저장한다. 원래의 blend는
바꾸지 않는다. 값은 설정의 furniture에 있고, 없으면 아래의 기본값을 쓴다.

- 앉기와 일어서기의 몸통과 팔은 모션 캡처(CMU 143_18)를 motion.py와 같은 방법으로 옮긴 것이다. 두 발은 서 있기의
  자리에 묶고, 골반은 앉는 면의 높이에 맞춘다. 그래서 서 있기에서 그대로 이어진다.
- 앉아 있는 자세는 손을 넓적다리에 얹은 자세(CMU 14_31의 몸통)이고, 숨만 쉰다.
- 눕기는 맞는 기록이 없어서(CMU의 눕기는 모두 바닥에 눕는다) 열쇠 자세를 손으로 잡아서 부드럽게 잇는다. 침대의 옆
  판자에 걸터앉아 몸을 돌리며 다리를 하나씩 올리고, 뒤로 기대어 눕는다. 일어나기는 이것을 거꾸로 한다.

좌표: 원점은 서 있을 때의 두 발 사이이고, 인물은 -Y를 본다. 의자와 침대는 등 뒤(+Y)에 있다. 침대의 머리는 인물의 왼쪽(+X)이다.
게임이 쓰는 자리(원점에서 앉는 면의 가운데나 침대의 가운데까지)를 <출력 폴더>/furniture-motion.json에 적는다.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "motion.py")
CFG, OUT_ = sys.argv[1:3]
sys.argv = ["motion.py", CFG, OUT_, "body"]
exec(compile(open(LIB).read().split("\nresults = {}\n")[0], LIB, "exec"), globals())   # motion.py의 함수를 그대로 쓴다

C = dict(seat=0.45, bed_edge=0.50, bed_top=0.476, press=0.010, knee_out=9.0, lean_keep=[0.72, 0.35], slow=1.3,
         bed=dict(inner=0.075, lie=0.444, hips_x=0.03, width=1.55))
C.update(cfg.get("furniture", {}))
X, Y, Z = np.eye(3)
up3 = np.array([0.0, 0.0, 1.0])
L1 = {s: np.linalg.norm(HR["shin." + s] - HR["thigh." + s]) for s in "LR"}
L2 = {s: np.linalg.norm(HR["foot." + s] - HR["shin." + s]) for s in "LR"}
A1 = {s: np.linalg.norm(HR["forearm." + s] - HR["upper_arm." + s]) for s in "LR"}
A2 = {s: np.linalg.norm(HR["hand." + s] - HR["forearm." + s]) for s in "LR"}
SG = dict(L=1.0, R=-1.0)


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def frame_of(d, p):
    """d를 Y축으로, p에 가까운 방향을 Z축으로 하는 회전."""
    d = d / np.linalg.norm(d); p = p - (p @ d) * d; p = p / np.linalg.norm(p)
    return np.stack([np.cross(d, p), d, p], 1)


def aim(bn, tip, d, p, p0):
    """쉬는 자세에서 bn → tip을 향하고 p0 쪽으로 굽는 마디를, d를 향하고 p 쪽으로 굽게 돌린 세계의 회전."""
    return frame_of(d, p) @ frame_of(HR[tip] - HR[bn], p0).T @ RR[bn]


def bend(a, b, h, e, l1, l2, p):
    d = e - h; n = min(np.linalg.norm(d), 0.9995 * (l1 + l2)); u = d / np.linalg.norm(d)
    p = p - (p @ u) * u; p = p / np.linalg.norm(p); c = np.clip((l1 ** 2 + n ** 2 - l2 ** 2) / (2 * l1 * n), -1, 1)
    return h + l1 * (c * u + np.sqrt(1 - c * c) * p), h + u * n


PALM = {s: TP["hand." + s].T @ -Z for s in "LR"}    # T 자세에서 손바닥은 바닥을 본다: 손의 좌표로 적은 손바닥의 방향
FOOT0 = {s: TP["foot." + s].T for s in "LR"}


def follow(P, bn):
    """부모를 따라가는 뼈 (쉬는 자세의 상대 회전)."""
    P[bn] = P[PAR[bn]] @ (RR[PAR[bn]].T @ RR[bn])


CURL = MC.get("hands", HANDS)["relaxed"]
OPEN = {k: tuple(0.25 * a for a in v) for k, v in CURL.items()}


class Pose:
    """한 프레임의 자세를 관절의 자리와 방향으로 적은 것. 숫자로만 되어 있어서 두 자세의 사이를 그대로 이을 수 있다."""
    def __init__(s, **k):
        s.__dict__.update(k)

    def copy(s, **k):
        q = Pose(**{a: (dict(b) if isinstance(b, dict) else np.copy(b)) for a, b in s.__dict__.items()})
        q.__dict__.update(k)
        return q


def rx(a): return axis_angle_mat((1, 0, 0), np.radians(a))
def ry(a): return axis_angle_mat((0, 1, 0), np.radians(a))
def rz(a): return axis_angle_mat((0, 0, 1), np.radians(a))


def build(p):
    """Pose → 뼈마다의 세계의 회전. p.R: 골반의 회전(서 있을 때가 단위행렬), p.spine: 허리에서 윗가슴까지 굽히는 각도의 합
    (앞으로 굽힘, 옆으로 기울임(왼쪽이 +), 비틂), p.head: 머리의 회전(세계), p.ankle, p.knee: 발목의 자리와 무릎이 향하는 쪽,
    p.foot: 발의 회전(세계, 서 있을 때가 단위행렬), p.wrist, p.elbow: 손목의 자리와 팔꿈치가 향하는 쪽, p.palm: 손바닥이 보는 쪽,
    p.grip: 손을 편 정도(1이면 쉬는 손)."""
    P, h = {}, {}
    P["root"] = RR["root"].copy() if "root" in RR else np.eye(3)
    P["hips"] = p.R @ RR["hips"]
    acc = p.R.copy()
    for bn, k in (("spine", .38), ("chest", .34), ("upper_chest", .28)):
        f, l, t = p.spine * k
        acc = acc @ (rz(t) @ ry(l) @ rx(f))
        P[bn] = acc @ RR[bn]
    mid = np.array(Matrix(acc.tolist()).to_quaternion().slerp(Matrix(p.head.tolist()).to_quaternion(), 0.45).to_matrix())
    P["neck"] = mid @ RR["neck"]; P["head"] = p.head @ RR["head"]
    H = np.asarray(p.hips, float)

    def head_of(bn):
        if bn == "hips": return H
        q = PAR[bn]
        return head_of(q) + P[q] @ RR[q].T @ (HR[bn] - HR[q])

    for s in "LR":
        th, sh, ft, to = "thigh." + s, "shin." + s, "foot." + s, "toe." + s
        o = head_of(th); kn, an = bend(None, None, o, p.ankle[s], L1[s], L2[s], p.knee[s])
        P[th] = aim(th, sh, kn - o, p.knee[s], -Y); P[sh] = aim(sh, ft, an - kn, p.knee[s], -Y)
        P[ft] = p.foot[s] @ RR[ft]; follow(P, to)
        sd, ua, fa, tw, hd, ut = ("shoulder." + s, "upper_arm." + s, "forearm." + s, "forearm_twist." + s, "hand." + s, "upper_arm_twist." + s)
        follow(P, sd)
        o = head_of(ua); el, wr = bend(None, None, o, p.wrist[s], A1[s], A2[s], p.elbow[s])
        P[ua] = aim(ua, fa, el - o, p.elbow[s], Y); P[fa] = aim(fa, hd, wr - el, -np.asarray(p.elbow[s]), -Y)
        # 손: 아래팔을 따라 뻗고 손바닥이 palm을 본다. hand_dir을 주면 손끝이 그쪽을 향한다
        d = p.hand[s] if s in getattr(p, "hand", {}) else wr - el
        y0 = np.array([0., 1., 0.])
        P[hd] = frame_of(np.asarray(d, float), p.palm[s]) @ frame_of(y0, PALM[s]).T
        # 아래팔의 비틀림: 손이 아래팔에 대해 팔의 축으로 돈 각도의 절반
        nt = P[fa] @ (RR[fa].T @ RR[tw]); Rw = P[hd] @ (nt @ (RR[tw].T @ RR[hd])).T
        ax = P[fa][:, 1]; q = Matrix(Rw.tolist()).to_quaternion(); v = np.array(q[1:])
        a = 2 * np.arctan2(v @ ax, q[0]); a = (a + np.pi) % (2 * np.pi) - np.pi
        P[tw] = axis_angle_mat(ax, 0.5 * a) @ nt
        P[ut] = P[ua] @ (RR[ua].T @ RR[ut])
        g = float(p.grip)
        for fn in CURL:
            for k in range(3):
                bn = f"{fn}.0{k + 1}.{s}"; ang = g * CURL[fn][k] + (1 - g) * OPEN[fn][k]
                follow(P, bn); P[bn] = P[bn] @ axis_angle_mat((1, 0, 0), np.radians(ang))
    for bn in ORDER:
        if bn not in P: follow(P, bn)
    return P, H


def read_action(name, f):
    ad = rig.animation_data
    for t in ad.nla_tracks: t.mute = True
    act = bpy.data.actions[name]; ad.action = act
    if len(act.slots): ad.action_slot = act.slots[0]
    bpy.context.scene.frame_set(f); bpy.context.view_layer.update()
    P = {bn: np.array(rig.pose.bones[bn].matrix.to_3x3()) for bn in ORDER}; H = np.array(rig.pose.bones["hips"].head)
    ad.action = None
    return P, H


def heads1(P, H):
    return {k: v[0] for k, v in fk({b: m[None] for b, m in P.items()}, H[None]).items()}


def mix(Pa, Pb, t):
    return {bn: slerp_mat(Pa[bn], Pb[bn], t) for bn in ORDER}


def pose_of(P, H):
    """뼈의 회전을 Pose로 읽는다 (서 있기의 첫 프레임을 눕기의 열쇠 자세와 잇는 데 쓴다)."""
    h = heads1(P, H)
    return h


# ------------------------------------------------ 앉는 면에 닿는 높이: 메시로 잰다
_arm_setup()
BI, BW, CO = _ARM["bi"], _ARM["bw"], _ARM["co"]
IDX = {b: i for i, b in enumerate(ORDER)}
share = lambda bones: (BW * np.isin(BI, [IDX[b] for b in bones])).sum(1)
SEAT_V = np.nonzero(share(["hips", "thigh.L", "thigh.R"]) > 0.6)[0]
BACK_V = np.nonzero((share(["hips", "spine", "chest", "upper_chest", "shoulder.L", "shoulder.R"]) > 0.6))[0]
LEG_V = {s: np.nonzero(share(["shin." + s, "foot." + s, "toe." + s]) > 0.6)[0] for s in "LR"}
HAND_V = {s: np.nonzero(share([b for b in ORDER if b.endswith("." + s) and b.split(".")[0] in ("hand", "thumb", "index", "middle", "ring", "pinky", "forearm_twist")]) > 0.6)[0] for s in "LR"}


def skin(P, H, vids):
    WPx = {b: m[None] for b, m in P.items()}; return _skin(WPx, fk(WPx, H[None]), 0, vids)


IDLE, IH = read_action("idle", 1)
I = heads1(IDLE, IH)
ANK = {s: I["foot." + s] for s in "LR"}
FEET = {s: IDLE["foot." + s] @ RR["foot." + s].T for s in "LR"}


def seated(P0, seat, lean=None, hands=True):
    """앉은 자세. P0: 몸통과 머리의 방향을 가져올 자세, seat: 앉는 면의 높이."""
    P = {b: m.copy() for b, m in P0.items()}
    # 정강이가 곧게 서거나 발목이 무릎보다 조금 앞에 있도록 골반의 앞뒤 자리를 정한다
    out = np.radians(C["knee_out"]); y = 0.0
    kn = {}
    for s in "LR":
        kn[s] = np.array([ANK[s][0] + SG[s] * 0.035, ANK[s][1] + 0.015, ANK[s][2] + L2[s] * 0.995])
    H = np.array([0.5 * (ANK["L"][0] + ANK["R"][0]), 0.0, seat + 0.10])
    for it in range(12):
        # 넓적다리의 길이로 골반의 앞뒤를, 살의 가장 낮은 곳으로 높이를 맞춘다
        ys = []
        for s in "LR":
            o = H + P["hips"] @ RR["hips"].T @ (HR["thigh." + s] - HR["hips"]); d = kn[s] - o
            ys.append(kn[s][1] + np.sqrt(max(L1[s] ** 2 - d[0] ** 2 - d[2] ** 2, 1e-6)) - o[1])
        H[1] += np.mean(ys)
        h = heads1(P, H)
        for s in "LR":
            WPx = {b: m[None].copy() for b, m in P.items()}
            o = h["thigh." + s]; pole = np.array([SG[s] * np.sin(out), -np.cos(out) * 0.2, 1.0])
            k_, a_ = bend(None, None, o, ANK[s], L1[s], L2[s], pole)
            P["thigh." + s] = aim("thigh." + s, "shin." + s, k_ - o, np.array([SG[s] * np.sin(out), 0, 1.0]), -Y)
            P["shin." + s] = aim("shin." + s, "foot." + s, a_ - k_, k_ - 0.5 * (o + a_), -Y)
            P["foot." + s] = FEET[s] @ RR["foot." + s]; P["toe." + s] = IDLE["toe." + s].copy()
        H[2] += seat - C["press"] * 0 - skin(P, H, SEAT_V)[:, 2].min()
    return P, H


def set_arm(P, H, s, wrist, pole, palm, d=None, grip=1.0):
    """팔 하나를 손목의 자리로 푼다."""
    h = heads1(P, H); ua, fa, tw, hd, ut = ("upper_arm." + s, "forearm." + s, "forearm_twist." + s, "hand." + s, "upper_arm_twist." + s)
    o = h[ua]; el, wr = bend(None, None, o, np.asarray(wrist, float), A1[s], A2[s], np.asarray(pole, float))
    P[ua] = aim(ua, fa, el - o, np.asarray(pole, float), Y); P[fa] = aim(fa, hd, wr - el, -np.asarray(pole, float), -Y)
    P[hd] = frame_of(np.asarray(wr - el if d is None else d, float), np.asarray(palm, float)) @ frame_of(np.array([0., 1., 0.]), PALM[s]).T
    nt = P[fa] @ (RR[fa].T @ RR[tw]); Rw = P[hd] @ (nt @ (RR[tw].T @ RR[hd])).T
    ax = P[fa][:, 1]; q = Matrix(Rw.tolist()).to_quaternion(); v = np.array(q[1:])
    a = 2 * np.arctan2(v @ ax, q[0]); a = (a + np.pi) % (2 * np.pi) - np.pi
    P[tw] = axis_angle_mat(ax, 0.5 * a) @ nt; P[ut] = P[ua] @ (RR[ua].T @ RR[ut])
    for fn in CURL:
        for k in range(3):
            bn = f"{fn}.0{k + 1}.{s}"; follow(P, bn)
            P[bn] = P[bn] @ axis_angle_mat((1, 0, 0), np.radians(grip * CURL[fn][k] + (1 - grip) * OPEN[fn][k]))


def hands_on_thighs(P, H, along=0.62, gap=0.012):
    """손바닥을 넓적다리에 얹는다. 손의 살이 넓적다리의 살보다 gap만큼 위에 오도록 손목의 높이를 맞춘다."""
    h = heads1(P, H)
    for s in "LR":
        a, b = h["thigh." + s], h["shin." + s]; u = (b - a) / np.linalg.norm(b - a)
        base = a + u * along * np.linalg.norm(b - a)
        d = u + np.array([-SG[s] * 0.22, 0, -0.10])
        lift = 0.10
        for it in range(6):
            w = base + np.array([SG[s] * 0.015, 0, lift]) - u * 0.07
            set_arm(P, H, s, w, [SG[s] * 0.75, 0.75, -0.35], [0, 0, -1.0], d, 0.45)
            q = skin(P, H, HAND_V[s]); T_ = skin(P, H, np.nonzero(share(["thigh." + s]) > 0.8)[0])
            near = []
            for v in q[::3]:
                m = np.hypot(T_[:, 0] - v[0], T_[:, 1] - v[1]) < 0.02
                if m.any(): near.append(v[2] - T_[m, 2].max())
            if not near: break
            lift += gap - np.percentile(near, 6)
    return P


# ------------------------------------------------ 앉기와 일어서기
def mocap(clip):
    WP, hp, heads, meta = retarget(dict(name=clip["bvh"][:-4], kind="free", bvh="pipeline/mocap/cmu/" + clip["bvh"], frames=clip["frames"], time_scale=C["slow"]))
    WP, hp, _ = smooth_motion(WP, hp, dict(sigma=1.2), False)
    return WP, hp


def at(WP, i):
    return {b: WP[b][i].copy() for b in ORDER}


def sit_clip(seat, S, HS, src, back=False):
    """서 있기의 첫 자세 → 앉은 자세(S). src: 모션 캡처의 구간. back이면 앉은 자세에서 서 있기로 간다."""
    WP, hp = src; n = len(hp)
    z = hp[:, 2]; y = hp[:, 1]
    a, b = (0, -1) if not back else (-1, 0)
    kz = np.clip((z - z[b]) / (z[a] - z[b]), -0.02, 1.02); ky = np.clip((y - y[b]) / (y[a] - y[b]), -0.05, 1.10)   # 서 있을 때 1, 앉았을 때 0
    Ps, Hs = [], []
    tt = np.arange(n) / FPS; T = tt[-1]
    f_in, f_out = (0.35, 0.75) if not back else (0.55, 0.55)
    for i in range(n):
        P = at(WP, i)
        H = np.array([HS[0] + (IH[0] - HS[0]) * kz[i], HS[1] + (IH[1] - HS[1]) * ky[i], HS[2] + (IH[2] - HS[2]) * kz[i]])
        first, last = (IDLE, S) if not back else (S, IDLE)
        w0 = 1 - ease(tt[i] / f_in); w1 = ease((tt[i] - (T - f_out)) / f_out)
        # 기록의 사람은 고개를 떨구고 깊이 숙인다. 처음과 끝의 자세를 이은 것과 섞어서 숙임을 줄인다 (Claude가 정한 결정)
        mid = mix(first, last, ease(tt[i] / T))
        for bn in ("hips", "spine", "chest", "upper_chest", "neck", "head"):
            P[bn] = slerp_mat(mid[bn], P[bn], C["lean_keep"][1 if bn in ("neck", "head") else 0])
        if w0 > 0: P = mix(P, first, w0)
        if w1 > 0: P = mix(P, last, w1)
        h = heads1(P, H); WPx = {b_: m[None].copy() for b_, m in P.items()}; hh = {k: v[None] for k, v in h.items()}
        for s in "LR":
            two_bone_ik(WPx, hh, s, ANK[s][None])
        P = {b_: m[0] for b_, m in WPx.items()}
        for s in "LR":
            P["foot." + s] = IDLE["foot." + s].copy(); P["toe." + s] = IDLE["toe." + s].copy()
        Ps.append(P); Hs.append(H)
    return Ps, np.array(Hs)


def stack(Ps):
    return {b: np.array([p[b] for p in Ps]) for b in ORDER}


def report(name, Ps, Hs, surf):
    """surf: (점들) → 그 자리의 가구의 높이(없으면 -inf). 몸이 가구를 뚫은 깊이를 잰다."""
    worst = {}
    for i in range(0, len(Ps), 2):
        for k, v in dict(seat=SEAT_V, back=BACK_V, **{"leg" + s: LEG_V[s] for s in "LR"}, **{"hand" + s: HAND_V[s] for s in "LR"}).items():
            q = skin(Ps[i], Hs[i], v); d = surf(q) - q[:, 2]
            worst[k] = max(worst.get(k, 0), float(d.max()))
    print(f"  {name}: {len(Ps)} 프레임 {len(Ps) / FPS:.2f}초, 가구를 뚫은 깊이(mm) { {k: round(1000 * v) for k, v in worst.items()} }")
    return {k: round(1000 * v) for k, v in worst.items()}


meta = {}
down_src = mocap(C.get("down", dict(bvh="143_18.bvh", frames=[60, 228])))
up_src = mocap(C.get("up", dict(bvh="143_18.bvh", frames=[250, 390])))
rest_src = mocap(C.get("rest", dict(bvh="14_31.bvh", frames=[470, 500])))
base = at(rest_src[0], len(rest_src[1]) // 2)
Q = {}
for key, seat in (("sit", C["seat"]), ("bed", C["bed_edge"])):
    S, HS = seated(base, seat)
    hands_on_thighs(S, HS)
    Q[key] = (S, HS)
    print(f"{key}: 앉은 골반 {HS.round(3)}, 발목 {ANK['L'].round(3)}")
clips = {}
S, HS = Q["sit"]
clips["sit_down"] = sit_clip(C["seat"], S, HS, down_src)
clips["sit_up"] = sit_clip(C["seat"], S, HS, up_src, True)
n = 4 * FPS + 1
clips["sit"] = ([{b: m.copy() for b, m in S.items()} for _ in range(n)], np.repeat(HS[None], n, 0))
bench = lambda q: np.where(np.abs(q[:, 1] - HS[1] - 0.01) < 0.16, C["seat"], 0.0)
for k in ("sit_down", "sit", "sit_up"):
    meta[k] = report(k, *clips[k], bench)

# ------------------------------------------------ 눕기: 열쇠 자세를 손으로 잡아 잇는다
SB, HB = Q["bed"]
YE = HB[1] + 0.01 - 0.14                 # 침대의 바깥 면
YL = YE + C["bed"]["lie"]                # 누운 몸의 가운데
XB = HB[0] + 0.10 - C["bed"]["hips_x"]   # 침대의 가운데
TOP = C["bed_top"]


def bed_surface(q):
    """침대의 높이: 바깥 판자, 이불, 베개."""
    y = q[:, 1] - YE; x = q[:, 0] - XB
    z = np.where((y > 0) & (y < C["bed"]["inner"]), C["bed_edge"], np.where((y >= C["bed"]["inner"]) & (y < C["bed"]["width"]), TOP, 0.0))
    return np.where((x > 0.70) & (y >= C["bed"]["inner"]) & (y < C["bed"]["width"]), 0.525, z)


def key(t, yaw, back, hips, spine, head, anL, anR, ftL, ftR, wrL, wrR, elL, elR, knL=(0, 0, 1), knR=(0, 0, 1), pmL=(0, 0, -1), pmR=(0, 0, -1),
        hdL=None, hdR=None, grip=0.6):
    """yaw: 골반이 오른쪽으로 돈 각도, back: 뒤로 기댄 각도, head: (돈 각도, 뒤로 기댄 각도), ft: (돈 각도, 발끝을 든 각도).
    자리는 앉은 골반(HB)의 x와 침대의 바깥 면(YE), 바닥에서 잰다."""
    o = np.array([HB[0], YE, 0.0]); V = lambda a: o + np.array(a, float)
    return dict(t=t, R=rz(-yaw) @ rx(-back), hips=V(hips), spine=np.array(spine, float), head=rz(-head[0]) @ rx(-head[1]),
                aL=V(anL), aR=V(anR), fL=rz(-ftL[0]) @ rx(-ftL[1]), fR=rz(-ftR[0]) @ rx(-ftR[1]), wL=V(wrL), wR=V(wrR),
                eL=np.array(elL, float), eR=np.array(elR, float), kL=np.array(knL, float), kR=np.array(knR, float),
                pL=np.array(pmL, float), pR=np.array(pmR, float), hL=np.array(hdL if hdL is not None else (0, 0, 0), float),
                hR=np.array(hdR if hdR is not None else (0, 0, 0), float), grip=np.array([grip], float))


hb = heads1(SB, HB); o_ = np.array([HB[0], YE, 0.0])
rel = lambda v: tuple(np.asarray(v) - o_)
wr0 = {s: rel(hb["hand." + s]) for s in "LR"}
an0 = {s: rel(ANK[s]) for s in "LR"}
hz = HB[2]; ly = C["bed"]["lie"]
KEYS = [
    key(0.00, 0, -8, rel(HB), [10, 0, 0], (0, 0), an0["L"], an0["R"], (8, 0), (-8, 0), wr0["L"], wr0["R"], (.75, .75, -.35), (-.75, .75, -.35), (.1, -.2, 1), (-.1, -.2, 1)),
    key(0.55, 22, 10, (0, .17, hz), [12, 0, 6], (30, 0), (.14, -.20, .11), (-.22, -.22, .24), (12, 0), (20, -12), (.30, .40, TOP + .075), (-.27, .10, .725), (.7, .7, .3), (-.8, .5, -.2), (.1, -.5, 1), (-.4, -.4, 1), hdL=(.5, .8, -.1), grip=.3),
    key(1.10, 55, 20, (.01, .24, hz - .005), [16, 0, 8], (62, 4), (-.08, -.24, .27), (-.60, .10, .68), (45, -14), (70, 0), (.36, .44, TOP + .075), (.02, .60, TOP + .16), (.4, .5, .6), (.3, .8, .4), (-.3, -.5, 1), (-.4, .1, 1), hdL=(.8, .5, -.1), hdR=(.7, .7, -.3), grip=.3),
    key(1.62, 80, 27, (.03, .33, hz - .02), [18, 0, 5], (84, 8), (-.52, .04, .70), (-.70, .55, TOP + .10), (75, 0), (88, 8), (.40, .30, TOP + .075), (.36, .66, TOP + .075), (.5, -.5, .6), (.5, .6, .6), (-.4, -.2, 1), (-.3, .05, 1), hdL=(.9, .2, -.1), hdR=(.9, .3, -.1), grip=.3),
    key(2.10, 90, 36, (.05, .40, hz - .035), [18, 0, 0], (90, 18), (-.68, .33, TOP + .10), (-.72, .56, TOP + .10), (92, 10), (88, 10), (.46, .20, TOP + .075), (.46, .70, TOP + .075), (.7, -.5, .4), (.7, .5, .4), (-.35, -.05, 1), (-.35, .05, 1), hdL=(.95, .0, -.1), hdR=(.95, .0, -.1), grip=.3),
    key(2.85, 90, 66, (.08, ly, hz - .055), [16, 0, 0], (90, 48), (-.72, ly - .11, TOP + .09), (-.78, ly + .11, TOP + .09), (95, 30), (85, 30), (.36, ly - .33, TOP + .07), (.36, ly + .33, TOP + .07), (.9, -.4, -.1), (.9, .4, -.1), (-.3, -.05, 1), (-.3, .05, 1), hdL=(-.95, .1, -.05), hdR=(-.95, -.1, -.05), grip=.45),
    key(3.55, 90, 88, (.10, ly, hz - .062), [2, 0, 0], (90, 74), (-.76, ly - .12, TOP + .07), (-.81, ly + .12, TOP + .07), (100, 58), (80, 58), (.24, ly - .10, TOP + .30), (.20, ly + .09, TOP + .29), (.25, -1, -.25), (.25, 1, -.25), (-.2, -.15, 1), (-.2, .15, 1), pmL=(-.15, .1, -1), pmR=(-.15, -.1, -1), hdL=(-.45, .85, -.05), hdR=(-.45, -.85, -.05), grip=.7),
    key(4.10, 90, 90, (.10, ly, hz - .065), [0, 0, 0], (90, 76), (-.775, ly - .12, TOP + .07), (-.815, ly + .13, TOP + .07), (103, 60), (77, 60), (.17, ly - .10, TOP + .24), (.13, ly + .09, TOP + .23), (.25, -1, -.25), (.25, 1, -.25), (-.2, -.15, 1), (-.2, .2, 1), pmL=(-.1, .1, -1), pmR=(-.1, -.1, -1), hdL=(-.45, .85, -.12), hdR=(-.45, -.85, -.12), grip=.7),
]


def pchip(tk, v, t):
    """단조를 지키는 3차 보간: 열쇠 사이에서 넘치지 않는다."""
    h = np.diff(tk); d = np.diff(v, axis=0) / h[:, None]; m = np.zeros_like(v)
    for i in range(1, len(tk) - 1):
        a, b = d[i - 1], d[i]; w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
        ok = a * b > 0; m[i][ok] = (w1 + w2) / (w1 / a[ok] + w2 / b[ok])
    i = min(np.searchsorted(tk, t, "right") - 1, len(tk) - 2); u = (t - tk[i]) / h[i]
    return ((1 + 2 * u) * (1 - u) ** 2 * v[i] + u * (1 - u) ** 2 * h[i] * m[i] + u * u * (3 - 2 * u) * v[i + 1] + u * u * (u - 1) * h[i] * m[i + 1])


def poses_at(ts):
    tk = np.array([k["t"] for k in KEYS]); out = []
    ch = {n: np.array([k[n] for k in KEYS]) for n in KEYS[0] if n != "t"}
    for n in ("R", "head", "fL", "fR"):
        q = mat_to_quats(ch[n])
        for i in range(1, len(q)):
            if q[i] @ q[i - 1] < 0: q[i] = -q[i]
        ch[n] = q
    for t in ts:
        v = {n: pchip(tk, c.reshape(len(tk), -1), t) for n, c in ch.items()}
        rot = lambda q: np.array(Quaternion(q / np.linalg.norm(q)).to_matrix())
        p = Pose(R=rot(v["R"]), hips=v["hips"], spine=v["spine"], head=rot(v["head"]), ankle=dict(L=v["aL"], R=v["aR"]),
                 foot=dict(L=rot(v["fL"]), R=rot(v["fR"])), knee=dict(L=v["kL"], R=v["kR"]), wrist=dict(L=v["wL"], R=v["wR"]),
                 elbow=dict(L=v["eL"], R=v["eR"]), palm=dict(L=v["pL"], R=v["pR"]), grip=v["grip"][0], hand={})
        for s in "LR":
            if np.linalg.norm(v["h" + s]) > 0.3: p.hand[s] = v["h" + s]
        out.append(p)
    return out


def settle_on_bed(ps):
    """몸이 이불에 파묻히거나 뜨지 않게 골반의 높이를 맞춘다. 프레임마다 구한 값을 시간에 따라 고르게 한다."""
    n = len(ps)
    for it in range(4):
        dz = np.zeros(n)
        for i, p in enumerate(ps):
            P, H = build(p); q = skin(P, H, np.r_[SEAT_V, BACK_V]); m = q[:, 1] > YE
            dz[i] = np.percentile((bed_surface(q) - C["press"] - q[:, 2])[m], 99.8) if m.any() else 0
        k = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2); k /= k.sum()
        dz = np.convolve(np.pad(dz, 6, mode="edge"), k, "valid")
        for i, p in enumerate(ps): p.hips = p.hips + np.array([0, 0, dz[i]])
    # 발목과 손목도 이불 위에 있게 한다
    for it in range(3):
        for part, vids in (("ankle", LEG_V), ("wrist", HAND_V)):
            for s in "LR":
                dz = np.zeros(n)
                for i, p in enumerate(ps):
                    P, H = build(p); q = skin(P, H, vids[s]); dz[i] = max(0.0, float(np.percentile(bed_surface(q) + 0.004 - q[:, 2], 99.5)))
                w = np.convolve(np.pad(dz, 4, mode="edge"), np.ones(9) / 9, "valid"); dz = np.maximum(dz, w) if it == 0 else w
                for i, p in enumerate(ps): getattr(p, part)[s] = getattr(p, part)[s] + np.array([0, 0, dz[i]])
    return ps


T_ = KEYS[-1]["t"]; ts = np.linspace(0, T_, int(round(T_ * FPS)) + 1)
ps = settle_on_bed(poses_at(ts)); Lp, Lh = [], []
for i, p in enumerate(ps):
    P, H = build(p); w = 1 - ease(ts[i] / 0.45)
    if w > 0: P = mix(P, SB, w); H = H * (1 - w) + HB * w
    Lp.append(P); Lh.append(H)
sd, sh_ = sit_clip(C["bed_edge"], SB, HB, down_src); su, suh = sit_clip(C["bed_edge"], SB, HB, up_src, True)
hold = 4                                                       # 앉아서 잠깐 멈추는 프레임
clips["bed_down"] = (sd + [SB] * hold + Lp, np.concatenate([sh_, np.repeat(HB[None], hold, 0), Lh]))
rev = np.linspace(len(Lp) - 1, 0, int(len(Lp) * 0.86)).round().astype(int)
clips["bed_up"] = ([Lp[i] for i in rev] + [SB] * hold + su, np.concatenate([np.array(Lh)[rev], np.repeat(HB[None], hold, 0), suh]))
clips["lie"] = ([{b: m.copy() for b, m in Lp[-1].items()} for _ in range(5 * FPS + 1)], np.repeat(Lh[-1][None], 5 * FPS + 1, 0))
bed_info = dict(center=[round(float(XB), 4), round(float(YE + C["bed"]["width"] / 2), 4)], edge=round(float(YE), 4), lie=[round(float(Lh[-1][0]), 3), round(float(Lh[-1][1]), 3)],
                sit_s=round((len(sd) - 1) / FPS, 3), wake_s=round(len(rev) / FPS, 3))
for k in ("bed_down", "lie", "bed_up"):
    meta[k] = report(k, *clips[k], bed_surface)

# ------------------------------------------------ 저장
H = cfg["height"]                                              # 위의 고리가 쓴 이름을 motion.py의 키로 되돌린다
for a in list(bpy.data.actions):
    if a.name in clips: bpy.data.actions.remove(a)
for k, (Ps, Hs) in clips.items():
    WP = stack(Ps); hp = Hs.copy()
    if k in ("sit", "lie"):
        meta[k + "_breath"] = breathe(WP, hp, dict(cycles=1, inhale=0.4, chest=0.35, upper_chest=0.5, shoulder=0.9), True)
    if PT:
        # 묶은 머리: 앉을 때는 흔들리고, 누우면 머리를 따라가 베개에 눌린다. 흔들림의 계산은 등이 서 있을 때만 맞는다
        tilt = np.degrees(np.arccos(np.clip((WP["head"] @ RR["head"].T)[:, 2, 2], -1, 1)))
        w = 1 - ease((tilt - 25) / 25); w[-1] = w[0] if k == "sit" else w[-1]
        if w.max() > 0:
            fol = {b: WP["head"] @ (RR["head"].T @ RR[b]) for b in PT}
            hc = np.where(w > 0)[0]
            WS = {b: m.copy() for b, m in WP.items()}
            for i in np.nonzero(w == 0)[0]:
                j = hc[np.argmin(np.abs(hc - i))]
                for b in ORDER: WS[b][i] = WS[b][j]
            hs = hp.copy(); hs[w == 0] = hp[[hc[np.argmin(np.abs(hc - i))] for i in np.nonzero(w == 0)[0]]] if (w == 0).any() else hs[w == 0]
            WS, meta[k + "_ponytail"] = swing_ponytail(WS, hs, 0.0, k == "sit")
            for b in PT:
                WP[b] = np.array([slerp_mat(fol[b][i], WS[b][i], float(w[i])) for i in range(len(w))])
    split_twist(WP, MC["upper_arm_twist"])
    to_action(k, WP, hp)
info_ = dict(seat=dict(center=[0.0, round(float(Q["sit"][1][1] + 0.01), 4)], height=C["seat"]), fps=FPS,
             clips={k: round((len(v[0]) - 1) / FPS, 3) for k, v in clips.items()}, check=meta)
info_["bed"] = bed_info
json.dump(info_, open(os.path.join(OUT, "furniture-motion.json"), "w"), indent=1, ensure_ascii=False)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, NAME + "-use.blend"))
print(json.dumps({k: v for k, v in info_.items() if k != "check"}, ensure_ascii=False))
