"""앉은 튜닉: 허리띠 아래의 천이 넓적다리와 의자 위에 놓이는 모양을 모양 키 두 개(lap.L, lap.R)로 만든다. (#47)

실행: python3 pipeline/humanoid/lap.py <옷 입은.blend> <앉기의 동작이 든.blend> <출력.npz> [확인용.blend]

튜닉의 치마는 걷기와 뛰기에 맞춘 가중치라서, 앉으면 앞자락이 허리띠 밑에서 배 속으로 접혀 들어가 넓적다리를 덮지 못하고,
뒷자락은 의자를 뚫고 내려간다. 가중치를 바꾸면 사용자가 판정한 걷기와 뛰기가 달라지므로, 앉은 자세에서만 켜는 모양을 따로 더한다.

1. 허리띠의 가운데부터 아랫단까지를 방위와 높이의 격자로 바꾸고, 첫 줄은 허리띠에 붙인다.
2. 앉은 자세(sit의 첫 프레임)의 바지와 몸통을 거리장으로 바꾸고, 허리띠부터 그 겉을 따라 천의 길이만큼 펴 놓는다. 앞자락은
   넓적다리를 따라 앞으로, 뒷자락은 엉덩이를 따라 내려가 의자 위에서 앞으로 간다. (서 있다가 앉는 동작을 따라가며 떨어뜨리는
   방식은 앞자락이 배 밑에서 접히거나 뒤집혀서 버렸다.)
3. 펴 놓은 격자를 늘어나지 않는 천으로 잠깐 떨어뜨려 가라앉힌다. 의자의 윗면은 상자로 막는다.
4. 가라앉은 자리를 원래의 가중치로 거꾸로 돌려서, 쉬는 자세에 더할 어긋남으로 바꾼다. 왼쪽과 오른쪽을 나눠 두 다리를
   따로 들 때(침대에 오를 때)에도 쓴다.
다리를 130도 넘게 들 때(침대에 오를 때의 0.7초쯤)에는 가중치의 회전이 서로 상쇄돼서 이 방법으로 고칠 수 없다. 그 자세에서 만든
모양을 따로 넣어 보았지만 어긋남이 수십 m로 터져서 버렸다. 고치려면 앉은 자세를 쉬는 자세로 삼는 메시를 따로 두어야 한다.
출력: rest(튜닉의 쉬는 자세의 꼭짓점), dL, dR(어긋남), nL, nR(법선의 어긋남). glb_lap.py가 게임용 모델의 튜닉에 옮긴다.
"""
import json
import os
import sys

import bpy
import numpy as np
from scipy import ndimage as nd
from scipy.spatial import cKDTree

src, use, out = sys.argv[1:4]
C = dict(nt=112, dz=0.0145, over=0.05, gap=0.006, vox=0.007, sub=8, it=10, settle=36, damp=0.94, rub=0.2, mid=0.05, squash=0.5, bend=0.4, pins=1, span=0.045, gore=0.45, flat=0.15)
bpy.ops.wm.open_mainfile(filepath=src)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]; ad = rig.animation_data
with bpy.data.libraries.load(use) as (h, t):
    t.actions = ["sit"]
ACT = {"sit": t.actions[0]}
for tr in ad.nla_tracks:
    tr.mute = True
names = [b.name for b in rig.data.bones]; ix = {n: i for i, n in enumerate(names)}
seat = json.load(open(os.path.join(os.path.dirname(use), "furniture-motion.json")))["seat"]


def pose(nm, f):
    act = ACT[nm]; ad.action = act; ad.action_slot = act.slots[0]; sc.frame_set(f); bpy.context.view_layer.update()
    return np.array([np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()) for n in names])


def mesh(o):
    m = o.data; m.calc_loop_triangles()
    v = np.empty(len(m.vertices) * 3); m.vertices.foreach_get("co", v); v = v.reshape(-1, 3)
    M = np.array(o.matrix_world); v = v @ M[:3, :3].T + M[:3, 3]
    f = np.empty(len(m.loop_triangles) * 3, np.int64); m.loop_triangles.foreach_get("vertices", f)
    W = np.zeros((len(v), len(names)), np.float32); gm = {g.index: ix[g.name] for g in o.vertex_groups if g.name in ix}
    for x in m.vertices:
        for g in x.groups:
            if g.group in gm: W[x.index, gm[g.group]] += g.weight
    W /= W.sum(1, keepdims=True) + 1e-9
    return v, f.reshape(-1, 3), W


