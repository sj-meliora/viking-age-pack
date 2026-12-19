"""튜닉 위에 허리띠를 두르고, 몸과 같은 뼈대에 묶는다.

실행: python3 pipeline/humanoid/belt.py <몸.blend> <튜닉.blend> <출력.blend> [설정.json]
- <몸.blend>는 옷을 입히기 전의 몸이다. 허리띠 밑의 튜닉을 누를 때 살 속으로 들어가지 않게 재는 데만 쓴다.
- <튜닉.blend>는 garment.py가 만든 파일이다. 허리띠는 그 안에 "belt"라는 물체로 더해지고, 허리띠 밑의 튜닉은 안으로 눌린다.
- 설정.json은 아래 C에서 바꿀 값만 준다. 값이 사전이면 그 안의 값만 바꾼다.
- 늘어진 끝은 이 스크립트에서는 튜닉의 가중치를 받는다. 뛰기에서 가죽이 줄어들므로, 이어서 belt_strap.py로 늘어진 끝에 뼈를 넣는다.

허리띠는 다섯 부분으로 만든다. 값은 옷 입은 그림(A 자세의 앞과 왼쪽 옆, T 자세의 뒤)에서 잰 것이다.
- 띠: 앞이 낮게 기운 평면 위에서 튜닉의 바깥면을 감싸는 고리. 튜닉의 단면을 볼록 껍질로 펴서, 천의 주름을 따르지 않고 팽팽하게 두른다.
- 버클: 앞 가운데의 놋쇠 틀.
- 겹친 끝: 버클을 지나 띠 위에 겹친 가죽.
- 고리: 끝이 띠를 한 번 감은 곳. 늘어진 끝은 여기서 내려온다.
- 늘어진 끝과 끝장식: 튜닉의 앞면을 따라 내려오는 가죽과, 그 끝의 놋쇠 장식.

가중치:
- 띠는 바로 밑의 튜닉에서 가중치를 받되, band_bones의 네 뼈(골반, 허리, 두 넓적다리)만 따르게 한다. 다른 뼈의 가중치는
  이 뼈들 가운데 가장 가까운 조상에게 준다. 뼈가 많으면 이웃한 꼭짓점이 서로 다른 뼈를 따라서 띠가 늘어난다.
  넓적다리의 가중치에는 band_thigh를 곱한다(1이면 띠가 늘어나고, 0이면 치맛자락이 띠를 덮는다).
- 띠 밑의 튜닉은 띠와 같은 가중치를 받고, 띠의 위아래로 weight_falloff만큼 가면서 제 가중치로 돌아온다.
  그래서 움직여도 튜닉이 띠를 뚫지 않는다.
- 버클, 겹친 끝, 고리는 띠의 가중치를 받는다. 늘어진 끝은 밑의 튜닉에서 받고, 끝장식은 휘지 않도록 한 곳의 가중치만 쓴다.

주름(folds): 띠가 천을 허리에 모아서 생기는 주름을 튜닉의 모양에 넣는다. 띠 아래는 세로로 모인 주름이고,
띠 위는 띠 위로 부푼 천과 얕은 세로 주름이다. 띠의 바깥 방향으로 천을 밀거나 당기며, 당기는 몫은 살까지의 거리에서
clear를 뺀 만큼으로 막는다. 주름은 모양에만 넣고 가중치는 바꾸지 않는다.
"""
import json
import math
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import ConvexHull

