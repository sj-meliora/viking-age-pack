"""입력 그림에서 사람의 모델을 만든다. (1단계: 형태와 뼈대)

실행: python3 pipeline/humanoid/build.py pipeline/characters/father.json <출력 폴더> [복장]

무엇을 만들지는 설정의 부품 목록(parts)을 따른다. 윤곽에서는 치수만 잰다.
부품별 지침은 pipeline/parts.md에 있다.

순서:
1. analyze.py로 앞모습과 옆모습의 윤곽을 재서 몸의 각 부분을 고리 모양의 관으로 만든다.
2. 겹쳐 놓은 관들을 한 덩어리로 합치고(복셀 리메시), 목표한 면의 수까지 줄인다.
3. 관에 적어 둔 뼈의 가중치를 합친 덩어리로 옮기고, 뼈대를 넣는다.
"""
import json
import math
import os
import sys

import bpy
import bmesh  # bpy를 먼저 불러와야 한다.
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import analyze as A  # noqa: E402

cfg = A.load_config(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
OUT = sys.argv[2]
has = lambda kind: bool(A.parts_of(cfg, kind))
os.makedirs(OUT, exist_ok=True)
H = cfg["height"]
NAME = cfg["name"]
SEG = 24

# ---------------------------------------------------------------- 그림 분석
front = A.View(os.path.join(ROOT, cfg["views"]["front"]), H)
F = A.analyze_front(front, find_hems=has("tunic"))
CX, S = F["cx"], front.S


def X(px):
    return (px - CX) / S


zs_head = [front.z(r[0]) for r in F["head_rings"]]
zs_torso = [front.z(r[0]) for r in F["torso_rings"]]
zs_leg = None
if cfg.get("legs_from_side") and F["legs"]:
    zs_leg = [front.z(r[0]) for r in F["legs"]["L"]["rings"]]
sides = {}
for facing in ("left", "right"):
    if facing in cfg["views"]:
        v = A.View(os.path.join(ROOT, cfg["views"][facing]), H)
        sides[facing] = (v, A.analyze_side(v, facing, zs_head, zs_torso, zs_leg))
keys = ["head_front", "head_back", "torso_front", "torso_back"] + (["leg_front", "leg_back"] if zs_leg else [])
prof = {k: np.mean([p[k] for _, p in sides.values()], axis=0) for k in keys}
if not has("tunic") and F["crotch"]:
    # 맨몸의 골반: 가랑이 바로 위에서는 앞뒤 윤곽을 그 위의 값으로 고정한다. 옆모습에서
    # 속옷의 앞섶과 엉덩이의 아래쪽이 급하게 꺾이는데, 그대로 따르면 가랑이에 가로 줄이 생긴다.
    zt = np.array(zs_torso)
    hold = zt < front.z(F["crotch"]) + 0.05 * H
    if hold.any() and not hold.all():
        i0 = int(np.argmax(hold)) - 1
        for k in ("torso_front", "torso_back"):
            prof[k] = np.array(prof[k], float)
            prof[k][hold] = prof[k][i0]
if zs_leg:
    # 다리의 앞뒤 윤곽은 고르게 다듬는다. 속옷의 단이 끝나는 자리가 다리에 턱으로 남지 않게 한다.
    ker = np.array([1, 2, 3, 4, 3, 2, 1], float)
    for k in ("leg_front", "leg_back"):
        pad = np.pad(prof[k], 3, mode="edge")
        prof[k] = np.convolve(pad, ker / ker.sum(), mode="valid")

# 뼈의 높이. 윤곽에서 찾은 경계와 키에 대한 비율로 정한다.
Z_NECK = front.z(F["head_bot"]) - 0.010 * H
Z_HEAD = Z_NECK + 0.045 * H
Z_CHEST = front.z(F["armpit"]) + 0.025 * H
Z_HIP = 0.49 * H
Z_SPINE = Z_HIP + 0.42 * (Z_CHEST - Z_HIP)
Z_KNEE, Z_ANKLE = 0.27 * H, 0.05 * H

# ---------------------------------------------------------------- 관 조립
bm = bmesh.new()
weights = {}
FRONT = Vector((0, -1, 0))
XAX = Vector((1, 0, 0))
UP = Vector((0, 0, 1))


def add_ring(c, a, b, ra, rb, w, n=SEG, ra_back=None):
    """ra_back: b의 반대쪽(몸의 뒤쪽) 절반에서 쓰는 폭. 달걀꼴의 단면을 만든다."""
    vs = []
    for k in range(n):
        t = 2 * math.pi * k / n
        r = ra
        if ra_back is not None and math.sin(t) < 0:
            u = -math.sin(t)
            r = ra + (ra_back - ra) * (u * u * (3 - 2 * u))
        v = bm.verts.new(Vector(c) + a * (r * math.cos(t)) + b * (rb * math.sin(t)))
        weights[v] = w(v.co) if callable(w) else dict(w)
        vs.append(v)
    return vs


def skin(rings, round_start=True, round_end=True):
    """고리들을 이어서 관을 만든다. 끝은 작은 고리를 하나 더 두어 둥글게 닫는다.

    옷의 밑단처럼 날카롭게 끝나야 하는 쪽은 둥글게 닫지 않는다.
    """
    rings = list(rings)
    for end, nxt in ((0, 1), (-1, -2)):
        if not (round_start if end == 0 else round_end):
            continue
        ring = rings[end]
        c = sum((v.co for v in ring), Vector()) / len(ring)
        c1 = sum((v.co for v in rings[nxt]), Vector()) / len(ring)
        d = (c - c1).normalized() if (c - c1).length > 1e-6 else Vector((0, 0, 0))
        rmin = min((v.co - c).length for v in ring)
        cap = []
        for v in ring:
            q = bm.verts.new(c + (v.co - c) * 0.6 + d * (0.4 * rmin))
            weights[q] = dict(weights[v])
            cap.append(q)
        if end == 0:
            rings.insert(0, cap)
        else:
            rings.append(cap)
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for k in range(n):
            bm.faces.new((r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]))
    bm.faces.new(rings[0])
    bm.faces.new(rings[-1])