def blend(W, D): return np.einsum("vb,bij->vij", W, D)
def apply(M, v): return np.einsum("vij,vj->vi", M[:, :3, :3], v) + M[:, :3, 3]


def normals(v, f):
    n = np.zeros_like(v); c = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for k in range(3): np.add.at(n, f[:, k], c)
    return n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-12)


sst = lambda a: (lambda t: t * t * (3 - 2 * t))(np.clip(a, 0, 1))
v, f, W = mesh(bpy.data.objects["tunic"]); tv, tf, tW = mesh(bpy.data.objects["trousers"])
# 바지는 허리가 열려 있으므로, 천이 그 안으로 빠지지 않게 몸통(팔을 뺀 가슴 아래 전부)도 막는다
with bpy.data.libraries.load(os.path.join(os.path.dirname(src), "hero-body.blend")) as (h, t):   # 옷 입은 파일에는 옷에 가린 살이 없다
    t.objects = ["hero-body"]
hv, hf, hW = mesh(t.objects[0]); limb = hW[:, [ix[n] for n in names if n.split(".")[0] in ("forearm", "hand", "forearm_twist", "upper_arm", "upper_arm_twist") or n.split("_")[0] in ("thumb", "finger", "f")]].sum(1) > 0.2
hf = hf[((hv[hf][:, :, 2] < 1.18) & (np.abs(hv[hf][:, :, 0]) < 0.24) & ~limb[hf]).all(1)]; print("막는 몸통의 면", len(hf))
# 허리띠의 띠(늘어진 끝과 고리를 뺀 것)
bo = bpy.data.objects["belt"]; bv, _, bW = mesh(bo); parts = np.load(src.replace(".blend", "-belt-parts.npy"))
kinds = sorted(set(parts.tolist())); hang_parts = {"strap", "chape"}
bi = np.array(sorted({i for p in bo.data.polygons if parts[p.index] not in hang_parts for i in p.vertices})); bv, bW = bv[bi], bW[bi]
cen = np.array([0.0, 0.5 * (v[np.abs(v[:, 2] - 1.0) < .01][:, 1].min() + v[np.abs(v[:, 2] - 1.0) < .01][:, 1].max())])
ang = lambda p: np.arctan2(p[:, 1] - cen[1], p[:, 0] - cen[0]) % (2 * np.pi)
NT = C["nt"]; th = np.arange(NT) * 2 * np.pi / NT
ba = ang(bv); zpin = np.array([(lambda k: 0.5 * (bv[k, 2].min() + bv[k, 2].max()))(np.abs((ba - a + np.pi) % (2 * np.pi) - np.pi) < 0.16) for a in th])
zpin = nd.gaussian_filter1d(zpin, 3, mode="wrap")
arm = W[:, [ix[n] for n in names if n.split(".")[0] in ("forearm", "hand", "forearm_twist", "upper_arm", "upper_arm_twist", "shoulder")]].sum(1) > 0.2
va = ang(v); vpin = np.interp(va, np.r_[th, 2 * np.pi], np.r_[zpin, zpin[0]])
hem = float(v[~arm, 2].min()); NR = int(round((zpin.mean() - hem) / C["dz"])) + 1
sk = np.nonzero(~arm & (v[:, 2] < vpin + 0.03))[0]                      # 격자가 다루는 천
u_of = lambda z, zp: (zp - z) / (zp - hem)                              # 0 = 허리띠, 1 = 아랫단
# 격자의 쉬는 자리: 천의 겉에서 방위와 높이마다 반지름을 읽는다
tree = cKDTree(np.c_[np.cos(va[sk]) * .2, np.sin(va[sk]) * .2, v[sk, 2]]); rad = np.hypot(v[sk, 0] - cen[0], v[sk, 1] - cen[1])
U = np.arange(NR) / (NR - 1); G0 = np.zeros((NR, NT, 3))
for r in range(NR):
    z = zpin - U[r] * (zpin - hem); d, i = tree.query(np.c_[np.cos(th) * .2, np.sin(th) * .2, z], 6); w = 1 / (d + 1e-3); R = (rad[i] * w).sum(1) / w.sum(1)
    G0[r] = np.c_[cen[0] + R * np.cos(th), cen[1] + R * np.sin(th), z]
