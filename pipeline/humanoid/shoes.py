"""주인공의 신발(발목까지 오는 가죽 신과 앞의 끈)을 만들어서 몸과 같은 뼈대에 묶는다.

실행: python3 pipeline/humanoid/shoes.py <몸.blend> <바지까지 입힌.blend> <출력.blend> [설정]
- <몸.blend>: 가리지 않은 몸(hero-body.blend). 발의 형태와 가중치는 이 몸에서 얻는다.
- <바지까지 입힌.blend>: legwear.py가 만든 파일. 신발을 더하고, 신발에 덮인 살을 지워서 저장한다.

방법 (Claude가 정한 결정):
- 껍질: 발목 아래의 몸을 1.5 mm 복셀로 채우고(기둥마다 아래에서 쏜 빛이 살을 지난 횟수로 안팎을 가린다), 신발 속에
  들어가는 각반의 단면 안쪽도 채운다. 이 덩어리를 close_r(1.5 cm)만큼 부풀렸다가 다시 깎아서(닫기) 발가락 사이,
  발목뼈 둘레, 발등과 정강이 사이의 오목한 곳을 메운다. 그 거리장(signed distance)을 smooth_sigma(7 mm)로 고르게
  펴서 발가락의 굴곡을 지우고, 여유(옆 8.5 mm, 발등 3 mm, 뒤꿈치 5 mm)만큼 바깥의 면을 marching cubes로 뽑는다.
  옷 그림에서 신발의 폭은 발보다 한쪽에 0.8~1.1 cm 컸다. 처음에는 살의 꼭짓점마다 공을 놓아 합쳤는데, 발가락의
  모양이 신발 겉에 그대로 드러나고 살이 비쳐 보여서 바꿨다.
- 발목 둘레: 발목 위로 올라가면 여유를 줄여서, 각반에서 collar_gap(2.5 mm)만 띄운다. 각반은 언제나 신발 안에 있도록
  각반에서 잰 거리와 둥글게(smin_k) 합친다. 각반의 감은 띠가 겹치는 세로 줄의 턱은 단면을 둘레로 고르게 펴서 지운다.
- 앞코: 발끝 둘레를 앞으로 toe_ext(1.25 cm)까지 밀고, 민 만큼 toe_taper의 비율로 깎아서 둥글게 뾰족한 코를 만든다.
- 발등: 발의 앞뒤 방향으로 세운 단면마다, vamp_z(8.5 cm) 아래를 볼록 껍질로 메운다. 그림의 신발처럼 발끝에서 끈의
  아래 끝까지 가죽이 비스듬히 올라간다. 메우지 않으면 발등이 낮고 발목 앞에서 꺾여서 양말처럼 보였다.
- 바닥: 평평한 얇은 바닥(sole_z)으로 자른다. 맨발의 바닥보다 3 mm 낮다(게임에서는 땅에 3 mm 묻힌다).
- 위 끝: 그림의 높이(0.172 m)에서 앞이 조금 낮게 기운 평면으로 잘라 연다.
- 면: 반씩 줄이고(target_faces), 가늘고 긴 삼각형의 모서리를 돌려 고르고, 이웃과 반대로 접힌 면의 둘레를 다듬는다.
- 끈: 발등 앞의 터진 곳의 두 가장자리를 두 가닥이 엇갈려 X자로 엮고, 위 끝의 매듭에서 나비 고리 둘과 늘어진 끝 둘이
  바깥 아래로 처진다. 모든 끈은 신발 겉을 따라 붙는다. 게임용 모델에서는 끈을 신발의 텍스처(색과 굴곡)에 구워 넣는다.
- 가중치: 가장 가까운 발의 살 k개의 가중치를 거리로 섞은 뒤, 신발의 면을 따라 w_smooth번 고르게 편다. 메운 곳(발등과
  정강이 사이)에서 발목을 굽힐 때 가죽이 한 줄로 접히지 않게 하려는 것이다. 끈은 가장 가까운 신발의 점을 따른다.
- 신발 속의 각반은 신발의 가중치를 따른다(위 끝에서 follow_from 위부터 섞기 시작한다). 그래서 걷고 뛰어도 각반이
  신발 밖으로 나오지 않는다.
- 신발에 덮여 보이지 않는 살은 지운다.
"""
import json
import math
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from scipy.ndimage import binary_opening, distance_transform_edt as edt, gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from skimage.measure import marching_cubes
from skimage.morphology import convex_hull_image

