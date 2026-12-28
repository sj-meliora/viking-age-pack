"""레이드 배에서 노 젓는 사람의 가벼운 모델을 만든다 (#64, Claude가 정한 결정).

주인공의 가벼운 판(hero-outfit-lod.glb, 21,000 삼각형)에서 가려지는 살을 빼고 1,300 삼각형쯤으로 줄인 뒤, 색을 그림 한 장에 옮겨 굽는다.
뼈대와 가중치는 그대로 두어서, 게임이 낚싯배의 노 젓는 자세를 이 모델에 입혀 동작을 구울 수 있다(testrun.gd의 --test=bakecrew).

python3 pipeline/crew/rower.py <hero-outfit-lod.glb> <출력 폴더>
- rower.glb: 뼈대에 묶인 모델. 꼭짓점의 색 R은 튜닉, G는 바지와 각반(게임이 사람마다 다르게 물들인다), B는 고개를 따라 도는 몫, A는 모자와 수염, 묶은 머리의 자리다
- rower-color.png: 색 (512). 알파는 1에서 머리카락과 수염의 몫을 뺀 것이다
"""
import os
import sys

import bpy
import numpy as np

SRC, OUT = sys.argv[1], sys.argv[2]
SIZE = 512
# 남길 삼각형의 수. 노 젓는 사람은 고물을 보고 앉아서 카메라에 얼굴이 보이므로, 머리와 손에 가장 많이 준다
KEEP = {"tunic": 460, "hero-body": 480, "trousers": 210, "shoes": 110}
BAKE = list(KEEP) + ["belt"]  # 허리띠는 줄이면 끊어지므로 튜닉의 그림에만 굽는다

os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
ob = {o.name: o for o in bpy.data.objects}
if "Icosphere" in ob: bpy.data.objects.remove(ob.pop("Icosphere"))
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")


def pick(o, only=False):
    if only:
        for q in bpy.context.selected_objects: q.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def cut(o, keep):
    """keep(세계의 자리 n×3) → 남길 꼭짓점. 나머지는 지운다"""
    me = o.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = (np.c_[co.reshape(-1, 3), np.ones(len(me.vertices))] @ np.array(o.matrix_world).T)[:, :3]
    k = keep(co)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not k[v.index]], context="VERTS")
    bm.to_mesh(me)
    bm.free()


# 허리띠의 늘어진 끝은 앉으면 무릎에 놓이므로 뺀다
cut(ob["belt"], lambda p: p[:, 2] > 0.985)

# 본뜰 원본은 그대로 두고 복사한 것을 줄인다
low = []
for name, n in KEEP.items():
    src = ob[name]
    o = src.copy()
    o.data = src.data.copy()
    o.name = "low-" + name
    if o.data.shape_keys: o.shape_key_clear()
    bpy.context.collection.objects.link(o)
    if name == "hero-body": cut(o, lambda p: (p[:, 2] > 1.50) & (np.abs(p[:, 0]) < 0.2) | (np.abs(p[:, 0]) > 0.52))  # 옷 속의 살
    pick(o, True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=0.0004)  # UV의 솔기에서 갈라진 꼭짓점을 잇는다. 두면 솔기를 따라 벌어진다
    bpy.ops.object.mode_set(mode="OBJECT")
    me = o.data
    me.calc_loop_triangles()
    tris = len(me.loop_triangles)
    d = o.modifiers.new("d", "DECIMATE")
    d.ratio = min(n / tris, 1.0)
    d.use_collapse_triangulate = True
    with bpy.context.temp_override(object=o, active_object=o):
        bpy.ops.object.modifier_move_to_index(modifier="d", index=0)
        bpy.ops.object.modifier_apply(modifier="d")
    me = o.data
    col = me.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
    rgb = {"tunic": (1, 0, 0, 1), "trousers": (0, 1, 0, 1)}.get(name, (0, 0, 0, 1))
    for c in col.data: c.color = rgb
    print(name, tris, "→", len(me.polygons))
    low.append(o)