def clamp01(t):
    return min(1.0, max(0.0, t))


def torso_w(co):
    z = co.z
    if z >= Z_CHEST:
        return {"chest": 1}
    if z >= Z_SPINE:
        t = (z - Z_SPINE) / (Z_CHEST - Z_SPINE)
        return {"chest": t, "spine": 1 - t}
    if z >= Z_HIP:
        t = (z - Z_HIP) / (Z_SPINE - Z_HIP)
        return {"spine": t, "hips": 1 - t}
    # 치맛자락: 아래로 갈수록 허벅지를 따라간다.
    t = clamp01((Z_HIP - z) / (0.17 * H)) * 0.75
    left = clamp01(0.5 + co.x / (0.07 * H))
    return {"hips": 1 - t, "thigh.L": t * left, "thigh.R": t * (1 - left)}


def build_torso():
    global torso_at
    k = cfg.get("torso_depth_scale", 1.0)
    rows, rings = [], []
    # 어깨의 꼭대기: 목에서 내려오는 비탈이 끝나고 폭이 다 벌어지는 줄.
    sh_top = next((r for r, c, h in F["torso_rings"] if h >= 0.95 * F["half_armpit"]), F["armpit"])
    taper = cfg.get("shoulder_depth_taper", 0.42)
    for (row, c, h), yf, yb in zip(F["torso_rings"], prof["torso_front"], prof["torso_back"]):
        # 어깨보다 위(목으로 올라가는 비탈)에서는 폭이 주는 만큼 두께도 줄인다.
        kk = k * min(1.0, h / F["half_armpit"]) ** 0.6
        # 어깨는 가슴보다 얇다. 겨드랑이에서 어깨의 꼭대기로 올라가면서 두께를 줄인다.
        # 줄이지 않으면 몸통의 윗부분이 팔의 앞뒤로 튀어나와서 상자처럼 보인다.
        if row < F["armpit"]:
            kk *= 1 - taper * clamp01((F["armpit"] - row) / max(1.0, F["armpit"] - sh_top)) ** 1.5
        rows.append((row, X(c), (yf + yb) / 2, h / S, (yb - yf) / 2 * kk))
        rings.append(add_ring((X(c), (yf + yb) / 2, front.z(row)), XAX, FRONT, h / S,
                              (yb - yf) / 2 * kk, torso_w))
    skin(rings, round_end=not F["hems"])
    rows = np.array(rows)
    at = lambda row: [float(np.interp(row, rows[:, 0], rows[:, i])) for i in (1, 2, 3, 4)]
    torso_at = at

    # 허리띠: 조인 자리에 모서리가 선 띠를 두른다. 띠가 없으면 조인 자리가 살이 접힌 것처럼 보인다.
    if F["belt_row"] and has("belt"):
        t = cfg.get("belt_thickness", 0.004 * H)
        half = cfg.get("belt_width", 0.022 * H) / 2 * S
        band = []
        for row in (F["belt_row"] - half, F["belt_row"] + half):
            x, y, ra, rb = at(row)
            band.append(add_ring((x, y, front.z(row)), XAX, FRONT, ra + t, rb + t, torso_w))
        skin(band, False, False)

    # 허리에 매단 물건: 몸통의 앞쪽 옆에 붙인다.
    sides_hung = {-1 if p["side"] == "R" else 1 for p in A.parts_of(cfg, "hung_item")}
    for acc in F["accessories"]:
        if acc["side"] not in sides_hung:
            continue
        rg = []
        for row, h, ex in acc["rings"]:
            x, y, ra, rb = at(row)
            e = ex / S
            rg.append(add_ring((x + acc["side"] * (h / S - 0.2 * e), y - 0.5 * rb, front.z(row)), XAX, FRONT,
                               1.2 * e, max(0.45 * rb, 1.2 * e), torso_w))
        skin(rg)
    return (prof["torso_front"][0] + prof["torso_back"][0]) / 2


