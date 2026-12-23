"""만든 짐승을 Blender로 불러와 동작의 몇 프레임을 굽는다 (싼 확인용).

    python3 pipeline/animals/preview.py <폴더> <sheep|pig> <그림.jpg> [동작:프레임:각도[:거리:높이:보는 높이:앞뒤],...]
"""
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector
d, nm, out = sys.argv[1:4]
shots = [s.split(":") for s in (sys.argv[4] if len(sys.argv) > 4 else "idle:0:60,idle:0:150,graze:40:70,walk:4:90,walk:12:90,walk:20:90").split(",")]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=f"{d}/{nm}.glb")
sc = bpy.context.scene; sc.render.fps = 30
rig = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
me = [o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups][0]
m = bpy.data.materials.new("m"); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
c = nt.nodes.new("ShaderNodeTexImage"); c.image = bpy.data.images.load(f"{d}/{nm}_col.png"); nt.links.new(c.outputs[0], b.inputs["Base Color"])
n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(f"{d}/{nm}_nrm.png"); n.image.colorspace_settings.name = "Non-Color"
k = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(n.outputs[0], k.inputs["Color"]); nt.links.new(k.outputs[0], b.inputs["Normal"])
b.inputs["Roughness"].default_value = 0.9
me.data.materials.clear(); me.data.materials.append(m)
bpy.ops.mesh.primitive_plane_add(size=8); g = bpy.context.object; gm = bpy.data.materials.new("g"); gm.use_nodes = True; gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.12, 0.16, 0.05, 1); g.data.materials.append(gm)
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.65, 0.8, 1); w.node_tree.nodes["Background"].inputs[1].default_value = 0.7
sun = bpy.data.objects.new("s", bpy.data.lights.new("s", "SUN")); sun.data.energy = 3.2; sun.data.angle = 0.03; sun.rotation_euler = (math.radians(50), 0, math.radians(40)); sc.collection.objects.link(sun)
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 60
sc.render.engine = "CYCLES"; sc.cycles.samples = 12; sc.cycles.use_denoising = True; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 720, 520; sc.view_settings.view_transform = "Standard"
acts = {a.name.split(".")[0]: a for a in bpy.data.actions}
from PIL import Image
ims = []
tmp = tempfile.mkdtemp()
for i, s in enumerate(shots):
    a = [v for q, v in acts.items() if q == s[0] or q.startswith(s[0] + "_" + nm)][0] if s[0] not in acts else acts[s[0]]
    rig.animation_data_create()
    for t in list(rig.animation_data.nla_tracks): rig.animation_data.nla_tracks.remove(t)
    rig.animation_data.action = a
    if hasattr(rig.animation_data, "action_slot") and len(a.slots): rig.animation_data.action_slot = a.slots[0]
    sc.frame_set(int(s[1]))
    y = math.radians(float(s[2])); r = float(s[3]) if len(s) > 3 else 2.9; h = float(s[4]) if len(s) > 4 else 0.95; tz = float(s[5]) if len(s) > 5 else 0.40; fy = float(s[6]) if len(s) > 6 else -0.08
    t = Vector((0, fy, tz)); cam.location = Vector((math.sin(y) * r, -math.cos(y) * r + fy, h)); cam.rotation_euler = (t - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(tmp, f"{nm}{i}.png"); bpy.ops.render.render(write_still=True); ims.append(Image.open(sc.render.filepath).convert("RGB"))
W, H = ims[0].size; cols = 3; rows = (len(ims) + cols - 1) // cols
o = Image.new("RGB", (W * cols, H * rows))
for i, im in enumerate(ims): o.paste(im, ((i % cols) * W, (i // cols) * H))
o.save(out, quality=90)