body_blend, tun_blend, out_blend = sys.argv[1:4]
C = {
    "z0": 1.081,          # 몸의 앞뒤 가운데(y=0)에서 띠의 가운데 높이 (m)
    "tilt": 0.15,         # 띠의 평면의 기울기: z = z0 + tilt * y (y+가 뒤). 앞이 뒤보다 낮다
    "h": 0.035,           # 띠의 폭
    "t": 0.004,           # 가죽의 두께
    "lift": 0.001,        # 띠의 바깥면을 튜닉의 바깥면보다 이만큼 밖에 둔다 (그림의 윤곽은 허리띠를 포함한다)
    "gap": 0.0015,        # 눌린 튜닉과 띠의 안쪽 면 사이
    "falloff": 0.012,     # 띠의 위아래로 튜닉을 누르는 힘이 사라지는 거리
    "weight_falloff": [0.012, 0.06],  # 띠의 위와 아래에서 튜닉의 가중치가 띠의 가중치에서 제 가중치로 돌아오는 거리.
                                      # 아래가 3 cm이면 넓적다리를 들 때 띠 바로 밑의 천이 짧은 거리에서 눌려, 작은 면이 뒤집혀 점처럼 보였다
    "body_clear": 0.002,  # 눌린 튜닉과 살 사이의 최소 거리
    "n_around": 128, "rows": 5,
    "r_far": 0.32,        # 단면을 재는 빛을 쏘는 거리. 손과 소매에 닿지 않을 만큼
    "weight_smooth": 6,   # 띠의 가중치를 둘레 방향으로 고르게 펴는 횟수
    "band_bones": ["hips", "spine", "thigh.L", "thigh.R"],  # 띠가 따르는 뼈. 다른 뼈의 가중치는 이 뼈들 가운데 조상에게 준다
    "band_thigh": 0.5,    # 띠의 넓적다리 가중치에 곱하는 값 (0이면 띠가 골반과 허리만 따른다)
    "buckle": {"x": -0.005, "w": 0.045, "h": 0.050, "bar": 0.007, "t": 0.005},
    "tongue": {"x1": 0.090, "w": 0.033, "tip": 0.015},
    "loop": {"x": 0.040, "w": 0.036},
    "strap": {"x": 0.035, "w": 0.034, "z1": 0.805, "smooth": 0.012, "window": 0.015, "top_blend": 0.05,
              "tunic_follow": False, "fall_x": 0.015, "fall_z": 0.01},
    "chape": {"z0": 0.790, "z1": 0.845, "w": 0.037, "t": 0.006, "point": 0.015, "rigid_blend": 0.10},
    # 허리띠가 천을 모아서 생기는 주름. 띠 아래는 세로로 모인 주름, 띠 위는 띠 위로 부푼 천과 얕은 세로 주름
    # dn: 띠 아래. 띠에서 rise 동안 커져서 peak 아래부터 decay로 줄고, 아랫단까지 floor만큼 남는다.
    #     waves는 (한 바퀴의 물결 수, 세기). drift는 내려가며 물결이 비껴가는 정도(라디안/m), mod는 둘레를 따라 세기가 바뀌는 몫.
    # up: 띠 위. 띠 위로 부푼 천(blouse, blouse_peak에서 가장 큼)과 얕은 세로 주름.
    # 면이 성기면(꼭짓점 1만 6천) 주름이 얼룩처럼 보여서, 튜닉을 꼭짓점 6만으로 만들고 낮은 물결만 쓴다.
    "folds": {"on": True, "seed": 7,
              "dn": {"amp": 0.014, "rise": 0.03, "peak": 0.04, "decay": 0.15, "floor": 0.35,
                     "waves": [[12, 1.0], [19, 0.4]], "drift": 2.0, "mod": 0.4},
              "up": {"amp": 0.007, "rise": 0.015, "decay": 0.06, "waves": [[13, 1.0], [21, 0.4]], "drift": 3.0,
                     "blouse": 0.011, "blouse_peak": 0.02},
              "clear": 0.003, "arm_w": 0.3, "smooth": 6,
              # 늘어진 끝이 덮는 앞쪽 띠 아래: 가죽이 천을 눌러 주름을 편다. 늘어진 끝의 너비에 margin을 더한 곳까지는
              # 주름의 keep만 남기고, 그 바깥 fall 동안 원래대로 돌아간다
              "strap_press": {"margin": 0.006, "fall": 0.02, "keep": 0.15}},
    "leather": [0.034, 0.016, 0.011],  # 그림의 가죽 (sRGB 52, 34, 28)을 선형으로
    "brass": [0.30, 0.19, 0.06],
}
if len(sys.argv) > 4:
    user = json.load(open(sys.argv[4]))
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(C.get(k), dict):
            C[k].update(v)
        else:
            C[k] = v

# ---- 옷을 입히기 전의 몸
bpy.ops.wm.open_mainfile(filepath=body_blend)
b0 = bpy.data.objects["hero-body"]
body_bvh = BVHTree.FromPolygons([tuple(v.co) for v in b0.data.vertices], [tuple(p.vertices) for p in b0.data.polygons])

# ---- 튜닉
bpy.ops.wm.open_mainfile(filepath=tun_blend)
rig = bpy.data.objects["rig"]
tun = bpy.data.objects["tunic"]
TV = np.array([v.co for v in tun.data.vertices])
TF = [tuple(p.vertices) for p in tun.data.polygons]
gnames = [g.name for g in tun.vertex_groups]
TW = np.zeros((len(TV), len(gnames)))
for v in tun.data.vertices:
    for g in v.groups:
        TW[v.index, g.group] = g.weight


def norm(a):
    return a / np.linalg.norm(a)


def top4(w):
    w = np.array(w, float)
    o = np.argsort(-w)
    w[o[4:]] = 0
    return w / max(w.sum(), 1e-9)


def idw_weight(bvh_faces, fi, p, verts, weights):
    """빛이 닿은 면의 꼭짓점들의 가중치를 닿은 점까지의 거리로 섞는다."""
    idx = bvh_faces[fi]
    d = np.linalg.norm(verts[list(idx)] - p, axis=1)
    k = 1.0 / np.maximum(d, 1e-5) ** 2
    return (k[:, None] * weights[list(idx)]).sum(0) / k.sum()