for _ in range(2): G0[:, :, :2] = 0.5 * G0[:, :, :2] + 0.25 * (np.roll(G0, 1, 1) + np.roll(G0, -1, 1))[:, :, :2]
_, gi = cKDTree(v[sk]).query(G0.reshape(-1, 3)); gW = W[sk][gi]          # 처음 자리를 잡는 데에만 쓴다
pd, pi = cKDTree(bv).query(G0[0], 8); pw = 1 / (pd + 5e-3) ** 2; pW = (bW[pi] * (pw / pw.sum(1, keepdims=True))[..., None]).sum(1); K = C["pins"]
pinned = lambda D: np.stack([apply(blend(pW, D), G0[r]) for r in range(K)])

# 상자에는 앉은 몸 전체가 들어가야 한다
lo = np.array([-.42, seat["center"][1] - .84, .28]); hi = np.array([.42, seat["center"][1] + .32, 1.0]); H = C["vox"]; N = np.ceil((hi - lo) / H).astype(int)


def inside(p, t):
    """메시의 안쪽 칸. x 방향의 반직선마다 부호를 단 교차를 쌓아 안쪽을 찾는다. 겹친 살(샅)도 한 덩어리가 된다"""
    a = (p[t] - lo) / H - 0.5; acc = np.zeros(N + [1, 0, 0], np.int16)
    y0 = np.ceil(a[:, :, 1].min(1)).astype(int); z0 = np.ceil(a[:, :, 2].min(1)).astype(int)
    ny = np.floor(a[:, :, 1].max(1)).astype(int) - y0 + 1; nz = np.floor(a[:, :, 2].max(1)).astype(int) - z0 + 1
    e1, e2 = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]; det = e1[:, 1] * e2[:, 2] - e1[:, 2] * e2[:, 1]
    ok = np.abs(det) > 1e-9
    for i in range(int(max(ny.max(), 0))):
        for j in range(int(max(nz.max(), 0))):
            k = np.nonzero(ok & (ny > i) & (nz > j))[0]
            if len(k) == 0: continue
            y, z = y0[k] + i, z0[k] + j; q1, q2 = y - a[k, 0, 1], z - a[k, 0, 2]
            s = (q1 * e2[k, 2] - q2 * e2[k, 1]) / det[k]; r = (e1[k, 1] * q2 - e1[k, 2] * q1) / det[k]
            m = (s >= 0) & (r >= 0) & (s + r < 1) & (y >= 0) & (y < N[1]) & (z >= 0) & (z < N[2]); kk = k[m]
            x = np.clip(np.ceil(a[kk, 0, 0] + s[m] * e1[kk, 0] + r[m] * e2[kk, 0]).astype(int), 0, N[0])
            np.add.at(acc, (x, y[m], z[m]), np.sign(det[kk]).astype(np.int16))
    return np.cumsum(acc, 0)[:-1] != 0


def field(D):
    """바지와 몸통의 거리장(밖이 양수)"""
    p = apply(blend(tW, D), tv); b = pinned(D)[-1]; yb = 0.5 * (b[:, 1].min() + b[:, 1].max())
    y, z = lo[1] + (np.arange(N[1]) + .5) * H, lo[2] + (np.arange(N[2]) + .5) * H
    ins = inside(p, tf) | (inside(apply(blend(hW, D), hv), hf) & (y > b[:, 1].min() + 0.05)[None, :, None])          # 배의 앞쪽은 뺀다. 허리띠 밑에서 나온 천이 배를 타고 올라가지 않게
    q = np.floor((p - lo) / H).astype(int); q = q[((q >= 0) & (q < N)).all(1)]; ins[q[:, 0], q[:, 1], q[:, 2]] = True      # 바지의 허리는 안이 빈 얇은 판이라 겉도 채운다
    # 두 넓적다리 사이와, 바지의 뒤 허리와 엉덩이 사이의 턱은 메운다. 천은 그 위에 걸쳐진다. 배와 넓적다리가 만나는 오목한 곳은 메우지 않는다
    fill = nd.distance_transform_edt(nd.distance_transform_edt(~ins) < C["span"] / H) > C["span"] / H
    zt = b[np.argmin(b[:, 1]), 2] - 0.012
    ins |= fill & ((y > yb)[None, :, None] | (z < zt)[None, None, :])
    dist = (nd.distance_transform_edt(~ins) - nd.distance_transform_edt(ins)) * H
    return nd.gaussian_filter(dist, 0.8).astype(np.float32), int(ins.sum())