def build_head(y_torso_top):
    # 머리의 아래쪽은 앞(턱과 수염)이 넓고 뒤(목덜미)가 좁은 달걀꼴로 만든다.
    # 맨 아래에서는 뒤쪽 끝을 앞으로 당겨서, 턱과 수염이 목 앞으로 나오게 한다.
    rings = []
    n = len(F["head_rings"])
    neck_r = 0.034 * H
    for i, ((row, c, h), yf, yb) in enumerate(zip(F["head_rings"], prof["head_front"], prof["head_back"])):
        f = i / (n - 1)
        t = clamp01((f - 0.55) / 0.35)
        back = h / S + (min(h / S, neck_r * 1.15) - h / S) * t
        yb = yb - clamp01((f - 0.8) / 0.2) * 0.45 * (yb - yf)
        if has("beard"):  # 수염의 끝은 아래로 갈수록 좁아진다.
            h = h * (1 - 0.3 * clamp01((f - 0.78) / 0.22))
        rings.append(add_ring((X(c), (yf + yb) / 2, front.z(row)), XAX, FRONT, h / S,
                              max((yb - yf) / 2, 0.004 * H), {"head": 1}, ra_back=back))
    skin(rings)
    y_head = (prof["head_front"][-1] + prof["head_back"][-1]) / 2
    zb = front.z(F["head_bot"])
    rings = []
    for t in (0.0, 0.5, 1.0):  # 목
        z = zb + (0.035 - 0.06 * t) * H
        y = y_head + (y_torso_top - y_head) * t + 0.01 * H
        w = {"neck": 1} if t < 0.6 else {"neck": 0.5, "chest": 0.5}
        rings.append(add_ring((0, y, z), XAX, FRONT, 0.034 * H, 0.036 * H, w, 12))
    skin(rings)