# ---- 띠의 평면
z0, tilt, h, t = C["z0"], C["tilt"], C["h"], C["t"]
P0 = np.array([0.0, 0.0, z0])
UP = norm(np.array([0.0, -tilt, 1.0]))   # 평면의 법선 (위쪽)
EX = np.array([1.0, 0.0, 0.0])           # 평면 안의 옆 방향 (x+는 인물의 왼쪽)
EY = norm(np.array([0.0, 1.0, tilt]))    # 평면 안의 앞뒤 방향 (y+는 뒤)
rel = TV - P0
S_ = rel @ UP
U_ = rel @ EX
W_ = rel @ EY
near = (np.abs(S_) < h / 2) & (np.abs(U_) < C["r_far"] - 0.02)
WC = 0.5 * (W_[near].min() + W_[near].max())  # 허리의 앞뒤 가운데
UC = 0.0

# ---- 허리띠가 모은 주름: 띠 아래는 세로로 모인 주름이 아래로 가며 퍼지고, 띠 위는 천이 띠 위로 조금 부푼다.
# 띠의 평면에서 잰 높이(s)와 둘레의 각(θ)으로 무늬를 정하고, 튜닉을 띠의 바깥 방향으로 밀거나 당긴다.
# 안으로 당길 때는 살에서 clear보다 가까워지지 않게 줄인다. 띠 밑(띠의 폭)에는 주름을 넣지 않는다(띠가 누른다).
FO = C["folds"]
if FO["on"]:
    rng = np.random.default_rng(FO["seed"])
    def make_waves(cfg):
        return [(n, a, rng.uniform(0, 2 * math.pi), rng.uniform(-cfg["drift"], cfg["drift"])) for n, a in cfg["waves"]]
    wav_dn, wav_up = make_waves(FO["dn"]), make_waves(FO["up"])
    mod_ph = rng.uniform(0, 2 * math.pi)
    def pattern(waves, th, d):
        g = sum(a * math.sin(n * th + ph + dr * d) for n, a, ph, dr in waves)
        return g / sum(a for _, a, _, _ in waves)
    def sstep(x):
        x = min(max(x, 0.0), 1.0)
        return x * x * (3 - 2 * x)
    arm_idx = [i for i, n in enumerate(gnames) if n.startswith(("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky"))]
    w_arm_t = TW[:, arm_idx].sum(1)
    DISP = np.zeros(len(TV))
    DIRS = np.zeros((len(TV), 3))
    for i in range(len(TV)):
        s_ = S_[i]
        if abs(s_) <= h / 2:
            continue
        keep = 1.0 - sstep(w_arm_t[i] / FO["arm_w"])  # 소매에는 넣지 않는다
        if keep <= 0:
            continue
        q = np.array([U_[i] - UC, W_[i] - WC])
        th = math.atan2(q[1], q[0])
        if s_ < 0:
            dn = FO["dn"]; tt = -s_ - h / 2
            env = dn["amp"] * sstep(tt / dn["rise"]) * (dn["floor"] + (1 - dn["floor"]) * math.exp(-max(0.0, tt - dn["peak"]) / dn["decay"]))
            g = pattern(wav_dn, th, tt) * (1 - dn["mod"] + dn["mod"] * 0.5 * (1 + math.sin(3 * th + mod_ph)))
            disp = env * g
            sp = FO.get("strap_press")
            if sp and math.sin(th) < 0:
                dx = abs(TV[i, 0] - C["strap"]["x"]) - C["strap"]["w"] / 2 - sp["margin"]
                pr = 1.0 - sstep(dx / sp["fall"]) if dx > 0 else 1.0
                disp *= 1.0 - pr * (1.0 - sp["keep"])
        else:
            up = FO["up"]; uu = s_ - h / 2
            g = pattern(wav_up, th, uu)
            env = up["amp"] * sstep(uu / up["rise"]) * math.exp(-uu / up["decay"])
            bp = up["blouse_peak"]
            blouse = up["blouse"] * (uu / bp) * math.exp(1 - uu / bp)
            disp = env * g + blouse * (0.75 + 0.25 * g)
        DISP[i] = disp * keep
        DIRS[i] = math.cos(th) * EX + math.sin(th) * EY  # 띠의 바깥 방향
    # 안으로 당기는 몫은 그 방향으로 쏜 빛이 살에 닿는 거리에서 clear를 뺀 만큼까지만.
    # 가장 가까운 살의 법선으로 재면 엉덩이의 골처럼 오목한 곳에서 부호가 튀어서, 천에 짧은 자국이 남았다.
    ROOM = np.full(len(TV), 1.0)
    for i in np.where(DISP < 0)[0]:
        loc, nrm, _, dist = body_bvh.ray_cast(Vector(TV[i]), Vector(-DIRS[i]), 0.2)
        if loc is not None:
            ROOM[i] = max(0.0, dist - FO["clear"])
    DISP = np.maximum(DISP, -ROOM)
    # 이웃과 고르게 펴서 막힌 곳의 경계가 꺾이지 않게 한다
    E = np.array([e.vertices[:] for e in tun.data.edges])
    deg = np.bincount(E.ravel(), minlength=len(TV)).astype(float)
    act = np.abs(DISP) > 0
    for _ in range(FO.get("smooth", 3)):
        acc = np.zeros(len(TV))
        np.add.at(acc, E[:, 0], DISP[E[:, 1]]); np.add.at(acc, E[:, 1], DISP[E[:, 0]])
        DISP = np.where(act, 0.5 * DISP + 0.5 * acc / np.maximum(deg, 1), DISP)
        DISP = np.maximum(DISP, -ROOM)
    TV = TV + DISP[:, None] * DIRS
    moved = int(act.sum())
    rel = TV - P0
    S_ = rel @ UP
    U_ = rel @ EX
    W_ = rel @ EY
    print(f"허리띠가 모은 주름: 튜닉의 꼭짓점 {moved}개를 옮김")


