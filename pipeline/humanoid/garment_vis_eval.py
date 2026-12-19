"""옷 밖으로 보이는 맨살을 카메라에서 센다.
쉬는 자세에서 옷 안에 있던 살을 빨강(아랫단에서 8 cm 안은 노랑)으로 칠하고, 옷은 파랑, 나머지 살은 초록으로 칠한다.
프레임마다 여섯 방향(60도 간격)에서 그려, 보이는 빨강의 넓이(cm²)를 센다. 노랑은 아랫단 밑으로 넓적다리가 나오는 것이라 따로 센다.
실행: python3 pipeline/humanoid/garment_vis_eval.py <blend> <out-prefix> [action:step ...]
환경 변수 INNER(기본 hero-body)로 다른 안쪽 옷을 잰다. 예: INNER=trousers면 튜닉 밖으로 보이는 바지를 센다.
이때 몸은 초록(보여도 되는 것)으로 칠한다."""
import sys, os, math, json
import bpy, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from PIL import Image
blend, out = sys.argv[1:3]
acts = sys.argv[3:] or ["idle:10", "walk:2", "run:2"]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]; body = bpy.data.objects[os.environ.get("INNER", "hero-body")]; tun = bpy.data.objects["tunic"]
ad = rig.animation_data
for t in ad.nla_tracks: t.mute = True
HEM = float(os.environ.get("HEM", "0.69"))
gn = [g.name for g in body.vertex_groups]
W = np.zeros((len(body.data.vertices), len(gn)))
for v in body.data.vertices:
    for g in v.groups: W[v.index, g.group] = g.weight
hand = W[:, [i for i, n in enumerate(gn) if n.startswith(("hand", "thumb", "index", "middle", "ring", "pinky", "head", "ponytail"))]].sum(1)
BV = np.array([v.co for v in body.data.vertices])
TV = [tuple(v.co) for v in tun.data.vertices]; TF = [tuple(p.vertices) for p in tun.data.polygons]
bvh = BVHTree.FromPolygons(TV, TF)
cov = np.zeros(len(BV), bool)
for i, p in enumerate(BV):
    loc, nrm, fi, d = bvh.find_nearest(Vector(p))
    if loc is not None and (Vector(p) - loc).dot(nrm) < 0 and hand[i] < 0.5:
        cov[i] = True
# 목둘레와 소맷부리의 가장자리에 걸친 살은 빼기 위해, 덮인 곳을 한 겹 깎는다(이웃이 모두 덮인 꼭짓점만 남긴다)
nb = [[] for _ in range(len(BV))]
for e in body.data.edges:
    a, b = e.vertices; nb[a].append(b); nb[b].append(a)
for _ in range(3):
    cov = cov & np.array([all(cov[j] for j in n) for n in nb])
cov &= BV[:, 2] > HEM + 0.005  # 아랫단 밑의 다리는 덮인 곳이 아니다
nearhem = BV[:, 2] < HEM + 0.08
neckz = (BV[:, 2] > 1.50) & (np.abs(BV[:, 0]) < 0.13)  # 목둘레 바로 밑
ca = body.data.color_attributes.new("vis", "FLOAT_COLOR", "POINT")
for i in range(len(BV)):
    ca.data[i].color = (1, 1, 0, 1) if (cov[i] and nearhem[i]) else ((1, 0, 1, 1) if (cov[i] and neckz[i]) else ((1, 0, 0, 1) if cov[i] else (0, 1, 0, 1)))
def emit_attr():
    m = bpy.data.materials.new("v"); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "vis"
    e = nt.nodes.new("ShaderNodeEmission"); o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(a.outputs["Color"], e.inputs[0]); nt.links.new(e.outputs[0], o.inputs[0]); return m
def emit(rgb):
    m = bpy.data.materials.new("e"); m.use_nodes = True; nt = m.node_tree
    for n in list(nt.nodes): nt.nodes.remove(n)
    e = nt.nodes.new("ShaderNodeEmission"); e.inputs[0].default_value = (*rgb, 1); o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0]); return m
