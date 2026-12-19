"""몸(회색)과 옷(파랑)을 텍스처 없이 빠르게 굽는다 (Cycles, 적은 샘플). 옷의 형태와 이음매를 보는 데 쓴다.
실행: python3 pipeline/humanoid/garment_still.py <blend> <out.png> <action|rest> <frame> <az,az,...> [res]
환경 변수: EL(카메라의 높이), ZOOM, CZ(그림의 가운데 높이), SAMPLES, AMB(주변광의 세기), SUN(해의 세기), SUN_TILT와 SUN_AZ(해의 기울기와 방향, 도),
KEEP(제 재질로 굽는 물체의 이름, 쉼표로 나눔. 예: KEEP=hero-body,tunic이면 텍스처를 입힌 채로 굽는다)"""
import math, sys, os
import bpy
from mathutils import Vector
from PIL import Image
blend, out, action, frame, azs = sys.argv[1:6]
res = int(sys.argv[6]) if len(sys.argv) > 6 else 420
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene
rig = bpy.data.objects["rig"]
ad = rig.animation_data
if action == "rest":
    rig.data.pose_position = "REST"
else:
    for t in ad.nla_tracks: t.mute = True
    act = bpy.data.actions[action]; ad.action = act
    if hasattr(ad, "action_slot") and len(act.slots): ad.action_slot = act.slots[0]
    sc.frame_set(int(frame))
sc.render.engine = "CYCLES"; sc.cycles.samples = int(os.environ.get("SAMPLES", "12")); sc.cycles.use_denoising = False
sc.view_settings.view_transform = "Standard"
def flat(name, rgb):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1); b.inputs["Roughness"].default_value = 0.85
    return m
KEEP = [k for k in os.environ.get("KEEP", "").split(",") if k]
for o in bpy.data.objects:
    if o.type == "MESH" and o.name in ("hero-body", "tunic") and o.name not in KEEP:  # 허리띠 같은 다른 옷은 제 재질(가죽, 놋쇠)로 굽는다
        o.data.materials.clear()
        o.data.materials.append(flat("c", (0.62, 0.60, 0.58)) if o.name == "hero-body" else flat("t", (0.10, 0.20, 0.42)))
world = bpy.data.worlds.new("w"); world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.85, 0.86, 0.88, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = float(os.environ.get("AMB", "0.8"))
sc.world = world
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = float(os.environ.get("SUN", "2.2")); sun.data.angle = math.radians(25)
sun.rotation_euler = (math.radians(float(os.environ.get("SUN_TILT", "35"))), 0, math.radians(float(os.environ.get("SUN_AZ", "25")))); sc.collection.objects.link(sun)
sc.render.resolution_y = res; sc.render.resolution_x = int(res * 0.62)
sc.render.film_transparent = False
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"
ZOOM = float(os.environ.get("ZOOM", "1")); CZ = float(os.environ.get("CZ", "0.5"))
cam.data.ortho_scale = 1.9 * 1.12 / ZOOM
tiles = []
for az in [float(a) for a in azs.split(",")]:
    a = math.radians(az); target = Vector((0, 0, 1.9 * CZ))
    cam.location = target + Vector((math.sin(a) * 6, -math.cos(a) * 6, float(os.environ.get("EL", "0"))))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = out + ".tmp.png"; bpy.ops.render.render(write_still=True)
    tiles.append(Image.open(out + ".tmp.png").convert("RGB")); os.remove(out + ".tmp.png")
w, h = tiles[0].size
im = Image.new("RGB", (w * len(tiles), h))
for k, t in enumerate(tiles): im.paste(t, (k * w, 0))
im.save(out)
