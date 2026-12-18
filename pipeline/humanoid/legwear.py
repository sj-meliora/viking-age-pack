"""주인공에게 입힐 바지와 각반을 만들어서 몸과 같은 뼈대에 묶는다.

실행: python3 pipeline/humanoid/legwear.py <몸.blend> <허리띠까지 입힌.blend> <legs.json> <출력.blend> [설정]
- <몸.blend>: 가리지 않은 몸(hero-body.blend). 단면과 가중치는 이 몸에서 얻는다.
- <허리띠까지 입힌.blend>: belt_strap.py가 만든 파일. 바지를 더하고, 바지에 덮인 살을 지워서 저장한다.
- <legs.json>: legwear_profile.py가 옷 그림에서 잰 두께와 높이.

방법 (Claude가 정한 결정):
- 다리마다 몸을 높이마다 가로로 잘라 단면의 볼록 껍질을 구하고, 그림에서 잰 두께(바깥, 안, 앞, 뒤)만큼 넓혀서
  관을 만든다. 볼록 껍질이라 무릎 뒤의 오금 같은 오목한 곳은 천이 건너간다.
- 사타구니 위는 두 다리를 하나로 감싼 관으로 덮는다. 튜닉 속이라 보이지 않는 곳이다.
- 세 관을 복셀 리메시로 합치고, 발목과 허리를 평면으로 잘라 열고, 겉면을 다듬고 면의 수를 줄인다.
- 각반: 그림에서 회색이 감긴 높이(legging_bottom ~ legging_top)의 면에 다른 재질을 준다. 위 끝에는 접힌 단만큼
  조금 두껍게 한다.
- 가중치: 바지의 꼭짓점에서 안쪽으로 쏜 빛이 닿는 살의 가중치를 받고, 이웃과 크게 다른 곳(사타구니)은 고르게 잇는다.
  튜닉 속에서 튜닉 가까이 있는 곳(아랫단에서 hem1 넘게, 튜닉에서 gap0 안)은 가장 가까운 튜닉의 점의 가중치를 따른다.
  그러면 뛸 때 튜닉이 눌려 들어가도 바지가 같이 움직여서 튜닉 밖으로 나오지 않는다.
- 바지에 덮여 보이지 않는 살은 지운다(발목의 열린 끝에서 margin 안의 살은 남긴다).
"""
import json
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import ConvexHull, cKDTree

