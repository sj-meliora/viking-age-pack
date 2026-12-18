"""튜닉의 변형을 잰다: 몸이 옷을 뚫는 정도와 천의 늘어남.
실행: python3 pipeline/humanoid/garment_eval.py <blend> <out.json> [action[:step] ...]
- 환경 변수 OUTER(바깥 옷, 기본 tunic)와 INNER(그 안에 있어야 하는 것, 기본 hero-body)로 다른 짝을 잰다.
  예: OUTER=trousers(살이 바지를 뚫는지), OUTER=tunic INNER=trousers(바지가 튜닉을 뚫는지).
- 쉬는 자세에서 옷 안에 있던 몸의 꼭짓점(아랫단과 목둘레, 소맷부리에서 3 cm 넘게 떨어진 곳)만 본다.
- 프레임마다 그 꼭짓점이 옷 밖으로 2 mm 넘게 나오면 '뚫림'으로 센다. 뚫린 곳에서 가장 가까운 옷의 점이
  옷의 가장자리에서 3 cm 안이면 '가장자리로 나옴'으로 따로 센다(예: 넓적다리가 아랫단 밑으로 나옴).
- 천의 늘어남: 모서리의 길이가 쉬는 자세의 몇 배인지.
"""
import json, os, sys, collections
import bpy, bmesh
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
blend, out = sys.argv[1:3]
acts = sys.argv[3:] or ["idle:4", "walk:1", "run:1"]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]
body = bpy.data.objects[os.environ.get("INNER", "hero-body")]; tun = bpy.data.objects[os.environ.get("OUTER", "tunic")]
ad = rig.animation_data
for t in ad.nla_tracks: t.mute = True
gnames = [g.name for g in body.vertex_groups]

def evaluated(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg); m = e.to_mesh()
    V = np.array([v.co for v in m.vertices]); F = [tuple(p.vertices) for p in m.polygons]
    e.to_mesh_clear(); return V, F

rig.data.pose_position = "REST"; bpy.context.view_layer.update()
BV0, _ = evaluated(body); TV0, TF = evaluated(tun)
rig.data.pose_position = "POSE"
TE = np.array([tuple(e.vertices) for e in tun.data.edges])
L0 = np.linalg.norm(TV0[TE[:, 0]] - TV0[TE[:, 1]], axis=1)
# 옷의 가장자리 꼭짓점
cnt = collections.Counter()
for f in TF:
    for i in range(len(f)):
        a, b = f[i], f[(i + 1) % len(f)]; cnt[(min(a, b), max(a, b))] += 1
bnd = sorted({v for e, c in cnt.items() if c == 1 for v in e})
# 몸 꼭짓점의 넓이 (이웃 면 넓이의 1/3)
bm = bmesh.new(); bm.from_mesh(body.data); bm.verts.ensure_lookup_table()
varea = np.array([sum(f.calc_area() for f in v.link_faces) / 3 for v in bm.verts]); bm.free()
W = np.zeros((len(BV0), len(gnames)))
for v in body.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
hand = W[:, [i for i, n in enumerate(gnames) if n.startswith(("hand", "thumb", "index", "middle", "ring", "pinky", "head", "ponytail"))]].sum(1)

def signed(BV, TV):
    bvh = BVHTree.FromPolygons([tuple(v) for v in TV], TF)
    kd = KDTree(len(bnd))
    for i in bnd: kd.insert(TV[i], i)
    kd.balance()
    sd = np.zeros(len(BV)); nb = np.zeros(len(BV))
    for i, p in enumerate(BV):
        loc, nrm, fi, d = bvh.find_nearest(p)
        if loc is None: sd[i] = 9; nb[i] = 9; continue
        s = (p - np.array(loc)) @ np.array(nrm)
        sd[i] = s
        nb[i] = kd.find(loc)[2]
    return sd, nb
sd0, nb0 = signed(BV0, TV0)
covered = (sd0 < 0) & (nb0 > 0.03) & (hand < 0.5)
print("쉬는 자세에서 옷 안의 몸 꼭짓점:", int(covered.sum()), "넓이 %.0f cm²" % (varea[covered].sum() * 1e4))
res = {"covered": int(covered.sum())}
for spec in acts:
    name, step = (spec.split(":") + ["1"])[:2]; step = int(step)
    act = bpy.data.actions[name]; ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots): ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    rows = []
    hot = np.zeros(len(BV0))
    for f in range(f0, f1 + 1, step):
        sc.frame_set(f)
        BV, _ = evaluated(body); TV, _ = evaluated(tun)
        sd, nb = signed(BV[covered], TV)
        pen = sd > 0.002
        edge = pen & (nb < 0.03)
        inner = pen & ~edge
        idx = np.where(covered)[0]
        hot[idx[inner]] += 1
        Lc = np.linalg.norm(TV[TE[:, 0]] - TV[TE[:, 1]], axis=1)
        L = Lc / np.maximum(L0, 1e-9)
        dl = Lc - L0
        rows.append({"f": f, "pen_cm2": float(varea[idx[inner]].sum() * 1e4), "edge_cm2": float(varea[idx[edge]].sum() * 1e4),
                     "pen_max_mm": float(sd[inner].max() * 1000) if inner.any() else 0.0,
                     "stretch_p99": float(np.percentile(L, 99)), "stretch_max": float(L.max()), "comp_p1": float(np.percentile(L, 1)),
                     "grow_max_cm": float(dl.max() * 100), "grow_n1cm": int((dl > 0.01).sum())})
    # 뚫린 곳이 많은 몸의 부위(가장 큰 가중치의 뼈)
    ii = np.where(hot > 0)[0]
    bone = collections.Counter()
    for i in ii: bone[gnames[int(W[i].argmax())]] += float(varea[i] * 1e4 * hot[i] / len(rows))
    agg = {k: float(np.mean([r[k] for r in rows])) for k in ("pen_cm2", "edge_cm2", "stretch_p99", "comp_p1")}
    agg.update(pen_cm2_max=float(max(r["pen_cm2"] for r in rows)), pen_max_mm=float(max(r["pen_max_mm"] for r in rows)),
               stretch_max=float(max(r["stretch_max"] for r in rows)), grow_max_cm=float(max(r["grow_max_cm"] for r in rows)),
               grow_n1cm=float(np.mean([r["grow_n1cm"] for r in rows])), bones=dict(bone.most_common(6)))
    res[name] = {"agg": agg, "frames": rows}
    np.save(out.replace(".json", f"-{name}-hot.npy"), hot / len(rows))
    print(f"{name}: 뚫림 평균 {agg['pen_cm2']:.1f} cm² (최대 {agg['pen_cm2_max']:.1f}, 깊이 최대 {agg['pen_max_mm']:.0f} mm), "
          f"가장자리로 나옴 {agg['edge_cm2']:.1f} cm², 늘어남 p99 {agg['stretch_p99']:.2f} 최대 {agg['stretch_max']:.2f}, 줄어듦 p1 {agg['comp_p1']:.2f}, 모서리가 가장 많이 늘어난 길이 {agg['grow_max_cm']:.1f} cm, 1 cm 넘게 늘어난 모서리 {agg['grow_n1cm']:.0f}개")
    print("   부위:", ", ".join(f"{k} {v:.1f}" for k, v in agg["bones"].items()))
json.dump(res, open(out, "w"), indent=1)