for q in bpy.context.selected_objects: q.select_set(False)
for o in low: o.select_set(True)
bpy.context.view_layer.objects.active = low[0]
bpy.ops.object.join()
o = bpy.context.object
o.name = "rower"
# 고개를 따로 돌릴 수 있게, 목과 머리에 묶인 몫을 꼭짓점의 색 B에 적는다
gi = {g.index: {"neck": 0.4, "head": 1.0, "ponytail.01": 1.0, "ponytail.02": 1.0, "ponytail.03": 1.0}.get(g.name, 0.0) for g in o.vertex_groups}
nod = [sum(gi[g.group] * g.weight for g in v.groups) / max(sum(g.weight for g in v.groups), 1e-6) for v in o.data.vertices]
# 알파에는 사람마다 다르게 바꿀 자리를 적는다: 1~79 모자의 가장자리에서 잰 거리(40이 가장자리, 한 칸이 1.3 mm), 96~160 턱수염의 몫, 176~255 묶은 머리의 몫
co = np.empty(len(o.data.vertices) * 3)
o.data.vertices.foreach_get("co", co)
co = (np.c_[co.reshape(-1, 3), np.ones(len(o.data.vertices))] @ np.array(o.matrix_world).T)[:, :3]
ss = lambda a, b, x: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
front, high = -co[:, 1], co[:, 2]
is_head = np.array(nod) > 0.5
cap = np.where(is_head, 40 + np.clip((high - np.maximum(1.806 + 0.55 * (front - 0.10), 1.735)) / 0.05, -1, 1) * 39, 1)
beard = ss(1.684, 1.664, high) * ss(1.600, 1.630, high) * ss(0.030, 0.065, front) * is_head  # 입은 그대로 두고 턱 밑만
tail = ss(0.095, 0.110, -front) * ss(1.735, 1.700, high) * is_head
part = np.where(tail > 0.02, 175 + 80 * tail, np.where(beard > 0.02, 95 + 65 * beard, cap)) / 255
print("모자 %d, 수염 %d, 묶은 머리 %d꼭짓점" % ((cap > 40).sum(), (beard > 0.5).sum(), (tail > 0.5).sum()))
for l, c in zip(o.data.loops, o.data.color_attributes["Color"].data): c.color = (c.color[0], c.color[1], nod[l.vertex_index], part[l.vertex_index])
while o.data.uv_layers: o.data.uv_layers.remove(o.data.uv_layers[0])
o.data.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.006, area_weight=0.0, correct_aspect=True)
bpy.ops.object.mode_set(mode="OBJECT")

# 얼굴의 조각을 키운다: 고른 넓이로 펴면 얼굴이 그림의 50화소쯤밖에 못 받는다
me = o.data
co = np.empty(len(me.vertices) * 3)
me.vertices.foreach_get("co", co)
co = (np.c_[co.reshape(-1, 3), np.ones(len(me.vertices))] @ np.array(o.matrix_world).T)[:, :3]
uv = np.empty(len(me.loops) * 2)
me.uv_layers[0].data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2)
lv = np.empty(len(me.loops), int)
me.loops.foreach_get("vertex_index", lv)
face = np.array([co[list(p.vertices), 2].mean() > 1.60 for p in me.polygons])
for i, p in enumerate(me.polygons):
    if face[i]: uv[list(p.loop_indices)] *= 2.0
me.uv_layers[0].data.foreach_set("uv", uv.ravel())
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.select_all(action="SELECT")
bpy.ops.uv.pack_islands(margin=0.008, rotate=True)
bpy.ops.object.mode_set(mode="OBJECT")

# 색을 옮겨 굽는다
img = bpy.data.images.new("rower-color", SIZE, SIZE)
mat = bpy.data.materials.new("rower")
mat.use_nodes = True
nt = mat.node_tree
tx = nt.nodes.new("ShaderNodeTexImage")
tx.image = img
nt.links.new(tx.outputs["Color"], nt.nodes["Principled BSDF"].inputs["Base Color"])
nt.nodes.active = tx
me.materials.clear()
me.materials.append(mat)
for p in me.polygons:
    p.material_index = 0
    p.use_smooth = True
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.samples = 8
sc.cycles.device = "CPU"
sc.render.threads_mode = "FIXED"
sc.render.threads = 2
b = sc.render.bake
b.use_selected_to_active = True
b.cage_extrusion = 0.02
b.max_ray_distance = 0.05
b.margin = 8
b.use_pass_direct = b.use_pass_indirect = False
b.use_pass_color = True
for q in bpy.context.selected_objects: q.select_set(False)
for name in BAKE: ob[name].select_set(True)
# 금속은 디퓨즈의 색이 검게 나오므로 쇠붙이를 끈다
for m in bpy.data.materials:
    if m.node_tree:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED":
                for l in list(n.inputs["Metallic"].links): m.node_tree.links.remove(l)
                n.inputs["Metallic"].default_value = 0.0