def build_arm(sd, y_arm):
    arm = F["arms"][sd]
    up, fo, ha = "upper_arm." + sd, "forearm." + sd, "hand." + sd
    sh, el, wr = arm["shoulder"], arm["elbow"], arm["wrist"]
    n = len(arm["centers"])
    rings = []
    for i, (c, r, nm) in enumerate(zip(arm["centers"], arm["radii"], arm["normals"])):
        if i <= el:
            t = clamp01((i - sh) / max(1, el - sh))
            w = {"chest": 0.5 * (1 - clamp01(t * 3)), up: 1}
            if el - i <= 2:
                b = 0.5 - 0.25 * (el - i)
                w = {up: 1 - b, fo: b}
        elif i <= wr:
            b = clamp01(0.5 - 0.25 * (i - el)) if i - el <= 2 else 0
            w = {up: b, fo: 1 - b}
            if wr - i <= 1:
                w = {fo: 0.6 if i == wr else 0.85, ha: 0.4 if i == wr else 0.15}
        else:
            w = {ha: 1}
        # 손의 두께는 폭에 비례시키지 않고 손목의 굵기에서 정한다.
        # 폭에 비례시키면 손끝이 얇아져서 옆에서 주걱처럼 보인다.
        rb = r / S * 0.95
        if i > wr:
            t = (i - wr) / max(1, n - 1 - wr)
            rb = arm["radii"][wr] / S * (0.9 - 0.3 * t) * cfg.get("hand_thickness", 1.0)
        a = Vector((nm[0], 0, -nm[1]))
        if i == 0:
            # 어깨의 근육: 팔의 시작을 반구로 닫는다. 평평하게 닫으면 몸통의 모서리와
            # 팔 사이에 틈이 생겨서 팔을 끼워 넣은 것처럼 보인다.
            c1 = arm["centers"][1]
            ax = Vector((X(c1[0]) - X(c[0]), 0, front.z(c1[1]) - front.z(c[1]))).normalized()
            c0 = Vector((X(c[0]), y_arm, front.z(c[1])))
            for ang in (70, 45, 22):
                sn, cs = math.sin(math.radians(ang)), math.cos(math.radians(ang))
                rings.append(add_ring(c0 - ax * (r / S * sn), a, FRONT, r / S * cs, rb * cs, w))
        rings.append(add_ring((X(c[0]), y_arm, front.z(c[1])), a, FRONT, r / S, rb, w))
    skin(rings)