body_blend, outfit_blend, out_blend = sys.argv[1:4]
C = {
    "z_cut": 0.22,          # 가중치를 얻는 발의 살의 높이
    "close_r": 0.015,       # 발의 오목한 곳을 메우는 반지름 (닫기)
    "smooth_sigma": 0.007,  # 메운 발의 거리를 고르게 펴는 폭 (발가락의 굴곡을 지운다. 3, 5, 7 mm를 견줘 골랐다)
    "m_side": 0.0085, "m_top": 0.003, "m_heel": 0.005,   # 메운 발에서 신발 겉까지의 여유 (발등은 옷 그림의 옆모습에 맞춰 6에서 3 mm로 줄였다)
    "toe_ext": 0.0125, "toe_taper": 0.4, "toe_from": 0.04,   # 발끝 앞으로 미는 길이, 민 만큼 깎는 비율, 발끝에서 이만큼 뒤부터
    "vamp_z": 0.085, "vamp_from": 0.0,   # 발등을 볼록 껍질로 메우는 높이의 위 끝(10, 12, 14 cm를 견줘 10 cm를 골랐고, 발을 사진에 다시 맞춘 뒤 8.5 cm로 낮췄다), 발목뼈에서 이만큼 앞부터 (0이면 메우지 않는다)
    "collar_gap": 0.0025,   # 발목 둘레를 각반 밖으로 띄우는 거리
    "smin_k": 0.004,        # 신발과 각반의 둘레를 합칠 때 둥글게 잇는 폭
    "collar_from": [0.08, 0.13],          # 이 높이 사이에서 각반에 맞춘 여유로 넘어간다
    "gap_legging": 0.0015,  # 각반에서 최소한 이만큼 띄운다
    "sole_z": -0.003,
    "collar": {"z": 0.172, "tilt": 0.10},  # 위 끝의 높이와 기울기 (앞이 낮다)
    "voxel": 0.0015, "smooth_iters": 3, "target_faces": 22000,
    "gap_min": 0.002, "gap_spread": 4,
    "k_nearest": 8,
    "w_smooth": 30,         # 신발의 면을 따라 가중치를 고르게 펴는 횟수
    "follow_from": 0.012, "follow_depth": 0.008,   # 신발 속의 각반은 위 끝에서 follow_from 위부터 신발의 가중치를 섞기 시작해 follow_depth 아래에서 완전히 따른다
    "lace": {
        "r": 0.0017,            # 끈의 반지름 (1.2 mm는 그림의 끈보다 가늘어서 잘 보이지 않았다)
        "lift": 0.0015,         # 신발 겉에서 띄우는 거리
        "z0": 0.106, "z1": 0.152, "cross": 3,     # 발등 앞의 터진 곳을 엮는 높이와 X의 수
        "half_ang": 20.0,       # 터진 곳의 양쪽 가장자리 (앞에서 좌우로 잰 각도)
        "inward": 10.0,         # 매듭을 발의 안쪽(다른 발 쪽)으로 돌린 각도
        "loop_len": 0.028, "loop_h": 0.010, "loop_droop": 18.0,   # 나비 고리의 길이, 폭, 수평에서 처진 각도
        "tail_len": 0.045, "tail_ang": 52.0,                       # 늘어진 끝의 길이, 수직에서 바깥으로 벌어진 각도
    },
    "color_leather": [0.13, 0.055, 0.032],
    "color_lace": [0.07, 0.035, 0.022],
}


def deep_update(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict): deep_update(a[k], v)
        else: a[k] = v


if len(sys.argv) > 4:
    import ast
    deep_update(C, json.load(open(sys.argv[4])) if os.path.exists(sys.argv[4]) else ast.literal_eval(sys.argv[4]))
LC = C["lace"]


def sstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---- 가리지 않은 몸: 발의 살, 법선, 가중치
bpy.ops.wm.open_mainfile(filepath=body_blend)
body = bpy.data.objects["hero-body"]; rig = bpy.data.objects["rig"]
V = np.array([v.co for v in body.data.vertices]); N = np.array([v.normal for v in body.data.vertices])
BF = [tuple(p.vertices) for p in body.data.polygons]
gnames = [g.name for g in body.vertex_groups]
W = np.zeros((len(V), len(gnames)))
for v in body.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
bones = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in rig.data.bones}
# 바지(각반)를 불러와서 발목 둘레의 반지름을 맞춘다
with bpy.data.libraries.load(outfit_blend) as (src, dst):
    dst.meshes = ["trousers"]
tme = dst.meshes[0]
TV = np.array([v.co for v in tme.vertices]); TF = [tuple(p.vertices) for p in tme.polygons]
bvh_t = BVHTree.FromPolygons([tuple(v) for v in TV], TF)
bvh_b = BVHTree.FromPolygons([tuple(v) for v in V], BF)