def center(s):
    return P0 + s * UP + UC * EX + WC * EY


def ray_dir(th):
    return math.cos(th) * EX + math.sin(th) * EY


def hull_radius(q, thetas):
    """2D 점들의 볼록 껍질을 thetas 방향으로 잰 반지름"""
    hull = q[ConvexHull(q).vertices]
    out = np.zeros(len(thetas))
    for k, th in enumerate(thetas):
        u = np.array([math.cos(th), math.sin(th)])
        best = 0.0
        for i in range(len(hull)):
            p, qq = hull[i], hull[(i + 1) % len(hull)]
            dd = qq - p
            M = np.array([[u[0], -dd[0]], [u[1], -dd[1]]])
            if abs(np.linalg.det(M)) < 1e-12:
                continue
            r, s_ = np.linalg.solve(M, p)
            if r > 0 and -1e-9 <= s_ <= 1 + 1e-9:
                best = max(best, r)
        out[k] = best
    return out


tun_bvh = BVHTree.FromPolygons([tuple(v) for v in TV], TF)
N = C["n_around"]
TH = np.linspace(-math.pi, math.pi, N, endpoint=False)
SR = np.linspace(-h / 2, h / 2, C["rows"])
RHO = np.zeros((len(SR), N))
HITF = np.zeros((len(SR), N), int)
HITP = np.zeros((len(SR), N, 3))
for k, s in enumerate(SR):
    c = center(s)
    for j, th in enumerate(TH):
        d = ray_dir(th)
        o = c + C["r_far"] * d
        loc, nrm, fi, dist = tun_bvh.ray_cast(Vector(o), Vector(-d), C["r_far"])
        if loc is None:
            raise SystemExit(f"허리띠의 높이에서 튜닉을 찾지 못함: s={s:.3f}, θ={th:.2f}")
        RHO[k, j] = C["r_far"] - dist
        HITF[k, j] = fi
        HITP[k, j] = np.array(loc)
# 행마다 볼록 껍질로 편다: 가죽 띠는 천의 주름과 등의 골을 건너 팽팽하게 지난다
for k in range(len(SR)):
    q = np.stack([RHO[k] * np.cos(TH), RHO[k] * np.sin(TH)], 1)
    RHO[k] = hull_radius(q, TH)
# 위아래 행을 조금 섞어서 띠의 단면이 곧게 선다
RHO = np.array([RHO[max(0, k - 1)] * 0.25 + RHO[k] * 0.5 + RHO[min(len(SR) - 1, k + 1)] * 0.25 for k in range(len(SR))])
R_OUT = RHO + C["lift"]
R_IN = R_OUT - t


def r_at(R, s, th):
    """행(s)과 둘레(θ) 사이를 보간한 반지름"""
    s = min(max(s, SR[0]), SR[-1])
    jf = (th + math.pi) / (2 * math.pi) * N
    j0 = int(math.floor(jf)) % N
    j1 = (j0 + 1) % N
    a = jf - math.floor(jf)
    col = R[:, j0] * (1 - a) + R[:, j1] * a
    return float(np.interp(s, SR, col))


def band_point(s, th, dr=0.0):
    """띠의 바깥면에서 dr만큼 밖의 점"""
    return center(s) + (r_at(R_OUT, s, th) + dr) * ray_dir(th)