body.data.materials.clear(); body.data.materials.append(emit_attr())
tun.data.materials.clear(); tun.data.materials.append(emit((0, 0, 1)))
for o in bpy.data.objects:  # 허리띠 같은 다른 옷도 옷(파랑)으로 센다. INNER가 몸이 아니면 몸은 초록
    if o.type == "MESH" and o not in (body, tun):
        o.data.materials.clear(); o.data.materials.append(emit((0, 1, 0) if o.name == "hero-body" else (0, 0, 1)))
# 옷의 안쪽 면(뒷면)도 파랑으로 보이게 둔다
sc.render.engine = "CYCLES"; sc.cycles.samples = 1; sc.cycles.use_denoising = False; sc.render.filter_size = 0.01
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); w.use_nodes = True; w.node_tree.nodes["Background"].inputs[1].default_value = 0; sc.world = w
RES = 320; SCALE = 2.0
sc.render.resolution_x = sc.render.resolution_y = RES
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = SCALE
px_cm2 = (SCALE / RES * 100) ** 2
AZ = [0, 60, 120, 180, 240, 300]
res = {}
worst = {}
for spec in acts:
    name, step = (spec.split(":") + ["1"])[:2]
    act = bpy.data.actions[name]; ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots): ad.action_slot = act.slots[0]
    f0, f1 = (int(x) for x in act.frame_range)
    rows = []
    for f in range(f0, f1 + 1, int(step)):
        sc.frame_set(f)
        r = {"f": f}
        for az in AZ:
            a = math.radians(az); t = Vector((0, 0, 1.0))
            cam.location = t + Vector((math.sin(a) * 6, -math.cos(a) * 6, 0.6))
            cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
            p = out + ".tmp.png"; sc.render.filepath = p; bpy.ops.render.render(write_still=True)
            im = np.asarray(Image.open(p).convert("RGB")).astype(int); os.remove(p)
            red = (im[..., 0] > 150) & (im[..., 1] < 100) & (im[..., 2] < 100)
            yel = (im[..., 0] > 150) & (im[..., 1] > 150) & (im[..., 2] < 100)
            mag = (im[..., 0] > 150) & (im[..., 1] < 100) & (im[..., 2] > 150)
            r[f"red{az}"] = float(red.sum() * px_cm2); r[f"yel{az}"] = float(yel.sum() * px_cm2); r[f"mag{az}"] = float(mag.sum() * px_cm2)
            key = (name, az)
            if red.sum() > worst.get(key, (-1,))[0]:
                worst[key] = (int(red.sum()), f, im.astype(np.uint8))
        r["red"] = sum(r[f"red{a}"] for a in AZ) / len(AZ); r["red_max_view"] = max(r[f"red{a}"] for a in AZ)
        r["yel"] = sum(r[f"yel{a}"] for a in AZ) / len(AZ); r["mag"] = sum(r[f"mag{a}"] for a in AZ) / len(AZ)
        rows.append(r)
    agg = {"red_mean": float(np.mean([r["red"] for r in rows])), "red_max_view": float(max(r["red_max_view"] for r in rows)),
           "yel_mean": float(np.mean([r["yel"] for r in rows])), "neck_mean": float(np.mean([r["mag"] for r in rows]))}
    res[name] = {"agg": agg, "frames": rows}
    print(f"{name}: 보이는 맨살(방향 평균) {agg['red_mean']:.1f} cm², 한 방향 최대 {agg['red_max_view']:.1f} cm², 목둘레 {agg['neck_mean']:.1f} cm², 아랫단 밑 넓적다리 {agg['yel_mean']:.1f} cm²")
json.dump(res, open(out + "-vis.json", "w"), indent=1)
# 가장 많이 보인 프레임을 방향마다 모은다
tiles = []
for spec in acts:
    name = spec.split(":")[0]
    row = [Image.fromarray(worst[(name, az)][2]) for az in AZ]
    tiles.append(row)
w_, h_ = tiles[0][0].size
sheet = Image.new("RGB", (w_ * len(AZ), h_ * len(tiles)))
for i, row in enumerate(tiles):
    for j, im in enumerate(row): sheet.paste(im, (j * w_, i * h_))
sheet.save(out + "-vis-worst.png")
