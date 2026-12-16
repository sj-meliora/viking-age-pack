"""뼈대와 동작을 넣은 인물을 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/humanoid/export.py <blend> <out.glb> [면의 수]

- 면의 수를 주면 메시를 그 수(삼각형)까지 줄여서 내보낸다. 줄일 때 가중치는 Blender가 이웃의 값을 섞어서 지킨다.
  줄인 뒤에는 한 꼭짓점의 영향을 4개로 자르고 정규화한다. 게임 엔진의 스키닝이 4개까지 받는다.
- 동작은 NLA 트랙마다 하나의 애니메이션으로 내보낸다 (motion.py가 동작마다 트랙을 만든다).
- 원래의 blend는 바꾸지 않는다.
"""
import os
import sys

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, out = argv[0], argv[1]
target = int(argv[2]) if len(argv) > 2 else 0

bpy.ops.wm.open_mainfile(filepath=src)
rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.parent == rig)

# 쉬는 자세로 둔다 (NLA가 평가되지 않은 상태에서 줄이고 내보낸다).
for t in rig.animation_data.nla_tracks:
    t.mute = False
rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)

bpy.context.view_layer.objects.active = body
for o in bpy.context.selected_objects:
    o.select_set(False)
body.select_set(True)

tris0 = sum(len(p.vertices) - 2 for p in body.data.polygons)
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
    export_image_format="JPEG",
    export_jpeg_quality=90,
    export_yup=True,
)
size = os.path.getsize(out)
print(f"{out}: 삼각형 {tris0} → {tris}, 뼈 {len(rig.data.bones)}, 동작 {[t.name for t in rig.animation_data.nla_tracks]}, "
      f"{size / 1e6:.2f} MB")