# ---- 띠의 가중치: 닿은 튜닉의 가중치를 둘레 방향으로 고르게 펴고, 폭 방향으로는 같게 둔다
BW = np.zeros((N, len(gnames)))
for j in range(N):
    acc = np.zeros(len(gnames))
    for k in range(len(SR)):
        acc += idw_weight(TF, HITF[k, j], HITP[k, j], TV, TW)
    BW[j] = acc / len(SR)
# 띠는 정해 둔 뼈만 따른다. 뼈 넷으로 자를 때 이웃한 점이 서로 다른 뼈를 버리면 그 사이의 가죽이 크게 늘어난다
band_set = [gnames.index(b) for b in C["band_bones"]]
merge_to = {}
for gi, gname in enumerate(gnames):
    bone = rig.data.bones.get(gname)
    while bone is not None and bone.name not in C["band_bones"]:
        bone = bone.parent
    merge_to[gi] = gnames.index(bone.name) if bone is not None else None
BW2 = np.zeros_like(BW)
for gi in range(len(gnames)):
    if merge_to[gi] is not None:
        BW2[:, merge_to[gi]] += BW[:, gi]
for b in ("thigh.L", "thigh.R"):
    if b in gnames:
        BW2[:, gnames.index(b)] *= C["band_thigh"]
BW = BW2 / np.maximum(BW2.sum(1, keepdims=True), 1e-9)
for _ in range(C["weight_smooth"]):
    BW = 0.25 * np.roll(BW, 1, 0) + 0.5 * BW + 0.25 * np.roll(BW, -1, 0)
BW = np.array([top4(w) for w in BW])


def w_at(th):
    jf = (th + math.pi) / (2 * math.pi) * N
    j0 = int(math.floor(jf)) % N
    a = jf - math.floor(jf)
    return top4(BW[j0] * (1 - a) + BW[(j0 + 1) % N] * a)


# ---- 띠 밑의 튜닉을 누르고, 띠와 같은 가중치를 준다
fall = C["falloff"]
pressed = 0
TV2 = TV.copy()
TW2 = TW.copy()
wf_up, wf_dn = C["weight_falloff"]
for i in range(len(TV)):
    s = S_[i]
    if not (-h / 2 - max(fall, wf_dn) <= s <= h / 2 + max(fall, wf_up)):
        continue
    q = np.array([U_[i] - UC, W_[i] - WC])
    rho = float(np.linalg.norm(q))
    if rho > C["r_far"] - 0.02:
        continue  # 소매와 손
    th = math.atan2(q[1], q[0])
    f = 1.0 if abs(s) <= h / 2 else (0.5 * (1 + math.cos(math.pi * (abs(s) - h / 2) / fall)) if abs(s) < h / 2 + fall else 0.0)
    wfd = wf_up if s > 0 else wf_dn
    f_w = 1.0 if abs(s) <= h / 2 else (0.5 * (1 + math.cos(math.pi * (abs(s) - h / 2) / wfd)) if abs(s) < h / 2 + wfd else 0.0)
    target = r_at(R_IN, s, th) - C["gap"]
    if f > 0 and rho > target:
        d = ray_dir(th)
        p = TV[i] - f * (rho - target) * d
        loc, nrm, _, _ = body_bvh.find_nearest(Vector(p))
        if loc is not None:
            dd = (Vector(p) - loc).dot(nrm)
            if dd < C["body_clear"]:
                p = p + (C["body_clear"] - dd) * np.array(nrm)
        TV2[i] = p
        pressed += 1
    TW2[i] = top4((1 - f_w) * TW[i] + f_w * w_at(th))
for i, v in enumerate(tun.data.vertices):
    v.co = Vector(TV2[i])
for gi, g in enumerate(tun.vertex_groups):
    for i in np.where((TW2[:, gi] > 1e-4) | (TW[:, gi] > 1e-4))[0]:
        if TW2[i, gi] > 1e-4:
            g.add([int(i)], float(TW2[i, gi]), "REPLACE")
        else:
            g.remove([int(i)])
tun.data.update()
print(f"허리띠 밑의 튜닉을 누름: 꼭짓점 {pressed}개")
tun_bvh = BVHTree.FromPolygons([tuple(v) for v in TV2], TF)

# ---- 메시를 쌓는다
bm = bmesh.new()
VW = []       # 꼭짓점마다의 가중치
PART = []     # 면마다의 부분 이름