def push(p, F, old):
    q = ((p - lo) / H - 0.5).T; s = nd.map_coordinates(F, q, order=1, mode="nearest"); hit = s < C["gap"]
    if hit.any():
        qh = q[:, hit]; g = np.stack([nd.map_coordinates(F, qh + np.eye(3)[k][:, None] * .8, order=1, mode="nearest") - nd.map_coordinates(F, qh - np.eye(3)[k][:, None] * .8, order=1, mode="nearest") for k in range(3)], 1)
        g /= np.linalg.norm(g, axis=1, keepdims=True) + 1e-9
        p[hit] += g * (C["gap"] - s[hit])[:, None]
        mv = p[hit] - old[hit]; mv -= (mv * g).sum(1, keepdims=True) * g; p[hit] -= C["rub"] * mv     # 닿은 천은 덜 미끄러진다
    return p


sy, sz = seat["center"][1], seat["height"]; edge = sy - 0.16


def bench(p):
    on = (p[:, 1] > edge) & (p[:, 1] < sy + 0.16) & (p[:, 2] < sz - 0.002) & (p[:, 2] > sz - 0.09)
    up = sz - 0.002 - p[:, 2]; fw = p[:, 1] - edge; top = on & ((up < fw) | (p[:, 1] > sy)); p[top, 2] = sz - 0.002; fr = on & ~top; p[fr, 1] = edge - 0.001
    return p


# 늘어나지 않는 천: 가로, 세로, 빗금의 길이와 한 칸 건너의 길이(굽힘)를 지킨다
def L(a, b): return np.linalg.norm(a - b, axis=-1)
roll = lambda a, k: np.roll(a, -k, 1)
rest_v = L(G0[1:], G0[:-1]); rest_h = L(roll(G0, 1), G0); rest_d1 = L(roll(G0, 1)[1:], G0[:-1]); rest_d2 = L(G0[1:], roll(G0, 1)[:-1]); rest_b = L(G0[2:], G0[:-2]); rest_c = L(roll(G0, 2), G0)
inv = np.ones((NR, NT)); inv[:C["pins"]] = 0                                    # 허리띠에 눌린 줄은 허리띠를 따라간다


def fix(P, ia, ib, l0, k, sq, tol=0.0):
    a, b = P[ia], P[ib]; wa, wb = inv[ia], inv[ib]; d = b - a; n = np.linalg.norm(d, axis=-1) + 1e-9; c = (np.minimum(n - l0, 0) * sq + np.maximum(n - l0 * (1 + tol), 0)) * k / (wa + wb + 1e-9)
    e = d * (c / n)[..., None]; np.add.at(P, ia, e * wa[..., None]); np.add.at(P, ib, -e * wb[..., None])