def build_leg(sd, y_leg):
    leg = F["legs"][sd]
    sg = 1 if sd == "L" else -1
    th, sh, ft = "thigh." + sd, "shin." + sd, "foot." + sd
    kd = cfg.get("leg_depth_ratio", 1.05)

    def w(co):
        k = clamp01(0.5 + (co.z - Z_KNEE) / (0.08 * H))
        f = clamp01((0.075 * H - co.z) / (0.055 * H)) * 0.6
        return {th: k * (1 - f), sh: (1 - k) * (1 - f), ft: f}

    rows = list(leg["rings"])
    # 옆모습에서 잰 다리의 앞뒤 위치와 두께: 줄 → (중심 y, 반두께)
    side_at = None
    if "leg_front" in prof:
        zr = np.array([front.z(r[0]) for r in rows])[::-1]
        yc = ((prof["leg_front"] + prof["leg_back"]) / 2)[::-1]
        hb = ((prof["leg_back"] - prof["leg_front"]) / 2)[::-1]
        side_at = lambda z: (float(np.interp(z, zr, yc)), float(np.interp(z, zr, hb)))
    step = rows[1][0] - rows[0][0]
    bare = not F["hems"]  # 옷자락이 없으면 골반이 드러난다.
    # 맨몸에서는 다리를 골반 안쪽까지 올려서 몸통과 겹친다. 같은 높이에서 각각 닫으면 줄이 남는다.
    top = rows[0][0] - 0.08 * H * S if bare else front.row(Z_HIP - 0.05 * H)
    r = rows[0][0] - step
    crotch_row = rows[0][0]
    while r > top:
        if bare:  # 다리의 윗부분이 골반의 절반을 채우게 해서 몸통과 턱 없이 잇는다.
            x, _, ra, _ = torso_at(r)
            rows.insert(0, (r, CX + (x + sg * ra * 0.5) * S, ra * 0.5 * S))
        else:  # 옷에 가려진 부분은 드러난 부분의 굵기를 그대로 쓴다.
            rows.insert(0, (r, rows[0][1], rows[0][2] * 0.99))
        r -= step
    r, c, h = rows[-1]
    for z, k in ((0.055 * H, 0.95), (0.03 * H, 0.9)):
        rows.append((front.row(z), c, h * k))
    rings = []
    for r, c, h in rows:
        y, rb = y_leg, h / S * kd
        if side_at:
            y, rb = side_at(front.z(min(max(r, leg["rings"][0][0]), leg["rings"][-1][0])))
            rb = min(max(rb, 0.8 * h / S), 1.35 * h / S)
        ring = add_ring((X(c), y, front.z(r)), XAX, FRONT, h / S, rb, w)
        if bare:
            # 골반: 다리의 맨 위는 몸통 단면의 절반 모양에서 시작해서, 가랑이 아래로
            # 내려가면서 다리의 타원으로 옮겨 간다. 타원 두 개를 그대로 몸통에 꽂으면
            # 몸통의 바닥이 선반처럼 남는다.
            tx, ty, ta, tb = torso_at(min(r, crotch_row - 4))
            tb0 = tb
            t = clamp01((r - crotch_row) / (0.075 * H * S))
            t = t * t * (3 - 2 * t)
            for k, v in enumerate(ring):
                an = 2 * math.pi * k / SEG
                ta_, tb = ta * 0.985, tb * (0.985 if r < crotch_row else 1.0)
                px = tx + ta_ * (0.5 * sg + 0.5 * math.cos(an))
                d = tb * math.sqrt(max(0.0, 1 - ((px - tx) / ta) ** 2))
                sn = math.sin(an)
                py = ty - max(-1.0, min(1.0, sn / 0.5)) * d  # 바깥쪽은 몸통의 단면과 정확히 겹친다.
                v.co.x += (px - v.co.x) * (1 - t)
                v.co.y += (py - v.co.y) * (1 - t)
        rings.append(ring)
    skin(rings)
    if side_at:
        y_leg = side_at(Z_ANKLE)[0]

    # 발: 앞쪽 바깥으로 뻗는 관. 치수는 키에 대한 비율로 정한다.
    Lf = cfg.get("foot_length", 0.15 * H)
    ax = X(c)
    splay = (X(leg["toe_x"]) - ax) * 0.9
    heel = Vector((ax - splay * 0.25, y_leg + 0.28 * Lf, 0))
    toe = Vector((ax + splay, y_leg - 0.72 * Lf, 0))
    fwd = (toe - heel).normalized()
    sidev = Vector((fwd.y, -fwd.x, 0))
    prof_f = [(0.00, 0.12, 0.26), (0.06, 0.17, 0.40), (0.16, 0.19, 0.45), (0.32, 0.21, 0.46),
              (0.50, 0.22, 0.38), (0.68, 0.215, 0.30), (0.84, 0.20, 0.25), (0.94, 0.165, 0.21),
              (1.00, 0.11, 0.15)]
    rings = []
    for t, hw, hh in prof_f:
        cc = heel.lerp(toe, t) + Vector((0, 0, hh * Lf / 2))
        rings.append(add_ring(cc, sidev, UP, hw * Lf, hh * Lf / 2, {ft: 1}, 16))
    skin(rings)
    return heel, toe