def add_sections(sections, weights, closed=False, cap=True, mat=0, part=""):
    """같은 꼭짓점 수의 단면들을 차례로 이어 관을 만든다. weights[i]는 단면 i의 가중치이거나, 단면 i의 꼭짓점마다의 가중치"""
    vs = []
    for sec, w in zip(sections, weights):
        row = []
        for k, p in enumerate(sec):
            row.append(bm.verts.new(tuple(p)))
            VW.append(w[k] if np.ndim(w) == 2 else w)
        vs.append(row)
    m = len(vs[0])
    faces = []
    rng = range(len(vs)) if closed else range(len(vs) - 1)
    for i in rng:
        a, b = vs[i], vs[(i + 1) % len(vs)]
        for k in range(m):
            faces.append(bm.faces.new((a[k], a[(k + 1) % m], b[(k + 1) % m], b[k])))
    if cap and not closed:
        faces.append(bm.faces.new(vs[0][::-1]))
        faces.append(bm.faces.new(vs[-1]))
    for f in faces:
        f.material_index = mat
        PART.append(part)
    return faces


def box_sections(path_fn, n, b_half_fn, c0, c1):
    """path_fn(u)가 (중심점, 옆 방향, 바깥 방향)을 돌려주는 띠 모양의 판을 n 단면으로 만든다"""
    secs = []
    for i in range(n + 1):
        u = i / n
        p, side, out = path_fn(u)
        bh = b_half_fn(u)
        secs.append([p + side * (-bh) + out * c0, p + side * bh + out * c0, p + side * bh + out * c1, p + side * (-bh) + out * c1])
    return secs


# 1. 띠: 둘레를 따라 닫힌 관. 단면은 안쪽 면의 행들과 바깥 면의 행들
band_secs, band_w = [], []
for j, th in enumerate(TH):
    d = ray_dir(th)
    sec = [center(s) + R_IN[k, j] * d for k, s in enumerate(SR)]
    sec += [center(s) + R_OUT[k, j] * d for k, s in reversed(list(enumerate(SR)))]
    band_secs.append(sec)
    band_w.append(BW[j])
add_sections(band_secs, band_w, closed=True, mat=0, part="band")


def theta_for_x(x, dr=0.0):
    """앞쪽(θ<0)에서 띠의 바깥면이 x를 지나는 θ"""
    ths = np.linspace(-math.pi + 0.01, -0.01, 2000)
    xs = np.array([band_point(0.0, th, dr)[0] for th in ths])
    return float(ths[np.argmin(np.abs(xs - x))])


def tangent(th, s=0.0):
    a = band_point(s, th - 1e-3)
    b = band_point(s, th + 1e-3)
    return norm(b - a)


def band_frame(th, s=0.0, dr=0.0):
    p = band_point(s, th, dr)
    T = tangent(th, s)
    out = norm(np.cross(T, UP))
    if np.dot(out, ray_dir(th)) < 0:
        out = -out
    return p, T, out


rmid = float(np.mean(R_OUT))

# 2. 겹친 끝: 버클에서 x1까지 띠 위에 한 겹 더. 끝은 뾰족하게 줄인다
tg = C["tongue"]
th_b = theta_for_x(C["buckle"]["x"])
th_e = theta_for_x(tg["x1"])
n_t = 24


def tongue_path(u):
    th = th_b + (th_e - th_b) * u
    p, T, out = band_frame(th, 0.0)
    return p, UP, out


L_t = abs(th_e - th_b) * rmid
add_sections(box_sections(tongue_path, n_t, lambda u: tg["w"] / 2 * min(1.0, max(0.15, (1 - u) * L_t / tg["tip"])), 0.0005, 0.0005 + t),
             [w_at(th_b + (th_e - th_b) * i / n_t) for i in range(n_t + 1)], mat=0, part="tongue")

# 3. 고리: 띠와 겹친 끝을 함께 감은 가죽
lp = C["loop"]
th_l = theta_for_x(lp["x"])
half_a = lp["w"] / 2 / rmid
n_l = 6


def loop_path(u):
    th = th_l - half_a + 2 * half_a * u
    p, T, out = band_frame(th, 0.0)
    return p, UP, out


add_sections(box_sections(loop_path, n_l, lambda u: h / 2 + t, -t - 0.0005, 2 * t + 0.0015),
             [w_at(th_l - half_a + 2 * half_a * i / n_l) for i in range(n_l + 1)], mat=0, part="loop")

# 4. 버클: 놋쇠의 네모 틀. 띠에 맞춰 휜다. 휘지 않게 한 곳의 가중치만 쓴다
bk = C["buckle"]
wb = w_at(th_b)
ha = bk["w"] / 2 / rmid
for (a0, a1, b0_, b1_) in [(-1, -1 + 2 * bk["bar"] / bk["w"], -1, 1), (1 - 2 * bk["bar"] / bk["w"], 1, -1, 1),
                           (-1, 1, -1, -1 + 2 * bk["bar"] / bk["h"]), (-1, 1, 1 - 2 * bk["bar"] / bk["h"], 1)]:
    n_b = 4

    def bpath(u, a0=a0, a1=a1):
        th = th_b + ha * (a0 + (a1 - a0) * u)
        p, T, out = band_frame(th, 0.0)
        return p, UP, out

    hb = bk["h"] / 2
    bc = 0.5 * (b0_ + b1_) * hb
    bhalf = 0.5 * (b1_ - b0_) * hb
    secs = box_sections(bpath, n_b, lambda u: bhalf, -0.0005, t + bk["t"])
    secs = [[p + UP * bc for p in sec] for sec in secs]
    add_sections(secs, [wb] * (n_b + 1), mat=1, part="buckle")

