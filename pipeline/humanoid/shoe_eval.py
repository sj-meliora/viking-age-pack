"""신발의 변형을 잰다: 발의 살과 각반이 신발을 뚫는 정도, 가죽의 늘어남.
실행: python3 pipeline/humanoid/shoe_eval.py <신발까지 입힌.blend> <가리지 않은 몸.blend> <out.json> [action[:step] ...]
- 옷의 파일에서는 신발에 덮인 발의 살을 지웠으므로, 가리지 않은 몸(hero-body)을 불러와 같은 뼈대에 묶어서 잰다.
- 쉬는 자세에서 신발 안에 있던 발의 살과 각반의 꼭짓점(위 끝에서 1 cm 넘게 아래)만 본다.
- 프레임마다 그 꼭짓점이 신발 밖으로 2 mm 넘게 나오면 '뚫림'으로 센다.
- 가죽의 늘어남: 신발(끈은 빼고)의 모서리(1 mm 넘는 것)의 길이가 쉬는 자세의 몇 배인지.
"""
import json, sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

blend, body_blend, out = sys.argv[1:4]
acts = sys.argv[4:] or ["idle:4", "walk:1", "run:1"]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]; ad = rig.animation_data
for t in ad.nla_tracks: t.mute = True
shoes = bpy.data.objects["shoes"]; trou = bpy.data.objects["trousers"]
cz = json.load(open(blend.replace(".blend", "-shoes.json")))["collar"]["z"]
with bpy.data.libraries.load(body_blend) as (src, dst):
    dst.objects = ["hero-body"]
bare = dst.objects[0]; bare.name = "bare"; sc.collection.objects.link(bare)
bare.parent = rig
for m in bare.modifiers:
    if m.type == "ARMATURE": m.object = rig


def ev(ob):
    dg = bpy.context.evaluated_depsgraph_get(); e = ob.evaluated_get(dg); m = e.to_mesh()
    V = np.array([v.co for v in m.vertices]); e.to_mesh_clear(); return V


SF_all = [tuple(p.vertices) for p in shoes.data.polygons]
smask = np.array([p.material_index == 0 for p in shoes.data.polygons])
SF = [f for f, k in zip(SF_all, smask) if k]
sv = sorted({i for f in SF for i in f})
SE = np.array([tuple(e.vertices) for e in shoes.data.edges]); SE = SE[np.isin(SE[:, 0], sv) & np.isin(SE[:, 1], sv)]


SFa = np.array([f[:3] for f in SF])


def signed(P, SVp):
    """신발 겉에서 잰 거리 (밖이 +). 면 하나가 접혀도 부호가 뒤집히지 않게, 꼭짓점의 법선을 섞은 법선으로 잰다."""
    bvh = BVHTree.FromPolygons([tuple(v) for v in SVp], SF)
    fn = np.cross(SVp[SFa[:, 1]] - SVp[SFa[:, 0]], SVp[SFa[:, 2]] - SVp[SFa[:, 0]])   # 넓이만큼의 면 법선
    vn = np.zeros_like(SVp)
    for k in range(3): np.add.at(vn, SFa[:, k], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    sd = np.zeros(len(P))
    for i, p in enumerate(P):
        loc, nrm, fi, d = bvh.find_nearest(p)
        if loc is None: sd[i] = 9; continue
        A = SVp[SFa[fi]]; T = np.array([A[1] - A[0], A[2] - A[0]]).T
        uv = np.linalg.lstsq(T, np.array(loc) - A[0], rcond=None)[0]
        bc = np.clip(np.array([1 - uv.sum(), uv[0], uv[1]]), 0, 1); n = bc @ vn[SFa[fi]]
        sd[i] = (p - np.array(loc)) @ n / (np.linalg.norm(n) + 1e-12)
    return sd


rig.data.pose_position = "REST"; bpy.context.view_layer.update()
SV0 = ev(shoes); BV0 = ev(bare); TV0 = ev(trou)
rig.data.pose_position = "POSE"
L0 = np.linalg.norm(SV0[SE[:, 0]] - SV0[SE[:, 1]], axis=1)
SE = SE[L0 > 0.001]; L0 = L0[L0 > 0.001]   # 1 mm보다 짧은 모서리는 늘어난 비율이 커도 보이지 않으므로 뺀다
inner = {}
for name, V0 in (("skin", BV0), ("legging", TV0)):
    cand = np.where(V0[:, 2] < cz - 0.01)[0]
    sd0 = signed(V0[cand], SV0)
    inner[name] = cand[sd0 < -0.0005]
    print("쉬는 자세에서 신발 안의 %s 꼭짓점: %d" % (name, len(inner[name])))
res = {k: int(len(v)) for k, v in inner.items()}
for spec in acts:
    name, step = (spec.split(":") + ["1"])[:2]; step = int(step)
    act = bpy.data.actions[name]; ad.action = act
    if len(act.slots): ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    rows = []
    for f in range(f0, f1 + 1, step):
        sc.frame_set(f)
        SV = ev(shoes); r = {"frame": f}
        for nm, ob in (("skin", bare), ("legging", trou)):
            P = ev(ob)[inner[nm]]; sd = signed(P, SV)
            r[nm + "_out"] = int((sd > 0.002).sum()); r[nm + "_max_mm"] = float(sd.max() * 1000)
        L = np.linalg.norm(SV[SE[:, 0]] - SV[SE[:, 1]], axis=1) / np.maximum(L0, 1e-6)
        r["stretch_p99"] = float(np.percentile(L, 99)); r["stretch_max"] = float(L.max()); r["squash_min"] = float(L.min())
        rows.append(r)
    agg = {"frames": len(rows)}
    for k in ("skin_out", "legging_out"):
        agg[k + "_frames"] = int(sum(r[k] > 0 for r in rows)); agg[k + "_max"] = int(max(r[k] for r in rows))
    for k in ("skin_max_mm", "legging_max_mm", "stretch_p99", "stretch_max"): agg[k] = round(max(r[k] for r in rows), 3)
    agg["squash_min"] = round(min(r["squash_min"] for r in rows), 3)
    res[name] = {"summary": agg, "frames": rows}
    print(name, agg)
json.dump(res, open(out, "w"), indent=1)