J = np.arange(NT); rr = np.arange(NR); sets = []
g = lambda r, j: np.meshgrid(r, j % NT, indexing="ij")
for s in (0, 1): sets.append((g(rr[s:-1:2], J), g(rr[s:-1:2] + 1, J), rest_v[s::2], 1.0, 0.0))                                     # 세로로는 늘어나지만 않는다. 옆자락에 당겨져 남는 길이가 배 앞에 뭉치지 않게 한다
for s in (0, 1): sets.append((g(rr, J[s::2]), g(rr, J[s::2] + 1), rest_h[:, s::2], 1.0, C["squash"], C["gore"] * U[:, None]))      # 옆에 덧댄 폭이 벌어지는 만큼
for s in (0, 1): sets.append((g(rr[s:-1:2], J), g(rr[s:-1:2] + 1, J + 1), rest_d1[s::2], 0.35, C["squash"], 0.6 * C["gore"] * U[s:-1:2, None])); sets.append((g(rr[s:-1:2], J + 1), g(rr[s:-1:2] + 1, J), rest_d2[s::2], 0.35, C["squash"], 0.6 * C["gore"] * U[s:-1:2, None]))
for s in range(4):
    k = rr[:-2][(rr[:-2] // 2) % 2 == s % 2] if s < 2 else None
    if s < 2: sets.append((g(k, J), g(k + 2, J), rest_b[k], C["bend"], 0.0))
    else: j = J[(J // 2) % 2 == s % 2]; sets.append((g(rr, j), g(rr, j + 2), rest_c[:, j], C["bend"], 1.0))
sets = [(tuple(a), tuple(b)) + tuple(x) for a, b, *x in sets]

Dp = pose("sit", int(ACT["sit"].frame_range[0])); F, n_in = field(Dp); dt = 1 / 30 / C["sub"]; print("막는 물체의 안쪽 칸", n_in, "격자", (NR, NT))


def sdf(p, grad=False):
    q = ((p - lo) / H - 0.5).T; s = nd.map_coordinates(F, q, order=1, mode="nearest")
    if not grad: return s
    e = np.eye(3)[:, :, None] * 1.2; g = np.stack([nd.map_coordinates(F, q + e[k], order=1, mode="nearest") - nd.map_coordinates(F, q - e[k], order=1, mode="nearest") for k in range(3)], 1)
    return s, g / (np.linalg.norm(g, axis=1, keepdims=True) + 1e-9)


# 천의 길이만큼 겉을 따라 편다. front: 앞자락일수록 1
P = np.zeros((NR, NT, 3)); P[:K] = pinned(Dp); front = sst((-np.sin(th) + 0.15) / 0.55)[:, None]
fwd = np.c_[0.22 * np.cos(th), -np.ones(NT), np.zeros(NT)]; under = np.c_[0.9 * np.cos(th), -np.ones(NT) * (0.2 + 0.8 * np.abs(np.sin(th))), np.zeros(NT)]
for r in range(K, NR):
    p = P[r - 1].copy(); n = 6
    for _ in range(n):
        s, g = sdf(p, True); low = p[:, 2:] < sz + 0.012
        d = front * fwd + (1 - front) * np.where(low, under, np.array([0, 0, -1.0])); near = np.clip(1 - (s[:, None] - C["gap"]) / 0.03, 0, 1)
        d -= np.minimum((d * g).sum(1, keepdims=True), 0) * g * near; d[:, 2] -= 0.35 * front[:, 0] * (s > C["gap"] * 2)
        p += d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-9) * (C["dz"] / n)
        s, g = sdf(p, True); p += g * np.clip(C["gap"] - s, 0, 0.012)[:, None]
        p[:, 2] = np.where((p[:, 1] > edge) & (p[:, 1] < sy + 0.16) & (p[:, 2] > sz - 0.05), np.maximum(p[:, 2], sz - 0.002), p[:, 2])
    P[r] = p
V = np.zeros_like(P); P0 = P.copy(); pin = P[:K].copy()


def step(P, V, F, pin0, pin1):
    for s in range(C["sub"]):
        old = P.copy(); V = V * C["damp"]; V[..., 2] -= 9.8 * dt; P = P + V * dt * inv[..., None]; P[:K] = pin0 + (pin1 - pin0) * (s + 1) / C["sub"]
        for i in range(C["it"]):
            for a in sets: fix(P, *a)
            P[K:-1] += C["flat"] * (0.5 * (P[K + 1:] + P[K - 1:-2]) - P[K:-1])                     # 세로로 매끈하게
            q = P[K:].reshape(-1, 3)
            if i % 3 == 0 or i == C["it"] - 1: q = push(q, F, old[K:].reshape(-1, 3))
            P[K:] = bench(q).reshape(NR - K, NT, 3)
        V = (P - old) / dt; n = np.linalg.norm(V, axis=-1, keepdims=True); V *= np.minimum(1, 2.5 / (n + 1e-9))
    return P, V


for _ in range(C["settle"]): P, V = step(P, V, F, pin, pin)
s_ = nd.map_coordinates(F, ((P[1:].reshape(-1, 3) - lo) / H - .5).T, order=1)
print(f"천: 세로 길이 {100 * (L(P[1:], P[:-1]).sum(0) / rest_v.sum(0)).mean():.0f}%, 가로 {100 * (L(roll(P, 1), P)[-1].sum() / rest_h[-1].sum()):.0f}%, 바지와의 사이 가장 작게 {1000 * s_.min():.1f} mm, 펴 놓은 뒤에 옮겨 간 거리 {1000 * np.median(L(P, P0)):.0f} mm(중앙), 남은 속도 {1000 * np.linalg.norm(V, axis=-1).max():.0f} mm/s")

# ---- 격자의 자리를 튜닉의 꼭짓점으로: 쉬는 격자에 대한 어긋남을 격자의 틀에 실어 옮긴다
def frames(G):
    a = np.roll(G, -1, 1) - np.roll(G, 1, 1); b = np.gradient(G, axis=0); a /= np.linalg.norm(a, axis=-1, keepdims=True); n = np.cross(a, b); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    return np.stack([a, np.cross(n, a), n], -1)
def sample(A, r, c):
    B = np.concatenate([A, A[:, :1]], 1); s = B.shape[2:]; B = B.reshape(NR, NT + 1, -1); i, j = np.clip(np.floor(r).astype(int), 0, NR - 2), np.clip(np.floor(c).astype(int), 0, NT - 1); y, x = (r - i)[:, None], (c - j)[:, None]
    return (B[i, j] * (1 - y) * (1 - x) + B[i + 1, j] * y * (1 - x) + B[i, j + 1] * (1 - y) * x + B[i + 1, j + 1] * y * x).reshape((len(r),) + s)
Dp = pose("sit", int(ACT["sit"].frame_range[0])); M0 = blend(W, Dp); p_old = apply(M0, v); n_old = normals(p_old, f)
PS = P.copy()
for _ in range(2): PS[K:-1] = 0.5 * PS[K:-1] + 0.125 * (np.roll(PS, 1, 1) + np.roll(PS, -1, 1))[K:-1] + 0.125 * (PS[K + 1:] + PS[K - 1:-2])
low = np.nonzero(~arm & (v[:, 2] <= vpin))[0]; r = np.clip(u_of(v[low, 2], vpin[low]), 0, 1) * (NR - 1); c = va[low] / (2 * np.pi) * NT
fr0, fr1 = sample(frames(G0), r, c), sample(frames(PS), r, c); off = np.einsum("nji,nj->ni", fr0, v[low] - sample(G0, r, c))
p = p_old.copy(); p[low] = sample(PS, r, c) + np.einsum("nij,nj->ni", fr1, off)
# 허리띠 위의 천은 허리띠에 실린 자리에서 원래 자리로 차츰 돌아간다
top = np.nonzero(~arm & (v[:, 2] > vpin) & (v[:, 2] < vpin + C["over"]))[0]; d, i = cKDTree(bv).query(v[top], 8); w = 1 / (d + 5e-3) ** 2; bw = (bW[i] * (w / w.sum(1, keepdims=True))[..., None]).sum(1)
k = 1 - sst((v[top, 2] - vpin[top]) / C["over"]); p[top] += (apply(blend(bw, Dp), v[top]) - p_old[top]) * k[:, None]
q = ((p[low] - lo) / H - .5).T; s_ = nd.map_coordinates(F, q, order=1); print(f"앉은 튜닉: 바지에 묻힌 꼭짓점 {100 * (s_ < 0).mean():.1f}% (가장 깊이 {1000 * s_.min():.1f} mm)")
on = (p[:, 1] > edge) & (p[:, 1] < sy + 0.16) & (p[:, 2] < sz - 0.004) & (p[:, 2] > sz - 0.1); on[arm] = False; print(f"의자를 뚫은 꼭짓점 {int(on.sum())}")
left = sst((v[:, 0] + C["mid"]) / (2 * C["mid"])); n_new = normals(p, f)
Mi = np.linalg.inv(M0[:, :3, :3]); delta = np.einsum("vij,vj->vi", Mi, p - p_old)
dn = np.einsum("vji,vj->vi", M0[:, :3, :3], n_new); dn /= np.linalg.norm(dn, axis=1, keepdims=True) + 1e-9
dn0 = np.einsum("vji,vj->vi", M0[:, :3, :3], n_old); dn0 /= np.linalg.norm(dn0, axis=1, keepdims=True) + 1e-9
nd_ = (dn - dn0) * (np.linalg.norm(p - p_old, axis=1) > 1e-5)[:, None]
np.savez_compressed(out, rest=v.astype(np.float32), dL=(delta * left[:, None]).astype(np.float32), dR=(delta * (1 - left)[:, None]).astype(np.float32),
                    nL=(nd_ * left[:, None]).astype(np.float32), nR=(nd_ * (1 - left)[:, None]).astype(np.float32))
print("가장 큰 어긋남(쉬는 자세, cm)", round(100 * float(np.linalg.norm(delta, axis=1).max()), 1))
if len(sys.argv) > 4:                                          # 모양 키를 넣은 blend: 늘어진 끝을 다시 얹거나(belt_strap.py) 눈으로 확인할 때 쓴다
    o = bpy.data.objects["tunic"]; o.shape_key_add(name="Basis"); Mw = np.linalg.inv(np.array(o.matrix_world)[:3, :3])
    for nm, d in (("lap.L", delta * left[:, None]), ("lap.R", delta * (1 - left)[:, None])):
        kb = o.shape_key_add(name=nm); co = np.array([x.co for x in o.data.vertices]) + d @ Mw.T; kb.data.foreach_set("co", co.ravel()); kb.value = 0
    ad.action = None
    for act in ACT.values(): act.use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=sys.argv[4])