pick(o)
bpy.ops.object.bake(type="DIFFUSE")

# 머리카락과 수염의 자리를 알파에 적는다. 게임이 사람마다 다른 색으로 물들인다. 색만으로는 이마의 그늘과 갈리지 않아서, 머리의 자리로 먼저 나눈다
px = np.empty(SIZE * SIZE * 4, np.float32)
img.pixels.foreach_get(px)
px = px.reshape(SIZE, SIZE, 4)
uv = np.empty(len(me.loops) * 2)
me.uv_layers[0].data.foreach_get("uv", uv)
uv = uv.reshape(-1, 2) * SIZE - 0.5
at = np.zeros((SIZE, SIZE, 3))  # 화소마다의 자리: 옆, 앞뒤(앞이 -), 높이
used = np.zeros((SIZE, SIZE), bool)  # 삼각형이 쓰는 화소
mine = np.zeros((SIZE, SIZE), bool)  # 그 가운데 얼굴과 머리, 살
gx, gy = np.meshgrid(np.arange(SIZE), np.arange(SIZE))
cloth = me.color_attributes["Color"].data
for i, p in enumerate(me.polygons):
    a, b, c = uv[list(p.loop_indices)]
    d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
    if abs(d) < 1e-9: continue
    u = ((gx - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (gy - a[1])) / d
    v = ((b[0] - a[0]) * (gy - a[1]) - (gx - a[0]) * (b[1] - a[1])) / d
    k = (u > -0.02) & (v > -0.02) & (u + v < 1.02)
    used |= k
    if not face[i] or cloth[p.loop_start].color[0] > 0.5: continue
    mine |= k
    q = co[list(p.vertices)]
    at[k] = q[0] + u[k][:, None] * (q[1] - q[0]) + v[k][:, None] * (q[2] - q[0])
# 조각 둘레의 여백에도 가까운 화소의 자리를 옮겨 적어, 줄인 그림에서 솔기를 따라 원래 머리 색이 비치지 않게 한다
from scipy.ndimage import distance_transform_edt
far, near = distance_transform_edt(~mine, return_indices=True)
k = ~used & (far < 6)
at[k] = at[near[0][k], near[1][k]]
r, g = px[..., 0], px[..., 1]
lum = 0.3 * r + 0.59 * g + 0.11 * px[..., 2]
red = (r - g) / np.maximum(r, 1e-3)
ss = lambda a, b, x: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))
front, high = -at[..., 1], at[..., 2]
scalp = ss(-0.006, 0.006, high - (1.835 + 1.55 * (front - 0.10))) * ss(1.645, 1.670, high)
fringe = ss(1.795, 1.812, high) * ss(0.07, 0.09, front) * ss(0.30, 0.22, red)  # 이마 위로 넘긴 앞머리: 이마의 살보다 붉은 기가 적다
ear = (np.abs(at[..., 0]) > 0.066) & (high > 1.70) & (high < 1.80) & (front > -0.03) & (red > 0.30)
beard = ss(1.712, 1.694, high) * ss(1.600, 1.625, high) * ss(0.015, 0.035, front) * ss(0.44, 0.27, lum) * (red < 0.52)
tail = ss(0.095, 0.110, -front) * ss(1.54, 1.56, high)  # 묶은 머리
hair = np.where(ear, 0.0, np.maximum.reduce([scalp, fringe, tail, beard]))
print("머리카락의 몫 %.2f" % (hair.sum() / (high > 1.0).sum()))
from PIL import Image
Image.fromarray((np.dstack([px[..., :3], 1.0 - hair])[::-1] * 255).round().astype("u1"), "RGBA").save(os.path.join(OUT, "rower-color.png"))

for name in BAKE: bpy.data.objects.remove(ob[name])
for q in bpy.context.selected_objects: q.select_set(False)
pick(rig)
pick(o)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "rower.glb"), use_selection=True, export_animations=False, export_yup=True,
                          export_materials="PLACEHOLDER", export_vertex_color="ACTIVE", export_all_vertex_colors=True, export_attributes=False)
print("삼각형", len(me.polygons), "꼭짓점", len(me.vertices), os.path.getsize(os.path.join(OUT, "rower.glb")) // 1024, "KB")
