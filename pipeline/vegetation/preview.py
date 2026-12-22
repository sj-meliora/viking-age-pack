"""나무를 맑은 날의 부드러운 빛에서 구워, 사람이 보고 판정할 그림을 만든다.

쓰는 법:
    python3 pipeline/vegetation/preview.py lineup <tex_dir> <out.jpg> [--size 1800x640] [--samples 24]
        가까운 나무(GLB로 나가는 a, b, c) 아홉 그루를 한 줄로 세우고, 왼쪽에 사람 크기(1.85 m)의 상자를 둔다.
    python3 pipeline/vegetation/preview.py shrubs <tex_dir> <out.jpg> [--size 1800x640] [--samples 24]
        덤불과 어린 나무(SHRUBS)를 한 줄로 세운다.
    python3 pipeline/vegetation/preview.py closeup <tex_dir> <out.jpg> [--size 560x760] [--samples 24]
        종마다 한 그루를 사람의 눈높이에서 올려다본다 (껍질과 잎의 질감을 보는 그림).
    python3 pipeline/vegetation/preview.py grove <tex_dir> <out.jpg> [--size 1280x720] [--samples 24]
        세 종을 섞어 심은 작은 숲을 풀밭에서 본다 (게임의 화면과 비슷한 눈높이).
    python3 pipeline/vegetation/preview.py sheet <impostor_dir> <out.jpg>
        먼 나무의 그림(아틀라스)을 한 장으로 모은다: 색, 노멀, 해를 비춘 모습, 작게 줄인 모습.

빛 (Claude가 정한 결정): 하늘은 위가 푸르고 지평선이 밝은 회청색이다. 해는 높이 40도, 각지름 3도의
따뜻한 빛이다. 참고 그림의 여름 장면에 맞췄다.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def setup_scene(size, samples, ground=True, sun_elev=40, sun_az=-35):
    import bpy
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 1
    sc.cycles.transmission_bounces = 0
    sc.cycles.transparent_max_bounces = 64
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.resolution_percentage = 100
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = 0.0
    world = bpy.data.worlds.new("sky")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes["Background"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.5, 0.6, 0.74, 1)
    ramp.color_ramp.elements[1].position = 0.6
    ramp.color_ramp.elements[1].color = (0.26, 0.42, 0.72, 1)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(3)
    sun.color = (1.0, 0.95, 0.86)
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = (math.radians(90 - sun_elev), 0, math.radians(sun_az))
    sc.collection.objects.link(so)
    if ground:
        bpy.ops.mesh.primitive_plane_add(size=600, location=(0, 0, 0))
        gp = bpy.context.active_object
        gm = bpy.data.materials.new("ground")
        gm.use_nodes = True
        b = gm.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (0.075, 0.09, 0.035, 1)
        b.inputs["Roughness"].default_value = 1.0
        gp.data.materials.append(gm)


def cull_backfaces():
    """Cycles는 재질의 한 면 그리기를 따르지 않는다. 잎 재질의 알파에 '뒷면이 아님'을 곱해서 같은 모습을 낸다."""
    import bpy
    for m in bpy.data.materials:
        if not m.name.endswith("-leaves") or m.get("_culled"):
            continue
        nt = m.node_tree
        bsdf = nt.nodes["Principled BSDF"]
        src = bsdf.inputs["Alpha"].links[0].from_socket
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        inv = nt.nodes.new("ShaderNodeMath")
        inv.operation = "SUBTRACT"
        inv.inputs[0].default_value = 1.0
        nt.links.new(geo.outputs["Backfacing"], inv.inputs[1])
        mul = nt.nodes.new("ShaderNodeMath")
        mul.operation = "MULTIPLY"
        nt.links.new(src, mul.inputs[0])
        nt.links.new(inv.outputs[0], mul.inputs[1])
        nt.links.new(mul.outputs[0], bsdf.inputs["Alpha"])
        m["_culled"] = True


def person_box(loc):
    import bpy
    bpy.ops.mesh.primitive_cube_add(size=1, location=(loc[0], loc[1], 0.925))
    ob = bpy.context.active_object
    ob.scale = (0.5, 0.3, 1.85)
    mt = bpy.data.materials.new("person")
    mt.use_nodes = True
    mt.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.35, 0.08, 0.05, 1)
    ob.data.materials.append(mt)
    return ob


def camera(loc, target, lens=35, ortho=None):
    import bpy
    from mathutils import Vector
    cam = bpy.data.cameras.new("cam")
    co = bpy.data.objects.new("cam", cam)
    bpy.context.scene.collection.objects.link(co)
    bpy.context.scene.camera = co
    co.location = loc
    co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.type = "ORTHO"
        cam.ortho_scale = ortho
    else:
        cam.lens = lens
    cam.clip_end = 3000
    return co


def render_to(path):
    import bpy
    bpy.context.scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


def label(img, text, xy, size=22, fill=(255, 255, 255)):
    from PIL import ImageDraw, ImageFont
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype("/usr/share/fonts/opentype/unifont/unifont.otf", size)
    x, y = xy
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
        d.text((x + dx, y + dy), text, font=f, fill=(0, 0, 0))
    d.text((x, y), text, font=f, fill=fill)


def lineup(tex_dir, out, size, samples, shrubs=False):
    import bpy
    import trees
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_scene(size, samples)
    x = 0.0
    labels = []
    infos = []
    for sp in ("pine", "spruce", "birch"):
        for i in ([s[0] for s in trees.SHRUBS[sp]] if shrubs else range(trees.NEAR)):
            ob, info = trees.build(sp, i, tex_dir)
            w = info["crown_width"]
            x += w * 0.5 + 0.8
            ob.location = (x, 0, 0)
            labels.append((x, info))
            x += w * 0.5 + 0.8
            infos.append(info)
    cull_backfaces()
    person_box((-1.5, 0))
    H = max(i["height"] for i in infos)
    xmin, xmax = -3.0, x + 0.5
    W = xmax - xmin
    aspect = size[0] / size[1]
    scale = max(W, (H + 2.5) * aspect)
    cx = (xmin + xmax) / 2
    cz = scale / aspect / 2 - 1.2
    camera((cx, -200, cz + 4), (cx, 0, cz), ortho=scale)
    bpy.context.scene.camera.rotation_euler = (math.radians(90), 0, 0)
    bpy.context.scene.camera.location = (cx, -200, cz)
    tmp = out + ".png"
    render_to(tmp)
    from PIL import Image
    img = Image.open(tmp).convert("RGB")
    ppm = size[0] / scale
    for xx, info in labels:
        px = (xx - (cx - scale / 2)) * ppm
        label(img, info["name"], (px - 30, size[1] - 46), 16)
        label(img, f"{info['height']:.1f} m, △{info['tris']['total']}", (px - 52, size[1] - 26), 16)
    label(img, "1.85 m", ((-1.5 - (cx - scale / 2)) * ppm - 22, size[1] - 70), 16)
    img.save(out, quality=88)
    os.remove(tmp)
    print("saved", out)


def closeup(tex_dir, out, size, samples):
    import bpy
    import trees
    from PIL import Image
    panels = []
    for sp, idx, dist, look in (("pine", 0, 7.5, 0.42), ("spruce", 1, 9.0, 0.3), ("birch", 0, 6.5, 0.38)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        setup_scene(size, samples, sun_az=-60)
        ob, info = trees.build(sp, idx, tex_dir)
        cull_backfaces()
        person_box((1.4, -1.2))
        H = info["height"]
        camera((0.6, -dist, 1.6), (0, 0, H * look), lens=22)
        tmp = out + f".{sp}.png"
        render_to(tmp)
        img = Image.open(tmp).convert("RGB")
        label(img, f"{info['name']}", (12, 10), 22)
        panels.append(img)
        os.remove(tmp)
    sheet = Image.new("RGB", (size[0] * len(panels) + 8 * (len(panels) - 1), size[1]), (20, 20, 20))
    for i, p in enumerate(panels):
        sheet.paste(p, (i * (size[0] + 8), 0))
    sheet.save(out, quality=88)
    print("saved", out)


def grove(tex_dir, out, size, samples):
    import bpy
    import trees
    bpy.ops.wm.read_factory_settings(use_empty=True)
    setup_scene(size, samples, sun_az=25, sun_elev=36)
    rng = np.random.default_rng(5)
    spots = []
    # 숲 가장자리: 뒤에는 소나무와 가문비나무, 앞의 풀밭 쪽에 자작나무
    for k in range(34):
        for _ in range(60):
            x = rng.uniform(-34, 34)
            y = rng.uniform(14, 56)
            if all(math.hypot(x - a, y - b) > 4.8 for a, b, _ in spots):
                break
        sp = "birch" if y < 22 and rng.random() < 0.7 else ("spruce" if rng.random() < 0.45 else "pine")
        spots.append((x, y, sp))
    for x, y, sp in spots:
        ob, info = trees.build(sp, int(rng.integers(trees.NEAR)), tex_dir)
        ob.location = (x, y, 0)
        ob.rotation_euler = (0, 0, rng.uniform(0, 2 * math.pi))
    cull_backfaces()
    person_box((1.0, 6.0))
    camera((0, -6, 1.7), (0, 30, 7.5), lens=24)
    tmp = out + ".png"
    render_to(tmp)
    from PIL import Image
    Image.open(tmp).convert("RGB").save(out, quality=88)
    os.remove(tmp)
    print("saved", out)


if __name__ == "__main__":
    mode = sys.argv[1]
    args = sys.argv[2:]
    size = None
    samples = 24
    for i, a in enumerate(args):
        if a == "--size":
            size = tuple(int(v) for v in args[i + 1].split("x"))
        if a == "--samples":
            samples = int(args[i + 1])
    if mode == "lineup":
        lineup(args[0], args[1], size or (1800, 640), samples)
    elif mode == "shrubs":
        lineup(args[0], args[1], size or (1800, 640), samples, True)
    elif mode == "closeup":
        closeup(args[0], args[1], size or (560, 760), samples)
    elif mode == "grove":
        grove(args[0], args[1], size or (1280, 720), samples)
    elif mode == "sheet":
        import impostor
        impostor.sheet(args[0], args[1])