y_top = build_torso()
build_head(y_top)
i_arm = int(np.argmin([abs(r[0] - F["armpit"]) for r in F["torso_rings"]]))
y_arm = float((prof["torso_front"][i_arm] + prof["torso_back"][i_arm]) / 2)
y_leg = float((prof["torso_front"][-1] + prof["torso_back"][-1]) / 2)
feet = {}
for sd in "LR":
    build_arm(sd, y_arm)
    if F["legs"]:
        feet[sd] = build_leg(sd, y_leg)
for part in A.parts_of(cfg, "ponytail"):
    skin([add_ring((x, y, z), XAX, FRONT, r, r * 0.9, {"head": 1}, 12) for x, y, z, r in part["tube"]])

bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
bm.verts.index_update()

# ---------------------------------------------------------------- 한 덩어리로 합치기
bpy.ops.wm.read_factory_settings(use_empty=True)
src_mesh = bpy.data.meshes.new("src")
bm.to_mesh(src_mesh)
src = bpy.data.objects.new("src", src_mesh)
bpy.context.scene.collection.objects.link(src)
m = src.modifiers.new("remesh", "REMESH")
m.mode = "VOXEL"
m.voxel_size = cfg.get("voxel_size", 0.0035 * H)
m = src.modifiers.new("smooth", "SMOOTH")
m.factor, m.iterations = 0.5, cfg.get("smooth_iterations", 2)
dg = bpy.context.evaluated_depsgraph_get()
dense = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
ntri_dense = sum(len(p.vertices) - 2 for p in dense.polygons)
obj = bpy.data.objects.new(NAME, dense)
bpy.context.scene.collection.objects.link(obj)
m = obj.modifiers.new("decimate", "DECIMATE")
m.ratio = cfg.get("target_tris", 4000) / ntri_dense
dg = bpy.context.evaluated_depsgraph_get()
mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
mesh.name = NAME
obj.modifiers.clear()
obj.data = mesh
bpy.data.objects.remove(src)
for p in mesh.polygons:
    p.use_smooth = True
ntri = sum(len(p.vertices) - 2 for p in mesh.polygons)

# ---------------------------------------------------------------- 가중치 옮기기
tree = BVHTree.FromBMesh(bm)
names = sorted({k for w in weights.values() for k in w})
W = np.zeros((len(mesh.vertices), len(names)))
for v in mesh.vertices:
    loc, _, fi, _ = tree.find_nearest(v.co)
    fv = bm.faces[fi].verts
    d = np.array([(loc - q.co).length for q in fv]) + 1e-5
    k = (1 / d) / (1 / d).sum()
    for q, kk in zip(fv, k):
        for nme, val in weights[q].items():
            W[v.index, names.index(nme)] += kk * val
nb = [[] for _ in mesh.vertices]
for e in mesh.edges:
    a, b = e.vertices
    nb[a].append(b)
    nb[b].append(a)
for _ in range(cfg.get("weight_smooth", 2)):  # 관이 만나는 자리의 경계를 부드럽게 한다.
    W = np.array([0.5 * W[i] + 0.5 * W[nb[i]].mean(0) if nb[i] else W[i] for i in range(len(W))])
W[W < 0.02] = 0
W /= W.sum(1, keepdims=True)
bm.free()

# ---------------------------------------------------------------- 뼈대
def P(c, y=0.0):
    return Vector((X(c[0]), y, front.z(c[1])))


BONES = [("hips", (0, y_leg, Z_HIP), (0, y_leg, Z_SPINE), None),
         ("spine", (0, y_leg, Z_SPINE), (0, y_arm, Z_CHEST), "hips"),
         ("chest", (0, y_arm, Z_CHEST), (0, y_arm, Z_NECK), "spine"),
         ("neck", (0, y_top + 0.01 * H, Z_NECK), (0, y_top, Z_HEAD), "chest"),
         ("head", (0, y_top, Z_HEAD), (0, y_top, H), "neck")]