body_blend, outfit_blend, prof_path, out_blend = sys.argv[1:5]
C = {
    "z_low": 0.115,        # 각반의 아래 끝(열린 끝). 신발이 덮을 높이 안쪽이다(그림의 신발 위 끝은 0.175 m)
    "z_top": 0.935,        # 바지의 위 끝(튜닉 속). 몸은 0.92 위가 튜닉에 덮여 지워져 있다
    "join_above": 0.05,    # 다리의 관을 사타구니보다 이만큼 위까지 만든다 (허리의 관과 겹치게)
    "pelvis_from": 0.02,   # 허리의 관은 사타구니보다 이만큼 위부터 (아래로 내리면 두 넓적다리 사이를 치마처럼 건넌다)
    "step": 0.01,
    "ring_n": 56,
    "smooth_win": 5,       # 그림에서 잰 두께를 높이로 고르게 펴는 창 (cm)
    "ease_min": 0.004, "ease_max": 0.035,
    "vis_top": 0.66,       # 이 높이 위는 튜닉에 가려 그림에서 잴 수 없다: hidden의 두께로 잇는다
    "hidden": 0.010, "hidden_at": 0.76,
    "pelvis_ease": 0.008,
    # 감은 각반은 다리의 오목한 곳(아킬레스힘줄 위, 정강이 아래)을 따라 들어가지 않고 팽팽하게 건넌다. 옷 그림의
    # 가까운 다리도 뒷선이 종아리에서 신발까지 곧다. 높이마다 링의 각 방향으로, 위아래로 볼록하게 감싼 선까지 민다.
    # z0~z1(m) 안에서, 한 자리를 max(m)보다 많이 밀지 않는다. (사용자의 판정: 발목 위가 뒤로 쑥 들어갔다)
    "bridge": {"on": True, "z0": 0.115, "z1": None, "max": 0.025},   # z1이 None이면 각반의 위 끝
    "legging": {"top": None, "bottom": None, "lip_h": 0.012, "lip": 0.0015},  # None이면 legs.json의 값
    "voxel": 0.004,
    "smooth_iters": 10,
    "target_faces": 40000,
    "k_nearest": 6,
    "conflict_jump": 0.6, "conflict_r": 0.06, "conflict_iters": 240,  # 사타구니를 넓게 이어서 뛸 때 늘어남을 넓게 나눈다
    "iter_ref_verts": 16000,
    "gap_min": 0.003,      # 다듬은 뒤 살에서 이보다 가까운(또는 살 안으로 들어간) 곳은 밖으로 민다. 다듬기가 볼록한 곳을 줄인다
    "gap_spread": 6,       # 민 거리를 이웃으로 퍼뜨리는 횟수 (민 자리에 턱이 생기지 않게)
    # 튜닉 속에서 튜닉 가까이 있는 바지는 튜닉의 가중치를 따른다 (뛸 때 눌린 튜닉 밖으로 바지가 나오지 않게)
    "follow_outer": {"on": True, "name": "tunic", "hem0": 0.02, "hem1": 0.06, "gap0": 0.03, "gap1": 0.06},
    "mask": {"on": True, "margin": 0.03},
    # 형태로 넣는 잔 모양 (노멀 맵과 AO로 구워진다). 길이는 m
    "detail": {
        "on": True,
        "subdiv_below": 0.63,     # 이 높이 아래의 면은 한 번 나눠서 잔 모양을 담는다
        "wrap_pitch": 0.036,      # 각반의 띠가 한 바퀴 돌 때 올라가는 높이 (띠의 보이는 폭)
        "wrap_amp": 0.0025,       # 띠의 아래 끝이 앞 띠 위에 얹힌 두께
        "wrap_soft": 0.12,        # 띠의 끝에서 두께가 바뀌는 폭 (한 주기에 대한 비)
        "blouse_amp": 0.004,      # 각반 위로 부푼 천의 세로 주름의 깊이
        "blouse_out": 0.005,      # 각반의 위 끝 바로 위에서 천이 각반 밖으로 부푼 두께
        "blouse_lobes": 6, "blouse_h": 0.075,
        "knee_z": 0.537,          # 무릎 관절의 높이 (rig의 shin 머리)
        "knee_back": [[-0.022, 0.0025], [0.0, 0.003], [0.026, 0.0022]],   # 오금의 가로 주름: (무릎 높이에서, 깊이)
        "knee_front": [[-0.035, 0.0012], [0.045, 0.0012]],
        "crease_w": 0.004,
        "noise_amp": 0.0008,      # 천이 매끈한 관으로 보이지 않게 하는 3~8 cm의 얕은 굴곡
    },
    "color_trousers": [0.074, 0.034, 0.019],   # 그림의 바지(sRGB 76, 52, 38)를 선형으로
    "color_leggings": [0.038, 0.038, 0.038],   # 그림의 각반(sRGB 55, 55, 55)
}


def deep_update(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict): deep_update(a[k], v)
        else: a[k] = v


if len(sys.argv) > 5:
    import ast
    deep_update(C, json.load(open(sys.argv[5])) if os.path.exists(sys.argv[5]) else ast.literal_eval(sys.argv[5]))
P = json.load(open(prof_path))
LG = C["legging"]
if LG["top"] is None: LG["top"] = P["bands_front_marks"]["legging_top"]
if LG["bottom"] is None: LG["bottom"] = P["bands_front_marks"]["legging_bottom"]

# ---- 가리지 않은 몸: 단면과 가중치
bpy.ops.wm.open_mainfile(filepath=body_blend)
b0 = bpy.data.objects["hero-body"]
V = np.array([v.co for v in b0.data.vertices])
BF = [tuple(p.vertices) for p in b0.data.polygons]
gnames = [g.name for g in b0.vertex_groups]
gi = {n: i for i, n in enumerate(gnames)}
W = np.zeros((len(V), len(gnames)))
for v in b0.data.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight


def wsum(pred):
    return W[:, [i for n, i in gi.items() if pred(n)]].sum(1)


ARMCHAIN = ("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky")
w_arm = wsum(lambda n: n.startswith(ARMCHAIN))
low = (w_arm < 0.5) & (np.abs(V[:, 0]) < 0.30)
# 사타구니: 몸의 가운데(|x| < 1.5 cm)에 살이 있는 가장 낮은 높이
mid = low & (np.abs(V[:, 0]) < 0.015) & (V[:, 2] > 0.6) & (V[:, 2] < 1.0)
crotch = float(V[mid, 2].min())
print("사타구니의 높이 %.3f m, 각반 %.3f ~ %.3f m" % (crotch, LG["bottom"], LG["top"]))


