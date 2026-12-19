"""주인공에게 입힐 튜닉의 형태를 만들어서 몸과 같은 뼈대에 묶는다.

실행: python3 pipeline/humanoid/garment.py <몸.blend> <profiles.json> <출력.blend> [설정.json]
- 몸통과 치맛자락: 몸의 쉬는 자세(A)의 메시를 높이마다 잘라 볼록 껍질을 구하고, 옷 그림에서 잰 두께(profiles.json)만큼 넓혀서 관을 만든다.
  이 관은 loft_top(가슴의 위쪽)까지만 만든다. 가로로 자른 단면으로는 어깨 위에 뜨는 두께를 정할 수 없기 때문이다.
- 어깨와 목둘레: 몸의 살을 법선 방향으로 조금 부풀린 껍질로 덮는다.
- 소매: 팔을 축에 수직으로 잘라 단면을 구하고, 근육의 굴곡을 따르지 않게 반지름을 팔의 길이 방향으로 고르게 편 관을 만든다.
- 이 모두를 복셀 리메시로 합치고, 아랫단과 목둘레와 소맷부리를 평면으로 잘라 열고, 겉면을 다듬고 면의 수를 줄인다.
- 가중치: 옷의 꼭짓점에서 안쪽으로 쏜 빛이 닿는 살의 가중치를 받는다. 이웃과 가중치가 크게 다른 곳(겨드랑이)은 둘레를 고르게 메우고,
  치맛자락은 가중치를 고르게 펴서 두 다리 사이에서 찢어지지 않게 한다.
- 옷에 덮여 보이지 않는 몸의 면은 지운다(mask). 움직일 때 살이 옷을 뚫고 나와 보이는 일을 막는다.
"""
import json
import math
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from scipy.spatial import ConvexHull

body_blend, prof_path, out_blend = sys.argv[1:4]
C = {
    "hem": 0.690,          # 아랫단의 높이 (m)
    "top": 1.620,          # 몸통 관의 맨 위 (목둘레는 아래의 neck 평면으로 자른다)
    "neck": [-0.06, 1.565, 0.08, 1.630],  # 목둘레를 자르는 평면: 앞(y, z)에서 뒤(y, z)로 기운다. 옷 그림의 목깃 위 끝에 맞춤
    "hem_extra": 0.03,     # 관을 아랫단보다 이만큼 더 내려 만들고, 아랫단의 평면으로 자른다
    "cuff_extra": 0.03,
    "crotch": 0.86,        # 이보다 아래에서는 두 다리를 하나로 감싼다
    "step": 0.01,
    "ring_n": 72,
    "loft_top": 1.40,      # 단면으로 만드는 몸통의 위 끝. 그 위(어깨, 목둘레)는 살을 부풀린 껍질로 만든다
    "loft_taper": [1.30, 1.40],
    "shell": {"torso": 0.009, "arm": 0.010, "arm_far": 0.10, "arm_far_t": 0.003, "neck": 0.006, "neck_z": 1.52, "cut_z": 0.80},  # 살을 법선 방향으로 부풀린 두께 (m)
    "lat_arm_zone": [1.27, 1.47, 0.015],  # 팔과 몸통이 앞모습에서 겹치는 높이: 옆 두께를 이 값으로 둔다
    # 높이(z)마다 그림에서 잰 두께에 곱하는 값 (사이는 선형). 그림의 허리띠 위 두께는 띠 위로 부푼 천까지 잰 값이라,
    # 그대로 매끈한 관으로 만들면 한 치수 큰 옷처럼 보였다. 띠 위로 부푼 천은 belt.py가 따로 만든다
    "ease_scale": [[1.08, 1.0], [1.14, 0.55], [1.45, 0.55]],
    "ease_min": 0.012,     # ease_scale을 곱한 뒤의 가장 작은 두께
    "top_band": 0.012,     # 어깨 위에서 천이 살 위로 뜨는 높이
    "sleeve_off": [[0.0, 0.010], [0.3, 0.014], [0.6, 0.014], [1.0, 0.016], [1.6, 0.012], [2.0, 0.009]],  # 팔의 마디 (0 어깨, 1 팔꿈치, 2 손목). 위팔은 품을 줄임
    "sleeve_end": 0.0,     # 손목에서 소맷부리까지 (m, +는 손 쪽)
    "sleeve_start": 0.02,  # 위팔의 소매 관은 어깨관절에서 이만큼 떨어진 곳부터 (어깨의 위는 껍질이 덮는다)
    "sleeve_smooth": [8, 8],  # 소매의 반지름을 고르게 펴는 창 (고리 수, 고리 하나 = 1 cm). 4이면 소매에 가로 띠가 보였다
    "voxel": 0.005,
    "smooth_iters": 14, "smooth_lambda": 1.0,  # 합친 겉면을 다듬는 횟수. 8이면 가슴과 위팔에 이음매가 더 보였다
    "target_faces": 60000,  # 1만 6천이면 허리띠가 모은 주름이 얼룩처럼 보였다
    "torso_arm_max": 0.5,  # 몸통의 천이 가중치를 받을 살: 팔의 가중치가 이보다 작은 곳
    "k_nearest": 6,
    "weight_src": "ray",   # ray: 안쪽으로 쏜 빛이 닿는 살, part: 부위별로 가장 가까운 살
    "seam_band": 0.03, "seam_iters": 0,
    "conflict_jump": 0.6, "conflict_r": 0.035, "conflict_iters": 150,
    "color": [0.037, 0.088, 0.205],  # 옷 그림의 파랑 (sRGB 54, 84, 125)을 선형으로
    "mask": {"on": True, "margin": 0.04, "margin_neck": 0.07, "zmin": 0.92},
    "skirt_smooth": {"z_top": 0.95, "iters": 40, "hips_share": 0.0},
    # 앞가슴의 오목한 곳(복장뼈의 골, 대흉근 아래의 턱)을 천이 건너가게 한다. 높이마다 앞쪽의 볼록 껍질(가로)과,
    # x마다 앞쪽의 볼록 껍질(세로)까지 천을 앞으로만 민다. 껍질이 살을 그대로 따라서 가슴 가운데에 세로 줄이 보였다.
    "bridge": {"on": True, "zh": [1.22, 1.52], "zv": [1.12, 1.47], "x": 0.16, "fall": 0.03, "smooth": 20},
    "iter_ref_verts": 16000,  # 가중치를 펴는 횟수(conflict_iters, seam_iters, skirt_smooth.iters)는 꼭짓점이 이만큼일 때의 값이다.
                              # 꼭짓점이 많으면 모서리가 짧아져서 같은 횟수로 펴지는 거리가 줄므로, 횟수에 (꼭짓점의 수 / 이 값)을 곱한다
}
if len(sys.argv) > 4:
    C.update(json.load(open(sys.argv[4])))