for sd in "LR":
    a = F["arms"][sd]
    c = a["centers"]
    BONES += [("upper_arm." + sd, P(c[a["shoulder"]], y_arm), P(c[a["elbow"]], y_arm), "chest"),
              ("forearm." + sd, P(c[a["elbow"]], y_arm), P(c[a["wrist"]], y_arm), "upper_arm." + sd),
              ("hand." + sd, P(c[a["wrist"]], y_arm), P(c[-1], y_arm), "forearm." + sd)]
    if F["legs"]:
        rg = np.array(F["legs"][sd]["rings"])
        xk = X(float(np.interp(front.row(Z_KNEE), rg[:, 0], rg[:, 1])))
        xa = X(rg[-1, 1])
        heel, toe = feet[sd]
        BONES += [("thigh." + sd, (X(rg[0, 1]), y_leg, Z_HIP), (xk, y_leg - 0.005 * H, Z_KNEE), "hips"),
                  ("shin." + sd, (xk, y_leg - 0.005 * H, Z_KNEE), (xa, y_leg + 0.01 * H, Z_ANKLE), "thigh." + sd),
                  ("foot." + sd, (xa, y_leg + 0.01 * H, Z_ANKLE), (toe.x, toe.y, 0.012 * H), "shin." + sd)]

arm = bpy.data.armatures.new("rig")
rig = bpy.data.objects.new("rig", arm)
bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for nme, h, t, parent in BONES:
    b = arm.edit_bones.new(nme)
    b.head, b.tail = Vector(h), Vector(t)
    if parent:
        b.parent = arm.edit_bones[parent]
        b.use_connect = (arm.edit_bones[parent].tail - Vector(h)).length < 1e-4
bpy.ops.object.mode_set(mode="OBJECT")
for nme, *_ in BONES:
    obj.vertex_groups.new(name=nme)
for i in range(len(W)):
    for j, nme in enumerate(names):
        if W[i, j] > 0 and nme in obj.vertex_groups:
            obj.vertex_groups[nme].add([i], float(W[i, j]), "REPLACE")
obj.parent = rig
obj.modifiers.new("Armature", "ARMATURE").object = rig

mat = bpy.data.materials.new(NAME)
mat.diffuse_color = (0.6, 0.6, 0.6, 1)
mesh.materials.append(mat)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, NAME + ".blend"))

# 평가 스크립트가 쓸 수 있도록, 그림마다 모델의 좌표를 그림의 좌표로 옮기는 방법을 적어 둔다.
reg = {"front": dict(axis="x", sign=1, c=CX, S=S, bot=front.bot)}
if "back" in cfg["views"]:
    vb = A.View(os.path.join(ROOT, cfg["views"]["back"]), H)
    reg["back"] = dict(axis="x", sign=-1, c=A.analyze_front(vb)["cx"], S=vb.S, bot=vb.bot)
for facing, (v, p) in sides.items():
    # y = -(sign * px - f0) / S 이므로 px = sign * (f0 - y * S)
    reg[facing] = dict(axis="y", sign=-p["sign"], c=p["sign"] * p["f0"], S=v.S, bot=v.bot)
info = dict(name=NAME, height=H, tris=ntri, verts=len(mesh.vertices), bones=len(BONES), views=reg,
            landmarks=dict(head_bot=F["head_bot"], armpit=F["armpit"], crotch=F["crotch"],
                           z_neck=Z_NECK, z_chest=Z_CHEST, z_hip=Z_HIP))
json.dump(info, open(os.path.join(OUT, "analysis.json"), "w"), indent=1)
print(f"삼각형 {ntri}개, 꼭짓점 {len(mesh.vertices)}개, 뼈 {len(BONES)}개")
