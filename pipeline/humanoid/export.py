"""뼈대와 동작을 넣은 인물을 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/humanoid/export.py <blend> <out.glb> [면의 수] [구울 그림의 크기]

- 면의 수를 주면 메시를 그 수(삼각형)까지 줄여서 내보낸다. 줄일 때 가중치는 Blender가 이웃의 값을 섞어서 지킨다.
  줄인 뒤에는 한 꼭짓점의 영향을 4개로 자르고 정규화한다. 게임 엔진의 스키닝이 4개까지 받는다.
- 줄인 모델에는 UV를 새로 펴고, 줄이기 전의 모델에서 색과 굴곡(근육의 골, 갈비, 손가락의 마디)을 그 UV에
  굽는다(색 텍스처와 노멀 맵). 줄이기 전의 UV를 그대로 쓰면, 줄이면서 UV의 섬 경계가 무너진 자리에서 노멀 맵에
  색 띠가 생기고 렌더에 검은 고리가 생긴다.
- 동작은 NLA 트랙마다 하나의 애니메이션으로 내보낸다 (motion.py가 동작마다 트랙을 만든다). 눈 깜빡임(모양 키)의
  트랙은 같은 이름의 뼈의 트랙과 한 애니메이션으로 묶여서 morph target의 weights로 나간다. 줄인 모델에는 넣지 않는다.
- 원래의 blend는 바꾸지 않는다.
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, out = argv[0], argv[1]
target = int(argv[2]) if len(argv) > 2 else 0
nmap = int(argv[3]) if len(argv) > 3 else 2048

bpy.ops.wm.open_mainfile(filepath=src)
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig)

# 쉬는 자세로 둔다. 줄이고 굽는 동안에는 NLA의 동작을 끄고, 내보내기 직전에 다시 켠다.
for t in rig.animation_data.nla_tracks:
    t.mute = True
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)

bpy.context.view_layer.objects.active = body
for o in bpy.context.selected_objects:
    o.select_set(False)
body.select_set(True)

tris0 = sum(len(p.vertices) - 2 for p in body.data.polygons)
high = None
if target and tris0 > target and nmap:
    high = body.copy()
    high.data = body.data.copy()
    high.name = "high"
    bpy.context.scene.collection.objects.link(high)
if target and tris0 > target and body.data.shape_keys:
    # 줄인 모델에는 모양 키(눈 깜빡임)를 넣지 않는다. 줄이면 눈 둘레의 면이 1~2 cm로 커져서 눈꺼풀만 움직일 수
    # 없고, 그 거리에서는 깜빡임이 보이지도 않는다. 줄이기도 모양 키가 있으면 적용되지 않는다.
    body.shape_key_clear()
if target and tris0 > target:
    dec = body.modifiers.new("decimate", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = target / tris0
    dec.use_collapse_triangulate = True
    # 줄이기를 뼈대보다 앞에 두고 적용한다.
    bpy.ops.object.modifier_move_to_index(modifier=dec.name, index=0)
    bpy.ops.object.modifier_apply(modifier=dec.name)
    # 영향을 4개로 자르고 정규화한다.
    bpy.ops.object.vertex_group_limit_total(group_select_mode="ALL", limit=4)
    bpy.ops.object.vertex_group_normalize_all(group_select_mode="ALL", lock_active=False)
tris = sum(len(p.vertices) - 2 for p in body.data.polygons)

if high is not None:
    # 줄인 모델에 UV를 새로 편다.
    me = body.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    me.uv_layers.new(name="UVMap")
    # 낮은 모델만 고른 채로 편다. 높은 모델이 함께 골라져 있으면 그 UV까지 새로 펴져서 색을 엉뚱한 자리에서 가져온다.
    for o in bpy.context.selected_objects:
        o.select_set(False)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.004, area_weight=0.0, scale_to_bounds=True)
    bpy.ops.object.mode_set(mode="OBJECT")
    # 높은 모델의 색과 굴곡을 낮은 모델의 새 UV에 굽는다. 낮은 모델에는 굽기 전용의 재질을 따로 준다
    # (높은 모델과 재질을 나누어 쓰면 구워 넣을 그림이 높은 모델에도 걸린다).
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 1
    mat = bpy.data.materials.new(body.name + "-lod")
    mat.use_nodes = True
    me.materials.clear()
    me.materials.append(mat)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = high.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
    imgs = {}
    for kind, cs in (("color", "sRGB"), ("normal", "Non-Color")):
        img = bpy.data.images.new(f"{body.name}-{kind}", nmap, nmap, alpha=False, float_buffer=False)
        img.colorspace_settings.name = cs
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.interpolation = "Linear"
        imgs[kind] = (img, tex)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    high.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    bk = sc.render.bake
    bk.use_selected_to_active = True
    CAGE, RAY = 0.02, 0.06  # 줄인 면은 원래의 면에서 1~2 cm까지 벗어난다(팔꿈치, 손가락). 그만큼 넉넉히 찾는다.
    bk.cage_extrusion = CAGE
    bk.max_ray_distance = RAY
    bk.margin = 8
    for kind in ("color", "normal"):
        img, tex = imgs[kind]
        for n in nt.nodes:
            n.select = False
        tex.select = True
        nt.nodes.active = tex
        if kind == "color":
            bk.use_pass_direct = False
            bk.use_pass_indirect = False
            bk.use_pass_color = True
            bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_selected_to_active=True,
                                cage_extrusion=CAGE, max_ray_distance=RAY, margin=8)
        else:
            bk.normal_space = "TANGENT"
            bpy.ops.object.bake(type="NORMAL", use_selected_to_active=True, cage_extrusion=CAGE,
                                max_ray_distance=RAY, normal_space="TANGENT", margin=8)
        img.pack()
    nt.links.new(imgs["color"][1].outputs["Color"], bsdf.inputs["Base Color"])
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(imgs["normal"][1].outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    bpy.data.objects.remove(high)
    if os.environ.get("SAVE_BLEND"):
        bpy.ops.wm.save_as_mainfile(filepath=os.environ["SAVE_BLEND"])
    print(f"색 텍스처와 노멀 맵 {nmap} × {nmap}을 구움")

for t in rig.animation_data.nla_tracks:
    t.mute = False
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
bpy.ops.export_scene.gltf(
    filepath=out,
    export_format="GLB",
    use_selection=True,
    export_apply=False,
    export_skins=True,
    export_all_influences=False,
    export_def_bones=False,
    export_animations=True,
    export_animation_mode="NLA_TRACKS",
    export_force_sampling=True,
    export_frame_range=False,
    export_anim_slide_to_zero=True,
    export_image_format="AUTO",
    export_yup=True,
)
size = os.path.getsize(out)
print(f"{out}: 삼각형 {tris0} → {tris}, 뼈 {len(rig.data.bones)}, 동작 {[t.name for t in rig.animation_data.nla_tracks]}, "
      f"{size / 1e6:.2f} MB")
