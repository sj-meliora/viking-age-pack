"""build.py가 만든 모델을 다섯 각도에서 굽는다.

실행: python3 pipeline/humanoid/render.py <모델.blend> <출력 PNG> [clay] [pose]
- clay: 텍스처 없이 회색 한 가지로 구워서 형태만 본다.
- pose: 걷는 자세를 잡아서 뼈대와 가중치를 본다.
환경 변수 RES로 한 칸의 가로 픽셀 수를 정한다. (기본 420)
"""
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector
from PIL import Image

blend, out = sys.argv[1], sys.argv[2]
flags = set(sys.argv[3:])
RES = int(os.environ.get("RES", "420"))
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
body = next(o for o in bpy.data.objects if o.type == "MESH")
height = max((body.matrix_world @ v.co).z for v in body.data.vertices)

if "pose" in flags:
    for name, e in {"thigh.L": (-32, 0, 0), "shin.L": (28, 0, 0), "thigh.R": (26, 0, 0),
                    "shin.R": (38, 0, 0), "spine": (4, 0, 0), "head": (0, 12, 0)}.items():
        pb = rig.pose.bones[name]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler([math.radians(a) for a in e])
    # 팔은 세계의 축을 기준으로 내리고 앞뒤로 흔든다.
    # 내리는 각도는 팔이 수직에서 15도 벌어진 자리에 오도록 정한다. A 자세든 T 자세든 같은 자리로 내려온다.
    def drop(name):
        b = rig.data.bones[name]
        v = b.tail_local - b.head_local
        return math.degrees(math.atan2(abs(v.x), -v.z)) - 15
    for name, ax, deg in (("upper_arm.L", "Y", drop("upper_arm.L")), ("upper_arm.R", "Y", -drop("upper_arm.R")),
                          ("upper_arm.L", "X", 14), ("upper_arm.R", "X", -14),
                          ("forearm.R", "X", -12)):
        pb = rig.pose.bones[name]
        bpy.context.view_layer.update()
        m = pb.matrix.copy()
        loc = m.to_translation()
        pb.matrix = (Matrix.Translation(loc) @ Matrix.Rotation(math.radians(deg), 4, ax)
                     @ Matrix.Translation(-loc) @ m)
    bpy.context.view_layer.update()

if "clay" in flags:
    mat = bpy.data.materials.new("clay")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.62, 0.62, 0.62, 1)
    bsdf.inputs["Roughness"].default_value = 1.0
    body.data.materials.clear()
    body.data.materials.append(mat)

sc.render.engine = "CYCLES"
sc.cycles.samples = 32
sc.cycles.use_denoising = False
sc.render.resolution_x = RES
sc.render.resolution_y = int(RES * 1.9)
world = bpy.data.worlds.new("w")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.82, 0.84, 0.86, 1)
bg.inputs[1].default_value = 0.55 if "clay" in flags else 1.0
sc.world = world
sc.view_settings.view_transform = "Standard"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.type = "ORTHO"
cam.data.ortho_scale = height * 1.12
sun = None
if "clay" in flags:  # 형태가 드러나도록 비스듬한 빛을 하나 둔다.
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy = 2.6
    sun.data.angle = math.radians(25)
    sc.collection.objects.link(sun)
target = Vector((0, 0, height * 0.5))
azimuths = (0, 40, 90, 180, 230)
# 가까이에서 보기: FOCUS="x,y,z,범위(m)", AZ="각도,각도,..."
if os.environ.get("FOCUS"):
    fx, fy, fz, fs = (float(t) for t in os.environ["FOCUS"].split(","))
    target = Vector((fx, fy, fz))
    cam.data.ortho_scale = fs
    sc.render.resolution_y = RES
if os.environ.get("AZ"):
    azimuths = tuple(float(t) for t in os.environ["AZ"].split(","))
tiles = []
for i, az in enumerate(azimuths):
    a = math.radians(az)
    cam.location = target + Vector((math.sin(a) * 6, -math.cos(a) * 6, 0))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    if sun:
        b = a - math.radians(35)
        d = Vector((math.sin(b), -math.cos(b), float(os.environ.get("SUN_Z", "0.9"))))
        sun.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    sc.render.filepath = out + f".{i}.png"
    bpy.ops.render.render(write_still=True)
    tiles.append(Image.open(sc.render.filepath).convert("RGB"))
    os.remove(sc.render.filepath)
sheet = Image.new("RGB", (sum(t.width for t in tiles), tiles[0].height))
x = 0
for t in tiles:
    sheet.paste(t, (x, 0))
    x += t.width
sheet.save(out)