# 5. 늘어진 끝: 고리의 아래에서 튜닉의 앞면을 따라 내려온다. 너비 방향으로는 평평하고, 길이 방향으로는 천의 주름을 따르지 않게 편다.
#    가중치는 바로 밑의 천에서 받아서, 천과 함께 움직인다. 위쪽 top_blend 동안은 고리의 가중치에서 천의 가중치로 넘어간다
st = C["strap"]
p_lb = band_point(-(h / 2 + t), th_l, 0.0)
z_top = float(p_lb[2]) + 0.012
zs = np.arange(z_top, st["z1"] - 1e-6, -0.004)
xs = np.array([st["x"] - st["w"] / 2, st["x"], st["x"] + st["w"] / 2])
YF = np.zeros((len(zs), len(xs)))
SWC = np.zeros((len(zs), len(xs), len(gnames)))
w_loop = w_at(th_l)
for i, z in enumerate(zs):
    for k, x in enumerate(xs):
        loc, nrm, fi, dist = tun_bvh.ray_cast(Vector((x, -0.6, z)), Vector((0, 1, 0)), 1.2)
        if loc is None:
            raise SystemExit(f"늘어진 끝의 자리에서 튜닉을 찾지 못함: x={x:.3f}, z={z:.3f}")
        YF[i, k] = loc.y
        SWC[i, k] = idw_weight(TF, fi, np.array(loc), TV2, TW2)
    b = min(1.0, (z_top - z) / max(st["top_blend"], 1e-6))
    b = 0.5 - 0.5 * math.cos(math.pi * b)
    SWC[i] = (1 - b) * w_loop + b * SWC[i]
