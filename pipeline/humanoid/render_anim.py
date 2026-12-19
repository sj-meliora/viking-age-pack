"""motion.py가 만든 동작을 프레임마다 굽는다. 판정용 그림(GIF와 프레임을 나란히 놓은 띠)을 만든다.

실행: python3 pipeline/humanoid/render_anim.py <모델.blend> <동작 이름> <출력 접두사> [clay]
환경 변수:
- AZ: 카메라의 방향(도). 0은 앞, 90은 인물의 왼쪽 옆. 쉼표로 여럿을 주면 나란히 놓는다. (기본 30,90)
- RES: 한 칸의 세로 픽셀 수 (기본 480)
- STEP: 몇 프레임마다 구울지 (기본 1)
- STRIP: 띠에 넣을 프레임의 수 (기본 8)
- SAMPLES: Cycles의 표본 수 (기본 16)
- SLOW: GIF를 몇 배 느리게 돌릴지 (기본 1)
- ZOOM: 몇 배로 크게 볼지 (기본 1), CZ: 카메라가 볼 높이를 키에 대한 비율로 (기본 0.52)
- FRAMES: 구울 구간을 초로 준다. (예: 1.4,2.0) 주지 않으면 동작 전체를 굽는다.
"""
import math
import os
import sys

import bpy
from mathutils import Vector
from PIL import Image

blend, action, out = sys.argv[1:4]
flags = set(sys.argv[4:])
RES = int(os.environ.get("RES", "480"))
STEP = int(os.environ.get("STEP", "1"))
AZ = [float(a) for a in os.environ.get("AZ", "30,90").split(",")]
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH")
act = bpy.data.actions[action]
ad = rig.animation_data
for t in ad.nla_tracks:
    t.mute = True
ad.action = act
if hasattr(ad, "action_slot") and len(act.slots):
    ad.action_slot = act.slots[0]
fr = act.frame_range
f0, f1 = int(fr[0]), int(fr[1])
if os.environ.get("FRAMES"):
    s0, s1 = (float(v) for v in os.environ["FRAMES"].split(","))
    f0, f1 = max(f0, int(round(fr[0] + s0 * sc.render.fps))), min(f1, int(round(fr[0] + s1 * sc.render.fps)))
elif f1 > f0:
    # 고리 동작(걷기, 뛰기)은 마지막 프레임이 첫 프레임과 같은 자세다. 둘 다 GIF에 넣으면 이음매에서 한 프레임 멈춰서
    # 박자가 어긋나 보인다. 두 프레임의 자세가 같으면 마지막 프레임을 뺀다. 묶은 머리는 흔들림을 따로 풀어서 고리의
    # 끝이 아주 조금 다를 수 있으므로 견주지 않는다.
    def pose_at(f):
        sc.frame_set(f)
        return [pb.matrix.copy() for pb in rig.pose.bones if not pb.name.startswith("ponytail")]
    pa, pb_ = pose_at(f0), pose_at(f1)
    if max(abs(x - y) for A, B in zip(pa, pb_) for ra, rb in zip(A, B) for x, y in zip(ra, rb)) < 1e-3:
        f1 -= 1
H = rig.get("height", 1.8)

if "clay" in flags:
    mat = bpy.data.materials.new("clay")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.62, 0.62, 0.62, 1)
    body.data.materials.clear()
    body.data.materials.append(mat)
else:
    # 텍스처의 색에 빛과 그늘이 이미 들어 있으므로, 거칠고 반사가 없는 표면으로 둔다.
    for m in body.data.materials:
        b = m.node_tree.nodes.get("Principled BSDF")
        if b:
            b.inputs["Roughness"].default_value = 0.9

sc.render.engine = "CYCLES"
sc.cycles.samples = int(os.environ.get("SAMPLES", "16"))
sc.cycles.use_denoising = False
sc.render.resolution_y = RES
sc.render.resolution_x = int(RES * 0.62)
sc.view_settings.view_transform = "Standard"
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.80, 0.82, 0.84, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.75
sc.world = world
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy = 1.6
sun.data.angle = math.radians(30)
sun.rotation_euler = (math.radians(40), 0, math.radians(30))
sc.collection.objects.link(sun)
# 땅: 발이 땅을 디디는지 볼 수 있도록 옅은 판과 그림자를 둔다.
# 걷기와 뛰기는 제자리 동작이므로, 땅이 몸의 빠르기(SPEED, m/s)로 뒤로 흐르게 해서 발이 미끄러지는지 보이게 한다.
bpy.ops.mesh.primitive_plane_add(size=40)
ground = bpy.context.active_object
gm = bpy.data.materials.new("ground")
gm.use_nodes = True
nt = gm.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 1.0
chk = nt.nodes.new("ShaderNodeTexChecker")
chk.inputs["Color1"].default_value = (0.74, 0.75, 0.76, 1)
chk.inputs["Color2"].default_value = (0.62, 0.63, 0.65, 1)
chk.inputs["Scale"].default_value = 40 / 0.25  # 한 칸 25 cm
nt.links.new(chk.outputs["Color"], bsdf.inputs["Base Color"])
ground.data.materials.append(gm)
SPEED = float(os.environ.get("SPEED", "0"))
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"
# ZOOM과 CZ로 한 곳을 크게 볼 수 있다. (예: 머리와 묶은 머리는 ZOOM=4 CZ=0.9)
ZOOM = float(os.environ.get("ZOOM", "1"))
CZ = float(os.environ.get("CZ", "0.52"))
EL = float(os.environ.get("EL", "0.9"))  # 카메라를 겨눈 곳보다 이만큼(m) 위에 둔다 (6 m 떨어진 곳에서). 발의 방향은 EL=2.5쯤에서 잘 보인다.
cam.data.ortho_scale = H * 1.18 / ZOOM

frames = list(range(f0, f1 + 1, STEP))
tiles = {az: [] for az in AZ}
for f in frames:
    sc.frame_set(f)
    ground.location.y = SPEED * (f - f0) / sc.render.fps  # 몸이 -Y로 가므로 땅은 +Y로 흐른다
    for az in AZ:
        a = math.radians(az)
        target = Vector((0, 0, H * CZ))
        cam.location = target + Vector((math.sin(a) * 6, -math.cos(a) * 6, EL))
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        p = f"{out}.tmp.png"
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        tiles[az].append(Image.open(p).convert("RGB"))
        os.remove(p)
w, h = tiles[AZ[0]][0].size
gif = []
for i in range(len(frames)):
    im = Image.new("RGB", (w * len(AZ), h))
    for k, az in enumerate(AZ):
        im.paste(tiles[az][i], (k * w, 0))
    gif.append(im)
fps = sc.render.fps / STEP / float(os.environ.get("SLOW", "1"))
gif[0].save(out + ".gif", save_all=True, append_images=gif[1:], duration=int(1000 / fps), loop=0, optimize=True)
# 띠: 한 주기를 고르게 나눈 프레임들을 한 줄로 놓는다.
n = int(os.environ.get("STRIP", "8"))
pick = [round(i * (len(frames) - 1) / max(1, n - 1)) for i in range(n)] if len(frames) > 1 else [0]
rows = []
for az in AZ:
    row = Image.new("RGB", (w * len(pick), h))
    for k, i in enumerate(pick):
        row.paste(tiles[az][i], (k * w, 0))
    rows.append(row)
strip = Image.new("RGB", (rows[0].width, h * len(rows)))
for k, r in enumerate(rows):
    strip.paste(r, (0, k * h))
strip.save(out + "-strip.jpg", quality=88)
print(f"{action}: {len(frames)}프레임을 구움")
