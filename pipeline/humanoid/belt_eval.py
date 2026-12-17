"""허리띠의 변형을 잰다: 튜닉이 허리띠를 뚫고 나오는 넓이와 가죽이 늘어난 정도.

실행: python3 pipeline/humanoid/belt_eval.py <blend> <out.json> [action[:step] ...]
- 쉬는 자세에서 허리띠 밑에 있던 튜닉의 꼭짓점을 고른다: 꼭짓점의 바깥쪽 법선으로 쏜 빛이 2 cm 안에서 허리띠에 닿는 곳.
  허리띠의 가장자리에 걸친 꼭짓점은 빼려고, 덮인 곳을 한 겹 깎는다.
- 프레임마다 그 꼭짓점에서 바깥으로 쏜 빛이 허리띠에 닿지 않고, 안쪽으로 쏜 빛이 2 cm 안에서 허리띠에 닿으면
  튜닉이 허리띠의 앞으로 나온 것('뚫림')으로 센다. 넓이는 꼭짓점이 맡은 면의 넓이(이웃 면의 1/3씩)로 더한다.
- 허리띠가 튜닉에 덮인 넓이: 쉬는 자세에서 바깥으로 드러난 허리띠의 겉면(몸의 바깥을 향하고, 법선 방향으로 2 cm 안에 튜닉이 없는 면)이
  프레임마다 튜닉에 가려지는 넓이. 옆면과 위아래 면은 빼는데, 옆으로 불룩한 천이 옆면을 가리는 것은 뚫림이 아니기 때문이다. 뚫림을 튜닉의 꼭짓점으로 세면 좁은 늘어진 끝에서는 꼭짓점이 몇 개뿐이라, 허리띠의 면으로도 센다.
- 가죽의 늘어남: 부분(띠, 늘어진 끝 등)마다 모서리의 길이가 쉬는 자세의 몇 배인지.
"""
import json
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

blend, out = sys.argv[1:3]
acts = sys.argv[3:] or ["idle:4", "walk:1", "run:1"]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
tun = bpy.data.objects["tunic"]
belt = bpy.data.objects["belt"]
parts = np.load(blend.replace(".blend", "-belt-parts.npy"))
ad = rig.animation_data
for tr in ad.nla_tracks:
    tr.mute = True


