"""가구를 쓰는 동작(앉기, 눕기)과 맨발을 게임용 GLB 하나로 내보낸다. (#47)

실행: python3 pipeline/humanoid/use_export.py <동작이 든 옷 입은.blend> <맨몸.blend> <출력.glb> [발의 면 수]

- 동작: sit_down, sit, sit_up, bed_down, lie, bed_up. 옷 입은 주인공과 같은 뼈대(허리띠의 늘어진 끝까지 68개)라서, 게임은
  이 동작들을 주인공의 AnimationPlayer에 넣어 쓴다. 걷기와 뛰기가 든 GLB는 다시 만들지 않는다.
- 맨발: 침대에 누울 때 신을 벗는다(사용자의 결정: "걸을 때는 신 신기고 누울 때만 맨발로"). 옷 입은 모델에는 신에 가린 발이
  없으므로, 맨몸 모델에서 발목 아래를 잘라 따로 담는다. 텍스처는 발이 쓰는 부분만 잘라 1024로 줄인다.
"""
import os
import sys

import bpy
import bmesh  # bpy를 먼저 불러야 한다
import numpy as np

src, body, out = sys.argv[1:4]
TRIS = int(sys.argv[4]) if len(sys.argv) > 4 else 2400
CUT, TEX = 0.225, 1024
NAMES = ["sit_down", "sit", "sit_up", "bed_down", "lie", "bed_up"]
bpy.ops.wm.open_mainfile(filepath=src)
rig = bpy.data.objects["rig"]
for o in list(bpy.data.objects):
    if o is not rig: bpy.data.objects.remove(o)
with bpy.data.libraries.load(body) as (h, t):
    t.objects = [n for n in h.objects if n == "hero-body"]
feet = t.objects[0]; bpy.context.scene.collection.objects.link(feet); feet.name = feet.data.name = "feet"
print("모양 키:", [k.name for k in feet.data.shape_keys.key_blocks] if feet.data.shape_keys else "없음")
feet.shape_key_clear()
bm = bmesh.new(); bm.from_mesh(feet.data)
bmesh.ops.delete(bm, geom=[v for v in bm.verts if (feet.matrix_world @ v.co).z > CUT], context="VERTS")
uvl = bm.loops.layers.uv.active; uv = np.array([l[uvl].uv for f in bm.faces for l in f.loops]); lo, hi = np.maximum(uv.min(0) - .003, 0), np.minimum(uv.max(0) + .003, 1)
for f in bm.faces:
    for l in f.loops: l[uvl].uv = ((l[uvl].uv[0] - lo[0]) / (hi[0] - lo[0]), (l[uvl].uv[1] - lo[1]) / (hi[1] - lo[1]))
bm.to_mesh(feet.data); bm.free()
im = next(i for i in bpy.data.images if i.name.startswith("hero-body-texture")); w, h_ = im.size
px = np.empty(w * h_ * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(h_, w, 4)
x0, x1, y0, y1 = int(lo[0] * w), int(hi[0] * w), int(lo[1] * h_), int(hi[1] * h_)
crop = bpy.data.images.new("hero-feet", x1 - x0, y1 - y0); crop.pixels.foreach_set(px[y0:y1, x0:x1].ravel()); crop.scale(TEX, TEX); crop.update()
crop.file_format = "JPEG"; crop.pack()
mat = bpy.data.materials.new("hero-body-feet"); mat.use_nodes = True; nt = mat.node_tree
bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"); tx = nt.nodes.new("ShaderNodeTexImage"); tx.image = crop
nt.links.new(tx.outputs["Color"], bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.62
feet.data.materials.clear(); feet.data.materials.append(mat)
bpy.context.view_layer.objects.active = feet
for o in bpy.data.objects: o.select_set(o is feet)
feet.modifiers.clear()
n = sum(len(p.vertices) - 2 for p in feet.data.polygons)
m = feet.modifiers.new("d", "DECIMATE"); m.ratio = min(1.0, TRIS / n); m.use_collapse_triangulate = True; bpy.ops.object.modifier_apply(modifier="d")
feet.parent = rig; feet.matrix_parent_inverse = rig.matrix_world.inverted(); feet.modifiers.new("rig", "ARMATURE").object = rig
ad = rig.animation_data; ad.action = None
for tr in list(ad.nla_tracks): ad.nla_tracks.remove(tr)
for a in NAMES:
    tr = ad.nla_tracks.new(); tr.name = a; act = bpy.data.actions[a]; s = tr.strips.new(a, 1, act); s.name = a
    if hasattr(s, "action_slot") and len(act.slots): s.action_slot = act.slots[0]
rig.select_set(True); bpy.context.scene.render.fps = 30
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", use_selection=True, export_apply=False, export_skins=True, export_all_influences=False,
                          export_def_bones=False, export_animations=True, export_animation_mode="NLA_TRACKS", export_force_sampling=True,
                          export_frame_range=False, export_anim_slide_to_zero=True, export_image_format="JPEG", export_jpeg_quality=88, export_yup=True)
print(f"{out}: 발 {len(feet.data.polygons)} 삼각형, 뼈 {len(rig.data.bones)}, 동작 {NAMES}, {os.path.getsize(out) / 1e6:.2f} MB")
