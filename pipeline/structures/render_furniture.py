"""가구를 그림으로 굽는다.

쓰는 법:
    python3 pipeline/structures/render_furniture.py studio <furniture.blend> <out_prefix> [--names a,b] [--size 640x480] [--grey]
    python3 pipeline/structures/render_furniture.py house <longhouse.blend> <furniture_dir> <out_prefix> [--views a,b] [--size 960x540]
        [--people sleep|meal]

- studio: 물체마다 앞 왼쪽 위(3/4)와 쓰는 쪽 정면에서 본다. 빛은 흐린 하늘과 따뜻한 빛 하나다.
- house: 롱하우스의 실내에 longhouse.json의 slots대로 가구의 GLB를 놓고, 화덕의 불빛으로 본다.
  --people을 주면 크기를 견주려고 가족 다섯(어른 1.85 m와 1.68 m, 아이 1.5, 1.3, 1.1 m)을 단순한 인형으로 놓는다.
  sleep은 침대의 눕는 자리에, meal은 긴 의자의 앉는 자리에 놓는다(furniture.json의 sleep, seats).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import render as lrender  # noqa: E402

# 집 안에서 보는 시점: (카메라 위치, 바라볼 곳, 초점 거리 mm). Blender 좌표 (y = 게임의 -z).
HOUSE_VIEWS = {  # Blender 좌표 (게임의 z = Blender의 -y). 침대는 y > 0(뒤 벽), 식탁은 y < 0(앞 벽)에 있다.
    "in-bed": ((3.0, -1.25, 2.3), (3.0, 2.0, 0.3), 18),
    "in-table": ((2.9, 0.35, 2.3), (4.6, -2.0, 0.5), 20),
    "in-loot": ((4.6, 0.0, 1.6), (7.9, 0.0, 1.45), 24),
    # 위에서 똑바로 내려다본 침대와 식탁. 크기를 견주는 그림에 쓴다. 초점 거리가 음수이면 정사영 카메라이고,
    # 그 절댓값이 그림의 폭(m)이다. 안 기둥은 숨긴다.
    "top-beds": ((3.0, 1.9, 2.38), (3.0, 1.9001, 0.0), -6.0),
    "top-table": ((4.5, -1.95, 2.38), (4.5, -1.9499, 0.0), -4.2),
    "in-east": ((-1.0, -0.4, 1.75), (6.5, 0.0, 0.9), 18),
}

# 크기를 견주는 인형: 키(m). 침대와 긴 의자의 자리에 이 순서대로 놓는다.
FAMILY = {
    "sleep": {"bed-double": [1.85, 1.68], "bed-children": [1.50, 1.30, 1.10]},
    "meal": {"bench-aisle": [1.85, None, 1.68], "bench-wall": [1.50, 1.30, 1.10]},
}


def _limb(parts, a, b, r):
    a, b = Vector(a), Vector(b)
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=10, radius=r, depth=d.length, location=(a + b) / 2)
    o = bpy.context.active_object
    o.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    parts.append(o)
    for p in (a, b):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=r, location=p)
        parts.append(bpy.context.active_object)


def _ball(parts, c, r):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=8, radius=r, location=c)
    parts.append(bpy.context.active_object)


def mannequin(h, pose, to_world, kid):
    """단순한 사람 인형. pose = ("lie", 머리, 발 방향) 또는 ("sit", 엉덩이 점, 보는 방향). 점과 방향은 가구의 좌표(Blender)."""
    parts = []
    W = lambda p: to_world(Vector(p))
    if pose[0] == "lie":
        head, feet = Vector(pose[1]), Vector(pose[2]).normalized()
        side = feet.cross(Vector((0, 0, 1))).normalized()
        down = Vector((0, 0, -0.03 * h))
        _ball(parts, W(head), 0.065 * h)
        _limb(parts, W(head + feet * 0.16 * h + down), W(head + feet * 0.47 * h + down), 0.085 * h)
        for s in (-1, 1):
            _limb(parts, W(head + feet * 0.50 * h + side * s * 0.05 * h + down),
                  W(head + feet * 0.91 * h + side * s * 0.055 * h + down), 0.042 * h)
            _limb(parts, W(head + feet * 0.17 * h + side * s * 0.12 * h + down),
                  W(head + feet * 0.50 * h + side * s * 0.13 * h + down), 0.03 * h)
    else:
        hip, fwd = Vector(pose[1]), Vector(pose[2]).normalized()
        side = fwd.cross(Vector((0, 0, 1))).normalized()
        up = Vector((0, 0, 1))
        pel = hip + up * 0.06 * h
        sh = pel + up * 0.30 * h
        _ball(parts, W(pel + up * 0.40 * h), 0.065 * h)
        _limb(parts, W(pel), W(sh), 0.085 * h)
        for s in (-1, 1):
            hp = hip + side * s * 0.05 * h + up * 0.04 * h
            knee = hp + fwd * 0.24 * h
            foot = knee - up * min(0.25 * h, knee.z - 0.03)
            _limb(parts, W(hp), W(knee), 0.042 * h)
            _limb(parts, W(knee), W(foot), 0.036 * h)
            s0 = sh + side * s * 0.12 * h
            el = s0 - up * 0.17 * h + fwd * 0.03 * h
            _limb(parts, W(s0), W(el), 0.03 * h)
            _limb(parts, W(el), W(el + fwd * 0.16 * h + side * -s * 0.03 * h + up * 0.03 * h), 0.026 * h)
    m = bpy.data.materials.get("doll_kid" if kid else "doll") or bpy.data.materials.new("doll_kid" if kid else "doll")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = \
        (0.42, 0.30, 0.20, 1) if kid else (0.30, 0.36, 0.48, 1)
    m.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7
    for o in parts:
        o.data.materials.append(m)
    return parts


def studio(size, grey):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 48
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.exposure = 0.3
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.45, 0.47, 0.5, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.9
    key = bpy.data.lights.new("key", "AREA")
    key.energy = 260
    key.size = 2.0
    key.color = (1.0, 0.8, 0.6)
    ko = bpy.data.objects.new("key", key)
    sc.collection.objects.link(ko)
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
    gp = bpy.context.active_object
    gm = bpy.data.materials.new("ground")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.09, 0.075, 0.06, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1.0
    gp.data.materials.append(gm)
    if grey:
        # 회색 모형. 면의 뒤쪽이 보이는 곳은 빨갛게 칠한다: 게임은 면의 뒤쪽을 그리지 않으므로 그곳은 구멍이 된다.
        g = bpy.data.materials.new("grey")
        g.use_nodes = True
        nt = g.node_tree
        geo = nt.nodes.new("ShaderNodeNewGeometry")
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["A"].default_value = (0.45, 0.45, 0.45, 1)
        mix.inputs["B"].default_value = (0.8, 0.02, 0.02, 1)
        nt.links.new(geo.outputs["Backfacing"], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], nt.nodes["Principled BSDF"].inputs["Base Color"])
        for ob in sc.objects:
            if ob.type == "MESH" and ob is not gp:
                ob.data.materials.clear()
                ob.data.materials.append(g)
    return ko


def bounds(root):
    pts = []
    for ob in root.children_recursive:
        if ob.type == "MESH":
            pts += [ob.matrix_world @ v.co for v in ob.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def shoot(cam_ob, pos, tgt, lens, path):
    sc = bpy.context.scene
    cam_ob.location = pos
    cam_ob.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    if lens < 0:
        cam_ob.data.type = "ORTHO"
        cam_ob.data.ortho_scale = -lens
    else:
        cam_ob.data.type = "PERSP"
        cam_ob.data.lens = lens
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("saved", path)


def run_studio(blend, prefix, names, size, grey):
    bpy.ops.wm.open_mainfile(filepath=blend)
    key = studio(size, grey)
    sc = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    roots = [o for o in sc.objects if o.type == "EMPTY" and o.parent is None]
    for r in roots:
        if names and r.name not in names:
            continue
        for o in roots:  # 다른 물체는 숨긴다
            for c in [o] + list(o.children_recursive):
                c.hide_render = o is not r
        lo, hi = bounds(r)
        if lo.z < -1e-4:  # 원점이 바닥이 아닌 물체(방패, 검)는 바닥 위로 올린다
            r.location.z -= lo.z - 0.002
            bpy.context.view_layer.update()
            lo, hi = bounds(r)
        c = (lo + hi) / 2
        ext = max((hi - lo).x, (hi - lo).y, (hi - lo).z)
        key.location = c + Vector((-1.5, -2.5, 2.5)) * ext
        key.rotation_euler = (c - key.location).to_track_quat("-Z", "Y").to_euler()
        d = ext * 1.9 + 0.3
        shoot(cam, c + Vector((-0.75, -1.0, 0.65)).normalized() * d, c, 50, f"{prefix}-{r.name}-34.png")
        shoot(cam, c + Vector((0.0, -1.0, 0.25)).normalized() * d, c, 50, f"{prefix}-{r.name}-front.png")


def run_house(blend, fdir, prefix, views, size, people=None):
    bpy.ops.wm.open_mainfile(filepath=blend)
    lrender.setup(False, size, 64)
    hj = json.load(open(os.path.join(os.path.dirname(blend), "longhouse.json")))
    slots = hj["game"]["slots"]
    fj = json.load(open(os.path.join(fdir, "furniture.json")))
    for name, s in slots.items():
        glb = os.path.join(fdir, f"{s.get('asset', name)}.glb")
        if not os.path.exists(glb):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=glb)
        new = [o for o in bpy.data.objects if o not in before]
        top = [o for o in new if o.parent is None]
        gx, gz = s["pos"]
        yaw = math.radians(s.get("yaw", 0))
        for o in top:
            # 게임의 (x, z)와 yaw(+y축 둘레, 도) -> Blender의 (x, -z)와 z축 둘레
            o.location = (gx, -gz, 0.0)
            o.rotation_mode = "XYZ"
            o.rotation_euler = (0, 0, yaw)
        # 크기를 견주는 인형
        if people and name in FAMILY[people]:
            a = fj[s["asset"]]

            def to_world(p, gx=gx, gz=gz, yaw=yaw):
                return Vector((gx + p.x * math.cos(yaw) - p.y * math.sin(yaw), -gz + p.x * math.sin(yaw) + p.y * math.cos(yaw), p.z))
            spots = a["sleep"] if people == "sleep" else a["seats"]
            for h, sp in zip(FAMILY[people][name], spots):
                if h is None:
                    continue
                if people == "sleep":
                    hx, hy, hz = sp["head"]
                    fx, fy, fz = sp["feet"]
                    pose = ("lie", (hx, -hz, hy), (fx, -fz, fy))
                else:
                    sx, sy, sz = sp
                    pose = ("sit", (sx, -sz, sy), (0, -1, 0))  # 앉은 사람은 쓰는 쪽(게임의 +Z, Blender의 -y)을 본다
                mannequin(h, pose, to_world, h < 1.6)
        # 거치대의 거는 점에 방패와 검을 건다
        for m in fj.get(s.get("asset", name), {}).get("mounts", {}).values():
            item = m.get("item")
            if not item or not os.path.exists(os.path.join(fdir, f"{item}.glb")):
                continue
            mx, my, mz = m["pos"]  # 게임 좌표: (x, 높이, 벽에서 나온 거리)
            lx, ly = mx, -mz
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=os.path.join(fdir, f"{item}.glb"))
            for o in [o for o in bpy.data.objects if o not in before and o.parent is None]:
                o.location = (gx + lx * math.cos(yaw) - ly * math.sin(yaw), -gz + lx * math.sin(yaw) + ly * math.cos(yaw), my)
                o.rotation_mode = "XYZ"
                o.rotation_euler = (0, 0, yaw)
    # 화덕의 빛이 동쪽 끝까지는 약하다. 게임에서처럼 문과 창의 빛은 하늘에서 온다.
    if people:
        # 크기를 견주는 그림은 어두우면 읽기 어렵다. 지붕 밑에 고른 흰 빛을 하나 더한다.
        lt = bpy.data.lights.new("fill", "AREA")
        lt.energy = 900
        lt.size = 7.0
        lt.color = (1.0, 0.97, 0.92)
        lo_ = bpy.data.objects.new("fill", lt)
        lo_.location = (3.0, 0.0, 2.35)
        bpy.context.scene.collection.objects.link(lo_)
    cam = bpy.data.objects.new("cam2", bpy.data.cameras.new("cam2"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    posts = [o for o in bpy.data.objects if o.name.startswith("interior_posts")]
    for v in views:
        pos, tgt, lens = HOUSE_VIEWS[v]
        for o in posts:
            o.hide_render = v.startswith("top-")
        shoot(cam, pos, tgt, lens, f"{prefix}-{v}.png")


if __name__ == "__main__":
    mode = sys.argv[1]
    args = sys.argv[2:]

    def opt(k, d):
        return args[args.index(k) + 1] if k in args else d
    size = tuple(int(x) for x in opt("--size", "640x480").split("x"))
    if mode == "studio":
        names = opt("--names", "")
        run_studio(args[0], args[1], names.split(",") if names else [], size, "--grey" in args)
    else:
        run_house(args[0], args[1], args[2], opt("--views", ",".join(HOUSE_VIEWS)).split(","), size, opt("--people", None))