P = json.load(open(prof_path))

bpy.ops.wm.open_mainfile(filepath=body_blend)
body = bpy.data.objects["hero-body"]
rig = bpy.data.objects["rig"]
V = np.array([v.co for v in body.data.vertices])
gnames = [g.name for g in body.vertex_groups]
W = np.zeros((len(V), len(gnames)))
for v in body.data.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
gi = {n: i for i, n in enumerate(gnames)}
def wsum(pred):
    idx = [i for n, i in gi.items() if pred(n)]
    return W[:, idx].sum(1)
ARMCHAIN = ("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky")
w_arm = wsum(lambda n: n.startswith(ARMCHAIN))
w_head = wsum(lambda n: n.startswith(("head", "ponytail")))

# ---- 두께의 높이별 곡선
def prof(rows, col, lo=0.74, smooth=5):
    z = np.array([r[0] for r in rows]); v = np.array([r[col] for r in rows])
    k = np.ones(smooth) / smooth
    v = np.convolve(np.pad(v, smooth // 2, mode="edge"), k, mode="valid")
    v = np.clip(v, 0.006, 0.10)
    v = np.where(z < lo, np.interp(lo, z, v), v)
    return lambda q: float(np.interp(q, z, v))
latR = prof(P["front_lat"], 1); latL = prof(P["front_lat"], 2)
depF = prof(P["side_dep"], 1); depB = prof(P["side_dep"], 2)
za0, za1, za_v = C["lat_arm_zone"]

def ring_at(z):
    band = C["top_band"] if z > 1.40 else 0.0
    m = (V[:, 2] > z - 0.006 - band) & (V[:, 2] < z + 0.006) & (w_head < 0.5)
    if z < 1.15:
        m &= np.abs(V[:, 0]) < 0.33
    m &= w_arm < 0.5
    pts = V[m][:, :2]
    if len(pts) < 8:
        return None
    hull = pts[ConvexHull(pts).vertices]
    c = hull.mean(0)
    n = C["ring_n"]
    out = []
    for k in range(n):
        th = 2 * math.pi * k / n
        u = np.array([math.cos(th), math.sin(th)])
        best = 0.0
        for i in range(len(hull)):
            p, q = hull[i], hull[(i + 1) % len(hull)]
            d = q - p
            M = np.array([[u[0], -d[0]], [u[1], -d[1]]])
            if abs(np.linalg.det(M)) < 1e-12:
                continue
            r, s = np.linalg.solve(M, p - c)
            if r > 0 and -1e-9 <= s <= 1 + 1e-9:
                best = max(best, r)
        cx2, sy2 = math.cos(th) ** 2, math.sin(th) ** 2
        lat = (latL(z) if math.cos(th) > 0 else latR(z))
        if za0 <= z <= za1:
            lat = za_v
        dep = (depB(z) if math.sin(th) > 0 else depF(z))
        es = np.array(C["ease_scale"], float)
        k_es = float(np.interp(z, es[:, 0], es[:, 1]))
        if k_es != 1.0:
            lat = max(C["ease_min"], lat * k_es) if lat > C["ease_min"] else lat
            dep = max(C["ease_min"], dep * k_es) if dep > C["ease_min"] else dep
        off = cx2 * lat + sy2 * dep
        # 위 끝에 가까울수록 두께를 살 껍질(shell)의 두께로 줄여, 단면 몸통이 끝나는 곳에 턱이 생기지 않게 한다
        lt0, lt1 = C["loft_taper"]
        if z > lt0:
            k_ = min(1.0, (z - lt0) / max(1e-6, lt1 - lt0))
            off = (1 - k_) * off + k_ * C["shell"]["torso"]
        out.append((c[0] + (best + off) * u[0], c[1] + (best + off) * u[1], z))
    return out

rings = []
z = C["hem"] - C["hem_extra"]
while z <= C["loft_top"] + 1e-6:
    r = ring_at(z)
    if r:
        rings.append(r)
    z += C["step"]
# 고리의 중심이 높이마다 흔들리지 않게 고리 전체를 위아래로 고르게 편다 (세 번)
R = np.array(rings)
for _ in range(3):
    R[1:-1, :, :2] = 0.25 * R[:-2, :, :2] + 0.5 * R[1:-1, :, :2] + 0.25 * R[2:, :, :2]

def tube_mesh(name, R, closed=True):
    nr, n = R.shape[0], R.shape[1]
    verts = [tuple(p) for ring in R for p in ring]
    faces = []
    for i in range(nr - 1):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n
            faces.append((a, b, b + n, a + n))
    if closed:
        c0 = len(verts); verts.append(tuple(R[0].mean(0)))
        c1 = len(verts); verts.append(tuple(R[-1].mean(0)))
        for k in range(n):
            faces.append((c0, (k + 1) % n, k))
            faces.append((c1, (nr - 1) * n + k, (nr - 1) * n + (k + 1) % n))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob

parts = [tube_mesh("tunic_torso", R)]

# ---- 소매
arm_bones = rig.data.bones
so = np.array(C["sleeve_off"])
for side in ("L", "R"):
    J = [np.array(arm_bones[f"upper_arm.{side}"].head_local), np.array(arm_bones[f"forearm.{side}"].head_local),
         np.array(arm_bones[f"hand.{side}"].head_local)]
    wa = wsum(lambda n: n.startswith(("upper_arm", "forearm")) and n.endswith("." + side))
    wa_h = wsum(lambda n: n.startswith(("upper_arm", "forearm", "hand")) and n.endswith("." + side))
    for seg in range(2):
        a, b = J[seg], J[seg + 1]
        L = np.linalg.norm(b - a); ax = (b - a) / L
        e1 = np.cross(ax, [0, 1, 0]); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
        t0 = C["sleeve_start"] if seg == 0 else -0.03
        t1 = L + (0.03 if seg == 0 else C["sleeve_end"] + C["cuff_extra"])
        rs = []
        t = t0
        while t <= t1 + 1e-6:
            tq = min(max(t, 0.004), L - 0.004) if not (seg == 1 and t > L - 0.004) else t
            o = a + ax * tq
            d = V - o
            along = d @ ax
            rad = np.linalg.norm(d - np.outer(along, ax), axis=1)
            ww = wa_h if seg == 1 else wa
            m = (np.abs(along) < 0.006) & (rad < 0.10) & (ww > 0.3)
            if m.sum() >= 8:
                q = np.stack([d[m] @ e1, d[m] @ e2], 1)
                hull = q[ConvexHull(q).vertices]; c = hull.mean(0)
                u_pos = seg + max(0.0, min(1.0, t / L))
                off = float(np.interp(u_pos, so[:, 0], so[:, 1]))
                n = 40
                radii = np.zeros(n)
                for k in range(n):
                    th = 2 * math.pi * k / n
                    u = np.array([math.cos(th), math.sin(th)])
                    best = 0.0
                    for i in range(len(hull)):
                        p, qq = hull[i], hull[(i + 1) % len(hull)]
                        dd = qq - p
                        M = np.array([[u[0], -dd[0]], [u[1], -dd[1]]])
                        if abs(np.linalg.det(M)) < 1e-12:
                            continue
                        r, s_ = np.linalg.solve(M, p - c)
                        if r > 0 and -1e-9 <= s_ <= 1 + 1e-9:
                            best = max(best, r)
                    radii[k] = best
                rs.append((t, c, radii, off))
            t += 0.01
        if len(rs) >= 2:
            # 소매는 근육의 굴곡을 따르지 않는 매끈한 관이다: 단면의 반지름을 팔의 길이 방향으로 고르게 편다.
            # 먼저 ±sm_max 안의 가장 큰 값을 잡아 오목한 곳을 메우고, ±sm_avg로 평균한 뒤, 살보다 안으로 들어가지 않게 한다.
            T_ = np.array([r_[0] for r_ in rs]); Cc = np.array([r_[1] for r_ in rs]); Rr = np.array([r_[2] for r_ in rs]); Of = np.array([r_[3] for r_ in rs])
            k1, k2 = C["sleeve_smooth"]
            def sm(X, k):
                g = np.exp(-0.5 * (np.arange(-k, k + 1) / (k / 2)) ** 2); out_ = np.zeros_like(X)
                for i in range(len(X)):
                    lo, hi = max(0, i - k), min(len(X), i + k + 1); gg = g[lo - i + k:hi - i + k]
                    out_[i] = (gg[:, None] * X[lo:hi]).sum(0) / gg.sum()
                return out_
            Rs = sm(np.maximum(sm(Rr, k1), Rr), k2)
            Cs = np.array([Cc[max(0, i - k2):i + k2 + 1].mean(0) for i in range(len(Cc))])
            ring_pts = []
            for i in range(len(T_)):
                ring = []
                for k in range(len(Rs[i])):
                    th = 2 * math.pi * k / len(Rs[i]); u = np.array([math.cos(th), math.sin(th)])
                    pp = Cs[i] + (Rs[i][k] + Of[i]) * u
                    # 고리를 쉬는 자리(t)로 옮긴다: 축 위의 자리는 t를 따르고 단면은 tq에서 잰 것이다
                    ring.append(tuple(a + ax * T_[i] + e1 * pp[0] + e2 * pp[1]))
                ring_pts.append(ring)
            rs = ring_pts
        if len(rs) >= 2:
            parts.append(tube_mesh(f"sleeve_{side}{seg}", np.array(rs)))

# ---- 살을 부풀린 껍질: 몸을 법선 방향으로 부풀린다. 머리와 손, 넓적다리 아래는 옷의 밖에서 잘려 나갈 곳으로 모아
# 형태를 닫힌 채로 둔다 (구멍을 내고 막으면 머리와 손의 경계가 고르지 않아 잘 막히지 않는다).
sh = C["shell"]
w_hand = wsum(lambda n: n.startswith(("hand", "thumb", "index", "middle", "ring", "pinky")))
me = body.data.copy(); me.name = "tunic_shell"
ob = bpy.data.objects.new("tunic_shell", me); bpy.context.scene.collection.objects.link(ob)
ob.shape_key_clear()  # 얼굴 표정의 shape key는 필요 없고, 있으면 리메시를 적용할 수 없다
nrm0 = np.array([v.normal for v in body.data.vertices])
wrist = {}
for side in ("L", "R"):
    h = Vector(arm_bones[f"forearm.{side}"].head_local); w_ = Vector(arm_bones[f"hand.{side}"].head_local)
    wrist[side] = w_ + (w_ - h).normalized() * 0.03
head_pt = Vector((0, 0.0, 1.70))
sh_joint = {sd: Vector(arm_bones[f"upper_arm.{sd}"].head_local) for sd in ("L", "R")}
leg_pt = {}
for side in ("L", "R"):
    a_ = Vector(arm_bones[f"thigh.{side}"].head_local); b_ = Vector(arm_bones[f"thigh.{side}"].tail_local)
    t_ = (a_.z - sh["cut_z"]) / (a_.z - b_.z); leg_pt[side] = a_ + (b_ - a_) * t_
w_handL = wsum(lambda n: n.startswith(("hand", "thumb", "index", "middle", "ring", "pinky")) and n.endswith(".L"))
for v in me.vertices:
    i = v.index
    if w_head[i] > 0.5:
        v.co = head_pt
    elif w_hand[i] > 0.5:
        v.co = wrist["L" if w_handL[i] > 0.25 else "R"]
    elif v.co.z < sh["cut_z"]:
        v.co = leg_pt["L" if v.co.x > 0 else "R"]
    else:
        t_ = sh["arm"] if w_arm[i] >= 0.5 else sh["torso"]
        if w_arm[i] >= 0.5:
            # 어깨관절에서 arm_far보다 먼 팔은 소매 관이 덮으므로 껍질을 살 안으로 넣는다 (껍질이 소매 밖으로 나와 띠가 지지 않게)
            sd_ = "L" if v.co.x > 0 else "R"
            if (v.co - sh_joint[sd_]).length > sh["arm_far"]:
                t_ = sh["arm_far_t"]
        if v.co.z > sh["neck_z"] and abs(v.co.x) < 0.12:
            t_ = sh["neck"]  # 목둘레는 목에 붙는다
        v.co = v.co + Vector(nrm0[i]) * t_
ob.vertex_groups.clear()
parts.append(ob)

# ---- 합치기 (합치기 전에 부위마다 형태를 남겨, 합친 뒤 꼭짓점이 어느 부위에서 왔는지 가린다)
from mathutils.bvhtree import BVHTree
part_bvh = []
for p_ in parts:
    lab = {"tunic_torso": "torso", "tunic_shell": "shell"}.get(p_.name) or ("L" if p_.name.startswith("sleeve_L") else "R")
    part_bvh.append((lab, BVHTree.FromPolygons([tuple(v.co) for v in p_.data.vertices], [tuple(f.vertices) for f in p_.data.polygons])))
bpy.ops.object.select_all(action="DESELECT")
for p in parts:
    p.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
bpy.ops.object.join()
tun = bpy.context.view_layer.objects.active
tun.name = "tunic"; tun.data.name = "tunic"
mod = tun.modifiers.new("remesh", "REMESH"); mod.mode = "VOXEL"; mod.voxel_size = C["voxel"]; mod.adaptivity = 0.0
bpy.ops.object.modifier_apply(modifier=mod.name)

# ---- 아랫단, 목둘레, 소맷부리를 평면으로 잘라 연다
bm = bmesh.new(); bm.from_mesh(tun.data)
def cut(geom_faces, co, no):
    """geom_faces의 면들을 평면으로 자르고, 평면의 no 쪽을 지운다."""
    fs = set(geom_faces)
    es = {e for f in fs for e in f.edges}; vs = {v for f in fs for v in f.verts}
    r = bmesh.ops.bisect_plane(bm, geom=list(vs) + list(es) + list(fs), plane_co=co, plane_no=no, clear_outer=True)
    return r
bm.faces.ensure_lookup_table()
cut(list(bm.faces), (0, 0, C["hem"]), (0, 0, -1))
yf, zf, yb, zb = C["neck"]
nrm = Vector((0, -(zb - zf) / (yb - yf), 1)).normalized()
bm.faces.ensure_lookup_table()
cut([f for f in bm.faces if f.calc_center_median().z > 1.45 and math.hypot(f.calc_center_median().x, 0) < 0.2],
    (0, yf, zf), tuple(nrm))
for side in ("L", "R"):
    h = Vector(arm_bones[f"forearm.{side}"].head_local); w = Vector(arm_bones[f"hand.{side}"].head_local)
    ax = (w - h).normalized(); p = w + ax * C["sleeve_end"]
    bm.faces.ensure_lookup_table()
    reg = []
    for f in bm.faces:
        c = f.calc_center_median(); d = c - h; al = d.dot(ax)
        if al > 0.05 and (d - ax * al).length < 0.12:
            reg.append(f)
    cut(reg, tuple(p), tuple(ax))
# 잘린 뒤 떨어져 남은 작은 조각을 지운다
bm.verts.ensure_lookup_table()
import collections
seen = set(); comps = []
for v in bm.verts:
    if v in seen: continue
    q = collections.deque([v]); seen.add(v); comp = []
    while q:
        u = q.popleft(); comp.append(u)
        for e in u.link_edges:
            o = e.other_vert(u)
            if o not in seen: seen.add(o); q.append(o)
    comps.append(comp)
comps.sort(key=len, reverse=True)
for comp in comps[1:]:
    bmesh.ops.delete(bm, geom=comp, context="VERTS")
print("떨어진 조각:", len(comps) - 1)
bm.to_mesh(tun.data); bm.free()

# ---- 면을 고르게 편다: 단면 몸통과 살 껍질이 만나는 곳의 턱, 소매의 띠를 없앤다. 가장자리(아랫단, 목둘레, 소맷부리)는 그대로 둔다.
if C["smooth_iters"] > 0:
    ls = tun.modifiers.new("ls", "LAPLACIANSMOOTH")
    ls.iterations = C["smooth_iters"]; ls.lambda_factor = C["smooth_lambda"]; ls.lambda_border = 0.0
    ls.use_volume_preserve = True; ls.use_normalized = True
    bpy.context.view_layer.objects.active = tun
    bpy.ops.object.modifier_apply(modifier=ls.name)

# ---- 면의 수 줄이기
nf = len(tun.data.polygons)
if nf > C["target_faces"]:
    d = tun.modifiers.new("dec", "DECIMATE"); d.ratio = C["target_faces"] / nf
    bpy.ops.object.modifier_apply(modifier=d.name)
bpy.ops.object.shade_smooth()

# ---- 앞가슴의 오목한 곳을 건너는 천
def lower_hull(u, w):
    """점 (u, w)의 아래쪽 볼록 껍질을 u의 함수로 돌려준다 (w가 작을수록 앞)"""
    o = np.argsort(u)
    H = []
    for p in zip(u[o], w[o]):
        while len(H) >= 2 and (H[-1][0] - H[-2][0]) * (p[1] - H[-2][1]) - (H[-1][1] - H[-2][1]) * (p[0] - H[-2][0]) <= 0:
            H.pop()
        H.append(p)
    H = np.array(H)
    return lambda q: np.interp(q, H[:, 0], H[:, 1])


bc_ = C["bridge"]
if bc_["on"]:
    P0 = np.array([v.co for v in tun.data.vertices])
    P = P0.copy()
    E = np.array([e.vertices for e in tun.data.edges])

    def ramp(v, a, b):
        return np.clip((v - a) / (b - a), 0, 1)
    f = bc_["fall"]
    zlo, zhi = min(bc_["zh"][0], bc_["zv"][0]), max(bc_["zh"][1], bc_["zv"][1])
    wgt = ramp(bc_["x"] - np.abs(P0[:, 0]), 0, f) * ramp(P0[:, 2] - zlo, 0, f) * ramp(zhi - P0[:, 2], 0, f)

    def hull_push(P):
        """지금의 형태에서 가로와 세로의 앞쪽 볼록 껍질까지 앞으로 밀 거리 (음수)"""
        dy = np.zeros(len(P))
        for z in np.arange(bc_["zh"][0], bc_["zh"][1] + 1e-9, 0.004):
            m = np.abs(P[:, 2] - z) <= 0.002
            if m.sum() < 20:
                continue
            Q = P[m]
            mid = 0.5 * (Q[:, 1].min() + Q[:, 1].max())
            F = (Q[:, 1] < mid) & (np.abs(Q[:, 0]) < bc_["x"] + 0.08)
            h = lower_hull(Q[F, 0], Q[F, 1])
            idx = np.where(m)[0][(Q[:, 1] < mid) & (np.abs(Q[:, 0]) < bc_["x"])]
            dy[idx] = np.minimum(dy[idx], h(P[idx, 0]) - P[idx, 1])
        for x in np.arange(-bc_["x"], bc_["x"] + 1e-9, 0.004):
            m = (np.abs(P[:, 0] - x) <= 0.002) & (P[:, 2] > bc_["zv"][0] - 0.03) & (P[:, 2] < bc_["zv"][1] + 0.03) & (P[:, 1] < 0)
            if m.sum() < 10:
                continue
            h = lower_hull(P[m, 2], P[m, 1])
            idx = np.where(m & (P[:, 2] >= bc_["zv"][0]) & (P[:, 2] <= bc_["zv"][1]))[0]
            dy[idx] = np.minimum(dy[idx], h(P[idx, 2]) - P[idx, 1])
        return dy

    # 가로의 껍질까지 민 뒤 세로의 껍질까지 민다. 칸(4 mm)의 계단은 민 거리를 이웃과 고르게 펴서 없앤다(앞으로만 민다).
    # 겉면의 y 자체를 펴면 껍질이 원래의 겉면에 닿는 곳에서 꺾여 새 주름이 생겼고, 밀기와 펴기를 되풀이하면
    # 원래의 골이 다시 살아났다.
    d = hull_push(P) * wgt
    P[:, 1] += d
    d = np.minimum(d, (hull_push(P) + d) * wgt)
    for _ in range(bc_["smooth"]):
        s_ = np.zeros(len(P)); c_ = np.zeros(len(P))
        np.add.at(s_, E[:, 0], d[E[:, 1]]); np.add.at(s_, E[:, 1], d[E[:, 0]])
        np.add.at(c_, E[:, 0], 1); np.add.at(c_, E[:, 1], 1)
        d = np.minimum(0.0, 0.5 * d + 0.5 * s_ / np.maximum(c_, 1))
    P[:, 1] = P0[:, 1] + d
    dy = P[:, 1] - P0[:, 1]
    for v in tun.data.vertices:
        v.co.y = P[v.index, 1]
    print(f"앞가슴의 오목한 곳을 메움: 꼭짓점 {int((dy < -0.0005).sum())}, 가장 많이 민 거리 {-dy.min() * 1000:.1f} mm")

# ---- 가중치
# 몸통의 천은 몸통의 살(팔의 가중치가 0.5 미만)에서만, 소매의 천은 그쪽 팔의 살에서만 가중치를 받는다.
# 가장 가까운 면에서 받으면 겨드랑이 둘레의 천이 팔의 가중치를 받아, 팔이 내려갈 때 몸통 안으로 들어간다.
from scipy.spatial import cKDTree
TV = np.array([v.co for v in tun.data.vertices])
lab = []
for p in TV:
    best = min(part_bvh, key=lambda lb: lb[1].find_nearest(Vector(p))[3])
    lab.append(best[0])
lab = np.array(lab, dtype=object)
if (lab == "shell").any():
    tr = cKDTree(V); _, nn = tr.query(TV[lab == "shell"])
    wl = wsum(lambda n: n.startswith(ARMCHAIN) and n.endswith(".L"))[nn]; wr = wsum(lambda n: n.startswith(ARMCHAIN) and n.endswith(".R"))[nn]
    lab[lab == "shell"] = np.where(wl >= 0.5, "L", np.where(wr >= 0.5, "R", "torso"))
lab = lab.astype(str)
w_armL = wsum(lambda n: n.startswith(ARMCHAIN) and n.endswith(".L"))
w_armR = wsum(lambda n: n.startswith(ARMCHAIN) and n.endswith(".R"))
subsets = {"torso": (w_arm < C["torso_arm_max"]) & (w_head < 0.5), "L": w_armL > 0.5, "R": w_armR > 0.5}
TW = np.zeros((len(TV), len(gnames)))
K = C["k_nearest"]
for key, msk in subsets.items():
    sel = lab == key
    if not sel.any(): continue
    idx = np.where(msk)[0]
    tree = cKDTree(V[idx])
    d, nn = tree.query(TV[sel], k=K)
    wgt = 1.0 / np.maximum(d, 1e-4) ** 2
    wgt /= wgt.sum(1, keepdims=True)
    TW[sel] = np.einsum("nk,nkg->ng", wgt, W[idx[nn]])
print("부위별 꼭짓점:", {k: int((lab == k).sum()) for k in ("torso", "L", "R")})
if C["weight_src"] == "ray":
    # 옷의 꼭짓점에서 안쪽(법선의 반대)으로 빛을 쏘아 처음 닿는 살의 가중치를 받는다. 겨드랑이 아래 옆구리의 천은
    # 옆구리의 살에, 소매 안쪽의 천은 팔의 살에 닿는다. 빛이 닿지 않으면(18 cm 안에 살이 없으면) 위의 값을 쓴다.
    BF = [tuple(p_.vertices) for p_ in body.data.polygons]
    bb = BVHTree.FromPolygons([tuple(v) for v in V], BF)
    TN = np.array([v.normal for v in tun.data.vertices])
    hit = 0
    for i in range(len(TV)):
        o = Vector(TV[i]); d = -Vector(TN[i])
        loc, nrm, fi, dist = bb.ray_cast(o + d * 0.001, d, 0.18)
        if loc is None: continue
        if nrm.dot(d) > 0: continue  # 살의 안쪽 면에 닿음(옷이 살 안에 있음): 건너뛴다
        vs = BF[fi]; P = V[list(vs)]
        dd = np.linalg.norm(P - np.array(loc), axis=1); ww = 1 / np.maximum(dd, 1e-5) ** 2; ww /= ww.sum()
        TW[i] = ww @ W[list(vs)]; hit += 1
    print("빛으로 가중치를 받은 꼭짓점:", hit, "/", len(TV))

# 이웃 관계
import scipy.sparse as sps
nbr = [[] for _ in range(len(TV))]
for e in tun.data.edges:
    a_, b_ = e.vertices; nbr[a_].append(b_); nbr[b_].append(a_)
_E = np.array([tuple(e.vertices) for e in tun.data.edges]).reshape(-1, 2)
_A = sps.coo_matrix((np.ones(2 * len(_E)), (np.r_[_E[:, 0], _E[:, 1]], np.r_[_E[:, 1], _E[:, 0]])), shape=(len(TV), len(TV))).tocsr()
_deg = np.asarray(_A.sum(1)).ravel()
_A = sps.diags(1.0 / np.maximum(_deg, 1)) @ _A
def nbr_mean(TW):
    """이웃의 평균. 이웃이 없는 꼭짓점은 제 값"""
    avg = _A @ TW
    avg[_deg == 0] = TW[_deg == 0]
    return avg
ISC = max(1.0, len(TV) / C["iter_ref_verts"])
def n_iter(n):
    return int(round(n * ISC))
print("가중치를 펴는 횟수에 곱하는 값: %.2f (꼭짓점 %d)" % (ISC, len(TV)))
def smooth(TW, act, alpha, iters):
    for _ in range(n_iter(iters)):
        avg = nbr_mean(TW)
        TW = np.where(act[:, None], TW * (1 - alpha[:, None]) + avg * alpha[:, None], TW)
    return TW
# 몸통과 소매의 이음매: 이음매에서 seam_band 안의 꼭짓점만 고르게 편다
seam = np.array([any(lab[j] != lab[i] for j in nb) for i, nb in enumerate(nbr)])
tree_seam = cKDTree(TV[seam]) if seam.any() else None
if tree_seam is not None:
    ds, _ = tree_seam.query(TV)
    band = ds < C["seam_band"]
    alpha = 0.5 * np.clip(1 - ds / C["seam_band"], 0, 1)
    TW = smooth(TW, band, alpha, C["seam_iters"])
# 가중치가 이웃과 크게 다른 곳(겨드랑이의 꺾인 곳처럼 한 점은 옆구리를, 이웃은 팔을 따라가는 곳)을 찾아,
# 그 둘레 conflict_r 안에서만 바깥의 가중치를 경계값으로 두고 고르게 잇는다(조화 보간). 바깥은 바꾸지 않는다.
if C["conflict_r"] > 0:
    jump = np.zeros(len(TV))
    for i, nb in enumerate(nbr):
        if nb: jump[i] = np.abs(TW[nb] - TW[i]).sum(1).max()
    hot = jump > C["conflict_jump"]
    if hot.any():
        dz, _ = cKDTree(TV[hot]).query(TV)
        R = dz < C["conflict_r"]
        for _ in range(n_iter(C["conflict_iters"])):
            avg = nbr_mean(TW)
            TW[R] = avg[R]
        print("가중치를 이은 꼭짓점:", int(R.sum()), "(튀는 곳", int(hot.sum()), ")")
# 치맛자락: 가랑이 아래의 가중치를 이웃끼리 고르게 편다
sk = C["skirt_smooth"]; zt = sk["z_top"]
act = TV[:, 2] < zt
blend = np.clip((zt - TV[:, 2]) / max(1e-6, zt - C["crotch"]), 0, 1)
TW = smooth(TW, act, 0.5 * blend, sk["iters"])
if sk.get("hips_share", 0) > 0:
    hs = sk["hips_share"] * blend
    legs = [gi[n] for n in gi if n.startswith(("thigh", "shin", "foot", "toe"))]
    moved = TW[:, legs].sum(1) * hs
    TW[:, legs] *= (1 - hs)[:, None]
    TW[:, gi["hips"]] += moved
# 게임(glTF)에 맞춰 한 꼭짓점에 뼈 4개까지
order = np.argsort(-TW, axis=1)
keep = np.zeros_like(TW, bool); np.put_along_axis(keep, order[:, :4], True, axis=1)
TW = np.where(keep, TW, 0)
TW /= np.maximum(TW.sum(1, keepdims=True), 1e-9)
for g in body.vertex_groups:
    tun.vertex_groups.new(name=g.name)
for j, g in enumerate(tun.vertex_groups):
    idx = np.where(TW[:, j] > 1e-4)[0]
    for i in idx:
        g.add([int(i)], float(TW[i, j]), "REPLACE")
np.save(out_blend.replace(".blend", "-label.npy"), np.array([{"torso": 0, "L": 1, "R": 2}[x] for x in lab]))

am = tun.modifiers.new("Armature", "ARMATURE"); am.object = rig
tun.parent = rig
mat = bpy.data.materials.new("tunic"); mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = tuple(C["color"]) + (1,)
mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
tun.data.materials.clear()  # 합친 부위에서 몸의 재질 칸이 따라왔다
tun.data.materials.append(mat)
for p_ in tun.data.polygons:
    p_.material_index = 0
print("튜닉: 꼭짓점 %d, 면 %d" % (len(tun.data.vertices), len(tun.data.polygons)))

# ---- 옷에 완전히 덮인 살을 지운다 (옷을 입은 판에서만). 동작 중에 살이 옷을 뚫고 나오지 않고, 그릴 삼각형도 준다.
# 목둘레, 소맷부리, 아랫단에서 margin 안의 살과, 치맛자락 밑으로 들여다보일 수 있는 zmin 아래의 살은 남긴다.
mk = C["mask"]
if mk["on"]:
    TF_ = [tuple(p_.vertices) for p_ in tun.data.polygons]
    bvh_t = BVHTree.FromPolygons([tuple(v.co) for v in tun.data.vertices], TF_)
    ecount = {}
    for f in TF_:
        for k in range(len(f)):
            e = tuple(sorted((f[k], f[(k + 1) % len(f)]))); ecount[e] = ecount.get(e, 0) + 1
    bverts = sorted({v for e, c in ecount.items() if c == 1 for v in e})
    TVr = np.array([v.co for v in tun.data.vertices])
    dB, _ = cKDTree(TVr[bverts]).query(V)
    inside = np.zeros(len(V), bool)
    for i in range(len(V)):
        loc, nrm, fi, d = bvh_t.find_nearest(Vector(V[i]))
        inside[i] = loc is not None and (Vector(V[i]) - loc).dot(nrm) < 0
    margin = np.where(V[:, 2] > 1.40, mk["margin_neck"], mk["margin"])
    hide = inside & (dB > margin) & (V[:, 2] > mk["zmin"]) & (w_head < 0.5) & (w_hand < 0.5)
    bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
    dead = [f for f in bm.faces if all(hide[v.index] for v in f.verts)]
    nsk = len(body.data.shape_keys.key_blocks) if body.data.shape_keys else 0
    bmesh.ops.delete(bm, geom=dead, context="FACES_ONLY")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(body.data); bm.free(); body.data.update()
    nsk2 = len(body.data.shape_keys.key_blocks) if body.data.shape_keys else 0
    print(f"덮인 살을 지움: 면 {len(dead)}개, 남은 몸 꼭짓점 {len(body.data.vertices)} (shape key {nsk} -> {nsk2})")
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