def mesh_state(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    m = e.to_mesh()
    V = np.array([v.co for v in m.vertices])
    N = np.array([v.normal for v in m.vertices])
    F = [tuple(p.vertices) for p in m.polygons]
    e.to_mesh_clear()
    return V, N, F


def face_rays(V, F):
    """면마다의 가운데, 바깥 법선, 넓이"""
    cen, nrm, ar = [], [], []
    for f in F:
        p = V[list(f)]
        c = np.cross(p[1:-1] - p[0], p[2:] - p[0]).sum(0)
        a = 0.5 * np.linalg.norm(c)
        cen.append(p.mean(0))
        nrm.append(c / max(2 * a, 1e-12))
        ar.append(a)
    return np.array(cen), np.array(nrm), np.array(ar)


def covered(tbvh, cen, nrm, sel):
    out = np.zeros(len(cen), bool)
    for i in np.where(sel)[0]:
        loc = tbvh.ray_cast(Vector(cen[i] + 0.0005 * nrm[i]), Vector(nrm[i]), 0.02)[0]
        out[i] = loc is not None
    return out


# 쉬는 자세
rig.data.pose_position = "REST"
sc.frame_set(1)
TV, TN, TF = mesh_state(tun)
BV, BN, BF = mesh_state(belt)
rig.data.pose_position = "POSE"
bb = BVHTree.FromPolygons([tuple(v) for v in BV], BF)
# 소매는 빼고 센다: 팔을 내리면 소매가 허리띠의 옆을 가리는데, 그것은 튜닉이 허리띠를 뚫은 것이 아니다
tgn = [g.name for g in tun.vertex_groups]
armg = [i for i, n in enumerate(tgn) if any(k in n for k in ("arm", "shoulder", "hand"))]
TWt = np.zeros((len(TV), len(tgn)))
for v in tun.data.vertices:
    for g in v.groups:
        TWt[v.index, g.group] = g.weight
sleeve_v = TWt[:, armg].sum(1) > 0.3
TFb = [f for f in TF if not any(sleeve_v[list(f)])]
print("소매를 뺀 튜닉의 면: %d / %d" % (len(TFb), len(TF)))
tb0 = BVHTree.FromPolygons([tuple(v) for v in TV], TFb)
FC0, FN0, FA0 = face_rays(BV, BF)
band_c = BV[np.unique([v for fi, f in enumerate(BF) if parts[fi] == "band" for v in f])].mean(0)
radial = FC0 - band_c
radial[:, 2] = 0
radial /= np.linalg.norm(radial, axis=1, keepdims=True)
facing = (FN0 * radial).sum(1) > 0.7
outer = facing & ~covered(tb0, FC0, FN0, facing)
print("바깥으로 드러난 허리띠의 면: %.1f cm² (전체 %.1f cm²)" % (FA0[outer].sum() * 1e4, FA0.sum() * 1e4))
cov = np.zeros(len(TV), bool)
part_of = np.array([""] * len(TV), dtype=object)
for i in range(len(TV)):
    loc, nrm, fi, d = bb.ray_cast(Vector(TV[i]), Vector(TN[i]), 0.02)
    if loc is not None:
        cov[i] = True
        part_of[i] = parts[fi]
nb = [[] for _ in range(len(TV))]
for e in tun.data.edges:
    a, b = e.vertices
    nb[a].append(b)
    nb[b].append(a)
cov = cov & np.array([all(cov[j] for j in n) for n in nb])
area = np.zeros(len(TV))
for f in TF:
    p = TV[list(f)]
    a = 0.5 * np.linalg.norm(np.cross(p[1:-1] - p[0], p[2:] - p[0]), axis=1).sum()
    for v in f:
        area[v] += a / len(f)
idx = np.where(cov)[0]
print("허리띠 밑의 튜닉 꼭짓점: %d (띠 %d, 늘어진 끝 %d, 그 밖 %d)" % (
    len(idx), (part_of[idx] == "band").sum(), (part_of[idx] == "strap").sum(), len(idx) - (part_of[idx] == "band").sum() - (part_of[idx] == "strap").sum()))
edges = np.array([tuple(e.vertices) for e in belt.data.edges])
L0 = np.linalg.norm(BV[edges[:, 0]] - BV[edges[:, 1]], axis=1)
# 모서리가 속한 부분: 양 끝 꼭짓점이 속한 면의 부분
vpart = np.array([""] * len(BV), dtype=object)
for fi, f in enumerate(BF):
    for v in f:
        vpart[v] = parts[fi]
epart = vpart[edges[:, 0]]

res = {"covered": {"band": int((part_of[idx] == "band").sum()), "strap": int((part_of[idx] == "strap").sum()), "all": int(len(idx))}}
for spec in acts:
    name, step = (spec.split(":") + ["1"])[:2]
    act = bpy.data.actions[name]
    ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots):
        ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    frames = []
    for fr in range(f0, f1 + 1, int(step)):
        sc.frame_set(fr)
        tv, tn, _ = mesh_state(tun)
        bv, _, _ = mesh_state(belt)
        bvh = BVHTree.FromPolygons([tuple(v) for v in bv], BF)
        tbvh = BVHTree.FromPolygons([tuple(v) for v in tv], TFb)
        fc, fn, fa = face_rays(bv, BF)
        cv = covered(tbvh, fc, fn, outer)
        cov_cm2 = {pn: float(fa[cv & (parts == pn)].sum() * 1e4) for pn in ("band", "strap", "tongue", "loop", "buckle", "chape")}
        poke = {"band": 0.0, "strap": 0.0, "other": 0.0}
        for i in idx:
            hit_out = bvh.ray_cast(Vector(tv[i]), Vector(tn[i]), 0.02)[0]
            if hit_out is not None:
                continue
            hit_in = bvh.ray_cast(Vector(tv[i]), Vector(-tn[i]), 0.02)[0]
            if hit_in is not None:
                key = part_of[i] if part_of[i] in ("band", "strap") else "other"
                poke[key] += area[i] * 1e4
        L = np.linalg.norm(bv[edges[:, 0]] - bv[edges[:, 1]], axis=1)
        r = L / np.maximum(L0, 1e-9)
        st = {}
        for pn in ("band", "strap", "tongue", "loop", "buckle", "chape"):
            m = epart == pn
            if m.any():
                st[pn] = {"max_ratio": float(r[m].max()), "min_ratio": float(r[m].min()), "p99": float(np.percentile(r[m], 99))}
        frames.append({"f": fr, "poke_cm2": poke, "covered_cm2": cov_cm2, "stretch": st})
    agg = {
        "poke_mean_cm2": {k: float(np.mean([fr_["poke_cm2"][k] for fr_ in frames])) for k in ("band", "strap", "other")},
        "poke_max_cm2": {k: float(np.max([fr_["poke_cm2"][k] for fr_ in frames])) for k in ("band", "strap", "other")},
        "covered_mean_cm2": {k: float(np.mean([fr_["covered_cm2"][k] for fr_ in frames])) for k in frames[0]["covered_cm2"]},
        "covered_max_cm2": {k: float(np.max([fr_["covered_cm2"][k] for fr_ in frames])) for k in frames[0]["covered_cm2"]},
        "stretch_max": {pn: float(np.max([fr_["stretch"][pn]["max_ratio"] for fr_ in frames if pn in fr_["stretch"]])) for pn in frames[0]["stretch"]},
        "shrink_min": {pn: float(np.min([fr_["stretch"][pn]["min_ratio"] for fr_ in frames if pn in fr_["stretch"]])) for pn in frames[0]["stretch"]},
    }
    res[name] = {"agg": agg, "frames": frames}
    pm, px = agg["poke_mean_cm2"], agg["poke_max_cm2"]
    sm = agg["stretch_max"]
    print(f"{name}: 튜닉이 허리띠 앞으로 나옴 평균 띠 {pm['band']:.1f} / 늘어진 끝 {pm['strap']:.1f} cm² (최대 {px['band']:.1f} / {px['strap']:.1f}), "
          f"가장 늘어난 모서리 띠 {sm.get('band', 0):.2f}배, 늘어진 끝 {sm.get('strap', 0):.2f}배, 버클 {sm.get('buckle', 0):.2f}배, 끝장식 {sm.get('chape', 0):.2f}배; "
          f"가장 줄어든 모서리 띠 {agg['shrink_min'].get('band', 0):.2f}배, 늘어진 끝 {agg['shrink_min'].get('strap', 0):.2f}배")
    cm, cx = agg["covered_mean_cm2"], agg["covered_max_cm2"]
    print("   튜닉에 덮인 허리띠 (평균/최대 cm²): " + ", ".join(f"{k} {cm[k]:.1f}/{cx[k]:.1f}" for k in cm))
json.dump(res, open(out, "w"), indent=1)
