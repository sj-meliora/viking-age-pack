"""옷 그림(A 자세 앞, 왼쪽 옆, 뒤)과 모델을 같은 배율로 나란히 놓는다. 모델의 팔은 그림의 팔 각도에 맞춰 내린다.
실행: python3 pipeline/humanoid/garment_photo.py <blend> <out.jpg> [팔을 더 내릴 각도(도)]
환경 변수 SAMPLES: Cycles의 표본 수 (기본 24)"""
import sys, os, math
import bpy, numpy as np
from mathutils import Vector, Matrix
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "pipeline/humanoid")
from analyze import View
blend, out = sys.argv[1:3]; DROP = float(sys.argv[3]) if len(sys.argv) > 3 else 9.0
bpy.ops.wm.open_mainfile(filepath=blend)
sc = bpy.context.scene; rig = bpy.data.objects["rig"]
ad = rig.animation_data
if ad:
    for t in ad.nla_tracks: t.mute = True
    ad.action = None
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)
bpy.context.view_layer.update()
for side, sgn in (("L", 1), ("R", -1)):
    pb = rig.pose.bones[f"upper_arm.{side}"]; h = pb.head.copy()
    R = Matrix.Translation(h) @ Matrix.Rotation(math.radians(DROP * sgn), 4, "Y") @ Matrix.Translation(-h)
    pb.matrix = R @ pb.matrix
    bpy.context.view_layer.update()
for m in bpy.data.objects["hero-body"].data.materials:
    b = m.node_tree.nodes.get("Principled BSDF")
    if b: b.inputs["Roughness"].default_value = 0.9
sc.render.engine = "CYCLES"; sc.cycles.samples = int(os.environ.get("SAMPLES", "24")); sc.cycles.use_denoising = False   # 윤이 나는 가죽은 표본이 적으면 잡음이 낀다
sc.view_settings.view_transform = "Standard"
w = bpy.data.worlds.new("w"); w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.9, 0.9, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.9; sc.world = w
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); sun.data.energy = 1.2; sun.data.angle = math.radians(40)
sun.rotation_euler = (math.radians(30), 0, math.radians(20)); sc.collection.objects.link(sun)
PXM = 500; SCALE = 2.0; CZ = 1.0; n = int(PXM * SCALE)
sc.render.resolution_x = sc.render.resolution_y = n
sc.render.film_transparent = True
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = SCALE
IN = "inputs/people/"
views = [(0, "hero-clothed-a.png", "앞"), (90, "hero-clothed-a-left.png", "왼쪽 옆"), (180, None, "뒤")]
panels = []
for az, img, name in views:
    a = math.radians(az); t = Vector((0, 0, CZ))
    cam.location = t + Vector((math.sin(a) * 6, -math.cos(a) * 6, 0)); cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    p = out + ".tmp.png"; sc.render.filepath = p; bpy.ops.render.render(write_still=True)
    rim = Image.open(p).convert("RGBA"); os.remove(p)
    bg = Image.new("RGBA", rim.size, (236, 236, 236, 255)); bg.alpha_composite(rim); model = bg.convert("RGB")
    al = np.asarray(rim)[..., 3] > 128
    rows = np.where(al.any(1))[0]
    def ren_c(z):
        r = int(round((CZ - z) * PXM + n / 2)); idx = np.where(al[r])[0]; return (idx[0] + idx[-1]) / 2
    rc = np.median([ren_c(z) for z in np.arange(1.62, 1.80, 0.01)])
    z0, z1 = 1.95, 0.0
    r0 = int(round((CZ - z0) * PXM + n / 2)); r1 = int(round((CZ - z1) * PXM + n / 2))
    half = 300
    crop = lambda im: im.crop((int(rc) - half, max(0, r0), int(rc) + half, min(n, r1)))
    if img:
        vb = View(IN + img.replace("clothed", "body"), 1.90); vc = View(IN + img, 1.90)
        S = vb.S; bot = vb.bot; sc_ = PXM / S
        rgb = vc.rgb.astype(np.uint8)
        def img_c(z):
            r = int(round(bot - z * S)); idx = np.where(vc.mask[r])[0]; return (idx[0] + idx[-1]) / 2
        ic = np.median([img_c(z) for z in np.arange(1.62, 1.80, 0.01)])
        ph = Image.fromarray(rgb).resize((int(rgb.shape[1] * sc_), int(rgb.shape[0] * sc_)), Image.LANCZOS)
        canvas = Image.new("RGB", (n, n), (255, 255, 255))
        canvas.paste(ph, (int(round(rc - ic * sc_)), int(round((CZ * PXM + n / 2) - bot * sc_))))
        panels.append((f"그림 ({name})", crop(canvas)))
    panels.append((f"모델 ({name})", crop(model)))
font = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 26)
W = sum(p[1].width for p in panels); H = panels[0][1].height + 44
sheet = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(sheet); x = 0
for lab, im in panels:
    sheet.paste(im, (x, 44)); d.text((x + 12, 6), lab, fill=(20, 20, 20), font=font); x += im.width
sheet.save(out, quality=88)
print("saved", out, sheet.size)