# ---- 두께의 높이별 곡선
def curve(z, v):
    z = np.asarray(z, float); v = np.asarray(v, float)
    o = np.argsort(z); z, v = z[o], v[o]
    k = C["smooth_win"]
    v = np.convolve(np.pad(v, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
    v = np.clip(v, C["ease_min"], C["ease_max"])
    zv, zh = C["vis_top"], C["hidden_at"]
    top_v = float(np.interp(zv, z, v))

    def f(q):
        if q <= zv: return float(np.interp(q, z, v))
        t = min(1.0, (q - zv) / (zh - zv))
        return (1 - t) * top_v + t * C["hidden"]
    return f


FR = P["front"]; SD = P["side"]
zf = [r["z"] for r in FR]; zs = [r["z"] for r in SD]
E = {s: {"out": curve(zf, [r[s]["out"] for r in FR]), "in": curve(zf, [r[s]["in"] for r in FR])} for s in ("L", "R")}
E_front = curve(zs, [r["front"] for r in SD]); E_back = curve(zs, [r["back"] for r in SD])


def hull_ring(pts, c=None):
    hull = pts[ConvexHull(pts).vertices]
    if c is None: c = hull.mean(0)
    n = C["ring_n"]
    rad = np.zeros(n)
    for k in range(n):
        th = 2 * math.pi * k / n
        u = np.array([math.cos(th), math.sin(th)])
        best = 0.0
        for i in range(len(hull)):
            p, q = hull[i], hull[(i + 1) % len(hull)]
            d = q - p
            M = np.array([[u[0], -d[0]], [u[1], -d[1]]])
            if abs(np.linalg.det(M)) < 1e-12: continue
            r, s = np.linalg.solve(M, p - c)
            if r > 0 and -1e-9 <= s <= 1 + 1e-9: best = max(best, r)
        rad[k] = best
    return c, rad


def leg_ring(side, z):
    sgn = 1 if side == "L" else -1
    m = low & (np.abs(V[:, 2] - z) < 0.006) & (sgn * V[:, 0] > 0)
    pts = V[m][:, :2]
    if len(pts) < 8: return None
    c, rad = hull_ring(pts)
    out = []
    n = C["ring_n"]
    for k in range(n):
        th = 2 * math.pi * k / n
        ux, uy = math.cos(th), math.sin(th)
        lat = E[side]["out"](z) if sgn * ux > 0 else E[side]["in"](z)
        dep = E_back(z) if uy > 0 else E_front(z)
        off = ux * ux * lat + uy * uy * dep
        # 각반의 위 끝: 접힌 단만큼 조금 두껍게
        if LG["top"] - LG["lip_h"] <= z <= LG["top"]: off += LG["lip"]
        r = rad[k] + off
        out.append((c[0] + r * ux, c[1] + r * uy, z))
    return out


def bridge_rings(rings):
    """링의 방향마다 높이를 따라 바깥쪽 끝을 위로 볼록한 껍질까지 민다 (오목한 곳을 건넌다)."""
    B = C["bridge"]
    if not B["on"] or len(rings) < 3: return rings, 0.0
    R = np.array(rings, float)
    z = R[:, 0, 2]
    z1 = B["z1"] if B["z1"] is not None else LG["top"]
    idx = np.where((z >= B["z0"] - 1e-6) & (z <= z1 + 1e-6))[0]
    if len(idx) < 3: return rings, 0.0
    n = R.shape[1]
    most = 0.0
    for k in range(n):
        th = 2 * math.pi * k / n
        u = np.array([math.cos(th), math.sin(th)])
        sv = R[idx, k, :2] @ u
        zz = z[idx]
        # 위로 볼록한 껍질 (단조 사슬)
        hull = []
        for i in range(len(zz)):
            while len(hull) >= 2:
                a, b = hull[-2], hull[-1]
                if (zz[b] - zz[a]) * (sv[i] - sv[a]) - (sv[b] - sv[a]) * (zz[i] - zz[a]) >= 0:
                    hull.pop()
                else:
                    break
            hull.append(i)
        top = np.interp(zz, zz[hull], sv[hull])
        fill = np.clip(top - sv, 0, B["max"])
        R[idx, k, :2] += fill[:, None] * u
        most = max(most, float(fill.max()))
    return [list(map(tuple, r)) for r in R], most


def pelvis_ring(z):
    m = low & (np.abs(V[:, 2] - z) < 0.006)
    pts = V[m][:, :2]
    if len(pts) < 8: return None
    c, rad = hull_ring(pts)
    n = C["ring_n"]
    return [(c[0] + (rad[k] + C["pelvis_ease"]) * math.cos(2 * math.pi * k / n),
             c[1] + (rad[k] + C["pelvis_ease"]) * math.sin(2 * math.pi * k / n), z) for k in range(n)]


def smooth_rings(R):
    R = np.array(R)
    for _ in range(3):
        R[1:-1, :, :2] = 0.25 * R[:-2, :, :2] + 0.5 * R[1:-1, :, :2] + 0.25 * R[2:, :, :2]
    return R


def tube_mesh(name, R):
    nr, n = R.shape[0], R.shape[1]
    verts = [tuple(p) for ring in R for p in ring]
    faces = []
    for i in range(nr - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    c0 = len(verts); verts.append(tuple(R[0].mean(0)))
    c1 = len(verts); verts.append(tuple(R[-1].mean(0)))
    for k in range(n):
        faces.append((c0, (k + 1) % n, k))
        faces.append((c1, (nr - 1) * n + k, (nr - 1) * n + (k + 1) % n))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


# 관을 가리지 않은 몸의 파일에서 만든 뒤, 꼭짓점과 면만 꺼내 옷의 파일로 옮긴다
z0 = C["z_low"] - 0.01  # 아래 끝은 열어서 자르므로 조금 더 내려 만든다
tubes = []
centers = {}
for side in ("L", "R"):
    rings = []
    z = z0
    while z <= crotch + C["join_above"] + 1e-6:
        r = leg_ring(side, z)
        if r: rings.append(r)
        z += C["step"]
    rings, most = bridge_rings(rings)
    print("각반이 오목한 곳을 건넌 거리 (%s): 가장 많이 %.1f mm" % (side, most * 1000))
    Rs = smooth_rings(rings)
    centers[side] = np.array([[ring[:, 2].mean(), ring[:, 0].mean(), ring[:, 1].mean()] for ring in Rs])
    tubes.append(tube_mesh("leg_" + side, Rs))
rings = []
z = crotch + C["pelvis_from"]
while z <= C["z_top"] + 0.02:
    r = pelvis_ring(z)
    if r: rings.append(r)
    z += C["step"]
tubes.append(tube_mesh("pelvis", smooth_rings(rings)))

for o in bpy.context.scene.objects: o.select_set(False)
for t in tubes: t.select_set(True)
bpy.context.view_layer.objects.active = tubes[0]
bpy.ops.object.join()
tr = bpy.context.view_layer.objects.active
tr.name = "trousers"
rm = tr.modifiers.new("remesh", "REMESH"); rm.mode = "VOXEL"; rm.voxel_size = C["voxel"]
bpy.ops.object.modifier_apply(modifier=rm.name)

# ---- 발목과 허리를 평면으로 잘라 연다
bm = bmesh.new(); bm.from_mesh(tr.data)
for co, no in (((0, 0, C["z_low"]), (0, 0, -1)), ((0, 0, C["z_top"]), (0, 0, 1))):
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, clear_outer=True)
# 잘린 뒤 떨어져 남은 조각(관의 뚜껑 등)은 버리고 가장 큰 덩어리만 남긴다
bm.verts.ensure_lookup_table()
seen = set(); comps = []
for v in bm.verts:
    if v.index in seen: continue
    stack = [v]; comp = []
    seen.add(v.index)
    while stack:
        a = stack.pop(); comp.append(a)
        for e in a.link_edges:
            b = e.other_vert(a)
            if b.index not in seen: seen.add(b.index); stack.append(b)
    comps.append(comp)
comps.sort(key=len, reverse=True)
for comp in comps[1:]:
    bmesh.ops.delete(bm, geom=comp, context="VERTS")
bm.to_mesh(tr.data); bm.free(); tr.data.update()

# ---- 다듬고 줄인다 (열린 가장자리는 높이를 지킨다)
bpy.ops.object.select_all(action="DESELECT"); tr.select_set(True); bpy.context.view_layer.objects.active = tr
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.vertices_smooth(factor=0.5, repeat=C["smooth_iters"])
bpy.ops.object.mode_set(mode="OBJECT")
nf = len(tr.data.polygons)
if nf > C["target_faces"]:
    dm = tr.modifiers.new("dec", "DECIMATE"); dm.ratio = C["target_faces"] / nf
    bpy.ops.object.modifier_apply(modifier=dm.name)
# 열린 가장자리를 다시 평면 위로 (다듬기가 조금 움직인다)
bm = bmesh.new(); bm.from_mesh(tr.data)
for e in bm.edges:
    if e.is_boundary:
        for v in e.verts:
            v.co.z = C["z_low"] if v.co.z < 0.5 else C["z_top"]
bm.to_mesh(tr.data); bm.free()
bpy.ops.object.shade_smooth()
DT = C["detail"]
if DT["on"]:
    # 아래쪽의 면을 한 번 나눈다
    bm = bmesh.new(); bm.from_mesh(tr.data)
    sel = [e for e in bm.edges if e.verts[0].co.z < DT["subdiv_below"] and e.verts[1].co.z < DT["subdiv_below"]]
    bmesh.ops.subdivide_edges(bm, edges=sel, cuts=1, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.to_mesh(tr.data); bm.free(); tr.data.update()
    TVd = np.array([v.co for v in tr.data.vertices]); TNd = np.array([v.normal for v in tr.data.vertices])
    disp = np.zeros(len(TVd))
    WRAP = np.zeros((len(TVd), 2)); WRAP[:, 0] = 1.0  # 각반의 띠의 위상 (cos, sin). 텍스처에서 띠의 끝을 칠하는 데 쓴다
    for side, sgn in (("L", 1), ("R", -1)):
        m = (sgn * TVd[:, 0] > 0) & (TVd[:, 2] < crotch - 0.02)
        Cz = centers[side]
        cx = np.interp(TVd[m, 2], Cz[:, 0], Cz[:, 1]); cy = np.interp(TVd[m, 2], Cz[:, 0], Cz[:, 2])
        th = np.arctan2(TVd[m, 1] - cy, sgn * (TVd[m, 0] - cx))  # 0: 바깥, +90°: 뒤, -90°: 앞
        z = TVd[m, 2]; d = np.zeros(m.sum())
        # 각반: 아래에서 위로 감은 띠. 한 바퀴에 wrap_pitch만큼 올라가고, 띠의 아래 끝이 앞 띠 위에 얹힌다
        u = (z - C["z_low"]) / DT["wrap_pitch"] + th / (2 * math.pi)
        f = u - np.floor(u); w = DT["wrap_soft"]
        t = np.clip((f - (1 - w)) / w, 0, 1); t = t * t * (3 - 2 * t)
        saw = np.where(f < 1 - w, 1 - f, (1 - t) * w + t * 1.0)  # 띠의 아래 끝(1)에서 위로 갈수록 얇아진다(w)
        fade = np.clip((LG["top"] - LG["lip_h"] - z) / 0.006, 0, 1) * np.clip((z - C["z_low"]) / 0.004, 0, 1)
        d += DT["wrap_amp"] * saw * fade
        WRAP[np.where(m)[0]] = np.c_[np.cos(2 * np.pi * u), np.sin(2 * np.pi * u)]
        # 각반 위로 부푼 천: 각반에 모여 들어가는 세로 주름
        hb = z - LG["top"]
        bell = np.where((hb > 0) & (hb < DT["blouse_h"]), np.clip(np.sin(np.pi * np.clip(hb / DT["blouse_h"], 0, 1)), 0, 1) ** 1.5, 0)
        ph = 0.9 * np.sin(z * 37.0 + (1.3 if side == "L" else 2.1))
        d += DT["blouse_amp"] * bell * (0.5 + 0.5 * np.cos(DT["blouse_lobes"] * th + ph)) - DT["blouse_amp"] * 0.5 * bell
        # 각반의 위 끝에 걸쳐 늘어진 천: 1.5 cm 위에서 가장 많이 부풀고 6 cm 위에서 사라진다
        d += DT["blouse_out"] * np.where(hb > 0, np.clip(hb / 0.012, 0, 1) ** 0.5 * np.exp(-np.maximum(hb - 0.012, 0) / 0.025), 0)
        # 무릎: 뒤(오금)에는 가로 주름 셋, 앞에는 옅은 주름 둘
        kz = DT["knee_z"]
        back = np.clip(np.sin(th), 0, 1) ** 2; front = np.clip(-np.sin(th), 0, 1) ** 2
        for dz, a in DT["knee_back"]:
            zc = kz + dz + 0.004 * np.cos(2 * (th - np.pi / 2))  # 가운데가 조금 낮게 휜다
            d -= a * back * np.exp(-((z - zc) / DT["crease_w"]) ** 2)
        for dz, a in DT["knee_front"]:
            zc = kz + dz + 0.01 * np.cos(2 * th)
            d -= a * front * np.exp(-((z - zc) / (DT["crease_w"] * 1.6)) ** 2)
        disp[np.where(m)[0]] += d
    # 바지 전체의 얕은 굴곡 (각반에는 넣지 않는다)
    rng = np.random.default_rng(7)
    nz = np.zeros(len(TVd))
    for k in range(10):
        dirv = rng.normal(size=3); dirv /= np.linalg.norm(dirv)
        lam = rng.uniform(0.03, 0.08)
        nz += np.sin(TVd @ dirv * 2 * np.pi / lam + rng.uniform(0, 2 * np.pi))
    nz /= np.sqrt(10 / 2)
    on_tr = np.clip((TVd[:, 2] - LG["top"]) / 0.01, 0, 1)
    disp += DT["noise_amp"] * nz * on_tr
    # 열린 가장자리는 움직이지 않는다
    bm = bmesh.new(); bm.from_mesh(tr.data); bm.verts.ensure_lookup_table()
    for v in bm.verts:
        if any(e.is_boundary for e in v.link_edges): disp[v.index] = 0
    for v in bm.verts: v.co += Vector(TNd[v.index] * disp[v.index])
    bm.to_mesh(tr.data); bm.free(); tr.data.update()
    print("잔 모양: 가장 많이 나온 곳 %.1f mm, 들어간 곳 %.1f mm" % (disp.max() * 1000, disp.min() * 1000))
TVr = np.array([v.co for v in tr.data.vertices])
TFr = [tuple(p.vertices) for p in tr.data.polygons]
print("바지: 꼭짓점 %d, 면 %d" % (len(TVr), len(TFr)))

# ---- 살에 너무 가깝거나 살 안으로 들어간 곳을 밖으로 민다
bvh_b = BVHTree.FromPolygons([tuple(v) for v in V], BF)
Ed0 = np.array([tuple(e.vertices) for e in tr.data.edges])
bnd0 = np.zeros(len(TVr), bool)
_ec = {}
for f in TFr:
    for k in range(len(f)):
        e = tuple(sorted((f[k], f[(k + 1) % len(f)]))); _ec[e] = _ec.get(e, 0) + 1
for e, c in _ec.items():
    if c == 1: bnd0[list(e)] = True
D = np.zeros((len(TVr), 3)); need = np.zeros(len(TVr))
for i in range(len(TVr)):
    loc, nrm, fi, dd = bvh_b.find_nearest(Vector(TVr[i]))
    if loc is None: continue
    s_ = (Vector(TVr[i]) - loc).dot(nrm)
    if s_ < C["gap_min"]:
        need[i] = C["gap_min"] - s_; D[i] = np.array(nrm) * need[i]
n_push = int((need > 0).sum()); mx = need.max()
for _ in range(C["gap_spread"]):
    S_ = np.zeros_like(D); c_ = np.zeros(len(TVr))
    np.add.at(S_, Ed0[:, 0], D[Ed0[:, 1]]); np.add.at(S_, Ed0[:, 1], D[Ed0[:, 0]])
    np.add.at(c_, Ed0[:, 0], 1); np.add.at(c_, Ed0[:, 1], 1)
    avg = S_ / np.maximum(c_, 1)[:, None]
    # 민 거리는 줄이지 않고, 이웃의 평균이 더 크면 그만큼 따라 민다
    big = np.linalg.norm(avg, axis=1) > np.linalg.norm(D, axis=1)
    D[big] = avg[big]
D[bnd0, 2] = 0.0  # 열린 가장자리의 높이는 그대로
TVr = TVr + D
for i, v in enumerate(tr.data.vertices): v.co = Vector(TVr[i])
print("살에 가까운 곳을 밖으로 밈: 꼭짓점 %d, 가장 많이 민 거리 %.1f mm" % (n_push, mx * 1000))

# ---- 가중치: 안쪽으로 쏜 빛이 처음 닿는 살
tr.data.update()
TN = np.array([v.normal for v in tr.data.vertices])
legs_idx = np.where(low)[0]
tree = cKDTree(V[legs_idx])
d, nn = tree.query(TVr, k=C["k_nearest"])
wgt = 1.0 / np.maximum(d, 1e-4) ** 2; wgt /= wgt.sum(1, keepdims=True)
TW = np.einsum("nk,nkg->ng", wgt, W[legs_idx[nn]])
hit = 0
for i in range(len(TVr)):
    o = Vector(TVr[i]); dd = -Vector(TN[i])
    loc, nrm, fi, dist = bvh_b.ray_cast(o + dd * 0.001, dd, 0.08)
    if loc is None or nrm.dot(dd) > 0: continue
    vs = BF[fi]; Pv = V[list(vs)]
    dv = np.linalg.norm(Pv - np.array(loc), axis=1); ww = 1 / np.maximum(dv, 1e-5) ** 2; ww /= ww.sum()
    TW[i] = ww @ W[list(vs)]; hit += 1
print("빛으로 가중치를 받은 꼭짓점:", hit, "/", len(TVr))

import scipy.sparse as sps
Ed = np.array([tuple(e.vertices) for e in tr.data.edges])
A = sps.coo_matrix((np.ones(2 * len(Ed)), (np.r_[Ed[:, 0], Ed[:, 1]], np.r_[Ed[:, 1], Ed[:, 0]])), shape=(len(TVr),) * 2).tocsr()
deg = np.asarray(A.sum(1)).ravel(); A = sps.diags(1.0 / np.maximum(deg, 1)) @ A
ISC = max(1.0, len(TVr) / C["iter_ref_verts"])
nbr = [[] for _ in range(len(TVr))]
for a_, b_ in Ed: nbr[a_].append(b_); nbr[b_].append(a_)
jump = np.array([np.abs(TW[nb] - TW[i]).sum(1).max() if nb else 0 for i, nb in enumerate(nbr)])
hot = jump > C["conflict_jump"]
if hot.any():
    dz, _ = cKDTree(TVr[hot]).query(TVr)
    R = dz < C["conflict_r"]
    for _ in range(int(round(C["conflict_iters"] * ISC))):
        avg = A @ TW
        TW[R] = avg[R]
    print("가중치를 이은 꼭짓점:", int(R.sum()), "(튀는 곳", int(hot.sum()), ")")
order = np.argsort(-TW, axis=1)
keep = np.zeros_like(TW, bool); np.put_along_axis(keep, order[:, :4], True, axis=1)
TW = np.where(keep, TW, 0); TW /= np.maximum(TW.sum(1, keepdims=True), 1e-9)

# ---- 옷의 파일로 옮긴다
me_data = (TVr.copy(), list(TFr))
bpy.ops.wm.open_mainfile(filepath=outfit_blend)
rig = bpy.data.objects["rig"]; body = bpy.data.objects["hero-body"]
me = bpy.data.meshes.new("trousers"); me.from_pydata([tuple(v) for v in me_data[0]], [], me_data[1]); me.update()
tr = bpy.data.objects.new("trousers", me); bpy.context.scene.collection.objects.link(tr)
for p in tr.data.polygons: p.use_smooth = True
FO = C["follow_outer"]
outer = bpy.data.objects.get(FO["name"]) if FO["on"] else None
if outer is not None:
    # 쉬는 자세의 튜닉에서 가장 가까운 점과 그 점의 가중치, 튜닉의 가장자리(아랫단 등)까지의 거리를 구한다
    rig.data.pose_position = "REST"; bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); oe = outer.evaluated_get(dg); om = oe.to_mesh()
    OV = np.array([v.co for v in om.vertices]); OF = [tuple(p.vertices) for p in om.polygons]; oe.to_mesh_clear()
    rig.data.pose_position = "POSE"
    on = [g.name for g in outer.vertex_groups]
    OW = np.zeros((len(OV), len(gnames)))
    gi = {n: i for i, n in enumerate(gnames)}
    for v in outer.data.vertices:
        for g in v.groups:
            if on[g.group] in gi: OW[v.index, gi[on[g.group]]] = g.weight
    ec = {}
    for f in OF:
        for k in range(len(f)):
            e = tuple(sorted((f[k], f[(k + 1) % len(f)]))); ec[e] = ec.get(e, 0) + 1
    obnd = sorted({v for e, c in ec.items() if c == 1 for v in e})
    kdb = cKDTree(OV[obnd])
    bvh_o = BVHTree.FromPolygons([tuple(v) for v in OV], OF)

    def sstep(a, b, x):
        t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
    TWo = np.zeros_like(TW); sgn = np.zeros(len(TVr)); dbd = np.zeros(len(TVr))
    for i in range(len(TVr)):
        loc, nrm, fi, dd = bvh_o.find_nearest(Vector(TVr[i]))
        if loc is None: sgn[i] = 9; continue
        sgn[i] = (Vector(TVr[i]) - loc).dot(nrm)
        vs = list(OF[fi]); dv = np.linalg.norm(OV[vs] - np.array(loc), axis=1)
        ww = 1 / np.maximum(dv, 1e-5) ** 2; ww /= ww.sum(); TWo[i] = ww @ OW[vs]
        dbd[i] = kdb.query(np.array(loc))[0]
    tf = sstep(FO["hem0"], FO["hem1"], dbd) * (1 - sstep(FO["gap0"], FO["gap1"], np.abs(sgn))) * (sgn < 0)
    TW = (1 - tf[:, None]) * TW + tf[:, None] * TWo
    order = np.argsort(-TW, axis=1)
    keep = np.zeros_like(TW, bool); np.put_along_axis(keep, order[:, :4], True, axis=1)
    TW = np.where(keep, TW, 0); TW /= np.maximum(TW.sum(1, keepdims=True), 1e-9)
    print("튜닉의 가중치를 따르는 꼭짓점: 모두 따름 %d, 일부 따름 %d" % (int((tf > 0.99).sum()), int(((tf > 0.01) & (tf <= 0.99)).sum())))
for n in gnames: tr.vertex_groups.new(name=n)
for j, g in enumerate(tr.vertex_groups):
    idx = np.where(TW[:, j] > 1e-4)[0]
    for i in idx: g.add([int(i)], float(TW[i, j]), "REPLACE")
tr.parent = rig
am = tr.modifiers.new("Armature", "ARMATURE"); am.object = rig
if DT["on"]:
    assert len(WRAP) == len(tr.data.vertices)
    for k, nm in enumerate(("wrap_c", "wrap_s")):
        at = tr.data.attributes.new(nm, "FLOAT", "POINT"); at.data.foreach_set("value", WRAP[:, k].astype(np.float32))


def mat(name, col):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = tuple(col) + (1,); b.inputs["Roughness"].default_value = 0.9
    return m


tr.data.materials.append(mat("trousers", C["color_trousers"]))
tr.data.materials.append(mat("leggings", C["color_leggings"]))
nleg = 0
for p in tr.data.polygons:
    zc = p.center.z
    if zc < LG["top"]:
        p.material_index = 1; nleg += 1
print("각반의 면 %d / %d" % (nleg, len(tr.data.polygons)))

# ---- 바지에 덮인 살을 지운다
if C["mask"]["on"]:
    BVm = np.array([v.co for v in body.data.vertices])
    bvh_t = BVHTree.FromPolygons([tuple(v) for v in me_data[0]], me_data[1])
    ecount = {}
    for f in me_data[1]:
        for k in range(len(f)):
            e = tuple(sorted((f[k], f[(k + 1) % len(f)]))); ecount[e] = ecount.get(e, 0) + 1
    bverts = sorted({v for e, c in ecount.items() if c == 1 for v in e})
    dB, _ = cKDTree(me_data[0][bverts]).query(BVm)
    inside = np.zeros(len(BVm), bool)
    for i in range(len(BVm)):
        if not (C["z_low"] < BVm[i, 2] < C["z_top"] + 0.02): continue
        loc, nrm, fi, dd = bvh_t.find_nearest(Vector(BVm[i]))
        inside[i] = loc is not None and (Vector(BVm[i]) - loc).dot(nrm) < 0
    gb = [g.name for g in body.vertex_groups]
    Wm = np.zeros((len(BVm), len(gb)))
    for v in body.data.vertices:
        for g in v.groups: Wm[v.index, g.group] = g.weight
    w_hand = Wm[:, [i for i, n in enumerate(gb) if n.startswith(ARMCHAIN)]].sum(1)
    near_ankle = (BVm[:, 2] < C["z_low"] + 0.08) & (dB < C["mask"]["margin"])
    hide = inside & ~near_ankle & (w_hand < 0.5)
    bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
    dead = [f for f in bm.faces if all(hide[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=dead, context="FACES_ONLY")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(body.data); bm.free(); body.data.update()
    print("바지에 덮인 살을 지움: 면 %d개, 남은 몸 꼭짓점 %d" % (len(dead), len(body.data.vertices)))
json.dump({"crotch": crotch, "legging": LG, "z_low": C["z_low"], "z_top": C["z_top"]},
          open(out_blend.replace(".blend", "-legwear.json"), "w"), indent=1)
bp = outfit_blend.replace(".blend", "-belt-parts.npy")
if os.path.exists(bp):
    import shutil
    shutil.copy(bp, out_blend.replace(".blend", "-belt-parts.npy"))
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