shoe_parts = {}   # side -> (verts, faces)
lace_parts = {}
slit_info = {}
vx = C["voxel"]
for side, sgn in (("L", 1), ("R", -1)):
    fh, ft = bones["foot." + side]; th_, tt = bones["toe." + side]
    fd = np.array([tt[0] - fh[0], tt[1] - fh[1], 0.0]); fd /= np.linalg.norm(fd)   # 발의 앞쪽 (수평)
    ankle = np.array([fh[0], fh[1]])
    nrm = np.array([fd[0] * C["collar"]["tilt"], fd[1] * C["collar"]["tilt"], 1.0]); nrm /= np.linalg.norm(nrm)
    pc = np.array([ankle[0], ankle[1], C["collar"]["z"]])
    P = V[(sgn * V[:, 0] > 0.03) & (V[:, 2] < C["collar"]["z"] + 0.05)]
    pad = C["close_r"] + C["m_side"] + 0.012
    lo = P.min(0) - pad; hi = P.max(0) + pad; lo[2] = C["sole_z"] - pad; hi[2] = C["collar"]["z"] + 0.04
    n = (np.ceil((hi - lo) / vx) + 1).astype(int)
    xs, ys, zs = [lo[k] + vx * np.arange(n[k]) for k in range(3)]
    # 몸의 안: 기둥마다 아래에서 위로 쏜 빛이 살을 지난 횟수가 홀수인 곳
    solid = np.zeros(n, bool); up = Vector((0, 0, 1))
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            o = Vector((x, y, lo[2] - 0.01)); hits = []
            while True:
                loc, nn_, fi, dd = bvh_b.ray_cast(o, up, hi[2] + 0.02 - o.z)
                if loc is None: break
                hits.append(loc.z); o = Vector((x, y, loc.z + 1e-5))
            if hits: solid[i, j] = np.searchsorted(np.array(hits), zs) % 2 == 1
    solid = binary_opening(solid)      # 빛이 모서리를 지나서 잘못 센 한 줄짜리 기둥을 지운다
    # 각반: 높이마다 각반의 단면 안쪽을 채운다 (발목에서 본 각도마다 가장 바깥의 반지름)
    TQ = TV[(sgn * TV[:, 0] > 0.03)]
    X2, Y2 = np.meshgrid(xs, ys, indexing="ij")
    leg = np.zeros(n, bool)
    for k, z in enumerate(zs):
        q = TQ[np.abs(TQ[:, 2] - z) < 0.003]
        if len(q) < 40: continue
        c = q[:, :2].mean(0); ang = np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]); rad = np.hypot(*(q[:, :2] - c).T)
        nb = 90; b = ((ang + np.pi) / (2 * np.pi) * nb).astype(int) % nb
        rb = np.full(nb, np.nan); np.fmax.at(rb, b, rad)
        ok = ~np.isnan(rb); ia = np.arange(nb)
        rb = np.interp(ia, ia[ok], rb[ok], period=nb)
        # 감은 띠가 겹치는 세로 줄의 턱이 신발에 남지 않게 둘레를 따라 고르게 편다
        rb = np.convolve(np.r_[rb[-3:], rb, rb[:3]], np.ones(7) / 7, mode="valid")
        ag = np.arctan2(Y2 - c[1], X2 - c[0]); rg = np.hypot(X2 - c[0], Y2 - c[1])
        leg[:, :, k] = rg <= np.interp((ag + np.pi) / (2 * np.pi) * nb, ia, rb, period=nb)
    solid |= leg
    # 오목한 곳을 메운다 (닫기: close_r만큼 부풀렸다가 다시 깎는다). 발가락 사이, 발목뼈 둘레, 발등과 정강이 사이.
    R = C["close_r"]
    closed = edt(edt(~solid, sampling=vx) <= R, sampling=vx) > R
    # 발등: 발의 앞뒤 방향으로 세운 단면마다, vamp_z 아래를 볼록 껍질로 메운다. 발끝에서 발목 앞까지 가죽이 비스듬히
    # 올라가서, 발등이 낮고 발목에서 꺾이는 양말 같은 모양이 되지 않게 한다. 발목뼈(foot 뼈의 머리)보다 앞만 메운다.
    if C["vamp_z"] > 0:
        pu = np.array([-fd[1], fd[0]])
        Xw, Yw = np.meshgrid(xs, ys, indexing="ij")
        tw = (Xw - ankle[0]) * fd[0] + (Yw - ankle[1]) * fd[1]; uw = (Xw - ankle[0]) * pu[0] + (Yw - ankle[1]) * pu[1]
        ta = np.arange(tw.min(), tw.max() + vx, vx); ua = np.arange(uw.min(), uw.max() + vx, vx)
        TA, UA = np.meshgrid(ta, ua, indexing="ij")
        gx_ = (ankle[0] + TA * fd[0] + UA * pu[0] - xs[0]) / vx; gy_ = (ankle[1] + TA * fd[1] + UA * pu[1] - ys[0]) / vx
        kz = int(np.searchsorted(zs, C["vamp_z"]))
        fill = np.zeros((len(ta), len(ua), kz), bool)
        for k in range(kz):
            fill[:, :, k] = map_coordinates(closed[:, :, k].astype(np.float32), [gx_.ravel(), gy_.ravel()], order=0, cval=0).reshape(TA.shape) > 0.5
        for j in range(len(ua)):
            sl_ = fill[:, j, :]
            if sl_.sum() > 20: fill[:, j, :] |= convex_hull_image(sl_) & (ta[:, None] > C["vamp_from"])
        back = np.zeros(n, bool)
        it_ = (tw - ta[0]) / vx; iu_ = (uw - ua[0]) / vx
        for k in range(kz):
            back[:, :, k] = map_coordinates(fill[:, :, k].astype(np.float32), [it_.ravel(), iu_.ravel()], order=0, cval=0).reshape(tw.shape) > 0.5
        closed |= back
    sd = edt(~closed, sampling=vx) - edt(closed, sampling=vx)
    # 앞코: 발끝 둘레를 앞으로 밀고(toe_ext) 민 만큼 조금씩 깎아서(toe_taper) 둥글게 뾰족한 코를 만든다
    Xg, Yg = np.meshgrid(xs, ys, indexing="ij")
    tg = ((Xg - ankle[0]) * fd[0] + (Yg - ankle[1]) * fd[1])[:, :, None] * np.ones((1, 1, n[2]))
    PF = P[P[:, 2] < 0.08]
    tmax = ((PF[:, :2] - ankle) @ fd[:2]).max(); t0 = tmax - C["toe_from"]
    sel = np.where(tg.ravel() > t0 - 0.005)[0]
    ii = np.array(np.unravel_index(sel, n), float)
    best = np.full(len(sel), np.inf)
    for s in np.linspace(vx, C["toe_ext"], 10):
        co = ii.copy(); co[0] -= s * fd[0] / vx; co[1] -= s * fd[1] / vx
        val = map_coordinates(sd, co, order=1, mode="nearest") + C["toe_taper"] * s
        val += 0.05 * (1 - sstep(t0, t0 + 0.012, tg.ravel()[sel] - s))
        best = np.minimum(best, val)
    sdf = sd.ravel().copy(); sdf[sel] = np.minimum(sdf[sel], best); sd = sdf.reshape(n)
    # 발가락의 굴곡이 신발 겉에 남지 않게 거리를 고르게 편다
    if C["smooth_sigma"] > 0: sd = gaussian_filter(sd, C["smooth_sigma"] / vx)
    # 여유: 옆 m_side, 발등 m_top, 뒤꿈치 m_heel. 발목 위로 올라가면 각반에서 collar_gap만 띄운다.
    gx, gy, gz = np.gradient(sd, vx); gn = np.sqrt(gx ** 2 + gy ** 2 + gz ** 2) + 1e-9
    nz = gz / gn; nbk = -(gx * fd[0] + gy * fd[1]) / gn
    mm = C["m_side"] + (C["m_top"] - C["m_side"]) * sstep(0.3, 0.8, nz)
    mm = mm + (C["m_heel"] - mm) * sstep(0.4, 0.8, nbk) * (1 - sstep(0.3, 0.8, nz))
    Z = zs[None, None, :]
    tc = sstep(C["collar_from"][0], C["collar_from"][1], Z)
    f = sd - ((1 - tc) * mm + tc * C["collar_gap"])
    # 각반은 언제나 collar_gap 넘게 안에 둔다: 각반에서 잰 거리와 부드럽게 합친다 (둥근 이음, 반지름 smin_k)
    sl = gaussian_filter(edt(~leg, sampling=vx) - edt(leg, sampling=vx), 0.002 / vx) - C["collar_gap"]
    kk = C["smin_k"]; hh = np.clip(0.5 + 0.5 * (sl - f) / kk, 0, 1)
    f = sl + (f - sl) * hh - kk * hh * (1 - hh)
    f = np.maximum(f, C["sole_z"] - Z)                                                     # 평평한 바닥
    f = np.maximum(f, (Xg[:, :, None] - pc[0]) * nrm[0] + (Yg[:, :, None] - pc[1]) * nrm[1] + (Z - pc[2]) * nrm[2])   # 위 끝
    vs, fs, _, _ = marching_cubes(f, 0.0, spacing=(vx, vx, vx))
    vs = vs + lo
    # 위 끝의 뚜껑을 지워서 연다
    fc = vs[fs].mean(1); fn = np.cross(vs[fs[:, 1]] - vs[fs[:, 0]], vs[fs[:, 2]] - vs[fs[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12
    cap = (np.abs((fc - pc) @ nrm) < 0.4 * vx) & (np.abs(fn @ nrm) > 0.9)
    fs = fs[~cap]
    me = bpy.data.meshes.new("shoe_" + side); me.from_pydata([tuple(v) for v in vs], [], [tuple(int(i) for i in f_) for f_ in fs]); me.update()
    ob = bpy.data.objects.new("shoe_" + side, me); bpy.context.scene.collection.objects.link(ob)
    for o in bpy.context.selected_objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    # 가장 큰 덩어리만 남긴다
    bm.verts.ensure_lookup_table()
    seen = set(); comps = []
    for v in bm.verts:
        if v.index in seen: continue
        stack = [v]; comp = []; seen.add(v.index)
        while stack:
            x = stack.pop(); comp.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen: seen.add(y.index); stack.append(y)
        comps.append(comp)
    comps.sort(key=len, reverse=True)
    for comp in comps[1:]: bmesh.ops.delete(bm, geom=comp, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cen = Vector(np.array([v.co for v in bm.verts]).mean(0))
    if sum((f_.calc_center_median() - cen).dot(f_.normal) for f_ in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()
    # 다듬고 줄인다: 열린 위 끝과 평평한 바닥은 높이를 지킨다
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.vertices_smooth(factor=0.5, repeat=C["smooth_iters"])
    bpy.ops.object.mode_set(mode="OBJECT")
    nf = len(ob.data.polygons)
    if nf > C["target_faces"] / 2:
        dm = ob.modifiers.new("dec", "DECIMATE"); dm.ratio = (C["target_faces"] / 2) / nf
        bpy.ops.object.modifier_apply(modifier=dm.name)
    bm = bmesh.new(); bm.from_mesh(ob.data)
    # 줄이면서 생긴 가늘고 긴 삼각형의 모서리를 돌려서 고르게 하고, 면의 방향을 다시 맞춘다
    bmesh.ops.triangulate(bm, faces=bm.faces)
    for _ in range(2):
        bmesh.ops.beautify_fill(bm, faces=bm.faces, edges=bm.edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cen = Vector(np.array([v.co for v in bm.verts]).mean(0))
    if sum((f_.calc_center_median() - cen).dot(f_.normal) for f_ in bm.faces) < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if not v.is_boundary and v.co.z > C["sole_z"] + 0.0015],
                          factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    # 이웃과 반대로 접힌 면이 남으면 그 둘레의 점을 더 다듬는다
    for _ in range(6):
        bad = [f_ for f_ in bm.faces if sum(f_.normal.dot(g.normal) for e in f_.edges for g in e.link_faces if g is not f_) < 0]
        if not bad: break
        vs_ = {w for f_ in bad for v in f_.verts for e in v.link_edges for w in e.verts if not w.is_boundary}
        bmesh.ops.smooth_vert(bm, verts=list(vs_), factor=1.0, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.normal_update()
    nv = Vector(nrm); pv = Vector(pc)
    for v in bm.verts:
        if v.co.z < C["sole_z"] + 0.0015: v.co.z = C["sole_z"] if v.co.z < C["sole_z"] + 0.0008 else v.co.z
        if any(e.is_boundary for e in v.link_edges):
            d = (v.co - pv).dot(nv); v.co -= nv * d       # 위 끝을 다시 평면 위로
    bm.to_mesh(ob.data); bm.free(); ob.data.update()
    SV = np.array([v.co for v in ob.data.vertices]); SF = [tuple(p.vertices) for p in ob.data.polygons]
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table()
    folded = sum(1 for f_ in bm.faces if sum(f_.normal.dot(g.normal) for e in f_.edges for g in e.link_faces if g is not f_) < 0)
    slim = sum(1 for f_ in bm.faces if f_.calc_area() < 0.02 * max(e.calc_length() for e in f_.edges) ** 2)
    bm.free()
    print("%s 신발: 이웃과 반대로 접힌 면 %d, 가늘고 긴 면 %d" % (side, folded, slim))
    # 살이나 각반에 너무 가깝거나 그 안으로 들어간 곳을 밖으로 민다
    Ed = np.array([tuple(e.vertices) for e in ob.data.edges])
    D = np.zeros_like(SV); n_push = 0; pushed = {"살": [], "각반": []}
    leg_z0 = TQ[:, 2].min() + 0.008     # 각반의 밑단 아래에서는 밑단의 가장자리를 기준으로 잘못 밀지 않게 한다
    for i in range(len(SV)):
        for src_, bvh_, gap_, zmin in (("살", bvh_b, C["gap_min"], -1), ("각반", bvh_t, C["gap_legging"], leg_z0)):
            if SV[i, 2] < zmin: continue
            loc, nn_, fi, dd = bvh_.find_nearest(Vector(SV[i] + D[i]))
            if loc is None: continue
            s_ = (Vector(SV[i] + D[i]) - loc).dot(nn_)
            if s_ < gap_ and dd < 0.03:
                D[i] += np.array(nn_) * (gap_ - s_); n_push += 1; pushed[src_].append(gap_ - s_)

    for _ in range(C["gap_spread"]):
        S_ = np.zeros_like(D); c_ = np.zeros(len(SV))
        np.add.at(S_, Ed[:, 0], D[Ed[:, 1]]); np.add.at(S_, Ed[:, 1], D[Ed[:, 0]])
        np.add.at(c_, Ed[:, 0], 1); np.add.at(c_, Ed[:, 1], 1)
        avg = S_ / np.maximum(c_, 1)[:, None]
        big = np.linalg.norm(avg, axis=1) > np.linalg.norm(D, axis=1)
        D[big] = avg[big]
    D[SV[:, 2] < C["sole_z"] + 0.0005, 2] = 0
    SV = SV + D
    for k_, v_ in pushed.items():
        if v_: print("   %s에서 민 꼭짓점 %d, 민 거리 중앙값 %.1f mm, 가장 큰 값 %.1f mm" % (k_, len(v_), np.median(v_) * 1000, max(v_) * 1000))
    print("%s 신발: 꼭짓점 %d, 면 %d, 밖으로 민 꼭짓점 %d, 길이(앞뒤) %.3f m" % (side, len(SV), len(SF), n_push,
          ((SV[:, :2] - ankle) @ fd[:2]).max() - ((SV[:, :2] - ankle) @ fd[:2]).min()))
    shoe_parts[side] = (SV, SF)

    # ---- 끈: 신발 겉의 점을 찾아 이은 곡선을 관으로 만든다
    bvh_s = BVHTree.FromPolygons([tuple(v) for v in SV], SF)
    side_dir = np.array([-fd[1], fd[0], 0.0]) * (1 if side == "L" else -1)   # 발의 바깥쪽
    inward = math.radians(LC["inward"])

    def on_shoe(z, ang, lift=LC["lift"] + LC["r"]):
        """발목의 가운데에서 앞(fd)에서 ang만큼 돌린 수평 방향으로 신발 겉의 점"""
        cz = SV[np.abs(SV[:, 2] - z) < 0.004]
        c = np.array([cz[:, 0].mean(), cz[:, 1].mean(), z]) if len(cz) else np.array([ankle[0], ankle[1], z])
        dvec = math.cos(ang) * fd + math.sin(ang) * (-side_dir)   # +ang: 안쪽(다른 발 쪽)
        o = Vector(c + dvec * 0.12)
        loc, nn_, fi, dd = bvh_s.ray_cast(o, Vector(-dvec), 0.2)
        if loc is None: return None
        return np.array(loc) + np.array(nn_) * lift

    def snap(q, lift):
        loc, nn_, fi, dd = bvh_s.find_nearest(Vector(q))
        return (np.array(loc) + np.array(nn_) * lift) if loc is not None else q

    def along(p0, p1, k=9, extra=0.0):
        """두 점 사이를 신발 겉을 따라 잇는다. extra: 가운데에서 더 띄우는 거리 (다른 가닥 위로 지날 때)"""
        out = []
        for t in np.linspace(0, 1, k):
            out.append(snap(p0 + (p1 - p0) * t, LC["lift"] + LC["r"] + extra * math.sin(math.pi * t)))
        return out

    curves = []
    ha = math.radians(LC["half_ang"])
    zs_ = np.linspace(LC["z0"], LC["z1"], LC["cross"] + 1)
    eL = [on_shoe(z, inward + ha) for z in zs_]       # 터진 곳의 안쪽 가장자리
    eR = [on_shoe(z, inward - ha) for z in zs_]       # 바깥쪽 가장자리
    # 텍스처에 그릴 터진 곳의 줄과 끈 구멍 (outfit_export.py가 읽는다)
    zm = 0.5 * (LC["z0"] + LC["z1"]); cz_ = SV[np.abs(SV[:, 2] - zm) < 0.004]
    dv = math.cos(inward) * fd + math.sin(inward) * (-side_dir)
    slit_info[side] = {"c": [float(cz_[:, 0].mean()), float(cz_[:, 1].mean())], "d": [float(dv[0]), float(dv[1])],
                       "z0": float(LC["z0"] - 0.012), "eyelets": [[float(x) for x in p_] for p_ in eL + eR if p_ is not None]}
    knot = on_shoe(LC["z1"] + 0.006, inward, lift=LC["lift"] + 2.0 * LC["r"])
    # 맨 아래의 가로 한 줄, 그리고 두 가닥이 엇갈려 X자를 만든다 (B 가닥은 A 위로 지난다)
    curves.append(along(eL[0], eR[0], 7))
    a_ = []; b_ = []
    for k in range(LC["cross"]):
        s0, s1 = (eL, eR) if k % 2 == 0 else (eR, eL)
        a_ += along(s0[k], s1[k + 1])[(1 if a_ else 0):]
        b_ += along(s1[k], s0[k + 1], extra=1.6 * LC["r"])[(1 if b_ else 0):]
    a_ += along(a_[-1], knot, 5)[1:]; b_ += along(b_[-1], knot, 5)[1:]
    curves += [a_, b_]
    # 나비 고리 둘과 늘어진 끝 둘: 매듭에서 바깥 아래로 처져서 신발 겉에 붙는다
    nrm_k = knot - np.array([ankle[0], ankle[1], knot[2]]); nrm_k[2] = 0; nrm_k /= np.linalg.norm(nrm_k)
    tang = np.cross([0, 0, 1], nrm_k)
    for s_ in (-1, 1):
        ax = tang * s_ * math.cos(math.radians(LC["loop_droop"])) - np.array([0, 0, math.sin(math.radians(LC["loop_droop"]))])
        perp = np.cross(nrm_k, ax); perp /= np.linalg.norm(perp)
        loop = []
        for ph in np.linspace(0, 2 * math.pi, 18):
            q = knot + ax * LC["loop_len"] * 0.5 * (1 - math.cos(ph)) + perp * LC["loop_h"] * 0.5 * math.sin(ph)
            loop.append(snap(q, LC["lift"] + 2.0 * LC["r"]))
        curves.append(loop)
        tdir = tang * s_ * math.sin(math.radians(LC["tail_ang"])) - np.array([0, 0, math.cos(math.radians(LC["tail_ang"]))])
        tail = [snap(knot + tdir * LC["tail_len"] * t, LC["lift"] + (2.0 if t < 0.2 else 1.0) * LC["r"]) for t in np.linspace(0, 1, 10)]
        curves.append(tail)
    # 곡선을 관으로
    cu = bpy.data.curves.new("lace_" + side, "CURVE"); cu.dimensions = "3D"
    cu.bevel_depth = LC["r"]; cu.bevel_resolution = 2; cu.use_fill_caps = True
    for pts_ in curves:
        sp = cu.splines.new("POLY"); sp.points.add(len(pts_) - 1)
        for j, p in enumerate(pts_): sp.points[j].co = (p[0], p[1], p[2], 1)
    lo = bpy.data.objects.new("lace_" + side, cu); bpy.context.scene.collection.objects.link(lo)
    dg = bpy.context.evaluated_depsgraph_get(); lme = lo.evaluated_get(dg).to_mesh()
    lace_parts[side] = (np.array([v.co for v in lme.vertices]), [tuple(p.vertices) for p in lme.polygons])
    lo.evaluated_get(dg).to_mesh_clear()
    print("%s 끈: 꼭짓점 %d" % (side, len(lace_parts[side][0])))

# ---- 가중치: 가장 가까운 발의 살 k개
foot = (V[:, 2] < C["z_cut"] + 0.03)
fidx = np.where(foot)[0]
tree = cKDTree(V[fidx])


def skin_weights(P):
    d, nn = tree.query(P, k=C["k_nearest"])
    w = 1.0 / np.maximum(d, 1e-4) ** 2; w /= w.sum(1, keepdims=True)
    Wp = np.einsum("nk,nkg->ng", w, W[fidx[nn]])
    order = np.argsort(-Wp, axis=1)
    keep = np.zeros_like(Wp, bool); np.put_along_axis(keep, order[:, :4], True, axis=1)
    Wp = np.where(keep, Wp, 0); return Wp / np.maximum(Wp.sum(1, keepdims=True), 1e-9)


SVall = np.concatenate([shoe_parts[s][0] for s in ("L", "R")])
SFall = list(shoe_parts["L"][1]) + [tuple(i + len(shoe_parts["L"][0]) for i in f) for f in shoe_parts["R"][1]]
SW = skin_weights(SVall)
# 가중치를 신발의 면을 따라 고르게 편다: 발등과 정강이 사이를 메운 곳에서 가죽이 한 줄로 접히지 않게
SE_ = set()
for f in SFall:
    for i in range(len(f)): a_, b_ = f[i], f[(i + 1) % len(f)]; SE_.add((min(a_, b_), max(a_, b_)))
SE_ = np.array(sorted(SE_))
for _ in range(C["w_smooth"]):
    acc = np.zeros_like(SW); cnt = np.zeros(len(SW))
    np.add.at(acc, SE_[:, 0], SW[SE_[:, 1]]); np.add.at(acc, SE_[:, 1], SW[SE_[:, 0]])
    np.add.at(cnt, SE_[:, 0], 1); np.add.at(cnt, SE_[:, 1], 1)
    SW = 0.5 * SW + 0.5 * acc / np.maximum(cnt, 1)[:, None]
order = np.argsort(-SW, axis=1); keep = np.zeros_like(SW, bool); np.put_along_axis(keep, order[:, :4], True, axis=1)
SW = np.where(keep, SW, 0); SW /= np.maximum(SW.sum(1, keepdims=True), 1e-9)
LVall = np.concatenate([lace_parts[s][0] for s in ("L", "R")])
LFall = list(lace_parts["L"][1]) + [tuple(i + len(lace_parts["L"][0]) for i in f) for f in lace_parts["R"][1]]
_, ln = cKDTree(SVall).query(LVall)
LW = SW[ln]

# ---- 옷의 파일로 옮긴다
bpy.ops.wm.open_mainfile(filepath=outfit_blend)
rig = bpy.data.objects["rig"]; body = bpy.data.objects["hero-body"]


def mat(name, col, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = tuple(col) + (1,); b.inputs["Roughness"].default_value = rough
    return m


Vs = np.concatenate([SVall, LVall]); Fs = SFall + [tuple(i + len(SVall) for i in f) for f in LFall]
Ws = np.concatenate([SW, LW])
me = bpy.data.meshes.new("shoes"); me.from_pydata([tuple(v) for v in Vs], [], Fs); me.update()
sh = bpy.data.objects.new("shoes", me); bpy.context.scene.collection.objects.link(sh)
sh.data.materials.append(mat("shoes", C["color_leather"], 0.55))
sh.data.materials.append(mat("laces", C["color_lace"], 0.7))
nshoe = len(SFall)
for p in sh.data.polygons:
    p.use_smooth = True
    p.material_index = 0 if p.index < nshoe else 1
for n in gnames: sh.vertex_groups.new(name=n)
for j, g in enumerate(sh.vertex_groups):
    for i in np.where(Ws[:, j] > 1e-4)[0]: g.add([int(i)], float(Ws[i, j]), "REPLACE")
sh.parent = rig
am = sh.modifiers.new("Armature", "ARMATURE"); am.object = rig
part = sh.data.attributes.new("part", "FLOAT", "POINT")
part.data.foreach_set("value", np.r_[np.zeros(len(SVall)), np.ones(len(LVall))].astype(np.float32))

# ---- 신발 속의 각반은 신발의 가중치를 따른다 (위 끝에서 follow_depth 아래부터 완전히)
tr = bpy.data.objects["trousers"]
TVr = np.array([v.co for v in tr.data.vertices])
tg = {g.name: g.index for g in tr.vertex_groups}
for n in gnames:
    if n not in tg: tg[n] = tr.vertex_groups.new(name=n).index
bvh_sh = BVHTree.FromPolygons([tuple(v) for v in SVall], SFall)
cz_ = C["collar"]["z"]; n_follow = 0
TW = np.zeros((len(TVr), max(tg.values()) + 1))
for v in tr.data.vertices:
    for g in v.groups: TW[v.index, g.group] = g.weight
gmap = np.array([tg[n] for n in gnames])
for i in np.where(TVr[:, 2] < cz_ + C["follow_from"])[0]:
    loc, nrm_, fi, dd = bvh_sh.find_nearest(Vector(TVr[i]))
    if loc is None or (Vector(TVr[i]) - loc).dot(nrm_) > 0 or dd > 0.02: continue
    f_ = SFall[fi]; P3 = SVall[list(f_[:3])]
    # 면 위의 무게 중심 좌표로 신발의 가중치를 섞는다
    T = np.array([P3[1] - P3[0], P3[2] - P3[0]]).T
    uv = np.linalg.lstsq(T, np.array(loc) - P3[0], rcond=None)[0]
    bc = np.clip(np.array([1 - uv.sum(), uv[0], uv[1]]), 0, 1); bc /= bc.sum()
    ws = bc @ SW[list(f_[:3])]
    t = float(sstep(cz_ + C["follow_from"], cz_ - C["follow_depth"], TVr[i, 2]))
    row = TW[i] * (1 - t); row[gmap] += t * ws
    o = np.argsort(-row)[:4]; nw = np.zeros_like(row); nw[o] = row[o]; nw /= max(nw.sum(), 1e-9)
    TW[i] = nw; n_follow += 1
for g in tr.vertex_groups:
    col = TW[:, g.index]
    g.remove(list(range(len(TVr))))
    for i in np.where(col > 1e-4)[0]: g.add([int(i)], float(col[i]), "REPLACE")
print("신발의 가중치를 따르는 각반의 꼭짓점: %d" % n_follow)

# ---- 신발에 덮인 살을 지운다
bvh_s = BVHTree.FromPolygons([tuple(v) for v in SVall], SFall)
BVm = np.array([v.co for v in body.data.vertices])
inside = np.zeros(len(BVm), bool)
for i in range(len(BVm)):
    if BVm[i, 2] > C["collar"]["z"] + 0.01: continue
    loc, nrm, fi, dd = bvh_s.find_nearest(Vector(BVm[i]))
    inside[i] = loc is not None and (Vector(BVm[i]) - loc).dot(nrm) < 0
bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
dead = [f for f in bm.faces if all(inside[v.index] for v in f.verts)]
bmesh.ops.delete(bm, geom=dead, context="FACES_ONLY")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(body.data); bm.free(); body.data.update()
print("신발에 덮인 살을 지움: 면 %d개, 남은 몸 꼭짓점 %d" % (len(dead), len(body.data.vertices)))
for suf in ("-belt-parts.npy", "-legwear.json"):
    p_ = outfit_blend.replace(".blend", suf)
    if os.path.exists(p_):
        import shutil
        shutil.copy(p_, out_blend.replace(".blend", suf))
json.dump({"sole_z": C["sole_z"], "collar": C["collar"], "shoe_verts": int(len(SVall)), "lace_verts": int(len(LVall)),
           "lace_r": LC["r"], "slit": slit_info},
          open(out_blend.replace(".blend", "-shoes.json"), "w"), indent=1)
bpy.ops.wm.save_as_mainfile(filepath=out_blend)
