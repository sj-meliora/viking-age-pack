"""look.py: 몸의 메시를 게임처럼 매끈하게 칠해서 찍는 확인 그림 (Blender의 Workbench).

쓰는 법: python3 pipeline/body/look.py <npz> <키> <결과.png> [--views=front,left,back,front35] [--crop=0,1.8] [--h=900] [--cfg=lady.json]
  <npz>의 <키>(예: down.npz의 v)를 점으로, shape.npz의 tris를 면으로 쓴다(같은 폴더).
  views: front, left, back, 그리고 front35나 back40처럼 뒤에 붙인 각도만큼 몸을 돌린 모습.
  crop: 찍을 높이의 범위(m). 어깨를 크게 보려면 1.1,1.7.

common.shade는 면마다 평평하게 칠해서 낮은 폴리곤의 각이 실제보다 도드라진다. 게임은 점마다 법선을 섞어 매끈하게 칠하므로,
접힘이나 턱처럼 모양의 잘못을 가릴 때에는 이 그림으로 본다.
"""
import os, sys, re
import numpy as np


def render(V, tris, views, out, crop=(0.0, 1.8), h=900, color=(0.80, 0.72, 0.66), center=(0.0, 0.0)):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    me = bpy.data.meshes.new("body"); me.from_pydata(V.tolist(), [], tris.tolist()); me.update()
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new("body", me); sc.collection.objects.link(ob)
    mat = bpy.data.materials.new("skin"); mat.diffuse_color = (*color, 1.0); me.materials.append(mat)
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "MATERIAL"; sh.show_specular_highlight = False
    sc.display.render_aa = "8"
    sc.render.film_transparent = False; sc.world = bpy.data.worlds.new("w"); sc.world.color = (1, 1, 1)
    sh.background_type = "VIEWPORT"; sh.background_color = (1, 1, 1)
    cam = bpy.data.cameras.new("cam"); cam.type = "ORTHO"; co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
    z0, z1 = crop; span = z1 - z0; cam.ortho_scale = span * 1.02
    from PIL import Image
    tiles = []
    for v in views:
        m = re.match(r"(front|left|back)(-?\d+)?$", v); base, deg = m.group(1), float(m.group(2) or 0)
        yaw = {"front": 0.0, "left": 90.0, "back": 180.0}[base] + deg
        r = np.radians(yaw); d = np.array([np.sin(r), -np.cos(r), 0.0])            # 카메라가 있는 쪽 (앞은 -y)
        co.location = (d * 5 + np.array([center[0], center[1], (z0 + z1) / 2])).tolist()      # center: 찍을 곳의 가운데(x, y)
        co.rotation_euler = (np.pi / 2, 0, r)
        sc.render.resolution_x = int(h * 0.62); sc.render.resolution_y = h
        cam.sensor_fit = "VERTICAL"
        p = out + ".%s.png" % v; sc.render.filepath = p; bpy.ops.render.render(write_still=True)
        tiles.append(Image.open(p).convert("RGB")); os.remove(p)
    o = Image.new("RGB", (sum(t.width for t in tiles), h), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    o.save(out)
    return o


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
    z = np.load(a[0]); tris = np.load(os.path.join(os.path.dirname(a[0]), "shape.npz"))["tris"]
    sys.path.insert(0, os.path.dirname(__file__)); import common as C; from shape import Template
    cfg = C.config(o.get("cfg", os.path.join(os.path.dirname(__file__), "lady.json"))); body = Template(C.at(cfg["shape"]["template"])).body
    tris = tris[body[tris].all(1)]                                          # 눈, 이, 혀 같은 바탕의 도우미 면은 빼고 몸만 찍는다
    render(z[a[1]], tris, o.get("views", "front,left,back").split(","), a[2], tuple(map(float, o.get("crop", "0,1.8").split(","))), int(o.get("h", 900)))