yf = YF.min(1)
win = max(1, int(round(st["window"] / 0.004)))
yf = np.array([yf[max(0, i - win):i + win + 1].min() for i in range(len(yf))])
sig = st["smooth"] / 0.004
g = np.exp(-0.5 * (np.arange(-3 * int(sig) - 1, 3 * int(sig) + 2) / sig) ** 2)
pad = np.pad(yf, len(g) // 2, mode="edge")
yf = np.convolve(pad, g / g.sum(), mode="valid")
yf = np.minimum(yf, YF.min(1))  # 고르게 편 뒤에도 천의 앞에 있게
for _ in range(4):
    SWC = 0.25 * np.concatenate([SWC[:1], SWC[:-1]]) + 0.5 * SWC + 0.25 * np.concatenate([SWC[1:], SWC[-1:]])  # 길이 방향으로 조금 편다
SWC = np.array([[top4(w) for w in row] for row in SWC])
yb = yf - C["gap"]


def strap_w(x, z):
    """늘어진 끝의 (x, z)에서의 가중치: 세 줄의 가중치를 너비와 길이 방향으로 보간한다"""
    zi = float(np.interp(z, zs[::-1], np.arange(len(zs))[::-1]))
    i0 = int(math.floor(zi))
    i1 = min(i0 + 1, len(zs) - 1)
    a = zi - i0
    row = (1 - a) * SWC[i0] + a * SWC[i1]
    xi = float(np.clip((x - xs[0]) / (xs[1] - xs[0]), 0, len(xs) - 1))
    k0 = min(int(math.floor(xi)), len(xs) - 2)
    c = xi - k0
    return top4((1 - c) * row[k0] + c * row[k0 + 1])


# 끝장식은 놋쇠라 휘지 않게 한 가중치(끝장식 가운데의 가중치)만 쓴다. 그 뒤에 든 가죽의 끝도 같은 가중치를 쓰고,
# 끝장식 위 rigid_blend 동안 천의 가중치로 넘어간다
ch = C["chape"]
zc = 0.5 * (ch["z0"] + ch["z1"])
w_ch = strap_w(st["x"], zc)


def strap_w_final(x, z):
    g = 1.0 if z <= ch["z1"] else max(0.0, 1.0 - (z - ch["z1"]) / ch["rigid_blend"])
    g = 0.5 - 0.5 * math.cos(math.pi * g)
    return top4((1 - g) * strap_w(x, z) + g * w_ch)


strap_secs, strap_ws = [], []
for i, z in enumerate(zs):
    x0, x1 = st["x"] - st["w"] / 2, st["x"] + st["w"] / 2
    strap_secs.append([np.array([x0, yb[i], z]), np.array([x1, yb[i], z]), np.array([x1, yb[i] - t, z]), np.array([x0, yb[i] - t, z])])
    w0, w1 = strap_w_final(x0, z), strap_w_final(x1, z)
    strap_ws.append(np.array([w0, w1, w1, w0]))
add_sections(strap_secs, strap_ws, mat=0, part="strap")

# 6. 끝장식: 방패 모양의 놋쇠. 휘지 않게 한 가중치만 쓴다
ych = float(np.interp(zc, zs[::-1], yb[::-1]))
outline = [(-ch["w"] / 2, ch["z1"]), (ch["w"] / 2, ch["z1"]), (ch["w"] / 2, ch["z0"] + ch["point"]), (0.0, ch["z0"]), (-ch["w"] / 2, ch["z0"] + ch["point"])]
back = [np.array([st["x"] + a, ych + 0.0005, z]) for a, z in outline]
front = [np.array([st["x"] + a, ych - t - ch["t"] + 0.003, z]) for a, z in outline]
add_sections([back, front], [w_ch, w_ch], mat=1, part="chape")

# ---- (tunic_follow를 켤 때만) 늘어진 끝과 끝장식 밑의 튜닉에도 같은 가중치를 준다
fx, fz = C["strap"]["fall_x"], C["strap"]["fall_z"]
zs_up = zs[::-1]
n_st = 0
for i in (range(len(TV2)) if st["tunic_follow"] else []):
    x, y, z = TV2[i]
    if z > z_top + fz or z < ch["z0"] - fz:
        continue
    yb_z = float(np.interp(min(max(z, zs_up[0]), zs_up[-1]), zs_up, yb[::-1]))
    if not (yb_z - 0.005 < y < yb_z + 0.03):
        continue  # 앞면의 천만 (치맛자락의 뒤나 다리 사이의 천은 아니다)
    halfw = (ch["w"] if z < ch["z1"] else st["w"]) / 2
    dx = abs(x - st["x"]) - halfw
    f_x = 1.0 if dx <= 0 else (0.5 * (1 + math.cos(math.pi * dx / fx)) if dx < fx else 0.0)
    dz = max(z - z_top, ch["z0"] - z, 0.0)
    f_z = 1.0 if dz <= 0 else (0.5 * (1 + math.cos(math.pi * dz / fz)) if dz < fz else 0.0)
    f = f_x * f_z
    if f <= 0:
        continue
    TW2[i] = top4((1 - f) * TW2[i] + f * strap_w_final(x, z))
    n_st += 1
for gi, g in enumerate(tun.vertex_groups):
    for i in np.where((TW2[:, gi] > 1e-4) | (TW[:, gi] > 1e-4))[0]:
        if TW2[i, gi] > 1e-4:
            g.add([int(i)], float(TW2[i, gi]), "REPLACE")
        else:
            g.remove([int(i)])
print(f"늘어진 끝 밑의 튜닉에 같은 가중치: 꼭짓점 {n_st}개")

# ---- 면의 방향을 맞추고, 각이 진 모서리만 날카롭게 둔다 (얇은 판의 옆면이 앞면과 섞여 얼룩지지 않게)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.normal_update()
for e in bm.edges:
    if len(e.link_faces) == 2 and e.link_faces[0].normal.angle(e.link_faces[1].normal, 0.0) > math.radians(40):
        e.smooth = False
for f in bm.faces:
    f.smooth = True
me = bpy.data.meshes.new("belt")
bm.to_mesh(me)
bm.free()
belt = bpy.data.objects.new("belt", me)
bpy.context.scene.collection.objects.link(belt)
VW = np.array(VW)
for gi, gname in enumerate(gnames):
    grp = belt.vertex_groups.new(name=gname)
    for i in np.where(VW[:, gi] > 1e-4)[0]:
        grp.add([int(i)], float(VW[i, gi]), "REPLACE")
am = belt.modifiers.new("Armature", "ARMATURE")
am.object = rig
belt.parent = rig


def material(name, rgb, rough, metal):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = tuple(rgb) + (1,)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    return m


me.materials.append(material("leather", C["leather"], 0.55, 0.0))
me.materials.append(material("brass", C["brass"], 0.4, 0.85))
np.save(out_blend.replace(".blend", "-belt-parts.npy"), np.array(PART))
print(f"허리띠: 꼭짓점 {len(me.vertices)}, 면 {len(me.polygons)}; 띠의 바깥 둘레 {2 * math.pi * rmid:.3f} m (평균 반지름), "
      f"늘어진 끝 {z_top:.3f} → {st['z1']:.3f} m")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
