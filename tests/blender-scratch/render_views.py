"""build_father.py가 만든 father.blend를 여러 각도에서 굽는다.

실행: python3 tests/blender-scratch/render_views.py <father.blend> <출력 PNG> [pose]
"pose"를 붙이면 걷는 자세를 잡아서 뼈대와 가중치를 확인한다.
"""
import math
import os
import sys

import bpy
from mathutils import Euler, Vector
from PIL import Image

blend, out = sys.argv[1], sys.argv[2]
pose = len(sys.argv) > 3 and sys.argv[3] == "pose"
RES = int(os.environ.get("RES", "512"))
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene

if pose:
    rig = bpy.data.objects["father_rig"]
    rots = {  # 뼈의 자기 축 기준 회전(도)
        "thigh.L": (-32, 0, 0), "shin.L": (28, 0, 0),
        "thigh.R": (26, 0, 0), "shin.R": (38, 0, 0),
        "upper_arm.L": (0, 0, 0), "upper_arm.R": (0, 0, 0),
        "spine": (4, 0, 0), "head": (0, 12, 0),
    }
    for name, e in rots.items():
        pb = rig.pose.bones[name]
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = Euler([math.radians(a) for a in e])
    # 팔은 세계의 축을 기준으로 내리고 앞뒤로 흔든다.
    for name, ax, deg in (("upper_arm.L", "Y", 28), ("upper_arm.R", "Y", -28),
                          ("upper_arm.L", "X", 14), ("upper_arm.R", "X", -14),
                          ("forearm.R", "X", -12)):
        pb = rig.pose.bones[name]
        bpy.context.view_layer.update()
        from mathutils import Matrix
        m = pb.matrix.copy()
        r = Matrix.Rotation(math.radians(deg), 4, ax)
        loc = m.to_translation()
        pb.matrix = Matrix.Translation(loc) @ r @ Matrix.Translation(-loc) @ m
    bpy.context.view_layer.update()

sc.render.engine = "CYCLES"
sc.cycles.samples = 24
sc.cycles.use_denoising = False
sc.render.resolution_x = RES
sc.render.resolution_y = int(RES * 1.5)
sc.render.film_transparent = False
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.82, 0.84, 0.86, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sc.world = world
sc.view_settings.view_transform = "Standard"

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 85
target = Vector((0, 0, 0.88))
tiles = []
for i, az in enumerate((0, 40, 90, 180, 230)):
    a = math.radians(az)
    cam.location = target + Vector((math.sin(a) * 6.6, -math.cos(a) * 6.6, 0.25))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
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
